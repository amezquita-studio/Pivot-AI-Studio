# modules/engine/transcript.py: transcripción con tiempos por palabra
# Es la base de todo el motor: silencios precisos, subtítulos, estructura, hooks, B-roll.
#
# Orden de preferencia (variable PIVOT_TRANSCRIBE = auto | api | local):
#   1. API de OpenAI (whisper-1, rápido y barato) si hay llave
#   2. faster-whisper local, si está instalado
#   3. openai-whisper local (el que ya usa el dictado)
# El resultado se guarda en caché: transcribir el mismo archivo otra vez es instantáneo.
import os

from modules.engine.media import cache_get, cache_put, extract_speech_audio, work_dir


def _norm(words):
    out = []
    for w in words:
        text = (w.get("w") or "").strip()
        if not text:
            continue
        s, e = float(w["s"]), float(w["e"])
        if e < s:
            s, e = e, s
        out.append({"w": text, "s": round(s, 3), "e": round(e, 3)})
    out.sort(key=lambda x: x["s"])
    return out


def _via_api(audio_path, language):
    from openai import OpenAI
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("sin llave de OpenAI")
    client = OpenAI(api_key=key)
    with open(audio_path, "rb") as f:
        kwargs = dict(model="whisper-1", file=f, response_format="verbose_json", timestamp_granularities=["word"])
        if language:
            kwargs["language"] = language
        r = client.audio.transcriptions.create(**kwargs)
    words = getattr(r, "words", None) or (r.get("words") if isinstance(r, dict) else None) or []
    out = []
    for w in words:
        if isinstance(w, dict):
            out.append({"w": w.get("word", ""), "s": w.get("start", 0.0), "e": w.get("end", 0.0)})
        else:
            out.append({"w": getattr(w, "word", "") or "", "s": getattr(w, "start", 0.0), "e": getattr(w, "end", 0.0)})
    return out, (getattr(r, "language", None) or language)


def _via_faster_whisper(audio_path, language):
    from faster_whisper import WhisperModel
    model = WhisperModel(os.getenv("PIVOT_WHISPER_MODEL", "small"), device="auto", compute_type="int8")
    segments, info = model.transcribe(audio_path, language=language, word_timestamps=True, vad_filter=False)
    words = []
    for seg in segments:
        for w in (seg.words or []):
            words.append({"w": w.word, "s": w.start, "e": w.end})
    return words, info.language


def _via_whisper(audio_path, language):
    import whisper
    model = whisper.load_model(os.getenv("PIVOT_WHISPER_MODEL", "base"))
    r = model.transcribe(audio_path, language=language, word_timestamps=True)
    words = []
    for seg in r.get("segments", []):
        for w in seg.get("words", []):
            words.append({"w": w["word"], "s": w["start"], "e": w["end"]})
    return words, r.get("language")


def _config_mode():
    """transcribeMode en config.json: auto | api | local."""
    try:
        import json
        from modules.engine.media import BASE_DIR
        with open(os.path.join(BASE_DIR, "config.json"), "r", encoding="utf-8") as f:
            return json.load(f).get("transcribeMode")
    except Exception:
        return None


def get_words(media_path, language=None, log=print):
    """Lista de palabras [{w, s, e}] en segundos del archivo. Lanza RuntimeError si no hay motor."""
    params = {"lang": language or "auto", "v": 1}
    cached = cache_get("words", media_path, params)
    if cached:
        return cached["words"], cached.get("engine", "cache")

    mode = (os.getenv("PIVOT_TRANSCRIBE") or _config_mode() or "auto").lower()
    # En automático, el audio solo va a la API de OpenAI si ChatGPT es la IA elegida o si
    # no hay motor local instalado (así no se envía audio a otro proveedor sin necesidad).
    if mode == "api":
        order = ["api"]
    elif mode == "local":
        order = ["faster", "whisper"]
    elif (os.getenv("PIVOT_MODEL") or "").lower() in ("chatgpt", "openai", "gpt"):
        order = ["api", "faster", "whisper"]
    else:
        order = ["faster", "whisper", "api"]
    tmp = work_dir()
    try:
        return _transcribe_with(order, media_path, tmp, language, params, log)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def _transcribe_with(order, media_path, tmp, language, params, log):
    audio = extract_speech_audio(media_path, os.path.join(tmp, "voz.mp3"))
    errors = []
    for eng in order:
        try:
            if eng == "api":
                if os.path.getsize(audio) > 24 * 1024 * 1024:
                    raise RuntimeError("audio de más de 25 MB para la API")
                log("   🗣️ Transcribiendo con la API de OpenAI (palabra por palabra)...")
                words, lang = _via_api(audio, language)
            elif eng == "faster":
                log("   🗣️ Transcribiendo localmente con faster-whisper...")
                words, lang = _via_faster_whisper(audio, language)
            else:
                log("   🗣️ Transcribiendo localmente con Whisper (puede tardar)...")
                words, lang = _via_whisper(audio, language)
            words = _norm(words)
            cache_put("words", media_path, params, {"words": words, "engine": eng, "language": lang})
            return words, eng
        except ImportError:
            errors.append(f"{eng}: no instalado")
        except Exception as e:
            errors.append(f"{eng}: {e}")
    if errors and all("no instalado" in e for e in errors):
        raise RuntimeError("la transcripción local (Whisper) no está instalada. Agrega la llave de Gemini o de OpenAI en Ajustes API "
                           "y elige esa opción en Transcripción")
    raise RuntimeError("No se pudo transcribir (" + "; ".join(errors) + ")")


# Muletillas puras (no incluye palabras con significado como "este" o "bueno")
FILLERS = {"eh", "ehh", "ehm", "em", "emm", "mm", "mmm", "hmm", "mhm", "um", "umm", "uh", "uhm", "ah", "ahh"}


def is_filler(word):
    t = "".join(ch for ch in word.lower() if ch.isalpha())
    return t in FILLERS
