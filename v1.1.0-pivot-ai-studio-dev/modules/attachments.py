# modules/attachments.py: archivos adjuntos en el chat (v1.1.0)
# Los botones de imagen, video y archivo del panel ponen la ruta entre comillas en el mensaje.
# Antes la IA solo recibía ese texto; ahora recibe el archivo:
#  - Gemini: imagen, video, audio y PDF directamente (Files API).
#  - Claude y ChatGPT: imágenes y PDF directamente; de video y audio, la transcripción.
#  - Texto (.txt, .srt, .csv, .json, .md...) y Word (.docx): su contenido.
import asyncio
import base64
import io
import mimetypes
import os
import re
import time
import zipfile

IMG = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic"}
VID = {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".flv", ".m4v", ".mxf", ".mpg", ".mpeg"}
AUD = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".aif", ".aiff", ".wma", ".opus"}
TXT = {".txt", ".srt", ".vtt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ".py", ".js", ".css", ".jsx", ".log", ".rtf"}
PDF = {".pdf"}
DOCX = {".docx"}
MAX_TEXT = 120000
_QUOTED = re.compile(r'"([^"\r\n]+)"')


def kind(path):
    e = os.path.splitext(path)[1].lower()
    for k, s in (("image", IMG), ("video", VID), ("audio", AUD), ("text", TXT), ("pdf", PDF), ("docx", DOCX)):
        if e in s:
            return k
    return "other"


def extract(prompt):
    """(rutas de archivos existentes, mensaje sin las rutas)."""
    paths = []
    for m in _QUOTED.finditer(prompt or ""):
        p = m.group(1).strip()
        if os.path.isfile(p) and p not in paths:
            paths.append(p)
    text = prompt or ""
    for p in paths:
        text = text.replace(f'"{p}"', " ")
    text = re.sub(r"\s{2,}", " ", text).strip()
    return paths, text


def describe(paths):
    names = {"image": "imagen", "video": "video", "audio": "audio", "text": "texto", "pdf": "PDF", "docx": "Word", "other": "archivo"}
    return ", ".join(f"{names[kind(p)]} {os.path.basename(p)}" for p in paths)


def _read_text(path):
    k = kind(path)
    if k == "docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)
    with open(path, "rb") as f:
        raw = f.read(MAX_TEXT * 4)
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def _image_b64(path, max_side=2000, max_bytes=4_500_000):
    """Imagen en base64 dentro de los límites de Claude/ChatGPT (se reduce si hace falta)."""
    mime = mimetypes.guess_type(path)[0] or "image/png"
    with open(path, "rb") as f:
        data = f.read()
    if mime in ("image/jpeg", "image/png", "image/gif", "image/webp") and len(data) <= max_bytes:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                if max(im.size) <= max_side:
                    return mime, base64.b64encode(data).decode()
        except Exception:
            return mime, base64.b64encode(data).decode()
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        q = 88
        while True:
            buf.seek(0)
            buf.truncate()
            im.save(buf, "JPEG", quality=q)
            if buf.tell() <= max_bytes or q <= 50:
                break
            q -= 10
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode()


async def _gemini_files(paths, log):
    from modules import llm
    gemini_client = llm.gemini_client
    out = []
    for p in paths:
        log(f"   📤 Subiendo {os.path.basename(p)} a Gemini...")
        f = await gemini_client.aio.files.upload(file=p)
        t0 = time.time()
        while getattr(f.state, "name", "") == "PROCESSING":
            if time.time() - t0 > 600:
                raise TimeoutError("Gemini tardó demasiado procesando el archivo")
            await asyncio.sleep(2)
            f = await gemini_client.aio.files.get(name=f.name)
        if getattr(f.state, "name", "") == "FAILED":
            raise RuntimeError(f"Gemini no pudo leer {os.path.basename(p)}")
        llm._uploaded.append(f)
        out.append(f)
    return out


async def ask(question, paths, selected, system, log=print):
    """Respuesta de la IA viendo los archivos adjuntos."""
    from modules import llm
    prov = llm.provider(selected)
    av = llm.available()
    media = [p for p in paths if kind(p) in ("video", "audio")]
    images = [p for p in paths if kind(p) == "image"]
    pdfs = [p for p in paths if kind(p) == "pdf"]
    texts = [p for p in paths if kind(p) in ("text", "docx")]
    others = [p for p in paths if kind(p) == "other"]
    if others:
        log("⚠️ No puedo leer " + ", ".join(os.path.basename(p) for p in others) + " (tipo de archivo no compatible); sigo con el resto.")

    # Texto de los documentos (sirve para cualquier IA)
    blocks = []
    for p in texts:
        try:
            t = _read_text(p)
            if len(t) > MAX_TEXT:
                t = t[:MAX_TEXT] + "\n[...recortado...]"
            blocks.append(f"=== ARCHIVO {os.path.basename(p)} ===\n{t}")
        except Exception as e:
            log(f"⚠️ No pude leer {os.path.basename(p)}: {e}")
    full_q = (question or "Describe y analiza el archivo adjunto.") + ("\n\n" + "\n\n".join(blocks) if blocks else "")

    # Video/audio: Gemini los ve y los oye. Si la IA elegida no es Gemini pero hay llave de Gemini, se usa Gemini.
    use_gemini = prov == "gemini" or (bool(media) and "gemini" in av) or (prov in llm.COMPAT and (images or pdfs) and "gemini" in av)
    if use_gemini and (media or images or pdfs):
        if prov != "gemini":
            log("ℹ️ Uso Gemini para ver los archivos adjuntos (puede ver video, audio, imágenes y PDF).")
        files = await _gemini_files(media + images + pdfs, log)
        from google.genai import types
        cfg = types.GenerateContentConfig(system_instruction=system) if system else None
        kwargs = {"contents": files + [full_q]}
        if cfg:
            kwargs["config"] = cfg
        r = await llm.gemini_call(llm._cfg().get("geminiModel") or llm.model_name("gemini", "smart"), **kwargs)
        return r.text or ""

    # Sin Gemini: video y audio se transcriben
    for p in media:
        log(f"📝 Transcribiendo {os.path.basename(p)} para la IA (esta IA no ve ni escucha video)...")
        try:
            tr = await asyncio.to_thread(llm.transcript_text, p)
            full_q += f"\n\n=== {os.path.basename(p)} ({'video, solo el audio' if kind(p) == 'video' else 'audio'}) ===\n{tr}"
        except Exception as e:
            log(f"⚠️ No pude transcribir {os.path.basename(p)}: {e}")

    if prov == "claude":
        content = []
        for p in images:
            mime, data = _image_b64(p)
            content.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}})
        for p in pdfs:
            with open(p, "rb") as f:
                content.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                                "data": base64.b64encode(f.read()).decode()}})
        content.append({"type": "text", "text": full_q})
        return await llm._claude(full_q, system, llm.model_name("claude", "smart"), 8000, content=content)
    if prov == "openai":
        content = [{"type": "text", "text": full_q}]
        for p in images:
            mime, data = _image_b64(p)
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}})
        for p in pdfs:
            with open(p, "rb") as f:
                content.append({"type": "file", "file": {"filename": os.path.basename(p),
                                                         "file_data": "data:application/pdf;base64," + base64.b64encode(f.read()).decode()}})
        return await llm._openai(full_q, system, llm.model_name("openai", "smart"), 8000, content=content)
    # Otras IAs (DeepSeek, Mistral...): solo texto
    if images or pdfs:
        log(f"⚠️ {llm.LABELS[prov]} no puede ver imágenes ni PDF desde Pivot. Agrega la llave de Gemini, Claude o ChatGPT para analizarlos.")
    r = await llm.generate(full_q, selected=selected, task="smart", system=system)
    return r.text
