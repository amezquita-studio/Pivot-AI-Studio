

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
