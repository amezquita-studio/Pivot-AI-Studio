# modules/action_diarize.py — Separación automática de oradores con IA (Audio → Cortes + Colores)
import os
import time
import sys
import json
import asyncio
import subprocess
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json


async def handle_diarize(ruta, info):
    """Analiza el audio con Gemini, identifica oradores y envía cortes + colores a Premiere."""
    print(f"🗣️ Iniciando análisis de oradores para '{info['name']}'.")

    audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_diarize.mp3")

    if os.path.exists(audio_out):
        try: os.remove(audio_out)
        except: pass

    # 1. Extraer audio
    print("⏳ 1. Extrayendo audio...")
    cmd = [FFMPEG_PATH, "-i", ruta, "-vn", "-acodec", "libmp3lame", "-b:a", "128k", "-y", audio_out]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except Exception as e:
        print(f"❌ Error al extraer audio: {e}")
        sys.exit(1)

    # 2. Subir a Gemini
    print("⏳ 2. Analizando audio con Gemini 2.5 Flash...")
    if not llm.ready():
        print("❌ Error: API Key de Gemini no configurada.")
        sys.exit(1)
    # v1.1.0: separar oradores necesita escuchar las voces; Claude/ChatGPT solo verían texto
    # y se inventarían los cambios de orador.
    if llm.provider() != "gemini":
        print("❌ Separar oradores necesita Gemini (escucha las voces). Elige Gemini en el desplegable o añade su llave.")
        sys.exit(1)

    try:
        audio_file = await llm.upload_media(audio_out)
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(2)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file

        prompt_diarize = """
        Analiza este audio con EXTREMA PRECISIÓN. Tu tarea es identificar cada vez que cambia el orador.

        REGLAS DE ORO:
        1. NO permitas que dos personas hablen en el mismo segmento. Si hay un cambio, corta inmediatamente.
        2. Identifica Speaker_1, Speaker_2, etc.
        3. Registra inicio y fin con 2 decimales de precisión (ej: 10.25, 12.80).
        4. No dejes NINGÚN hueco. El fin de un segmento debe ser el inicio del siguiente exactamente.
        5. Si hay una interrupción corta (una risa, un "sí", "claro"), crea un segmento pequeño.

        Retorna un JSON con este formato:
        {
            "speakers": ["Speaker_1", "Speaker_2", "Speaker_3"],
            "segments": [
                {"speaker": "Speaker_1", "start": 0.00, "end": 10.25},
                {"speaker": "Speaker_2", "start": 10.25, "end": 11.50},
                {"speaker": "Speaker_1", "start": 11.50, "end": 25.00}
            ]
        }
        """

        from google.genai import types
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=[audio_file, prompt_diarize],
            config=types.GenerateContentConfig(response_mime_type='application/json')
        )

        diarize_data = extract_json(response.text)
        speakers = diarize_data.get("speakers", [])
        segments = diarize_data.get("segments", [])

        if not segments:
            print("❌ No se detectaron segmentos.")
            return

        # Colores de etiqueta de Premiere Pro (índices reales del programa):
        # 0=Violet, 1=Iris, 2=Caribbean, 3=Lavender, 4=Cerulean,
        # 5=Forest, 6=Rose, 7=Mango, 8=Purple, 9=Blue,
        # 10=Teal, 11=Magenta, 12=Tan, 13=Green, 14=Brown, 15=Yellow
        color_palette = [11, 4, 15, 10, 7, 6, 2, 3, 8, 9, 0, 1, 13, 14]
        speaker_colors = {}
        for i, sp in enumerate(speakers):
            speaker_colors[sp] = color_palette[i % len(color_palette)]

        # Añadir color a cada segmento
        for seg in segments:
            seg["color"] = int(speaker_colors.get(seg["speaker"], 0))

        # Contar intervenciones
        speaker_counts = {}
        for seg in segments:
            sp = seg["speaker"]
            speaker_counts[sp] = speaker_counts.get(sp, 0) + 1

        color_names = {11: "Magenta", 4: "Cerulean", 15: "Yellow", 10: "Teal", 7: "Mango", 6: "Rose"}
        print(f"\n✅ ¡Identifiqué {len(speakers)} oradores con {len(segments)} segmentos!")
        for sp in speakers:
            c_code = speaker_colors[sp]
            c_name = color_names.get(c_code, f"Label {c_code}")
            count = speaker_counts.get(sp, 0)
            print(f"   🎤 {sp} -> {c_name} ({count} intervenciones)")

        print("\n🎬 Aplicando cortes y colores en Premiere...")
        emit_jsx("diarizeSpeakers", ruta, json.dumps(diarize_data))

    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        try: os.remove(audio_out)
        except: pass

