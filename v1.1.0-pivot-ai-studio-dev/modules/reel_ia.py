# modules/reel_ia.py: Crear Reel con IA v2 (v1.1.0)
#
# A partir de un guion, un tema o unas especificaciones crea un reel vertical completo:
#   1. Guion por escenas (la IA elegida en el panel; Claude o Gemini)       40 a 60 s
#   2. Voz con pausas dramáticas, una toma por escena (Gemini TTS / ElevenLabs)
#   3. Un visual por escena, sincronizado con lo que se dice en ese momento:
#        video IA (Gemini Omni) o imagen IA animada (Gemini Image), y como respaldo
#        o por elección, recursos gratis de Pexels, Pixabay, Freepik y Openverse
#   4. Música instrumental (Lyria; respaldo Freesound/Openverse) que baja sola cuando habla la voz
#   5. Título animado al inicio
#   6. Todo se ensambla en una secuencia nueva 1080x1920 (FCP XML, una sola importación)
#
# Entrada: /action crear_reel_v2 @file:<ruta a un JSON con las opciones del formulario>
import asyncio
import base64
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from xml.sax.saxutils import escape

import requests

from modules.config import BASE_DIR, gemini_key, eleven_key

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
W, H, FPS = 1080, 1920, 30
MIN_DUR, MAX_DUR, TARGET_DUR = 40.0, 60.0, 50.0

# Modelos (se pueden cambiar en config.json sin tocar código)
MODELS = {
    "tts": ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview"],
    "tts_legacy": "gemini-2.5-flash-preview-tts",
    "image": ["gemini-3.1-flash-image", "gemini-2.5-flash-image"],
    "video": "gemini-omni-1.1-flash",
    "music": ["lyria-3.5", "lyria-3-clip-preview"],
}

VOICES = {
    "femenino": ["Kore", "Aoede", "Leda"],
    "masculino": ["Charon", "Orus", "Fenrir", "Puck"],
}
ELEVEN_VOICES = {"femenino": "21m00Tcm4TlvDq8ikWAM", "masculino": "ErXwobaYiN019PkySvjV"}


def log(msg):
    print(msg, flush=True)


def _cfg():
    try:
        with open(os.path.join(BASE_DIR, "config.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _model(kind):
    cfg = _cfg()
    over = cfg.get({"tts": "reelTtsModel", "image": "reelImageModel", "video": "reelVideoModel",
                    "music": "reelMusicModel"}.get(kind, ""), "")
    base = MODELS[kind]
    if over:
        return [over] + [m for m in (base if isinstance(base, list) else [base]) if m != over]
    return base if isinstance(base, list) else [base]


# ======================================================================== utilidades
def ffmpeg_bin():
    from modules.engine.media import ffmpeg_path
    return ffmpeg_path()


def ff(args, timeout=600):
    cmd = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", "-v", "error"] + [str(a) for a in args]
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                       timeout=timeout, **kw)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg: " + r.stderr.decode("utf-8", "replace").strip()[-300:])


_DUR_RE = re.compile(r"Duration:\s*(\d+):(\d{2}):([\d.]+)")


def media_info(path):
    """(duración en s, ancho, alto, tiene_audio) leyendo la salida de ffmpeg -i."""
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", path], stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=60, **kw)
    err = r.stderr.decode("utf-8", "replace")
    m = _DUR_RE.search(err)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    wm = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    w, h = (int(wm.group(1)), int(wm.group(2))) if wm else (0, 0)
    return dur, w, h, ("Audio:" in err)


def slug(text, default="reel"):
    s = re.sub(r"[^\w\s-]", "", (text or "").lower()).strip()
    s = re.sub(r"\s+", "_", s)[:40]
    return s or default


def _b64(data):
    return base64.b64decode(data) if isinstance(data, str) else data


def _find_media(obj, kinds):
    """Busca en una respuesta de la API el primer bloque base64 de audio/video/imagen."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            t = str(o.get("type") or o.get("mime_type") or o.get("mimeType") or "")
            if o.get("data") and any(k in t for k in kinds):
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(obj)
    return found[-1] if found else None


class Gemini:
    """Llamadas REST a la API de Gemini (no dependen de la versión del SDK instalada)."""

    def __init__(self, key):
        self.key = key
        self.s = requests.Session()

    def post(self, path, body, timeout=180):
        r = self.s.post(f"{GEMINI_BASE}/{path}", json=body, timeout=timeout,
                        headers={"x-goog-api-key": self.key, "Content-Type": "application/json"})
        if r.status_code == 429:
            raise RuntimeError("sin cuota o créditos (429)")
        if r.status_code in (401, 403):
            raise RuntimeError(f"la llave de Gemini no tiene acceso ({r.status_code})")
        if r.status_code == 404:
            raise RuntimeError("modelo no disponible (404)")
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message", "")
            except Exception:
                msg = r.text[:200]
            raise RuntimeError(f"error {r.status_code}: {msg[:160]}")
        return r.json()

    def interaction(self, body, timeout=300):
        return self.post("interactions", body, timeout=timeout)

    def download_uri(self, uri, dest):
        r = self.s.get(uri, headers={"x-goog-api-key": self.key}, timeout=300, stream=True)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)


# ======================================================================== 1. guion
SCRIPT_PROMPT = """Eres guionista y director de reels virales (TikTok, Reels, Shorts).

PEDIDO DEL USUARIO:
\"\"\"{texto}\"\"\"

{modo_txt}
Estilo de voz deseado: {voz_estilo}
Estilo visual deseado: {visual_estilo}
Estilo de música deseado: {musica_estilo}

REGLAS:
1. La narración completa debe durar entre {min_s} y {max_s} segundos hablada con calma: entre {min_w} y {max_w} palabras en total.
2. Escribe en el mismo idioma del pedido. Gancho poderoso en la primera escena (primeros 3 segundos), desarrollo con ritmo y un cierre memorable.
3. Divide la narración en 8 a 12 escenas. Cada escena es una idea visual distinta de 1 o 2 frases (3 a 7 segundos).
   Cuando la narración cambie de tema visual (por ejemplo empieza a hablar del fondo del mar), empieza una escena nueva.
4. Pausas dramáticas: dentro del texto usa las etiquetas <short pause> y <long pause> donde un narrador profesional respiraría o crearía tensión. No abuses: 1 o 2 por escena como máximo. "pause_after" es el silencio en segundos después de la escena (0 a 1.2; más largo tras una revelación).
5. "visual_prompt": en inglés, 25 a 45 palabras, describe exactamente lo que se ve EN ESE MOMENTO de la narración, plano vertical 9:16, sin texto ni letras en la imagen, sin marcas reales ni personas famosas.
6. "stock_query": 2 a 4 palabras en inglés para buscar ese mismo plano en bancos de video y fotos (cosas concretas y visibles, no ideas abstractas).
7. "motion": movimiento de cámara sugerido: zoom_in, zoom_out, pan_left, pan_right o pan_up.
8. "title": título corto y potente para mostrar en pantalla al inicio (máximo 40 caracteres, sin emojis).
9. "music_prompt": en inglés, describe una pista INSTRUMENTAL (sin voces) que acompañe el tono: género, instrumentos, tempo, emoción y cómo evoluciona.
10. "music_query": 1 a 3 palabras en inglés para buscar música libre parecida.
11. "voice_style": en inglés, una dirección de actuación para el narrador (emoción, ritmo, intensidad).
12. "visual_style": en inglés, estilo visual común para TODAS las escenas (iluminación, paleta, tipo de lente), para que el reel se vea coherente.

Responde ÚNICAMENTE con este JSON:
{{"title": "...", "voice_style": "...", "visual_style": "...", "music_prompt": "...", "music_query": "...",
  "scenes": [{{"text": "...", "pause_after": 0.4, "visual_prompt": "...", "stock_query": "...", "motion": "zoom_in"}}]}}
"""


def _words(text):
    return len(re.sub(r"<[^>]+>", " ", text or "").split())


async def write_script(opts, selected, ratio_hint=None, previous=None):
    from modules import llm
    from modules.utils import extract_json
    texto = opts["texto"].strip()
    looks_like_script = _words(texto) >= 60 or opts.get("modo") == "guion"
    if opts.get("modo") == "tema":
        looks_like_script = False
    if looks_like_script:
        modo_txt = ("El usuario dio un GUION. Respeta sus palabras y su orden: solo divídelo en escenas y añade las "
                    "pausas. Si no cabe en el tiempo, recórtalo lo mínimo; si es muy corto, amplíalo con su mismo tono.")
    else:
        modo_txt = "El usuario dio un TEMA o unas especificaciones. Escribe un guion original, preciso y atrapante."
    min_w, max_w = 95, 130
    if ratio_hint:
        modo_txt += (f"\n\nAJUSTE DE DURACIÓN: la versión anterior duró {ratio_hint[0]:.0f} s y debe durar entre "
                     f"{MIN_DUR:.0f} y {MAX_DUR:.0f} s. Reescríbela con unas {ratio_hint[1]} palabras manteniendo "
                     f"el mismo contenido. Versión anterior:\n{json.dumps(previous, ensure_ascii=False)[:6000]}")
    prompt = SCRIPT_PROMPT.format(
        texto=texto[:6000], modo_txt=modo_txt, voz_estilo=opts.get("voz_estilo") or "natural y cautivador",
        visual_estilo=opts.get("visual_estilo") or "cinematográfico", musica_estilo=opts.get("musica_estilo") or "acorde al tema",
        min_s=int(MIN_DUR), max_s=int(MAX_DUR), min_w=min_w, max_w=max_w)

    class _Cfg:  # pide JSON a cualquier proveedor
        response_mime_type = "application/json"
    cfg = None
    try:
        from google.genai import types as gt
        cfg = gt.GenerateContentConfig(response_mime_type="application/json")
    except Exception:
        cfg = _Cfg()
    resp = await llm.generate([prompt], selected=selected, task="smart", config=cfg, max_tokens=8000)
    data = extract_json(resp.text)
    scenes = [s for s in (data.get("scenes") or []) if (s.get("text") or "").strip()]
    if not scenes:
        raise RuntimeError("la IA no devolvió escenas")
    for s in scenes:
        try:
            s["pause_after"] = max(0.0, min(1.5, float(s.get("pause_after") or 0.3)))
        except (TypeError, ValueError):
            s["pause_after"] = 0.3
        s["visual_prompt"] = s.get("visual_prompt") or s["text"]
        s["stock_query"] = s.get("stock_query") or " ".join(s["visual_prompt"].split()[:3])
        if s.get("motion") not in ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up"):
            s["motion"] = random.choice(["zoom_in", "zoom_out", "pan_left", "pan_right"])
    data["scenes"] = scenes
    data["title"] = (data.get("title") or "Reel IA").strip()[:60]
    return data


# ======================================================================== 2. voz
PAUSE_TAG = re.compile(r"<\s*(short|long)\s*pause\s*>", re.I)


def _plain_text(text):
    """Para motores sin etiquetas: <short pause> -> '...' y <long pause> -> '.....'."""
    return PAUSE_TAG.sub(lambda m: "..." if m.group(1).lower() == "short" else ".....", text)


def _tts_gemini_new(g, model, text, voice, style):
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [{
            "type": "text", "text": text,
            "annotations": [{"type": "speech_metadata", "style": style}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    res = g.interaction(body, timeout=180)
    blk = _find_media(res, ("audio",))
    if not blk:
        raise RuntimeError("no devolvió audio")
    return _b64(blk["data"]), "wav"


def _tts_gemini_legacy(g, model, text, voice, style):
    body = {
        "contents": [{"parts": [{"text": f"Read aloud with this direction: {style}. Respect the pauses marked with '...'.\n\n{_plain_text(text)}"}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}},
    }
    res = g.post(f"models/{model}:generateContent", body, timeout=180)
    blk = _find_media(res, ("audio",))
    if not blk:
        raise RuntimeError("no devolvió audio")
    return _b64(blk["data"]), "pcm24"


def _tts_eleven(text, gender):
    vid = ELEVEN_VOICES.get(gender, ELEVEN_VOICES["femenino"])
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}",
                      headers={"xi-api-key": eleven_key, "Content-Type": "application/json"},
                      json={"text": _plain_text(text), "model_id": "eleven_multilingual_v2",
                            "voice_settings": {"stability": 0.35, "similarity_boost": 0.85, "style": 0.5,
                                               "use_speaker_boost": True}}, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"ElevenLabs error {r.status_code}")
    return r.content, "mp3"


class Voice:
    def __init__(self, g, opts, style):
        self.g = g
        self.gender = opts.get("voz_genero") or "femenino"
        pref = opts.get("voz_nombre") or ""
        pool = VOICES.get(self.gender, VOICES["femenino"])
        self.voice = pref if pref and pref != "auto" else pool[0]
        self.style = style
        self.engine = None  # se fija con la primera escena para que todas suenen igual

    def _engines(self):
        out = []
        if eleven_key and (self.engine in (None, "eleven")):
            out.append("eleven")
        if self.g:
            out += [("new", m) for m in _model("tts")] + [("legacy", MODELS["tts_legacy"])]
        if self.engine and self.engine != "eleven":
            out = [e for e in out if e == self.engine] + [e for e in out if e != self.engine]
        return out

    def speak(self, text, dest_wav):
        errors = []
        for eng in self._engines():
            try:
                if eng == "eleven":
                    data, fmt = _tts_eleven(text, self.gender)
                elif eng[0] == "new":
                    data, fmt = _tts_gemini_new(self.g, eng[1], text, self.voice, self.style)
                else:
                    data, fmt = _tts_gemini_legacy(self.g, eng[1], text, self.voice, self.style)
                raw = dest_wav + ".src"
                with open(raw, "wb") as f:
                    f.write(data)
                pre = ["-f", "s16le", "-ar", "24000", "-ac", "1"] if fmt == "pcm24" else []
                # Sin silencios largos al principio ni al final de cada toma (las pausas las ponemos nosotros)
                ff(pre + ["-i", raw, "-af",
                          "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
                          "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse",
                          "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", dest_wav])
                os.remove(raw)
                if self.engine is None:
                    self.engine = eng
                return eng
            except Exception as e:
                errors.append(f"{eng if isinstance(eng, str) else eng[1]}: {str(e)[:90]}")
        raise RuntimeError("no se pudo generar la voz (" + "; ".join(errors[-3:]) + ")")


# ======================================================================== 3. visuales
def _image_ai(g, prompt, dest):
    errors = []
    for model in _model("image"):
        try:
            body = {"contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16"}}}
            res = g.post(f"models/{model}:generateContent", body, timeout=180)
            blk = _find_media(res, ("image",))
            if blk:
                with open(dest, "wb") as f:
                    f.write(_b64(blk["data"]))
                return model
            errors.append(f"{model}: sin imagen")
        except Exception as e:
            errors.append(f"{model}: {str(e)[:80]}")
    raise RuntimeError("; ".join(errors))


def _video_ai(g, prompt, dest):
    model = _model("video")[0]
    body = {"model": model,
            "input": prompt + " Vertical 9:16 shot, smooth cinematic camera movement. No dialogue, no narration, no music, no text on screen.",
            "response_format": {"type": "video", "aspect_ratio": "9:16", "resolution": "720p"}}
    res = g.interaction(body, timeout=420)
    blk = _find_media(res, ("video",))
    if blk:
        with open(dest, "wb") as f:
            f.write(_b64(blk["data"]))
        return model
    uri = None

    def walk(o):
        nonlocal uri
        if isinstance(o, dict):
            if isinstance(o.get("uri"), str) and not uri:
                uri = o["uri"]
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(res)
    if uri:
        g.download_uri(uri, dest)
        return model
    raise RuntimeError("no devolvió video")


class Stock:
    """Busca y descarga recursos libres reutilizando el buscador de Pivot (modules/stock.py)."""

    def __init__(self):
        from modules import stock
        self.stock = stock
        self.keys = stock.load_keys(BASE_DIR)
        self.used = set()
        self.credits = []

    def providers(self, kind):
        order = ["pexels", "pixabay", "freepik"] + (["openverse"] if kind == "photo" else [])
        out = []
        for p in order:
            info = self.stock.PROVIDERS[p]
            if kind in info["types"] and (not info["key"] or self.keys.get(info["key"])):
                out.append(p)
        return out

    def find(self, query, kind, min_dur=0.0):
        last = None
        for prov in self.providers(kind):
            try:
                res = self.stock.search(prov, query, kind, 1, "portrait", "free", self.keys)["results"]
            except Exception as e:
                last = e
                continue
            res = [r for r in res if r["id"] not in self.used and not r.get("premium")]
            if kind == "video":
                res.sort(key=lambda r: (0 if (r.get("duration") or 0) >= min_dur else 1,
                                        0 if (r.get("height") or 0) >= (r.get("width") or 1) else 1))
            if res:
                return res[0]
        if last:
            raise RuntimeError(str(last))
        return None

    def download(self, item, dest_base):
        d = item.get("download") or {}
        if d.get("api") == "freepik":
            url, _ = self.stock.freepik_download_url(self.keys.get("freepikAPI", ""), d.get("kind"), d.get("id"))
        else:
            url = d.get("url")
        ext = item.get("ext") or ("mp4" if item.get("type") == "video" else "jpg")
        dest = f"{dest_base}.{ext}"
        with requests.get(url, stream=True, timeout=180, headers={"User-Agent": self.stock.UA}) as r:
            r.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    f.write(chunk)
        self.used.add(item["id"])
        self.credits.append(item)
        return dest


def render_image_clip(src, dest, dur, motion):
    """Imagen -> clip 1080x1920 con movimiento suave (efecto Ken Burns)."""
    frames = max(1, int(round(dur * FPS)))
    z = {"zoom_in": f"1+0.12*on/{frames}", "zoom_out": f"1.12-0.12*on/{frames}"}.get(motion, "1.12")
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "pan_left":
        cx = f"(iw-iw/zoom)*(1-on/{frames})"
    elif motion == "pan_right":
        cx = f"(iw-iw/zoom)*on/{frames}"
    elif motion == "pan_up":
        cy = f"(ih-ih/zoom)*(1-on/{frames})"
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},setsar=1,"
          f"zoompan=z='{z}':x='{cx}':y='{cy}':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p")
    ff(["-loop", "1", "-i", src, "-vf", vf, "-frames:v", frames, "-r", FPS, "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "18", "-an", dest], timeout=600)


def render_video_clip(src, dest, dur):
    """Video -> clip 1080x1920 sin audio con la duración exacta de la escena."""
    sdur, _, _, _ = media_info(src)
    chain = []
    if sdur and sdur < dur:
        factor = min(dur / sdur, 1.6)  # cámara lenta suave; el resto se completa con el último frame
        chain.append(f"setpts={factor:.4f}*PTS")
        chain.append(f"tpad=stop_mode=clone:stop_duration={dur:.3f}")
    chain += [f"scale={W}:{H}:force_original_aspect_ratio=increase", f"crop={W}:{H}", "setsar=1", f"fps={FPS}",
              "format=yuv420p"]
    start = max(0.0, min((sdur - dur) * 0.3, 2.0)) if sdur and sdur > dur + 1 else 0.0
    ff((["-ss", f"{start:.3f}"] if start else []) + ["-i", src, "-vf", ",".join(chain), "-t", f"{dur:.3f}", "-r", FPS,
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an", dest], timeout=600)


# ======================================================================== 4. música
def _music_ai(g, prompt, dur, dest):
    errors = []
    for model in _model("music"):
        try:
            body = {"model": model, "input": f"{prompt} Instrumental only, no vocals. Around {int(dur) + 5} seconds long, with a clear intro and a natural ending."}
            if model != "lyria-3-clip-preview":
                body["response_format"] = {"type": "audio"}
            res = g.interaction(body, timeout=300)
            blk = _find_media(res, ("audio",))
            if blk:
                with open(dest, "wb") as f:
                    f.write(_b64(blk["data"]))
                return model
            errors.append(f"{model}: sin audio")
        except Exception as e:
            errors.append(f"{model}: {str(e)[:80]}")
    raise RuntimeError("; ".join(errors))


def _music_stock(stock, query, dest_base):
    from modules import stock as st
    for prov in (["freesound"] if stock.keys.get("freesoundAPI") else []) + ["openverse"]:
        try:
            res = st.search(prov, f"{query} music", "audio", 1, "", "", stock.keys)["results"]
        except Exception:
            continue
        res = [r for r in res if (r.get("duration") or 0) >= 25 and "NC" not in (r.get("license") or "")]
        if res:
            res.sort(key=lambda r: -(r.get("duration") or 0))
            return stock.download(res[0], dest_base)
    return None


def finish_music(src, voice_wav, total, dest):
    """Música al largo del reel, con entrada/salida suave y bajando cuando habla la voz."""
    fade_out = max(0.0, total - 2.5)
    ff(["-stream_loop", "-1", "-i", src, "-i", voice_wav, "-filter_complex",
        f"[0:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
        f"loudnorm=I=-22:TP=-2:LRA=11,afade=t=in:d=0.6,afade=t=out:st={fade_out:.3f}:d=2.5[m];"
        f"[1:a]aresample=48000,aformat=channel_layouts=stereo[v];"
        f"[m][v]sidechaincompress=threshold=0.04:ratio=6:attack=30:release=450:makeup=1[out]",
        "-map", "[out]", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", "-ar", "48000", dest])


# ======================================================================== 5. título
def _font(size):
    from PIL import ImageFont
    cands = ["C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    for c in cands:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_title(title, dest_mov, dur):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = 92
    words = title.upper().split()
    while True:
        font = _font(size)
        lines, cur = [], ""
        for w in words:
            test = (cur + " " + w).strip()
            if d.textlength(test, font=font) <= W - 160 or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= 3 or size <= 56:
            break
        size -= 8
    lh = int(size * 1.18)
    block_h = lh * len(lines)
    top = int(H * 0.16)
    pad = 34
    maxw = max(d.textlength(l, font=font) for l in lines)
    d.rounded_rectangle([(W - maxw) / 2 - pad, top - pad, (W + maxw) / 2 + pad, top + block_h + pad * 0.6],
                        radius=28, fill=(10, 10, 14, 150))
    for i, l in enumerate(lines):
        tw = d.textlength(l, font=font)
        d.text(((W - tw) / 2, top + i * lh), l, font=font, fill=(255, 255, 255, 255),
               stroke_width=max(2, size // 22), stroke_fill=(0, 0, 0, 255))
    png = dest_mov[:-4] + ".png"
    img.save(png)
    fo = max(0.0, dur - 0.35)
    ff(["-loop", "1", "-i", png, "-vf", f"format=rgba,fade=t=in:st=0:d=0.3:alpha=1,fade=t=out:st={fo:.3f}:d=0.35:alpha=1",
        "-t", f"{dur:.3f}", "-r", FPS, "-c:v", "png", "-pix_fmt", "rgba", dest_mov])


# ======================================================================== 6. ensamblado (FCP XML)
def _pathurl(p):
    p = os.path.abspath(p).replace("\\", "/")
    if not p.startswith("/"):
        p = "/" + p
    return "file://localhost" + urllib.parse.quote(p, safe="/:")


def _rate():
    return f"<rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate>"


class XmlBuilder:
    def __init__(self, name):
        self.name = name
        self.files = {}
        self.n = 0

    def _file(self, path, frames, kind):
        if path in self.files:
            return f'<file id="{self.files[path]}"/>'
        fid = f"file-{len(self.files) + 1}"
        self.files[path] = fid
        media = ""
        if kind == "video":
            media = (f"<video><samplecharacteristics>{_rate()}<width>{W}</width><height>{H}</height>"
                     f"<anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio>"
                     f"<fielddominance>none</fielddominance></samplecharacteristics></video>")
        else:
            media = ("<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate>"
                     "</samplecharacteristics><channelcount>2</channelcount></audio>")
        return (f'<file id="{fid}"><name>{escape(os.path.basename(path))}</name><pathurl>{escape(_pathurl(path))}</pathurl>'
                f"{_rate()}<duration>{frames}</duration><media>{media}</media></file>")

    def clip(self, path, start, end, frames, kind, src_track=None, links=None, cid=None):
        self.n += 1
        cid = cid or f"clipitem-{self.n}"
        extra = ""
        if kind == "audio":
            extra = f"<sourcetrack><mediatype>audio</mediatype><trackindex>{src_track}</trackindex></sourcetrack>"
            for lid, ti in (links or []):
                extra += (f"<link><linkclipref>{lid}</linkclipref><mediatype>audio</mediatype>"
                          f"<trackindex>{ti}</trackindex><clipindex>1</clipindex><groupindex>1</groupindex></link>")
        attr = ' premiereChannelType="stereo"' if kind == "audio" else ""
        return (f'<clipitem id="{cid}"{attr}><name>{escape(os.path.basename(path))}</name><enabled>TRUE</enabled>'
                f"<duration>{frames}</duration>{_rate()}<start>{start}</start><end>{end}</end><in>0</in>"
                f"<out>{end - start}</out>{self._file(path, frames, kind)}{extra}</clipitem>")

    def stereo_tracks(self, path, start, frames, base):
        """Una pista estéreo de Premiere = dos <track> 'explotadas' con clips enlazados."""
        a, b = f"clipitem-a{base}L", f"clipitem-a{base}R"
        links = [(a, 2 * base - 1), (b, 2 * base)]
        out = ""
        for i, cid in enumerate((a, b)):
            clip = self.clip(path, start, start + frames, frames, "audio", src_track=i + 1, links=links, cid=cid)
            out += (f'<track premiereTrackType="Stereo" currentExplodedTrackIndex="{i}" totalExplodedTrackCount="2">'
                    f"<enabled>TRUE</enabled><locked>FALSE</locked>{clip}<outputchannelindex>{i + 1}</outputchannelindex></track>")
        return out

    def build(self, v1, v2, voice, music, total_frames):
        """v1/v2: [(path, start_frame, frames)], voice/music: (path, frames) o None."""
        vt1 = "".join(self.clip(p, s, s + n, n, "video") for p, s, n in v1)
        vt2 = "".join(self.clip(p, s, s + n, n, "video") for p, s, n in v2)
        audio = ""
        if voice:
            audio += self.stereo_tracks(voice[0], 0, voice[1], 1)
        if music:
            audio += self.stereo_tracks(music[0], 0, music[1], 2)
        fmt = (f"<format><samplecharacteristics>{_rate()}<width>{W}</width><height>{H}</height>"
               f"<anamorphic>FALSE</anamorphic><pixelaspectratio>square</pixelaspectratio>"
               f"<fielddominance>none</fielddominance><colordepth>24</colordepth></samplecharacteristics></format>")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">'
                f'<sequence id="sequence-1"><name>{escape(self.name)}</name><duration>{total_frames}</duration>{_rate()}'
                f"<timecode>{_rate()}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>"
                f"<media><video>{fmt}<track>{vt1}<enabled>TRUE</enabled><locked>FALSE</locked></track>"
                f"<track>{vt2}<enabled>TRUE</enabled><locked>FALSE</locked></track></video>"
                f"<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth>"
                f"<samplerate>48000</samplerate></samplecharacteristics></format>{audio}</audio></media></sequence></xmeml>")


# ======================================================================== flujo principal
def _fmt_s(x):
    return f"{x:.1f}s"


async def create_reel(opts, selected=None):
    t0 = time.time()
    visual = "video" if opts.get("visual") == "video" else "imagenes"
    source = opts.get("fuente") or "ia"          # ia | bancos
    music_mode = opts.get("musica") or "ia"      # ia | bancos | ninguna
    if not (opts.get("texto") or "").strip():
        raise RuntimeError("escribe el guion, el tema o las especificaciones del reel")
    g = Gemini(gemini_key) if gemini_key and gemini_key != "tu_api_key_aqui" else None
    if not g and source == "ia":
        log("   ⚠️ No hay llave de Gemini: uso bancos de recursos gratis para los visuales.")
        source = "bancos"
    if not g and music_mode == "ia":
        music_mode = "bancos"
    stock = Stock()
    if source == "bancos" and not stock.providers("photo"):
        raise RuntimeError("no hay bancos de recursos disponibles; añade la llave de Pexels o Pixabay en Ajustes API")

    log("🎬 Crear Reel con IA")
    log(f"   🎨 Visual: {'video' if visual == 'video' else 'imágenes animadas'} · fuente: "
        f"{'IA con respaldo en bancos gratis' if source == 'ia' else 'bancos gratis (Pexels, Pixabay, Freepik, Openverse)'}")

    # ---------- 1. guion
    log("⏳ 1/6 Escribiendo el guion por escenas...")
    script = await write_script(opts, selected)
    words = sum(_words(s["text"]) for s in script["scenes"])
    log(f"   ✅ \"{script['title']}\" · {len(script['scenes'])} escenas · {words} palabras")

    root = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Reels IA",
                        f"{slug(script['title'])}_{time.strftime('%Y%m%d_%H%M%S')}")
    work = os.path.join(root, "_trabajo")
    os.makedirs(work, exist_ok=True)
    log(f"   📂 Carpeta: {root}")

    # ---------- 2. voz (con ajuste a 40-60 s)
    voice_style = (opts.get("voz_estilo") or "") + (". " if opts.get("voz_estilo") else "") + (script.get("voice_style") or "")
    voice = Voice(g, opts, voice_style.strip() or "engaging storyteller with dramatic pauses")
    sem = asyncio.Semaphore(3)

    async def tts_all(scenes):
        async def one(i, s):
            async with sem:
                dest = os.path.join(work, f"voz_{i:02d}.wav")
                await asyncio.to_thread(voice.speak, s["text"], dest)
                s["voice_wav"] = dest
                s["voice_dur"] = media_info(dest)[0]
        if voice.engine is None:  # la primera escena fija el motor para que todas suenen igual
            await one(0, scenes[0])
            await asyncio.gather(*(one(i, s) for i, s in enumerate(scenes) if i > 0))
        else:
            await asyncio.gather(*(one(i, s) for i, s in enumerate(scenes)))

    def total_of(scenes, tempo=1.0):
        return sum(s["voice_dur"] / tempo + s["pause_after"] for s in scenes) + 0.6

    log("⏳ 2/6 Grabando la voz con pausas dramáticas...")
    t = time.time()
    await tts_all(script["scenes"])
    total = total_of(script["scenes"])
    log(f"   🗣️ Voz lista ({voice.engine if isinstance(voice.engine, str) else voice.engine[1]}, {voice.voice}) · {_fmt_s(total)} · {_fmt_s(time.time() - t)}")
    for _attempt in range(2):
        if MIN_DUR - 5 <= total <= MAX_DUR + 5:
            break
        words = sum(_words(s["text"]) for s in script["scenes"])
        ratio = TARGET_DUR / max(total, 1)
        log(f"   ✏️ Duró {_fmt_s(total)}; ajusto el guion para quedar entre {int(MIN_DUR)} y {int(MAX_DUR)} s...")
        prev = {"title": script["title"], "scenes": [{"text": s["text"]} for s in script["scenes"]]}
        script = await write_script(opts, selected, ratio_hint=(total, int(words * ratio)), previous=prev)
        await tts_all(script["scenes"])
        total = total_of(script["scenes"])
        log(f"   🗣️ Nueva duración: {_fmt_s(total)}")
    scenes = script["scenes"]
    # Ajuste fino sin rehacer: pausas y, si hace falta, velocidad ligera (±10 %)
    tempo = 1.0
    if total < MIN_DUR:
        for s in scenes:
            s["pause_after"] = min(1.2, s["pause_after"] + 0.25)
        total = total_of(scenes)
        if total < MIN_DUR:
            tempo = max(0.88, total / MIN_DUR)
    elif total > MAX_DUR:
        for s in scenes:
            s["pause_after"] = max(0.15, s["pause_after"] * 0.6)
        total = total_of(scenes)
        if total > MAX_DUR:
            tempo = min(1.15, total / MAX_DUR)
    if tempo != 1.0:
        for s in scenes:
            out = s["voice_wav"][:-4] + "_t.wav"
            ff(["-i", s["voice_wav"], "-filter:a", f"atempo={tempo:.4f}", "-c:a", "pcm_s16le", out])
            s["voice_wav"], s["voice_dur"] = out, media_info(out)[0]
    # Tiempos de cada escena en frames (el visual cambia justo cuando cambia la idea)
    cur = 0.0
    for s in scenes:
        s["start"] = cur
        cur += s["voice_dur"] + s["pause_after"]
        s["end"] = cur
    scenes[-1]["end"] += 0.6
    total = scenes[-1]["end"]
    total_frames = int(round(total * FPS))
    if not (MIN_DUR - 0.5 <= total <= MAX_DUR + 0.5):
        log(f"   ⚠️ El reel dura {_fmt_s(total)} (fuera de 40 a 60 s). Puedes ajustar el guion y repetir.")
    # Pista de voz única: escenas + silencios
    concat_list = os.path.join(work, "voz_lista.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for i, s in enumerate(scenes):
            f.write(f"file '{s['voice_wav'].replace(chr(92), '/')}'\n")
            gap = s["end"] - s["start"] - s["voice_dur"]
            if gap > 0.01:
                sil = os.path.join(work, f"sil_{i:02d}.wav")
                ff(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{gap:.3f}", "-c:a", "pcm_s16le", sil])
                f.write(f"file '{sil.replace(chr(92), '/')}'\n")
    voice_wav = os.path.join(root, "voz.wav")
    ff(["-f", "concat", "-safe", "0", "-i", concat_list, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-t", f"{total:.3f}", voice_wav])

    # ---------- 3. visuales
    log(f"⏳ 3/6 Creando {len(scenes)} visuales sincronizados con la narración...")
    style = script.get("visual_style") or opts.get("visual_estilo") or "cinematic"
    vsem = asyncio.Semaphore(2 if (visual == "video" and source == "ia") else 3)
    stats = {}

    async def make_visual(i, s):
        async with vsem:
            dur = (int(round(s["end"] * FPS)) - int(round(s["start"] * FPS))) / FPS
            clip = os.path.join(root, f"escena_{i + 1:02d}.mp4")
            prompt = f"{s['visual_prompt']}. Style: {style}. Vertical 9:16 composition, no text, no letters, no watermark."
            plan = []
            if source == "ia":
                plan = (["video_ai"] if visual == "video" else []) + ["image_ai"] + \
                       (["video_stock"] if visual == "video" else []) + ["photo_stock"]
            else:
                plan = (["video_stock"] if visual == "video" else []) + ["photo_stock"]
            errors = []
            for step in plan:
                try:
                    base = os.path.join(work, f"src_{i + 1:02d}_{step}")
                    if step == "video_ai":
                        src = base + ".mp4"
                        await asyncio.to_thread(_video_ai, g, prompt, src)
                        await asyncio.to_thread(render_video_clip, src, clip, dur)
                        label = "video IA"
                    elif step == "image_ai":
                        src = base + ".png"
                        await asyncio.to_thread(_image_ai, g, prompt, src)
                        await asyncio.to_thread(render_image_clip, src, clip, dur, s["motion"])
                        label = "imagen IA"
                    else:
                        kind = "video" if step == "video_stock" else "photo"
                        item = await asyncio.to_thread(stock.find, s["stock_query"], kind, dur)
                        if not item:
                            raise RuntimeError(f"sin resultados para '{s['stock_query']}'")
                        src = await asyncio.to_thread(stock.download, item, base)
                        if kind == "video":
                            await asyncio.to_thread(render_video_clip, src, clip, dur)
                        else:
                            await asyncio.to_thread(render_image_clip, src, clip, dur, s["motion"])
                        label = f"{item['provider'].capitalize()} {'video' if kind == 'video' else 'foto'}"
                    s["clip"] = clip
                    stats[label] = stats.get(label, 0) + 1
                    note = f" (respaldo: {'; '.join(errors)[:90]})" if errors else ""
                    log(f"   🖼️ Escena {i + 1}/{len(scenes)} · {dur:.1f}s · {label}{note}")
                    return
                except Exception as e:
                    errors.append(f"{step}: {str(e)[:70]}")
            # Último recurso: un fondo oscuro para no romper el reel
            ff(["-f", "lavfi", "-i", f"color=c=0x101018:s={W}x{H}:r={FPS}", "-t", f"{dur:.3f}", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", clip])
            s["clip"] = clip
            log(f"   ⚠️ Escena {i + 1}: sin visual ({'; '.join(errors)[:160]}). Dejé un fondo liso para reemplazar.")

    t = time.time()
    await asyncio.gather(*(make_visual(i, s) for i, s in enumerate(scenes)))
    log(f"   ✅ Visuales: {', '.join(f'{v} {k}' for k, v in stats.items()) or 'ninguno'} · {_fmt_s(time.time() - t)}")

    # ---------- 4. música
    music_wav = None
    if music_mode != "ninguna":
        log("⏳ 4/6 Creando la música...")
        t = time.time()
        raw = None
        mprompt = (opts.get("musica_estilo") + ". " if opts.get("musica_estilo") else "") + (script.get("music_prompt") or "cinematic emotional underscore")
        if music_mode == "ia" and g:
            try:
                raw = os.path.join(work, "musica_ia.mp3")
                used = await asyncio.to_thread(_music_ai, g, mprompt, total, raw)
                log(f"   🎵 Música IA ({used})")
            except Exception as e:
                log(f"   ⚠️ Música IA no disponible ({str(e)[:100]}). Busco música libre...")
                raw = None
        if not raw:
            try:
                raw = await asyncio.to_thread(_music_stock, stock, script.get("music_query") or "cinematic", os.path.join(work, "musica_libre"))
                if raw:
                    log(f"   🎵 Música libre ({stock.credits[-1]['provider'].capitalize()}: {stock.credits[-1].get('title', '')[:50]})")
            except Exception as e:
                log(f"   ⚠️ No encontré música libre ({str(e)[:80]}).")
        if raw:
            music_wav = os.path.join(root, "musica.wav")
            await asyncio.to_thread(finish_music, raw, voice_wav, total, music_wav)
            log(f"   ✅ Música ajustada a {_fmt_s(total)}, baja sola cuando habla la voz · {_fmt_s(time.time() - t)}")
        else:
            log("   ℹ️ Sigo sin música (puedes añadirla luego en A2).")

    # ---------- 5. título
    log("⏳ 5/6 Diseñando el título...")
    title_dur = max(2.5, min(4.0, scenes[0]["end"]))
    title_mov = os.path.join(root, "titulo.mov")
    title_ok = True
    try:
        await asyncio.to_thread(render_title, script["title"], title_mov, title_dur)
    except Exception as e:
        title_ok = False
        log(f"   ⚠️ No se pudo crear el título ({str(e)[:80]}).")

    # ---------- 6. ensamblado
    log("⏳ 6/6 Ensamblando la secuencia en Premiere...")
    seq_name = f"Reel IA - {script['title']}"[:80]
    xb = XmlBuilder(seq_name)
    v1 = []
    for s in scenes:
        a, b = int(round(s["start"] * FPS)), int(round(s["end"] * FPS))
        if s == scenes[-1]:
            b = total_frames
        v1.append((s["clip"], a, b - a))
    v2 = [(title_mov, 0, int(round(title_dur * FPS)))] if title_ok else []
    xml = xb.build(v1, v2, (voice_wav, total_frames), (music_wav, total_frames) if music_wav else None, total_frames)
    xml_path = os.path.join(root, f"{slug(script['title'])}.xml")
    with open(xml_path, "w", encoding="utf-8") as f:
        f.write(xml)
    _write_extras(root, script, stock.credits)
    from modules.engine import timeline as tl
    await tl.import_sequence(xml_path)
    shutil.rmtree(work, ignore_errors=True)
    log(f"🚀 ¡Reel listo en {_fmt_s(time.time() - t0)}! Secuencia \"{seq_name}\" ({_fmt_s(total)}, 1080x1920).")
    log("   V1 escenas · V2 título · A1 voz · A2 música. Búscala en el panel Proyecto.")


def _write_extras(root, script, credits):
    with open(os.path.join(root, "guion.txt"), "w", encoding="utf-8") as f:
        f.write(script["title"] + "\n\n")
        for i, s in enumerate(script["scenes"], 1):
            f.write(f"[{s.get('start', 0):05.1f}s] Escena {i}: {_plain_text(s['text'])}\n")
            f.write(f"          Visual: {s['visual_prompt']}\n")
    if credits:
        with open(os.path.join(root, "CREDITOS.txt"), "w", encoding="utf-8") as f:
            for c in credits:
                f.write(f"{c.get('provider', '').capitalize()} · {c.get('title') or c.get('id')} · {c.get('author', '')} · "
                        f"{c.get('license', '')} · {c.get('page_url', '')}\n")


def _read_opts(prompt):
    arg = prompt.split(" ", 2)[2] if len(prompt.split(" ", 2)) > 2 else ""
    arg = arg.strip()
    if arg.startswith("@file:"):
        path = arg[6:].strip()
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        try:
            os.remove(path)
        except OSError:
            pass
        return data
    return {"texto": arg}


async def run(prompt, selected=None):
    try:
        opts = _read_opts(prompt)
        await create_reel(opts, selected)
    except Exception as e:
        log(f"❌ Crear Reel: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
