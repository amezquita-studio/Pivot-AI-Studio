# modules/engine/silence.py: Eliminar Silencios v2 (primera "receta" del motor)
#
# Mejoras frente a la versión anterior:
#  - Umbral automático según el ruido de fondo de cada archivo (--thresh auto).
#  - Funciona con varios clips y varios archivos en la secuencia (antes solo el primero de V1).
#  - Varias pistas de micrófono (--pistas 1,2): solo corta cuando TODOS están en silencio.
#  - Modo precisión (--precision): usa la transcripción palabra por palabra para no cortar
#    nunca dentro de una palabra.
#  - Muletillas (--muletillas): quita "eh", "mmm", "um"... (requiere --precision).
#  - No deja fragmentos diminutos (flash frames) entre dos cortes.
#  - Caché: volver a ejecutar con otros ajustes sobre el mismo video es casi instantáneo.
import os
import shlex
import sys
import time

from modules.engine import intervals as iv
from modules.engine.audio import detect_silences, estimate_threshold
from modules.engine import audio as _audio
from modules.engine.media import work_dir
from modules.engine import timeline as tl


def log(msg):
    print(msg, flush=True)


def _arg(parts, flag, default=None):
    for i, p in enumerate(parts):
        if p == flag:
            return parts[i + 1] if i + 1 < len(parts) and not parts[i + 1].startswith("--") else True
    return default


def plan_source_cuts(silences, padding, words=None, remove_fillers=False, word_gap=None, min_keep=0.12, file_dur=None):
    """Rangos a quitar (segundos del archivo) a partir de silencios y, si hay, palabras.
    En el inicio y el final del archivo no se deja margen: no hay voz que proteger y
    quedaban trocitos de silencio de pocos frames en el borde de cada clip."""
    remove = []
    for a, b in silences:
        pa = 0.0 if a <= 0.02 else padding
        pb = 0.0 if (file_dur and b >= file_dur - 0.02) else padding
        if (b - a) > pa + pb:
            remove.append((a + pa, b - pb))
    if words:
        from modules.engine.transcript import is_filler
        real = [w for w in words if not (remove_fillers and is_filler(w["w"]))]
        if word_gap:
            for prev, nxt in zip(real, real[1:]):
                if nxt["s"] - prev["e"] >= word_gap:
                    remove.append((prev["e"] + padding, nxt["s"] - padding))
        if remove_fillers:
            remove += [(w["s"], w["e"]) for w in words if is_filler(w["w"])]
        protect = [(w["s"] - padding, w["e"] + padding) for w in real]
        remove = iv.subtract(remove, protect)
    remove = iv.merge(remove)

    # Fragmentos muy cortos entre dos cortes: se quitan si no contienen ninguna palabra
    out = []
    for a, b in remove:
        if out and (a - out[-1][1]) < min_keep:
            gap = (out[-1][1], a)
            has_word = bool(words) and any(w["e"] > gap[0] and w["s"] < gap[1] for w in words)
            if not has_word:
                out[-1] = (out[-1][0], b)
                continue
        out.append((a, b))
    return out


def plan_timeline_cuts(tracks_clips, per_file_remove, seq_fps):
    """Combina pistas: un tramo se corta solo si todas las pistas con audio en ese momento callan."""
    removable_by_track, covered_by_track = [], []
    for clips in tracks_clips:
        covered = iv.merge([(c["ts"], c["te"]) for c in clips])
        rem = []
        for c in clips:
            rem += tl.source_to_timeline(c, per_file_remove.get(c["path"], []), seq_fps)
        removable_by_track.append(iv.merge(rem))
        covered_by_track.append(covered)
    if not covered_by_track:
        return []
    end = max(b for cov in covered_by_track for _, b in cov) if any(covered_by_track) else 0
    any_cov = iv.merge([r for cov in covered_by_track for r in cov])
    result = any_cov
    for rem, cov in zip(removable_by_track, covered_by_track):
        silent_or_absent = iv.merge(rem + iv.complement(cov, 0, end))
        result = iv.intersect(result, silent_or_absent)
    return [(int(a), int(b)) for a, b in result if b - a >= 1]


async def run(prompt, seq_name="Secuencia"):
    parts = shlex.split(prompt)
    thresh_arg = str(_arg(parts, "--thresh", "auto"))
    min_dur = max(0.05, min(10.0, float(_arg(parts, "--min_silence", 0.5))))
    fps_padding = _arg(parts, "--fps_padding", None)
    precision = bool(_arg(parts, "--precision", False))
    fillers = bool(_arg(parts, "--muletillas", False))
    tracks_arg = str(_arg(parts, "--pistas", "1"))
    try:
        clean = max(0, min(2, int(_arg(parts, "--limpieza", 1))))
    except (TypeError, ValueError):
        clean = 1
    t0 = time.time()

    log("\n⚡ Eliminar Silencios v2 (motor Pivot)")
    tmp = work_dir()
    _TMP_DIRS.append(tmp)
    log("⏳ 1/5 Leyendo la secuencia de Premiere...")
    t_step = time.time()
    tree = await tl.export_active_sequence(os.path.join(tmp, "secuencia.xml"))
    log(f"   ⏱️ Secuencia exportada en {time.time() - t_step:.1f}s")
    root = tree.getroot()
    seq_fps = tl.sequence_fps(root)
    n_tr = tl.resolve_transitions(root)
    if n_tr:
        log(f"   ℹ️ Se quitaron {n_tr} transiciones de la copia para poder cortar con precisión.")
    if tl.has_speed_changes(root):
        log("   ⚠️ Hay clips con cambio de velocidad: en esos clips los cortes pueden no ser exactos.")
    padding = (float(fps_padding) / seq_fps) if fps_padding not in (None, True) else 0.1
    all_tracks = tl.audio_track_clips(root, seq_fps)
    if not all_tracks:
        log("❌ La secuencia no tiene clips de audio. Coloca tu video con audio en la línea de tiempo.")
        return
    if tracks_arg == "todas":
        wanted = sorted(all_tracks)
    else:
        wanted = [int(x) for x in tracks_arg.replace(" ", "").split(",") if x.isdigit()]
        wanted = [t for t in wanted if t in all_tracks] or [min(all_tracks)]
    log(f"   🎚️ Pistas analizadas: {', '.join('A' + str(t) for t in wanted)} · {seq_fps:.3f} fps · margen {padding:.2f}s")

    files = []
    for t in wanted:
        for c in all_tracks[t]:
            if c["path"] not in files:
                files.append(c["path"])

    log(f"⏳ 2/5 Analizando {len(files)} archivo(s) de audio...")
    per_file = {}
    # Perfiles de nivel de todos los archivos (una lectura por archivo, o ninguna si hay caché)
    profiles = {}
    if _audio.fast_available():
        for path in files:
            if not os.path.exists(path):
                continue
            t_file = time.time()
            try:
                peaks, rms = _audio.level_profile(path)
                noise, speech = _audio.levels_summary(rms)
                profiles[path] = (peaks, rms, noise, speech)
                log(f"   ⏱️ {os.path.basename(path)}: audio analizado en {time.time() - t_file:.1f}s")
            except Exception as e:
                log(f"   ⚠️ {os.path.basename(path)}: análisis rápido no disponible ({e}). Uso el método clásico.")
    # Nivel de voz de referencia: si un clip casi no tiene voz, su percentil 90 es ruido y el
    # umbral quedaría pegado al ruido. Se usa el nivel de voz típico de toda la secuencia.
    speeches = sorted(p[3] for p in profiles.values() if p[3] is not None)
    speech_ref = speeches[len(speeches) // 2] if speeches else None
    if clean:
        log(f"   🧹 Limpieza de ruidos: {'normal' if clean == 1 else 'fuerte'} (respiraciones, clics y colas de sonido cuentan como silencio)")
    for path in files:
        name = os.path.basename(path)
        if not os.path.exists(path):
            log(f"   ⚠️ {name}: archivo no encontrado (¿medio sin conexión?). Se deja sin cortar.")
            continue
        silences, info, file_dur = None, None, None
        if path in profiles:
            peaks, rms, noise, speech = profiles[path]
            if noise is not None and speech_ref is not None:
                speech = max(speech, speech_ref - 3.0)
            if thresh_arg == "auto":
                if noise is not None:
                    thr = _audio.threshold_from_levels(noise, speech)
                    info = {"threshold": thr, "noise": round(noise, 1), "speech": round(speech, 1), "auto": True}
                else:
                    thr = -35.0
                    info = {"threshold": thr, "auto": False}
            else:
                thr = float(thresh_arg)
            silences = _audio.smart_silences(peaks, rms, thr, min_dur, noise, speech, clean)
            file_dur = len(peaks) * _audio.LEVEL_WIN
        if silences is None:
            t_file = time.time()
            if thresh_arg == "auto":
                info = estimate_threshold(path)
                thr = info["threshold"]
            else:
                info, thr = None, float(thresh_arg)
            silences, file_dur = detect_silences(path, thr, min_dur)
        if info is not None:
            detail = f"ruido {info['noise']} dB, voz {info['speech']} dB" if info.get("auto") else "valor por defecto"
            log(f"   🎯 {name}: umbral automático {thr} dB ({detail})")
        words = None
        if precision:
            t_words = time.time()
            try:
                from modules.engine.transcript import get_words
                log(f"   🐢 Precisión por palabra activa: la primera vez transcribe todo el audio (puede tardar minutos). Después queda en caché.")
                words, engine = get_words(path, log=log)
                log(f"   📝 {name}: {len(words)} palabras ({engine}) en {time.time() - t_words:.1f}s")
            except Exception as e:
                log(f"   ⚠️ {name}: sin transcripción ({e}). Sigo solo con el audio.")
        # word_gap queda desactivado: si la transcripción omite una frase, cortaría voz real
        per_file[path] = plan_source_cuts(silences, padding, words, remove_fillers=fillers and bool(words), file_dur=file_dur)
        log(f"   ✂️ {name}: {len(silences)} silencios, {len(per_file[path])} cortes")

    log("⏳ 3/5 Calculando los cortes en la línea de tiempo...")
    removable = plan_timeline_cuts([all_tracks[t] for t in wanted], per_file, seq_fps)
    seq_end = tl.sequence_end(root)
    keep = [(a, b) for a, b in iv.complement(removable, 0, seq_end) if b - a >= 1]
    if not removable:
        log("✅ No encontré silencios para cortar con estos ajustes. Prueba un umbral más alto (por ejemplo -30).")
        return

    log("⏳ 4/5 Construyendo la secuencia nueva...")
    new_name = f"Sin silencios - {seq_name}"
    new_dur = tl.rebuild_with_keep(root, keep, new_name)
    out_xml = os.path.join(tmp, "sin_silencios.xml")
    tree.write(out_xml, encoding="utf-8", xml_declaration=True)

    log("⏳ 5/5 Importando en Premiere...")
    t_step = time.time()
    await tl.import_sequence(out_xml)
    log(f"   ⏱️ Importada en {time.time() - t_step:.1f}s")
    saved = (seq_end - new_dur) / seq_fps if seq_fps else 0
    log(f"🚀 ¡Listo en {time.time() - t0:.1f}s! Secuencia \"{new_name}\" creada.")
    log(f"   ✂️ {len(removable)} cortes · {saved:.1f}s de silencio eliminados · tu secuencia original no se tocó.")


_run_impl = run
_TMP_DIRS = []


async def run(prompt, seq_name="Secuencia"):
    """Envoltorio: error comprensible en el chat (detalle técnico en ~/.pivot/last_error.log)
    y limpieza de los archivos temporales."""
    import shutil
    try:
        await _run_impl(prompt, seq_name)
    except Exception as e:
        log(f"❌ Eliminar Silencios: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
    finally:
        for d in _TMP_DIRS:
            shutil.rmtree(d, ignore_errors=True)
        _TMP_DIRS.clear()
