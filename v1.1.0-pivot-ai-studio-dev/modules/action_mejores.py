# modules/action_mejores.py
import os
import time
import sys
import json
import asyncio
import subprocess
import tkinter as tk
from tkinter import filedialog
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json, read_text_file

async def handle_mejores(ruta, info, use_text=False):
    """Extrae los mejores X segundos de un video."""
    seq_name = info.get('seqName', info.get('name', 'Video'))
    
    # Obtener count
    target_seconds = 10
    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            with open(vars_file, "r") as f:
                iv = json.load(f)
                if "count" in iv:
                    target_seconds = iv["count"]
            try: os.remove(vars_file) 
            except: pass
    except Exception:
        pass
        
    print(f"⭐ Extrayendo los mejores {target_seconds} segundos de '{seq_name}'.")
    
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)

    inPoint = float(info.get("inPoint", 0))
    dur_val = info.get("duration")
    dur = float(dur_val) if dur_val is not None else 300.0
    
    if use_text:
        print("⏳ Por favor, selecciona el archivo (.txt, .csv o .srt) con la transcripción en la ventana que se acaba de abrir...")
        file_path = filedialog.askopenfilename(
            title="Selecciona la transcripción de Premiere",
            filetypes=[("Archivos de Texto", "*.txt *.csv *.srt"), ("Todos los archivos", "*.*")]
        )
        if not file_path:
            print("❌ Operación cancelada.")
            sys.exit(0)
            
        print(f"✅ Archivo seleccionado: {os.path.basename(file_path)}")
        try:
            content_text = read_text_file(file_path)  # v1.1.0: UTF-8/UTF-16/cp1252
        except Exception as e:
            print(f"❌ Error al leer la transcripción: {e}")
            sys.exit(1)
            
        print("🧠 Analizando el contenido usando TEXTO...")
        prompt_mejores = f"""
        A continuación se presenta la transcripción de un video.
        Tu tarea es identificar el MEJOR fragmento que comience en un momento impactante, emocionante o valioso, sabiendo que este fragmento durará exactamente {target_seconds} segundos.
        Devuelve SOLO un JSON crudo con el tiempo de inicio (start) y un título descriptivo (topic). El tiempo final será calculado automáticamente, así que solo dame el inicio ideal.
        
        FORMATO:
        {{"start": 10.5, "topic": "El momento más impactante del video"}}
        
        === TRANSCRIPCIÓN ===
        {content_text[:90000]}
        """
        gemini_contents = [prompt_mejores]  # v1.1.0: texto simple (funciona con Claude/ChatGPT)
        
    else:
        print("⏳ 1. Extrayendo audio rápido con FFmpeg...")
        audio_out = os.path.join(os.path.dirname(ruta), "temp_audio_mejores.mp3")
        try: os.remove(audio_out)
        except: pass
            
        cmd = [FFMPEG_PATH, "-ss", str(inPoint), "-t", str(dur), "-i", ruta, "-vn", "-acodec", "libmp3lame", "-b:a", "128k", "-y", audio_out]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except Exception as e:
            print(f"❌ Error al extraer audio: {e}")
            sys.exit(1)
            
        print("⏳ 2. Subiendo audio a Gemini 2.5 Flash...")
        if not llm.ready():
            print("❌ Error: API Key de Gemini no configurada.")
            sys.exit(1)
            
        audio_file = await llm.upload_media(audio_out)
        print("⏳ 2.5. Esperando a que la IA procese el audio...")
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(3)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file
            
        if audio_file.state.name == "FAILED":
            print("❌ Error: Gemini falló al procesar el archivo de audio.")
            sys.exit(1)
            
        print("🧠 Analizando el contenido usando AUDIO...")
        prompt_mejores = f"""
        Analiza este audio detalladamente.
        Tu tarea es identificar el MEJOR fragmento que comience en un momento impactante, emocionante o valioso, sabiendo que este fragmento durará exactamente {target_seconds} segundos.
        Devuelve SOLO un JSON crudo con el tiempo de inicio (start) y un título descriptivo (topic). El tiempo final será calculado automáticamente, así que solo dame el inicio ideal.
        
        FORMATO:
        {{"start": 10.5, "topic": "El momento más impactante del video"}}
        """
        gemini_contents = [audio_file, prompt_mejores]
        
    try:
        from google.genai import types
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=gemini_contents,
            config=types.GenerateContentConfig(response_mime_type='application/json')
        )
        
        text = response.text.strip()
        if text.startswith("```json"): text = text[7:]
        if text.endswith("```"): text = text[:-3]
        text = text.strip()
        
        try:
            data = extract_json(text)
        except Exception as e:
            print(f"❌ Error al decodificar la IA: {e}")
            sys.exit(1)
            
        start = float(data.get("start", 0))
        # Forzamos exactamente la cantidad de segundos solicitada por el usuario
        end = start + float(target_seconds)
        topic = data.get("topic", f"Mejores {target_seconds}s")
        
        start += inPoint
        end += inPoint
        
        print(f"✅ ¡Momento encontrado! [{start:.2f}s - {end:.2f}s]")
        print("⏳ Creando secuencia en Premiere...")
        
        emit_jsx("extractBestSegment", ruta, str(start), str(end), str(topic))
        
    except Exception as e:
        print(f"❌ Error durante el análisis con IA: {e}")
        
    finally:
        if not use_text:
            try:
                await llm.delete_media(audio_file)
                os.remove(audio_out)
            except:
                pass


