# modules/action_estructura.py — Estructura IA
# Lee la transcripción (con marcas de tiempo) del video, la IA la analiza y arma en la
# línea de tiempo una NUEVA secuencia ordenada en Introducción / Desarrollo / Conclusión,
# eliminando tomas repetidas, arranques en falso y partes que no sirven.
# La secuencia original NO se modifica.
import os
import re
import sys
import csv
import io
import json
import time
import math
import xml.etree.ElementTree as ET

from modules.config import BASE_DIR, gemini_client
from modules import llm  # v1.1.0: multi IA
from modules.bridge import jsx_eval
from modules.action_silencios_xml import _rate_fps, _apply_keep_frames, _sequence_end_frame


def _log(msg):
    print(msg)
    sys.stdout.flush()


# ═══════════════════════════════════════════════════════════════
# LECTURA DE TRANSCRIPCIONES (.txt de Premiere, .srt, .csv)
# ═══════════════════════════════════════════════════════════════
_TC = r'(\d{1,2}:\d{2}:\d{2}(?:[:;.,]\d{1,3})?)'
_RANGE_RE = re.compile(_TC + r'\s*(?:-->|–|—|-)\s*' + _TC)
_START_RE = re.compile(r'^\[?' + _TC + r'\]?\s*(.*)$')


def _tc_to_sec(tc, fps):
    m = re.match(r'^(\d{1,2}):(\d{2}):(\d{2})(?:([:;.,])(\d{1,3}))?$', tc.strip())
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
    base = h * 3600 + mi * 60 + s
    sep, frac = m.group(4), m.group(5)
    if not frac:
        return float(base)
    if sep in (",", "."):
        return base + int(frac) / (10 ** len(frac))
    # Timecode con frames (HH:MM:SS:FF)
    nominal = max(1, int(round(fps)))
    ff = int(frac)
    if sep == ";":  # drop-frame: aproxima tiempo real
        return base + ff / nominal
    return (base * nominal + ff) / fps


def _read_text_file(path):
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                data = f.read()
            if enc == "utf-16" and "\x00" in data:
                continue
            return data
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _parse_csv(text, fps):
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except Exception:
        return []
    if len(rows) < 2:
        return []
    header = [h.strip().lower() for h in rows[0]]

    def col(*names):
        for i, h in enumerate(header):
            if any(n in h for n in names):
                return i
        return None

    c_start = col("start", "inicio", "entrada")
    c_end = col("end", "fin", "salida")
    c_text = col("text", "texto", "transcrip")
    c_spk = col("speaker", "hablante", "orador", "locutor")
    if c_start is None or c_text is None:
        return []
    segs = []
    for r in rows[1:]:
        if len(r) <= max(c_start, c_text):
            continue
        st = _tc_to_sec(r[c_start], fps)
        en = _tc_to_sec(r[c_end], fps) if c_end is not None and c_end < len(r) else None
        txt = r[c_text].strip()
        if st is None or not txt:
            continue
        if c_spk is not None and c_spk < len(r) and r[c_spk].strip():
            txt = f"{r[c_spk].strip()}: {txt}"
        segs.append({"start": st, "end": en, "text": txt})
    return segs


def _parse_ranges(text, fps):
    segs = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        m = _RANGE_RE.search(line)
        if m:
            if current and current["text"]:
                segs.append(current)
            st = _tc_to_sec(m.group(1), fps)
            en = _tc_to_sec(m.group(2), fps)
            rest = line[m.end():].strip()
            current = {"start": st, "end": en, "text": rest} if st is not None else None
            continue
        if current is None or not line:
            continue
        if line.isdigit():  # índice SRT
            continue
        current["text"] = (current["text"] + " " + line).strip()
    if current and current["text"]:
        segs.append(current)
    return segs


def _parse_starts(text, fps):
    segs = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _START_RE.match(line)
        if m:
            st = _tc_to_sec(m.group(1), fps)
            if st is not None:
                if current and current["text"]:
                    segs.append(current)
                current = {"start": st, "end": None, "text": m.group(2).strip()}
                continue
        if current is not None and not line.isdigit():
            current["text"] = (current["text"] + " " + line).strip()
    if current and current["text"]:
        segs.append(current)
    return segs


def parse_transcript(text, fps):
    """Devuelve lista ordenada de segmentos {id, start, end, text} en segundos."""
    first = text.lstrip()[:300].lower()
    segs = []
    if "," in first and ("start" in first or "inicio" in first):
        segs = _parse_csv(text, fps)
    if not segs:
        segs = _parse_ranges(text, fps)
    if not segs:
        segs = _parse_starts(text, fps)
    segs = [s for s in segs if s.get("start") is not None]
    segs.sort(key=lambda s: s["start"])
    # Completar finales faltantes con el inicio del siguiente
    for i, s in enumerate(segs):
        if s.get("end") is None or s["end"] <= s["start"]:
            nxt = segs[i + 1]["start"] if i + 1 < len(segs) else s["start"] + 5.0
            s["end"] = max(nxt, s["start"] + 0.5)
    for i, s in enumerate(segs):
        s["id"] = i + 1
    return segs


def _fmt(sec):
    sec = max(0.0, sec)
    return f"{int(sec // 60):02d}:{sec % 60:04.1f}"


# ═══════════════════════════════════════════════════════════════
# IA
# ═══════════════════════════════════════════════════════════════
def _build_prompt(segs, total_sec):
    lines = [f"#{s['id']} [{_fmt(s['start'])}-{_fmt(s['end'])}] {s['text']}" for s in segs]
    transcript = "\n".join(lines)
    # v1.1.0: límite según la IA (Gemini acepta mucho más texto que Claude o ChatGPT)
    _limits = {"gemini": 600000, "claude": 500000, "openai": 300000}
    try:
        _limit = _limits.get(llm.provider(), 300000)
    except Exception:
        _limit = 300000
    if len(transcript) > _limit:
        _log(f"⚠️ La transcripción es muy larga; se analizan los primeros {_limit // 1000}k caracteres.")
        transcript = transcript[:_limit]
    return f"""Eres un editor de video profesional experto en narrativa y retención.
Recibirás la transcripción de un video en bruto ({_fmt(total_sec)} min) dividida en segmentos numerados (#ID).

TU TAREA: armar la ESTRUCTURA FINAL del video eligiendo qué segmentos usar y en qué sección.

REGLAS:
1. Organiza el video en secciones: una "Introducción" (gancho + presentación del tema), una o varias secciones de "Desarrollo" (con título descriptivo del subtema) y una "Conclusión" (cierre / llamado a la acción). Si el contenido no tiene alguna de ellas, omítela.
2. ELIMINA lo que no sirve: tomas repetidas (si una frase se dijo varias veces, conserva SOLO la mejor, normalmente la ÚLTIMA completa), arranques en falso, frases cortadas, titubeos largos, pruebas de sonido, comentarios fuera de tema, "corta", "otra vez", "repito", silencios o muletillas sin contenido.
3. Cada #ID se usa como máximo UNA vez. No inventes IDs.
4. Respeta el orden original dentro de cada sección. Solo mueve segmentos a otra sección si claramente mejora la narrativa (por ejemplo, usar una frase potente como gancho de la Introducción).
5. NO elimines contenido valioso: ante la duda, consérvalo.

FORMATO: responde SOLO con JSON válido, sin markdown:
{{
  "sections": [
    {{"title": "Introducción", "segments": [1, 2]}},
    {{"title": "Desarrollo: <subtema>", "segments": [4, 5, 6]}},
    {{"title": "Conclusión", "segments": [9, 10]}}
  ],
  "removed": [
    {{"segments": [3], "reason": "Toma repetida"}}
  ]
}}

=== TRANSCRIPCIÓN ===
{transcript}
"""


async def _ask_ai(prompt):
    from google.genai import types
    last_err = None
    for model in ("gemini-2.5-pro", "gemini-2.5-flash"):
        try:
            _log(f"🧠 Analizando estructura con {llm.LABELS[llm.provider()]}...")
            response = await llm.generate(model_hint=model,
                contents=[prompt],
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            text = (response.text or "").strip()
            if text.startswith("```"):
                text = re.sub(r'^```(?:json)?', '', text).strip()
                if text.endswith("```"):
                    text = text[:-3].strip()
            return json.loads(text)
        except Exception as e:
            last_err = e
            _log(f"   ⚠️ {model} no respondió correctamente ({str(e)[:120]}). Reintentando...")
    raise RuntimeError(f"La IA no pudo generar la estructura: {last_err}")


# ═══════════════════════════════════════════════════════════════
# FLUJO PRINCIPAL
# ═══════════════════════════════════════════════════════════════
async def handle_estructura(info):
    seq_name = info.get("seqName", info.get("name", "Secuencia"))
    _log("\n🤖 Respuesta de Pivot AI:")
    _log(f"🧱 Estructura IA para '{seq_name}'")

    if not llm.ready():
        _log("❌ Error: No se ha configurado la API Key de Gemini. Añádela en Ajustes.")
        sys.exit(1)

    # ─── 1. Seleccionar transcripción ───
    import tkinter as tk
    from tkinter import filedialog
    root_tk = tk.Tk()
    root_tk.withdraw()
    root_tk.attributes('-topmost', True)
    _log("⏳ 1/6 Selecciona el archivo de transcripción (.txt, .srt o .csv) en la ventana que se acaba de abrir...")
    file_path = filedialog.askopenfilename(
        parent=root_tk,
        title="Selecciona la transcripción de Premiere (con marcas de tiempo)",
        filetypes=[("Transcripciones", "*.txt *.srt *.csv"), ("Todos los archivos", "*.*")]
    )
    try:
        root_tk.destroy()
    except Exception:
        pass
    if not file_path:
        _log("❌ Operación cancelada.")
        sys.exit(0)
    _log(f"✅ Transcripción: {os.path.basename(file_path)}")

    t_start = time.time()
    temp_xml_path = os.path.join(BASE_DIR, "temp_estructura.xml").replace("\\", "/")
    out_xml_path = os.path.join(BASE_DIR, "estructura_sequence.xml").replace("\\", "/")
    for f in (temp_xml_path, out_xml_path):
        if os.path.exists(f):
            try: os.remove(f)
            except: pass

    try:
        # ─── 2. Exportar la secuencia activa ───
        _log("⏳ 2/6 Exportando la secuencia activa...")
        res_export = await jsx_eval(f"exportActiveSequenceToXML({json.dumps(temp_xml_path)});", timeout=60.0)
        if isinstance(res_export, dict) and res_export.get("error"):
            _log(f"❌ Error al exportar XML: {res_export['error']}")
            return
        if isinstance(res_export, str):
            try:
                parsed = json.loads(res_export)
                if isinstance(parsed, dict) and parsed.get("error"):
                    _log(f"❌ Error al exportar XML: {parsed['error']}")
                    return
            except Exception:
                pass
        if not os.path.exists(temp_xml_path):
            _log("❌ Error: Premiere no generó el archivo XML.")
            return

        tree = ET.parse(temp_xml_path)
        root = tree.getroot()
        seq_node = root.find(".//sequence")
        seq_fps = _rate_fps(seq_node, 30.0)
        seq_end = _sequence_end_frame(root)
        if seq_end <= 0:
            _log("⚠️ La secuencia está vacía.")
            return

        # ─── 3. Leer transcripción ───
        _log("⏳ 3/6 Leyendo la transcripción...")
        segs = parse_transcript(_read_text_file(file_path), seq_fps)
        if not segs:
            _log("❌ No encontré marcas de tiempo en la transcripción.")
            _log("   En Premiere: panel Texto → Transcripción → ⋯ → Exportar a archivo de texto / SRT / CSV.")
            return
        _log(f"✅ {len(segs)} fragmentos con marcas de tiempo")

        # ─── 4. IA ───
        _log("⏳ 4/6 La IA está analizando la estructura del video...")
        total_sec = seq_end / seq_fps
        data = await _ask_ai(_build_prompt(segs, total_sec))

        by_id = {s["id"]: s for s in segs}
        used = set()
        sections = []
        for sec in (data.get("sections") or []):
            ids = []
            for v in (sec.get("segments") or []):
                try:
                    sid = int(v)
                except (TypeError, ValueError):
                    continue
                if sid in by_id and sid not in used:
                    used.add(sid)
                    ids.append(sid)
            if ids:
                sections.append({"title": str(sec.get("title") or "Sección").strip()[:80], "ids": ids})
        if not sections:
            _log("❌ La IA no devolvió una estructura válida. Intenta de nuevo.")
            return

        # ─── 5. Construir la nueva secuencia ───
        _log("⏳ 5/6 Armando la estructura en la línea de tiempo...")
        order = {s["id"]: i for i, s in enumerate(segs)}
        pad = 3.0 / seq_fps  # pequeño margen de aire sin invadir el fragmento vecino

        def seg_frames(sid):
            s = by_id[sid]
            i = order[sid]
            prev_end = segs[i - 1]["end"] if i > 0 else 0.0
            next_start = segs[i + 1]["start"] if i + 1 < len(segs) else total_sec
            a = max(min(s["start"], max(prev_end, s["start"] - pad)), 0.0)
            b = min(max(s["end"], min(next_start, s["end"] + pad)), total_sec)
            fa = max(0, int(math.floor(a * seq_fps + 1e-6)))
            fb = min(seq_end, int(math.ceil(b * seq_fps - 1e-6)))
            return fa, fb

        keep_frames = []
        markers = []
        for sec in sections:
            sec_start_new = sum(b - a for a, b in keep_frames)
            first_added = None
            for sid in sec["ids"]:
                fa, fb = seg_frames(sid)
                if fb <= fa:
                    continue
                # Unir con el anterior si es continuo en el original (evita micro-cortes)
                if keep_frames and first_added is not None and fa <= keep_frames[-1][1] and fa >= keep_frames[-1][0]:
                    keep_frames[-1] = (keep_frames[-1][0], max(keep_frames[-1][1], fb))
                else:
                    keep_frames.append((fa, fb))
                if first_added is None:
                    first_added = True
            if first_added:
                markers.append((sec_start_new, sec["title"]))

        if not keep_frames:
            _log("❌ No quedaron fragmentos para construir la secuencia.")
            return

        seq_name_node = root.find(".//sequence/name")
        if seq_name_node is not None:
            seq_name_node.text = f"Estructura IA + {seq_name}"

        total_frames = _apply_keep_frames(root, keep_frames, reorder=True)

        # Marcadores de sección (se quitan los antiguos porque sus posiciones ya no aplican)
        if seq_node is not None:
            for old in seq_node.findall("marker"):
                seq_node.remove(old)
            for pos, title in markers:
                mk = ET.SubElement(seq_node, "marker")
                ET.SubElement(mk, "comment").text = "Pivot AI - Estructura"
                ET.SubElement(mk, "name").text = title
                ET.SubElement(mk, "in").text = str(int(pos))
                ET.SubElement(mk, "out").text = "-1"

        tree.write(out_xml_path, encoding="utf-8", xml_declaration=True)

        # ─── 6. Importar ───
        _log("⏳ 6/6 Importando la nueva secuencia en Premiere...")
        res_import = await jsx_eval(f"importXMLSequence({json.dumps(out_xml_path)});", timeout=60.0)
        if isinstance(res_import, dict) and res_import.get("error"):
            _log(f"⚠️ Advertencia al importar: {res_import['error']}")

        # ─── Resumen ───
        _log(f"\n🚀 ¡Listo en {time.time() - t_start:.1f}s! Secuencia \"Estructura IA + {seq_name}\" creada (la original no se modificó).")
        _log(f"⏱️ Duración: {_fmt(total_sec)} → {_fmt(total_frames / seq_fps)}")
        _log("\n🧱 Estructura:")
        for pos, title in markers:
            _log(f"   📍 {_fmt(pos / seq_fps)}  {title}")
        removed = data.get("removed") or []
        if removed:
            _log("\n🗑️ Partes eliminadas por la IA:")
            for r in removed[:25]:
                ids = [int(x) for x in (r.get("segments") or []) if str(x).isdigit() and int(x) in by_id]
                if not ids:
                    continue
                a = by_id[ids[0]]["start"]
                b = by_id[ids[-1]]["end"]
                _log(f"   ✂️ {_fmt(a)}-{_fmt(b)}  {str(r.get('reason') or '')[:80]}")
        unused = len(segs) - len(used)
        if unused:
            _log(f"\n   ({unused} fragmentos no se usaron en la estructura final)")

    except SystemExit:
        raise
    except Exception as exc:
        _log(f"❌ Error en Estructura IA: {exc}")
        import traceback
        traceback.print_exc()
        sys.stdout.flush()
        sys.exit(1)
