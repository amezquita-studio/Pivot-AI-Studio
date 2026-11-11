# modules/engine/audio.py: análisis de audio (silencios y umbral automático)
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
