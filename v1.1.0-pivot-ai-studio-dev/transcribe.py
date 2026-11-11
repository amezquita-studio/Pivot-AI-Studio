import os
import subprocess
import sys
import warnings

# v1.1.0: salida en UTF-8 (antes el dictado perdía las tildes en Windows)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

warnings.filterwarnings("ignore")

BASE = os.path.dirname(os.path.abspath(__file__))
# Make sure ffmpeg is in path for whisper
ffmpeg_dir = os.path.join(BASE, "premiere-mcp-bridge", "bin")
os.environ["PATH"] += os.pathsep + ffmpeg_dir
sys.path.insert(0, BASE)


def _ffmpeg():
    exe = os.path.join(ffmpeg_dir, "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    return exe if os.path.exists(exe) else "ffmpeg"


def _to_mp3(audio_path):
    """El micrófono del panel graba .webm; las APIs aceptan mejor mp3."""
    out = os.path.splitext(audio_path)[0] + ".mp3"
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", audio_path, "-ac", "1", "-ar", "16000", "-b:a", "48k", out],
                   check=True, capture_output=True, timeout=120, **flags)
    return out


def _via_openai(mp3):
    from modules.config import openai_client
    if not openai_client:
        raise RuntimeError("sin llave de OpenAI")
    with open(mp3, "rb") as f:
        r = openai_client.audio.transcriptions.create(model="whisper-1", file=f)
    return (getattr(r, "text", None) or "").strip()


def _via_gemini(mp3):
    import asyncio
    from modules.config import gemini_client
    if not gemini_client:
        raise RuntimeError("sin llave de Gemini")
    from google.genai import types
    from modules import llm

    async def go():
        with open(mp3, "rb") as f:
            part = types.Part.from_bytes(data=f.read(), mime_type="audio/mp3")
        r = await llm.gemini_call(llm.model_name("gemini", "fast"), contents=[
            part, "Transcribe exactamente lo que dice este audio, en su idioma original. Devuelve solo el texto, sin comillas ni comentarios."])
        return (r.text or "").strip()
    import contextlib
    with contextlib.redirect_stdout(sys.stderr):  # los avisos no deben mezclarse con el texto dictado
        return asyncio.run(go())


def _via_local(audio_path):
    import whisper
    # "base" es un buen equilibrio para español
    model = whisper.load_model("base")
    result = model.transcribe(audio_path)
    return result["text"].strip()


def transcribe(audio_path):
    """Dictado: API de OpenAI (rápida) > Gemini > Whisper local (sin internet, más lento)."""
    errors = []
    mp3 = None
    try:
        mp3 = _to_mp3(audio_path)
    except Exception as e:
        errors.append(f"conversión: {e}")
    for name, fn, arg in (("OpenAI", _via_openai, mp3), ("Gemini", _via_gemini, mp3), ("Whisper local", _via_local, audio_path)):
        if arg is None:
            continue
        try:
            text = fn(arg)
            if text:
                print(text)
                return 0
            errors.append(f"{name}: no se entendió voz")
        except ImportError:
            errors.append(f"{name}: no instalado")
        except Exception as e:
            msg = str(e)
            if "sin llave" not in msg:
                errors.append(f"{name}: {msg[:160]}")
    if mp3:
        try:
            os.remove(mp3)
        except OSError:
            pass
    # v1.1.0: los errores van a stderr con código 1, para que el panel no los envíe como mensaje
    print("No pude transcribir el dictado. " + ("; ".join(errors) or "Agrega una llave de OpenAI o Gemini en Ajustes API."), file=sys.stderr)
    return 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        code = transcribe(sys.argv[1])
        try:
            mp3 = os.path.splitext(sys.argv[1])[0] + ".mp3"
            if os.path.exists(mp3):
                os.remove(mp3)
        except OSError:
            pass
        sys.exit(code)
    print("Error: no se recibió el audio.", file=sys.stderr)
    sys.exit(1)
