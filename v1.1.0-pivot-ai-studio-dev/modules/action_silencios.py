# modules/action_silencios.py — Eliminación de silencios desde la secuencia activa
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

from modules.bridge import jsx_eval
from modules.config import BASE_DIR, FFMPEG_PATH


FFPROBE_PATH = os.path.join(os.path.dirname(FFMPEG_PATH), "ffprobe.exe")
HOSTSCRIPT_PATH = os.path.join(BASE_DIR, "premiere-mcp-bridge", "jsx", "hostscript.jsx")


def _clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def _parse_float_arg(parts, flag, default):
    for i, part in enumerate(parts):
        if part == flag and i + 1 < len(parts):
            try:
                return float(parts[i + 1])
            except ValueError:
                return default
    return default


def _has_audio_stream(path, cache):
    if path in cache:
        return cache[path]

    if not path or not os.path.exists(path):
        cache[path] = False
        return False

    if not os.path.exists(FFPROBE_PATH):
        cache[path] = True
        return True

    cmd = [
        FFPROBE_PATH,
        "-v",
        "error",
        "-select_streams",
        "a:0",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        path,
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    cache[path] = "audio" in result.stdout.lower()
    return cache[path]


async def _get_sequence_audio_plan():
    info_jsx = """
    (function(){
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({error: "No hay secuencia activa."});

        var seqEnd = 0;
        var clips = [];

        function toSeconds(value, fallback) {
            try {
                if (value && typeof value.seconds !== "undefined") {
                    return parseFloat(value.seconds);
                }
                return parseFloat(value);
            } catch (e) {
                return fallback;
            }
        }

        function scanTrack(track, trackType, trackIndex, includeClip) {
            if (!track || !track.clips) return;
            try {
                if (track.isMuted && track.isMuted()) return;
            } catch (e) {}

            for (var i = 0; i < track.clips.numItems; i++) {
                var clip = track.clips[i];
                if (clip.disabled) continue;

                var start = toSeconds(clip.start, 0);
                var end = toSeconds(clip.end, start);
                if (end > seqEnd) seqEnd = end;

                if (!includeClip || end <= start + 0.001) continue;
                if (!clip.projectItem) continue;

                function resolveMediaPath(pItem) {
                    if (pItem.isSequence && pItem.isSequence()) {
                        var innerSeq = undefined;
                        for (var i = 0; i < app.project.sequences.numSequences; i++) {
                            if (app.project.sequences[i].sequenceID === pItem.nodeId || app.project.sequences[i].name === pItem.name) {
                                innerSeq = app.project.sequences[i];
                                break;
                            }
                        }
                        if (innerSeq) {
                            if (innerSeq.videoTracks && innerSeq.videoTracks.numTracks > 0 && innerSeq.videoTracks[0].clips.numItems > 0) {
                                return resolveMediaPath(innerSeq.videoTracks[0].clips[0].projectItem);
                            } else if (innerSeq.audioTracks && innerSeq.audioTracks.numTracks > 0 && innerSeq.audioTracks[0].clips.numItems > 0) {
                                return resolveMediaPath(innerSeq.audioTracks[0].clips[0].projectItem);
                            }
                        }
                        return "";
                    }
                    if (pItem.getMediaPath) return pItem.getMediaPath() || "";
                    return "";
                }

                var mediaPath = "";
                try { mediaPath = resolveMediaPath(clip.projectItem); } catch (e) { mediaPath = ""; }
                if (!mediaPath) continue;

                var sourceIn = toSeconds(clip.inPoint, 0);
                var sourceOut = toSeconds(clip.outPoint, sourceIn + (end - start));

                clips.push({
                    path: mediaPath,
                    trackType: trackType,
                    trackIndex: trackIndex,
                    start: start,
                    end: end,
                    sourceIn: sourceIn,
                    sourceOut: sourceOut
                });
            }
        }

        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            scanTrack(seq.videoTracks[v], "video", v, false);
        }

        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            scanTrack(seq.audioTracks[a], "audio", a, true);
        }

        var nativeAudioClips = clips.length;
        if (nativeAudioClips === 0) {
            for (var fv = 0; fv < seq.videoTracks.numTracks; fv++) {
                scanTrack(seq.videoTracks[fv], "video", fv, true);
            }
        }

        // Obtener FPS de la secuencia como float exacto
        var fps = 30;
        try {
            var settings = seq.getSettings();
            if (settings && settings.videoFrameRate) {
                var fpsTime = settings.videoFrameRate;
                if (typeof fpsTime.seconds !== "undefined") {
                    var fpsSec = parseFloat(fpsTime.seconds);
                    if (fpsSec > 0) fps = 1.0 / fpsSec;
                }
            }
        } catch (e) {}

        return JSON.stringify({
            seqName: seq.name,
            duration: seqEnd,
            clips: clips,
            nativeAudioClips: nativeAudioClips,
            fps: fps
        });
    })();
    """
    result = await jsx_eval(info_jsx, timeout=20.0)
    if isinstance(result, str):
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            return {"error": result}
    return result


def _render_sequence_audio(sequence_info, output_path, work_dir):
    seq_duration = float(sequence_info.get("duration") or 0)
    if seq_duration <= 0:
        raise RuntimeError("La secuencia activa no tiene duración válida.")

    audio_cache = {}
    usable_clips = []
    for clip in sequence_info.get("clips", []):
        media_path = clip.get("path")
        if not _has_audio_stream(media_path, audio_cache):
            continue

        timeline_start = max(0.0, float(clip.get("start") or 0))
        timeline_end = min(seq_duration, float(clip.get("end") or 0))
        source_in = max(0.0, float(clip.get("sourceIn") or 0))
        source_out = float(clip.get("sourceOut") or 0)
        
        timeline_duration = timeline_end - timeline_start
        source_duration = source_out - source_in
        if source_duration <= 0.001:
            source_duration = timeline_duration

        if timeline_duration <= 0.001:
            continue

        speed = source_duration / timeline_duration
        if abs(speed - 1.0) < 0.01:
            speed = 1.0
            duration = timeline_duration
        else:
            duration = source_duration

        usable_clips.append({
            "path": media_path,
            "start": timeline_start,
            "sourceIn": source_in,
            "duration": duration,
            "speed": speed,
            "timeline_duration": timeline_duration
        })

    if not usable_clips:
        raise RuntimeError("No encontré clips con audio utilizable en la secuencia activa.")

    filter_lines = [f"anullsrc=r=16000:cl=mono:d={seq_duration:.6f}[base]"]
    labels = ["[base]"]
    cmd = [FFMPEG_PATH, "-hide_banner", "-nostdin"]
    input_indices = {}

    for i, clip in enumerate(usable_clips):
        media_path = clip["path"]
        if media_path not in input_indices:
            input_indices[media_path] = len(input_indices)
            cmd.extend(["-i", media_path])

        input_index = input_indices[media_path]
        delay_ms = max(0, int(round(clip["start"] * 1000)))
        source_in = clip["sourceIn"]
        duration = clip["duration"]
        speed = clip["speed"]
        label = f"a{i}"

        # Si hay cambio de velocidad, aplicamos el filtro atempo
        speed_filters = []
        if speed != 1.0:
            rem_speed = speed
            while rem_speed > 2.0:
                speed_filters.append("atempo=2.0")
                rem_speed /= 2.0
            while rem_speed < 0.5:
                speed_filters.append("atempo=0.5")
                rem_speed /= 0.5
            if abs(rem_speed - 1.0) > 0.005:
                speed_filters.append(f"atempo={rem_speed:.4f}")

        speed_filter_str = ",".join(speed_filters)
        if speed_filter_str:
            speed_filter_str = "," + speed_filter_str

        filter_lines.append(
            f"[{input_index}:a]atrim=start={source_in:.6f}:duration={duration:.6f},"
            f"asetpts=PTS-STARTPTS{speed_filter_str},aresample=16000,aformat=channel_layouts=mono,"
            f"adelay={delay_ms}:all=1[{label}]"
        )
        labels.append(f"[{label}]")

    filter_lines.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,"
        + f"atrim=duration={seq_duration:.6f},asetpts=PTS-STARTPTS[out]"
    )

    filter_path = os.path.join(work_dir, "sequence_audio_filter.txt")
    with open(filter_path, "w", encoding="utf-8") as f:
        f.write(";\n".join(filter_lines))

    cmd.extend([
        "-filter_complex_script",
        filter_path,
        "-map",
        "[out]",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-y",
            output_path,
    ])

    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "FFmpeg no pudo crear el audio temporal de la secuencia.")


def _detect_timeline_silences(audio_path, db_threshold, min_dur, seq_duration):
    """Detecta silencios estrictamente según lo que reporta FFmpeg."""
    cmd = [
        FFMPEG_PATH,
        "-hide_banner",
        "-nostdin",
        "-i",
        audio_path,
        "-af",
        f"silencedetect=noise={db_threshold}dB:d={min_dur}",
        "-f",
        "null",
        "-",
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "FFmpeg no pudo detectar silencios.")

    silences = []
    current_start = None
    for line in result.stderr.splitlines():
        if "silence_start:" in line:
            match = re.search(r"silence_start:\s*([\d.]+)", line)
            if match:
                current_start = float(match.group(1))
        elif "silence_end:" in line and current_start is not None:
            match = re.search(r"silence_end:\s*([\d.]+)", line)
            if match:
                silences.append({"start": current_start, "end": float(match.group(1))})
                current_start = None

    if current_start is not None and seq_duration > current_start:
        silences.append({"start": current_start, "end": seq_duration})

    silences.sort(key=lambda item: item["start"])

    clean_silences = []
    for silence in silences:
        start = max(0.0, silence["start"])
        end = min(seq_duration, silence["end"])
        if end <= start + 0.001:
            continue
        clean_silences.append({"start": start, "end": end})

    return clean_silences


def _snap_to_frame(seconds, fps):
    """Redondea un tiempo en segundos al frame más cercano según los FPS de la secuencia."""
    frame = round(seconds * fps)
    return frame / fps


def _snap_to_frame_safe(seconds, fps):
    """
    Redondea al frame exacto y añade un pequeño epsilon (0.0005s).
    Soluciona el infame bug de '1 FPS vacio' en Premiere donde los floats 
    se truncan hacia abajo en Ticks dejando un micro-espacio vacío.
    """
    frame = round(seconds * fps)
    exact_seconds = frame / fps
    return exact_seconds + 0.0005


def _build_keep_segments(silences_to_remove, seq_duration, padding, min_dur, fps):
    """Construye los segmentos a MANTENER de forma matemática.
    Validando estrictamente que el corte final (después del padding) respete el min_dur.
    """
    keep_segments = []
    last_end = 0.0

    # Margen de protección muy leve (1 frame) para no morder el pico de la onda de voz
    word_margin = 1.0 / fps

    for silence in silences_to_remove:
        # El silencio inicia cuando el volumen cae. Añadimos el padding del UI
        # y un pequeñísimo margen de 1 frame para proteger la letra cortada.
        cut_start = silence["start"] + padding + word_margin
        cut_end = silence["end"] - padding - word_margin

        # Validar: Solo hacemos el corte si nos queda un área positiva para recortar
        # luego de aplicar el padding de FPS
        if cut_end <= cut_start:
            continue

        # Alinear a frames exactos
        cut_start = _snap_to_frame_safe(cut_start, fps)
        cut_end = _snap_to_frame_safe(cut_end, fps)

        cut_start = max(0.0, cut_start)
        cut_end = min(seq_duration, cut_end)

        if cut_start > last_end + (0.5 / fps):
            keep_segments.append({
                "start": _snap_to_frame_safe(last_end, fps),
                "end": cut_start
            })

        last_end = cut_end

    if seq_duration > last_end + (0.5 / fps):
        keep_segments.append({
            "start": _snap_to_frame_safe(last_end, fps),
            "end": _snap_to_frame_safe(seq_duration, fps)
        })

    return [seg for seg in keep_segments if seg["end"] > seg["start"] + (0.5 / fps)]


async def handle_silence_action(prompt, ruta=None):
    """Detecta silencios desde el archivo original replicando la lógica funcional base con los parámetros de la UI."""
    if not ruta or not os.path.exists(ruta):
        print("❌ Error: No se encontró el archivo de video/audio original.")
        sys.exit(1)

    parts = shlex.split(prompt)
    db_threshold = _parse_float_arg(parts, "--thresh", -35.0)
    min_dur = _clamp(_parse_float_arg(parts, "--min_silence", 0.5), 0.01, 60.0)

    # Leer los frames crudos enviados desde la UI (si existe)
    fps_padding_raw = _parse_float_arg(parts, "--fps_padding", -1.0)
    padding_seconds_fallback = _clamp(_parse_float_arg(parts, "--padding", 0.1), 0.0, 5.0)

    try:
        # Intentamos obtener FPS de la secuencia actual para conversión FPS -> Segundos
        sequence_info = await _get_sequence_audio_plan()
        seq_fps = 30.0
        if isinstance(sequence_info, dict) and not sequence_info.get("error"):
            seq_fps = float(sequence_info.get("fps") or 30.0)

        # Calcular el padding exacto en segundos
        if fps_padding_raw >= 0:
            padding = fps_padding_raw / seq_fps
            frames_ui = fps_padding_raw
        else:
            padding = padding_seconds_fallback
            frames_ui = padding * seq_fps

        print(f"🔇 Eliminando silencios del archivo original con parámetros: {db_threshold}dB, duración: {min_dur}s")
        print(f"   • Padding: {frames_ui:.0f} frames ({padding:.3f}s) al inicio y final de cada voz")
        print("⏳ 1. Escaneando niveles de audio con FFmpeg...")

        cmd = [FFMPEG_PATH, "-hide_banner", "-i", ruta, "-af", f"silencedetect=noise={db_threshold}dB:d={min_dur}", "-f", "null", "-"]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
            
        silences = []
        current_start = None
        for line in result.stderr.split('\n'):
            if 'silence_start:' in line:
                m = re.search(r'silence_start:\s*([\d\.]+)', line)
                if m: current_start = float(m.group(1))
            elif 'silence_end:' in line:
                m = re.search(r'silence_end:\s*([\d\.]+)', line)
                if m and current_start is not None:
                    silences.append({'start': current_start, 'end': float(m.group(1))})
                    current_start = None
                    
        keep_segments = []
        dur_match = re.search(r'Duration:\s*(\d{2}):(\d{2}):([\d\.]+)', result.stderr)
        total_dur = 0
        if dur_match:
            h, m, s = float(dur_match.group(1)), float(dur_match.group(2)), float(dur_match.group(3))
            total_dur = h*3600 + m*60 + s
        else:
            total_dur = 999999
            
        def _snap_to_frame_safe(seconds, fps):
            frame = round(seconds * fps)
            exact_seconds = frame / fps
            return exact_seconds + 0.0005

        last_end = 0.0
        for s in silences:
            # v1.1.0: un silencio más corto que 2x el margen no se corta; antes los
            # segmentos se solapaban y el audio se escuchaba repetido.
            if (s['end'] - s['start']) <= 2 * padding:
                continue
            k_start = max(0.0, last_end)
            if keep_segments:
                k_start = max(k_start, keep_segments[-1]["end"])
            # El corte final de la voz se extiende adentrándose en el silencio
            k_end = s['start'] + padding
            if k_end > k_start:
                keep_segments.append({
                    "start": _snap_to_frame_safe(k_start, seq_fps),
                    "end": _snap_to_frame_safe(k_end, seq_fps)
                })
            # La siguiente voz comienza adentrándose hacia atrás (margen previo) en el silencio
            last_end = s['end'] - padding
            
        if total_dur == 999999:
            print("⚠️ No pude leer la duración total; el tramo final después del último silencio podría no incluirse.")
        if last_end < total_dur and total_dur != 999999:
            keep_segments.append({
                "start": _snap_to_frame_safe(max(0.0, last_end), seq_fps),
                "end": _snap_to_frame_safe(total_dur, seq_fps)
            })
            
        if not keep_segments:
            print("⚠️ No se generaron recortes de voz. Revisa los niveles de decibelios.")
            return
            
        safe_json = json.dumps(keep_segments)
        
        print(f"✅ ¡Encontré {len(silences)} silencios!")
        print("🎬 Duplicando la secuencia y aplicando los recortes...")
        
        # IMPORTANTE: Llamar a hostscript con false (isVertical), false (isTimelineTime)
        # Esto instruye a Premiere a usar los timestamps relativos al raw de la source.
        hostscript_path = HOSTSCRIPT_PATH.replace("\\", "/")
        jsx_call = (
            f"$.evalFile({json.dumps(hostscript_path)}); "
            "createCutSequence("
            f"{json.dumps(ruta)}, "
            f"{json.dumps(safe_json)}, "
            f"{json.dumps('Sin Silencios')}, "
            "false, false)"
        )
        
        # Calcular timeout dinámico según la duración del video
        if total_dur <= 300:
            dynamic_timeout = 60.0    # 1 min para videos <= 5 mins
        elif total_dur <= 600:
            dynamic_timeout = 300.0   # 5 mins para videos <= 10 mins
        else:
            dynamic_timeout = 600.0   # 10 mins para videos > 10 mins
            
        result_jsx = await jsx_eval(jsx_call, timeout=dynamic_timeout)
        
        try:
            res_json = json.loads(result_jsx)
            if res_json.get("error"):
                print(f"❌ Error de Premiere: {res_json['error']}")
            else:
                print(f"🚀 {res_json.get('message', '¡Secuencia creada exitosamente!')}")
        except:
            if "error" in str(result_jsx).lower() or "exception" in str(result_jsx).lower():
                print(f"❌ Error en la ejecución JSX: {result_jsx}")
            else:
                print(f"🚀 Secuencia creada exitosamente.")

    except Exception as exc:
        print(f"❌ Error al procesar silencios: {exc}")
        sys.exit(1)

