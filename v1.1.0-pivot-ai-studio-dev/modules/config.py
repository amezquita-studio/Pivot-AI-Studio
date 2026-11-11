# modules/config.py — Configuración centralizada de API Keys y clientes
import os
import sys
import json
import io

# Prevenir errores DNS por variables de proxy del entorno de Adobe CEP
for k in ["http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY", "no_proxy", "NO_PROXY"]:
    os.environ.pop(k, None)

# v1.1.0: respaldo de DNS para todos los módulos (ver modules/netfix.py)
try:
    from modules import netfix as _netfix
    _netfix.install()
except Exception:
    pass

# Forzar UTF-8 para que los emojis no crasheen en Windows
# reconfigure (en vez de reemplazar el stream) mantiene la salida línea a línea para que el panel vea el progreso
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    sys.stderr.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
except Exception:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace', line_buffering=True)

from dotenv import load_dotenv
load_dotenv()

# Leer claves desde .env
openai_key = os.getenv("OPENAI_API_KEY")
gemini_key = os.getenv("GEMINI_API_KEY")
claude_key = os.getenv("ANTHROPIC_API_KEY")
eleven_key = os.getenv("ELEVENLABS_API_KEY")
pixabay_key = os.getenv("PIXABAY_API_KEY")

# Sobreescribir con config.json si existe
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
config_path = os.path.join(BASE_DIR, "config.json")
try:
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
        if cfg.get("openaiAPI"): openai_key = cfg.get("openaiAPI")
        if cfg.get("geminiAPI"): gemini_key = cfg.get("geminiAPI")
        if cfg.get("claudeAPI"): claude_key = cfg.get("claudeAPI")
        if cfg.get("elevenlabsAPI"): eleven_key = cfg.get("elevenlabsAPI")
        if cfg.get("pixabayAPI"): pixabay_key = cfg.get("pixabayAPI")
except Exception as e:
    print(f"[config] Advertencia: No se pudo cargar config.json: {e}", file=sys.stderr)

# Sincronizar claves cargadas con os.environ para módulos que usen os.getenv()
if openai_key:  os.environ["OPENAI_API_KEY"]  = openai_key
if gemini_key:  os.environ["GEMINI_API_KEY"]  = gemini_key
if claude_key:  os.environ["ANTHROPIC_API_KEY"] = claude_key
if eleven_key:  os.environ["ELEVENLABS_API_KEY"] = eleven_key
if pixabay_key: os.environ["PIXABAY_API_KEY"] = pixabay_key


# Inicializar clientes
openai_client = None
gemini_client = None
claude_client = None

if openai_key and openai_key != "tu_api_key_aqui":
    from openai import OpenAI
    openai_client = OpenAI(api_key=openai_key)

if gemini_key and gemini_key != "tu_api_key_aqui":
    from google import genai
    gemini_client = genai.Client(api_key=gemini_key)

# URL del bridge local de Premiere
# El panel pasa puerto y token por variables de entorno; si no, se leen de ~/.pivot/bridge_token
BRIDGE_PORT = os.getenv("PIVOT_BRIDGE_PORT", "3200")
BRIDGE_URL = f"http://127.0.0.1:{BRIDGE_PORT}"

def _load_bridge_token():
    tok = os.getenv("PIVOT_BRIDGE_TOKEN", "").strip()
    if tok:
        return tok
    try:
        with open(os.path.join(os.path.expanduser("~"), ".pivot", "bridge_token"), "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""

BRIDGE_TOKEN = _load_bridge_token()
BRIDGE_HEADERS = {"X-Pivot-Token": BRIDGE_TOKEN}

# Path a FFmpeg
FFMPEG_PATH = os.path.join(BASE_DIR, "premiere-mcp-bridge", "bin", "ffmpeg.exe")

