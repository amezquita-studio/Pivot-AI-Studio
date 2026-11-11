# modules/engine/media.py: FFmpeg, caché de análisis y archivos temporales
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(os.path.dirname(_HERE))
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".pivot", "cache")


def ffmpeg_path():
    """FFmpeg incluido en el plugin (Windows) o el del sistema (Mac/Linux)."""
    bundled = os.path.join(BASE_DIR, "premiere-mcp-bridge", "bin", "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if os.path.exists(bundled):
        return bundled
    return shutil.which("ffmpeg") or "ffmpeg"


def run_ffmpeg(args, timeout=900):
    """Ejecuta FFmpeg y devuelve (código, stderr). Nunca lanza por texto no UTF-8."""
    cmd = [ffmpeg_path(), "-hide_banner", "-nostdin"] + list(args)
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW: sin ventanas negras
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                         timeout=timeout, **kwargs)
    return res.returncode, res.stderr.decode("utf-8", errors="replace")


def file_signature(path):
    """Identificador estable del archivo (ruta + tamaño + fecha), para la caché."""
    st = os.stat(path)
    raw = f"{os.path.normcase(os.path.abspath(path))}|{st.st_size}|{int(st.st_mtime)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def cache_get(kind, path, params):
    try:
        key = file_signature(path) + "_" + hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:10]
        p = os.path.join(CACHE_DIR, f"{kind}_{key}.json")
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return None


def prune_cache(max_age_days=30):
    """Borra análisis guardados hace más de max_age_days días."""
    import time
    try:
        limit = time.time() - max_age_days * 86400
        for name in os.listdir(CACHE_DIR):
            p = os.path.join(CACHE_DIR, name)
            if os.path.isfile(p) and os.path.getmtime(p) < limit:
                os.remove(p)
    except Exception:
        pass


def cache_put(kind, path, params, data):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        if kind == "words":
            prune_cache()
        key = file_signature(path) + "_" + hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:10]
        p = os.path.join(CACHE_DIR, f"{kind}_{key}.json")
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, p)
    except Exception:
        pass


def work_dir():
    """Carpeta temporal única por ejecución (evita choques entre tareas)."""
    base = os.path.join(tempfile.gettempdir(), "pivot")
    os.makedirs(base, exist_ok=True)
    return tempfile.mkdtemp(prefix="run_", dir=base)


def extract_speech_audio(path, out_path, bitrate="48k"):
    """Audio mono 16 kHz comprimido, ideal para transcripción (40 min ≈ 14 MB)."""
    code, err = run_ffmpeg(["-y", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-b:a", bitrate, out_path])
    if code != 0 or not os.path.exists(out_path):
        raise RuntimeError("FFmpeg no pudo extraer el audio: " + err[-300:])
    return out_path
