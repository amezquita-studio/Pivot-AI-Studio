# modules/clips_ia.py: Clips IA (v1.1.0) = Extraer Reels + Crear Hooks + Segmentos en un solo botón
#
# Modos:
#   reels      Los mejores momentos para Reels/TikTok/Shorts: tramo continuo o varios fragmentos unidos,
#              vertical 1080x1920 con el video escalado para llenar la pantalla, título, texto de gancho,
#              descripción y puntuación. Opcional: quitar silencios dentro de cada reel.
#   hooks      Momentos cortos muy potentes para abrir un video: avance (hooks unidos), avance + video
#              completo, o separados. Opcional: quitar silencios.
#   segmentos  Divide TODO el video por temas sin quitar nada: cada corte cae en una pausa entre frases.
#
# Analiza la SECUENCIA EDITADA completa (todos los clips y archivos) con tiempos reales y crea
# secuencias NUEVAS por FCP XML (la original no se toca). Reutiliza la lectura/transcripción del Kit
# de Publicación y el rearmado probado de Eliminar Silencios / Estructura IA.
# Entrada: /action clips_ia @file:<json>   Salida para el panel: "[CLIPS_CARDS]" + JSON.
import asyncio
import copy
import json
import math
import os
import sys
import time
import xml.etree.ElementTree as ET

from modules.kit_publicacion import sequence_audio, transcribe, fmt_time, slug, ask_llm, _read_payload

OUT_ROOT = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Clips IA")
VW, VH = 1080, 1920
REEL_RANGES = {"corto": (15, 30), "medio": (30, 60), "largo": (60, 90)}
HOOK_RANGES = {"corto": (4, 8), "medio": (8, 15), "largo": (15, 25)}
SEG_RANGES = {"auto": None, "corto": (120, 300), "medio": (300, 600), "largo": (600, 1200)}


def log(msg):
    print(msg, flush=True)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v or "")
        if ":" in s:
            sec = 0.0
            for p in s.split(":"):
                try:
                    sec = sec * 60 + float(p)
                except ValueError:
                    return None
            return sec
        return None


def transcript_block(lines, limit=150000):
    rows = [f"[{l['s']:.1f}-{l['e']:.1f}] {l['t']}" for l in lines]
    text = "\n".join(rows)
    if len(text) > limit:
        step = max(1, round(len(text) / limit))
        text = "\n".join(r for i, r in enumerate(rows) if i % step == 0)
    return text


# ======================================================================== ajuste a frases reales
def snap_range(a, b, lines, duration):
    """Inicio en el comienzo de una frase y fin en el final de una frase (nunca corta palabras)."""
    if not lines:
        return max(0.0, a), min(duration, b)
    starts = [l["s"] for l in lines]
    ends = [l["e"] for l in lines]
    s = min(starts, key=lambda x: abs(x - a))
    e = min((x for x in ends if x > s), key=lambda x: abs(x - b), default=b)
    return max(0.0, s - 0.12), min(duration, e + 0.2)


def total(ranges):
    return sum(b - a for a, b in ranges)


def overlaps(r, used):
    return any(a < ub and b > ua for a, b in r for ua, ub in used)


# ======================================================================== silencios (motor probado)
def silence_cuts(wav, padding=0.1, min_dur=0.45):
    """Silencios de la mezcla de la secuencia (misma lógica que Eliminar Silencios, umbral automático)."""
    try:
        from modules.engine import audio
        if audio.fast_available():
            peaks, rms = audio.level_profile(wav)
            thr = audio.auto_threshold_from_rms(rms)["threshold"]
            sil = audio.silences_from_peaks(peaks, thr, min_dur)
        else:
            thr = audio.estimate_threshold(wav)["threshold"]
            sil, _ = audio.detect_silences(wav, thr, min_dur)
    except Exception as e:
        log(f"   ⚠️ No pude analizar los silencios ({e}); sigo sin quitarlos.")
        return []
    return [(a + padding, b - padding) for a, b in sil if (b - a) > 2 * padding]


def remove_silences(ranges, cuts, min_piece=0.15):
    from modules.engine import intervals as iv
    out = []
    for a, b in ranges:
        for x, y in iv.subtract([(a, b)], cuts):
            if y - x >= min_piece:
                out.append((x, y))
    return out


# ======================================================================== IA por modo
def _common(opts, name, duration):
    extra = f"\nINSTRUCCIONES DEL CREADOR: {opts['instrucciones']}" if opts.get("instrucciones") else ""
    return f'VIDEO: "{name}" · duración {fmt_time(duration)} ({duration:.0f} s).{extra}'


def prompt_reels(opts, name, duration, lines):
    lo, hi = REEL_RANGES.get(opts.get("duracion") or "medio", (30, 60))
    n = int(opts.get("cantidad") or 5)
    multi = opts.get("corte") == "fragmentos"
    return f"""Eres editor experto en contenido viral (Reels, TikTok, Shorts). {_common(opts, name, duration)}
Encuentra los {n} MEJORES reels de este video. Cada reel debe funcionar SOLO, sin ver el video completo:
gancho fuerte en el primer segundo, una idea completa y un final con cierre (no a mitad de frase).
- Duración de cada reel: entre {lo} y {hi} segundos.
- {'Puedes unir 2 a 5 fragmentos de distintas partes si juntos cuentan algo con sentido (más dinámico). Cada fragmento debe ser una frase o idea completa.' if multi else 'Cada reel es UN SOLO tramo continuo del video.'}
- Los reels no deben repetirse ni solaparse; repártelos por todo el video y ordénalos del más al menos viral.
- Usa los tiempos en segundos de la transcripción (inicio de la primera frase, fin de la última).
Para cada reel da: título corto, texto en pantalla para el gancho (máx. 8 palabras), descripción para publicar con
2-3 hashtags, puntuación de 1 a 100 y por qué funciona. Idioma: el de la transcripción.

Responde SOLO JSON:
{{"items": [{{"title": "...", "hook_text": "...", "caption": "...", "score": 90, "why": "...",
             "fragments": [{{"start": 12.3, "end": 41.0}}]}}]}}

TRANSCRIPCIÓN [inicio-fin en segundos]:
{transcript_block(lines)}"""


def prompt_hooks(opts, name, duration, lines):
    lo, hi = HOOK_RANGES.get(opts.get("duracion") or "medio", (8, 15))
    n = int(opts.get("cantidad") or 4)
    return f"""Eres experto en retención de YouTube y redes. {_common(opts, name, duration)}
Elige los {n} momentos MÁS potentes para usar como hooks (ganchos) al inicio del video: frases sorprendentes,
revelaciones, datos fuertes, emoción o tensión que hagan que la gente se quede a ver todo.
- Cada hook: entre {lo} y {hi} segundos, una frase o idea completa (no cortes palabras), que genere curiosidad
  sin contar el final.
- Repártelos por todo el video y no los repitas. Ordénalos en el orden en que mejor funcionan como avance
  (el más fuerte primero).
- Tiempos en segundos de la transcripción.
Para cada hook: título corto, por qué engancha y puntuación de 1 a 100. Idioma: el de la transcripción.

Responde SOLO JSON:
{{"items": [{{"title": "...", "why": "...", "score": 92, "fragments": [{{"start": 120.4, "end": 131.0}}]}}]}}

TRANSCRIPCIÓN [inicio-fin en segundos]:
{transcript_block(lines)}"""


def prompt_segments(opts, name, duration, lines):
    rng = SEG_RANGES.get(opts.get("duracion") or "auto")
    n = opts.get("cantidad")
    target = (f"exactamente {int(n)} segmentos" if n and str(n) != "auto" else
              (f"segmentos de entre {rng[0] // 60} y {rng[1] // 60} minutos" if rng else "la cantidad de segmentos que pida el contenido (cada cambio claro de tema)"))
    return f"""Eres editor de podcasts y videos largos. {_common(opts, name, duration)}
Divide TODO el video en {target}, según los cambios de tema. No se elimina nada: los segmentos van uno tras
otro y cubren el video completo. Cada segmento empieza justo donde empieza un tema nuevo.
- "start" en segundos: el inicio de la frase donde empieza el tema (el primero empieza en 0).
- Para cada segmento: título atractivo (como título de video), resumen de 1 frase y 2-3 palabras clave.
Idioma: el de la transcripción.

Responde SOLO JSON:
{{"items": [{{"start": 0, "title": "...", "summary": "...", "keywords": ["..."]}}]}}

TRANSCRIPCIÓN [inicio-fin en segundos]:
{transcript_block(lines)}"""


# ======================================================================== validación
def clean_clips(data, lines, duration, lo, hi, n, cuts=None):
    items, used = [], []
    for it in data.get("items") or []:
        frs = []
        for f in it.get("fragments") or ([{"start": it.get("start"), "end": it.get("end")}] if it.get("start") is not None else []):
            a, b = _num(f.get("start")), _num(f.get("end"))
            if a is None or b is None or b <= a or a >= duration:
                continue
            frs.append(snap_range(a, min(b, duration), lines, duration))
        frs = sorted(set(frs), key=lambda r: r[0]) if not it.get("keep_order") else frs
        merged = []
        for a, b in frs:  # fragmentos que se tocan se unen
            if merged and a <= merged[-1][1] + 0.3:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b))
            else:
                merged.append((a, b))
        if not merged or overlaps(merged, used):
            continue
        dur = total(merged)
        if dur < lo * 0.6 or dur > hi * 1.5:  # muy fuera de lo pedido
            continue
        used += merged
        final = remove_silences(merged, cuts) if cuts else merged
        try:
            score = max(1, min(100, int(float(it.get("score") or 0)))) or None
        except (TypeError, ValueError):
            score = None
        items.append({"title": str(it.get("title") or "Clip").strip()[:70], "why": str(it.get("why") or "").strip()[:240],
                      "hook_text": str(it.get("hook_text") or "").strip()[:90], "caption": str(it.get("caption") or "").strip()[:600],
                      "score": score, "source": merged, "ranges": final,
                      "seconds": round(total(final), 1), "clock": fmt_time(merged[0][0])})
        if len(items) >= n:
            break
    return items


def clean_segments(data, lines, duration):
    """Cortes en la pausa entre dos frases; cubren todo el video sin dejar nada fuera."""
    gaps = [((lines[i]["e"] + lines[i + 1]["s"]) / 2) for i in range(len(lines) - 1)] if len(lines) > 1 else []
    starts = []
    for it in data.get("items") or []:
        s = _num(it.get("start"))
        if s is None or s >= duration - 20:
            continue
        if gaps and s > 1:
            s = min(gaps, key=lambda g: abs(g - s))
        starts.append((round(s, 2), it))
    starts.sort(key=lambda x: x[0])
    out = []
    for s, it in starts:
        if out and s - out[-1][0] < 20:  # segmentos de menos de 20 s se unen al anterior
            continue
        out.append((s, it))
    if not out:
        out = [(0.0, {"title": "Video completo"})]
    elif out[0][0] > 0:
        if out[0][0] < 20:
            out[0] = (0.0, out[0][1])
        else:
            out.insert(0, (0.0, {"title": "Introducción"}))
    segs = []
    for i, (s, it) in enumerate(out):
        e = out[i + 1][0] if i + 1 < len(out) else duration
        segs.append({"title": str(it.get("title") or f"Segmento {i + 1}").strip()[:70],
                     "why": str(it.get("summary") or "").strip()[:240],
                     "keywords": [str(k) for k in (it.get("keywords") or [])][:4],
                     "source": [(s, e)], "ranges": [(s, e)], "seconds": round(e - s, 1), "clock": fmt_time(s)})
    return segs


# ======================================================================== secuencias nuevas (FCP XML)
def _set(parent, tag, text):
    el = parent.find(tag)
    if el is None:
        el = ET.SubElement(parent, tag)
    el.text = str(text)
    return el


def make_vertical(root):
    """Secuencia 1080x1920 y cada clip de video escalado para llenar la pantalla (recorte centrado)."""
    fmt = root.find(".//sequence/media/video/format")
    if fmt is None:
        vid = root.find(".//sequence/media/video")
        fmt = ET.SubElement(vid, "format") if vid is not None else None
    if fmt is not None:
        sc = fmt.find("samplecharacteristics")
        if sc is None:
            sc = ET.SubElement(fmt, "samplecharacteristics")
        _set(sc, "width", VW)
        _set(sc, "height", VH)
    sizes = {}
    for f in root.iter("file"):
        w, h = f.find("media/video/samplecharacteristics/width"), f.find("media/video/samplecharacteristics/height")
        if f.get("id") and w is not None and h is not None:
            try:
                sizes[f.get("id")] = (int(w.text), int(h.text))
            except (TypeError, ValueError):
                pass
    for ci in root.findall(".//sequence/media/video/track/clipitem"):
        fe = ci.find("file")
        wh = sizes.get(fe.get("id")) if fe is not None else None
        if not wh or not wh[0] or not wh[1]:
            continue
        fill = max(VW / wh[0], VH / wh[1]) * 100.0
        motion = None
        for flt in ci.findall("filter"):
            eid = flt.find("effect/effectid")
            if eid is not None and (eid.text or "").strip().lower() == "basic":
                motion = flt
        if motion is None:
            motion = ET.SubElement(ci, "filter")
            eff = ET.SubElement(motion, "effect")
            _set(eff, "name", "Basic Motion")
            _set(eff, "effectid", "basic")
            _set(eff, "effectcategory", "motion")
            _set(eff, "effecttype", "motion")
            _set(eff, "mediatype", "video")
        eff = motion.find("effect")
        scale = None
        for p in eff.findall("parameter"):
            pid = p.find("parameterid")
            if pid is not None and (pid.text or "").strip().lower() == "scale":
                scale = p
        if scale is None:
            scale = ET.SubElement(eff, "parameter")
            _set(scale, "parameterid", "scale")
            _set(scale, "name", "Scale")
            _set(scale, "valuemin", 0)
            _set(scale, "valuemax", 1000)
            _set(scale, "value", round(fill, 2))
        else:  # si el clip ya tenía escala propia, se multiplica
            try:
                old = float(scale.find("value").text)
            except (AttributeError, TypeError, ValueError):
                old = 100.0
            _set(scale, "value", round(old * fill / 100.0, 2))


def _shift_for_gaps(root, boundaries, gap_frames):
    """Separa los clips: cada clip que empieza en o después de un límite se corre gap_frames por límite."""
    if not gap_frames or not boundaries:
        return 0
    for kind in ("video", "audio"):
        for ci in root.findall(f".//sequence/media/{kind}/track/clipitem"):
            st, en = ci.find("start"), ci.find("end")
            try:
                s, e = int(st.text), int(en.text)
            except (AttributeError, TypeError, ValueError):
                continue
            if s < 0:
                continue
            k = sum(1 for b in boundaries if s >= b)
            st.text, en.text = str(s + k * gap_frames), str(e + k * gap_frames)
    return len(boundaries) * gap_frames


async def build_sequence(base_root, name, items, fps, seq_end, vertical, gap_s=0.0, markers=True):
    """Una secuencia nueva con los items (cada uno con sus rangos en segundos) en el orden recibido."""
    from modules.action_silencios_xml import _apply_keep_frames
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    root = copy.deepcopy(base_root)
    keep, starts = [], []
    for it in items:
        starts.append(sum(b - a for a, b in keep))
        for a, b in it["ranges"]:
            fa = max(0, int(math.floor(a * fps + 1e-6)))
            fb = min(seq_end, int(math.ceil(b * fps - 1e-6)))
            if fb - fa < 2:
                continue
            if keep and fa >= keep[-1][0] and fa <= keep[-1][1] and not (starts[-1] == sum(y - x for x, y in keep)):
                keep[-1] = (keep[-1][0], max(keep[-1][1], fb))
            else:
                keep.append((fa, fb))
    if not keep:
        return None
    n = root.find(".//sequence/name")
    if n is not None:
        n.text = name
    total_frames = _apply_keep_frames(root, keep, reorder=True)
    gap_frames = int(round(gap_s * fps))
    extra = _shift_for_gaps(root, starts[1:], gap_frames)
    starts = [s + i * gap_frames for i, s in enumerate(starts)]
    d = root.find(".//sequence/duration")
    if d is not None:
        d.text = str(total_frames + extra)
    seq = root.find(".//sequence")
    for old in seq.findall("marker"):
        seq.remove(old)
    if markers and len(items) > 1:
        for pos, it in zip(starts, items):
            mk = ET.SubElement(seq, "marker")
            ET.SubElement(mk, "comment").text = (it.get("why") or "Pivot AI - Clips IA")[:200]
            ET.SubElement(mk, "name").text = it["title"][:60]
            ET.SubElement(mk, "in").text = str(int(pos))
            ET.SubElement(mk, "out").text = "-1"
    if vertical:
        make_vertical(root)
    path = os.path.join(work_dir(), f"{slug(name)}.xml")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    await tl.import_sequence(path)
    return {"name": name, "seconds": round((total_frames + extra) / fps, 1)}


# ======================================================================== flujo
async def create_clips(opts, selected):
    t0 = time.time()
    mode = opts.get("modo") or "reels"
    label = {"reels": "Reels", "hooks": "Hooks", "segmentos": "Segmentos"}.get(mode, mode)
    log(f"✂️ Clips IA · {label}")
    log("⏳ 1/4 Leyendo toda tu secuencia (todos los clips)...")
    t = time.time()
    wav, duration, name, info = await sequence_audio(opts.get("pistas") or "1")
    log(f"   🎚️ {info['clips']} clips de {info['files']} archivo(s) · {fmt_time(duration)} · {time.time() - t:.1f}s")
    log("⏳ 2/4 Transcribiendo con tiempos reales...")
    t = time.time()
    lines, engine = await transcribe(wav, opts.get("transcripcion") or "auto", selected)
    if not lines:
        raise RuntimeError("no encontré voz en la secuencia")
    log(f"   📝 {len(lines)} frases ({engine}) · {time.time() - t:.1f}s")

    log(f"⏳ 3/4 La IA está buscando los mejores {label.lower()}...")
    t = time.time()
    cuts = None
    if mode in ("reels", "hooks") and opts.get("silencios", True):
        cuts = await asyncio.to_thread(silence_cuts, wav)
    if mode == "reels":
        lo, hi = REEL_RANGES.get(opts.get("duracion") or "medio", (30, 60))
        n = max(1, min(20, int(opts.get("cantidad") or 5)))
        data = await ask_llm(prompt_reels(opts, name, duration, lines), selected, 12000)
        items = clean_clips(data, lines, duration, lo, hi, n, cuts)
    elif mode == "hooks":
        lo, hi = HOOK_RANGES.get(opts.get("duracion") or "medio", (8, 15))
        n = max(1, min(12, int(opts.get("cantidad") or 4)))
        data = await ask_llm(prompt_hooks(opts, name, duration, lines), selected, 6000)
        items = clean_clips(data, lines, duration, lo, hi, n, cuts)
    else:
        data = await ask_llm(prompt_segments(opts, name, duration, lines), selected, 8000)
        items = clean_segments(data, lines, duration)
    if not items:
        raise RuntimeError("la IA no devolvió clips válidos (revisa la duración elegida o inténtalo de nuevo)")
    log(f"   ✅ {len(items)} {label.lower()} · {time.time() - t:.1f}s" + (" · silencios quitados dentro de cada uno" if cuts else ""))

    log("⏳ 4/4 Creando las secuencias nuevas en Premiere...")
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    tree = await tl.export_active_sequence(os.path.join(work_dir(), "secuencia.xml"))
    base = tree.getroot()
    fps = tl.sequence_fps(base)
    seq_end = tl.sequence_end(base)
    if tl.has_speed_changes(base):
        log("   ⚠️ Hay clips con cambio de velocidad: en esos clips los cortes pueden no ser exactos.")
    vertical = opts.get("formato") == "vertical"
    salida = opts.get("salida") or ("una" if mode != "hooks" else "avance")
    created = []
    if mode == "hooks":
        if salida == "separados":
            r = await build_sequence(base, f"Hooks - {name}", items, fps, seq_end, vertical, gap_s=2.0)
        elif salida == "avance_video":
            full = {"title": "Video completo", "ranges": [(0.0, seq_end / fps)], "why": ""}
            r = await build_sequence(base, f"Avance + video - {name}", items + [full], fps, seq_end, vertical, gap_s=0.0)
        else:
            r = await build_sequence(base, f"Avance - {name}", items, fps, seq_end, vertical, gap_s=0.0)
        created.append(r)
    elif salida == "cada":
        prefix = "Reel" if mode == "reels" else "Segmento"
        for i, it in enumerate(items, 1):
            created.append(await build_sequence(base, f"{prefix} {i:02d} - {it['title']}"[:80], [it], fps, seq_end, vertical))
            log(f"   🎬 {prefix} {i:02d} listo")
    else:
        prefix = "Reels" if mode == "reels" else "Segmentos"
        created.append(await build_sequence(base, f"{prefix} - {name}", items, fps, seq_end, vertical,
                                            gap_s=3.0 if mode == "reels" else 2.0))
    created = [c for c in created if c]
    res = {"mode": mode, "label": label, "name": name, "engine": engine, "duration": fmt_time(duration),
           "vertical": vertical, "silences": bool(cuts), "sequences": created,
           "items": [dict({k: it.get(k) for k in ("title", "why", "hook_text", "caption", "score", "seconds", "clock", "keywords")},
                          parts=len(it["source"]), range=f"{fmt_time(it['source'][0][0])} - {fmt_time(it['source'][-1][1])}")
                     for it in items]}
    res["txt"] = save_txt(res)
    log(f"🚀 ¡Listo en {time.time() - t0:.1f}s! {len(created)} secuencia(s) nueva(s) · tu secuencia original no se tocó.")
    print("[CLIPS_CARDS]")
    print(json.dumps(res, ensure_ascii=False))


def save_txt(res):
    os.makedirs(OUT_ROOT, exist_ok=True)
    path = os.path.join(OUT_ROOT, f"{res['mode']}_{slug(res['name'])}_{time.strftime('%Y%m%d_%H%M')}.txt")
    rows = [f"CLIPS IA · {res['label']} · {res['name']} ({res['duration']})",
            "Secuencias: " + ", ".join(s["name"] for s in res["sequences"]), ""]
    for i, it in enumerate(res["items"], 1):
        rows.append(f"{i}. {it['title']}  [{it['range']} · {it['seconds']:.0f} s{' · ' + str(it['score']) + '/100' if it.get('score') else ''}]")
        if it.get("hook_text"):
            rows.append(f"   Texto en pantalla: {it['hook_text']}")
        if it.get("why"):
            rows.append(f"   {it['why']}")
        if it.get("caption"):
            rows.append(f"   Descripción: {it['caption']}")
        if it.get("keywords"):
            rows.append(f"   Palabras clave: {', '.join(it['keywords'])}")
        rows.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    return path


async def run(prompt, selected=None):
    try:
        await create_clips(_read_payload(prompt), selected)
    except Exception as e:
        log(f"❌ Clips IA: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
