import json
import math
import os
import re
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import copy
from urllib.parse import unquote

from modules.bridge import jsx_eval
from modules.config import BASE_DIR, FFMPEG_PATH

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

def _log(msg):
    """Imprime y fuerza flush para que el UI lo muestre en tiempo real."""
    print(msg)
    sys.stdout.flush()


# ═══════════════════════════════════════════════════════════════
# UTILIDADES DE TIEMPO / XML (reutilizables por otros módulos)
# ═══════════════════════════════════════════════════════════════

def _rate_fps(node, default_fps):
    """FPS real de un nodo con <rate> (respeta NTSC: 30 -> 29.97)."""
    if node is None:
        return default_fps
    tb_el = node.find("rate/timebase")
    if tb_el is None or not (tb_el.text or "").strip():
        return default_fps
    try:
        fps = float(tb_el.text)
    except ValueError:
        return default_fps
    if fps <= 0:
        return default_fps
    ntsc_el = node.find("rate/ntsc")
    if ntsc_el is not None and (ntsc_el.text or "").strip().upper() == "TRUE":
        fps = fps * 1000.0 / 1001.0
    return fps

def _norm_media_path(p):
    """Normaliza rutas de archivo y pathurl (file://localhost/C%3a/...) para compararlas."""
    if not p:
        return ""
    p = unquote(p.strip())
    if p.lower().startswith("file://"):
        p = p[7:]
        if p.lower().startswith("localhost"):
            p = p[9:]
    if re.match(r'^/[A-Za-z]:', p):
        p = p[1:]
    return os.path.normcase(os.path.normpath(p))

def _merge_ranges(ranges):
    """Une rangos (a, b) que se solapan o se tocan."""
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]

def _int_text(el):
    if el is None or el.text is None:
        return None
    try:
        return int(float(el.text.strip()))
    except ValueError:
        return None

def _sequence_end_frame(root):
    """Último frame ocupado de la secuencia principal."""
    seq_end = 0
    for media_type in ["video", "audio"]:
        media_node = root.find(f".//sequence/media/{media_type}")
        if media_node is None:
            continue
        for track in media_node.findall("track"):
            for clipitem in track.findall("clipitem"):
                end_v = _int_text(clipitem.find("end"))
                if end_v is not None and end_v > seq_end:
                    seq_end = end_v
    if seq_end <= 0:
        seq_end = _int_text(root.find(".//sequence/duration")) or 0
    return seq_end

def _collect_reference_clips(root, ruta, seq_fps):
    """Encuentra en la secuencia los clips que usan el archivo analizado por FFmpeg.

    Devuelve lista de (timeline_start, timeline_end, source_in, clip_fps).
    Prioridad: audio con ruta exacta > video con ruta exacta > mismo nombre de archivo.
    """
    file_paths = {}
    for f in root.iter("file"):
        fid = f.get("id")
        pu = f.find("pathurl")
        if fid and pu is not None and pu.text:
            file_paths[fid] = _norm_media_path(pu.text)

    target = _norm_media_path(ruta)
    target_base = os.path.basename(target)

    buckets = {("audio", "exact"): [], ("video", "exact"): [],
               ("audio", "base"): [], ("video", "base"): []}

    for media_type in ["audio", "video"]:
        media_node = root.find(f".//sequence/media/{media_type}")
        if media_node is None:
            continue
        for track in media_node.findall("track"):
            for clipitem in track.findall("clipitem"):
                enabled = clipitem.find("enabled")
                if enabled is not None and (enabled.text or "").strip().upper() == "FALSE":
                    continue
                file_el = clipitem.find("file")
                if file_el is None:
                    continue
                fpath = file_paths.get(file_el.get("id"), "")
                if not fpath:
                    continue
                ts = _int_text(clipitem.find("start"))
                te = _int_text(clipitem.find("end"))
                cin = _int_text(clipitem.find("in"))
                if ts is None or te is None or ts < 0 or te < 0 or te <= ts:
                    continue
                if cin is None or cin < 0:
                    cin = 0
                cfps = _rate_fps(clipitem, seq_fps)
                entry = (ts, te, cin, cfps)
                if fpath == target:
                    buckets[(media_type, "exact")].append(entry)
                elif os.path.basename(fpath) == target_base:
                    buckets[(media_type, "base")].append(entry)

    for key in [("audio", "exact"), ("video", "exact"), ("audio", "base"), ("video", "base")]:
        if buckets[key]:
            return buckets[key]
    return []

def _source_ranges_to_timeline(ref_clips, remove_src, seq_fps):
    """Convierte rangos a eliminar (segundos del archivo fuente) a frames de la línea de tiempo.

    Redondeo conservador: el inicio del corte se redondea hacia arriba y el final hacia abajo,
    así nunca se corta un frame de voz por redondeo.
    """
    remove_tl = []
    for ts, te, cin, cfps in ref_clips:
        ratio = (seq_fps / cfps) if cfps > 0 else 1.0
        for a, b in remove_src:
            ta = ts + (a * cfps - cin) * ratio
            tb = ts + (b * cfps - cin) * ratio
            if tb <= ts or ta >= te:
                continue
            ra = max(ts, int(math.ceil(ta - 1e-6)))
            rb = min(te, int(math.floor(tb + 1e-6)))
            if rb > ra:
                remove_tl.append((ra, rb))
    return _merge_ranges(remove_tl)

def _keep_from_remove(remove_tl, seq_end):
    keep = []
    cursor = 0
    for ra, rb in remove_tl:
        if ra > cursor:
            keep.append((cursor, ra))
        cursor = max(cursor, rb)
    if seq_end > cursor:
        keep.append((cursor, seq_end))
    return keep


_RESOLVED_ROOTS = set()


def _resolve_transitions(root):
    """v1.1.0: Premiere escribe start/end = -1 en los clips que tocan una transición.

    Se calcula el punto de corte real (end = start + (out - in), y start = fin del clip
    anterior) y se quitan las transiciones: al reconstruir la secuencia quedarían en su
    posición vieja y desincronizarían el video. Devuelve cuántas transiciones se quitaron.
    """
    if id(root) in _RESOLVED_ROOTS:
        return 0
    removed = 0
    for media_type in ["video", "audio"]:
        media_node = root.find(f".//sequence/media/{media_type}")
        if media_node is None:
            continue
        for track in media_node.findall("track"):
            prev_end = None
            for item in list(track):
                if item.tag == "transitionitem":
                    t_s, t_e = _int_text(item.find("start")), _int_text(item.find("end"))
                    if prev_end is None and t_s is not None and t_e is not None and t_s >= 0:
                        prev_end = (t_s + t_e) // 2
                    track.remove(item)
                    removed += 1
                    continue
                if item.tag != "clipitem":
                    continue
                s_el, e_el = item.find("start"), item.find("end")
                i_v, o_v = _int_text(item.find("in")), _int_text(item.find("out"))
                if s_el is None or e_el is None:
                    continue
                s_v, e_v = _int_text(s_el), _int_text(e_el)
                length = (o_v - i_v) if (i_v is not None and o_v is not None and o_v > i_v >= 0) else None
                if (s_v is None or s_v < 0) and prev_end is not None:
                    s_v = prev_end
                if (s_v is None or s_v < 0) and e_v is not None and e_v >= 0 and length:
                    s_v = e_v - length
                if (e_v is None or e_v < 0) and s_v is not None and s_v >= 0 and length:
                    e_v = s_v + length
                if s_v is not None and s_v >= 0 and e_v is not None and e_v > s_v:
                    s_el.text, e_el.text = str(s_v), str(e_v)
                    prev_end = e_v
                else:
                    prev_end = None
    _RESOLVED_ROOTS.add(id(root))
    return removed


def _apply_keep_frames(root, keep_frames, reorder=False):
    """Reconstruye todas las pistas dejando solo los rangos keep_frames (frames de timeline),
    colocados uno detrás de otro en el orden recibido. Devuelve la nueva duración en frames."""
    _resolve_transitions(root)
    # Guardar definiciones completas de <file> antes de modificar (por si el clip que la
    # contenía queda eliminado y los demás solo tienen la referencia vacía).
    full_file_defs = {}
    for f in root.iter("file"):
        fid = f.get("id")
        if fid and len(f) > 0 and fid not in full_file_defs:
            full_file_defs[fid] = copy.deepcopy(f)

    total_duration_frames = sum(k_end - k_start for k_start, k_end in keep_frames)
    new_timeline_offsets = []
    offset = 0
    for k_start, k_end in keep_frames:
        new_timeline_offsets.append(offset)
        offset += (k_end - k_start)

    all_tracks = []
    for media_type in ["video", "audio"]:
        media_node = root.find(f".//sequence/media/{media_type}")
        if media_node is None:
            continue

        for track in media_node.findall("track"):
            all_tracks.append(track)
            original_clips = track.findall("clipitem")
            new_clipitems = []

            for clipitem in original_clips:
                start_el = clipitem.find("start")
                end_el = clipitem.find("end")
                in_el = clipitem.find("in")
                out_el = clipitem.find("out")

                # Clips sin start/end definido se mantienen sin cambios
                if start_el is None or end_el is None:
                    new_clipitems.append(clipitem)
                    continue
                if start_el.text == "-1" or end_el.text == "-1":
                    new_clipitems.append(clipitem)
                    continue

                orig_start = int(start_el.text)
                orig_end = int(end_el.text)
                orig_in = int(in_el.text) if in_el is not None and in_el.text != "-1" else -1

                clip_id = clipitem.get("id")

                # Para cada keep_frame, verificar overlap con este clip
                for idx, (k_start, k_end) in enumerate(keep_frames):
                    overlap_start = max(orig_start, k_start)
                    overlap_end = min(orig_end, k_end)

                    if overlap_start < overlap_end:
                        overlap_len = overlap_end - overlap_start

                        new_clip = copy.deepcopy(clipitem)

                        # ID único por segmento (y enlaces audio/video apuntando al mismo segmento)
                        if clip_id:
                            new_clip.set("id", f"{clip_id}-s{idx}")
                        for link in new_clip.findall("link"):
                            ref = link.find("linkclipref")
                            if ref is not None and ref.text:
                                ref.text = f"{ref.text.strip()}-s{idx}"

                        # Posición en la nueva timeline
                        new_t_start = new_timeline_offsets[idx] + (overlap_start - k_start)
                        new_t_end = new_t_start + overlap_len

                        new_clip.find("start").text = str(new_t_start)
                        new_clip.find("end").text = str(new_t_end)

                        # SIEMPRE ajustar in/out del source para cada sub-clip
                        # Si orig_in era -1 significa "desde el inicio" = frame 0
                        effective_in = orig_in if orig_in != -1 else 0
                        new_s_in = effective_in + (overlap_start - orig_start)
                        new_s_out = new_s_in + overlap_len
                        if new_clip.find("in") is not None:
                            new_clip.find("in").text = str(new_s_in)
                        if new_clip.find("out") is not None:
                            new_clip.find("out").text = str(new_s_out)

                        # Eliminar pproTicksIn y pproTicksOut para obligar a Premiere a recalcular desde in/out
                        for tick_node in ["pproTicksIn", "pproTicksOut"]:
                            el = new_clip.find(tick_node)
                            if el is not None:
                                new_clip.remove(el)

                        new_clipitems.append((new_t_start, new_clip))
                        continue

            # Ordenar por posición en la nueva timeline (solo si los rangos se reordenan)
            normalized = []
            for item in new_clipitems:
                if isinstance(item, tuple):
                    normalized.append(item)
                else:
                    st = _int_text(item.find("start"))
                    normalized.append((st if st is not None else -1, item))
            if reorder:
                normalized.sort(key=lambda x: x[0])

            # Reemplazar clips en el track
            for old_clip in track.findall("clipitem"):
                track.remove(old_clip)
            for _, new_clip in normalized:
                track.append(new_clip)

    # Reparar enlaces: quitar los que apuntan a clips inexistentes y actualizar clipindex
    positions = {}
    for track in all_tracks:
        ci = 0
        for clip in track.findall("clipitem"):
            ci += 1
            cid = clip.get("id")
            if cid:
                positions[cid] = ci
    for track in all_tracks:
        for clip in track.findall("clipitem"):
            for link in list(clip.findall("link")):
                ref = link.find("linkclipref")
                if ref is None or not ref.text:
                    continue
                key = ref.text.strip()
                if key not in positions:
                    clip.remove(link)
                    continue
                ci_el = link.find("clipindex")
                if ci_el is not None:
                    ci_el.text = str(positions[key])

    # Asegurar que la primera aparición de cada <file> tenga la definición completa
    seen = set()
    for f in root.iter("file"):
        fid = f.get("id")
        if not fid or fid in seen:
            continue
        seen.add(fid)
        if len(f) == 0 and fid in full_file_defs:
            for child in full_file_defs[fid]:
                f.append(copy.deepcopy(child))

    # Actualizar duración de la secuencia
    duration_node = root.find(".//sequence/duration")
    if duration_node is not None:
        duration_node.text = str(total_duration_frames)

    return total_duration_frames


async def handle_silence_xml_action(prompt, ruta=None, seq_name="Secuencia"):
    """Detecta silencios y corta la secuencia activa usando FCP XML.
    
    Flujo ultra rápido:
    1. Exportar secuencia activa como FCP XML desde Premiere (~1-3s)
    2. FFmpeg analiza SOLO el audio con -vn (~3-10s para 40 min de video)
    3. Python construye el XML con los cortes (~instantáneo)
    4. Importar el XML en Premiere (~1-2s)
    
    Total esperado: 5-15 segundos para un video de 40 minutos.
    """
    if not ruta or not os.path.exists(ruta):
        _log("❌ Error: No se encontró el archivo de video/audio original.")
        sys.exit(1)

    parts = shlex.split(prompt)
    db_threshold = _parse_float_arg(parts, "--thresh", -35.0)
    min_dur = _clamp(_parse_float_arg(parts, "--min_silence", 0.5), 0.01, 60.0)
    fps_padding_raw = _parse_float_arg(parts, "--fps_padding", -1.0)
    padding_seconds_fallback = _clamp(_parse_float_arg(parts, "--padding", 0.1), 0.0, 5.0)

    t_total_start = time.time()

    try:
        _log("\n🤖 Respuesta de Pivot AI:")
        _log("⚡ Iniciando Eliminación de Silencios vía XML (Ultra Rápido)")
        
        # ─── PASO 1: Exportar XML desde Premiere ───
        _log("⏳ 1/5 Exportando secuencia a XML...")
        t0 = time.time()
        
        temp_xml_path = os.path.join(BASE_DIR, "temp_sequence.xml").replace("\\", "/")
        cut_xml_path = os.path.join(BASE_DIR, "cut_sequence.xml").replace("\\", "/")
        
        # Eliminar archivos anteriores para evitar popups de "Sobrescribir"
        for f in [temp_xml_path, cut_xml_path]:
            if os.path.exists(f):
                try: os.remove(f)
                except: pass

        export_jsx = f"exportActiveSequenceToXML({json.dumps(temp_xml_path)});"
        res_export = await jsx_eval(export_jsx, timeout=60.0)
        
        # Verificar resultado
        if isinstance(res_export, dict) and res_export.get("error"):
            _log(f"❌ Error al exportar XML: {res_export['error']}")
            return
        if isinstance(res_export, str):
            try:
                parsed = json.loads(res_export)
                if parsed.get("error"):
                    _log(f"❌ Error al exportar XML: {parsed['error']}")
                    return
            except:
                pass
                
        if not os.path.exists(temp_xml_path):
            _log("❌ Error: Premiere no generó el archivo XML.")
            return

        _log(f"✅ XML exportado ({time.time() - t0:.1f}s)")

        # ─── PASO 2: Leer XML y detectar FPS ───
        _log("⏳ 2/5 Leyendo FPS del XML...")
        tree = ET.parse(temp_xml_path)
        root = tree.getroot()
        
        # FPS REAL de la secuencia (29.97 en NTSC, no 30). Usar 30 en lugar de 29.97
        # producía un desfase acumulativo (~1 frame cada 33 s) que cortaba palabras.
        seq_node = root.find(".//sequence")
        seq_fps = _rate_fps(seq_node, 30.0)

        if fps_padding_raw >= 0:
            padding = fps_padding_raw / seq_fps
        else:
            padding = padding_seconds_fallback

        # ─── PASO 3: Detectar silencios con FFmpeg (SOLO AUDIO) ───
        _log(f"⏳ 3/5 Escaneando audio con FFmpeg ({db_threshold}dB)...")
        t0 = time.time()
        
        cmd = [
            FFMPEG_PATH, "-hide_banner", "-nostdin",
            "-i", ruta,
            "-vn",  # ← CLAVE: ignorar video, solo procesar audio = velocidad x10-x50
            "-af", f"silencedetect=noise={db_threshold}dB:d={min_dur}",
            "-f", "null", "-"
        ]
        
        # Timeout de 15 minutos para videos muy largos o PCs lentas
        try:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=900,
                stdin=subprocess.DEVNULL
            )
        except subprocess.TimeoutExpired:
            _log("❌ Error: FFmpeg tardó más de 15 minutos. Algo anda mal.")
            return
        except Exception as e:
            _log(f"❌ Error ejecutando FFmpeg: {e}")
            return

        # Duración total del archivo
        dur_match = re.search(r'Duration:\s*(\d+):(\d{2}):([\d\.]+)', result.stderr)
        if dur_match:
            h, mi, s = float(dur_match.group(1)), float(dur_match.group(2)), float(dur_match.group(3))
            total_dur = h * 3600 + mi * 60 + s
        else:
            total_dur = None
            
        # Parsear silencios (acepta tiempos negativos, p. ej. "silence_start: -0.0013")
        silences = []
        current_start = None
        for line in result.stderr.split('\n'):
            if 'silence_start:' in line:
                m = re.search(r'silence_start:\s*(-?[\d\.]+)', line)
                if m: current_start = max(0.0, float(m.group(1)))
            elif 'silence_end:' in line:
                m = re.search(r'silence_end:\s*(-?[\d\.]+)', line)
                if m and current_start is not None:
                    silences.append({'start': current_start, 'end': float(m.group(1))})
                    current_start = None
        # Silencio que llega hasta el final del archivo (FFmpeg no imprime silence_end)
        if current_start is not None:
            silences.append({'start': current_start, 'end': total_dur if total_dur else 1e7})
            
        _log(f"✅ {len(silences)} silencios detectados ({time.time() - t0:.1f}s)")

        # ─── PASO 4: Construir XML con cortes ───
        _log("⏳ 4/5 Construyendo XML con cortes...")
        t0 = time.time()
        
        # Rangos a eliminar en tiempo del ARCHIVO FUENTE, dejando 'padding' de aire
        # antes y después de cada palabra. Si el silencio es más corto que 2×padding
        # no se corta (antes se generaban segmentos solapados que repetían audio).
        remove_src = []
        for s in silences:
            a = s['start'] + padding
            b = s['end'] - padding
            if b > a:
                remove_src.append((a, b))

        seq_end = _sequence_end_frame(root)
        if seq_end <= 0:
            _log("⚠️ La secuencia está vacía.")
            return

        # Mapear el tiempo del archivo a la línea de tiempo usando la posición e In
        # real de cada clip (antes se asumía que el clip empezaba en 0 con In=0,
        # lo que corría los cortes si el clip estaba recortado o desplazado).
        n_tr = _resolve_transitions(root)
        if n_tr:
            _log(f"   ℹ️ Se quitaron {n_tr} transiciones para poder cortar con precisión.")
        ref_clips = _collect_reference_clips(root, ruta, seq_fps)
        if ref_clips:
            _log(f"   🎯 {len(ref_clips)} clip(s) del archivo analizado encontrados en la secuencia")
        else:
            _log("   ⚠️ No se identificó el clip en el XML; se asume que el video empieza en 0.")
            ref_clips = [(0, seq_end, 0, seq_fps)]

        remove_tl = _source_ranges_to_timeline(ref_clips, remove_src, seq_fps)
        keep_frames = _keep_from_remove(remove_tl, seq_end)

        if not keep_frames:
            _log("⚠️ No se generaron recortes. El video podría ser puro silencio.")
            return

        # Renombrar la secuencia: "Silencios + NombreOriginal + XML"
        seq_name_node = root.find(".//sequence/name")
        if seq_name_node is not None:
            seq_name_node.text = f"Silencios + {seq_name} + XML"

        total_duration_frames = _apply_keep_frames(root, keep_frames)

        # Guardar XML
        tree.write(cut_xml_path, encoding="utf-8", xml_declaration=True)
        
        tiempo_ahorrado = (seq_end - total_duration_frames) / seq_fps if seq_fps > 0 else 0
        
        _log(f"✅ XML listo: {len(keep_frames)} cortes ({time.time() - t0:.1f}s)")

        # ─── PASO 5: Importar en Premiere ───
        _log("⏳ 5/5 Importando en Premiere...")
        t0 = time.time()
        import_jsx = f"importXMLSequence({json.dumps(cut_xml_path)});"
        res_import = await jsx_eval(import_jsx, timeout=30.0)
        
        if isinstance(res_import, dict) and res_import.get("error"):
            _log(f"⚠️ Advertencia al importar: {res_import['error']}")
        
        t_total = time.time() - t_total_start
        _log(f"🚀 ¡Listo en {t_total:.1f}s! Secuencia \"Silencios + {seq_name} + XML\" creada.")
        if tiempo_ahorrado > 0:
            _log(f"   Eliminados {tiempo_ahorrado:.0f}s de silencio ({len(remove_tl)} cortes)")
        
    except Exception as exc:
        _log(f"❌ Error al procesar silencios por XML: {exc}")
        import traceback
        traceback.print_exc()
        sys.stdout.flush()
        sys.exit(1)
