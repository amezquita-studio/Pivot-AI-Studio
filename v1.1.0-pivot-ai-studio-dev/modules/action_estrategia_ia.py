# modules/action_estrategia_ia.py — Estrategia IA basada en el audio del video actual
import os
import time
import sys
import json
import asyncio
import subprocess
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json

async def handle_estrategia_ia(ruta, info, selected_model):
    """Analiza el audio del video actual y genera marcadores con sugerencias de edición."""
    print(f"✨ Iniciando análisis de Estrategia IA para '{info['name']}'.")

    audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_estrategia.mp3")

    if os.path.exists(audio_out):
        try: os.remove(audio_out)
        except: pass

    # 1. Extraer audio
    print("⏳ 1. Extrayendo audio para analizar...")
    
    inPoint = float(info.get("inPoint", 0))
    dur_val = info.get("duration")
    dur = float(dur_val) if dur_val is not None else 300.0
    
    cmd = [FFMPEG_PATH, "-ss", str(inPoint), "-t", str(dur), "-i", ruta, "-vn", "-acodec", "libmp3lame", "-b:a", "128k", "-y", audio_out]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except Exception as e:
        print(f"❌ Error al extraer audio: {e}")
        sys.exit(1)

    # 2. Subir a Gemini
    print("⏳ 2. Subiendo audio a Gemini 2.5 Flash para buscar oportunidades de edición...")
    if not llm.ready():
        print("❌ Error: API Key de Gemini no configurada.")
        sys.exit(1)

    try:
        audio_file = await llm.upload_media(audio_out)
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(2)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file

        if audio_file.state.name == "FAILED":
            print("❌ Error al procesar el audio en Gemini.")
            sys.exit(1)

        try:
            dur_val = info.get("duration")
            dur = float(dur_val) if dur_val is not None else 300.0
            dur_mins = int(dur // 60)
            dur_secs = int(dur % 60)
        except:
            dur = 300.0
            dur_mins = 5
            dur_secs = 0

        print(f"     [DEBUG] Sequence Duration: {dur}s ({dur_mins}m {dur_secs}s). inPoint: {inPoint}s")

        prompt_estrategia = f"""
        Eres un Director Creativo y Master Editor de YouTube.
        Analiza detalladamente todo el contenido de este audio. Tu objetivo es encontrar los momentos clave donde una decisión visual de edición mejorará la narrativa, la retención y el impacto.
        
        ATENCIÓN: La duración total de este video es de exactamente {dur_mins} minutos y {dur_secs} segundos ({dur} segundos en total). 
        BAJO NINGUNA CIRCUNSTANCIA puedes sugerir un marcador (campo 'time') que sea mayor a {dur}. Todo marcador debe ocurrir DENTRO del audio.
        
        Debes hacer sugerencias altamente específicas, atadas al SEGUNDO EXACTO en el que ocurren en el audio. El campo 'time' DEBE SER un string con el formato "mm:ss" (por ejemplo, si ocurre en el minuto 4:17, el time debe ser "04:17").
        Ejemplos obligatorios del tipo de sugerencias que busco:
        - "Aquí estás hablando de [personaje/famoso], coloca una imagen o video de apoyo de esta persona."
        - "Aquí mencionas un producto/marca, pon el logo en pantalla con un sonido de pop."
        - "La voz sube de intensidad y haces una revelación importante -> Haz un Zoom-In dramático a tu cara."
        - "Hay un momento de silencio o transición -> Sugiere un cambio de plano (B-roll) para resetear la atención."
        - "Das un dato curioso o cifra -> Pon un gráfico o texto grande en la pantalla."
        
        Retorna ÚNICAMENTE un JSON estricto con el siguiente formato, representando "marcadores" (etiquetas) que se añadirán a la línea de tiempo de Premiere:
        {{
            "markers": [
                {{
                    "time": "00:15",
                    "title": "(IA) Imagen de apoyo",
                    "comments": "Aquí mencionas a Elon Musk, coloca una imagen de él en pantalla para contextualizar.",
                    "color": 6
                }},
                {{
                    "time": "05:00",
                    "title": "(IA) Zoom In + Texto",
                    "comments": "Revelas un dato impactante sobre tus ventas. Haz un acercamiento y pon el porcentaje en texto grande.",
                    "color": 1
                }}
            ]
        }}
        
        Colores de marcador: 0=Verde, 1=Rojo, 2=Morado, 3=Naranja, 4=Amarillo, 5=Blanco, 6=Azul, 7=Cyan.
        No incluyas markdown, solo el JSON raw. Genera de 5 a 12 marcadores MUY creativos y accionables.
        """

        from google.genai import types
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=[audio_file, prompt_estrategia],
            config=types.GenerateContentConfig(response_mime_type='application/json')
        )

        parsed_json = extract_json(response.text)
        raw_markers = parsed_json.get("markers", [])
        
        # Convertir mm:ss a segundos flotantes y filtrar los que se pasen de la duración
        valid_markers = []
        for m in raw_markers:
            time_str = str(m.get("time", "00:00"))
            try:
                if ":" in time_str:
                    parts = time_str.split(":")
                    if len(parts) == 3: # hh:mm:ss
                        calc_time = float(parts[0])*3600 + float(parts[1])*60 + float(parts[2])
                    else: # mm:ss
                        calc_time = float(parts[0])*60 + float(parts[1])
                else:
                    calc_time = float(time_str)
            except:
                calc_time = 0.0
            
            # Solo añadir si está dentro del límite
            if calc_time <= dur:
                m["time"] = calc_time
                valid_markers.append(m)

        if not valid_markers:
            print("❌ No se pudieron generar sugerencias (o todas estaban fuera de tiempo).")
            return

        print(f"\n✅ ¡He generado {len(valid_markers)} sugerencias de edición basadas en tu audio!")
        for m in valid_markers:
            print(f"   📌 {m.get('time', 0)}s: {m.get('title', '')}")

        print("\n🎬 Añadiendo marcadores en Premiere...")
        emit_jsx("addMarkers", json.dumps({"markers": valid_markers}))

    except Exception as e:
        print(f"❌ Error con IA: {e}")
    finally:
        try: os.remove(audio_out)
        except: pass

