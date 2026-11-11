import os
import sys
import warnings

# v1.1.0: salida en UTF-8 (antes el dictado perdía las tildes en Windows)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

warnings.filterwarnings("ignore")

# Make sure ffmpeg is in path for whisper
ffmpeg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "premiere-mcp-bridge", "bin")
os.environ["PATH"] += os.pathsep + ffmpeg_dir


def transcribe(audio_path):
    try:
        import whisper
        # "base" es un buen equilibrio para español
        model = whisper.load_model("base")
        result = model.transcribe(audio_path, language="es")
        print(result["text"].strip())
        return 0
    except Exception as e:
        # v1.1.0: los errores van a stderr con código 1, para que el panel no los envíe como mensaje
        print(f"Error en el dictado: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(transcribe(sys.argv[1]))
    print("Error: no se recibió el audio.", file=sys.stderr)
    sys.exit(1)
