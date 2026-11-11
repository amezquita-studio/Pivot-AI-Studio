# modules/action_resumen.py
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
from modules.utils import read_text_file

async def handle_resumen(ruta, info, use_text=False):
    """Genera un resumen detallado del video mediante texto o audio."""
    seq_name = info.get('seqName', info.get('name', 'Video'))
    print(f"📝 Generando resumen para '{seq_name}'.")
    
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)

    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            try: os.remove(vars_file) 
            except: pass
    except Exception:
        pass
    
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
        prompt_resumen = f"""
        A continuación se presenta la transcripción de un video.
        Tu tarea es generar un resumen muy detallado y claro de qué trata el video. 
        Incluye los temas principales, los puntos clave discutidos y el tono general.
        Responde DIRECTAMENTE con el resumen, sin JSON, usando un formato amigable con viñetas si es necesario.
        
        === TRANSCRIPCIÓN ===
        {content_text[:90000]}
        """
        gemini_contents = [prompt_resumen]  # v1.1.0: texto simple (funciona con Claude/ChatGPT)
        
    else:
        print("⏳ 1. Extrayendo audio rápido con FFmpeg...")
        inPoint = float(info.get("inPoint", 0))
        dur_val = info.get("duration")
        dur = float(dur_val) if dur_val is not None else 300.0
        
        audio_out = os.path.join(os.path.dirname(ruta), "temp_audio_resumen.mp3")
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
            
        print("🧠 3. Analizando el contenido usando AUDIO...")
        prompt_resumen = """
        Analiza este audio detalladamente.
        Tu tarea es generar un resumen muy detallado y claro de qué trata el video. 
        Incluye los temas principales, los puntos clave discutidos y el tono general.
        Responde DIRECTAMENTE con el resumen, sin JSON, usando un formato amigable con viñetas si es necesario.
        """
        gemini_contents = [audio_file, prompt_resumen]
        
    try:
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=gemini_contents
        )
        
        print("\n✅ ¡Análisis completado!\n")
        print("========================================")
        print("📄 RESUMEN DEL VIDEO:")
        print("========================================")
        print(response.text.strip())
        print("========================================")
        
    except Exception as e:
        print(f"❌ Error durante el análisis con IA: {e}")
        
    finally:
        if not use_text:
            try:
                await llm.delete_media(audio_file)
                os.remove(audio_out)
            except:
                pass


