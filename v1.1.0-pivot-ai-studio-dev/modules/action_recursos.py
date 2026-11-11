# modules/action_recursos.py — Generador de Recursos con IA (Imágenes, Audio, Video) e importación automática
import os
import sys
import json
import time
import httpx
import asyncio
from modules.config import gemini_client, BASE_DIR, gemini_key, eleven_key
from modules.bridge import jsx_eval

# Carpeta destino de descargas
DOCUMENTS_DIR = os.path.expanduser("~/Documents")
DOWNLOADS_DIR = os.path.join(DOCUMENTS_DIR, "Descargas_AI_Studio")

async def start_recursos_flow(state_file):
    """Inicia el flujo para preguntar qué recurso generar."""
    with open(state_file, "w", encoding="utf-8") as f:
        json.dump({"step": 1}, f)
        
    print("🎨 **Generador de Recursos con IA**\n")
    print("Por favor, escribe el número del tipo de recurso que deseas crear:")
    print("📝 Escribe **'1'** o **'imagen'** → Imagen (Generada con Imagen 3 de Google)")
    print("📝 Escribe **'2'** o **'video'** → Video (Generado con Veo de Google - Próximamente)")
    print("📝 Escribe **'3'** o **'audio'** → Audio/Voz (Generada con ElevenLabs)\n")
    print("❌ Escribe **'cancelar'** para abortar.")

async def handle_recursos_state(prompt, state_file):
    """Maneja los estados interactivos del generador de recursos."""
    prompt_clean = prompt.strip().lower()
    
    if "cancelar" in prompt_clean or "cancel" in prompt_clean:
        try: os.remove(state_file)
        except: pass
        return

    try:
        with open(state_file, "r", encoding="utf-8") as f:
            state = json.load(f)
    except:
        state = {"step": 1}

    step = state.get("step", 1)

    # ═══════════════════════════════════════════════════════════
    # PASO 1: Selección de Tipo (Imagen, Video, Audio)
    # ═══════════════════════════════════════════════════════════
    if step == 1:
        selected_type = None
        if prompt_clean in ["1", "imagen", "image"]:
            selected_type = "image"
        elif prompt_clean in ["2", "video"]:
            selected_type = "video"
        elif prompt_clean in ["3", "audio", "voz", "sound", "music"]:
            selected_type = "audio"
            
        if not selected_type:
            print("⚠️ Tipo de recurso no válido. Por favor, escribe **'1'** para Imagen, **'2'** para Video o **'3'** para Audio.")
            return
            
        state["step"] = 2
        state["type"] = selected_type
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(state, f)
            
        if selected_type == "image":
            print("📐 **Dimensiones de la Imagen**\n")
            print("Por favor, escribe las dimensiones de la imagen que deseas:")
            print("• **1920x1080** (Horizontal 16:9)")
            print("• **1080x1920** (Vertical 9:16)")
            print("• **1080x1080** (Cuadrado 1:1)")
        elif selected_type == "video":
            print("📐 **Dimensiones del Video**\n")
            print("Por favor, escribe las dimensiones del video que deseas (ej: **1920x1080** o **1080x1920**):")
        elif selected_type == "audio":
            print("🎙️ **Texto a Voz (ElevenLabs)**\n")
            print("Por favor, escribe la duración estimada en segundos o simplemente presiona Enter para continuar al prompt:")

    # ═══════════════════════════════════════════════════════════
    # PASO 2: Dimensiones o Duración
    # ═══════════════════════════════════════════════════════════
    elif step == 2:
        resource_type = state.get("type")
        
        if resource_type in ["image", "video"]:
            state["dimensions"] = prompt.strip()
        else:
            state["duration"] = prompt.strip()
            
        state["step"] = 3
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(state, f)
            
        print("✍️ **Descripción detallada (Prompt)**\n")
        if resource_type == "image":
            print("Describe la imagen que deseas crear con el mayor detalle posible.")
            print("Ejemplo: *'Persona con un perro caminando por una ciudad muy concurrida, en la noche, estilo cinematográfico y fotorrealista'*")
        elif resource_type == "video":
            print("Describe la escena en movimiento que quieres que la IA genere.")
        else:
            print("Escribe el texto exacto que quieres que ElevenLabs narre con voz profesional (Rachel):")

    # ═══════════════════════════════════════════════════════════
    # PASO 3: Ejecución de la Generación e Importación
    # ═══════════════════════════════════════════════════════════
    elif step == 3:
        resource_type = state.get("type")
        dimensions = state.get("dimensions", "1080x1080")
        duration = state.get("duration", "30")
        
        # Eliminar el archivo de estado inmediatamente para prevenir bucles
        try: os.remove(state_file)
        except: pass
        
        print("⏳ Generando el recurso con Inteligencia Artificial... Por favor, espera.")
        
        # Asegurar que exista la carpeta de descargas
        if not os.path.exists(DOWNLOADS_DIR):
            try: os.makedirs(DOWNLOADS_DIR)
            except: pass

        timestamp = int(time.time())

        # ─── GENERACIÓN DE IMAGEN (IMAGEN 3) ───
        if resource_type == "image":
            if not gemini_client:
                print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
                return
                
            # Determinar aspect_ratio
            aspect_ratio = "1:1"
            dim_clean = dimensions.replace(" ", "").lower()
            if "16:9" in dim_clean or "1920x1080" in dim_clean:
                aspect_ratio = "16:9"
            elif "9:16" in dim_clean or "1080x1920" in dim_clean:
                aspect_ratio = "9:16"
            elif "4:3" in dim_clean:
                aspect_ratio = "4:3"
            elif "3:4" in dim_clean:
                aspect_ratio = "3:4"

            try:
                from google.genai import types
                img_bytes = None
                for model_name in ['gemini-2.5-flash-image', 'gemini-3-pro-image-preview', 'imagen-4.0-generate-001', 'imagen-3.0-generate-002']:
                    try:
                        if 'imagen' in model_name:
                            response = await gemini_client.aio.models.generate_images(
                                model=model_name,
                                prompt=prompt,
                                config=types.GenerateImagesConfig(
                                    number_of_images=1,
                                    output_mime_type="image/jpeg",
                                    aspect_ratio=aspect_ratio
                                )
                            )
                            if response.generated_images:
                                img_bytes = response.generated_images[0].image.image_bytes
                                break
                        else:
                            response = await gemini_client.aio.models.generate_content(
                                model=model_name,
                                contents=f"Generate an image: {prompt}. Aspect ratio {aspect_ratio}.",
                                config=types.GenerateContentConfig(
                                    response_modalities=['IMAGE', 'TEXT']
                                )
                            )
                            if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
                                for part in response.candidates[0].content.parts:
                                    if part.inline_data and part.inline_data.data:
                                        img_bytes = part.inline_data.data
                                        break
                            if img_bytes:
                                break
                    except Exception:
                        continue
                
                if not img_bytes:
                    print("❌ Error: Gemini no devolvió ninguna imagen generada.")
                    return

                output_file = os.path.join(DOWNLOADS_DIR, f"recurso_IA_{timestamp}.png")
                with open(output_file, "wb") as f:
                    f.write(img_bytes)
                    
                print(f"✅ ¡Imagen generada con éxito! Guardada en: `{output_file}`")
                print("📥 Importando a Premiere Pro en la carpeta 'recursos IA'...")
                
                # Importar
                safe_path = output_file.replace("\\", "\\\\").replace("'", "\\'")
                res = await jsx_eval(f"importResourceFile('{safe_path}')")
                print(f"🎉 {res}")
                
            except Exception as e:
                print(f"❌ Error al generar imagen: {e}")

        # ─── GENERACIÓN DE VIDEO (VEO DE GOOGLE) ───
        elif resource_type == "video":
            if not gemini_client:
                print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
                return
                
            # Determinar aspect_ratio
            aspect_ratio = "16:9"
            dim_clean = dimensions.replace(" ", "").lower()
            if "9:16" in dim_clean or "1080x1920" in dim_clean:
                aspect_ratio = "9:16"
            elif "1:1" in dim_clean or "1080x1080" in dim_clean:
                aspect_ratio = "1:1"

            try:
                from google.genai import types
                print("🎬 Enviando solicitud de video a Google Veo...")
                # v1.1.0: Veo 3 solo acepta 16:9 o 9:16 y clips de 8 s
                if aspect_ratio not in ("16:9", "9:16"):
                    aspect_ratio = "16:9"
                operation = await gemini_client.aio.models.generate_videos(
                    model='veo-3.0-fast-generate-001',
                    prompt=prompt,
                    config=types.GenerateVideosConfig(
                        aspect_ratio=aspect_ratio,
                        duration_seconds=8
                    )
                )
                
                print("⏳ Procesando video en los servidores de Google... Esto puede tardar entre 1 y 2 minutos.")
                _veo_deadline = time.time() + 600  # v1.1.0: máximo 10 minutos
                while not operation.done:
                    if time.time() > _veo_deadline:
                        raise TimeoutError("Veo tardó más de 10 minutos en generar el video")
                    await asyncio.sleep(10)
                    operation = await gemini_client.aio.operations.get(operation)
                    print("⏳ Aún procesando... Por favor, espera.")
                
                if operation.response and operation.response.generated_videos:
                    video = operation.response.generated_videos[0]
                    output_file = os.path.join(DOWNLOADS_DIR, f"recurso_IA_{timestamp}.mp4")
                    
                    print("📥 Descargando archivo de video generado...")
                    video_bytes = await gemini_client.aio.files.download(file=video.video)
                    with open(output_file, "wb") as f:
                        f.write(video_bytes)
                    
                    print(f"✅ ¡Video generado con éxito! Guardado en: `{output_file}`")
                    print("📥 Importando a Premiere Pro en la carpeta 'recursos IA'...")
                    
                    # Importar
                    safe_path = output_file.replace("\\", "\\\\").replace("'", "\\'")
                    res = await jsx_eval(f"importResourceFile('{safe_path}')")
                    print(f"🎉 {res}")
                else:
                    print("❌ Error: El procesamiento de Veo no devolvió ningún video.")
            except Exception as e:
                print(f"❌ Error al generar video con Veo: {e}")

        # ─── GENERACIÓN DE AUDIO (ELEVENLABS) ───
        elif resource_type == "audio":
            if not eleven_key or eleven_key == "tu_api_key_aqui":
                print("❌ Error: No se ha configurado la API Key de ElevenLabs. Por favor, añádela en Ajustes.")
                return

            print("🗣️ Conectando con ElevenLabs para sintetizar la narración...")
            try:
                url = "https://api.elevenlabs.io/v1/text-to-speech/21m00Tcm4TlvDq8ikWAM" # Rachel
                headers = {
                    "xi-api-key": eleven_key,
                    "Content-Type": "application/json"
                }
                # Asegurar payload correcto
                payload = {
                    "text": prompt,
                    "model_id": "eleven_multilingual_v2",
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.75
                    }
                }
                
                async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                    res = await client.post(url, json=payload, headers=headers)
                    if res.status_code != 200:
                        print(f"❌ Error de ElevenLabs (Código {res.status_code}): {res.text}")
                        return
                        
                    output_file = os.path.join(DOWNLOADS_DIR, f"audio_IA_{timestamp}.mp3")
                    with open(output_file, "wb") as f:
                        f.write(res.content)
                        
                print(f"✅ ¡Audio narrado con éxito! Guardado en: `{output_file}`")
                print("📥 Importando a Premiere Pro en la carpeta 'recursos IA'...")
                
                # Importar
                safe_path = output_file.replace("\\", "\\\\").replace("'", "\\'")
                res = await jsx_eval(f"importResourceFile('{safe_path}')")
                print(f"🎉 {res}")
                
            except Exception as e:
                print(f"❌ Error al generar audio: {e}")

