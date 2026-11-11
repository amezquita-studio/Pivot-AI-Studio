# modules/zooms.py: Zooms automáticos (v1.1.0)
# Busca las frases más interesantes (IA sobre la transcripción) o los énfasis de la voz (sin IA) y pone
# capas de ajuste "Pivot Zoom" con un efecto de zoom (Transformar o Aumentar) en una pista VACÍA arriba de todo.
# No borra ni se superpone a nada: la secuencia se modifica solo añadiendo esa pista.
# Entrada: /action zooms_auto @file:<json>   Salida: "[ZOOM_RESULT]" + JSON.
import json
import os
import sys
import time

from modules.kit_publicacion import sequence_audio, transcribe, fmt_time, ask_llm, _read_payload

DENSITY = {"pocos": 40.0, "normal": 20.0, "muchos": 11.0}          # un zoom cada N segundos, aprox.
INTENSITY = {"sutil": 108, "media": 115, "fuerte": 125}
STYLES = ("suave", "rapido", "corte")
MIN_LEN, MAX_LEN, MIN_GAP = 1.0, 7.0, 2.0


def log(msg):
    print(msg, flush=True)


# ======================================================================== cortes del video
def video_cuts(root, fps):
    """Tiempos (s) donde cambia la imagen: un zoom no debe cruzar un corte del video de abajo."""
    cuts = set()
    video = root.find(".//sequence/media/video")
    if video is None:
        return []
    for tr in video.findall("track"):
        en = tr.find("enabled")
        if en is not None and (en.text or "").upper() == "FALSE":
            continue
        for ci in tr.findall("clipitem"):
            nm = ci.find("name")
            if nm is not None and (nm.text or "") == "Pivot Zoom":
                continue
            for tag in ("start", "end"):
                el = ci.find(tag)
                try:
                    v = int(el.text)
                    if v >= 0:
                        cuts.add(round(v / fps, 3))
                except (AttributeError, TypeError, ValueError):
                    pass
    return sorted(cuts)


# ======================================================================== elegir momentos
def prompt_moments(opts, name, duration, lines, n):
    from modules.clips_ia import transcript_block
    extra = f"\nINSTRUCCIONES DEL CREADOR: {opts['instrucciones']}" if opts.get("instrucciones") else ""
    return f"""Eres editor de video experto en retención (YouTube, Reels, podcasts). VIDEO: "{name}" · {fmt_time(duration)}.{extra}
Elige unas {n} FRASES donde un zoom (acercamiento) aporte energía: revelaciones, datos sorprendentes, remates de humor,
frases contundentes o citables, preguntas al espectador, cambios de tema importantes y llamados a la acción.
Evita frases de relleno, saludos y momentos seguidos. Repártelos por todo el video, separados al menos 6 segundos.
Cada zoom dura lo que dura la frase o la parte clave (entre 1.5 y 6 segundos).
Para cada uno sugiere el estilo:
- "suave": acercamiento lento durante la frase (reflexión, emoción, historia).
- "rapido": entrada rápida y se mantiene (énfasis, dato fuerte, remate).
- "corte": salto instantáneo de encuadre (golpe, humor, sorpresa).
Y la intensidad: "sutil", "media" o "fuerte". Usa los tiempos de la transcripción.

Responde SOLO JSON:
{{"items": [{{"start": 12.3, "end": 15.8, "text": "frase", "style": "rapido", "intensity": "media", "why": "dato sorprendente"}}]}}

TRANSCRIPCIÓN [inicio-fin en segundos]:
{transcript_block(lines)}"""


def moments_from_voice(wav, n, duration):
    """Sin IA: inicios de frase con más energía (énfasis), sobre todo después de una pausa."""
    import numpy as np
    from modules.engine.audio import level_profile, auto_threshold_from_rms, silences_from_peaks
    peaks, rms = level_profile(wav)
    thr = auto_threshold_from_rms(rms).get("threshold", -35.0)
    sil = [(float(x), float(y)) for x, y in silences_from_peaks(peaks, thr, 0.35)]
    # tramos de voz entre silencios, con la pausa que los precede
    spans, t, pause = [], 0.0, 1.0
    for a, b in sil + [(duration, duration)]:
        if a - t > 0.6:
            spans.append((t, a, pause))
        t, pause = b, b - a
    ok = np.isfinite(rms)
    voiced = rms[ok & (rms > thr)]
    med = float(np.median(voiced)) if len(voiced) else -30.0
    out = []
    for a, b, pz in spans:
        seg = rms[int(a / 0.05):max(int(a / 0.05) + 1, int(min(b, a + 1.8) / 0.05))]
        seg = seg[np.isfinite(seg)]
        if not len(seg):
            continue
        energy = float(np.mean(seg)) - med
        score = energy + min(pz, 2.0) * 3.0
        out.append({"start": a, "end": min(b, a + 5.0), "score": score, "text": "", "why": "énfasis en la voz",
                    "style": "rapido" if energy > 4 else "suave", "intensity": "media"})
    out.sort(key=lambda m: -m["score"])
    return out[: n * 2]


# ======================================================================== reglas
def snap(m, lines):
    """Ajusta inicio/fin a las frases reales de la transcripción."""
    a, b = float(m["start"]), float(m["end"])
    if lines:
        best = min(lines, key=lambda l: abs(l["s"] - a))
        if abs(best["s"] - a) < 1.2:
            a = best["s"]
        ends = [l["e"] for l in lines if l["e"] > a + 0.8]
        if ends:
            e = min(ends, key=lambda x: abs(x - b))
            if abs(e - b) < 1.5:
                b = e
    return max(0.0, a - 0.08), b + 0.15


def plan_zooms(moments, lines, cuts, duration, opts, n):
    style_opt = opts.get("estilo") or "mixto"
    inten_opt = opts.get("intensidad") or "media"
    out, k = [], 0
    for m in moments:
        try:
            a, b = snap(m, lines)
        except (TypeError, ValueError, KeyError):
            continue
        b = min(b, duration - 0.05, a + MAX_LEN)
        # no cruzar un corte del video de abajo: queda la parte más larga
        inner = [c for c in cuts if a + 0.05 < c < b - 0.05]
        if inner:
            pts = [a] + inner + [b]
            parts = sorted(zip(pts, pts[1:]), key=lambda p: -(p[1] - p[0]))
            a, b = parts[0]
        if b - a < MIN_LEN:
            continue
        if any(not (b + MIN_GAP <= z["s"] or a >= z["e"] + MIN_GAP) for z in out):
            continue
        style = style_opt if style_opt in STYLES else (m.get("style") if m.get("style") in STYLES else STYLES[k % 3])
        inten = inten_opt if inten_opt in INTENSITY else (m.get("intensity") if m.get("intensity") in INTENSITY else "media")
        out.append({"s": round(a, 3), "e": round(b, 3), "style": style, "scale": INTENSITY[inten], "intensity": inten,
                    "text": (m.get("text") or "")[:140], "why": (m.get("why") or "")[:120]})
        k += 1
        if len(out) >= n:
            break
    out.sort(key=lambda z: z["s"])
    return out


# ======================================================================== flujo
async def run_zooms(opts, selected):
    from modules.bridge import jsx_eval
    from modules.engine import timeline as tl
    from modules.engine.media import work_dir
    t0 = time.time()
    effect = "magnify" if opts.get("efecto") == "aumentar" else "transform"
    if opts.get("quitar"):
        res = await jsx_eval(f"pivotZooms({json.dumps(json.dumps({'only_remove': True}))})", timeout=120)
        if isinstance(res, dict) and res.get("error"):
            raise RuntimeError(res["error"])
        log(f"🧹 Quité {res.get('removed', 0) if isinstance(res, dict) else 0} zoom(s) de Pivot. Tus clips no se tocaron.")
        return
    log("🔎 Zooms automáticos")
    log("⏳ 1/4 Leyendo la secuencia...")
    tree = await tl.export_active_sequence(os.path.join(work_dir(), "zooms_seq.xml"))
    root = tree.getroot()
    fps = tl.sequence_fps(root)
    cuts = video_cuts(root, fps)
    wav, duration, name, info = await sequence_audio(opts.get("pistas") or "1")
    n = max(1, round(duration / DENSITY.get(opts.get("cantidad") or "normal", 20.0)))
    log(f"   🎚️ {fmt_time(duration)} · {len(cuts)} cortes de imagen · objetivo: unos {n} zooms")
    lines, engine = [], "voz"
    if (opts.get("fuente") or "ia") == "ia":
        log("⏳ 2/4 Transcribiendo...")
        t = time.time()
        lines, engine = await transcribe(wav, opts.get("transcripcion") or "auto", selected)
        if not lines:
            raise RuntimeError("no encontré voz en la secuencia")
        log(f"   📝 {len(lines)} frases ({engine}) · {time.time() - t:.1f}s")
        log("⏳ 3/4 La IA está eligiendo las frases más interesantes...")
        data = await ask_llm(prompt_moments(opts, name, duration, lines, n), selected, 6000)
        moments = [m for m in (data.get("items") or []) if isinstance(m, dict) and "start" in m and "end" in m]
    else:
        log("⏳ 2/4 Buscando los énfasis de la voz (sin IA)...")
        moments = moments_from_voice(wav, n, duration)
        log("⏳ 3/4 Eligiendo los mejores momentos...")
    zooms = plan_zooms(moments, lines, cuts, duration, opts, n)
    if not zooms:
        raise RuntimeError("no encontré momentos para hacer zoom")
    log(f"⏳ 4/4 Poniendo {len(zooms)} capas de ajuste con {'Aumentar' if effect == 'magnify' else 'Transformar'}...")
    cfg = {"zooms": [{"s": z["s"], "e": z["e"], "style": z["style"], "scale": z["scale"]} for z in zooms],
           "effect": effect, "center": opts.get("centro") or "centro", "replace": opts.get("reemplazar", True)}
    res = await jsx_eval(f"pivotZooms({json.dumps(json.dumps(cfg))})", timeout=600)
    if not isinstance(res, dict):
        raise RuntimeError(f"Premiere respondió algo inesperado: {str(res)[:200]}")
    if res.get("error") == "NO_ADJ":
        log("⚠️ Tu proyecto todavía no tiene una capa de ajuste. Créala una sola vez: en el panel Proyecto, "
            "botón Nuevo elemento (o Archivo > Nuevo) > Capa de ajuste, Aceptar. Luego vuelve a pulsar Zooms automáticos.")
        print("[ZOOM_RESULT]")
        print(json.dumps({"need_adj": True}, ensure_ascii=False))
        return
    if res.get("error"):
        raise RuntimeError(res["error"])
    for e in res.get("errors") or []:
        log(f"   ⚠️ Zoom {e}")
    out = {"name": name, "duration": fmt_time(duration), "engine": engine, "done": res.get("done", 0), "total": len(zooms),
           "track": res.get("track"), "created": res.get("created"), "removed": res.get("removed", 0),
           "effect": "Aumentar" if effect == "magnify" else "Transformar",
           "items": [{"clock": fmt_time(z["s"]), "seconds": round(z["e"] - z["s"], 1), "style": z["style"],
                      "scale": z["scale"], "text": z["text"], "why": z["why"]} for z in zooms]}
    log(f"🚀 ¡Listo en {time.time() - t0:.1f}s! {out['done']} de {len(zooms)} zooms en la pista V{out['track']}"
        f"{' (nueva)' if out['created'] else ''}. Tus clips no se tocaron.")
    print("[ZOOM_RESULT]")
    print(json.dumps(out, ensure_ascii=False))


async def run(prompt, selected=None):
    try:
        await run_zooms(_read_payload(prompt), selected)
    except Exception as e:
        log(f"❌ Zooms automáticos: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
