# modules/estructura_v2.py: Estructura IA v2 (v1.1.0)
#
# Analiza TODA la secuencia activa (uno o muchos clips, en una o varias pistas), la transcribe
# con tiempos reales y deja que la IA arme el video completo por FRAGMENTOS (frases), con
# inicio, desarrollo y cierre y un orden con sentido, no solo cortar y pegar. Antes:
#   - quita palabras y frases repetidas seguidas ("lo que, lo que") y muletillas (eh, mmm...)
#     cuando hay tiempos por palabra (transcripción Whisper local u OpenAI);
#   - detecta tomas repetidas (la misma idea dicha varias veces) y conserva la mejor;
#   - acorta pausas largas dentro de las frases según el ritmo elegido.
# El resultado es una secuencia NUEVA (la original no se toca) con marcadores de sección.
# Entrada: /action estructura_v2 @file:<json>   Salida para el panel: "[STRUCT_CARDS]" + JSON.
import asyncio
import difflib
import json
import math
import os
import re
import sys
import time

from modules.kit_publicacion import sequence_audio, transcribe, fmt_time, slug, ask_llm, _read_payload

OUT_ROOT = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Estructura IA")

STRUCTURES = {
    "auto": "Elige tú la estructura que mejor sirva a este contenido (siempre con inicio, desarrollo y cierre).",
    "clasica": "Clásica: Introducción (gancho + tema), Desarrollo (uno o varios bloques con subtítulo) y Cierre (conclusión + llamada a la acción).",
    "gancho": "Gancho primero: abre con la frase más potente o sorprendente del material (aunque esté al final), luego contexto, desarrollo y cierre.",
    "tutorial": "Tutorial: qué vas a lograr, materiales o requisitos, pasos en orden lógico (Paso 1, 2, 3...), resultado y cierre.",
    "historia": "Historia: situación inicial, problema o conflicto, momentos de tensión, solución o aprendizaje, cierre.",
    "lista": "Lista / top: introducción, puntos numerados (del menos al más impactante), cierre.",
    "reel": "Reel corto: gancho fuerte en los primeros 3 s, solo las ideas más potentes, final memorable. Ritmo muy rápido.",
}
RHYTHM = {"natural": 0.9, "dinamico": 0.35, "muy_dinamico": 0.2}  # pausa máxima dentro de una frase (s)
_KEEP_SINGLE = {"muy", "no", "si", "sí", "ja", "jaja", "bla", "más", "mas"}


def log(msg):
    print(msg, flush=True)


def _norm_word(w):
    return re.sub(r"[^\wáéíóúüñ]", "", (w or "").lower())


def _norm_text(t):
    return " ".join(_norm_word(x) for x in (t or "").split() if _norm_word(x))


# ======================================================================== transcripción con palabras
async def get_material(opts, selected):
    """Fragmentos (frases) con sus palabras en tiempos de la línea de tiempo."""
    if opts.get("fuente") == "archivo" and (opts.get("texto") or "").strip():
        return await _material_from_file(opts)
    wav, duration, name, info = await sequence_audio(opts.get("pistas") or "1")
    log(f"   🎚️ {info['clips']} clips de {info['files']} archivo(s) · {fmt_time(duration)}")
    if info["missing"]:
        log(f"   ⚠️ {info['missing']} archivo(s) sin conexión no se incluyeron.")
    mode = opts.get("transcripcion") or "auto"
    words, engine = None, ""
    wants_words = opts.get("muletillas", True) or opts.get("repeticiones", True)
    if mode in ("local", "api") or (mode == "auto" and wants_words and _has_word_cache(wav)):
        words, engine = await _words(wav, mode if mode != "auto" else "local")
    if words is None:
        lines, engine = await transcribe(wav, mode, selected)
        if words is None and wants_words and engine and "whisper" not in engine.lower() and engine != "caché":
            log("   ℹ️ Esta transcripción no trae tiempos por palabra: las muletillas y palabras repetidas DENTRO de una "
                "frase no se pueden recortar (las tomas repetidas sí). Para eso elige Whisper local u OpenAI.")
        frags = [{"s": l["s"], "e": l["e"], "t": l["t"], "words": []} for l in lines]
    else:
        frags = group_words(words)
    for i, f in enumerate(frags, 1):
        f["id"] = i
    return frags, duration, name, engine, bool(words)


async def _material_from_file(opts):
    """Transcripción exportada de Premiere (.txt / .srt / .csv) con tiempos de la secuencia."""
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    from modules.action_estructura import parse_transcript
    tree = await tl.export_active_sequence(os.path.join(work_dir(), "secuencia.xml"))
    root = tree.getroot()
    fps = tl.sequence_fps(root)
    duration = tl.sequence_end(root) / fps
    n = root.find(".//sequence/name")
    name = (n.text if n is not None else "") or "Video"
    segs = parse_transcript(opts["texto"], fps)
    if not segs:
        raise RuntimeError("no encontré tiempos en el archivo. En Premiere: Texto > Transcripción > ... > Exportar (txt, srt o csv).")
    frags = [{"s": float(x["start"]), "e": float(x["end"]), "t": x["text"], "words": [], "id": i}
             for i, x in enumerate(segs, 1) if x["start"] < duration]
    log("   ℹ️ Con una transcripción subida se ordenan frases completas; las muletillas dentro de una frase no se recortan.")
    return frags, duration, name, "transcripción subida", False


def _has_word_cache(wav):
    try:
        from modules.engine.media import cache_get
        return bool(cache_get("words", wav, {"lang": "auto", "v": 1}))
    except Exception:
        return False


async def _words(wav, mode):
    from modules.engine.transcript import get_words
    old = os.environ.get("PIVOT_TRANSCRIBE")
    os.environ["PIVOT_TRANSCRIBE"] = "api" if mode == "api" else "local"
    try:
        words, eng = await asyncio.to_thread(get_words, wav, None, log)
    finally:
        if old is None:
            os.environ.pop("PIVOT_TRANSCRIBE", None)
        else:
            os.environ["PIVOT_TRANSCRIBE"] = old
    label = {"api": "OpenAI Whisper", "faster": "faster-whisper (local)", "whisper": "Whisper (local)", "cache": "caché"}.get(eng, eng)
    return [{"w": w["w"].strip(), "s": float(w["s"]), "e": float(w["e"])} for w in words if w["w"].strip()], label


def group_words(words, max_len=14.0, gap=0.9):
    frags, cur = [], []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > gap or w["e"] - cur[0]["s"] > max_len
                    or re.search(r"[.!?…]$", cur[-1]["w"])):
            frags.append(cur)
            cur = []
        cur.append(w)
    if cur:
        frags.append(cur)
    return [{"s": f[0]["s"], "e": f[-1]["e"], "t": " ".join(x["w"] for x in f), "words": f} for f in frags]


# ======================================================================== limpieza dentro de las frases
def mark_words(frags, opts):
    """Marca palabras a quitar: muletillas y repeticiones seguidas (tartamudeo, frases repetidas)."""
    from modules.engine.transcript import is_filler
    n_fill = n_rep = 0
    for f in frags:
        ws = f["words"]
        for w in ws:
            w["cut"] = False
        if not ws:
            continue
        if opts.get("muletillas", True):
            for w in ws:
                if is_filler(w["w"]):
                    w["cut"] = True
                    n_fill += 1
        if opts.get("repeticiones", True):
            toks = [_norm_word(w["w"]) for w in ws]
            for n in (4, 3, 2, 1):
                i = 0
                while i + 2 * n <= len(ws):
                    a, b = toks[i:i + n], toks[i + n:i + 2 * n]
                    if all(a) and a == b and not any(ws[k]["cut"] for k in range(i, i + 2 * n)):
                        if n == 1 and (a[0] in _KEEP_SINGLE or len(a[0]) < 2):
                            i += 1
                            continue
                        if ws[i + n]["s"] - ws[i + n - 1]["e"] <= 1.2:
                            for k in range(i, i + n):  # se quita la PRIMERA vez (suele ser el arranque fallido)
                                ws[k]["cut"] = True
                            n_rep += n
                            i += n
                            continue
                    i += 1
    return n_fill, n_rep


def fragment_ranges(frag, prev_end, next_start, max_pause):
    """Rangos (segundos de la línea de tiempo) que se conservan de un fragmento."""
    ws = frag["words"]
    if not ws:
        lead = min(0.12, max(0.0, (frag["s"] - prev_end) / 2))
        tail = min(0.2, max(0.0, (next_start - frag["e"]) / 2))
        return [(frag["s"] - lead, frag["e"] + tail)]
    kept = [w for w in ws if not w.get("cut")]
    if not kept:
        return []
    out, cur = [], None
    for i, w in enumerate(ws):
        if w.get("cut"):
            if cur:
                cur[1] = min(cur[1] + 0.04, w["s"])
                out.append(cur)
                cur = None
            continue
        if cur is None:
            prev_e = ws[i - 1]["e"] if i > 0 else prev_end
            cur = [w["s"] - min(0.04 if i > 0 else 0.12, max(0.0, (w["s"] - prev_e) / 2)), w["e"]]
        else:
            gap = w["s"] - cur[1]
            if gap > max_pause:
                cur[1] += min(0.12, gap / 2)
                out.append(cur)
                cur = [w["s"] - min(0.08, gap / 2), w["e"]]
            else:
                cur[1] = w["e"]
    if cur:
        cur[1] += min(0.2, max(0.0, (next_start - cur[1]) / 2))
        out.append(cur)
    return [(a, b) for a, b in out if b - a > 0.06]


def similar_pairs(frags, window=40, thr=0.72):
    norm = [_norm_text(f["t"]) for f in frags]
    pairs = []
    for i in range(len(frags)):
        if len(norm[i].split()) < 4:
            continue
        for j in range(i + 1, min(len(frags), i + window)):
            if len(norm[j].split()) < 4:
                continue
            r = difflib.SequenceMatcher(None, norm[i], norm[j]).ratio()
            if r >= thr:
                pairs.append((frags[i]["id"], frags[j]["id"], r))
    return pairs


# ======================================================================== IA
def build_prompt(frags, durs, duration, opts, name, hints):
    rows = [f"#{f['id']} [{fmt_time(f['s'])}, {durs[f['id']]:.1f}s] {f['t']}" for f in frags]
    text = "\n".join(rows)
    if len(text) > 300000:
        text = text[:300000]
        log("   ⚠️ El material es muy largo; la IA analiza los primeros ~300 mil caracteres.")
    target = opts.get("duracion") or "libre"
    target_txt = "libre (lo que necesite el contenido, sin relleno)" if target == "libre" else f"aproximadamente {int(target)} segundos ({fmt_time(int(target))})"
    order_txt = ("Puedes MOVER fragmentos a cualquier parte si eso da más sentido y fuerza (por ejemplo, usar una frase "
                 "potente del final como gancho). El orden final lo decides tú." if opts.get("orden", "ia") == "ia" else
                 "RESPETA el orden original de los fragmentos: solo elige cuáles quedan y agrúpalos en secciones.")
    hint_txt = ""
    if hints:
        hint_txt = "POSIBLES TOMAS REPETIDAS (textos muy parecidos): " + ", ".join(f"#{a}≈#{b}" for a, b, _ in hints[:80])
    return f"""Eres un editor de video profesional y guionista. Tienes el material en bruto de "{name}" ({fmt_time(duration)}),
transcrito en FRAGMENTOS numerados con su posición y duración. Tu trabajo es ARMAR EL VIDEO FINAL completo, solo,
como lo haría un editor experto: decidir qué fragmentos se usan, en qué orden y en qué sección, para que el video
tenga sentido, ritmo y una narrativa clara. No es cortar y pegar palabras: es construir un relato coherente.

ESTRUCTURA PEDIDA: {STRUCTURES.get(opts.get('estructura') or 'auto', STRUCTURES['auto'])}
DURACIÓN OBJETIVO: {target_txt}. Las duraciones de cada fragmento ya vienen indicadas; súmalas para acercarte.
ORDEN: {order_txt}
{('ENFOQUE O INSTRUCCIONES DEL CREADOR: ' + opts['instrucciones']) if opts.get('instrucciones') else ''}

Reglas:
1. Tomas repetidas: si una idea se dijo varias veces, usa SOLO la mejor versión (normalmente la última completa y fluida). {hint_txt}
2. Elimina arranques en falso, frases cortadas, pruebas de sonido, "corta", "otra vez", "repito", comentarios al
   equipo, divagaciones fuera de tema y relleno sin valor. {'Sé exigente: prioriza ritmo.' if opts.get('fidelidad') == 'dinamico' else 'Ante la duda, conserva el contenido valioso.'}
3. Cada fragmento se usa como máximo una vez. No inventes números.
4. Las transiciones entre fragmentos deben sonar naturales: no dejes una frase que haga referencia a algo eliminado.
5. Títulos de sección cortos (2 a 5 palabras) en el idioma del video.

Responde SOLO JSON:
{{"summary": "en 2 frases: qué cuenta el video final y por qué este orden",
  "sections": [{{"title": "Introducción", "role": "inicio", "fragments": [12, 3, 4]}},
               {{"title": "...", "role": "desarrollo", "fragments": [5, 6]}},
               {{"title": "Cierre", "role": "cierre", "fragments": [40]}}],
  "removed": [{{"fragments": [7, 8], "reason": "toma repetida de #9"}}]}}

FRAGMENTOS:
{text}"""


# ======================================================================== secuencia nueva
def to_frames(ranges, fps, seq_end):
    out = []
    for a, b in ranges:
        fa = max(0, int(math.floor(a * fps + 1e-6)))
        fb = min(seq_end, int(math.ceil(b * fps - 1e-6)))
        if fb - fa >= 2:
            out.append((fa, fb))
    return out


async def build_sequence(sections, frag_ranges, name, opts):
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    from modules.action_silencios_xml import _apply_keep_frames
    import xml.etree.ElementTree as ET
    tmp = work_dir()
    tree = await tl.export_active_sequence(os.path.join(tmp, "secuencia.xml"))
    root = tree.getroot()
    fps = tl.sequence_fps(root)
    seq_end = tl.sequence_end(root)
    if tl.has_speed_changes(root):
        log("   ⚠️ Hay clips con cambio de velocidad: en esos clips los cortes pueden no ser exactos.")
    keep, markers = [], []
    for sec in sections:
        pos = sum(b - a for a, b in keep)
        added = False
        for fid in sec["fragments"]:
            for fa, fb in to_frames(frag_ranges.get(fid, []), fps, seq_end):
                if keep and fa >= keep[-1][0] and fa <= keep[-1][1]:  # continuo en el original: sin micro-corte
                    keep[-1] = (keep[-1][0], max(keep[-1][1], fb))
                else:
                    keep.append((fa, fb))
                added = True
        if added:
            markers.append((pos, sec["title"]))
            sec["start_frame"] = pos
    if not keep:
        raise RuntimeError("no quedaron fragmentos para armar la secuencia")
    new_name = f"Estructura IA - {name}"[:80]
    seq_node = root.find(".//sequence")
    n = root.find(".//sequence/name")
    if n is not None:
        n.text = new_name
    total = _apply_keep_frames(root, keep, reorder=True)
    if seq_node is not None:
        for old in seq_node.findall("marker"):
            seq_node.remove(old)
        if opts.get("marcadores", True):
            for pos, title in markers:
                mk = ET.SubElement(seq_node, "marker")
                ET.SubElement(mk, "comment").text = "Pivot AI - Estructura"
                ET.SubElement(mk, "name").text = title
                ET.SubElement(mk, "in").text = str(int(pos))
                ET.SubElement(mk, "out").text = "-1"
    out_xml = os.path.join(tmp, f"{slug(name)}_estructura.xml")
    tree.write(out_xml, encoding="utf-8", xml_declaration=True)
    await tl.import_sequence(out_xml)
    return new_name, total / fps, fps, seq_end / fps, len(keep)


# ======================================================================== flujo
async def create_structure(opts, selected):
    t0 = time.time()
    log("🧱 Estructura IA")
    log("⏳ 1/4 Leyendo y transcribiendo toda tu secuencia (todos los clips)...")
    t = time.time()
    frags, duration, name, engine, has_words = await get_material(opts, selected)
    if len(frags) < 3:
        raise RuntimeError("hay muy poca voz en la secuencia para armar una estructura")
    log(f"   📝 {len(frags)} fragmentos ({engine}) · {time.time() - t:.1f}s")

    log("⏳ 2/4 Limpiando muletillas, palabras repetidas y pausas...")
    n_fill, n_rep = mark_words(frags, opts) if has_words else (0, 0)
    max_pause = RHYTHM.get(opts.get("ritmo") or "natural", 0.9)
    ranges, durs = {}, {}
    for i, f in enumerate(frags):
        prev_end = frags[i - 1]["e"] if i > 0 else 0.0
        next_start = frags[i + 1]["s"] if i + 1 < len(frags) else duration
        ranges[f["id"]] = fragment_ranges(f, prev_end, next_start, max_pause)
        durs[f["id"]] = sum(b - a for a, b in ranges[f["id"]])
        if f["words"]:
            f["t_clean"] = " ".join(w["w"] for w in f["words"] if not w.get("cut"))
    if has_words:
        log(f"   🧹 {n_fill} muletillas y {n_rep} palabras repetidas marcadas para quitar")
    hints = similar_pairs(frags) if opts.get("tomas", True) else []
    if hints:
        log(f"   🔁 {len(hints)} posibles tomas repetidas detectadas")

    log("⏳ 3/4 La IA está armando la estructura del video...")
    t = time.time()
    view = [dict(f, t=f.get("t_clean") or f["t"]) for f in frags if durs[f["id"]] > 0]
    data = await ask_llm(build_prompt(view, durs, duration, opts, name, hints), selected, 12000)
    valid = {f["id"] for f in view}
    used, sections = set(), []
    for sec in data.get("sections") or []:
        ids = []
        for v in sec.get("fragments") or sec.get("segments") or []:
            try:
                fid = int(str(v).lstrip("#"))
            except ValueError:
                continue
            if fid in valid and fid not in used:
                used.add(fid)
                ids.append(fid)
        if ids:
            sections.append({"title": str(sec.get("title") or "Sección").strip()[:60], "role": str(sec.get("role") or ""), "fragments": ids})
    if not sections:
        raise RuntimeError("la IA no devolvió una estructura válida. Inténtalo de nuevo.")
    if opts.get("orden") == "original":  # se garantiza el orden de grabación
        for sec in sections:
            sec["fragments"].sort()
        sections.sort(key=lambda sec: sec["fragments"][0])
    # Seguridad: si quedaron dos tomas casi idénticas, se conserva solo la última
    auto_removed = []
    if opts.get("tomas", True):
        for a, b, r in hints:
            if r >= 0.88 and a in used and b in used:
                for sec in sections:
                    if a in sec["fragments"]:
                        sec["fragments"].remove(a)
                used.discard(a)
                auto_removed.append(a)
        sections = [s for s in sections if s["fragments"]]
    log(f"   ✅ {len(sections)} secciones · {len(used)} de {len(frags)} fragmentos · {time.time() - t:.1f}s")

    log("⏳ 4/4 Creando la secuencia nueva en Premiere...")
    new_name, new_dur, fps, orig_dur, cuts = await build_sequence(sections, ranges, name, opts)
    by_id = {f["id"]: f for f in frags}
    out_sections = []
    for sec in sections:
        start = sec.get("start_frame", 0) / fps
        out_sections.append({"title": sec["title"], "role": sec["role"], "clock": fmt_time(start),
                             "seconds": round(sum(durs[i] for i in sec["fragments"]), 1),
                             "text": " ".join(by_id[i].get("t_clean") or by_id[i]["t"] for i in sec["fragments"])})
    removed = []
    for r in data.get("removed") or []:
        ids = [int(str(x).lstrip("#")) for x in (r.get("fragments") or r.get("segments") or []) if str(x).lstrip("#").isdigit()]
        ids = [i for i in ids if i in by_id and i not in used]
        if ids:
            removed.append({"clock": fmt_time(by_id[ids[0]]["s"]), "reason": str(r.get("reason") or "")[:120],
                            "text": " ".join(by_id[i]["t"] for i in ids)[:220]})
    for a in auto_removed:
        removed.append({"clock": fmt_time(by_id[a]["s"]), "reason": "toma repetida (casi idéntica a otra que sí quedó)", "text": by_id[a]["t"][:220]})
    res = {"name": name, "new_name": new_name, "engine": engine, "summary": str(data.get("summary") or ""),
           "orig": fmt_time(orig_dur), "final": fmt_time(new_dur), "saved": fmt_time(max(0, orig_dur - new_dur)),
           "fragments_used": len(used), "fragments_total": len(frags), "fillers": n_fill, "repeats": n_rep,
           "takes": sum(1 for r in removed if "repet" in r["reason"].lower()), "sections": out_sections,
           "removed": removed[:40], "words_ok": has_words}
    res["txt"] = save_txt(res)
    log(f"🚀 ¡Listo en {time.time() - t0:.1f}s! Secuencia \"{new_name}\" · {res['orig']} → {res['final']} · tu secuencia original no se tocó.")
    print("[STRUCT_CARDS]")
    print(json.dumps(res, ensure_ascii=False))


def save_txt(res):
    os.makedirs(OUT_ROOT, exist_ok=True)
    path = os.path.join(OUT_ROOT, f"{slug(res['name'])}_{time.strftime('%Y%m%d_%H%M')}.txt")
    rows = [f"ESTRUCTURA IA · {res['new_name']}", f"{res['orig']} → {res['final']}", "", res["summary"], "", "GUION FINAL", "=" * 50]
    for s in res["sections"]:
        rows += [f"\n[{s['clock']}] {s['title'].upper()} ({s['seconds']:.0f} s)", s["text"]]
    if res["removed"]:
        rows += ["", "LO QUE SE QUITÓ", "=" * 50]
        rows += [f"[{r['clock']}] {r['reason']}: {r['text']}" for r in res["removed"]]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    return path


async def run(prompt, selected=None):
    try:
        await create_structure(_read_payload(prompt), selected)
    except Exception as e:
        log(f"❌ Estructura IA: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
