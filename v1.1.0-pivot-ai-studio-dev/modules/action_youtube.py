# modules/action_youtube.py — Estrategia YouTube y generación de ideas
import os
import sys
import json
import httpx
from modules.config import gemini_client, openai_client
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json

async def handle_youtube_strategy(prompt, info, selected_model):
    """Analiza un canal de YouTube y genera estrategia con IA."""
    parts = prompt.split(" ")
    if len(parts) < 4:
        print("❌ Error: Faltan la API Key o el Channel ID de YouTube.")
        sys.exit(1)
    
    yt_api_key = parts[2]
    yt_channel_id = parts[3]
    
    print("📊 Conectando con YouTube Data API v3...")
    
    try:
        # 1. Obtener el uploads playlist ID del canal
        channel_url = f"https://www.googleapis.com/youtube/v3/channels?part=contentDetails,statistics,snippet&id={yt_channel_id}&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            ch_res = await yt_client.get(channel_url)
            ch_data = ch_res.json()
        
        if "items" not in ch_data or len(ch_data["items"]) == 0:
            print(f"❌ No se encontró el canal con ID: {yt_channel_id}")
            print(f"Respuesta de la API: {ch_data}")
            sys.exit(1)
        
        channel = ch_data["items"][0]
        channel_name = channel["snippet"]["title"]
        total_subs = channel["statistics"].get("subscriberCount", "N/A")
        total_views = channel["statistics"].get("viewCount", "N/A")
        uploads_playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
        
        print(f"✅ Canal encontrado: {channel_name} ({total_subs} subs, {total_views} vistas totales)")
        
        # 2. Obtener los últimos 50 videos del canal
        videos_url = f"https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&playlistId={uploads_playlist}&maxResults=50&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            vids_res = await yt_client.get(videos_url)
            vids_data = vids_res.json()
        
        video_ids = [item["contentDetails"]["videoId"] for item in vids_data.get("items", [])]
        
        if not video_ids:
            print("⚠️ No se encontraron videos en el canal.")
            sys.exit(0)
        
        # 3. Obtener estadísticas detalladas de cada video
        ids_str = ",".join(video_ids)
        stats_url = f"https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics,contentDetails&id={ids_str}&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            stats_res = await yt_client.get(stats_url)
            stats_data = stats_res.json()
        
        # 4. Ordenar por vistas (descendente) y construir resumen
        videos_info = []
        for v in stats_data.get("items", []):
            title = v["snippet"]["title"]
            views = int(v["statistics"].get("viewCount", 0))
            likes = int(v["statistics"].get("likeCount", 0))
            comments = int(v["statistics"].get("commentCount", 0))
            duration = v["contentDetails"]["duration"]
            videos_info.append({
                "title": title, "views": views,
                "likes": likes, "comments": comments,
                "duration": duration
            })
        
        videos_info.sort(key=lambda x: x["views"], reverse=True)
        
        # 5. Formatear los Top 10 para mostrárselos al usuario
        print(f"\n📈 Top 10 Videos de '{channel_name}' por vistas:\n")
        for i, v in enumerate(videos_info[:10], 1):
            print(f"  {i}. {v['title']}")
            print(f"     👁️ {v['views']:,} vistas | 👍 {v['likes']:,} likes | 💬 {v['comments']:,} comentarios | ⏱️ {v['duration']}")
        
        # 6. Enviar los datos a Gemini para análisis estratégico y generar marcadores
        top_20_summary = "\n".join([
            f"- \"{v['title']}\" -> {v['views']:,} vistas, {v['likes']:,} likes, duracion: {v['duration']}"
            for v in videos_info[:20]
        ])
        
        # Calculate rough duration for context
        try:
            dur = float(info.get("duration", 0))
            dur_mins = int(dur // 60)
            dur_secs = int(dur % 60)
        except:
            dur = 300
            dur_mins = 5
            dur_secs = 0
            
        strategy_prompt = f"""
        Eres un estratega experto de YouTube Analytics y retención de audiencia.
        El canal "{channel_name}" tiene {total_subs} subs y {total_views} vistas.
        Aquí están sus 20 videos más exitosos con sus métricas exactas:
        {top_20_summary}
        
        El editor está trabajando en un nuevo video llamado "{info['name']}". Su duración es de {dur_mins} minutos y {dur_secs} segundos ({dur} segundos totales).
        
        Tu objetivo es crear una estructura de retención EXACTA en la línea de tiempo usando estadísticas inferidas de los mejores videos. 
        NO des consejos generales. Crea marcadores en minutos específicos (calculados proporcionalmente a los {dur} segundos de este video) y explica EL POR QUÉ usando las estadísticas de los videos exitosos.
        
        Por ejemplo, si el video dura 10 minutos, un marcador en el minuto 4 podría decir: "Llamado a la acción. En tus videos de duración similar como 'Video X', la atención suele caer a la mitad, un CTA aquí retiene audiencia."
        
        Retorna ÚNICAMENTE un JSON estricto con "marcadores" para la línea de tiempo:
        {{
            "markers": [
                {{
                    "time": 0.0,
                    "title": "(YT) Gancho (Patrón de Video X)",
                    "comments": "El video X tuvo {total_views} vistas gracias a un inicio rápido. Pon tu frase más impactante aquí.",
                    "color": 1
                }},
                {{
                    "time": {round(dur * 0.4, 1)},
                    "title": "(YT) Caída de Audiencia - CTA",
                    "comments": "Aproximadamente en este porcentaje de tiempo la audiencia cae un 40%. Inserta un gráfico dinámico o llamado a la acción.",
                    "color": 3
                }}
            ]
        }}
        
        Colores: 0=Verde, 1=Rojo, 2=Morado, 3=Naranja, 4=Amarillo, 5=Blanco, 6=Azul, 7=Cyan.
        Calcula los tiempos ('time' en segundos) distribuidos a lo largo del video actual. Genera de 4 a 8 marcadores altamente analíticos y específicos.
        """
        
        from google.genai import types
        response = await llm.generate(model_hint='gemini-2.5-pro',
            contents=strategy_prompt,
            config=types.GenerateContentConfig(response_mime_type='application/json')
        )
        
        parsed_json = extract_json(response.text)
        markers = parsed_json.get("markers", [])
        
        print(f"\n✅ ¡He generado {len(markers)} marcadores estratégicos basados en tus datos de YouTube!")
        for m in markers:
            print(f"   📌 {m.get('time', 0)}s: {m.get('title', '')}")
            
        print("🎬 Enviando marcadores a Premiere...")
        
        emit_jsx("addMarkers", json.dumps(parsed_json))
            
    except Exception as e:
        print(f"❌ Error conectando con YouTube: {str(e)}")


async def handle_youtube_ideas(prompt, selected_model):
    """Genera ideas de nicho basadas en los videos más exitosos del canal."""
    parts = prompt.split(" ")
    if len(parts) < 4:
        print("❌ Error: Faltan la API Key o el Channel ID de YouTube.")
        sys.exit(1)
    
    yt_api_key = parts[2]
    yt_channel_id = parts[3]
    
    print("💡 Generando ideas de nicho basadas en tu canal...")
    
    try:
        # Get uploads playlist
        ch_url = f"https://www.googleapis.com/youtube/v3/channels?part=snippet,contentDetails&id={yt_channel_id}&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            ch_res = await yt_client.get(ch_url)
            ch_data = ch_res.json()
        
        channel_name = ch_data["items"][0]["snippet"]["title"]
        uploads_playlist = ch_data["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        
        # Get 50 latest videos
        videos_url = f"https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&playlistId={uploads_playlist}&maxResults=50&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            vids_res = await yt_client.get(videos_url)
            vids_data = vids_res.json()
        
        video_ids = [item["contentDetails"]["videoId"] for item in vids_data.get("items", [])]
        
        if not video_ids:
            print("⚠️ No se encontraron videos en el canal.")
            sys.exit(0)
        
        # Get stats for videos
        ids_str = ",".join(video_ids)
        stats_url = f"https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics&id={ids_str}&key={yt_api_key}"
        async with httpx.AsyncClient(timeout=30.0) as yt_client:
            stats_res = await yt_client.get(stats_url)
            stats_data = stats_res.json()
        
        videos_info = []
        for item in stats_data.get("items", []):
            videos_info.append({
                "title": item["snippet"]["title"],
                "views": int(item["statistics"].get("viewCount", "0"))
            })
        
        videos_info.sort(key=lambda x: x["views"], reverse=True)
        top_10 = videos_info[:10]
        
        top_10_summary = "\n".join([f'- "{v["title"]}" ({v["views"]:,} vistas)' for v in top_10])
        
        ideas_prompt = f"""
        Eres un estratega de contenido de YouTube muy exitoso.
        Analiza los 10 videos más vistos del canal "{channel_name}":
        
        {top_10_summary}
        
        Basado EXCLUSIVAMENTE en este nicho y en lo que le funciona a esta audiencia, genera 5 ideas virales para nuevos videos.
        Para cada idea, proporciona:
        1. Título clickbait pero honesto.
        2. Concepto visual para la miniatura (Thumbnail).
        3. El "Hook" o gancho de los primeros 5 segundos.
        
        Responde en español, de forma directa y lista para ser ejecutada por el creador.
        """
        
        # v1.1.0: cualquier IA configurada (Gemini, Claude o ChatGPT)
        response = await llm.generate(model_hint="gemini-2.5-pro", contents=ideas_prompt, selected=selected_model)
        print(f"\n💡 Sugerencias de Nicho:\n{response.text}")
            
    except Exception as e:
        print(f"❌ Error conectando con YouTube: {str(e)}")


async def handle_youtube_simple(prompt):
    """Versión rápida de la estrategia YouTube (intercepción temprana sin secuencia activa)."""
    parts = prompt.split(" ")
    if len(parts) < 4:
        print("❌ Error: Faltan la API Key o el Channel ID de YouTube.")
        sys.exit(1)
    
    yt_api_key = parts[2]
    yt_channel_id = parts[3]
    
    print("📊 Conectando con YouTube Data API v3...")
    
    try:
        url_channel = f"https://www.googleapis.com/youtube/v3/channels?part=contentDetails&id={yt_channel_id}&key={yt_api_key}"
        res_channel = httpx.get(url_channel).json()
        if "items" not in res_channel or len(res_channel["items"]) == 0:
            print("❌ Canal no encontrado.")
            sys.exit(1)
            
        uploads_playlist_id = res_channel["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        
        url_playlist = f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet&playlistId={uploads_playlist_id}&maxResults=10&key={yt_api_key}"
        res_playlist = httpx.get(url_playlist).json()
        
        print(f"✅ Analizando {len(res_playlist.get('items', []))} videos recientes...")
        print("🧠 Generando insights con IA...")
        
        videos_data = []
        for item in res_playlist.get("items", []):
            videos_data.append(item["snippet"]["title"])
            
        prompt_yt = f"Soy un creador de contenido. Aquí están mis últimos 10 videos: {json.dumps(videos_data)}. Analiza mi estrategia y dame 3 recomendaciones accionables en un párrafo corto."
        
        if llm.ready():
            response = await llm.generate(model_hint='gemini-2.5-flash',
                contents=[prompt_yt]
            )
            print(f"\n💡 Estrategia:\n{response.text}")
        else:
            print("⚠️ Configura una llave de IA (Gemini, Claude u OpenAI) en Ajustes para ver la estrategia.")
            
    except Exception as e:
        print(f"❌ Error con YouTube API: {e}")

