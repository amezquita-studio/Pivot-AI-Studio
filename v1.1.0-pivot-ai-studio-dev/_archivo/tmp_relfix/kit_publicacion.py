# modules/kit_publicacion.py: Kit de Publicación (v1.1.0, antes "Contenido Redes")
#
# Analiza el audio de la SECUENCIA EDITADA (no solo el primer clip) y entrega todo lo
# necesario para publicar en cada red: títulos y hooks con 3 variantes, descripción,
# capítulos con tiempos reales, hashtags, etiquetas, palabras clave, comentario fijado,
# hora sugerida e ideas de clips. Revisa las reglas de cada red (límites de caracteres,
# capítulos de YouTube, máximo de hashtags), guarda un .txt y deja el análisis en caché
# para regenerar una sola red sin repetir la transcripción.
#
# Acciones:
#   /action kit_publicacion @file:<json con las opciones del formulario>
#   /action kit_regen @file:<json {"kit_id": ..., "network": ...}>
# Salida para el panel: una línea "[KIT_CARDS]" seguida del JSON de las tarjetas.
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import wave

from modules.config import BASE_DIR

KITS_DIR = os.path.join(os.path.expanduser("~"), ".pivot", "kits")
OUT_ROOT = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Kit de Publicacion")

# Reglas de cada red (nov 2026). limit = máximo de caracteres; hashtags = máximo recomendado/permitido
NETWORKS = {
    "youtube":   {"label": "YouTube", "icon": "▶️", "hashtags": 15},
    "shorts":    {"label": "YouTube Shorts", "icon": "📱", "hashtags": 5},
    "instagram": {"label": "Instagram", "icon": "📸", "hashtags": 5},
    "tiktok":    {"label": "TikTok", "icon": "🎵", "hashtags": 5},
    "facebook":  {"label": "Facebook", "icon": "📘", "hashtags": 5},
    "x":         {"label": "X (Twitter)", "icon": "𝕏", "hashtags": 2},
    "linkedin":  {"label": "LinkedIn", "icon": "💼", "hashtags": 5},
    "threads":   {"label": "Threads", "icon": "🧵", "hashtags": 1},
}

# Campos por red: (clave, título, tipo, límite de caracteres, instrucción para la IA)
# tipo: variants (3 opciones), text, tags, hashtags
FIELDS = {
    "youtube": [
        ("titles", "Título SEO", "variants", 100, "3 títulos SEO distintos, máx. 70 caracteres ideal (100 máximo), palabra clave al inicio, curiosidad honesta"),
        ("thumbnail_texts", "Texto para miniatura", "variants", 30, "3 textos de 2 a 5 palabras para la miniatura"),
        ("description", "Descripción", "text", 4200, "descripción: 2 primeras líneas con gancho y palabra clave (se ven antes de 'más'), luego desarrollo en 2 a 3 párrafos cortos y la llamada a la acción. NO incluyas capítulos ni hashtags (se añaden aparte)"),
        ("tags", "Etiquetas", "tags", 480, "10 a 20 etiquetas (palabras clave de búsqueda, sin #)"),
        ("hashtags", "Hashtags", "hashtags", 0, "3 a 5 hashtags"),
        ("pinned_comment", "Comentario fijado", "text", 500, "comentario para fijar que invite a responder (pregunta abierta)"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja horaria sugerida y por qué, en una línea"),
    ],
    "shorts": [
        ("titles", "Título", "variants", 100, "3 títulos de máx. 60 caracteres"),
        ("description", "Descripción", "text", 500, "descripción breve con llamada a la acción"),
        ("hashtags", "Hashtags", "hashtags", 0, "3 hashtags, incluye #shorts"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "instagram": [
        ("hooks", "Hook en pantalla", "variants", 80, "3 ganchos para el texto en pantalla de los primeros 3 segundos"),
        ("cover_texts", "Texto de portada", "variants", 40, "3 textos cortos para la portada del reel"),
        ("caption", "Descripción", "text", 2200, "caption: primera línea con gancho (se corta a los 125 caracteres), cuerpo con valor, llamada a la acción y palabras clave naturales para la búsqueda de Instagram"),
        ("hashtags", "Hashtags", "hashtags", 0, "exactamente 3 a 5 hashtags (Instagram permite máximo 5)"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "tiktok": [
        ("hooks", "Hook en pantalla", "variants", 80, "3 ganchos para el texto en pantalla"),
        ("cover_texts", "Texto de portada", "variants", 40, "3 textos para la portada en el perfil"),
        ("caption", "Descripción", "text", 2200, "caption de 150 a 300 caracteres ideal, con palabras clave que la gente busca en TikTok y una pregunta o llamada a la acción"),
        ("hashtags", "Hashtags", "hashtags", 0, "3 a 5 hashtags (mezcla de nicho y amplios)"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "facebook": [
        ("titles", "Título", "variants", 80, "3 títulos de máx. 80 caracteres"),
        ("post", "Publicación", "text", 1500, "texto del post: gancho, valor, llamada a la acción; ideal menos de 500 caracteres"),
        ("hashtags", "Hashtags", "hashtags", 0, "2 a 4 hashtags"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "x": [
        ("posts", "Post", "variants", 280, "3 posts distintos de máx. 270 caracteres incluyendo hashtags"),
        ("thread", "Hilo", "text", 2000, "hilo de 3 a 5 posts numerados (1/, 2/...), cada uno de máx. 270 caracteres, separados por una línea en blanco"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "linkedin": [
        ("hooks", "Primera línea", "variants", 140, "3 primeras líneas profesionales que hagan clic en 'ver más'"),
        ("post", "Publicación", "text", 3000, "post profesional de 800 a 1500 caracteres, párrafos cortos, aprendizajes del video y pregunta final"),
        ("hashtags", "Hashtags", "hashtags", 0, "3 a 5 hashtags profesionales"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
    "threads": [
        ("posts", "Post", "variants", 500, "3 posts conversacionales de máx. 450 caracteres"),
        ("best_time", "Mejor hora para publicar", "text", 200, "día y franja sugerida, una línea"),
    ],
}


def log(msg):
    print(msg, flush=True)


def fmt_time(sec):
    sec = int(max(0, round(sec)))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def slug(text, default="video"):
    s = re.sub(r"[^\w\s-]", "", (text or "").lower()).strip()
    return re.sub(r"\s+", "_", s)[:40] or default


# ======================================================================== audio de la secuencia
RATE = 16000


def _pcm_of_file(path):
    """Audio completo del archivo a 16 kHz mono int16 (en caché, para no decodificar dos veces)."""
    import numpy as np
    from modules.engine.media import CACHE_DIR, file_signature, ffmpeg_path
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache = os.path.join(CACHE_DIR, f"pcm16k_{file_signature(path)}.npy")
    if os.path.exists(cache):
        try:
            return np.load(cache, mmap_mode="r")
        except Exception:
            pass
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = subprocess.run([ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1",
                        "-ar", str(RATE), "-f", "s16le", "pipe:1"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       stdin=subprocess.DEVNULL, **kw)
    if r.returncode != 0 and not r.stdout:
        raise RuntimeError("FFmpeg no pudo leer " + os.path.basename(path))
    arr = np.frombuffer(r.stdout, dtype="<i2")
    try:
        np.save(cache, arr)
    except Exception:
        pass
    return arr


async def sequence_audio(tracks_mode="1"):
    """Exporta la secuencia activa y arma su audio tal como suena en la línea de tiempo.
    Devuelve (wav_path, duración_s, nombre_secuencia, info)."""
    import numpy as np
    from modules.engine import timeline as tl
    from modules.engine.media import CACHE_DIR, work_dir, file_signature
    tmp = work_dir()
    try:
        tree = await tl.export_active_sequence(os.path.join(tmp, "secuencia.xml"))
    except Exception as e:
        raise RuntimeError(f"no pude leer la secuencia activa ({e}). Abre la secuencia que quieres publicar.")
    root = tree.getroot()
    name_el = root.find(".//sequence/name")
    seq_name = (name_el.text if name_el is not None else "") or "Video"
    fps = tl.sequence_fps(root)
    tracks = tl.audio_track_clips(root, fps)
    if not tracks:
        raise RuntimeError("la secuencia no tiene clips de audio.")
    wanted = sorted(tracks) if tracks_mode == "todas" else ([1] if 1 in tracks else [min(tracks)])
    clips = [c for t in wanted for c in tracks[t] if os.path.exists(c["path"])]
    missing = {c["path"] for t in wanted for c in tracks[t]} - {c["path"] for c in clips}
    if not clips:
        raise RuntimeError("no encontré los archivos de audio de la secuencia (¿medios sin conexión?).")
    end_s = max(c["te"] for c in clips) / fps
    key = hashlib.sha1(json.dumps([(file_signature(c["path"]), c["ts"], c["te"], c["cin"], c["cfps"]) for c in clips]
                                  + [fps], sort_keys=True).encode()).hexdigest()[:20]
    out = os.path.join(CACHE_DIR, f"seqmix_{key}.wav")
    info = {"clips": len(clips), "files": len({c['path'] for c in clips}), "tracks": wanted, "missing": len(missing)}
    if os.path.exists(out):
        return out, end_s, seq_name, info
    mix = np.zeros(int(end_s * RATE) + RATE, dtype=np.float32)
    for c in clips:
        pcm = _pcm_of_file(c["path"])
        a = int(round(c["cin"] / c["cfps"] * RATE)) if c["cfps"] else 0
        n = int(round((c["te"] - c["ts"]) / fps * RATE))
        o = int(round(c["ts"] / fps * RATE))
        seg = np.asarray(pcm[a:a + n], dtype=np.float32)
        mix[o:o + len(seg)] += seg
    peak = float(np.abs(mix).max() or 1.0)
    if peak > 32767:
        mix *= 32767.0 / peak
    with wave.open(out + ".tmp", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(mix.astype("<i2").tobytes())
    os.replace(out + ".tmp", out)
    return out, end_s, seq_name, info


# ======================================================================== transcripción
def words_to_lines(words, max_len=12.0, gap=0.8):
    lines, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > gap or w["e"] - cur[0]["s"] > max_len
                    or re.search(r"[.!?…]$", cur[-1]["w"].strip())):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"s": l[0]["s"], "e": l[-1]["e"], "t": " ".join(x["w"].strip() for x in l).strip()} for l in lines]


async def transcribe(wav, mode, selected):
    """Líneas [{s, e, t}] con tiempos reales. mode: auto | local | api | gemini."""
    from modules import llm
    prov = llm.normalize(selected)
    if mode == "auto":
        # v1.1.0: con otras IAs (Claude, DeepSeek...) se transcribe con Gemini u OpenAI si hay llave; local solo si no hay ninguna
        av = llm.available()
        mode = {"gemini": "gemini", "openai": "api"}.get(prov) or ("gemini" if "gemini" in av else "api" if "openai" in av else "local")
        try:  # si ya se transcribió antes con cualquier motor, la caché responde al instante
            from modules.engine.media import cache_get
            if cache_get("words", wav, {"lang": "auto", "v": 1}):
                mode = "local"
        except Exception:
            pass
    if mode == "gemini":
        try:
            return await _transcribe_gemini(wav), "Gemini"
        except Exception as e:
            log(f"   ⚠️ Gemini no pudo transcribir ({str(e)[:100]}). Intento con Whisper...")
            mode = "local"
    from modules.engine.transcript import get_words
    old = os.environ.get("PIVOT_TRANSCRIBE")
    os.environ["PIVOT_TRANSCRIBE"] = "api" if mode == "api" else ("local" if mode == "local" else "auto")
    try:
        words, engine = await asyncio.to_thread(get_words, wav, None, log)
    finally:
        if old is None:
            os.environ.pop("PIVOT_TRANSCRIBE", None)
        else:
            os.environ["PIVOT_TRANSCRIBE"] = old
    label = {"api": "OpenAI Whisper", "faster": "faster-whisper (local)", "whisper": "Whisper (local)", "cache": "caché"}.get(engine, engine)
    return words_to_lines(words), label


async def _transcribe_gemini(wav):
    from modules import llm
    from modules.config import gemini_client
    from modules.engine.media import cache_get, cache_put, run_ffmpeg, work_dir
    from modules.utils import extract_json
    cached = cache_get("lines_gemini", wav, {"v": 1})
    if cached:
        return cached["lines"]
    if not gemini_client:
        raise RuntimeError("sin llave de Gemini")
    tmp = work_dir()
    mp3 = os.path.join(tmp, "audio.mp3")
    run_ffmpeg(["-y", "-i", wav, "-ac", "1", "-b:a", "48k", mp3])
    f = await llm.upload_media(mp3, selected="gemini")
    t0 = time.time()
    while getattr(f.state, "name", "") == "PROCESSING":
        if time.time() - t0 > 600:
            raise TimeoutError("Gemini tardó demasiado procesando el audio")
        await asyncio.sleep(3)
        f = await gemini_client.aio.files.get(name=f.name)
    prompt = ("Transcribe este audio completo, fiel palabra por palabra, en su idioma original. Divide en frases de "
              "máximo 12 segundos. Devuelve ÚNICAMENTE JSON: {\"lines\": [{\"s\": inicio_en_segundos, \"e\": fin_en_segundos, "
              "\"t\": \"texto\"}]}. Los tiempos deben ser precisos y en segundos desde el inicio del audio.")
    from google.genai import types
    resp = await llm.generate([f, prompt], selected="gemini", task="fast",
                              config=types.GenerateContentConfig(response_mime_type="application/json", max_output_tokens=65000))
    data = extract_json(resp.text)
    lines = [{"s": float(l["s"]), "e": float(l.get("e", l["s"])), "t": str(l.get("t", "")).strip()}
             for l in (data.get("lines") or []) if str(l.get("t", "")).strip()]
    if not lines:
        raise RuntimeError("respuesta vacía")
    lines.sort(key=lambda x: x["s"])
    cache_put("lines_gemini", wav, {"v": 1}, {"lines": lines})
    return lines


_SRT_TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{2}):(\d{2})[,.](\d{1,3})")
_STAMP = re.compile(r"^\s*\[?(\d{1,2}:)?(\d{1,2}):(\d{2})\]?\s*[-–]?\s*(.+)$")


def lines_from_text(text):
    """Transcripción subida por el usuario: SRT/VTT con tiempos, '[MM:SS] texto', o texto plano."""
    out = []
    blocks = re.split(r"\n\s*\n", text.replace("\r", ""))
    for b in blocks:
        m = _SRT_TIME.search(b)
        if m:
            g = [int(x) for x in m.groups()]
            s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
            e = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
            body = " ".join(l.strip() for l in b[m.end():].split("\n") if l.strip() and not l.strip().isdigit())
            if body:
                out.append({"s": s, "e": e, "t": re.sub(r"<[^>]+>", "", body)})
    if out:
        return out, True
    for line in text.replace("\r", "").split("\n"):
        m = _STAMP.match(line)
        if m:
            h = int(m.group(1)[:-1]) if m.group(1) else 0
            s = h * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            out.append({"s": float(s), "e": float(s), "t": m.group(4).strip()})
    if len(out) >= 3:
        for a, b in zip(out, out[1:]):
            a["e"] = b["s"]
        return out, True
    words = text.split()
    return [{"s": 0.0, "e": 0.0, "t": " ".join(words[i:i + 40])} for i in range(0, len(words), 40)], False


# ======================================================================== generación
LANGS = {"auto": "el mismo idioma del video", "es": "español", "en": "inglés", "pt": "portugués", "fr": "francés"}


def _transcript_block(lines, timed, limit=110000):
    rows = [(f"[{fmt_time(l['s'])}] " if timed else "") + l["t"] for l in lines]
    text = "\n".join(rows)
    if len(text) > limit:  # videos muy largos: se reparte uniformemente para no perder el final
        step = len(text) / limit
        keep = [r for i, r in enumerate(rows) if int(i % max(1, round(step))) == 0]
        text = "\n".join(keep)
    return text


def _fields_spec(nets):
    out = []
    for n in nets:
        out.append(f'"{n}": {{  // {NETWORKS[n]["label"]}')
        for key, title, kind, limit, hint in FIELDS[n]:
            shape = "[\"...\", \"...\", \"...\"]" if kind == "variants" else ("[\"...\"]" if kind in ("tags", "hashtags") else "\"...\"")
            out.append(f'    "{key}": {shape},  // {hint}')
        out.append("  },")
    return "\n".join(out)


def build_prompt(meta, lines, timed, opts, nets, avoid=None):
    o = opts
    extra = []
    if o.get("publico"):
        extra.append(f"Público objetivo: {o['publico']}")
    if o.get("keywords"):
        extra.append(f"Palabras clave que DEBEN aparecer de forma natural: {o['keywords']}")
    if o.get("cta"):
        extra.append(f"Llamada a la acción a usar: {o['cta']}")
    if o.get("marca"):
        extra.append(f"Marca / usuario a mencionar cuando tenga sentido: {o['marca']}")
    avoid_txt = ""
    if avoid:
        avoid_txt = ("\nYA SE GENERÓ ESTO ANTES; crea alternativas claramente DIFERENTES (otros ángulos, otras palabras):\n"
                     + json.dumps(avoid, ensure_ascii=False)[:4000])
    return f"""Eres estratega de contenido y experto en SEO para redes sociales (YouTube, Instagram, TikTok, Facebook, X, LinkedIn, Threads).

VIDEO: "{meta['name']}" · duración {fmt_time(meta['duration'])}
IDIOMA DE RESPUESTA: {LANGS.get(o.get('idioma') or 'auto', o.get('idioma'))}
TONO: {o.get('tono') or 'cercano'} · OBJETIVO: {o.get('objetivo') or 'alcance'} · EMOJIS: {'sí, con moderación' if o.get('emojis', True) else 'no uses emojis'}
{chr(10).join(extra)}

TRANSCRIPCIÓN {'CON TIEMPOS REALES [M:SS]' if timed else '(sin tiempos)'}:
{_transcript_block(lines, timed)}
{avoid_txt}

Reglas:
- Todo debe basarse en lo que REALMENTE se dice en el video. No inventes datos.
- Respeta los límites de caracteres indicados.
- Hashtags sin espacios y con #. Etiquetas sin #.
- "best_time": sugerencia general para ese tipo de contenido y red (zona horaria del público si se conoce); aclara que se ajusta con las estadísticas propias.
{('- "chapters": capítulos para YouTube usando los tiempos de la transcripción: el primero en 0, mínimo 3, cada uno de al menos 10 segundos ' + ('(video corto: 3 a 5 capítulos de 10 a 20 s, separados al menos 12 s)' if meta['duration'] < 180 else '(ideal 30 s o más)') + ', títulos de 2 a 6 palabras.') if timed and 'youtube' in nets else ''}
{'- "clips": 3 a 5 momentos del video ideales para Shorts/Reels/TikTok, de 15 a 60 segundos, con inicio y fin en segundos tomados de la transcripción, un hook y por qué funciona.' if timed else ''}

Responde ÚNICAMENTE con este JSON (sin comentarios):
{{
  "main_topic": "...",
  "summary": "resumen del video en 2 frases",
  "keywords": ["8 a 12 palabras clave SEO"],
  {'"chapters": [{"start": 0, "title": "..."}],' if timed and 'youtube' in nets else ''}
  {'"clips": [{"start": 0, "end": 30, "hook": "...", "why": "..."}],' if timed else ''}
  "networks": {{
{_fields_spec(nets)}
  }}
}}"""


async def ask_llm(prompt, selected, max_tokens=12000):
    from modules import llm
    from modules.utils import extract_json

    class _Cfg:
        response_mime_type = "application/json"
        max_output_tokens = max_tokens
    try:
        from google.genai import types
        cfg = types.GenerateContentConfig(response_mime_type="application/json", max_output_tokens=max_tokens)
    except Exception:
        cfg = _Cfg()
    resp = await llm.generate([prompt], selected=selected, task="smart", config=cfg, max_tokens=max_tokens)
    return extract_json(resp.text)


# ======================================================================== reglas de cada red
def _clean_hashtags(items, maximum):
    out = []
    for h in items or []:
        for part in re.split(r"[\s,]+", str(h)):
            t = re.sub(r"[^\w]", "", part.lstrip("#"), flags=re.UNICODE)
            if t and ("#" + t).lower() not in [x.lower() for x in out]:
                out.append("#" + t)
    return out[:maximum] if maximum else out


def _clean_tags(items, limit):
    out = []
    for t in items or []:
        t = str(t).strip().lstrip("#").strip()
        if not t or t.lower() in [x.lower() for x in out]:
            continue
        if len(", ".join(out + [t])) > limit:
            break
        out.append(t)
    return out


def _cut(text, limit):
    text = str(text or "").strip()
    if not limit or len(text) <= limit:
        return text
    cut = text[:limit - 1]
    sp = max(cut.rfind(" "), cut.rfind("\n"))
    return (cut[:sp] if sp > limit * 0.6 else cut).rstrip(" ,;:") + "…"


def validate_chapters(chapters, lines, duration):
    """YouTube: primer capítulo en 0:00, mínimo 3, cada uno de al menos 10 s y dentro del video."""
    starts = sorted({round(l["s"]) for l in lines})
    out = []
    for c in sorted(chapters or [], key=lambda c: float(c.get("start") or 0)):
        try:
            s = float(c.get("start") or 0)
        except (TypeError, ValueError):
            continue
        title = str(c.get("title") or "").strip()
        if not title or s >= duration - 10:
            continue
        if starts:  # se ajusta al inicio de frase más cercano (tiempo real)
            near = min(starts, key=lambda x: abs(x - s))
            if abs(near - s) <= 15:
                s = near
        out.append({"start": s, "title": title[:60]})
    if not out:
        return [], "sin capítulos"
    out[0]["start"] = 0
    fixed = [out[0]]
    for c in out[1:]:
        if c["start"] - fixed[-1]["start"] >= 10:
            fixed.append(c)
    if duration - fixed[-1]["start"] < 10 and len(fixed) > 1:
        fixed.pop()
    if len(fixed) < 3:
        return [], "YouTube necesita al menos 3 capítulos de 10 s o más; este video no los tiene"
    return fixed, ""


def auto_chapter_starts(lines, duration):
    """Inicios de capítulo válidos para YouTube repartidos en el video, en inicios de frase reales."""
    n = int(min(6, max(3, duration // 20), duration // 10))
    if n < 3:
        return []
    starts = sorted({float(l["s"]) for l in lines if l["s"] < duration - 10})
    out = [0.0]
    for k in range(1, n):
        target = duration * k / n
        cands = [x for x in starts if x - out[-1] >= 10 and x <= duration - 10]
        if not cands:
            break
        out.append(min(cands, key=lambda x: abs(x - target)))
    return out if len(out) >= 3 else []


async def repair_chapters(lines, duration, selected):
    """Si los capítulos de la IA no cumplen las reglas de YouTube, se piden de nuevo sobre
    inicios ya válidos; si eso falla, se titulan con las primeras palabras de cada frase."""
    starts = auto_chapter_starts(lines, duration)
    if not starts:
        return [], "YouTube necesita al menos 3 capítulos de 10 s o más; el video es demasiado corto para eso (necesita unos 30 s o más de voz)"
    texts = []
    for i, st in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else duration
        texts.append(" ".join(l["t"] for l in lines if st <= l["s"] < end)[:600])
    titles = []
    try:
        prompt = ("Pon un título de 2 a 6 palabras a cada capítulo de este video, en el idioma del texto, "
                  "sin numerarlos. Responde SOLO JSON: {\"titles\": [\"...\"]} con exactamente "
                  f"{len(starts)} títulos.\n\n" + "\n".join(f"Capítulo {i + 1} ({fmt_time(st)}): {t}" for i, (st, t) in enumerate(zip(starts, texts))))
        data = await ask_llm(prompt, selected, 1500)
        titles = [str(t).strip()[:60] for t in (data.get("titles") or []) if str(t).strip()]
    except Exception:
        titles = []
    if len(titles) != len(starts):
        titles = [" ".join(t.split()[:5]).strip(" ,.;:") or f"Parte {i + 1}" for i, t in enumerate(texts)]
    chapters = [{"start": st, "title": ti} for st, ti in zip(starts, titles)]
    return validate_chapters(chapters, lines, duration)


def validate_clips(clips, lines, duration):
    out = []
    for c in clips or []:
        try:
            a, b = float(c.get("start")), float(c.get("end"))
        except (TypeError, ValueError):
            continue
        a, b = max(0.0, a), min(duration, b)
        if b - a < 8:
            continue
        if b - a > 90:
            b = a + 60
        # inicio y fin en límites de frase reales
        if lines:
            a = min((l["s"] for l in lines), key=lambda x: abs(x - a))
            b = min((l["e"] for l in lines), key=lambda x: abs(x - b))
            if b - a < 8:
                continue
        out.append({"start": round(a, 1), "end": round(b, 1), "hook": str(c.get("hook") or "")[:120],
                    "why": str(c.get("why") or "")[:200]})
    return out[:5]


def build_cards(data, nets, chapters, chapters_note):
    """Convierte la respuesta de la IA en tarjetas validadas para el panel y el .txt."""
    cards, issues = [], []
    raw = data.get("networks") or {}
    for n in nets:
        src = raw.get(n) or raw.get(NETWORKS[n]["label"]) or {}
        secs = []
        for key, title, kind, limit, _ in FIELDS[n]:
            val = src.get(key)
            if kind == "variants":
                items = val if isinstance(val, list) else ([val] if val else [])
                items = [str(x).strip() for x in items if str(x).strip()][:3]
                if any(len(x) > limit for x in items):
                    issues.append(f"{NETWORKS[n]['label']} · {title}: una opción pasaba de {limit} caracteres y se recortó")
                items = [_cut(x, limit) for x in items]
                if items:
                    secs.append({"key": key, "title": title, "kind": "variants", "items": items, "limit": limit})
            elif kind == "hashtags":
                items = _clean_hashtags(val if isinstance(val, list) else str(val or "").split(), NETWORKS[n]["hashtags"])
                if items:
                    secs.append({"key": key, "title": title + f" (máx. {NETWORKS[n]['hashtags']})", "kind": "text",
                                 "content": " ".join(items), "limit": 0})
            elif kind == "tags":
                items = _clean_tags(val if isinstance(val, list) else str(val or "").split(","), limit)
                if items:
                    secs.append({"key": key, "title": title, "kind": "text", "content": ", ".join(items), "limit": 500})
            else:
                text = str(val or "").strip()
                if not text:
                    continue
                if n == "youtube" and key == "description":
                    if chapters:
                        text += "\n\n⏱️ Capítulos\n" + "\n".join(f"{fmt_time(c['start'])} {c['title']}" for c in chapters)
                    tags = _clean_hashtags(src.get("hashtags"), NETWORKS[n]["hashtags"])
                    if tags:
                        text += "\n\n" + " ".join(tags)
                    limit = 5000
                if n in ("instagram", "tiktok", "linkedin", "facebook") and key in ("caption", "post"):
                    tags = _clean_hashtags(src.get("hashtags"), NETWORKS[n]["hashtags"])
                    if tags and not any(t in text for t in tags):
                        text += "\n\n" + " ".join(tags)
                if len(text) > limit:
                    issues.append(f"{NETWORKS[n]['label']} · {title}: se recortó a {limit} caracteres")
                secs.append({"key": key, "title": title, "kind": "text", "content": _cut(text, limit), "limit": limit})
        if n == "youtube" and chapters_note:
            secs.append({"key": "chapters_note", "title": "Capítulos", "kind": "note", "content": chapters_note})
        cards.append({"network": n, "label": NETWORKS[n]["label"], "icon": NETWORKS[n]["icon"], "sections": secs})
    return cards, issues


# ======================================================================== guardar
def save_txt(kit):
    os.makedirs(OUT_ROOT, exist_ok=True)
    path = os.path.join(OUT_ROOT, f"{slug(kit['meta']['name'])}_{kit['id'][-6:]}.txt")
    rows = [f"KIT DE PUBLICACIÓN · {kit['meta']['name']} · {fmt_time(kit['meta']['duration'])}",
            f"Tema: {kit.get('main_topic', '')}", f"Resumen: {kit.get('summary', '')}",
            f"Palabras clave: {', '.join(kit.get('keywords') or [])}", ""]
    for card in kit["cards"]:
        rows.append("=" * 60)
        rows.append(card["label"].upper())
        rows.append("=" * 60)
        for s in card["sections"]:
            rows.append(f"\n## {s['title']}")
            if s["kind"] == "variants":
                rows += [f"  {i + 1}. {v}" for i, v in enumerate(s["items"])]
            else:
                rows.append(s["content"])
        rows.append("")
    if kit.get("clips"):
        rows.append("=" * 60)
        rows.append("IDEAS DE CLIPS (Shorts / Reels / TikTok)")
        rows.append("=" * 60)
        for c in kit["clips"]:
            rows.append(f"{fmt_time(c['start'])} - {fmt_time(c['end'])} · {c['hook']}\n   {c['why']}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    return path


def save_kit(kit):
    os.makedirs(KITS_DIR, exist_ok=True)
    with open(os.path.join(KITS_DIR, kit["id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(kit, f, ensure_ascii=False)
    # se conservan solo los 30 kits más recientes
    try:
        files = sorted((os.path.join(KITS_DIR, x) for x in os.listdir(KITS_DIR) if x.endswith(".json")),
                       key=os.path.getmtime)
        for old in files[:-30]:
            os.remove(old)
    except Exception:
        pass


def load_kit(kit_id):
    kit_id = re.sub(r"[^\w-]", "", kit_id or "")
    with open(os.path.join(KITS_DIR, kit_id + ".json"), "r", encoding="utf-8") as f:
        return json.load(f)


def panel_payload(kit, cards=None, mode="full"):
    return {"mode": mode, "kit_id": kit["id"], "name": kit["meta"]["name"], "duration": fmt_time(kit["meta"]["duration"]),
            "engine": kit["meta"].get("engine", ""), "main_topic": kit.get("main_topic", ""), "summary": kit.get("summary", ""),
            "keywords": kit.get("keywords") or [], "clips": [dict(c, label=f"{fmt_time(c['start'])} - {fmt_time(c['end'])}") for c in (kit.get("clips") or [])] if mode == "full" else [],
            "issues": kit.get("issues") or [], "txt": kit.get("txt", ""), "cards": cards if cards is not None else kit["cards"]}


# ======================================================================== flujo
def _read_payload(prompt):
    parts = prompt.split(" ", 2)
    arg = parts[2].strip() if len(parts) > 2 else ""
    if arg.startswith("@file:"):
        p = arg[6:].strip()
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        try:
            os.remove(p)
        except OSError:
            pass
        return data
    return {}


async def create_kit(opts, selected):
    t0 = time.time()
    nets = [n for n in (opts.get("redes") or []) if n in NETWORKS] or ["youtube", "instagram", "tiktok"]
    log("🚀 Kit de Publicación")
    log(f"   📌 Redes: {', '.join(NETWORKS[n]['label'] for n in nets)}")
    if opts.get("fuente") == "archivo" and opts.get("texto"):
        lines, timed = lines_from_text(opts["texto"])
        duration = max([l["e"] for l in lines] + [l["s"] for l in lines] + [0.0]) or 0.0
        name = opts.get("nombre") or "Video"
        engine = "transcripción subida"
        log(f"⏳ 1/3 Leyendo tu transcripción ({len(lines)} líneas{', con tiempos' if timed else ', sin tiempos'})...")
        if not timed:
            log("   ℹ️ El archivo no tiene tiempos: no habrá capítulos ni ideas de clips con minuto exacto.")
    else:
        log("⏳ 1/3 Leyendo el audio de tu secuencia editada...")
        t = time.time()
        wav, duration, name, info = await sequence_audio(opts.get("pistas") or "1")
        log(f"   🎚️ {info['clips']} clips de {info['files']} archivo(s) · pistas {', '.join('A' + str(x) for x in info['tracks'])} · "
            f"{fmt_time(duration)} · {time.time() - t:.1f}s")
        if info["missing"]:
            log(f"   ⚠️ {info['missing']} archivo(s) sin conexión no se incluyeron.")
        log("⏳ 2/3 Transcribiendo con tiempos reales...")
        t = time.time()
        lines, engine = await transcribe(wav, opts.get("transcripcion") or "auto", selected)
        timed = True
        log(f"   📝 {len(lines)} frases ({engine}) · {time.time() - t:.1f}s")
    if not lines:
        raise RuntimeError("no encontré texto en el video")
    meta = {"name": name, "duration": duration, "engine": engine}

    log("⏳ 3/3 Creando el contenido para cada red...")
    t = time.time()
    data = await ask_llm(build_prompt(meta, lines, timed, opts, nets), selected)
    chapters, note = validate_chapters(data.get("chapters"), lines, duration) if (timed and "youtube" in nets) else ([], "")
    if timed and "youtube" in nets and not chapters:
        chapters, note = await repair_chapters(lines, duration, selected)
        if chapters:
            log(f"   ⏱️ Capítulos de YouTube ajustados a sus reglas ({len(chapters)} capítulos)")
    clips = validate_clips(data.get("clips"), lines, duration) if timed else []
    cards, issues = build_cards(data, nets, chapters, note)
    kit = {"id": time.strftime("%Y%m%d%H%M%S") + "_" + hashlib.sha1(name.encode()).hexdigest()[:6],
           "meta": meta, "opts": opts, "nets": nets, "timed": timed, "lines": lines,
           "main_topic": data.get("main_topic", ""), "summary": data.get("summary", ""),
           "keywords": [str(k) for k in (data.get("keywords") or [])][:12],
           "chapters": chapters, "clips": clips, "cards": cards, "issues": issues, "raw": data.get("networks") or {}}
    kit["txt"] = save_txt(kit)
    save_kit(kit)
    log(f"   ✅ Listo en {time.time() - t0:.1f}s · guardado en {kit['txt']}")
    print("[KIT_CARDS]")
    print(json.dumps(panel_payload(kit), ensure_ascii=False))


async def regen(req, selected):
    kit = load_kit(req.get("kit_id"))
    n = req.get("network")
    if n not in kit["nets"]:
        raise RuntimeError("esa red no está en este kit")
    log(f"🔁 Regenerando {NETWORKS[n]['label']} (sin repetir la transcripción)...")
    prev = (kit.get("raw") or {}).get(n)
    data = await ask_llm(build_prompt(kit["meta"], kit["lines"], kit["timed"], kit["opts"], [n], avoid=prev), selected, 6000)
    new_cards, issues = build_cards(data, [n], kit.get("chapters") or [], "")
    kit["cards"] = [new_cards[0] if c["network"] == n else c for c in kit["cards"]]
    kit.setdefault("raw", {})[n] = (data.get("networks") or {}).get(n)
    kit["issues"] = issues
    kit["txt"] = save_txt(kit)
    save_kit(kit)
    log(f"   ✅ Nueva versión de {NETWORKS[n]['label']} · .txt actualizado")
    print("[KIT_CARDS]")
    print(json.dumps(panel_payload(kit, new_cards, mode="regen"), ensure_ascii=False))


async def run(prompt, selected=None):
    try:
        payload = _read_payload(prompt)
        if prompt.startswith("/action kit_regen"):
            await regen(payload, selected)
        else:
            await create_kit(payload, selected)
    except Exception as e:
        log(f"❌ Kit de Publicación: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
