# modules/action_segmentos.py — Segmentación de videos con IA por cambios de tema (5-20 min)
import os
import time
import sys
import json
import asyncio
import subprocess
import math
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json, read_text_file

def _parse_time(val):
    """Convierte un valor de tiempo a segundos float.
    Acepta: 45.2 (float), '45.2' (string), '04:17.5' (mm:ss.d)"""
    if isinstance(val, (int, float)):
        return float(val)
    val = str(val).strip()
    try:
        return float(val)
    except ValueError:
        pass
    parts = val.split(':')
    try:
        if len(parts) == 2:
            return float(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    except ValueError:
        pass
    return 0.0

def optimize_segments(raw_segments, total_duration, num_segmentos, is_custom_count=False):
    if not raw_segments:
        return [{"start": 0.0, "end": total_duration, "topic": "Segmento Principal"}]
        
    raw_segments = sorted(raw_segments, key=lambda x: _parse_time(x.get("start", 0.0)))
    raw_segments[0]["start"] = 0.0
    
    cleaned = []
    for i in range(len(raw_segments)):
        start = _parse_time(raw_segments[i].get("start", 0.0))
            
        if i < len(raw_segments) - 1:
            end = _parse_time(raw_segments[i+1].get("start", start + 301.0))
        else:
            end = total_duration
            
        start = max(0.0, min(start, total_duration))
        end = max(start, min(end, total_duration))
        
        if end - start > 0.1:
            cleaned.append({
                "start": start,
                "end": end,
                "topic": raw_segments[i].get("topic", f"Tema {i+1}").strip()
            })
            
    if not cleaned:
        return [{"start": 0.0, "end": total_duration, "topic": "Segmento Principal"}]

    # Fusionar por número máximo o por duración mínima (300 segundos = 5 minutos)
    while len(cleaned) > 1:
        # Encontrar el segmento más corto
        min_dur = float('inf')
        shortest_index = 0
        for i in range(len(cleaned)):
            dur = cleaned[i]["end"] - cleaned[i]["start"]
            if dur < min_dur:
                min_dur = dur
                shortest_index = i
                
        # Si tenemos más segmentos de los permitidos, o si NO es un conteo personalizado y hay un segmento de menos de 5 minutos
        if len(cleaned) > num_segmentos or (not is_custom_count and min_dur < 300.0):
            # Determinar con cuál vecino fusionarlo (el que resulte en menor duración total)
            merge_with_prev = False
            if shortest_index > 0:
                dur_prev = cleaned[shortest_index-1]["end"] - cleaned[shortest_index-1]["start"]
            else:
                dur_prev = float('inf')
                
            if shortest_index < len(cleaned) - 1:
                dur_next = cleaned[shortest_index+1]["end"] - cleaned[shortest_index+1]["start"]
            else:
                dur_next = float('inf')
                
            if dur_prev < dur_next:
                target_idx = shortest_index - 1
                absorb_idx = shortest_index
            else:
                target_idx = shortest_index
                absorb_idx = shortest_index + 1
                
            # Realizar la fusión
            cleaned[target_idx]["end"] = cleaned[absorb_idx]["end"]
            cleaned[target_idx]["topic"] = f"{cleaned[target_idx]['topic']} & {cleaned[absorb_idx]['topic']}"
            del cleaned[absorb_idx]
        else:
            break
            
    for seg in cleaned:
        if len(seg["topic"]) > 80:
            seg["topic"] = seg["topic"][:77] + "..."
            
    return cleaned


async def handle_segmentos(ruta, info, use_text=False):
    seq_name = info.get('seqName', info.get('name', 'Video'))
    print(f"✂️ Preparando segmentación inteligente por temas para '{seq_name}'.")
    
    import tkinter as tk
    from tkinter import filedialog
    
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)

    inPoint = float(info.get("inPoint", 0))
    dur_val = info.get("duration")
    dur = float(dur_val) if dur_val is not None else 300.0
    dur_mins = int(dur // 60)
    dur_secs = int(dur % 60)
    
    # NLP variables
    num_segmentos = 6
    is_custom_count = False
    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            with open(vars_file, "r") as f:
                iv = json.load(f)
                if "count" in iv:
                    try:
                        num_segmentos = max(1, min(50, int(iv["count"])))
                    except (TypeError, ValueError):
                        pass
                    is_custom_count = True
                try: os.remove(vars_file) 
                except: pass
    except Exception as e:
        pass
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
            
        print(f"✅ Archivo de texto seleccionado: {os.path.basename(file_path)}")
        try:
            content_text = read_text_file(file_path)  # v1.1.0: UTF-8/UTF-16/cp1252
        except Exception as e:
            print(f"❌ Error al leer la transcripción: {e}")
            sys.exit(1)
            
        print("🧠 Analizando transiciones de temas usando TEXTO con Gemini 2.5 Flash...")
        prompt_segmentos = f"""
        A continuación recibirás la transcripción completa de un podcast de {dur_mins} minutos y {dur_secs} segundos.
        Tu tarea es dividir el podcast en un MÁXIMO de {num_segmentos} segmentos lógicos y coherentes basándote EXCLUSIVAMENTE en este texto (el cual debe contener marcas de tiempo).
        
        REGLA DE ORO PARA LOS CORTES:
        Identifica los cambios de tema o cuando un orador termina su idea. TODO CORTE (inicio de nuevo segmento) DEBE hacerse EXACTAMENTE cuando un orador ha terminado de hablar y el siguiente va a comenzar, o cuando el Host hace una nueva pregunta.
        CRÍTICO Y OBLIGATORIO: NUNCA CORTES A MITAD DE UNA FRASE O PALABRA. El orador anterior debe terminar completamente su idea, y el orador nuevo debe comenzar en el nuevo segmento sin estar cortado. Los oradores siempre deben estar completos en su respectivo segmento.
        MUY IMPORTANTE: En el tiempo de inicio (start) del nuevo segmento, NUNCA cortes exactamente en el milisegundo de la primera palabra. Debes RESTARLE aproximadamente 1 segundo de silencio previo a la marca de tiempo donde inicia la palabra, para garantizar que la respiración y la frase completa no se corten.
        
        REGLA DE DURACIÓN DE SEGMENTOS (5 A 20 MINUTOS):
        1. Cada segmento que generes DEBE DURAR ENTRE 5 MINUTOS (300 segundos) y 20 MINUTOS (1200 segundos).
        2. Si notas un cambio de tema, pero el fragmento actual lleva menos de 5 minutos, NO HAGAS UN CORTE TODAVÍA. Únelo con el siguiente tema relacionado para formar un segmento más largo que cumpla la condición de estar entre 5 y 20 minutos.
        3. Título descriptivo en el campo "topic" (Usa comillas simples ' si necesitas, NO dobles). Si uniste varios temas breves, pon un título que los abarque.
        
        FORMATO ESTRICTO:
        Retorna SOLO un JSON crudo sin formato markdown, como este:
        [ {{"start": 0.0, "end": 450.0, "topic": "Tema 1"}}, ... ]
        
        === TRANSCRIPCIÓN ===
        {content_text[:90000]}
        """
        gemini_contents = [prompt_segmentos]
        
    else:
        print("⏳ 1. Extrayendo audio de la secuencia activa con FFmpeg...")
        audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_segmentos.mp3")
        if os.path.exists(audio_out):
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
            print("❌ Error: API Key no configurada.")
            sys.exit(1)
            
        audio_file = await llm.upload_media(audio_out)
        print("⏳ 2.5. Esperando a que la IA procese el audio...")
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(3)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file
            
        print("🧠 3. Analizando transiciones usando AUDIO...")
        prompt_segmentos = f"""
        Analiza este audio con gran atención al detalle. Es un podcast de {dur_mins} minutos y {dur_secs} segundos.
        Tu tarea es dividir el video en un MÁXIMO de {num_segmentos} segmentos lógicos y coherentes.
        
        REGLA DE ORO PARA LOS CORTES:
        Identifica los cambios de tema o cuando un orador termina su idea. TODO CORTE (inicio de nuevo segmento) DEBE hacerse EXACTAMENTE cuando un orador ha terminado de hablar y el siguiente va a comenzar, o cuando el Host hace una nueva pregunta.
        CRÍTICO Y OBLIGATORIO: NUNCA CORTES A MITAD DE UNA FRASE O PALABRA. El orador anterior debe terminar completamente su idea, y el orador nuevo debe comenzar en el nuevo segmento sin estar cortado. Los oradores siempre deben estar completos en su respectivo segmento.
        MUY IMPORTANTE: En el tiempo de inicio (start) del nuevo segmento, NUNCA cortes exactamente en el milisegundo de la primera palabra. Debes RESTARLE aproximadamente 1 segundo de silencio previo a la marca de tiempo donde inicia la palabra, para garantizar que la respiración y la frase completa no se corten.
        
        REGLA DE DURACIÓN DE SEGMENTOS (5 A 20 MINUTOS):
        1. Cada segmento que generes DEBE DURAR ENTRE 5 MINUTOS (300 segundos) y 20 MINUTOS (1200 segundos).
        2. Si notas un cambio de tema, pero el fragmento actual lleva menos de 5 minutos, NO HAGAS UN CORTE TODAVÍA. Únelo con el siguiente tema relacionado para formar un segmento más largo que cumpla la condición de estar entre 5 y 20 minutos.
        3. Título descriptivo en el campo "topic" (Usa comillas simples ' si necesitas, NO dobles). Si uniste varios temas breves, pon un título que los abarque.
        
        FORMATO ESTRICTO:
        Retorna SOLO un JSON crudo sin formato markdown, como este:
        [ {{"start": 0.0, "end": 450.0, "topic": "Tema 1"}}, ... ]
        """
        gemini_contents = [audio_file, prompt_segmentos]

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
            raw_json = extract_json(text)
        except json.JSONDecodeError as e:
            print(f"❌ Error al decodificar la IA (JSON corrupto): {e}")
            sys.exit(1)
        
        optimized = optimize_segments(raw_json, dur, num_segmentos, is_custom_count)
        
        for seg in optimized:
            seg["start"] = round(seg["start"] + inPoint, 2)
            seg["end"] = round(seg["end"] + inPoint, 2)
            
        print(f"\n✅ ¡Análisis completado!")
        print(f"🎬 Segmentos detectados ({len(optimized)} totales):")
        for i, seg in enumerate(optimized):
            seg_dur = seg['end'] - seg['start']
            dur_m = int(seg_dur // 60)
            dur_s = int(seg_dur % 60)
            print(f"   ✂️ Segmento {i+1} [{dur_m:02d}:{dur_s:02d}]: {seg['topic']} (Corte en {seg['start']}s)")
            
        emit_jsx("createSegmentsSequence", ruta, json.dumps(optimized))
        
    except Exception as e:
        print(f"❌ Error general: {e}")
    finally:
        if not use_text:
            try: os.remove(audio_out)
            except: pass

