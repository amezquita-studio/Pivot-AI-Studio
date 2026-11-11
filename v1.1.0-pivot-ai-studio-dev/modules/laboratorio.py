# modules/laboratorio.py: Laboratorio IA v2 (v1.1.0) y modo Recursos (imagen, video, audio con IA)
#
# Reemplaza a action_generate_media_ui.py, que usaba modelos ya apagados (Veo, Imagen 4) e ignoraba
# el formato, la resolución y la voz elegidos. Novedades:
#   - Imagen: modelos Gemini vigentes, formato (16:9, 9:16, 1:1) y tamaño (1K, 2K, 4K) reales,
#     1 a 4 variaciones en paralelo, imagen de referencia (respeta personaje o estilo).
#   - Video: Gemini Omni (reemplazo de Veo), 16:9 o 9:16, 720p/1080p/4K; puede ANIMAR una imagen.
#   - Audio: la voz (femenina/masculina) y el estilo elegidos se usan de verdad.
#   - Director de fotografía IA: convierte la idea (en cualquier idioma) en un prompt profesional en
#     inglés con cámara, lente, focal, apertura, luz, estilo y movimiento elegidos.
# Entrada: /action laboratorio @file:<json>   Salida para el panel: "[LAB_RESULT]" + JSON.
import asyncio
import base64
import json
import os
import sys
import time

from modules.config import gemini_key
from modules.kit_publicacion import _read_payload

OUT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Laboratorio IA")
IMAGE_MODELS = ["gemini-3.1-flash-image", "gemini-3-pro-image", "gemini-2.5-flash-image"]
IMAGE_SIZE = {"720p": "1K", "1080p": "2K", "2K": "2K", "4K": "4K"}
VIDEO_RES = {"720p": "720p", "1080p": "1080p", "2K": "1080p", "4K": "4k"}
VOICE = {"femenina": "Kore", "masculina": "Charon"}
VOICE_STYLE = {
    "conversacion": "natural, warm and conversational, like talking to a friend",
    "narracion": "calm, rich storytelling narrator with natural pauses",
    "personaje": "expressive character voice with clear emotion",
    "redes sociales": "energetic, fast-paced social media creator, engaging",
    "educativo": "clear, friendly teacher, well articulated and paced",
    "anuncio": "confident, persuasive commercial voice-over",
    "entretenimiento": "fun, playful and enthusiastic entertainer",
}
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def log(msg):
    print(msg, flush=True)


def _cfg_model(key, default):
    try:
        from modules.llm import _cfg
        v = _cfg().get(key)
        return [v] + [m for m in default if m != v] if v else default
    except Exception:
        return default


def lab_text(lab, kind):
    """Ajustes del laboratorio en lenguaje de dirección de fotografía."""
    lab = lab or {}
    parts = []
    if lab.get("camera"):
        parts.append(f"shot on {lab['camera']}")
    if lab.get("lens"):
        parts.append(f"{lab['lens']}")
    if lab.get("focal"):
        parts.append(f"{lab['focal']} focal length")
    if lab.get("aperture"):
        parts.append(f"aperture {lab['aperture']}")
    if lab.get("light"):
        parts.append(f"{lab['light']} lighting")
    if lab.get("style"):
        parts.append(f"{lab['style']} look")
    if kind == "video" and lab.get("movement"):
        parts.append(f"camera movement: {lab['movement']}")
    return ", ".join(parts)


async def direct_prompt(user, kind, ratio, lab, has_ref, ref_mode, selected):
    """Director de fotografía IA: prompt profesional en inglés."""
    from modules import llm
    from modules.utils import extract_json
    settings = lab_text(lab, kind) or "free choice"
    ref = ""
    if has_ref:
        ref = ("A reference image is attached: ANIMATE it, keep its subject, composition and style, describe only the motion."
               if ref_mode == "animar" else "A reference image is attached: keep the same character/subject and style.")
    prompt = f"""You are an award-winning director of photography and prompt engineer for {'Gemini image' if kind == 'imagen' else 'Gemini video'} generation.
Turn the creator's idea into ONE professional prompt in English.
Idea (any language): \"\"\"{user}\"\"\"
Format: {ratio}. Camera settings to respect: {settings}. {ref}
Rules: concrete subject, setting, composition and framing, lighting, color palette, mood{', and the motion of subject and camera over time' if kind == 'video' else ''}.
No text or logos in the frame unless the idea asks for them. No real celebrities or brands. 60-110 words.
Answer ONLY JSON: {{"prompt": "...", "title": "2-4 word title in the idea's language"}}"""

    class _C:
        response_mime_type = "application/json"
    try:
        from google.genai import types
        cfg = types.GenerateContentConfig(response_mime_type="application/json")
    except Exception:
        cfg = _C()
    resp = await llm.generate([prompt], selected=selected, task="fast", config=cfg, max_tokens=1500)
    data = extract_json(resp.text)
    p = str(data.get("prompt") or "").strip()
    if not p:
        raise RuntimeError("respuesta vacía")
    return p, str(data.get("title") or "").strip()[:40]


def _fix_image_ext(path):
    """Renombra la imagen si su contenido real no coincide con la extensión (p. ej. JPG guardado como .png).
    Premiere rechaza esos archivos con "Formato no admitido o archivo dañado"."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
        if head[:3] == b"\xff\xd8\xff":
            ext = ".jpg"
        elif head[:8] == b"\x89PNG\r\n\x1a\n":
            ext = ".png"
        elif head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            ext = ".webp"
        else:
            return path
        base, cur = os.path.splitext(path)
        if cur.lower() == ext or (ext == ".jpg" and cur.lower() == ".jpeg"):
            return path
        new = base + ext
        os.replace(path, new)
        return new
    except Exception:
        return path


def _ref_part(path):
    ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        return MIME.get(ext, "image/png"), base64.b64encode(f.read()).decode()


def gen_image(g, prompt, ratio, size, ref, dest):
    from modules.reel_ia import _find_media, _b64
    parts = []
    if ref:
        mime, data = _ref_part(ref)
        parts.append({"inlineData": {"mimeType": mime, "data": data}})
    parts.append({"text": prompt})
    errors = []
    for model in _cfg_model("labImageModel", IMAGE_MODELS):
        for with_size in (True, False):
            cfg = {"aspectRatio": ratio}
            if with_size and size:
                cfg["imageSize"] = size
            body = {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": cfg}}
            try:
                res = g.post(f"models/{model}:generateContent", body, timeout=240)
                blk = _find_media(res, ("image",))
                if blk:
                    with open(dest, "wb") as f:
                        f.write(_b64(blk["data"]))
                    return model
                errors.append(f"{model}: sin imagen (¿filtro de seguridad?)")
                break
            except Exception as e:
                msg = str(e)
                if with_size and ("400" in msg or "imageSize" in msg or "invalid" in msg.lower()):
                    continue  # este modelo no acepta el tamaño: se reintenta sin él
                errors.append(f"{model}: {msg[:90]}")
                break
    raise RuntimeError("; ".join(errors[-3:]))


def gen_video(g, prompt, ratio, resolution, ref, dest):
    from modules.reel_ia import _find_media, _b64
    model = _cfg_model("labVideoModel", ["gemini-omni-1.1-flash"])[0]
    rf = {"type": "video", "aspect_ratio": ratio, "resolution": resolution}
    if ref:
        mime, data = _ref_part(ref)
        inp = [{"type": "user_input", "content": [{"type": "image", "mime_type": mime, "data": data}, {"type": "text", "text": prompt}]}]
    else:
        inp = prompt
    res = g.interaction({"model": model, "input": inp, "response_format": rf}, timeout=480)
    blk = _find_media(res, ("video",))
    if blk:
        with open(dest, "wb") as f:
            f.write(_b64(blk["data"]))
        return model
    raise RuntimeError("Omni no devolvió video")


def gen_audio(g, text, voice_key, style_key, dest):
    from modules.reel_ia import _tts_gemini_new, _tts_gemini_legacy, ff
    voice = VOICE.get(voice_key, "Kore")
    style = VOICE_STYLE.get(style_key, VOICE_STYLE["conversacion"])
    errors = []
    for kind, model in [("new", "gemini-3.8-flash-tts"), ("new", "gemini-3.1-flash-tts-preview"), ("legacy", "gemini-2.5-flash-preview-tts")]:
        try:
            fn = _tts_gemini_new if kind == "new" else _tts_gemini_legacy
            data, fmt = fn(g, model, text, voice, style)
            raw = dest + ".src"
            with open(raw, "wb") as f:
                f.write(data)
            pre = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if fmt == "pcm24" else []
            ff(pre + ["-i", raw, "-ar", "48000", "-c:a", "pcm_s16le", dest])
            os.remove(raw)
            return f"{model} · {voice}"
        except Exception as e:
            errors.append(f"{model}: {str(e)[:80]}")
    raise RuntimeError("; ".join(errors[-2:]))


async def create(opts, selected):
    from modules.reel_ia import Gemini
    t0 = time.time()
    kind = {"image": "imagen", "imagen": "imagen", "video": "video", "audio": "audio"}.get(opts.get("type"), "imagen")
    user = (opts.get("prompt") or "").strip()
    if not user:
        raise RuntimeError("escribe qué quieres crear")
    if not gemini_key or gemini_key == "tu_api_key_aqui":
        raise RuntimeError("falta tu llave de Gemini en Ajustes API (genera imágenes, video y voz)")
    g = Gemini(gemini_key)
    os.makedirs(OUT_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    lab = opts.get("lab") or {}
    ref = opts.get("reference") or ""
    if ref and not os.path.exists(ref):
        log("   ⚠️ No encontré la imagen de referencia; sigo sin ella.")
        ref = ""
    if ref and os.path.dirname(os.path.abspath(ref)) != os.path.abspath(os.path.join(OUT_DIR, "referencias")):
        import shutil  # se guarda una copia para poder repetir o animar después
        os.makedirs(os.path.join(OUT_DIR, "referencias"), exist_ok=True)
        keep = os.path.join(OUT_DIR, "referencias", f"ref_{stamp}{os.path.splitext(ref)[1].lower() or '.png'}")
        shutil.copyfile(ref, keep)
        ref = keep
        opts["reference"] = keep.replace("\\", "/")
    ref_mode = opts.get("ref_mode") or "estilo"
    result = {"type": kind, "user_prompt": user, "items": [], "lab": lab, "ratio": opts.get("ratio"), "opts": opts}

    if kind == "audio":
        log("🎙️ Generando la voz...")
        dest = os.path.join(OUT_DIR, f"voz_{stamp}.wav")
        used = await asyncio.to_thread(gen_audio, g, user, opts.get("voice") or "femenina", opts.get("voice_style") or "conversacion", dest)
        result["items"].append({"path": dest.replace("\\", "/"), "type": "audio"})
        result["model"] = used
        result["final_prompt"] = user
    else:
        ratio = opts.get("ratio") or "16:9"
        if kind == "video" and ratio not in ("16:9", "9:16"):
            log("   ℹ️ El video IA solo admite 16:9 o 9:16: uso 16:9.")
            ratio = "16:9"
        final = user
        title = ""
        if opts.get("enhance", True):
            log("🎬 El director de fotografía IA está escribiendo el prompt...")
            try:
                final, title = await direct_prompt(user, kind, ratio, lab, bool(ref), ref_mode, selected)
            except Exception as e:
                log(f"   ⚠️ No pude mejorar el prompt ({str(e)[:80]}); uso tu texto con los ajustes del laboratorio.")
                extra = lab_text(lab, kind)
                final = f"{user}. {extra}, highly detailed, professional cinematography." if extra else user
        else:
            extra = lab_text(lab, kind)
            if extra:
                final = f"{user}. {extra}, highly detailed, professional cinematography."
        result["final_prompt"] = final
        result["title"] = title
        result["ratio"] = ratio
        if kind == "imagen":
            n = max(1, min(4, int(opts.get("variations") or 1)))
            size = IMAGE_SIZE.get(opts.get("resolution") or "1080p", "2K")
            log(f"🖼️ Generando {n} imagen{'es' if n > 1 else ''} ({ratio}, {size})" + (" con tu referencia" if ref else "") + "...")
            sem = asyncio.Semaphore(2)

            async def one(i):
                async with sem:
                    dest = os.path.join(OUT_DIR, f"imagen_{stamp}_{i + 1}.png")
                    try:
                        model = await asyncio.to_thread(gen_image, g, final, ratio, size, ref, dest)
                        dest = _fix_image_ext(dest)  # Gemini a veces entrega JPG: la extensión debe coincidir para Premiere
                        return {"path": dest.replace("\\", "/"), "type": "image", "model": model}
                    except Exception as e:
                        log(f"   ⚠️ Variación {i + 1}: {str(e)[:160]}")
                        return None
            items = [x for x in await asyncio.gather(*(one(i) for i in range(n))) if x]
            if not items:
                raise RuntimeError("no se pudo generar ninguna imagen (revisa tu saldo de Gemini o cambia el texto)")
            result["items"] = items
            result["model"] = items[0]["model"]
        else:
            res = VIDEO_RES.get(opts.get("resolution") or "720p", "720p")
            log(f"🎥 Generando video ({ratio}, {res})" + (" animando tu imagen" if ref else "") + ". Puede tardar unos minutos...")
            dest = os.path.join(OUT_DIR, f"video_{stamp}.mp4")
            try:
                model = await asyncio.to_thread(gen_video, g, final, ratio, res, ref, dest)
            except Exception as e:
                if ref:
                    log(f"   ⚠️ No se pudo usar la imagen de referencia ({str(e)[:80]}); intento solo con el texto.")
                    model = await asyncio.to_thread(gen_video, g, final, ratio, res, "", dest)
                else:
                    raise
            result["items"].append({"path": dest.replace("\\", "/"), "type": "video"})
            result["model"] = model
    with open(os.path.join(OUT_DIR, f"prompt_{stamp}.txt"), "w", encoding="utf-8") as f:
        f.write(f"Idea: {user}\n\nPrompt final:\n{result.get('final_prompt', '')}\n\nAjustes: {json.dumps(lab, ensure_ascii=False)}\n")
    log(f"✅ Listo en {time.time() - t0:.0f}s · guardado en {OUT_DIR}")
    print("[LAB_RESULT]")
    print(json.dumps(result, ensure_ascii=False))


async def run(prompt, selected=None):
    try:
        await create(_read_payload(prompt), selected)
    except Exception as e:
        log(f"❌ Laboratorio IA: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
