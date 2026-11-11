# modules/multicam_v2.py: Multicámara IA (v1.1.0). Une "Multicámara Auto." y "Testimonio Auto."
#
# Modos:
#   conversacion  Varias personas. Quién habla se sabe por:
#                   - micrófonos: el volumen de la pista de cada persona (sin IA, gratis, instantáneo)
#                   - ia: Gemini reconoce las voces (un solo micrófono)
#                   - csv: transcripción de Premiere con oradores
#   una_persona   Una persona y varias cámaras: cambia de ángulo en las pausas entre frases.
# Reglas de editor: plano mínimo, interjecciones cortas ignoradas, plano general cuando hablan a la vez
# o en silencios largos, variedad en monólogos largos (plano general o reacción), corte anticipado.
# Crea una secuencia NUEVA por FCP XML: cada cámara queda en su pista y solo se ve cuando toca;
# el audio y las demás pistas (títulos, B-roll) no se tocan.
# Entrada: /action multicam_v2 @file:<json>   Salida: "[MC_RESULT]" + JSON.
import asyncio
import copy
import json
import math
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

from modules.kit_publicacion import fmt_time, slug, _read_payload, _pcm_of_file

DT = 0.05            # ventana de análisis: 50 ms
RHYTHM = {           # (plano mínimo, plano máximo antes de variar) en segundos
    "tranquilo": (2.5, 25.0),
    "normal": (1.8, 14.0),
    "dinamico": (1.2, 8.0),
}
SOLO_RHYTHM = {"tranquilo": (10.0, 18.0), "normal": (6.0, 12.0), "dinamico": (3.0, 7.0)}  # una persona: rango de cada plano
SILENCE, BOTH, WIDE = -1, -2, -3


def log(msg):
    print(msg, flush=True)


# ======================================================================== lectura de la secuencia
def logical_audio_tracks(root, fps):
    """Pistas de audio como las ve Premiere (A1, A2...): las estéreo 'explotadas' del XML se agrupan."""
    from modules.action_silencios_xml import _norm_media_path, _int_text, _rate_fps
    files = {}
    for f in root.iter("file"):
        pu = f.find("pathurl")
        if f.get("id") and pu is not None and pu.text:
            files[f.get("id")] = _norm_media_path(pu.text)
    audio = root.find(".//sequence/media/audio")
    tracks = []
    if audio is None:
        return tracks
    for tr in audio.findall("track"):
        sub = tr.get("currentExplodedTrackIndex")
        if sub not in (None, "0") and tracks:
            continue  # canal derecho de la misma pista estéreo
        en = tr.find("enabled")
        clips = []
        for ci in tr.findall("clipitem"):
            fe = ci.find("file")
            p = files.get(fe.get("id"), "") if fe is not None else ""
            ts, te, cin = _int_text(ci.find("start")), _int_text(ci.find("end")), _int_text(ci.find("in"))
            if p and ts is not None and te is not None and ts >= 0 and te > ts:
                clips.append({"path": p, "ts": ts, "te": te, "cin": max(0, cin or 0), "cfps": _rate_fps(ci, fps)})
        tracks.append({"index": len(tracks) + 1, "enabled": not (en is not None and (en.text or "").upper() == "FALSE"), "clips": clips})
    return tracks


def track_envelope(track, fps, n_win):
    """Nivel RMS (dB) cada 50 ms de una pista, alineado con la línea de tiempo."""
    import numpy as np
    rate = 16000
    mix = np.zeros(int(n_win * DT * rate) + rate, dtype=np.float32)
    for c in track["clips"]:
        if not os.path.exists(c["path"]):
            continue
        pcm = _pcm_of_file(c["path"])
        a = int(round(c["cin"] / c["cfps"] * rate)) if c["cfps"] else 0
        n = int(round((c["te"] - c["ts"]) / fps * rate))
        o = int(round(c["ts"] / fps * rate))
        seg = np.asarray(pcm[a:a + n], dtype=np.float32)
        mix[o:o + len(seg)] += seg
    w = int(DT * rate)
    mix = mix[: n_win * w].reshape(n_win, w) / 32768.0
    rms = np.sqrt((mix ** 2).mean(axis=1))
    with np.errstate(divide="ignore"):
        return (20 * np.log10(np.maximum(rms, 1e-6))).astype(np.float32)


# ======================================================================== quién habla
def activity_from_mics(envs, overlap_db=6.0):
    """Etiqueta por ventana: índice de la persona que habla, SILENCE o BOTH. Tolera el sangrado entre micrófonos."""
    import numpy as np
    m = len(envs)
    E = np.stack(envs)
    rel = np.zeros_like(E)
    act = np.zeros_like(E, dtype=bool)
    for k in range(m):
        v = E[k][E[k] > -85]
        if len(v) < 20:
            continue
        noise, speech = np.percentile(v, 15), np.percentile(v, 95)
        thr = noise + 0.45 * max(speech - noise, 8.0)
        act[k] = E[k] > thr
        rel[k] = E[k] - speech  # nivel relativo a la voz típica de ese micrófono
    # mantener la actividad unos instantes (las palabras tienen micro-pausas)
    hold = int(0.35 / DT)
    for k in range(m):
        idx = np.flatnonzero(act[k])
        for i in idx:
            act[k][i:i + hold] = True
    labels = np.full(E.shape[1], SILENCE, dtype=np.int16)
    for i in range(E.shape[1]):
        on = np.flatnonzero(act[:, i])
        if len(on) == 0:
            continue
        if len(on) == 1:
            labels[i] = on[0]
            continue
        r = rel[on, i]
        order = np.argsort(-r)
        labels[i] = on[order[0]] if r[order[0]] - r[order[1]] >= overlap_db else BOTH
    return labels


def activity_from_segments(segs, n_win):
    """segs: [(inicio_s, fin_s, persona_0based)] -> etiquetas por ventana."""
    import numpy as np
    labels = np.full(n_win, SILENCE, dtype=np.int16)
    for a, b, k in segs:
        i, j = max(0, int(a / DT)), min(n_win, int(math.ceil(b / DT)))
        cur = labels[i:j]
        cur[(cur != SILENCE) & (cur != k)] = BOTH
        cur[cur == SILENCE] = k
    return labels


async def diarize_with_ai(selected, pistas):
    from modules import llm
    from modules.config import gemini_client
    from modules.kit_publicacion import sequence_audio
    from modules.engine.media import run_ffmpeg, work_dir
    from modules.utils import extract_json
    if "gemini" not in llm.available():
        raise RuntimeError("reconocer las voces necesita la llave de Gemini (escucha el audio). Con un micrófono por persona no hace falta IA.")
    wav, duration, name, info = await sequence_audio(pistas)
    mp3 = os.path.join(work_dir(), "voces.mp3")
    run_ffmpeg(["-y", "-i", wav, "-ac", "1", "-b:a", "64k", mp3])
    f = await llm.upload_media(mp3, selected="gemini")
    t0 = time.time()
    while getattr(f.state, "name", "") == "PROCESSING":
        if time.time() - t0 > 600:
            raise TimeoutError("Gemini tardó demasiado procesando el audio")
        await asyncio.sleep(3)
        f = await gemini_client.aio.files.get(name=f.name)
    prompt = """Escucha este audio e identifica QUIÉN habla en cada momento (diarización), con precisión de décimas de segundo.
Numera a las personas en el orden en que hablan por primera vez (1, 2, 3...). Ignora ruidos y risas sueltas.
Responde SOLO JSON: {"people": 2, "segments": [{"speaker": 1, "start": 0.0, "end": 12.4}]}"""
    from google.genai import types
    resp = await llm.generate([f, prompt], selected="gemini", task="fast",
                              config=types.GenerateContentConfig(response_mime_type="application/json", max_output_tokens=60000))
    data = extract_json(resp.text)
    segs = []
    for s in data.get("segments") or []:
        try:
            num = re.findall(r"\d+", str(s.get("speaker")))
            k = (int(num[-1]) if num else 1) - 1
            segs.append((float(s["start"]), float(s["end"]), max(0, k)))
        except (TypeError, ValueError, KeyError):
            continue
    try:
        await llm.delete_media(f)
    except Exception:
        pass
    if not segs:
        raise RuntimeError("la IA no identificó a nadie hablando")
    return segs, duration


# ======================================================================== reglas de editor
def runs(labels):
    out, start = [], 0
    for i in range(1, len(labels) + 1):
        if i == len(labels) or labels[i] != labels[start]:
            out.append([int(labels[start]), start, i])
            start = i
    return out


def plan_conversation(labels, opts, has_wide, people_cams, envs=None):
    """Lista de planos [(inicio_s, fin_s, etiqueta)] con etiqueta = persona, WIDE."""
    import numpy as np
    min_shot, max_shot = RHYTHM.get(opts.get("ritmo") or "normal", RHYTHM["normal"])
    lab = np.array(labels, dtype=np.int16)
    n = len(lab)
    long_sil = int(3.0 / DT)
    use_wide = has_wide and opts.get("general_ambos", True)
    # 1) silencios: se queda en quien hablaba (o plano general si el silencio es largo)
    for k, a, b in runs(lab):
        if k == SILENCE:
            prev = lab[a - 1] if a > 0 else SILENCE
            fill = WIDE if (has_wide and opts.get("general_silencio", True) and b - a >= long_sil) else prev
            lab[a:b] = fill
    # 2) hablan a la vez: plano general si dura más de 0.8 s
    for k, a, b in runs(lab):
        if k == BOTH:
            prev = lab[a - 1] if a > 0 else BOTH
            lab[a:b] = WIDE if (use_wide and b - a >= int(0.8 / DT)) else prev
    # al inicio puede quedar SILENCE/BOTH: primer hablante o plano general
    first = next((int(x) for x in lab if x >= 0 or x == WIDE), WIDE if has_wide else 0)
    lab[(lab == SILENCE) | (lab == BOTH)] = first
    # 3) planos demasiado cortos (interjecciones, "sí", risas) se absorben
    min_w = int(min_shot / DT)
    changed = True
    while changed:
        changed = False
        rs = runs(lab)
        for idx, (k, a, b) in enumerate(rs):
            if b - a < min_w and len(rs) > 1:
                fill = rs[idx - 1][0] if idx > 0 else rs[idx + 1][0]
                lab[a:b] = fill
                changed = True
                break
    shots = [[k, a * DT, b * DT] for k, a, b in runs(lab)]
    # 4) variedad en planos largos: plano general o reacción de quien escucha, en una pausa
    out = []
    for k, a, b in shots:
        if k >= 0 and b - a > max_shot and (has_wide or (opts.get("reacciones", True) and len(people_cams) > 1)):
            t = a
            while b - t > max_shot:
                pos = t + max_shot * 0.65
                if envs is not None and k < len(envs):  # la pausa más clara cerca de ese punto
                    i0, i1 = int((pos - 2.0) / DT), int((pos + 2.0) / DT)
                    seg = envs[k][max(0, i0):max(i0 + 1, i1)]
                    if len(seg):
                        pos = (max(0, i0) + int(np.argmin(seg))) * DT
                cut_len = 2.5 if has_wide else 1.8
                alt = WIDE if has_wide and (not opts.get("reacciones", True) or len(out) % 2 == 0) else \
                    next((p for p in people_cams if p != k), WIDE if has_wide else k)
                if alt == k:
                    break
                out.append([k, t, pos])
                out.append([alt, pos, min(b, pos + cut_len)])
                t = min(b, pos + cut_len)
            if t < b:
                out.append([k, t, b])
        else:
            out.append([k, a, b])
    # 5) corte anticipado: el plano del que va a hablar entra unos fotogramas antes
    ant = float(opts.get("anticipar") or 0.0)
    if ant > 0:
        for i in range(1, len(out)):
            if out[i][0] >= 0 and out[i - 1][2] - out[i - 1][1] > ant + 0.5:
                out[i - 1][2] -= ant
                out[i][1] -= ant
    return [(a, b, k) for k, a, b in out if b - a > 0.04]


def plan_solo(envs, n_win, opts, cams, wide):
    """Una persona: cambia de cámara en pausas entre frases, alternando ángulos."""
    import numpy as np
    lo, hi = SOLO_RHYTHM.get(opts.get("ritmo") or "normal", SOLO_RHYTHM["normal"])
    E = np.max(np.stack(envs), axis=0) if envs else np.full(n_win, -90.0, dtype=np.float32)
    v = E[E > -85]
    noise, speech = (np.percentile(v, 15), np.percentile(v, 95)) if len(v) > 20 else (-60.0, -20.0)
    quiet = E < noise + 0.35 * max(speech - noise, 8.0)
    pauses = []  # centro de cada pausa de al menos 0.25 s
    for k, a, b in runs(quiet.astype(np.int16)):
        if k == 1 and (b - a) * DT >= 0.25:
            pauses.append((a + b) / 2 * DT)
    total = n_win * DT
    order = list(cams) + ([wide] if wide else [])
    shots, t, i, n_cut = [], 0.0, 0, 0
    cur = cams[0]
    while t < total - 0.1:
        cands = [p for p in pauses if t + lo <= p <= t + hi]
        end = cands[len(cands) // 2] if cands else min(total, t + hi)
        if total - end < lo:
            end = total
        shots.append((t, end, cur))
        t = end
        n_cut += 1
        # siguiente ángulo: alterna primeros planos y cada 3 cortes, plano general si existe
        if wide and n_cut % 3 == 0:
            cur = wide
        else:
            i = (i + 1) % len(cams)
            cur = cams[i] if cams[i] != cur or len(cams) == 1 else cams[(i + 1) % len(cams)]
    return shots


# ======================================================================== secuencia nueva
def video_coverage(tr, end_f):
    tot = 0
    for ci in tr.findall("clipitem"):
        try:
            s, e = int(ci.find("start").text), int(ci.find("end").text)
            tot += max(0, e - max(0, s))
        except (AttributeError, TypeError, ValueError):
            pass
    return tot / max(1, end_f)


def apply_shots(root, shots, cam_tracks, fps, name, off_tracks=()):
    """Cada cámara solo se ve en sus planos; audio y demás pistas intactos.
    off_tracks: cámaras que no se usan; se apagan (no se borran) para que no tapen a las demás."""
    from modules.engine import timeline as tl
    tl.resolve_transitions(root)
    full = {}
    for f in root.iter("file"):
        if f.get("id") and len(f) > 0 and f.get("id") not in full:
            full[f.get("id")] = copy.deepcopy(f)
    vtracks = root.findall(".//sequence/media/video/track")
    frames = [(int(round(a * fps)), int(round(b * fps)), cam) for a, b, cam in shots]
    for ti in sorted(set(cam_tracks)):
        if ti < 1 or ti > len(vtracks):
            continue
        tr = vtracks[ti - 1]
        mine = [(a, b) for a, b, cam in frames if cam == ti and b > a]
        new = []
        for ci in tr.findall("clipitem"):
            try:
                s, e = int(ci.find("start").text), int(ci.find("end").text)
                cin = int(ci.find("in").text) if ci.find("in") is not None else 0
            except (AttributeError, TypeError, ValueError):
                new.append(ci)
                continue
            if s < 0:
                new.append(ci)
                continue
            for n, (a, b) in enumerate(mine):
                x, y = max(s, a), min(e, b)
                if y <= x:
                    continue
                c = copy.deepcopy(ci)
                if ci.get("id"):
                    c.set("id", f"{ci.get('id')}-mc{n}")
                c.find("start").text, c.find("end").text = str(x), str(y)
                if c.find("in") is not None:
                    c.find("in").text = str(max(0, cin) + (x - s))
                if c.find("out") is not None:
                    c.find("out").text = str(max(0, cin) + (y - s))
                for tag in ("pproTicksIn", "pproTicksOut"):
                    el = c.find(tag)
                    if el is not None:
                        c.remove(el)
                new.append(c)
        for ci in tr.findall("clipitem"):
            tr.remove(ci)
        for c in new:
            tr.append(c)
    for ti in off_tracks:
        if 1 <= ti <= len(vtracks) and ti not in cam_tracks:
            tr = vtracks[ti - 1]
            en = tr.find("enabled")
            if en is None:
                en = ET.SubElement(tr, "enabled")
            en.text = "FALSE"
    # los enlaces audio-video ya no corresponden: se quitan (el audio queda intacto y en sincronía)
    for ci in root.iter("clipitem"):
        for lk in ci.findall("link"):
            ci.remove(lk)
    seen = set()
    for f in root.iter("file"):
        fid = f.get("id")
        if fid and fid not in seen:
            seen.add(fid)
            if len(f) == 0 and fid in full:
                for child in full[fid]:
                    f.append(copy.deepcopy(child))
    n = root.find(".//sequence/name")
    if n is not None:
        n.text = name


# ======================================================================== flujo
async def run_multicam(opts, selected):
    import numpy as np
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    t0 = time.time()
    mode = opts.get("modo") or "conversacion"
    log(f"🎥 Multicámara IA · {'Conversación' if mode == 'conversacion' else 'Una persona'}")
    tree = await tl.export_active_sequence(os.path.join(work_dir(), "secuencia.xml"))
    root = tree.getroot()
    fps = tl.sequence_fps(root)
    end_f = tl.sequence_end(root)
    duration = end_f / fps
    name_el = root.find(".//sequence/name")
    name = (name_el.text if name_el is not None else "") or "Secuencia"
    n_win = max(1, int(duration / DT))
    if tl.has_speed_changes(root):
        log("   ⚠️ Hay clips con cambio de velocidad: en esos clips los cortes pueden no ser exactos.")
    vtracks = root.findall(".//sequence/media/video/track")
    atracks = logical_audio_tracks(root, fps)
    mapping = {int(k): int(v) for k, v in (opts.get("map") or {}).items() if str(v).isdigit() and int(v) > 0}
    wide = int(opts.get("general") or 0)
    wide = wide if 1 <= wide <= len(vtracks) else 0
    log(f"   🎚️ {len(vtracks)} pistas de video · {len(atracks)} de audio · {fmt_time(duration)}")

    if mode == "una_persona":
        cams = [c for c in (opts.get("camaras") or []) if 1 <= int(c) <= len(vtracks) and int(c) != wide]
        cams = [int(c) for c in cams]
        if len(cams) + (1 if wide else 0) < 2:
            raise RuntimeError("elige al menos 2 cámaras (pistas de video) para alternar")
        voice = [t for t in atracks if t["clips"] and t["enabled"]]
        if opts.get("voz"):
            voice = [t for t in voice if t["index"] == int(opts["voz"])] or voice
        log("⏳ Buscando las pausas entre frases...")
        envs = [await asyncio.to_thread(track_envelope, t, fps, n_win) for t in voice[:2]]
        shots = plan_solo(envs, n_win, opts, cams, wide)
        cam_tracks = cams + ([wide] if wide else [])
        names = {c: f"Cámara V{c}" for c in cam_tracks}
    else:
        source = opts.get("fuente") or "microfonos"
        envs = None
        if source == "microfonos":
            mics = [t for t in atracks if t["index"] in mapping and t["clips"]]
            if len(mics) < 2:
                raise RuntimeError("asigna una cámara a al menos 2 micrófonos (uno por persona). Si todos hablan por un micrófono, elige 'La IA reconoce las voces'.")
            log(f"⏳ Escuchando {len(mics)} micrófonos para saber quién habla...")
            t = time.time()
            envs = [await asyncio.to_thread(track_envelope, m, fps, n_win) for m in mics]
            labels = activity_from_mics(envs)
            people = [mapping[m["index"]] for m in mics]
            names = {mapping[m["index"]]: f"Persona {n + 1} (A{m['index']})" for n, m in enumerate(mics)}
            log(f"   ✅ Listo en {time.time() - t:.1f}s")
        else:
            if source == "ia":
                log("⏳ La IA está reconociendo las voces...")
                segs, _ = await diarize_with_ai(selected, opts.get("pistas") or "todas")
            else:
                from modules.action_multicam import parse_transcription
                raw = parse_transcription(opts.get("texto") or "", fps)
                if not raw:
                    raise RuntimeError("no encontré oradores con tiempos en la transcripción (exporta CSV con oradores desde Premiere)")
                segs = [(c["start"], c["end"], int(c["speaker"]) - 1) for c in raw]
            n_people = max(k for _, _, k in segs) + 1
            log(f"   👥 {n_people} persona(s) detectada(s)")
            people = [mapping.get(k + 1, 0) for k in range(n_people)]
            if sum(1 for p in people if p) < 1:
                raise RuntimeError("asigna una cámara a cada persona")
            labels = activity_from_segments(segs, n_win)
            # personas sin cámara: se tratan como 'hablan varios' (plano general o se queda el plano anterior)
            for k, cam in enumerate(people):
                if not cam:
                    labels[labels == k] = BOTH
            names = {cam: f"Persona {k + 1}" for k, cam in enumerate(people) if cam}
        log("⏳ Aplicando reglas de edición...")
        raw_shots = plan_conversation(labels, opts, bool(wide), [k for k, c in enumerate(people) if c], envs)
        shots = []
        for a, b, k in raw_shots:
            cam = wide if k == WIDE else (people[k] if 0 <= k < len(people) and people[k] else (wide or next(c for c in people if c)))
            if shots and shots[-1][2] == cam and abs(shots[-1][1] - a) < 1e-6:
                shots[-1] = (shots[-1][0], b, cam)
            else:
                shots.append((a, b, cam))
        cam_tracks = sorted(set([c for c in people if c] + ([wide] if wide else [])))
    if wide:
        names[wide] = "Plano general"
    shots = [(max(0.0, a), min(duration, b), c) for a, b, c in shots if b > a]
    new_name = f"Multicámara IA - {name}"[:80]
    # otras cámaras que no se usan (cubren la mayor parte del video): se apagan para que no tapen el corte
    off = [int(x) for x in (opts.get("apagar") or [])] if opts.get("apagar") is not None else \
        [i for i, tr in enumerate(vtracks, 1) if i not in cam_tracks and video_coverage(tr, end_f) >= 0.5]
    off = [i for i in off if i not in cam_tracks]
    if off:
        log(f"   🔇 Pistas de video apagadas (cámaras sin usar): {', '.join('V%d' % i for i in off)}")
    apply_shots(root, shots, cam_tracks, fps, new_name, off)
    out = os.path.join(work_dir(), f"{slug(name)}_multicam.xml")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    await tl.import_sequence(out)
    per = {}
    for a, b, c in shots:
        per[c] = per.get(c, 0.0) + (b - a)
    stats = [{"cam": f"V{c}", "label": names.get(c, f"V{c}"), "seconds": round(s, 1), "pct": round(100 * s / max(duration, 0.01))}
             for c, s in sorted(per.items(), key=lambda x: -x[1])]
    res = {"name": name, "new_name": new_name, "mode": mode, "cuts": max(0, len(shots) - 1), "duration": fmt_time(duration),
           "avg": round(duration / max(1, len(shots)), 1), "stats": stats,
           "first": [{"clock": fmt_time(a), "cam": f"V{c}", "label": names.get(c, f"V{c}")} for a, b, c in shots[:12]]}
    log(f"🚀 ¡Listo en {time.time() - t0:.1f}s! Secuencia \"{new_name}\" · {res['cuts']} cambios de cámara · tu secuencia original no se tocó.")
    print("[MC_RESULT]")
    print(json.dumps(res, ensure_ascii=False))


async def run(prompt, selected=None):
    try:
        await run_multicam(_read_payload(prompt), selected)
    except Exception as e:
        log(f"❌ Multicámara IA: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
