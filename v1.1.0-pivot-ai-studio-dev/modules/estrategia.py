# modules/estrategia.py: Estrategia IA v1.1.0 (une "Estrategia IA" y "Estrategia de YouTube")
#
# Modos (un solo botón con menú):
#   director   Director de edición: marcadores de B-roll, zoom, texto, sonido, gráfico, ritmo, CTA, música
#   retencion  Retención con tu canal: cruza el video con tus videos que mejor funcionan y, si
#              conectaste Analytics, con su curva de retención REAL
#   ideas      Ideas para tu canal (videos largos o Shorts) basadas en lo que más te funciona
#   gancho     Revisión del gancho: nota de 1 a 10 de los primeros 30 s y 3 ganchos alternativos
#
# Analiza la SECUENCIA EDITADA con tiempos reales (reutiliza la lectura y la transcripción del
# Kit de Publicación, con caché). Los marcadores se llaman "(Pivot) ..." para poder quitarlos.
# Entrada: /action estrategia_v2 @file:<json>   Salida para el panel: "[STRAT_CARDS]" + JSON.
import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

from modules.config import BASE_DIR
from modules.kit_publicacion import sequence_audio, transcribe, fmt_time, slug, ask_llm, _read_payload

OUT_ROOT = os.path.join(os.path.expanduser("~"), "Documents", "Descargas_AI_Studio", "Estrategia IA")
MARK = "(Pivot)"

# tipo: (etiqueta, color de marcador de Premiere, emoji para el panel)
# Colores: 0 verde, 1 rojo, 2 morado, 3 naranja, 4 amarillo, 5 blanco, 6 azul, 7 cian
TYPES = {
    "broll":        ("B-roll", 6, "🎞️"),
    "zoom":         ("Zoom", 1, "🔍"),
    "texto":        ("Texto en pantalla", 4, "🔤"),
    "sfx":          ("Efecto de sonido", 7, "🔊"),
    "grafico":      ("Gráfico o dato", 2, "📊"),
    "ritmo":        ("Cambio de ritmo", 3, "✂️"),
    "cta":          ("Llamada a la acción", 0, "📣"),
    "musica":       ("Música", 5, "🎵"),
    "gancho":       ("Gancho", 1, "🪝"),
    "interrupcion": ("Interrupción de patrón", 3, "⚡"),
    "recompensa":   ("Recompensa / promesa", 2, "🎁"),
}
DENSITY = {"pocas": 1.0, "normal": 2.0, "muchas": 3.5}


def log(msg):
    print(msg, flush=True)


# ======================================================================== Premiere
REMOVE_JSX = ("(function(){var s=app.project.activeSequence;if(!s)return JSON.stringify({error:'No hay secuencia activa.'});"
              "var ms=s.markers,del=[],m=ms.getFirstMarker();while(m){if(String(m.name||'').indexOf('" + MARK + "')===0)del.push(m);"
              "m=ms.getNextMarker(m);}for(var i=0;i<del.length;i++){ms.deleteMarker(del[i]);}"
              "return JSON.stringify({success:true,removed:del.length});})()")


async def put_markers(markers, replace=True):
    from modules.bridge import jsx_eval
    removed = 0
    if replace:
        r = await jsx_eval(REMOVE_JSX, timeout=60.0)
        if isinstance(r, dict) and r.get("error"):
            raise RuntimeError("Premiere: " + r["error"])
        removed = (r or {}).get("removed", 0) if isinstance(r, dict) else 0
    payload = {"markers": [{"time": m["time"], "title": m["marker_name"], "comments": m["comment"], "color": m["color"]}
                           for m in markers]}
    r = await jsx_eval(f"addMarkers({json.dumps(json.dumps(payload, ensure_ascii=False))})", timeout=60.0)
    if isinstance(r, dict) and r.get("error"):
        raise RuntimeError("Premiere: " + r["error"])
    return removed


def clean_markers(raw, lines, duration, allowed, rate_per_min, min_gap=3.0):
    """Tiempos dentro del video, ajustados a inicios de frase reales, sin amontonarse."""
    starts = sorted({float(l["s"]) for l in lines})
    out = []
    for m in raw or []:
        try:
            t = float(m.get("time"))
        except (TypeError, ValueError):
            t = _parse_time(m.get("time"))
        if t is None or t < 0 or t > duration - 0.5:
            continue
        typ = str(m.get("type") or "").lower().strip()
        typ = {"b-roll": "broll", "b_roll": "broll", "text": "texto", "grafica": "grafico", "gráfico": "grafico",
               "sonido": "sfx", "música": "musica", "interrupción": "interrupcion"}.get(typ, typ)
        if typ not in TYPES or (allowed and typ not in allowed):
            continue
        if starts:
            near = min(starts, key=lambda x: abs(x - t))
            if abs(near - t) <= 2.5:
                t = near
        title = str(m.get("title") or TYPES[typ][0]).strip()[:60]
        comment = str(m.get("comment") or m.get("comments") or "").strip()[:400]
        out.append({"time": round(t, 2), "type": typ, "title": title, "comment": comment})
    out.sort(key=lambda m: m["time"])
    spaced = []
    for m in out:
        if spaced and m["time"] - spaced[-1]["time"] < min_gap:
            continue
        spaced.append(m)
    cap = int(max(4, min(40, round(duration / 60.0 * rate_per_min) + 2)))
    if len(spaced) > cap:  # se conservan repartidas por todo el video
        step = len(spaced) / cap
        spaced = [spaced[int(i * step)] for i in range(cap)]
    for m in spaced:
        label, color, emoji = TYPES[m["type"]]
        m.update({"label": label, "color": color, "emoji": emoji, "clock": fmt_time(m["time"]),
                  "marker_name": f"{MARK} {label}: {m['title']}"[:80]})
    return spaced


def _parse_time(v):
    try:
        parts = [float(x) for x in str(v).split(":")]
    except ValueError:
        return None
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def transcript_block(lines, limit=90000):
    rows = [f"[{fmt_time(l['s'])}] {l['t']}" for l in lines]
    text = "\n".join(rows)
    if len(text) > limit:
        step = max(1, round(len(text) / limit))
        text = "\n".join(r for i, r in enumerate(rows) if i % step == 0)
    return text


# ======================================================================== YouTube
YT = "https://www.googleapis.com/youtube/v3"


def _iso_dur(d):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, s = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + s


async def channel_videos(key, channel):
    """Canal + últimos 50 videos con estadísticas (YouTube Data API)."""
    async with httpx.AsyncClient(timeout=30.0) as c:
        r = (await c.get(f"{YT}/channels", params={"part": "snippet,statistics,contentDetails", "id": channel, "key": key})).json()
        if r.get("error"):
            raise RuntimeError("YouTube: " + r["error"].get("message", "error de la API"))
        if not r.get("items"):
            raise RuntimeError("no encontré el canal. Revisa el Channel ID en Ajustes API.")
        ch = r["items"][0]
        uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = (await c.get(f"{YT}/playlistItems", params={"part": "contentDetails", "playlistId": uploads, "maxResults": 50, "key": key})).json()
        ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        vids = []
        if ids:
            st = (await c.get(f"{YT}/videos", params={"part": "snippet,statistics,contentDetails", "id": ",".join(ids), "key": key})).json()
            now = datetime.now(timezone.utc)
            for v in st.get("items", []):
                pub = v["snippet"].get("publishedAt", "")
                try:
                    age = max(1.0, (now - datetime.fromisoformat(pub.replace("Z", "+00:00"))).total_seconds() / 86400)
                except Exception:
                    age = 30.0
                views = int(v["statistics"].get("viewCount", 0))
                likes = int(v["statistics"].get("likeCount", 0))
                comments = int(v["statistics"].get("commentCount", 0))
                dur = _iso_dur(v["contentDetails"].get("duration"))
                vids.append({"id": v["id"], "title": v["snippet"]["title"], "views": views, "likes": likes,
                             "comments": comments, "duration": dur, "published": pub[:10], "per_day": views / age,
                             "engagement": (likes + comments) / views * 100 if views else 0.0,
                             "short": dur <= 180})
    info = {"name": ch["snippet"]["title"], "subs": ch["statistics"].get("subscriberCount", "?"),
            "views": ch["statistics"].get("viewCount", "?")}
    return info, vids


def _yt_token():
    """Token de YouTube Analytics (si el usuario conectó su canal en el panel)."""
    path = os.path.join(BASE_DIR, "yt_tokens.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            t = json.load(f)
        exp = t.get("expiry", "")
        expired = True
        if exp:
            try:
                expired = datetime.fromisoformat(exp.replace("Z", "+00:00")) <= datetime.now(timezone.utc) + timedelta(minutes=2)
            except Exception:
                expired = True
        if expired and t.get("refresh_token"):
            r = httpx.post("https://oauth2.googleapis.com/token", timeout=30.0, data={
                "client_id": t.get("client_id", ""), "client_secret": t.get("client_secret", ""),
                "refresh_token": t["refresh_token"], "grant_type": "refresh_token"}).json()
            if "access_token" not in r:
                return None
            t["token"] = r["access_token"]
            if "expires_in" in r:
                t["expiry"] = (datetime.now(timezone.utc) + timedelta(seconds=r["expires_in"])).isoformat().replace("+00:00", "Z")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(t, f)
        return t.get("token") or None
    except Exception:
        return None


async def retention_curves(token, videos):
    """Curva de retención real (100 puntos) de cada video, con YouTube Analytics."""
    out = {}
    today = datetime.now().strftime("%Y-%m-%d")
    async with httpx.AsyncClient(timeout=30.0) as c:
        for v in videos:
            try:
                r = (await c.get("https://youtubeanalytics.googleapis.com/v2/reports", headers={"Authorization": f"Bearer {token}"},
                                 params={"ids": "channel==MINE", "startDate": v["published"] or "2010-01-01", "endDate": today,
                                         "metrics": "audienceWatchRatio,relativeRetentionPerformance",
                                         "dimensions": "elapsedVideoTimeRatio", "filters": f"video=={v['id']}"})).json()
            except Exception:
                continue
            rows = r.get("rows") or []
            if len(rows) >= 10:
                out[v["id"]] = [(float(a), float(b), float(cc)) for a, b, cc in rows]
    return out


def describe_curve(v, rows):
    """Resumen legible de una curva: qué % queda en momentos clave y dónde están las caídas."""
    dur = v["duration"] or 1

    def at(ratio):
        best = min(rows, key=lambda r: abs(r[0] - ratio))
        return best[1] * 100
    marks = [("0:30", min(0.99, 30 / dur)), ("25 %", 0.25), ("50 %", 0.5), ("75 %", 0.75)]
    parts = [f"{name}: {at(r):.0f}%" for name, r in marks]
    drops = []
    for i in range(1, len(rows) - 4):
        d = rows[i][1] - rows[i + 4][1]
        drops.append((d, rows[i][0], rows[i + 4][0]))
    drops.sort(reverse=True)
    picked = []
    for d, a, b in drops:
        if d < 0.04 or a < 0.03 or any(abs(a - p[1]) < 0.08 for p in picked):
            continue
        picked.append((d, a, b))
        if len(picked) == 2:
            break
    drop_txt = "; ".join(f"caída de {d * 100:.0f} puntos entre {fmt_time(a * dur)} y {fmt_time(b * dur)}" for d, a, b in picked)
    rises = [(rows[i + 1][1] - rows[i][1], rows[i][0]) for i in range(len(rows) - 1)]
    rise = max(rises) if rises else (0, 0)
    rise_txt = f"; repunte (la gente vuelve a ver) en {fmt_time(rise[1] * dur)}" if rise[0] > 0.02 else ""
    rel = sum(r[2] for r in rows) / len(rows)
    rel_txt = "mejor" if rel > 0.55 else ("peor" if rel < 0.45 else "parecida")
    return (f"\"{v['title']}\" ({fmt_time(dur)}, {v['views']:,} vistas): queda {', '.join(parts)}; {drop_txt}{rise_txt}; "
            f"retención {rel_txt} que videos similares de YouTube")


# ======================================================================== modos
async def _video_context(opts, selected):
    log("⏳ Leyendo el audio de tu secuencia editada...")
    t = time.time()
    wav, duration, name, info = await sequence_audio(opts.get("pistas") or "1")
    log(f"   🎚️ {info['clips']} clips · {fmt_time(duration)} · {time.time() - t:.1f}s")
    log("⏳ Transcribiendo con tiempos reales (queda en caché para los otros modos)...")
    t = time.time()
    lines, engine = await transcribe(wav, opts.get("transcripcion") or "auto", selected)
    log(f"   📝 {len(lines)} frases ({engine}) · {time.time() - t:.1f}s")
    if not lines:
        raise RuntimeError("no encontré voz en la secuencia")
    return {"name": name, "duration": duration, "engine": engine, "lines": lines}


def _style(opts):
    extra = []
    if opts.get("estilo"):
        extra.append(f"Estilo de edición deseado: {opts['estilo']}.")
    return " ".join(extra)


async def mode_director(opts, selected):
    ctx = await _video_context(opts, selected)
    allowed = [t for t in (opts.get("tipos") or []) if t in TYPES] or ["broll", "zoom", "texto", "sfx", "grafico", "ritmo", "cta"]
    rate = DENSITY.get(opts.get("cantidad") or "normal", 2.0)
    n_target = int(max(4, min(40, round(ctx["duration"] / 60.0 * rate) + 2)))
    log(f"⏳ El director de edición está revisando tu video ({n_target} sugerencias aprox.)...")
    types_txt = ", ".join(f"{t} ({TYPES[t][0]})" for t in allowed)
    prompt = f"""Eres director creativo y editor senior de YouTube y redes. Revisa este video ya editado y propone
decisiones de edición concretas que suban la retención y el impacto, atadas al SEGUNDO exacto.

VIDEO: "{ctx['name']}" · duración {fmt_time(ctx['duration'])} ({ctx['duration']:.0f} s)
{_style(opts)}
TIPOS PERMITIDOS: {types_txt}
CANTIDAD: unas {n_target} sugerencias repartidas por todo el video (no todas al inicio), mínimo 3 s entre una y otra.

TRANSCRIPCIÓN CON TIEMPOS REALES:
{transcript_block(ctx['lines'])}

Reglas:
- Cada sugerencia debe nacer de lo que se DICE en ese momento: si menciona una persona, lugar, producto o cifra,
  di exactamente qué mostrar ("muestra el logo de X", "pon el dato 73 % en grande").
- "time" en segundos desde el inicio (usa los tiempos de la transcripción).
- "title": 2 a 6 palabras. "comment": qué hacer y por qué ayuda, en 1 o 2 frases.
- Responde en el idioma de la transcripción.

Responde SOLO JSON:
{{"summary": "diagnóstico del video en 2 frases (ritmo, claridad, momentos flojos)",
  "markers": [{{"time": 12.5, "type": "broll", "title": "...", "comment": "..."}}]}}"""
    data = await ask_llm(prompt, selected, 9000)
    markers = clean_markers(data.get("markers"), ctx["lines"], ctx["duration"], allowed, rate)
    if not markers:
        raise RuntimeError("la IA no devolvió sugerencias válidas. Inténtalo de nuevo.")
    removed = await put_markers(markers, opts.get("reemplazar", True))
    log(f"   ✅ {len(markers)} marcadores añadidos" + (f" (quité {removed} anteriores de Pivot)" if removed else ""))
    return {"mode": "director", "title": "Director de edición", "name": ctx["name"], "duration": fmt_time(ctx["duration"]),
            "engine": ctx["engine"], "summary": data.get("summary", ""), "markers": markers}


async def mode_retencion(opts, selected):
    key, channel = opts.get("yt_key") or "", opts.get("yt_channel") or ""
    if not key or not channel:
        raise RuntimeError("falta tu YouTube API Key o tu Channel ID (Ajustes API).")
    log("📊 Leyendo tu canal de YouTube...")
    ch, vids = await channel_videos(key, channel)
    longs = [v for v in vids if not v["short"]] or vids
    top = sorted(longs, key=lambda v: v["views"], reverse=True)[:6]
    log(f"   ✅ {ch['name']} · {len(vids)} videos recientes · comparo con tus {len(top)} videos largos más vistos")
    curves_txt, real = [], False
    token = await asyncio.to_thread(_yt_token)
    if token:
        log("📈 Leyendo la retención real de esos videos (YouTube Analytics)...")
        curves = await retention_curves(token, top[:5])
        for v in top[:5]:
            if v["id"] in curves:
                curves_txt.append(describe_curve(v, curves[v["id"]]))
        real = bool(curves_txt)
        log(f"   ✅ {len(curves_txt)} curvas de retención reales" if real else "   ⚠️ Analytics no devolvió curvas; sigo con estadísticas públicas.")
    else:
        log("   ℹ️ Sin Analytics conectado: uso estadísticas públicas (conéctalo en el panel de YouTube para usar tu retención real).")
    ctx = await _video_context(opts, selected)
    stats = "\n".join(f"- \"{v['title']}\" · {fmt_time(v['duration'])} · {v['views']:,} vistas · {v['per_day']:.0f}/día · "
                      f"interacción {v['engagement']:.1f}%" for v in top)
    rate = DENSITY.get(opts.get("cantidad") or "normal", 2.0)
    allowed = ["gancho", "interrupcion", "recompensa", "cta", "ritmo", "broll", "texto", "zoom", "grafico"]
    log("⏳ Cruzando tu video con lo que retiene a TU audiencia...")
    prompt = f"""Eres estratega de retención de YouTube. Usa SOLO datos reales; nunca inventes porcentajes.

CANAL: {ch['name']} · {ch['subs']} suscriptores
VIDEOS LARGOS MÁS VISTOS:
{stats}
{'RETENCIÓN REAL DE ESOS VIDEOS (YouTube Analytics):' + chr(10) + chr(10).join('- ' + c for c in curves_txt) if real else 'No hay curvas de retención reales: basa el análisis en las estadísticas y en buenas prácticas, y dilo así.'}

VIDEO NUEVO: "{ctx['name']}" · {fmt_time(ctx['duration'])} ({ctx['duration']:.0f} s)
TRANSCRIPCIÓN CON TIEMPOS REALES:
{transcript_block(ctx['lines'])}

Tarea:
1. "insights": 3 a 5 patrones concretos de TU audiencia (cita el video y el dato real).
2. "markers": dónde, en ESTE video, aplicar esos patrones: reforzar el gancho, interrupción de patrón antes de
   las zonas donde tu audiencia suele irse, recordar la promesa/recompensa, CTA en el momento correcto, etc.
   Unas {int(max(4, min(25, round(ctx['duration'] / 60 * rate))))} marcas. "time" en segundos de este video.
   "comment" explica qué hacer y qué dato de tu canal lo justifica.
   Tipos: {', '.join(allowed)}.
3. "summary": 2 frases sobre el riesgo principal de retención de este video.
Responde en el idioma de la transcripción. SOLO JSON:
{{"summary": "...", "insights": ["..."], "markers": [{{"time": 0, "type": "gancho", "title": "...", "comment": "..."}}]}}"""
    data = await ask_llm(prompt, selected, 9000)
    markers = clean_markers(data.get("markers"), ctx["lines"], ctx["duration"], allowed, rate)
    if not markers:
        raise RuntimeError("la IA no devolvió marcas válidas. Inténtalo de nuevo.")
    removed = await put_markers(markers, opts.get("reemplazar", True))
    log(f"   ✅ {len(markers)} marcadores de retención añadidos" + (f" (quité {removed} anteriores de Pivot)" if removed else ""))
    return {"mode": "retencion", "title": "Retención con tu canal", "name": ctx["name"], "duration": fmt_time(ctx["duration"]),
            "engine": ctx["engine"], "summary": data.get("summary", ""), "markers": markers,
            "insights": [str(x) for x in (data.get("insights") or [])][:6],
            "data_note": ("Basado en la retención REAL de tus videos (YouTube Analytics)." if real else
                          "Basado en estadísticas públicas de tu canal. Conecta Analytics en el panel de YouTube para usar tu retención real.")}


async def mode_ideas(opts, selected):
    key, channel = opts.get("yt_key") or "", opts.get("yt_channel") or ""
    if not key or not channel:
        raise RuntimeError("falta tu YouTube API Key o tu Channel ID (Ajustes API).")
    log("📊 Leyendo tu canal de YouTube...")
    ch, vids = await channel_videos(key, channel)
    if not vids:
        raise RuntimeError("el canal no tiene videos públicos recientes.")
    fmt = opts.get("formato") or "ambos"
    pool = [v for v in vids if (fmt == "ambos") or (fmt == "shorts" and v["short"]) or (fmt == "largos" and not v["short"])] or vids
    by_views = sorted(pool, key=lambda v: v["views"], reverse=True)[:12]
    by_speed = sorted(pool, key=lambda v: v["per_day"], reverse=True)[:8]
    weakest = sorted(pool, key=lambda v: v["per_day"])[:5]
    row = lambda v: (f"- \"{v['title']}\" · {'Short' if v['short'] else fmt_time(v['duration'])} · {v['views']:,} vistas · "
                     f"{v['per_day']:.0f}/día · interacción {v['engagement']:.1f}% · {v['published']}")
    n = max(3, min(10, int(opts.get("cantidad_ideas") or 5)))
    log(f"   ✅ {ch['name']} · {len(vids)} videos · genero {n} ideas ({'Shorts' if fmt == 'shorts' else 'videos largos' if fmt == 'largos' else 'largos y Shorts'})...")
    prompt = f"""Eres estratega de contenido de YouTube. Basándote SOLO en lo que funciona en este canal, propone
{n} ideas de próximos videos ({'Shorts' if fmt == 'shorts' else 'videos largos' if fmt == 'largos' else 'mezcla de videos largos y Shorts'}).
{('Tema o enfoque pedido por el creador: ' + opts['tema']) if opts.get('tema') else ''}

CANAL: {ch['name']} · {ch['subs']} suscriptores
MÁS VISTOS:
{chr(10).join(row(v) for v in by_views)}
CRECEN MÁS RÁPIDO (vistas por día):
{chr(10).join(row(v) for v in by_speed)}
LOS QUE MENOS FUNCIONARON (evita estos patrones):
{chr(10).join(row(v) for v in weakest)}

Para cada idea: título (máx. 70 caracteres), concepto de miniatura (qué se ve y texto de 2 a 4 palabras), gancho
de los primeros 5 segundos, formato ("Largo" o "Short"), por qué funcionaría citando videos reales del canal, y
dificultad de producción (baja, media o alta). Responde en el idioma de los títulos del canal. SOLO JSON:
{{"summary": "qué le funciona a esta audiencia, en 2 frases",
  "ideas": [{{"title": "...", "thumbnail": "...", "hook": "...", "format": "Largo", "why": "...", "difficulty": "media"}}]}}"""
    data = await ask_llm(prompt, selected, 7000)
    ideas = []
    for it in data.get("ideas") or []:
        if str(it.get("title") or "").strip():
            ideas.append({k: str(it.get(k) or "").strip()[:400] for k in ("title", "thumbnail", "hook", "format", "why", "difficulty")})
    if not ideas:
        raise RuntimeError("la IA no devolvió ideas. Inténtalo de nuevo.")
    return {"mode": "ideas", "title": "Ideas para tu canal", "name": ch["name"], "summary": data.get("summary", ""),
            "ideas": ideas[:n], "top": [{"title": v["title"], "views": v["views"], "per_day": round(v["per_day"])} for v in by_speed[:5]]}


async def mode_gancho(opts, selected):
    ctx = await _video_context(opts, selected)
    first = [l for l in ctx["lines"] if l["s"] < 35] or ctx["lines"][:6]
    rest = " ".join(l["t"] for l in ctx["lines"])[:5000]
    log("⏳ Revisando tus primeros 30 segundos...")
    prompt = f"""Eres experto en ganchos de YouTube, Reels y TikTok. Evalúa el inicio de este video sin piedad pero con respeto.

VIDEO: "{ctx['name']}" · {fmt_time(ctx['duration'])}
PRIMEROS SEGUNDOS (tiempos reales):
{transcript_block(first)}

DE QUÉ TRATA TODO EL VIDEO (para saber qué promete):
{rest}

Evalúa: si en los primeros 5 segundos queda claro el tema, si hay una promesa o pregunta que obligue a quedarse,
si hay relleno (saludos largos, presentaciones), y si el gancho cumple lo que el video entrega después.
Escribe 3 ganchos alternativos usando, en lo posible, frases que el creador YA dice en el video (para que pueda
reordenar o regrabar poco). Responde en el idioma de la transcripción. SOLO JSON:
{{"score": 7, "verdict": "una frase", "first_words_seconds": 0.0,
  "strengths": ["..."], "problems": ["..."],
  "alternatives": [{{"hook": "texto del gancho", "how": "cómo lograrlo: qué frase mover, desde qué segundo, o qué regrabar", "why": "por qué retiene más"}}],
  "tips": ["consejo visual o de edición para el inicio"]}}"""
    data = await ask_llm(prompt, selected, 4000)
    try:
        score = max(1, min(10, int(round(float(data.get("score"))))))
    except (TypeError, ValueError):
        score = None
    hook_markers = []
    if opts.get("marcar_gancho", True) and first:
        end = max(l["e"] for l in first)
        hook_markers = clean_markers([{"time": 0, "type": "gancho", "title": f"Gancho {score}/10" if score else "Gancho",
                                       "comment": str(data.get("verdict") or "")}], ctx["lines"], ctx["duration"], ["gancho"], 10)
        try:
            await put_markers(hook_markers, replace=False)
        except Exception as e:
            log(f"   ⚠️ No pude poner el marcador del gancho ({e}).")
    return {"mode": "gancho", "title": "Revisión del gancho", "name": ctx["name"], "duration": fmt_time(ctx["duration"]),
            "engine": ctx["engine"], "score": score, "verdict": str(data.get("verdict") or ""),
            "strengths": [str(x) for x in (data.get("strengths") or [])][:5],
            "problems": [str(x) for x in (data.get("problems") or [])][:5],
            "alternatives": [{k: str(a.get(k) or "") for k in ("hook", "how", "why")} for a in (data.get("alternatives") or []) if a.get("hook")][:3],
            "tips": [str(x) for x in (data.get("tips") or [])][:5],
            "opening": [{"clock": fmt_time(l["s"]), "time": l["s"], "text": l["t"]} for l in first[:8]],
            "markers": hook_markers}


# ======================================================================== guardar
def save_txt(res):
    os.makedirs(OUT_ROOT, exist_ok=True)
    path = os.path.join(OUT_ROOT, f"{res['mode']}_{slug(res.get('name'))}_{time.strftime('%Y%m%d_%H%M')}.txt")
    rows = [f"ESTRATEGIA IA · {res['title']} · {res.get('name', '')}", ""]
    if res.get("summary"):
        rows += [res["summary"], ""]
    if res.get("data_note"):
        rows += [res["data_note"], ""]
    for x in res.get("insights") or []:
        rows.append(f"• {x}")
    if res.get("insights"):
        rows.append("")
    for m in res.get("markers") or []:
        rows.append(f"[{m['clock']}] {m['label']}: {m['title']}\n        {m['comment']}")
    if res.get("score") is not None:
        rows.append(f"Nota del gancho: {res['score']}/10 · {res.get('verdict', '')}")
    for k, t in (("strengths", "Lo que funciona"), ("problems", "Lo que falla"), ("tips", "Consejos")):
        if res.get(k):
            rows.append(f"\n{t}:")
            rows += [f"  • {x}" for x in res[k]]
    for i, a in enumerate(res.get("alternatives") or [], 1):
        rows.append(f"\nGancho {i}: {a['hook']}\n  Cómo: {a['how']}\n  Por qué: {a['why']}")
    for i, it in enumerate(res.get("ideas") or [], 1):
        rows.append(f"\n{i}. {it['title']} ({it['format']}, dificultad {it['difficulty']})\n   Miniatura: {it['thumbnail']}\n"
                    f"   Gancho: {it['hook']}\n   Por qué: {it['why']}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    return path


async def run(prompt, selected=None):
    try:
        opts = _read_payload(prompt)
        mode = opts.get("modo") or "director"
        t0 = time.time()
        log(f"✨ Estrategia IA · {({'director': 'Director de edición', 'retencion': 'Retención con tu canal', 'ideas': 'Ideas para tu canal', 'gancho': 'Revisión del gancho'}).get(mode, mode)}")
        fn = {"director": mode_director, "retencion": mode_retencion, "ideas": mode_ideas, "gancho": mode_gancho}.get(mode)
        if not fn:
            raise RuntimeError("modo desconocido")
        res = await fn(opts, selected)
        res["txt"] = save_txt(res)
        log(f"🚀 Listo en {time.time() - t0:.1f}s · guardado en {res['txt']}")
        print("[STRAT_CARDS]")
        print(json.dumps(res, ensure_ascii=False))
    except Exception as e:
        log(f"❌ Estrategia IA: {e}")
        try:
            import traceback
            d = os.path.join(os.path.expanduser("~"), ".pivot")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "last_error.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
        except Exception:
            pass
        sys.exit(1)
