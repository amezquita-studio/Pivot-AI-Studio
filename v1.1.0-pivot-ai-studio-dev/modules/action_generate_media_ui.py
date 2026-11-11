import os
import sys
import json
import time
import asyncio
from modules.config import gemini_client

DOCUMENTS_DIR = os.path.expanduser("~/Documents")
DOWNLOADS_DIR = os.path.join(DOCUMENTS_DIR, "Descargas_AI_Studio")

async def generate_media_ui(args_json, prompt):
    try:
        args = json.loads(args_json)
    except Exception as e:
        print(f"❌ Error parseando parámetros: {e}")
        return

    resource_type = args.get("type", "video").lower()
    ratio = args.get("ratio", "16:9")
    resolution = args.get("resolution", "1080p")
    
    if not os.path.exists(DOWNLOADS_DIR):
        try: os.makedirs(DOWNLOADS_DIR)
        except: pass

    timestamp = int(time.time())
    
    if resource_type == "imagen" or resource_type == "image":
        if not gemini_client:
            print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
            return
            
        print("⏳ Generando imagen con IA... Por favor, espera.")
        try:
            from google.genai import types
            img_bytes = None
            for model_name in ['gemini-2.5-flash-image', 'gemini-3-pro-image-preview', 'imagen-4.0-generate-001', 'imagen-3.0-generate-002']:
                try:
                    if 'imagen' in model_name:
                        res = await gemini_client.aio.models.generate_images(
                            model=model_name,
                            prompt=prompt,
                            config=types.GenerateImagesConfig(
                                number_of_images=1,
                                output_mime_type="image/jpeg",
                                aspect_ratio=ratio
                            )
                        )
                        if res.generated_images:
                            img_bytes = res.generated_images[0].image.image_bytes
                            break
                    else:
                        res = await gemini_client.aio.models.generate_content(
                            model=model_name,
                            contents=f"Generate an image: {prompt}. Aspect ratio {ratio}.",
                            config=types.GenerateContentConfig(
                                response_modalities=['IMAGE', 'TEXT']
                            )
                        )
                        if res.candidates and res.candidates[0].content and res.candidates[0].content.parts:
                            for part in res.candidates[0].content.parts:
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

            output_file = os.path.join(DOWNLOADS_DIR, f"imagen_ui_{timestamp}.png")
            with open(output_file, "wb") as f:
                f.write(img_bytes)
                
            # Retornar payload especial para UI
            payload = {
                "path": output_file.replace("\\", "/"),
                "type": "image"
            }
            print(f"\n[MEDIA_GENERATED] {json.dumps(payload)}")
        except Exception as e:
            print(f"❌ Error al generar imagen: {e}")

    elif resource_type == "video":
        if not gemini_client:
            print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
            return

        print("🎬 Enviando solicitud de video a Google Veo... Esto puede tardar 1-2 minutos.")
        try:
            from google.genai import types
            # v1.1.0: Veo 3 solo acepta 16:9 o 9:16 y clips de 8 s
            veo_ratio = ratio if ratio in ("16:9", "9:16") else "16:9"
            operation = await gemini_client.aio.models.generate_videos(
                model='veo-3.0-fast-generate-001',
                prompt=prompt,
                config=types.GenerateVideosConfig(
                    aspect_ratio=veo_ratio,
                    duration_seconds=8
                )
            )
            
            _veo_deadline = time.time() + 600  # v1.1.0: máximo 10 minutos
            while not operation.done:
                if time.time() > _veo_deadline:
                    raise TimeoutError("Veo tardó más de 10 minutos en generar el video")
                await asyncio.sleep(10)
                operation = await gemini_client.aio.operations.get(operation)
            
            if operation.response and operation.response.generated_videos:
                video = operation.response.generated_videos[0]
                output_file = os.path.join(DOWNLOADS_DIR, f"video_ui_{timestamp}.mp4")
                
                video_bytes = await gemini_client.aio.files.download(file=video.video)
                with open(output_file, "wb") as f:
                    f.write(video_bytes)
                
                payload = {
                    "path": output_file.replace("\\", "/"),
                    "type": "video"
                }
                print(f"\n[MEDIA_GENERATED] {json.dumps(payload)}")
            else:
                print("❌ Error: El procesamiento de Veo no devolvió ningún video.")
        except Exception as e:
            print(f"❌ Error al generar video con Veo: {e}")
    elif resource_type == "audio":
        if not gemini_client:
            print("❌ Error: No se ha configurado la API Key de Gemini. Por favor, añádela en Ajustes.")
            return

        print("🎵 Generando audio con IA... Por favor, espera.")
        try:
            from google.genai import types
            # v1.1.0: modelo TTS real (gemini-2.5-flash no genera audio)
            response = await gemini_client.aio.models.generate_content(
                model='gemini-2.5-flash-preview-tts',
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name="Kore"
                            )
                        )
                    )
                )
            )

            audio_data = None
            mime_type = "audio/wav"
            if response.candidates and response.candidates[0].content.parts:
                for part in response.candidates[0].content.parts:
                    if part.inline_data:
                        audio_data = part.inline_data.data
                        mime_type = part.inline_data.mime_type or "audio/wav"
                        break

            if audio_data:
                ext = "wav"
                if "mp3" in mime_type:
                    ext = "mp3"
                elif "ogg" in mime_type:
                    ext = "ogg"
                output_file = os.path.join(DOWNLOADS_DIR, f"audio_ui_{timestamp}.{ext}")

                if ext == "wav" and ("pcm" in mime_type or "L16" in mime_type):
                    # Gemini devuelve PCM raw (sin encabezado RIFF). Convertir con FFmpeg.
                    import subprocess
                    from modules.config import FFMPEG_PATH
                    pcm_temp = os.path.join(DOWNLOADS_DIR, f"audio_ui_{timestamp}_raw.pcm")
                    with open(pcm_temp, "wb") as f:
                        f.write(audio_data)
                    try:
                        subprocess.run(
                            [FFMPEG_PATH, "-f", "s16le", "-ar", "24000", "-ac", "1",
                             "-i", pcm_temp, "-acodec", "pcm_s16le", "-ar", "44100", "-y", output_file],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
                        )
                    except Exception as ffmpeg_err:
                        print(f"⚠️ FFmpeg no pudo convertir el audio: {ffmpeg_err}. Guardando como PCM.")
                        output_file = pcm_temp
                    else:
                        try: os.remove(pcm_temp)
                        except: pass
                else:
                    with open(output_file, "wb") as f:
                        f.write(audio_data)

                payload = {
                    "path": output_file.replace("\\", "/"),
                    "type": "audio"
                }
                print(f"\n[MEDIA_GENERATED] {json.dumps(payload)}")
            else:
                print("❌ Error: Gemini no devolvió datos de audio.")
        except Exception as e:
            print(f"❌ Error al generar audio: {e}")

    else:
        print(f"❌ Tipo de recurso no soportado: {resource_type}")

