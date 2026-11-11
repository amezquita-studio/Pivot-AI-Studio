# modules/action_creator.py — Creador autónomo de Reels con IA (guión + voz + imágenes + música)
import os
import sys
import json
import time
import urllib.parse
import httpx
from modules.config import gemini_client, openai_client, eleven_key, pixabay_key
from modules.utils import emit_jsx

async def handle_creator(tema):
    """Genera un Reel completo desde cero: guión, voz, imágenes, música y lo ensambla en Premiere."""
    print(f"🎥 Iniciando Producción Autónoma para el tema: '{tema}'")
    
    try:
        # 1. Generar Guion (Gemini)
        print("⏳ 1. Escribiendo guion y prompts de imágenes...")
        if not gemini_client:
            print("❌ Error: API Key de Gemini requerida.")
            sys.exit(1)
            
        guion_prompt = f"""
        Escribe un guion para un Reel de 40 segundos sobre: {tema}.
        Devuelve un JSON estrictamente con:
        1. "script": El texto exacto a narrar (unas 60-80 palabras).
        2. "image_prompts": Una lista de 4 prompts en inglés muy descriptivos para DALL-E 3, estilo cinemático y fotorealista, que ilustren el guion secuencialmente.
        3. "music_keywords": Palabras clave en inglés para buscar música de fondo (ej: "mystical cinematic background").
        No uses markdown, solo JSON raw.
        """
        resp = await gemini_client.aio.models.generate_content(model='gemini-2.5-flash', contents=[guion_prompt])
        json_text = resp.text.replace("```json", "").replace("```", "").strip()
        data = json.loads(json_text)
        
        script_text = data.get("script", "")
        image_prompts = data.get("image_prompts", [])
        music_keywords = data.get("music_keywords", "cinematic")
        
        # Directorio de trabajo
        base_dir = os.path.expanduser("~\\Documents")
        downloads_dir = os.path.join(base_dir, "Descargas_AI_Studio")
        os.makedirs(downloads_dir, exist_ok=True)
        
        # 2. Generar Voz
        print("🗣️ 2. Generando voz IA...")
        audio_path = os.path.join(downloads_dir, f"voice_{int(time.time())}.mp3")
        
        if eleven_key and eleven_key != "":
            voice_id = "ErXwobaYiN019PkySvjV" 
            el_url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
            headers = {"xi-api-key": eleven_key, "Content-Type": "application/json"}
            payload = {
                "text": script_text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}
            }
            res = httpx.post(el_url, headers=headers, json=payload, timeout=60.0)
            res.raise_for_status()
            with open(audio_path, "wb") as f: f.write(res.content)
        elif openai_client:
            response = openai_client.audio.speech.create(
                model="tts-1",
                voice="onyx",
                input=script_text
            )
            response.stream_to_file(audio_path)
        else:
            print("❌ Error: Configura ElevenLabs o OpenAI API Key para generar voz.")
            sys.exit(1)
            
        # 3. Generar Imágenes
        print("🎨 3. Generando arte visual (DALL-E 3)...")
        if not openai_client:
            print("❌ Error: API Key de OpenAI requerida para DALL-E.")
            sys.exit(1)
            
        image_paths = []
        for idx, img_prompt in enumerate(image_prompts[:4]):
            img_res = openai_client.images.generate(
                model="dall-e-3",
                prompt=img_prompt + " --aspect 9:16",
                size="1024x1792",
                quality="standard",
                n=1
            )
            img_url = img_res.data[0].url
            
            i_res = httpx.get(img_url, timeout=30.0)
            img_path = os.path.join(downloads_dir, f"img_{int(time.time())}_{idx}.jpg")
            with open(img_path, "wb") as f: f.write(i_res.content)
            image_paths.append(img_path)
            
        # 4. Descargar Música (Pixabay)
        print(f"🎵 4. Buscando música ('{music_keywords}')...")
        music_path = ""
        if pixabay_key:
            pb_url = f"https://pixabay.com/api/audio/?key={pixabay_key}&q={urllib.parse.quote(music_keywords)}&per_page=3"
            pb_res = httpx.get(pb_url).json()
            if "hits" in pb_res and len(pb_res["hits"]) > 0:
                audio_url = pb_res["hits"][0]["audio"]
                m_res = httpx.get(audio_url, timeout=30.0)
                music_path = os.path.join(downloads_dir, f"music_{int(time.time())}.mp3")
                with open(music_path, "wb") as f: f.write(m_res.content)
                
        # 5. Ensamblar en Premiere
        print("🎬 5. Ensamblando todo mágicamente en Premiere...")
        assemble_data = {
            "audio_path": audio_path,
            "music_path": music_path if music_path else "",
            "images": list(image_paths)
        }
        emit_jsx("assembleAIVideo", json.dumps(assemble_data))
        
    except Exception as e:
        print(f"❌ Error en la generación autónoma: {e}")
        sys.exit(1)

