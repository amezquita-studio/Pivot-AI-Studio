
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
    thr = noise + 0.40 * max(speech - noise, 6.0)
    return {"threshold": round(max(-55.0, min(-25.0, thr)), 1), "noise": round(noise, 1), "speech": round(speech, 1), "auto": True}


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
