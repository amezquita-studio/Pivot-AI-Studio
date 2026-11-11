# modules/action_crear_reel.py — Creador autónomo de Reels 100% IA (flujo de 2 pasos)
# Genera: guión (Gemini) + voz (Gemini TTS) + imágenes/video (Gemini) + música (Pixabay) → ensambla en Premiere
import os
import sys
import json
import asyncio
import time
import subprocess
import urllib.parse
import httpx
from modules.config import gemini_client, eleven_key, pixabay_key, BASE_DIR, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import extract_json

REEL_STATE_FILE = os.path.join(BASE_DIR, "reel_creator_state.json")


def start_reel_flow():
    """Paso 1: Pregunta al usuario el tema del Reel."""
    state = {"waiting_for_topic": True}
    with open(REEL_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)
    
    print("🎬 ¡Vamos a crear un Reel 100% con Inteligencia Artificial!\n")
    print("Descríbeme el tema del video con el siguiente formato:\n")
    print("📌 Formato:")
    print("   • Tema general (obligatorio)")
    print("   • Tema específico (obligatorio)")
    print("   • Descripción (opcional, si la tienes)")
    print("   • Características de la voz (opcional)")
    print("   • Tipo: IMÁGENES o VIDEO (escribe una de las dos)")
    print("")
    print("📝 Ejemplos:")
    print('   "Horoscopo, Geminis en el amor, Géminis busca un cómplice con quien conversar durante horas, carismático elocuente suave tono agudo simpático, IMÁGENES"')
    print('   "Motivación, Emprendedores que fracasan, , masculino intenso dramático, VIDEO"')
    print('   "Datos curiosos, El espacio profundo, El universo tiene más estrellas que granos de arena, femenino misterioso, IMÁGENES"')
    print("")
    print("💡 Separa cada campo con comas.")
    print("💡 Si escribes IMÁGENES, generaré 5 imágenes con IA.")
    print("💡 Si escribes VIDEO, generaré un video con IA.")
    print("💡 Si no especificas tipo, usaré IMÁGENES por defecto.")


async def handle_reel_creation(prompt):
    """Paso 2: Lee el tema del usuario y genera todo el contenido con Gemini."""
    
    # Cancelar
    if "cancelar" in prompt.lower():
        try: os.remove(REEL_STATE_FILE)
        except: pass
        return
    
    # NO borrar el estado aquí - se borra al FINAL cuando todo funcione
    
    if not gemini_client:
        print("❌ Error: API Key de Gemini requerida.")
        try: os.remove(REEL_STATE_FILE)
        except: pass
        sys.exit(1)

    
    # ═══════════════════════════════════════════════════════════
    # PARSEAR ENTRADA DEL USUARIO
    # ═══════════════════════════════════════════════════════════
    parts = [p.strip() for p in prompt.split(",")]
    
    tema_general = parts[0] if len(parts) > 0 else "Contenido viral"
    tema_especifico = parts[1] if len(parts) > 1 else tema_general
    descripcion = parts[2] if len(parts) > 2 and parts[2].strip() else ""
    caracteristicas_voz = parts[3] if len(parts) > 3 else "natural, carismático"
    
    # Detectar tipo de contenido visual
    tipo_visual = "imagenes"  # default
    if len(parts) > 4:
        tipo_part = parts[4].strip().lower()
        if "video" in tipo_part:
            tipo_visual = "video"
    
    # Detectar música solicitada (6to campo)
    musica_estilo = ""
    if len(parts) > 5:
        musica_estilo = parts[5].strip()
    
    # Detectar género de voz
    carac_lower = caracteristicas_voz.lower()
    if "femenin" in carac_lower or "mujer" in carac_lower or "suave" in carac_lower:
        voice_gender = "femenino"
        gemini_voice = "Kore"
        voice_id = "21m00Tcm4TlvDq8ikWAM"
    else:
        voice_gender = "masculino"
        gemini_voice = "Puck"
        voice_id = "ErXwobaYiN019PkySvjV"
    
    print(f"🎬 Producción Autónoma iniciada")
    print(f"   📌 Tema: {tema_general} → {tema_especifico}")
    print(f"   📝 Descripción: {descripcion[:80] + '...' if len(descripcion) > 80 else descripcion or '(IA generará contenido)'}")
    print(f"   🗣️ Voz: {voice_gender} ({caracteristicas_voz})")
    print(f"   🎨 Tipo visual: {'📸 Imágenes IA' if tipo_visual == 'imagenes' else '🎥 Video IA'}")
    print(f"   🎵 Música: {musica_estilo or '(automática)'}")
    
    # ═══════════════════════════════════════════════════════════
    # PASO 1: GENERAR GUIÓN CON GEMINI
    # ═══════════════════════════════════════════════════════════
    print("\n⏳ 1. Escribiendo guión cinematográfico con Gemini...")
    
    desc_instruccion = f'\nEl usuario dio esta descripción base, úsala como inspiración: "{descripcion}"' if descripcion else "\nEl usuario no dio descripción, crea contenido original, interesante y preciso."
    
    guion_prompt = f"""
    Eres un guionista experto en contenido viral para redes sociales (TikTok, Reels, Shorts).
    
    TEMA GENERAL: {tema_general}
    TEMA ESPECÍFICO: {tema_especifico}
    {desc_instruccion}
    CARACTERÍSTICAS DE VOZ DESEADAS: {caracteristicas_voz}
    
    Genera un guión que suene COMPLETAMENTE NATURAL, como si una persona real estuviera hablando.
    
    REGLAS DEL GUIÓN:
    1. Duración MÁXIMA: 50 segundos de narración (máximo 80 palabras). NUNCA superar 80 palabras.
    2. DEBE tener pausas dramáticas naturales. Usa "..." para pausas cortas y "....." para pausas largas.
    3. Empieza con un gancho poderoso en los primeros 3 segundos.
    4. El tono debe ser {caracteristicas_voz}. Como si fuera un creador de contenido real hablando con pasión.
    5. Incluye variaciones de ritmo: frases cortas impactantes seguidas de explicaciones más largas.
    6. Incluye respiraciones naturales y énfasis dramático.
    7. IMPORTANTE: El guión NO debe superar las 80 palabras. Esto es CRÍTICO. Máximo 50 segundos hablados.
    
    Retorna ÚNICAMENTE un JSON estricto con este formato:
    {{
        "script": "El texto exacto a narrar con ... para pausas.",
        "image_prompts": [
            "Prompt 1 en inglés, ultra descriptivo, estilo cinemático vertical 9:16",
            "Prompt 2 en inglés, otra escena visual",
            "Prompt 3 en inglés, escena emotiva",
            "Prompt 4 en inglés, otra escena",
            "Prompt 5 en inglés, escena de cierre",
            "Prompt 6 en inglés, imagen adicional",
            "Prompt 7 en inglés, escena extra",
            "Prompt 8 en inglés, escena complementaria",
            "Prompt 9 en inglés, escena de transición",
            "Prompt 10 en inglés, escena emotiva extra"
        ],
        "music_keywords": "palabras clave en inglés para música de fondo (corta, 2-3 palabras)",
        "title": "Título corto y viral para el Reel (máx 60 chars)"
    }}
    
    Genera exactamente 10 image_prompts. Cada uno debe ser MUY descriptivo (30-50 palabras), estilo vertical portrait 9:16,
    con cinematic lighting, dramatic colors. NO incluir texto en las imágenes.
    Deben representar exactamente lo que se dice en cada parte del guión en orden cronológico.
    Distribuye los 10 prompts a lo largo de todo el guión para cubrir cada momento visual.
    
    No uses markdown, solo el JSON raw.
    """
    
    try:
        from google.genai import types as genai_types
        resp = await llm.generate(model_hint='gemini-2.5-pro', 
            contents=[guion_prompt],
            config=genai_types.GenerateContentConfig(response_mime_type='application/json')
        )
        data = extract_json(resp.text)
    except Exception as e:
        print(f"❌ Error generando guión: {e}")
        try: os.remove(REEL_STATE_FILE)
        except: pass
        sys.exit(1)

    
    script_text = data.get("script", "")
    image_prompts = data.get("image_prompts", [])
    music_keywords = data.get("music_keywords", "cinematic emotional")
    reel_title = data.get("title", "Reel IA")
    
    word_count = len(script_text.replace("...", " ").split())
    print(f"✅ Guión listo: \"{reel_title}\" ({word_count} palabras)")
    print(f"   📜 \"{script_text[:150]}...\"")
    
    # Directorio de trabajo — subcarpeta por tema específico
    import re
    folder_name = re.sub(r'[^\w\s-]', '', tema_especifico.lower()).strip()
    folder_name = re.sub(r'\s+', ' ', folder_name).strip()
    if not folder_name:
        folder_name = f"reel_{int(time.time())}"
    
    downloads_dir = os.path.join(os.path.expanduser("~\\Documents"), "Descargas_AI_Studio", folder_name)
    os.makedirs(downloads_dir, exist_ok=True)
    timestamp = int(time.time())
    print(f"   📂 Carpeta: {downloads_dir}")
    
    # ═══════════════════════════════════════════════════════════
    # PASO 2: GENERAR VOZ CON INTELIGENCIA ARTIFICIAL
    # ═══════════════════════════════════════════════════════════
    print(f"\n🗣️ 2. Generando voz {voice_gender}...")
    audio_path = os.path.join(downloads_dir, f"reel_voice_{timestamp}.wav")
    voice_generated = False
    
    # --- Intento 1: ElevenLabs (mejor calidad si está configurada) ---
    if eleven_key and eleven_key.strip() != "":
        el_url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {"xi-api-key": eleven_key, "Content-Type": "application/json"}
        payload = {
            "text": script_text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.30,
                "similarity_boost": 0.85,
                "style": 0.55,
                "use_speaker_boost": True
            }
        }
        try:
            res = httpx.post(el_url, headers=headers, json=payload, timeout=120.0)
            res.raise_for_status()
            # ElevenLabs devuelve MP3, convertir a WAV para Premiere
            mp3_temp = audio_path.replace(".wav", "_temp.mp3")
            with open(mp3_temp, "wb") as f:
                f.write(res.content)
            subprocess.run(
                [FFMPEG_PATH, "-i", mp3_temp, "-af", "silenceremove=stop_periods=-1:stop_duration=2:stop_threshold=-50dB", "-acodec", "pcm_s16le", "-ar", "44100", "-y", audio_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
            )
            try: os.remove(mp3_temp)
            except: pass
            size_kb = os.path.getsize(audio_path) // 1024
            print(f"   ✅ Voz generada con ElevenLabs ({size_kb} KB, WAV)")
            voice_generated = True
        except:
            pass
    
    # --- Intento 2: Gemini TTS (usa modelo especializado de TTS) ---
    if not voice_generated:
        print("   Generando voz con Gemini TTS...")
        try:
            tts_response = await gemini_client.aio.models.generate_content(
                model='gemini-2.5-flash-preview-tts',
                contents=f"""Lee el siguiente texto en voz alta. 
                Instrucciones de actuación: voz {voice_gender}, tono {caracteristicas_voz}. 
                Incluye respiraciones naturales, pausas dramáticas donde hay "...", y variaciones de intensidad emocional.
                Haz que suene como un narrador profesional de contenido viral, NO como un robot.
                
                Texto a narrar:
                {script_text}""",
                config=genai_types.GenerateContentConfig(
                    response_modalities=['AUDIO'],
                    speech_config=genai_types.SpeechConfig(
                        voice_config=genai_types.VoiceConfig(
                            prebuilt_voice_config=genai_types.PrebuiltVoiceConfig(
                                voice_name=gemini_voice
                            )
                        )
                    )
                )
            )
            audio_data = None
            audio_mime = ""
            for part in tts_response.candidates[0].content.parts:
                if part.inline_data and part.inline_data.mime_type.startswith("audio"):
                    audio_data = part.inline_data.data
                    audio_mime = part.inline_data.mime_type
                    break
            
            if audio_data:
                print(f"   📦 Audio recibido ({len(audio_data)//1024} KB, formato: {audio_mime})")
                
                # Guardar como archivo temporal raw
                raw_path = audio_path.replace(".wav", ".raw")
                with open(raw_path, "wb") as f:
                    f.write(audio_data)
                
                # Gemini TTS devuelve PCM raw (signed 16-bit LE, 24kHz, mono)
                # Convertir a WAV con cabecera correcta para Premiere
                try:
                    subprocess.run(
                        [FFMPEG_PATH, "-f", "s16le", "-ar", "24000", "-ac", "1", 
                         "-i", raw_path, "-af", "silenceremove=stop_periods=-1:stop_duration=2:stop_threshold=-50dB",
                         "-acodec", "pcm_s16le", "-ar", "44100", "-y", audio_path],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
                    )
                    try: os.remove(raw_path)
                    except: pass
                    size_kb = os.path.getsize(audio_path) // 1024
                    print(f"   ✅ Voz generada con Gemini TTS ({size_kb} KB, WAV)")
                    voice_generated = True
                except Exception as conv_err:
                    # Segundo intento: guardar como WAV directamente
                    try:
                        os.rename(raw_path, audio_path.replace(".wav", "_raw.wav"))
                        raw_wav = audio_path.replace(".wav", "_raw.wav")
                        subprocess.run(
                            [FFMPEG_PATH, "-i", raw_wav, "-af", "silenceremove=stop_periods=-1:stop_duration=2:stop_threshold=-50dB",
                             "-acodec", "pcm_s16le", "-y", audio_path],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
                        )
                        try: os.remove(raw_wav)
                        except: pass
                        print(f"   ✅ Voz convertida a WAV (segundo intento)")
                        voice_generated = True
                    except:
                        print(f"   ⚠️ No se pudo convertir el audio de Gemini TTS")
            else:
                print(f"   ⚠️ Gemini TTS no devolvió audio")
        except Exception as e:
            print(f"   ⚠️ Gemini TTS falló: {str(e)[:120]}")
    
    if not voice_generated:
        print("❌ No se pudo generar la voz. Verifica tu API Key de Gemini o ElevenLabs.")
        try: os.remove(REEL_STATE_FILE)
        except: pass
        sys.exit(1)

    
    # ── Obtener duración del audio para calcular imágenes necesarias ──
    import math
    audio_duration = 30  # default
    try:
        dur_result = subprocess.run(
            [FFMPEG_PATH.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
             "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
            capture_output=True, text=True, timeout=10
        )
        if dur_result.stdout.strip():
            audio_duration = float(dur_result.stdout.strip())
    except:
        # Fallback: estimar por tamaño del archivo (WAV 44100Hz 16bit mono ≈ 88KB/s)
        try:
            audio_duration = os.path.getsize(audio_path) / 88200
        except:
            pass
    
    audio_duration = max(audio_duration, 5)  # mínimo 5 segundos
    print(f"   ⏱️ Duración del audio: {audio_duration:.1f} segundos")
    
    # ═══════════════════════════════════════════════════════════
    # PASO 3: GENERAR CONTENIDO VISUAL
    # ═══════════════════════════════════════════════════════════
    image_paths = []
    video_path_generated = ""
    
    if tipo_visual == "imagenes":
        # Calcular imágenes necesarias: 1 por cada 8 segundos de audio (duración ideal entre 5 y 10s)
        # Esto reduce el consumo de créditos y tiempo de espera a la mitad
        num_imgs = math.ceil(audio_duration / 8)
        num_imgs = max(num_imgs, 1)  # mínimo 1 imagen
        print(f"\n🎨 3. Generando {num_imgs} imágenes verticales (9:16) con IA...")
        
        from google.genai import types as genai_types
        
        for idx in range(num_imgs):
            img_prompt = image_prompts[idx % len(image_prompts)] if image_prompts else f"Cinematic visual about {tema_especifico}, dramatic lighting"
            full_prompt = f"{img_prompt}. Vertical portrait orientation, cinematic lighting, dramatic colors, no text overlays, photorealistic, phone wallpaper format."
            
            img_bytes = None
            models_to_try = ['gemini-2.5-flash-image', 'gemini-3-pro-image-preview', 'imagen-4.0-generate-001', 'imagen-3.0-generate-002']
            
            for model_name in models_to_try:
                try:
                    if 'imagen' in model_name:
                        img_resp = await asyncio.to_thread(
                            gemini_client.models.generate_images,
                            model=model_name,
                            prompt=full_prompt,
                            config=genai_types.GenerateImagesConfig(
                                number_of_images=1,
                                aspect_ratio='9:16'
                            )
                        )
                        if img_resp and img_resp.generated_images:
                            img_bytes = img_resp.generated_images[0].image.image_bytes
                            break
                    else:
                        resp = await gemini_client.aio.models.generate_content(
                            model=model_name,
                            contents=f"Generate an image: {full_prompt}. 9:16 vertical aspect ratio.",
                            config=genai_types.GenerateContentConfig(
                                response_modalities=['IMAGE', 'TEXT']
                            )
                        )
                        if resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
                            for part in resp.candidates[0].content.parts:
                                if part.inline_data and part.inline_data.data:
                                    img_bytes = part.inline_data.data
                                    break
                        if img_bytes:
                            break
                except Exception as api_err:
                    print(f"   ⚠️ {model_name} no disponible: {str(api_err)[:60]}")
                    continue
            
            try:
                if img_bytes:
                    img_path = os.path.join(downloads_dir, f"reel_img_{timestamp}_{idx}.png")
                    with open(img_path, "wb") as f:
                        f.write(img_bytes)
                    image_paths.append(img_path)
                    print(f"   ✅ Imagen {idx+1}/{num_imgs} generada con IA")
                else:
                    print(f"   ⚠️ Imagen {idx+1} no generada, saltando...")
            except Exception as e:
                print(f"   ⚠️ Error guardando imagen {idx+1}: {str(e)[:100]}")
            
            # Pausa ligera de 2 segundos para evitar saturación de la API
            if idx < num_imgs - 1:
                await asyncio.sleep(2)
        
        if not image_paths:
            print("❌ No se pudieron generar imágenes con Inteligencia Artificial.")
            try: os.remove(REEL_STATE_FILE)
            except: pass
            sys.exit(1)

        
        print(f"✅ {len(image_paths)} imágenes de IA listas")
    
    else:
        # ── VIDEO con Gemini Veo ──
        print(f"\n🎥 3. Generando video con Gemini...")
        video_prompt = f"Generate a cinematic vertical 9:16 video about: {tema_especifico}. {image_prompts[0] if image_prompts else 'Dramatic cinematic footage'}. Smooth camera movement, dramatic lighting, no text."
        
        try:
            vid_resp = await gemini_client.aio.models.generate_content(
                model='gemini-2.5-flash-image',
                contents=video_prompt,
                config=genai_types.GenerateContentConfig(
                    response_modalities=['IMAGE', 'TEXT']
                )
            )
            saved = False
            for part in vid_resp.candidates[0].content.parts:
                if part.inline_data and (part.inline_data.mime_type.startswith("video") or part.inline_data.mime_type.startswith("image")):
                    ext = "mp4" if "video" in part.inline_data.mime_type else "jpg"
                    vid_path = os.path.join(downloads_dir, f"reel_video_{timestamp}.{ext}")
                    with open(vid_path, "wb") as f:
                        f.write(part.inline_data.data)
                    if ext == "jpg":
                        image_paths.append(vid_path)
                    else:
                        video_path_generated = vid_path
                    print(f"   ✅ Contenido visual generado")
                    saved = True
                    break
            if not saved:
                print("   ⚠️ Video no generado, intentando con imágenes como fallback...")
                tipo_visual = "imagenes"
                # Fallback: generar al menos 3 imágenes
                for idx in range(min(3, len(image_prompts))):
                    img_prompt = image_prompts[idx]
                    full_prompt = f"{img_prompt}. Vertical portrait, cinematic lighting."
                    try:
                        resp = await gemini_client.aio.models.generate_content(
                            model='gemini-2.5-flash-image',
                            contents=f"Generate an image: {full_prompt}. 9:16 vertical aspect ratio.",
                            config=genai_types.GenerateContentConfig(
                                response_modalities=['IMAGE', 'TEXT']
                            )
                        )
                        fb_bytes = None
                        if resp.candidates and resp.candidates[0].content and resp.candidates[0].content.parts:
                            for part in resp.candidates[0].content.parts:
                                if part.inline_data and part.inline_data.data:
                                    fb_bytes = part.inline_data.data
                                    break
                        if fb_bytes:
                            img_path = os.path.join(downloads_dir, f"reel_img_{timestamp}_{idx}.png")
                            with open(img_path, "wb") as f:
                                f.write(fb_bytes)
                            image_paths.append(img_path)
                            print(f"   ✅ Imagen fallback {idx+1} generada")
                    except Exception as fb_err:
                        pass
                    await asyncio.sleep(1)
        except Exception as e:
            print(f"   ⚠️ Error generando video: {str(e)[:80]}")
            print("   Intentando fallback con imágenes...")
    
    if not image_paths and not video_path_generated:
        print("❌ No se pudo generar contenido visual.")
        try: os.remove(REEL_STATE_FILE)
        except: pass
        sys.exit(1)

    
    # ═══════════════════════════════════════════════════════════
    # PASO 4: OBTENER MÚSICA DE FONDO (Pixabay — libre de derechos)
    # ═══════════════════════════════════════════════════════════
    music_style = musica_estilo or music_keywords
    print(f"\n🎵 4. Buscando música de fondo en Pixabay ('{music_style}')...")
    music_path = ""

    try:
        search_q = urllib.parse.quote(music_style)
        pix_url = f"https://pixabay.com/api/videos/music/?key={pixabay_key}&q={search_q}&per_page=5"
        pix_resp = httpx.get(pix_url, timeout=15.0)
        pix_data = pix_resp.json()
        hits = pix_data.get("hits", [])

        if hits:
            audio_url = hits[0].get("audio", {}).get("medium") or hits[0].get("audio", {}).get("small", "")
            if not audio_url:
                # Algunos resultados tienen url directamente
                audio_url = hits[0].get("url", "")

            if audio_url:
                music_raw_path = os.path.join(downloads_dir, f"reel_music_{timestamp}_raw.mp3")
                music_dl = httpx.get(audio_url, timeout=60.0, follow_redirects=True)
                with open(music_raw_path, "wb") as f:
                    f.write(music_dl.content)

                # Convertir a WAV y recortar a la duración del audio de voz
                music_path = os.path.join(downloads_dir, f"reel_music_{timestamp}.wav")
                try:
                    subprocess.run(
                        [FFMPEG_PATH, "-i", music_raw_path, "-t", str(audio_duration),
                         "-acodec", "pcm_s16le", "-ar", "44100", "-y", music_path],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
                    )
                    try: os.remove(music_raw_path)
                    except: pass
                except:
                    music_path = music_raw_path

                size_kb = os.path.getsize(music_path) // 1024
                print(f"   ✅ Música descargada de Pixabay ({size_kb} KB) — '{hits[0].get('title', '')}'")
            else:
                print("   ⚠️ Pixabay no devolvió URL de audio. Continuando sin música.")
        else:
            print(f"   ⚠️ No se encontró música para '{music_style}'. Continuando sin música.")
    except Exception as e:
        print(f"   ⚠️ Error obteniendo música: {str(e)[:100]}")
        print("   Continuando sin música de fondo.")

    
    # ═══════════════════════════════════════════════════════════
    # PASO 5: ENSAMBLAR EN PREMIERE PRO (via Bridge HTTP)
    # ═══════════════════════════════════════════════════════════
    print(f"\n🎬 5. Ensamblando Reel en Premiere Pro...")
    
    from modules.bridge import jsx_eval
    
    # Convertir todas las rutas a forward slashes
    audio_fwd = audio_path.replace("\\", "/")
    music_fwd = music_path.replace("\\", "/") if music_path else ""
    images_fwd = [p.replace("\\", "/") for p in image_paths]
    video_fwd = video_path_generated.replace("\\", "/") if video_path_generated else ""
    
    # 5.2 Ensamblar usando JSX dinámico (bypassea la caché de hostscript.js)
    safe_title = reel_title.replace('"', '').replace("'", "").replace('\n', ' ').replace('\r', ' ').replace('\\', '/').strip()
    audio_name = os.path.basename(audio_path).replace('"', '')
    music_name = os.path.basename(music_path).replace('"', '') if music_path else ""
    video_name = os.path.basename(video_path_generated).replace('"', '') if video_path_generated else ""
    img_names = json.dumps([os.path.basename(p) for p in image_paths])
    image_paths_json = json.dumps(images_fwd)

    files_to_import = [audio_fwd]
    if music_fwd: files_to_import.append(music_fwd)
    if video_fwd: files_to_import.append(video_fwd)
    files_to_import.extend(images_fwd)
    files_to_import_json = json.dumps(files_to_import)

    assemble_jsx = (
        '(function(){\n'
        '  var root = app.project.rootItem;\n'
        '  var binName = "Reel IA";\n'
        '  var bin = null;\n'
        '  for (var b = 0; b < root.children.numItems; b++) {\n'
        '    var item = root.children[b];\n'
        '    if (item.name === binName && item.type === ProjectItemType.BIN) {\n'
        '      bin = item;\n'
        '      break;\n'
        '    }\n'
        '  }\n'
        '  if (!bin) {\n'
        '    bin = root.createBin(binName);\n'
        '  }\n'
        f'  var filesToImport = {files_to_import_json};\n'
        '  app.project.importFiles(filesToImport, true, bin, false);\n'
        '  $.sleep(5000);\n'
        '  var audioItem = null;\n'
        '  var musicItem = null;\n'
        '  var videoItem = null;\n'
        '  var imageItems = [];\n'
        f'  var aN = "{audio_name}";\n'
        f'  var mN = "{music_name}";\n'
        f'  var vN = "{video_name}";\n'
        f'  var iN = {img_names};\n'
        '  function bn(f) {\n'
        '    var d = f.lastIndexOf(".");\n'
        '    return d > 0 ? f.substring(0, d) : f;\n'
        '  }\n'
        '  function normalizePath(p) {\n'
        '    if (!p) return "";\n'
        '    var norm = p.replace(/\\\\/g, "/");\n'
        '    return norm.toLowerCase();\n'
        '  }\n'
        '  function matchesFile(item, targetName, targetPath) {\n'
        '    if (!targetName) return false;\n'
        '    var itemName = item.name || "";\n'
        '    try {\n'
        '      var mediaPath = item.getMediaPath ? item.getMediaPath() : "";\n'
        '      if (mediaPath) {\n'
        '        if (normalizePath(mediaPath) === normalizePath(targetPath)) return true;\n'
        '      }\n'
        '    } catch (e) {}\n'
        '    if (itemName === targetName) return true;\n'
        '    if (itemName === bn(targetName)) return true;\n'
        '    return false;\n'
        '  }\n'
        '  function findItems(currentBin) {\n'
        '    if (!currentBin) return;\n'
        '    for (var i = 0; i < currentBin.children.numItems; i++) {\n'
        '      var item = currentBin.children[i];\n'
        '      if (item.type === ProjectItemType.BIN) {\n'
        '        findItems(item);\n'
        '      } else {\n'
        '        if (!audioItem && matchesFile(item, aN, "' + audio_fwd + '")) {\n'
        '          audioItem = item;\n'
        '        } else if (mN && !musicItem && matchesFile(item, mN, "' + music_fwd + '")) {\n'
        '          musicItem = item;\n'
        '        } else if (vN && !videoItem && matchesFile(item, vN, "' + video_fwd + '")) {\n'
        '          videoItem = item;\n'
        '        } else {\n'
        '          for (var k = 0; k < iN.length; k++) {\n'
        f'            var targetImgPath = {image_paths_json}[k];\n'
        '            if (matchesFile(item, iN[k], targetImgPath)) {\n'
        '              var alreadyAdded = false;\n'
        '              for (var imgIdx = 0; imgIdx < imageItems.length; imgIdx++) {\n'
        '                if (imageItems[imgIdx] === item) { alreadyAdded = true; break; }\n'
        '              }\n'
        '              if (!alreadyAdded) { imageItems.push(item); }\n'
        '              break;\n'
        '            }\n'
        '          }\n'
        '        }\n'
        '      }\n'
        '    }\n'
        '  }\n'
        '  findItems(bin);\n'
        '  if (!audioItem) {\n'
        '    findItems(root);\n'
        '  }\n'
        '  if (!audioItem) {\n'
        '    return JSON.stringify({ error: "No se pudo encontrar el audio importado: " + aN });\n'
        '  }\n'
        f'  var seqTitle = "Reel IA - {safe_title}";\n'
        '  app.project.createNewSequence(seqTitle, "Placeholder");\n'
        '  var seq = app.project.activeSequence;\n'
        '  var settings = seq.getSettings();\n'
        '  if (settings) {\n'
        '    settings.videoFrameWidth = 1080;\n'
        '    settings.videoFrameHeight = 1920;\n'
        '    seq.setSettings(settings);\n'
        '  }\n'
        '  var aTrack1 = seq.audioTracks[0];\n'
        '  aTrack1.insertClip(audioItem, 0);\n'
        '  var audioDuration = 30;\n'
        '  if (aTrack1.clips.numItems > 0) {\n'
        '    audioDuration = aTrack1.clips[0].end.seconds;\n'
        '  }\n'
        '  if (musicItem) {\n'
        '    var aTrack2 = seq.audioTracks[1];\n'
        '    if (aTrack2) {\n'
        '      musicItem.setOutPoint(audioDuration, 4);\n'
        '      aTrack2.insertClip(musicItem, 0);\n'
        '      if (aTrack2.clips.numItems > 0) {\n'
        '        var mClip = aTrack2.clips[0];\n'
        '        for (var c = 0; c < mClip.components.numItems; c++) {\n'
        '          var comp = mClip.components[c];\n'
        '          if (comp.displayName === "Volume" || comp.displayName === "Volumen") {\n'
        '            for (var p = 0; p < comp.properties.numItems; p++) {\n'
        '              var prop = comp.properties[p];\n'
        '              if (prop.displayName === "Level" || prop.displayName === "Nivel") {\n'
        '                prop.setValue(-20, true);\n'
        '              }\n'
        '            }\n'
        '          }\n'
        '        }\n'
        '      }\n'
        '    }\n'
        '  }\n'
        '  var vTrack = seq.videoTracks[0];\n'
        '  if (videoItem) {\n'
        '    var ct = 0;\n'
        '    var guard = 0;\n'
        '    while (ct < audioDuration && guard++ < 500) {\n'
        '      vTrack.insertClip(videoItem, ct);\n'
        '      var ic = vTrack.clips[vTrack.clips.numItems - 1];\n'
        '      ct = ic.end.seconds;\n'
        '      if (ct >= audioDuration) {\n'
        '        ic.end = ic.start.seconds + (audioDuration - (ct - ic.end.seconds + ic.start.seconds));\n'
        '        break;\n'
        '      }\n'
        '    }\n'
        '  } else if (imageItems.length > 0) {\n'
        '    var timePerImage = audioDuration / imageItems.length;\n'
        '    var currentTime = new Time();\n'
        '    currentTime.seconds = 0;\n'
        '    for (var i = 0; i < imageItems.length; i++) {\n'
        '      var imgItem = imageItems[i];\n'
        '      imgItem.setOutPoint(timePerImage, 4);\n'
        '      vTrack.insertClip(imgItem, currentTime.ticks);\n'
        '      var clip = vTrack.clips[vTrack.clips.numItems - 1];\n'
        '      for (var c = 0; c < clip.components.numItems; c++) {\n'
        '        var comp = clip.components[c];\n'
        '        if (comp.displayName === "Motion" || comp.displayName === "Movimiento") {\n'
        '          var scaleProp = null;\n'
        '          for (var p = 0; p < comp.properties.numItems; p++) {\n'
        '            var prop = comp.properties[p];\n'
        '            if (prop.displayName === "Scale" || prop.displayName === "Escala") {\n'
        '              scaleProp = prop;\n'
        '              break;\n'
        '            }\n'
        '          }\n'
        '          if (scaleProp) {\n'
        '            scaleProp.setTimeVarying(true);\n'
        '            var startSec = i * timePerImage;\n'
        '            var endSec = (i + 1) * timePerImage;\n'
        '            var startTime = new Time();\n'
        '            startTime.seconds = startSec;\n'
        '            var endTime = new Time();\n'
        '            endTime.seconds = endSec;\n'
        '            scaleProp.addKey(startTime.ticks);\n'
        '            scaleProp.setValueAtKey(startTime.ticks, 100, true);\n'
        '            scaleProp.addKey(endTime.ticks);\n'
        '            scaleProp.setValueAtKey(endTime.ticks, 115, true);\n'
        '          }\n'
        '        }\n'
        '      }\n'
        '      var insertedClip = vTrack.clips[vTrack.clips.numItems - 1];\n'
        '      var newTicks = parseInt(currentTime.ticks) + parseInt(insertedClip.duration.ticks);\n'
        '      currentTime.ticks = newTicks.toString();\n'
        '    }\n'
        '  }\n'
        '  if (seq && bin) {\n'
        '    for (var s = 0; s < root.children.numItems; s++) {\n'
        '      var child = root.children[s];\n'
        '      if (child.name === seqTitle) {\n'
        '        child.moveBin(bin);\n'
        '        break;\n'
        '      }\n'
        '    }\n'
        '  }\n'
        '  return JSON.stringify({ success: true, message: seqTitle + " ensamblado (" + Math.round(audioDuration) + "s). Imgs: " + imageItems.length });\n'
        '})()'
    )

    print(f"   🎬 Creando secuencia vertical 1080x1920 y ensamblando...")
    result = await jsx_eval(assemble_jsx, timeout=120.0)
    
    if isinstance(result, dict):
        if result.get("error"):
            print(f"   ❌ Error: {result['error']}")
            if result.get("items"):
                print(f"   📋 Items en proyecto: {result['items']}")
        elif result.get("message"):
            print(f"   ✅ {result['message']}")
    elif isinstance(result, str):
        print(f"   ✅ {result}")
    
    print(f"\n✅ ¡Reel '{reel_title}' producido exitosamente!")
    print(f"   📌 Tema: {tema_general} → {tema_especifico}")
    print(f"   📝 Guión: {word_count} palabras")
    print(f"   🗣️ Voz: {voice_gender} ({caracteristicas_voz})")
    print(f"   🎨 Visual: {len(image_paths)} imágenes" if image_paths else f"   🎥 Visual: Video IA")
    print(f"   🎵 Música: {'incluida' if music_path else 'sin música'}")
    print(f"   📂 Carpeta: {folder_name}")
    
    # Solo borrar el estado cuando TODO fue exitoso
    try: os.remove(REEL_STATE_FILE)
    except: pass

