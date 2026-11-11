# modules/utils.py: utilidades compartidas (v1.1.0)
# Reemplazan copias repetidas en varios módulos. Ir migrando módulo por módulo.
import json
import re
import time

# Funciones de hostscript.jsx que Python puede pedir al panel que ejecute.
# El panel tiene la MISMA lista y rechaza cualquier otra cosa.
JSX_ALLOWED = {
    "createVerticalReels", "createSegmentsSequence", "createHooksSequence",
    "extractBestSegment", "diarizeSpeakers", "addMarkers", "assembleAIVideo",
    "createCutSequence", "applyMulticamCuts", "importResourceFile",
}


def emit_jsx(fn, *args):
    """Pide al panel que llame fn(args...) en Premiere.

    Sustituye al antiguo print("[JSX] fn('...')"), que se rompía con comillas,
    barras o saltos de línea y permitía ejecutar código arbitrario.
    Los argumentos deben ser str, int, float, bool o None. Para objetos,
    pasar json.dumps(obj) (hostscript hace JSON.parse).
    """
    if fn not in JSX_ALLOWED:
        raise ValueError(f"Función JSX no permitida: {fn}")
    for a in args:
        if not isinstance(a, (str, int, float, bool)) and a is not None:
            raise TypeError(f"Argumento JSX no válido para {fn}: {type(a).__name__}")
    print("\n[JSX_CALL] " + json.dumps({"fn": fn, "args": list(args)}, ensure_ascii=True), flush=True)


def parse_time(value, fps=30.0):
    """Convierte un tiempo a segundos.

    Acepta: 12.5 | "12.5" | "MM:SS" | "HH:MM:SS" | "HH:MM:SS.mmm" | "HH:MM:SS,mmm" | "HH:MM:SS:FF".
    Con ":FF" (4 partes) el último campo son fotogramas a `fps`.
    Devuelve None si no se puede interpretar.
    """
    if value is None:
        return None
    import math
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) and value >= 0 else None
    s = str(value).strip().replace(",", ".")
    if not s or s.startswith("-"):
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        pass
    parts = s.split(":")
    try:
        if len(parts) == 4:  # HH:MM:SS:FF
            h, m, sec, fr = parts
            return int(h) * 3600 + int(m) * 60 + float(sec) + float(fr) / float(fps or 30.0)
        if len(parts) == 3:
            h, m, sec = parts
            return int(h) * 3600 + int(m) * 60 + float(sec)
        if len(parts) == 2:
            m, sec = parts
            return int(m) * 60 + float(sec)
    except ValueError:
        return None
    return None


_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_-]*\s*|\s*```$", re.MULTILINE)


def extract_json(text):
    """Saca el primer objeto/lista JSON de la respuesta de un LLM (con o sin ```json)."""
    if text is None:
        raise ValueError("Respuesta vacía del modelo")
    t = _FENCE_RE.sub("", str(text).strip()).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    # Buscar el primer bloque JSON válido aunque haya texto o llaves antes/después
    decoder = json.JSONDecoder()
    found_any = False
    for i, ch in enumerate(t):
        if ch in "{[":
            found_any = True
            try:
                obj, _end = decoder.raw_decode(t, i)
                if isinstance(obj, (dict, list)):
                    return obj
            except json.JSONDecodeError:
                continue
    if not found_any:
        raise ValueError("La respuesta del modelo no contiene JSON")
    raise ValueError("JSON incompleto o inválido en la respuesta del modelo")


def wait_gemini_file(client, uploaded, timeout=600, poll=2.0):
    """Espera a que un archivo subido a Gemini esté listo, con límite de tiempo."""
    deadline = time.time() + timeout
    f = uploaded
    while getattr(getattr(f, "state", None), "name", str(getattr(f, "state", ""))) == "PROCESSING":
        if time.time() > deadline:
            raise TimeoutError("Gemini tardó demasiado procesando el archivo")
        time.sleep(poll)
        f = client.files.get(name=f.name)
    state = getattr(getattr(f, "state", None), "name", "")
    if state == "FAILED":
        raise RuntimeError("Gemini no pudo procesar el archivo")
    return f


def delete_gemini_file(client, uploaded):
    """Borra el archivo subido a Gemini (sin fallar si ya no existe)."""
    try:
        client.files.delete(name=uploaded.name)
    except Exception:
        pass


def read_text_file(path):
    """Lee un texto probando UTF-8, UTF-8 con BOM, UTF-16 y cp1252 (exports de Premiere)."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def load_transcript_arg(arg):
    """Transcripción enviada por el panel: '@file:<ruta>' (v1.1.0) o base64 (formato antiguo)."""
    import base64
    arg = (arg or "").strip()
    if arg.startswith("@file:"):
        return read_text_file(arg[len("@file:"):].strip())
    return base64.b64decode(arg).decode("utf-8")
