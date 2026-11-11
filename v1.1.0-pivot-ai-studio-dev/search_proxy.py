# Proxy de búsqueda para el Buscador Universal.
# Node.js en CEP tiene problemas de DNS, así que Python hace las peticiones HTTP.
# Uso: python search_proxy.py <provider> <query> <api_key>
# Devuelve JSON por stdout.
import sys
import io
import json
import requests
import socket
import urllib3.util.connection as urllib3_cn

def allowed_gai_family():
    return socket.AF_INET

urllib3_cn.allowed_gai_family = allowed_gai_family

# v1.1.0: respaldo de DNS (DNS sobre HTTPS) si el sistema no resuelve un dominio
import os as _os_nf
sys.path.insert(0, _os_nf.path.dirname(_os_nf.path.abspath(__file__)))
try:
    from modules import netfix as _netfix
    _netfix.install()
except Exception:
    _netfix = None

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

provider = sys.argv[1] if len(sys.argv) > 1 else ""

# v1.1.0: Buscador de recursos nuevo. Uso: python search_proxy.py stock '<json>'
# Las llaves se leen de config.json (ya no se pasan por la línea de comandos).
if provider == "stock":
    import os as _os
    _base = _os.path.dirname(_os.path.abspath(__file__))
    sys.path.insert(0, _base)
    try:
        from modules import stock as _stock
        _args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        _res = _stock.search(_args.get("provider", ""), _args.get("query", ""), _args.get("type", ""),
                             _args.get("page", 1), _args.get("orientation", ""), _args.get("license", ""),
                             _stock.load_keys(_base))
        print(json.dumps(_res, ensure_ascii=False))
    except Exception as _e:
        _msg = str(_e) if _e.__class__.__name__ == "StockError" else f"No se pudo completar la búsqueda: {_e}"
        print(json.dumps({"error": _msg}, ensure_ascii=False))
    sys.stdout.flush()
    sys.exit(0)
query = sys.argv[2] if len(sys.argv) > 2 else ""
import urllib.parse
query = urllib.parse.quote(query)
api_key = sys.argv[3] if len(sys.argv) > 3 else ""
page = sys.argv[4] if len(sys.argv) > 4 else "1"

if not provider:
    print(json.dumps({"error": "Falta el argumento: provider"}))
    sys.exit(1)

if not query and provider not in ("youtube_analytics",):
    print(json.dumps({"error": "Faltan argumentos: provider y query"}))
    sys.exit(1)

try:
    with requests.Session() as client:
        # v1.1.0: tiempo límite por defecto para que una API lenta no congele el panel
        _pivot_request = client.request
        client.request = lambda method, url, **kw: _pivot_request(method, url, timeout=kw.pop("timeout", 25), **kw)
        if provider == "pexels":
            if not api_key:
                print(json.dumps({"error": "Falta tu API Key de Pexels. Colócala en Ajustes API."}))
                sys.exit(0)
            res = client.get(
                f"https://api.pexels.com/videos/search?query={query}&per_page=12&page={page}",
                headers={"Authorization": api_key}
            )
            data = res.json()
            
            results = []
            for video in data.get("videos", []):
                hd = next((f for f in video.get("video_files", []) if f.get("quality") == "hd"), None)
                sd = next((f for f in video.get("video_files", []) if f.get("quality") == "sd"), None)
                dl_url = hd["link"] if hd else video["video_files"][0]["link"] if video.get("video_files") else ""
                preview_url = sd["link"] if sd else dl_url
                results.append({
                    "image": video.get("image", ""),
                    "video_preview": preview_url,
                    "type": "video",
                    "url": dl_url,
                    "premium": False,
                    "provider": "pexels"
                })
            print(json.dumps({"results": results}))

        elif provider == "pixabay":
            if not api_key:
                print(json.dumps({"error": "Falta tu API Key de Pixabay. Colócala en Ajustes API."}))
                sys.exit(0)
            res = client.get(
                f"https://pixabay.com/api/videos/?key={api_key}&q={query}&per_page=12&page={page}"
            )
            data = res.json()
            
            results = []
            for video in data.get("hits", []):
                dl_url = video.get("videos", {}).get("large", {}).get("url", "")
                if not dl_url:
                    dl_url = video.get("videos", {}).get("medium", {}).get("url", "")
                    
                preview_url = video.get("videos", {}).get("tiny", {}).get("url", "")
                if not preview_url: preview_url = dl_url
                
                img = f"https://i.vimeocdn.com/video/{video.get('picture_id', '')}_295x166.jpg"
                results.append({
                    "image": img,
                    "video_preview": preview_url,
                    "type": "video",
                    "url": dl_url,
                    "premium": False,
                    "provider": "pixabay"
                })
            print(json.dumps({"results": results}))

        elif provider == "freepik":
            if not api_key:
                print(json.dumps({"error": "Falta tu API Key de Freepik. Colócala en Ajustes API."}))
                sys.exit(0)
            res = client.get(
                f"https://api.freepik.com/v1/resources?term={query}&limit=12&page={page}",
                headers={
                    "Accept-Language": "es-ES",
                    "Accept": "application/json",
                    "x-freepik-api-key": api_key
                }
            )
            data = res.json()
            
            results = []
            for item in data.get("data", []):
                img = item.get("image", {}).get("source", {}).get("url", "") if isinstance(item.get("image"), dict) else ""
                results.append({
                    "image": img,
                    "type": "image",
                    "url": item.get("url", ""),
                    "premium": bool(item.get("premium", False)),
                    "provider": "freepik"
                })
            print(json.dumps({"results": results}))

        elif provider == "youtube_stats":
            if not api_key:
                print(json.dumps({"error": "Falta tu API Key de YouTube."}))
                sys.exit(0)
            
            # query acts as the channel ID in this case
            channel_id = query
            if not channel_id:
                print(json.dumps({"error": "Falta el ID del canal de YouTube."}))
                sys.exit(0)
                
            res = client.get(
                f"https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&id={channel_id}&key={api_key}"
            )
            data = res.json()
            
            if "items" not in data or len(data["items"]) == 0:
                print(json.dumps({"error": "No se encontró el canal. Revisa tu ID de canal."}))
                sys.exit(0)
                
            channel = data["items"][0]
            
            # Function to format large numbers
            def format_number(num):
                try:
                    num = int(num)
                    if num >= 1_000_000:
                        return f"{num/1_000_000:.1f}M".replace(".0M", "M")
                    elif num >= 1_000:
                        return f"{num/1_000:.1f}K".replace(".0K", "K")
                    return str(num)
                except:
                    return str(num)
            
            thumbs = channel["snippet"].get("thumbnails", {})
            st = channel.get("statistics", {})
            stats = {
                "channelName": channel["snippet"]["title"],
                "subscribers": format_number(st.get("subscriberCount", "0")),
                "videoCount": format_number(st.get("videoCount", "0")),
                "views": format_number(st.get("viewCount", "0")),
                "thumbnail": (thumbs.get("medium") or thumbs.get("default") or {}).get("url", ""),
                # v1.1.0: números sin formato y datos para el panel nuevo
                "subscribersRaw": int(st.get("subscriberCount", 0) or 0),
                "viewsRaw": int(st.get("viewCount", 0) or 0),
                "videosRaw": int(st.get("videoCount", 0) or 0),
                "hiddenSubscribers": bool(st.get("hiddenSubscriberCount")),
                "customUrl": channel["snippet"].get("customUrl", ""),
                "channelId": channel.get("id", channel_id),
            }
            
            print(json.dumps({"stats": stats}))

        elif provider == "youtube_analytics":
            import os
            from datetime import datetime, timedelta, timezone
            script_dir = os.path.dirname(os.path.abspath(__file__))
            tokens_path = os.path.join(script_dir, "yt_tokens.json")
            if not os.path.exists(tokens_path):
                print(json.dumps({"error": "No hay tokens. Debes conectar Analytics primero.", "auth_required": True}))
                sys.exit(0)
                
            try:
                with open(tokens_path, "r") as f:
                    token_data = json.load(f)
                
                access_token = token_data.get("token", "")
                refresh_token = token_data.get("refresh_token", "")
                client_id = token_data.get("client_id", "")
                client_secret = token_data.get("client_secret", "")
                
                # Check if token is expired and refresh if needed
                expiry_str = token_data.get("expiry", "")
                needs_refresh = False
                if expiry_str:
                    try:
                        expiry = datetime.fromisoformat(expiry_str.replace("Z", "+00:00"))
                        if datetime.now(timezone.utc) >= expiry:
                            needs_refresh = True
                    except:
                        needs_refresh = True
                
                if needs_refresh and refresh_token:
                    refresh_res = client.post("https://oauth2.googleapis.com/token", data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token"
                    })
                    refresh_data = refresh_res.json()
                    if "access_token" in refresh_data:
                        access_token = refresh_data["access_token"]
                        token_data["token"] = access_token
                        if "expires_in" in refresh_data:
                            new_expiry = datetime.now(timezone.utc) + timedelta(seconds=refresh_data["expires_in"])
                            token_data["expiry"] = new_expiry.isoformat().replace("+00:00", "Z")
                        with open(tokens_path, "w") as f:
                            json.dump(token_data, f)
                    else:
                        print(json.dumps({"error": "No se pudo refrescar el token.", "auth_required": True}))
                        sys.exit(0)
                
                headers = {"Authorization": f"Bearer {access_token}"}
                
                end_date = datetime.now().strftime("%Y-%m-%d")
                start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
                start_date_28 = (datetime.now() - timedelta(days=28)).strftime("%Y-%m-%d")
                
                analytics_url = "https://youtubeanalytics.googleapis.com/v2/reports"
                yt_data_url = "https://www.googleapis.com/youtube/v3"
                
                result = {}
                
                # ══════════════════════════════════════════════
                # 1. MÉTRICAS PRINCIPALES (últimos 365 días)
                # ══════════════════════════════════════════════
                main_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost"
                })
                main_data = main_res.json()
                
                # Check for API error
                if "error" in main_data:
                    print(json.dumps({"error": main_data["error"].get("message", "Error de API de YouTube"), "auth_required": False}))
                    sys.exit(0)
                    
                if main_data.get("rows") and len(main_data["rows"]) > 0:
                    row = main_data["rows"][0]
                    result["views_365"] = int(row[0])
                    result["watch_time_hours"] = round(float(row[1]) / 60, 1)
                    result["avg_view_duration_sec"] = int(row[2])
                    result["subs_gained_365"] = int(row[3])
                    result["subs_lost_365"] = int(row[4])
                
                # Últimos 28 días
                main_28_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date_28,
                    "endDate": end_date,
                    "metrics": "views,estimatedMinutesWatched,averageViewDuration,subscribersGained"
                })
                main_28_data = main_28_res.json()
                if main_28_data.get("rows") and len(main_28_data["rows"]) > 0:
                    row = main_28_data["rows"][0]
                    result["views_28"] = int(row[0])
                    result["watch_time_hours_28"] = round(float(row[1]) / 60, 1)
                    result["avg_view_duration_sec_28"] = int(row[2])
                    result["subs_gained_28"] = int(row[3])
                
                # ══════════════════════════════════════════════
                # 1b. v1.1.0: TENDENCIA DIARIA y comparación con los 28 días anteriores
                # ══════════════════════════════════════════════
                try:
                    start_56 = (datetime.now() - timedelta(days=56)).strftime("%Y-%m-%d")
                    daily_res = client.get(analytics_url, headers=headers, params={
                        "ids": "channel==MINE", "startDate": start_56, "endDate": end_date,
                        "metrics": "views,estimatedMinutesWatched,subscribersGained,subscribersLost,likes,comments,shares",
                        "dimensions": "day", "sort": "day"
                    })
                    rows = daily_res.json().get("rows", []) or []
                    cut = (datetime.now() - timedelta(days=28)).strftime("%Y-%m-%d")
                    cur = [r for r in rows if r[0] > cut]
                    prev = [r for r in rows if r[0] <= cut]
                    def _sum(rs, i):
                        return sum(float(r[i] or 0) for r in rs)
                    result["daily"] = [{"d": r[0], "v": int(r[1]), "h": round(float(r[2]) / 60, 1),
                                        "s": int(r[3]) - int(r[4])} for r in cur]
                    result["compare"] = {
                        "views": [int(_sum(cur, 1)), int(_sum(prev, 1))],
                        "watch_hours": [round(_sum(cur, 2) / 60, 1), round(_sum(prev, 2) / 60, 1)],
                        "subs_net": [int(_sum(cur, 3) - _sum(cur, 4)), int(_sum(prev, 3) - _sum(prev, 4))],
                        "likes": [int(_sum(cur, 5)), int(_sum(prev, 5))],
                        "comments": [int(_sum(cur, 6)), int(_sum(prev, 6))],
                        "shares": [int(_sum(cur, 7)), int(_sum(prev, 7))],
                    }
                    eng_res = client.get(analytics_url, headers=headers, params={
                        "ids": "channel==MINE", "startDate": start_date_28, "endDate": end_date,
                        "metrics": "averageViewPercentage,averageViewDuration"
                    })
                    erows = eng_res.json().get("rows", []) or []
                    if erows:
                        result["avg_view_pct_28"] = round(float(erows[0][0] or 0), 1)
                except Exception:
                    pass

                # ══════════════════════════════════════════════
                # 2. AUDIENCIA: Suscritos vs No suscritos
                # ══════════════════════════════════════════════
                sub_status_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "views",
                    "dimensions": "subscribedStatus"
                })
                sub_status_data = sub_status_res.json()
                sub_views = {"SUBSCRIBED": 0, "UNSUBSCRIBED": 0}
                for row in sub_status_data.get("rows", []):
                    sub_views[row[0]] = int(row[1])
                total_sub_views = sub_views["SUBSCRIBED"] + sub_views["UNSUBSCRIBED"]
                result["audience_subscribed_pct"] = round(sub_views["SUBSCRIBED"] / max(total_sub_views, 1) * 100, 1)
                result["audience_unsubscribed_pct"] = round(sub_views["UNSUBSCRIBED"] / max(total_sub_views, 1) * 100, 1)
                
                # ══════════════════════════════════════════════
                # 3. TOP PAÍSES
                # ══════════════════════════════════════════════
                countries_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "views",
                    "dimensions": "country",
                    "sort": "-views",
                    "maxResults": "5"
                })
                countries_data = countries_res.json()
                top_countries = []
                for row in countries_data.get("rows", []):
                    top_countries.append({"country": row[0], "views": int(row[1])})
                result["top_countries"] = top_countries
                
                # ══════════════════════════════════════════════
                # 4. GRUPO DE EDAD PRINCIPAL
                # ══════════════════════════════════════════════
                ages_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "viewerPercentage",
                    "dimensions": "ageGroup",
                    "sort": "-viewerPercentage"
                })
                ages_data = ages_res.json()
                age_groups = []
                for row in ages_data.get("rows", []):
                    age_label = row[0].replace("age", "")
                    if len(age_label) == 4:
                        age_label = f"{age_label[:2]}-{age_label[2:]}"
                    age_groups.append({"age": age_label, "pct": round(float(row[1]), 1)})
                result["age_groups"] = age_groups[:5]
                
                # ══════════════════════════════════════════════
                # 5. FUENTES DE TRÁFICO
                # ══════════════════════════════════════════════
                traffic_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "views",
                    "dimensions": "insightTrafficSourceType",
                    "sort": "-views",
                    "maxResults": "8"
                })
                traffic_data = traffic_res.json()
                traffic_sources = []
                for row in traffic_data.get("rows", []):
                    traffic_sources.append({"source": row[0], "views": int(row[1])})
                result["traffic_sources"] = traffic_sources
                
                # ══════════════════════════════════════════════
                # 6. DISPOSITIVOS
                # ══════════════════════════════════════════════
                device_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "views",
                    "dimensions": "deviceType",
                    "sort": "-views"
                })
                device_data = device_res.json()
                devices = []
                for row in device_data.get("rows", []):
                    devices.append({"device": row[0], "views": int(row[1])})
                result["devices"] = devices
                
                # ══════════════════════════════════════════════
                # 7. TOP 5 VIDEOS POR SUBS GANADOS
                # ══════════════════════════════════════════════
                top_vids_res = client.get(analytics_url, headers=headers, params={
                    "ids": "channel==MINE",
                    "startDate": start_date,
                    "endDate": end_date,
                    "metrics": "subscribersGained,views,estimatedMinutesWatched",
                    "dimensions": "video",
                    "sort": "-subscribersGained",
                    "maxResults": "5"
                })
                top_vids_data = top_vids_res.json()
                top_videos = []
                video_ids_to_resolve = []
                for row in top_vids_data.get("rows", []):
                    video_ids_to_resolve.append(row[0])
                    top_videos.append({
                        "video_id": row[0],
                        "title": row[0],  # placeholder, resolved below
                        "subs_gained": int(row[1]),
                        "views": int(row[2]),
                        "watch_hours": round(float(row[3]) / 60, 1)
                    })
                
                # Resolve video titles via YouTube Data API
                if video_ids_to_resolve:
                    ids_str = ",".join(video_ids_to_resolve)
                    titles_res = client.get(f"{yt_data_url}/videos", headers=headers, params={
                        "part": "snippet",
                        "id": ids_str
                    })
                    titles_data = titles_res.json()
                    title_map = {}
                    for item in titles_data.get("items", []):
                        title_map[item["id"]] = item["snippet"]["title"]
                    for v in top_videos:
                        v["title"] = title_map.get(v["video_id"], v["video_id"])
                
                result["top_videos_by_subs"] = top_videos
                
                # ══════════════════════════════════════════════
                # 8. CONTEO: Videos, Shorts, Lives
                # ══════════════════════════════════════════════
                try:
                    # Get channel's own ID
                    my_channel_res = client.get(f"{yt_data_url}/channels", headers=headers, params={
                        "part": "contentDetails,statistics",
                        "mine": "true"
                    })
                    my_channel_data = my_channel_res.json()
                    
                    if my_channel_data.get("items"):
                        ch = my_channel_data["items"][0]
                        uploads_playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
                        total_video_count = int(ch["statistics"].get("videoCount", 0))
                        result["total_video_count"] = total_video_count
                        
                        # Sample recent 50 videos to estimate shorts/lives/regular
                        playlist_res = client.get(f"{yt_data_url}/playlistItems", headers=headers, params={
                            "part": "contentDetails",
                            "playlistId": uploads_playlist,
                            "maxResults": "50"
                        })
                        playlist_data = playlist_res.json()
                        recent_ids = [it["contentDetails"]["videoId"] for it in playlist_data.get("items", [])]
                        
                        if recent_ids:
                            details_res = client.get(f"{yt_data_url}/videos", headers=headers, params={
                                "part": "contentDetails,snippet,liveStreamingDetails,statistics",
                                "id": ",".join(recent_ids)
                            })
                            details_data = details_res.json()
                            
                            shorts_count = 0
                            live_count = 0
                            regular_count = 0
                            import re as _re
                            def _iso_sec(d):
                                m = _re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
                                if not m:
                                    return 0
                                dd, hh, mm, ss = (int(x or 0) for x in m.groups())
                                return dd * 86400 + hh * 3600 + mm * 60 + ss
                            order = {vid_id: i for i, vid_id in enumerate(recent_ids)}
                            recent_list = []
                            for vid in details_data.get("items", []):
                                secs = _iso_sec(vid["contentDetails"].get("duration", ""))
                                has_live = "liveStreamingDetails" in vid
                                # v1.1.0: desde oct 2024 los Shorts pueden durar hasta 3 minutos
                                is_short = 0 < secs <= 180
                                if has_live:
                                    live_count += 1
                                    kind = "live"
                                elif is_short:
                                    shorts_count += 1
                                    kind = "short"
                                else:
                                    regular_count += 1
                                    kind = "video"
                                vs = vid.get("statistics", {})
                                th = vid["snippet"].get("thumbnails", {})
                                recent_list.append({
                                    "id": vid["id"], "title": vid["snippet"].get("title", ""),
                                    "published": vid["snippet"].get("publishedAt", ""), "kind": kind, "seconds": secs,
                                    "thumb": (th.get("medium") or th.get("default") or {}).get("url", ""),
                                    "views": int(vs.get("viewCount", 0) or 0), "likes": int(vs.get("likeCount", 0) or 0),
                                    "comments": int(vs.get("commentCount", 0) or 0),
                                })
                            recent_list.sort(key=lambda v: order.get(v["id"], 999))
                            result["recent_videos"] = recent_list[:8]
                            
                            result["recent_50_shorts"] = shorts_count
                            result["recent_50_lives"] = live_count
                            result["recent_50_regular"] = regular_count
                except Exception:
                    pass
                
                print(json.dumps({"analytics": result}))
                
            except Exception as e:
                _msg = _netfix.friendly_network_error(e) if _netfix else str(e)
                print(json.dumps({"error": _msg, "auth_required": "expired" in str(e).lower() or "invalid_grant" in str(e).lower()}))
                
        else:
            print(json.dumps({"error": f"Proveedor desconocido: {provider}"}))

except Exception as e:
    print(json.dumps({"error": str(e)}))

