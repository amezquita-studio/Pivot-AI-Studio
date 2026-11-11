# modules/action_reels.py — Extracción automática de Reels con IA
import os
import time
import sys
import json
import asyncio
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
from modules.config import gemini_client, FFMPEG_PATH
from modules import llm  # v1.1.0: multi IA
from modules.utils import emit_jsx, extract_json, read_text_file

async def handle_reels(ruta, info, use_text=False):
    """Extrae los mejores momentos de un video para crear Reels verticales."""
    seq_name = info.get('seqName', info.get('name', 'Video'))
    print(f"📱 Preparando extracción de Reels para '{seq_name}'.")
    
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
    num_reels = 15
    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            with open(vars_file, "r") as f:
                iv = json.load(f)
                try:
                    num_reels = max(1, min(30, int(iv.get("count") or 15)))
                except (TypeError, ValueError):
                    num_reels = 15
                # clear it so it doesn't affect future runs
                try: os.remove(vars_file) 
                except: pass
    except Exception as e:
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
            
        print("🧠 3. Analizando los momentos más impactantes con la IA usando el TEXTO...")
        prompt_reels = f"""
        A continuación tienes la transcripción de un video largo cuya duración es de {dur_mins} minutos y {dur_secs} segundos.
        Tu tarea es identificar EXACTAMENTE {num_reels} MOMENTOS MÁS IMPACTANTES, virales y enganchadores para crear videos cortos para TikTok/Reels/Shorts.
        
        FILOSOFÍA DEL CORTE POR TEXTO:
        Como estás trabajando con texto (sin audio), NO puedes detectar silencios ni titubeos con precisión.
        Por lo tanto, tu trabajo es SELECCIONAR las {num_reels} IDEAS COMPLETAS más potentes del video.
        El editor humano luego hará los ajustes finos (quitar silencios, titubeos) en ~2 minutos.
        
        REGLAS ESTRICTAS:
        1. Cada Reel debe ser UN SOLO fragmento continuo que contenga UNA IDEA COMPLETA.
        2. Duración ideal de cada fragmento: entre 60 y 90 segundos (máximo 1:30).
        3. NUNCA cortes a mitad de una oración o idea. El fragmento debe empezar con una frase que enganche y terminar cuando la idea se cierra naturalmente.
        4. Prioriza momentos que generen máximo impacto: datos curiosos, revelaciones, frases emotivas, opiniones fuertes, controversias, anécdotas.
        5. NO hagas jump cuts ni fragmentos múltiples. Un Reel = 1 fragmento continuo con una idea completa.
        6. Para el tiempo "start", resta aproximadamente 1 segundo de la marca de tiempo de la primera palabra para no cortar la respiración.
        7. Ordena los reels del MÁS impactante al MENOS impactante.
        
        DISTRIBUCIÓN OBLIGATORIA:
        - Los {num_reels} Reels deben estar ESPARCIDOS por TODO el video, desde el inicio hasta el final.
        - NO concentres todos los Reels en los primeros minutos. Busca momentos impactantes en TODAS las secciones del video.
        - Asegúrate de cubrir al menos: el primer tercio, el tercio medio y el último tercio del video.
        - OBLIGATORIO: Genera EXACTAMENTE {num_reels} reels. Si generas menos, es un ERROR.
        
        Debes retornar los tiempos EXACTOS usando el formato con decimales "mm:ss.d" (ejemplo: "04:17.5" para 4 minutos y 17.5 segundos). Utiliza los tiempos reportados en la transcripción.
        BAJO NINGUNA CIRCUNSTANCIA uses tiempos mayores a {dur_mins}:{dur_secs:02d}.

        Retorna ÚNICAMENTE un JSON estricto con el siguiente formato:
        [
            {{
                "reel_id": 1,
                "fragments": [
                    {{"start": "02:15.0", "end": "03:42.5"}}
                ]
            }},
            ...
        ]
        No incluyas markdown, solo el JSON raw. Debes generar exactamente {num_reels} reels. Cada reel tiene UN SOLO fragmento. HAZ LOS {num_reels} DE UNA SOLA VEZ.
        
        === TRANSCRIPCIÓN ===
        {content_text[:90000]}
        """
        gemini_contents = [prompt_reels]
        
    else:
        print("⏳ 1. Extrayendo audio rápido con FFmpeg...")
        audio_out = os.path.join(os.path.dirname(ruta), "audio_temp_reels.mp3")
        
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
            print("❌ Error: API Key de Gemini no configurada.")
            sys.exit(1)
            
        audio_file = await llm.upload_media(audio_out)
        
        print("⏳ 2.5. Esperando a que Gemini procese el audio...")
        _gemini_wait_start = time.time()  # v1.1.0: límite de espera
        while audio_file.state.name == "PROCESSING":
            if time.time() - _gemini_wait_start > 600:
                raise TimeoutError("Gemini tardó más de 10 minutos procesando el audio. Inténtalo de nuevo.")
            await asyncio.sleep(3)
            audio_file = await gemini_client.aio.files.get(name=audio_file.name) if not isinstance(audio_file, llm.LocalMedia) else audio_file
            
        if audio_file.state.name == "FAILED":
            print("❌ Error: Gemini falló al procesar el archivo de audio.")
            sys.exit(1)
            
        print("🧠 3. Analizando los momentos virales con la IA usando AUDIO...")
        prompt_reels = f"""
        Analiza este audio cuidadosamente. Es de un video largo cuya duración es de {dur_mins} minutos y {dur_secs} segundos.
        Tu tarea es identificar los {num_reels} MOMENTOS MÁS IMPACTANTES, virales y enganchadores para crear videos cortos para TikTok/Reels/Shorts en formato vertical.
        
        FILOSOFÍA DEL CORTE POR AUDIO (QUEREMOS IMPACTO EXTREMO):
        Tu trabajo es SELECCIONAR los momentos MUY, MUY, MUY IMPACTANTES y dinámicos del video usando el AUDIO (detectando emociones, inflexiones y pausas).
        
        REGLAS ESTRICTAS DE EXTRACCIÓN:
        1. DURACIÓN: CADA REEL debe tener una duración TOTAL entre 30 segundos (mínimo) y 59 segundos (máximo).
        2. CORTES Y UNIONES: Elimina todo lo aburrido. Crea cortes llamativos, dinámicos y con contexto. NO cortes palabras a la mitad. Puedes unir partes para que conformen un Reel completo (por ejemplo: 5 seg + 8 seg + 10 seg + 7 seg = Reel). NO hagas cortes internos dentro de una parte buena si esa parte ya es atractiva, pero une diferentes partes atractivas hasta superar los 30 segundos.
        3. VARIEDAD Y SEPARACIÓN: TODOS los {num_reels} Reels deben ser completamente DIFERENTES, sacados de todo el video, y NO REPETIRSE ni duplicarse. LA SEPARACIÓN ENTRE REELS DEBE SER DE AL MENOS 1 MINUTO OBLIGATORIAMENTE.
        4. COHERENCIA: Los fragmentos unidos deben tener sentido y coherencia entre sí. El inicio y fin de cada fragmento debe ser limpio.
        5. PRIORIDAD ABSOLUTA: Datos curiosos, revelaciones y frases que enganchen.
        
        DISTRIBUCIÓN OBLIGATORIA:
        - Los {num_reels} Reels deben estar ESPARCIDOS por TODO el video, desde el inicio hasta el final.
        - NO concentres todos los Reels en los primeros minutos. Busca momentos impactantes en TODAS las secciones del audio.
        - Asegúrate de cubrir al menos: el primer tercio, el tercio medio y el último tercio del video.
        - OBLIGATORIO: Genera EXACTAMENTE {num_reels} reels. Si generas menos, es un ERROR.

        Debes retornar los tiempos EXACTOS usando el formato con decimales "mm:ss.d".
        BAJO NINGUNA CIRCUNSTANCIA uses tiempos mayores a {dur_mins}:{dur_secs:02d}.

        Retorna ÚNICAMENTE un JSON estricto con el siguiente formato:
        [
            {{
                "reel_id": 1,
                "fragments": [
                    {{"start": "01:05.0", "end": "01:12.5"}},
                    {{"start": "01:15.0", "end": "01:25.0"}},
                    {{"start": "01:30.0", "end": "01:40.0"}}
                ]
            }},
            {{
                "reel_id": 2,
                "fragments": [
                    {{"start": "02:40.0", "end": "03:15.0"}}
                ]
            }},
            ...
        ]
        No incluyas markdown, solo el JSON raw. Debes generar exactamente {num_reels} reels. HAZ LOS {num_reels} REELS DE UNA SOLA VEZ.
        """
        gemini_contents = [audio_file, prompt_reels]
        
    try:
        from google.genai import types
        
        response = await llm.generate(model_hint='gemini-2.5-flash',
            contents=gemini_contents,
            config=types.GenerateContentConfig(
                max_output_tokens=16384,
                safety_settings=[
                    types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
                    types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE")
                ]
            )
        )
        
        text = response.text if response.text else ""
        if text:
            text = text.strip()
            if text.startswith("```json"): text = text[7:]
            if text.endswith("```"): text = text[:-3]
            text = text.strip()
        
        try:
            parsed_json = extract_json(text)
        except json.JSONDecodeError as e:
            print(f"⚠️ Aviso: La IA devolvió JSON incompleto o corrupto. Rescatando fragmentos...")
            parsed_json = []
            
        # Fallback de seguridad por si el JSON falló parcial o totalmente
        if not parsed_json or not isinstance(parsed_json, list):
            import re
            parsed_json = []
            reel_blocks = re.split(r'"reel_id"\s*:', text)[1:]
            for i, block in enumerate(reel_blocks):
                reel = {"reel_id": i + 1, "fragments": []}
                for match in re.finditer(r'"start"\s*:\s*"([^"]+)"\s*,\s*"end"\s*:\s*"([^"]+)"', block):
                    reel["fragments"].append({"start": match.group(1), "end": match.group(2)})
                if reel["fragments"]:
                    parsed_json.append(reel)

        
        def parse_mmss(time_str):
            try:
                time_str = str(time_str)
                if ":" in time_str:
                    parts = time_str.split(":")
                    if len(parts) == 3:
                        return float(parts[0])*3600 + float(parts[1])*60 + float(parts[2])
                    return float(parts[0])*60 + float(parts[1])
                return float(time_str)
            except:
                return 0.0

        total_valid_reels = []
        
        # Separación mínima entre reels: 45s para texto (fragmentos largos ya no se solapan),
        # 60s para audio (fragmentos cortos unidos)
        min_separation = 45.0 if use_text else 60.0
        
        for reel in parsed_json:
            if "fragments" in reel:
                valid_fragments = []
                for frag in reel["fragments"]:
                    s = parse_mmss(frag.get("start", "00:00"))
                    e = parse_mmss(frag.get("end", "00:00"))
                    
                    s_pad = max(0.0, s - 0.1)
                    e_pad = e + 0.25
                    
                    if s_pad < e_pad and s_pad <= dur:
                        real_s = round(s_pad + inPoint, 2)
                        real_e = round(min(e_pad, dur) + inPoint, 2)
                        valid_fragments.append({"start": real_s, "end": real_e})
                
                # TEXTO: forzar un solo fragmento continuo (sin cortes internos)
                if use_text and len(valid_fragments) > 1:
                    # Unir todo en un solo fragmento continuo desde el start más bajo al end más alto
                    all_starts = [f["start"] for f in valid_fragments]
                    all_ends = [f["end"] for f in valid_fragments]
                    valid_fragments = [{"start": min(all_starts), "end": max(all_ends)}]
                
                if valid_fragments:
                    # ANTI-DUPLICATE: verificar separación mínima
                    conflict = False
                    s_first = valid_fragments[0]["start"]
                    for existing_reel in total_valid_reels:
                        e_s = existing_reel["fragments"][0]["start"]
                        if abs(s_first - e_s) < min_separation:
                            conflict = True
                            break
                    
                    if conflict:
                        continue
                        
                    reel["fragments"] = valid_fragments
                    reel["reel_id"] = len(total_valid_reels) + 1
                    total_valid_reels.append(reel)
                    
                    if len(total_valid_reels) >= num_reels:
                        break

        # SALVAVIDAS: Si la IA generó menos de {num_reels}, distribuir los faltantes
        # UNIFORMEMENTE por todo el video (NO secuencialmente desde el inicio).
        chosen_by_ai = len(total_valid_reels)
        # v1.1.0: solo se rellena si la IA eligió al menos uno (si no, sería todo inventado)
        if 0 < len(total_valid_reels) < num_reels:
            faltan = num_reels - len(total_valid_reels)
            
            # Calcular posiciones distribuidas uniformemente por TODO el video
            step = dur / (faltan + 1)
            candidate_positions = [step * i for i in range(1, faltan + 1)]
            
            for pos in candidate_positions:
                if len(total_valid_reels) >= num_reels:
                    break
                
                # Verificar que no haya conflicto con reels ya existentes
                conflict = False
                for r in total_valid_reels:
                    e_s = r["fragments"][0]["start"] - inPoint
                    if abs(pos - e_s) < 30.0:
                        conflict = True
                        break
                
                # Si hay conflicto, intentar desplazar la posición
                if conflict:
                    for offset in [25, -25, 45, -45, 65, -65]:
                        alt_pos = pos + offset
                        if alt_pos < 0 or alt_pos + 30 > dur:
                            continue
                        alt_conflict = False
                        for r in total_valid_reels:
                            e_s = r["fragments"][0]["start"] - inPoint
                            if abs(alt_pos - e_s) < 30.0:
                                alt_conflict = True
                                break
                        if not alt_conflict:
                            pos = alt_pos
                            conflict = False
                            break
                
                if not conflict and pos >= 0 and pos + 30 <= dur:
                    if use_text:
                        # TEXTO: UN SOLO fragmento continuo de ~75s
                        s1 = pos
                        e1 = min(s1 + 75.0, dur)
                        reel = {
                            "reel_id": len(total_valid_reels) + 1,
                            "fragments": [
                                {"start": round(max(0.0, s1) + inPoint, 2), "end": round(max(0.1, e1) + inPoint, 2)}
                            ]
                        }
                    else:
                        # AUDIO: múltiples fragmentos cortos unidos
                        s1 = pos
                        e1 = min(s1 + 10.0, dur - 2.0)
                        s2 = min(e1 + 2.0, dur - 1.0)
                        e2 = min(s2 + 12.0, dur - 0.5)
                        s3 = min(e2 + 1.5, dur - 0.2)
                        e3 = min(s3 + 9.0, dur)
                        reel = {
                            "reel_id": len(total_valid_reels) + 1,
                            "fragments": [
                                {"start": round(max(0.0, s1) + inPoint, 2), "end": round(max(0.1, e1) + inPoint, 2)},
                                {"start": round(max(0.0, s2) + inPoint, 2), "end": round(max(0.1, e2) + inPoint, 2)},
                                {"start": round(max(0.0, s3) + inPoint, 2), "end": round(max(0.1, e3) + inPoint, 2)}
                            ]
                        }
                    total_valid_reels.append(reel)

        if len(total_valid_reels) == 0:
            print("❌ Error Crítico: La IA no pudo extraer ningún Reel inteligible y el video es muy corto.")
            sys.exit(1)
            
        valid_reels = total_valid_reels[:num_reels]

        print(f"✅ ¡He extraído {len(valid_reels)} Reels de todo el video!")
        if chosen_by_ai < len(valid_reels):
            print(f"⚠️ La IA eligió {chosen_by_ai}; los otros {len(valid_reels) - chosen_by_ai} se repartieron automáticamente por el video. Revísalos.")
        print("🎬 Enviando instrucciones de corte a Premiere...")
        
        payload = {
            "hooks": valid_reels,
            "gap_seconds": 60
        }
        emit_jsx("createVerticalReels", ruta, json.dumps(payload))
        
    except Exception as e:
        print(f"❌ Error con Gemini: {e}")
    finally:
        if not use_text:
            try: os.remove(audio_out)
            except: pass

