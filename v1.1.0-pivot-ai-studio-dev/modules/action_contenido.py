# modules/action_contenido.py — Generador de contenido para redes sociales (SEO optimizado)
import os
import time
import sys
import json
import asyncio
import subprocess
from modules.config import gemini_client, FFMPEG_PATH, BASE_DIR
from modules import llm  # v1.1.0: multi IA
from modules.utils import extract_json, read_text_file

CONTENT_STATE_FILE = os.path.join(BASE_DIR, "content_state.json")

async def start_content_flow(ruta, info, use_text=False):
    """Paso 1: Transcribe (por texto o audio) y pregunta para qué red social."""
    seq_name = info.get('name', 'Video')
    
    if not llm.ready():
        print("❌ Error: API Key de Gemini no configurada.")
        sys.exit(1)
    
    if use_text:
        # ── FLUJO POR TEXTO ──
        print(f"\n🤖 Respuesta de Pivot AI:\n📝 Preparando generación de contenido para '{seq_name}'.\n⏳ Por favor, selecciona el archivo (.txt, .csv o .srt) con la transcripción...")
        
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        
        file_path = filedialog.askopenfilename(
            title="Selecciona la transcripción",
            filetypes=[("Archivos de Texto", "*.txt *.csv *.srt"), ("Todos los archivos", "*.*")]
        )
        if not file_path:
            print("❌ Operación cancelada.")
            sys.exit(0)
        
        print(f"✅ Archivo seleccionado: {os.path.basename(file_path)}")
        try:
            content_text = read_text_file(file_path)  # v1.1.0: UTF-8/UTF-16/cp1252
        except Exception as e:
            print(f"❌ Error al leer el archivo: {e}")
            sys.exit(1)
        
        print("🧠 Analizando contenido con Gemini 2.5 Flash...")
        
        transcript_prompt = f"""
        Analiza el siguiente texto que es la transcripción de un video llamado "{seq_name}".
        
        Retorna ÚNICAMENTE un JSON estricto con este formato:
        {{
            "full_text": "El texto completo aquí.",
            "sections": [
                {{"time": "0:00", "time_seconds": 0, "topic": "Breve título del tema"}},
                {{"time": "1:36", "time_seconds": 96, "topic": "Otro punto importante"}}
            ],
            "main_topic": "El tema principal del video en una frase corta",
            "key_points": ["punto clave 1", "punto clave 2", "punto clave 3"],
            "language": "es"
        }}
        
        Reglas:
        - Las secciones solo deben incluir los puntos MÁS IMPORTANTES.
        - Incluye entre 5 y 15 secciones.
        - El main_topic debe resumir de qué trata todo el video.
        - Los key_points son los 3-5 temas principales.
        - Detecta el idioma del texto.
        - Si el texto tiene marcas de tiempo, úsalas. Si no, estima posiciones relativas.
        
        No incluyas markdown, solo el JSON raw.
        
        === TEXTO ===
        {content_text[:90000]}
        """
        
        try:
            from google.genai import types
            response = await llm.generate(model_hint='gemini-2.5-flash',
                contents=[transcript_prompt],
                config=types.GenerateContentConfig(response_mime_type='application/json')
            )
            
            json_text = response.text.replace("```json", "").replace("```", "").strip()
            transcript_data = extract_json(json_text)
        except Exception as e:
            print(f"❌ Error con Gemini: {e}")
            sys.exit(1)
    
    else:
        # ── FLUJO POR AUDIO ──
        print(f"\n🤖 Respuesta de Pivot AI:\n📝 Preparando generación de contenido para '{seq_name}'.\n⏳ 1. Extrayendo audio con FFmpeg...")
        
        audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_content.mp3")
        
        if os.path.exists(audio_out):
            try: os.remove(audio_out)
            except: pass
        
        cmd = [FFMPEG_PATH, "-i", ruta, "-vn", "-acodec", "libmp3lame", "-b:a", "128k", "-y", audio_out]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except Exception as e:
            print(f"❌ Error al extraer audio: {e}")
            sys.exit(1)
        
        print("⏳ 2. Subiendo audio a Gemini 2.5 Pro...")
        
        try:
            audio_file = await llm.upload_media(audio_out)
            
            print("⏳ 2.5. Esperando procesamiento del audio...")
            _gemini_wait_start = time.time()  # v1.1.0: límite de espera
            while audio_file.state.name == "PROCESSING":
                if time.time() - _gemini_wait_start > 600:
                    raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
                await asyncio.sleep(3)
                audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file
            
            if audio_file.state.name == "FAILED":
                print("❌ Error: Gemini falló al procesar el audio.")
                sys.exit(1)
            
            print("🧠 3. Transcribiendo audio con timestamps...")
            
            transcript_prompt = """
            Transcribe este audio completo con la mayor precisión posible.
            Para cada sección temática del audio, incluye el timestamp en formato MM:SS.
            
            Retorna ÚNICAMENTE un JSON estricto con este formato:
            {
                "full_text": "Transcripción completa del audio aquí, todo el texto corrido sin timestamps.",
                "sections": [
                    {"time": "0:00", "time_seconds": 0, "topic": "Breve título del tema que se habla aquí"},
                    {"time": "1:36", "time_seconds": 96, "topic": "Otro punto importante"},
                    {"time": "3:54", "time_seconds": 234, "topic": "Siguiente tema relevante"}
                ],
                "main_topic": "El tema principal del video en una frase corta",
                "key_points": ["punto clave 1", "punto clave 2", "punto clave 3"],
                "language": "es"
            }
            
            Reglas:
            - Las secciones solo deben incluir los puntos MÁS IMPORTANTES, no cada minuto.
            - Incluye entre 5 y 15 secciones dependiendo de la duración del video.
            - El full_text debe ser la transcripción completa, fiel al audio.
            - El main_topic debe resumir de qué trata todo el video.
            - Los key_points son los 3-5 temas principales.
            - Detecta el idioma del audio.
            
            No incluyas markdown, solo el JSON raw.
            """
            
            from google.genai import types
            response = await llm.generate(model_hint='gemini-2.5-pro',
                contents=[audio_file, transcript_prompt],
                config=types.GenerateContentConfig(response_mime_type='application/json')
            )
            
            json_text = response.text.replace("```json", "").replace("```", "").strip()
            transcript_data = extract_json(json_text)
            
        except Exception as e:
            print(f"❌ Error con Gemini: {e}")
            sys.exit(1)
        finally:
            try: os.remove(audio_out)
            except: pass
    
    # ── Guardar estado y preguntar red social ──
    state = {
        "waiting_for_network": True,
        "video_name": seq_name,
        "transcript": transcript_data
    }
    with open(CONTENT_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    
    num_sections = len(transcript_data.get("sections", []))
    main_topic = transcript_data.get("main_topic", "")
    
    # Verificar si hay redes pre-seleccionadas desde el chat
    network_preselect_file = os.path.join(BASE_DIR, "content_network_preselect.json")
    if os.path.exists(network_preselect_file):
        try:
            with open(network_preselect_file, "r") as f:
                preselect = json.load(f)
            os.remove(network_preselect_file)
            networks = preselect.get("networks", [])
            if networks:
                print(f"✅ ¡Transcripción completada! ({num_sections} secciones detectadas)\n📌 Tema principal: {main_topic}\n🧠 Generando contenido SEO optimizado para: {', '.join(networks)}...")
                # Llamar directamente con las redes pre-seleccionadas
                await handle_content_response(", ".join(networks))
                return
        except:
            pass
    
    msg = f"""✅ ¡Transcripción completada! ({num_sections} secciones detectadas)
📌 Tema principal: {main_topic}

🎯 ¿Para qué red social quieres generar el contenido?

Escribe una de las siguientes opciones:
   📺 **YouTube** → Título SEO + Descripción + Línea de tiempo + Hashtags
   📘 **Facebook** → Título + Descripción + Hashtags (sin línea de tiempo)
   📸 **Instagram** → Descripción optimizada + Hashtags
   🎵 **TikTok** → Descripción corta + Hashtags virales
   🐦 **Twitter/X** → Tweet optimizado (≤280 chars) + Hashtags
   🔗 **LinkedIn** → Post profesional + Hashtags
   📌 **Todas** → Genera contenido para TODAS las redes sociales

💡 También puedes combinar: \"YouTube, Instagram, TikTok\""""
    print(msg)


async def handle_content_response(prompt):
    """Paso 2: Lee la transcripción guardada y genera contenido según la red social indicada."""
    
    # Cancelar
    if "cancelar" in prompt.lower():
        try: os.remove(CONTENT_STATE_FILE)
        except: pass
        return
    
    # Leer estado
    try:
        with open(CONTENT_STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
    except:
        print("❌ Error: No se encontró la transcripción. Presiona 'Contenido' de nuevo.")
        return
    
    transcript_data = state.get("transcript", {})
    video_name = state.get("video_name", "video")
    full_text = transcript_data.get("full_text", "")
    sections = transcript_data.get("sections", [])
    main_topic = transcript_data.get("main_topic", "")
    key_points = transcript_data.get("key_points", [])
    language = transcript_data.get("language", "es")
    
    # Parsear redes sociales del input
    input_lower = prompt.lower().strip()
    networks = []
    
    network_map = {
        "youtube": "YouTube",
        "facebook": "Facebook", 
        "instagram": "Instagram",
        "tiktok": "TikTok",
        "twitter": "Twitter/X",
        "x": "Twitter/X",
        "linkedin": "LinkedIn",
        "todas": "ALL"
    }
    import re
    for key, name in network_map.items():
        if re.search(rf'\b{key}\b', input_lower):
            if name == "ALL":
                networks = ["YouTube", "Facebook", "Instagram", "TikTok", "Twitter/X", "LinkedIn"]
                break
            if name not in networks:
                networks.append(name)
    
    if not networks:
        print("⚠️ No reconocí la red social. Escribe: YouTube, Facebook, Instagram, TikTok, Twitter, LinkedIn o Todas.")
        return  # No eliminamos el state para que pueda reintentar
    
    if not llm.ready():
        print("❌ Error: API Key de Gemini no configurada.")
        return
    
    print(f"🧠 Generando contenido SEO optimizado para: {', '.join(networks)}...")
    
    # Construir la timeline para el prompt
    timeline_text = "\n".join([f"{s['time']} {s['topic']}" for s in sections])
    key_points_text = "\n".join([f"- {p}" for p in key_points])
    
    networks_str = ", ".join(networks)
    
    content_prompt = f"""
    Eres un experto SEO y especialista en marketing de contenido para redes sociales.
    Tienes la transcripción completa de un video llamado "{video_name}".
    
    TEMA PRINCIPAL: {main_topic}
    
    PUNTOS CLAVE:
    {key_points_text}
    
    LÍNEA DE TIEMPO:
    {timeline_text}
    
    TRANSCRIPCIÓN COMPLETA:
    {full_text[:8000]}
    
    Tu tarea es generar contenido optimizado para las siguientes redes sociales: {networks_str}
    
    REGLAS ESTRICTAS DE FORMATO:
    Retorna ÚNICAMENTE un objeto JSON. NO uses bloques de código (```json). NO escribas texto fuera del JSON.
    El JSON debe tener la siguiente estructura exacta:
    {{
        "networks": [
            {{
                "platform": "Nombre de la Red (ej. YouTube, TikTok)",
                "sections": [
                    {{"title": "NOMBRE DE LA SECCIÓN EN MAYÚSCULAS", "content": "Contenido generado para esta sección..."}}
                ]
            }}
        ]
    }}

    SECCIONES REQUERIDAS POR RED SOCIAL:
    
    {"== YOUTUBE ==" if "YouTube" in networks else ""}
    {"- TÍTULO SEO: MÁXIMO 100 caracteres. Debe ser clickbait pero honesto." if "YouTube" in networks else ""}
    {"- TEXTO PARA MINIATURA (COVER TEXT): Texto súper corto (2-5 palabras) diseñado para la portada del video. Muy llamativo, sin generar la imagen, solo la idea del texto." if "YouTube" in networks else ""}
    {"- DESCRIPCIÓN: Párrafo enganchador sobre el contenido del video." if "YouTube" in networks else ""}
    {"- LÍNEA DE TIEMPO: Formato M:SS Título." if "YouTube" in networks else ""}
    {"- HASHTAGS: 5-8 hashtags." if "YouTube" in networks else ""}
    
    {"== FACEBOOK ==" if "Facebook" in networks else ""}
    {"- TÍTULO: Corto y llamativo (máx 80 caracteres)" if "Facebook" in networks else ""}
    {"- TEXTO PARA IMAGEN/PORTADA: Texto muy corto y llamativo para acompañar visualmente." if "Facebook" in networks else ""}
    {"- DESCRIPCIÓN: Párrafo enganchador + emojis. Máx 500 caracteres." if "Facebook" in networks else ""}
    {"- HASHTAGS: 3-5 relevantes" if "Facebook" in networks else ""}
    
    {"== INSTAGRAM ==" if "Instagram" in networks else ""}
    {"- TEXTO EN PANTALLA (HOOK): Gancho inicial para el reel o carrusel." if "Instagram" in networks else ""}
    {"- TEXTO PARA PORTADA: Título grande para la primera imagen o cover del reel." if "Instagram" in networks else ""}
    {"- DESCRIPCIÓN: Texto cautivador con emojis, máximo 2200 caracteres. Incluir call-to-action." if "Instagram" in networks else ""}
    {"- HASHTAGS: 20-30 hashtags mixtos" if "Instagram" in networks else ""}
    
    {"== TIKTOK ==" if "TikTok" in networks else ""}
    {"- HOOK / ON-SCREEN CAPTIONS: El texto inicial que aparece en pantalla." if "TikTok" in networks else ""}
    {"- COVER TEXT: Texto gigante para la portada en el perfil." if "TikTok" in networks else ""}
    {"- CAPTION: MÁXIMO 300 caracteres. Directa, con gancho y emojis." if "TikTok" in networks else ""}
    {"- HASHTAGS / SEARCHABLE TERMS: 5-8 hashtags virales relevantes" if "TikTok" in networks else ""}
    
    {"== TWITTER/X ==" if "Twitter/X" in networks else ""}
    {"- TWEET: MÁXIMO 280 caracteres. Generar engagement." if "Twitter/X" in networks else ""}
    {"- TEXTO DE APOYO VISUAL: Idea de texto si se adjunta una imagen." if "Twitter/X" in networks else ""}
    {"- HASHTAGS: Incluidos al final" if "Twitter/X" in networks else ""}
    
    {"== LINKEDIN ==" if "LinkedIn" in networks else ""}
    {"- HOOK PROFESIONAL: Primera línea llamativa." if "LinkedIn" in networks else ""}
    {"- TEXTO PARA DOCUMENTO/IMAGEN: Título para slide o imagen de apoyo." if "LinkedIn" in networks else ""}
    {"- POST: Tono profesional, 1-3 párrafos. Incluir insights del video." if "LinkedIn" in networks else ""}
    {"- HASHTAGS: 3-5 profesionales" if "LinkedIn" in networks else ""}
    
    IDIOMA DE RESPUESTA: {"Español" if language == "es" else "English" if language == "en" else language}
    """
    
    try:
        response = await llm.generate(model_hint='gemini-2.5-pro',
            contents=content_prompt
        )
        
        result_text = response.text.replace("```json", "").replace("```", "").strip()
        
        print("[CONTENT_CARDS]")
        print(result_text)
        
    except Exception as e:
        print(f"❌ Error con Gemini: {e}")
    
    # Limpiar estado
    try: os.remove(CONTENT_STATE_FILE)
    except: pass

