# modules/engine/audio.py: análisis de audio (silencios y umbral automático)
import os
import re

from modules.engine.media import run_ffmpeg, cache_get, cache_put

_DUR_RE = re.compile(r"Duration:\s*(\d+):(\d{2}):([\d.]+)")


def _duration(stderr):
    m = _DUR_RE.search(stderr)
    if not m:
        return None
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def detect_silences(path, thresh_db=-35.0, min_dur=0.5):
    """Silencios del archivo con silencedetect. Devuelve (silencios, duración)."""
    params = {"t": round(float(thresh_db), 2), "d": round(float(min_dur), 3), "v": 1}
    cached = cache_get("sil", path, params)
    if cached:
        return [tuple(s) for s in cached["silences"]], cached["duration"]

    code, err = run_ffmpeg(["-i", path, "-vn", "-af", f"silencedetect=noise={thresh_db}dB:d={min_dur}", "-f", "null", "-"])
    duration = _duration(err)
    silences, start = [], None
    for line in err.splitlines():
        if "silence_start:" in line:
            m = re.search(r"silence_start:\s*(-?[\d.]+)", line)
            if m:
                start = max(0.0, float(m.group(1)))
        elif "silence_end:" in line:
            m = re.search(r"silence_end:\s*(-?[\d.]+)", line)
            if m and start is not None:
                silences.append((start, float(m.group(1))))
                start = None
    if start is not None:
        silences.append((start, duration if duration else start + 1e6))
    if code != 0 and not silences and duration is None:
        raise RuntimeError("FFmpeg no pudo leer el audio: " + err[-300:])
    cache_put("sil", path, params, {"silences": silences, "duration": duration})
    return silences, duration


def _percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p
    f, c = int(k), min(int(k) + 1, len(sorted_vals) - 1)
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def estimate_threshold(path):
    """Umbral de silencio automático según el ruido de fondo y la voz de ESTE archivo.

    Mide el nivel RMS en ventanas de 50 ms: el percentil 10 es el ruido de fondo y
    el 90 la voz. El umbral queda al 40 % entre ambos (limitado a -55..-25 dB).
    Devuelve dict con threshold, noise y speech (dB).
    """
    cached = cache_get("thr", path, {"v": 1})
    if cached:
        return cached
    af = "aresample=16000,asetnsamples=n=800:p=0,astats=metadata=1:reset=1,ametadata=mode=print:key=lavfi.astats.Overall.RMS_level"
    code, err = run_ffmpeg(["-i", path, "-vn", "-ac", "1", "-af", af, "-f", "null", "-"])
    vals = []
    for m in re.finditer(r"lavfi\.astats\.Overall\.RMS_level=(-?[\d.]+|-inf)", err):
        v = m.group(1)
        vals.append(-120.0 if v == "-inf" else float(v))
    if len(vals) < 20:
        result = {"threshold": -35.0, "noise": None, "speech": None, "auto": False}
    else:
        vals.sort()
        noise = max(_percentile(vals, 0.10), -90.0)
        speech = _percentile(vals, 0.90)
        span = max(speech - noise, 6.0)
        thr = noise + 0.40 * span
        thr = max(-55.0, min(-25.0, thr))
        result = {"threshold": round(thr, 1), "noise": round(noise, 1), "speech": round(speech, 1), "auto": True}
    cache_put("thr", path, {"v": 1}, result)
    return result



# ====================================================================================
# v1.1.0: análisis rápido en UNA sola lectura del audio (requiere numpy)
# Antes: una pasada para el umbral automático + otra de silencedetect por cada umbral.
# Ahora: una pasada guarda el "perfil de niveles" del archivo (picos cada 10 ms y RMS
# cada 50 ms) en caché; cambiar umbral, duración mínima o margen ya no relee el audio.
# ====================================================================================
LEVEL_RATE = 16000
LEVEL_WIN = 0.01   # 10 ms: más fino que un fotograma (33 ms a 30 fps)


def _levels_cache_path(path):
    from modules.engine.media import CACHE_DIR, file_signature
    return os.path.join(CACHE_DIR, f"levels_v1_{file_signature(path)}.npz")


def level_profile(path):
    """(picos_dB por ventana de 10 ms, rms_dB por ventana de 50 ms) como arrays de numpy."""
    import subprocess
    import numpy as np
    from modules.engine.media import ffmpeg_path, CACHE_DIR
    cache = _levels_cache_path(path)
    if os.path.exists(cache):
        try:
            d = np.load(cache)
            return d["peaks"], d["rms"]
        except Exception:
            pass
    ch = 2
    win = int(LEVEL_RATE * LEVEL_WIN)        # 160 muestras
    rwin = int(LEVEL_RATE * 0.05)            # 800 muestras
    block = rwin * 200                       # 10 s por bloque (múltiplo de ambas ventanas)
    cmd = [ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", "-i", path, "-vn",
           "-ac", str(ch), "-ar", str(LEVEL_RATE), "-f", "s16le", "pipe:1"]
    kwargs = {"creationflags": 0x08000000} if os.name == "nt" else {}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **kwargs)
    peaks, rms = [], []
    pending = b""
    bytes_per_block = block * ch * 2
    try:
        while True:
            chunk = proc.stdout.read(bytes_per_block)
            if not chunk:
                break
            buf = pending + chunk
            usable = (len(buf) // (rwin * ch * 2)) * (rwin * ch * 2)
            pending = buf[usable:]
            if not usable:
                continue
            a = np.frombuffer(buf[:usable], dtype="<i2").reshape(-1, ch).astype(np.float32) / 32768.0
            pk = np.abs(a).max(axis=1)
            peaks.append(pk.reshape(-1, win).max(axis=1))
            mono = a.mean(axis=1)
            rms.append(np.sqrt((mono.reshape(-1, rwin) ** 2).mean(axis=1)))
        if pending:
            a = np.frombuffer(pending[: (len(pending) // (ch * 2)) * ch * 2], dtype="<i2").reshape(-1, ch).astype(np.float32) / 32768.0
            if len(a):
                pk = np.abs(a).max(axis=1)
                if len(pk) >= win:
                    peaks.append(pk[: (len(pk) // win) * win].reshape(-1, win).max(axis=1))
                else:
                    peaks.append(np.array([pk.max()], dtype=np.float32))
    finally:
        err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        proc.wait()
    if not peaks:
        raise RuntimeError("FFmpeg no pudo leer el audio: " + err[-300:])
    with np.errstate(divide="ignore"):
        peaks_db = (20 * np.log10(np.maximum(np.concatenate(peaks), 1e-6))).astype(np.float32)
        rms_db = (20 * np.log10(np.maximum(np.concatenate(rms) if rms else np.zeros(1), 1e-6))).astype(np.float32)
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = cache + ".tmp.npz"
        np.savez(tmp, peaks=peaks_db, rms=rms_db)
        os.replace(tmp, cache)
    except Exception:
        pass
    return peaks_db, rms_db


def auto_threshold_from_rms(rms_db):
    import numpy as np
    vals = np.sort(rms_db[np.isfinite(rms_db)])
    if len(vals) < 20:
        return {"threshold": -35.0, "noise": None, "speech": None, "auto": False}
    noise = max(float(np.percentile(vals, 10)), -90.0)
    speech = float(np.percentile(vals, 90))
    return {"threshold": threshold_from_levels(noise, speech), "noise": round(noise, 1), "speech": round(speech, 1), "auto": True}


def silences_from_peaks(peaks_db, thresh_db, min_dur):
    """Tramos (inicio, fin) en segundos donde el pico se mantiene bajo el umbral al menos min_dur."""
    import numpy as np
    quiet = peaks_db < float(thresh_db)
    if not quiet.any():
        return []
    q = np.concatenate([[False], quiet, [False]]).astype(np.int8)
    d = np.diff(q)
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    min_w = max(1, int(round(min_dur / LEVEL_WIN)))
    keep = (ends - starts) >= min_w
    return [(float(s) * LEVEL_WIN, float(e) * LEVEL_WIN) for s, e in zip(starts[keep], ends[keep])]


def fast_available():
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


# ====================================================================================
# v1.1.0: limpieza de ruidos (respiraciones, clics, golpes, colas de sonido)
# El detector simple solo pregunta "¿hay un pico sobre el umbral?". Un clic de 10 ms o una
# respiración parte un silencio en trozos más cortos que el mínimo y entonces no se corta
# ninguno. Aquí cada "isla" de sonido entre silencios se evalúa: si no llega al nivel de voz
# (o es muy corta y no es fuerte) se trata como silencio. También se cortan los tramos
# largos que se quedan muy por debajo del nivel de voz (por ejemplo la cola de un aplauso).
# La misma lógica está en el panel (sv2SmartSilences en main.js) para que la vista previa
# coincida con el resultado.
# ====================================================================================
CLEAN_PRESETS = {
    0: None,
    1: {"soft": 0.20, "voice": 0.25, "min_sound": 0.15, "low_run": 0.40},   # Normal
    2: {"soft": 0.35, "voice": 0.40, "min_sound": 0.25, "low_run": 0.30},   # Fuerte
}


def levels_summary(rms_db):
    """Ruido de fondo (p10) y nivel de voz (p90) del archivo en dB RMS."""
    import numpy as np
    vals = rms_db[np.isfinite(rms_db)]
    if len(vals) < 20:
        return None, None
    return max(float(np.percentile(vals, 10)), -90.0), float(np.percentile(vals, 90))


def threshold_from_levels(noise, speech):
    """Umbral al 40 % entre ruido y voz, al menos 6 dB sobre el ruido, limitado a -55..-25."""
    thr = noise + max(0.40 * (speech - noise), 6.0)
    return round(max(-55.0, min(-25.0, thr)), 1)


def smart_silences(peaks_db, rms_db, thresh_db, min_dur, noise=None, speech=None, strength=1):
    """Silencios (inicio, fin) en segundos con limpieza de ruidos. strength 0 = detector simple."""
    import numpy as np
    preset = CLEAN_PRESETS.get(int(strength or 0))
    if preset is None or noise is None or speech is None or len(peaks_db) == 0:
        return silences_from_peaks(peaks_db, thresh_db, min_dur)
    thr = float(thresh_db)
    n = len(peaks_db)
    step = 5  # una ventana RMS de 50 ms = 5 ventanas de pico de 10 ms
    span = max(float(speech) - thr, 6.0)
    soft_level = thr + preset["soft"] * span
    voice_level = thr + preset["voice"] * span
    loud_level = float(speech) - 6.0

    rms10 = np.repeat(rms_db, step)[:n]
    if len(rms10) < n:
        rms10 = np.concatenate([rms10, np.full(n - len(rms10), -120.0, dtype=np.float32)])
    quiet = peaks_db < thr

    def runs(mask):
        q = np.concatenate([[False], mask, [False]]).astype(np.int8)
        d = np.diff(q)
        return np.flatnonzero(d == 1), np.flatnonzero(d == -1)

    # 1) Tramos largos muy por debajo del nivel de voz (colas, ruido de sala, respiraciones largas)
    low = rms10 < soft_level
    s, e = runs(low)
    min_low = max(1, int(round(preset["low_run"] / LEVEL_WIN)))
    for a, b in zip(s, e):
        if b - a >= min_low:
            quiet[a:b] = True

    # 2) Islas de sonido: se conservan solo si suenan a voz
    min_sound = max(1, int(round(preset["min_sound"] / LEVEL_WIN)))
    s, e = runs(~quiet)
    for a, b in zip(s, e):
        loud = float(rms10[a:b].max())
        if loud < voice_level or ((b - a) < min_sound and loud < loud_level):
            quiet[a:b] = True

    s, e = runs(quiet)
    min_w = max(1, int(round(min_dur / LEVEL_WIN)))
    return [(float(a) * LEVEL_WIN, float(b) * LEVEL_WIN) for a, b in zip(s, e) if b - a >= min_w]
