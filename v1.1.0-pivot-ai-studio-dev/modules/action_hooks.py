# modules/action_hooks.py — Editor de Hooks: Extrae momentos impactantes y los coloca al inicio
import os
import time
import sys
import json
import re
import asyncio
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json, read_text_file

def _parse_time(val):
    """Convierte un valor de tiempo a segundos float.
    Acepta: 45.2 (float), '45.2' (string de segundos), '04:17.5' (mm:ss.d), '1:02:30.5' (h:mm:ss.d)"""
    if isinstance(val, (int, float)):
        return float(val)
    val = str(val).strip()
    # Intentar float directo (ej: '45.2', '126.5')
    try:
        return float(val)
    except ValueError:
        pass
    # Formato mm:ss.d o h:mm:ss.d
    parts = val.split(':')
    try:
        if len(parts) == 2:
            m, s = float(parts[0]), float(parts[1])
            return m * 60 + s
        elif len(parts) == 3:
            h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
            return h * 3600 + m * 60 + s
    except ValueError:
        pass
    return 0.0

def _get_video_duration(ruta):
    """Obtiene la duración del video en segundos usando FFprobe."""
    ffprobe = FFMPEG_PATH.replace("ffmpeg.exe", "ffprobe.exe")
    for tool in [ffprobe, FFMPEG_PATH]:
        try:
            cmd = [
                tool, "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                ruta
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
            duration = float(result.stdout.strip())
            return duration
        except:
            continue
    try:
        import re
        cmd = [FFMPEG_PATH, "-i", ruta]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
        match = re.search(r'Duration:\s*(\d{2}):(\d{2}):([\d\.]+)', result.stderr)
        if match:
            h, m, s = float(match.group(1)), float(match.group(2)), float(match.group(3))
            return h * 3600 + m * 60 + s
    except:
        pass
    return 0

def _classify_video(duration_seconds):
    """Clasifica el video según su duración y devuelve 5 a 8 hooks obligatorios."""
    duration_min = duration_seconds / 60.0
    if duration_min < 2:
        return ("reel", 2, 3)
    else:
        return ("video", 5, 8)

async def handle_hooks(ruta, info, use_text=False):
    seq_name = info.get('seqName', info.get('name', 'Video'))
    print(f"🪝 Iniciando edición de Hooks para '{seq_name}'.")
    
    import tkinter as tk
    from tkinter import filedialog
    
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)

    print("⏳ 1. Analizando duración de la secuencia...")
    # Usar duración de la SECUENCIA activa (no del archivo original)
    # Esto es crucial cuando se trabaja con segmentos
    seq_duration = float(info.get("duration", 0))
    if seq_duration > 0:
        duration = seq_duration
    else:
        duration = _get_video_duration(ruta)
        if duration <= 0:
            print("❌ Error: No se pudo determinar la duración.")
            sys.exit(1)
            
    duration_min = duration / 60.0
    video_type, min_hooks, max_hooks = _classify_video(duration)
    
    type_labels = {"reel": "📱 Reel", "segmento": "📹 Segmento", "largo": "🎬 Video Largo"}
    print(f"   📏 Duración: {int(duration_min)}m {int(duration % 60)}s")
    print(f"   📋 Clasificación: {type_labels.get(video_type, video_type)}")
    print(f"   🪝 Hooks a generar: {min_hooks}-{max_hooks}")
    
    inPoint = float(info.get("inPoint", 0))
    
    if use_text:
        print("⏳ Por favor, selecciona el archivo (.txt, .csv o .srt) con la transcripción en la ventana que se acaba de abrir...")
        file_path = filedialog.askopenfilename(
            title="Selecciona la transcripción de Premiere",
            filetypes=[("Archivos de Texto", "*.txt *.csv *.srt"), ("Todos los archivos", "*.*")]
        )
        if not file_path:
            print("❌ Operación cancelada.")
            sys.exit(0)
            
        print(f"✅ Archivo de texto seleccionado: {os.path.basename(file_path)}")
        try:
            content_text = read_text_file(file_path)  # v1.1.0: UTF-8/UTF-16/cp1252
        except Exception as e:
            print(f"❌ Error al leer la transcripción: {e}")
            sys.exit(1)
            
        print(f"🧠 4. Analizando el texto para encontrar los {min_hooks}-{max_hooks} momentos más impactantes...")
        prompt_hooks = f"""
        A continuación tienes la transcripción de un {video_type} que dura {int(duration_min)} minutos y {int(duration % 60)} segundos (= {int(duration)} segundos totales).
        
        Tu tarea es leer el texto e identificar los MOMENTOS MÁS IMPACTANTES, sorprendentes, controversiales, emotivos o enganchadores.
        Estos momentos se usarán como "hooks" (ganchos) para captar la atención al inicio del video.
        
        REGLAS ESTRICTAS:
        1. Necesito entre {min_hooks} y {max_hooks} hooks.
        2. Cada hook debe tener una duración TOTAL de entre 10 y 20 segundos.
        3. NO IMPORTA si hay cortes internos dentro del hook. Puedes unir múltiples fragmentos ("fragments") para omitir pausas o partes aburridas, pero el hook resultante debe tener sentido completo y estar entre 10 y 20 segundos.
        4. Prioriza los momentos que más impacto generan: datos curiosos, revelaciones, frases emotivas, momentos de tensión o opiniones fuertes.
        5. QUE LOS HOOKS NO SE REPITAN NI SEAN LOS MISMOS. Deben ser todos diferentes, sacados de las partes más importantes de TODO EL VIDEO (esparcidos a lo largo del video).
        6. Para el tiempo "start", resta aproximadamente 0.5 a 1 segundo de la marca de tiempo de la primera palabra para no cortar la respiración inicial.
        7. Ordena los hooks del MÁS impactante al MENOS impactante.
        8. Para cada hook, incluye una breve descripción de POR QUÉ es impactante.

        FORMATO DE TIEMPOS: Retorna start y end EXACTAMENTE usando el formato de cadena "mm:ss.d" (ejemplo: "04:17.5").
        BAJO NINGUNA CIRCUNSTANCIA uses tiempos mayores a {int(duration_min)}:{int(duration % 60):02d}.
        
        Retorna ÚNICAMENTE un JSON estricto con este formato exacto:
        {{
            "video_type": "{video_type}",
            "hooks": [
                {{
                    "hook_id": 1,
                    "description": "Frase o momento impactante: texto breve",
                    "impact_score": 95,
                    "fragments": [
                        {{"start": "00:45.2", "end": "00:50.1"}},
                        {{"start": "00:52.0", "end": "00:58.4"}}
                    ]
                }}
            ]
        }}
        
        Importante: En "fragments" puedes incluir uno o más elementos si el hook requiere cortes internos.
        Los tiempos DEBEN ser cadenas en formato "mm:ss.d".
        No incluyas markdown, solo el JSON raw.
        
        === TRANSCRIPCIÓN ===
        {content_text[:90000]}
        """
        gemini_contents = [prompt_hooks]
        
    else:
        print("\n⏳ 2. Extrayendo audio con FFmpeg...")
        audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_hooks.mp3")
        if os.path.exists(audio_out):
            try: os.remove(audio_out)
            except: pass
            
        cmd = [FFMPEG_PATH, "-ss", str(inPoint), "-t", str(duration), "-i", ruta, "-vn", "-acodec", "libmp3lame", "-b:a", "128k", "-y", audio_out]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except Exception as e:
            print(f"❌ Error al extraer audio: {e}")
            sys.exit(1)
            
        print("⏳ 3. Subiendo audio a Gemini 2.5 Flash...")
        if not llm.ready():
            print("❌ Error: API Key no configurada.")
            sys.exit(1)
            
        audio_file = await llm.upload_media(audio_out)
        print("⏳ 3.5. Esperando a que Gemini procese el audio...")
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(3)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file
            
        if audio_file.state.name == "FAILED":
            print("❌ Error: Gemini falló al procesar el archivo de audio.")
            sys.exit(1)
            
        print(f"🧠 4. Analizando el audio para encontrar los {min_hooks}-{max_hooks} momentos más impactantes...")
        prompt_hooks = f"""
        Analiza este audio con mucho cuidado. Es un {video_type} que dura {int(duration_min)} minutos y {int(duration % 60)} segundos.
        
        Tu tarea es identificar los MOMENTOS MÁS IMPACTANTES, sorprendentes, controversiales, emotivos o enganchadores del audio.
        Estos momentos se usarán como "hooks" (ganchos) para captar la atención al inicio del video.
        
        REGLAS ESTRICTAS:
        1. Necesito entre {min_hooks} y {max_hooks} hooks obligatoriamente.
        2. Cada hook debe tener una duración TOTAL de entre 10 y 20 segundos.
        3. NO IMPORTA si hay cortes internos dentro del hook. Puedes unir múltiples fragmentos ("fragments") para omitir pausas o partes aburridas, pero el hook resultante debe tener sentido completo y durar entre 10 y 20 seg.
        4. Prioriza los momentos que más impacto generan: datos curiosos, revelaciones, frases emotivas, momentos de tensión o opiniones fuertes.
        5. QUE LOS HOOKS NO SE REPITAN NI SEAN LOS MISMOS. Deben ser todos diferentes, sacados de las partes más importantes de TODO EL VIDEO (asegúrate de que provengan de diferentes minutos).
        6. NUNCA cortes a mitad de una palabra. Siempre inicia y termina en silencios o pausas naturales. Asegúrate de incluir la frase completa.
        7. Ordena los hooks del MÁS impactante al MENOS impactante.
        8. Para cada hook, incluye una breve descripción de POR QUÉ es impactante.
        FORMATO DE TIEMPOS: Retorna start y end EXACTAMENTE usando el formato de cadena "mm:ss.d" (ejemplo: "04:17.5").
        BAJO NINGUNA CIRCUNSTANCIA uses tiempos mayores a {int(duration_min)}:{int(duration % 60):02d}.
        
        Retorna ÚNICAMENTE un JSON estricto con este formato exacto:
        {{
            "video_type": "{video_type}",
            "hooks": [
                {{
                    "hook_id": 1,
                    "description": "Frase o momento impactante: texto breve",
                    "impact_score": 95,
                    "fragments": [
                        {{"start": "00:45.2", "end": "00:50.1"}},
                        {{"start": "00:52.0", "end": "00:58.4"}}
                    ]
                }},
                ...
            ]
        }}
        
        Importante: En "fragments" puedes incluir uno o más elementos si el hook requiere cortes internos.
        Los tiempos DEBEN ser cadenas en formato "mm:ss.d".
        No incluyas markdown, solo el JSON raw.
        """
        gemini_contents = [audio_file, prompt_hooks]
        
    try:
        from google.genai import types
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=gemini_contents,
            config=types.GenerateContentConfig(
                response_mime_type='application/json',
                safety_settings=[
                    types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE")
                ]
            )
        )
        
        text = response.text if response.text else ""
        text = text.strip()
        if text.startswith("```json"): text = text[7:]
        if text.endswith("```"): text = text[:-3]
        text = text.strip()
        
        try:
            hooks_data = extract_json(text)
        except:
            import re
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                hooks_data = json.loads(match.group(0))
            else:
                raise ValueError("No se pudo encontrar un JSON válido en la respuesta de Gemini.")
                
        hooks = hooks_data.get("hooks", [])
        if not hooks:
            print("❌ No se pudieron identificar hooks en el audio/texto.")
            sys.exit(1)
            
        for hook in hooks:
            if "fragments" in hook:
                total_duration = 0
                for frag in hook["fragments"]:
                    frag["start"] = max(0.0, _parse_time(frag["start"]))
                    frag["end"] = min(duration, _parse_time(frag["end"]))
                    
                    # Sumar inPoint para que se alineen al crudo en Premiere
                    frag["start"] = round(frag["start"] + inPoint, 2)
                    frag["end"] = round(frag["end"] + inPoint, 2)
                    
                    total_duration += (frag["end"] - frag["start"])
                hook["total_duration"] = round(total_duration, 1)
                
        print(f"\n✅ ¡Encontré {len(hooks)} hooks impactantes!")
        print(f"{'═' * 50}")
        for hook in hooks:
            desc = hook.get("description", "Sin descripción")
            score = hook.get("impact_score", "?")
            dur = hook.get("total_duration", "?")
            frags = hook.get("fragments", [])
            times = []
            for f in frags:
                start_m, start_s = divmod(f["start"], 60)
                end_m, end_s = divmod(f["end"], 60)
                times.append(f"{int(start_m)}:{start_s:05.2f}-{int(end_m)}:{end_s:05.2f}")
                
            print(f"   🪝 Hook {hook['hook_id']} | ⭐ Impacto: {score}/100 | ⏱️ {dur}s")
            print(f"      📝 {desc}")
            print(f"      🎞️ Fragmentos: {', '.join(times)}")
        print(f"{'═' * 50}")
        
        print(f"\n🎬 Creando secuencia con hooks en Premiere...")
        hooks_ids_str = ' → '.join([f"Hook {h['hook_id']}" for h in hooks])
        print(f"   📐 Estructura: {hooks_ids_str} → 📹 {seq_name}")
        
        hooks_for_jsx = {
            "video_type": video_type,
            "video_duration": duration,
            "gap_seconds": 60,
            "hooks": []
        }
        
        for hook in hooks:
            hooks_for_jsx["hooks"].append({
                "hook_id": hook["hook_id"],
                "fragments": hook["fragments"]
            })
            
        emit_jsx("createHooksSequence", ruta, json.dumps(hooks_for_jsx))
        
    except Exception as e:
        print(f"❌ Error con Gemini: {e}")
    finally:
        if not use_text:
            try: os.remove(audio_out)
            except: pass

