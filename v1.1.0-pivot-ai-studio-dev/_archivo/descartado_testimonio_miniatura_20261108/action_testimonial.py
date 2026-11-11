import sys
import json
import base64
import urllib.parse
from modules.bridge import jsx_eval
from modules.utils import load_transcript_arg
from modules.action_multicam import parse_transcription

async def handle_testimonial(prompt, info):
    print("🎬 Iniciando Edición Dinámica de Testimonio...")
    
    parts = prompt.split(" ", 2)
    if len(parts) < 3:
        print("❌ Error: No se recibió el archivo de transcripción.")
        return
        
    try:
        text = load_transcript_arg(parts[2])
    except Exception as e:
        print(f"❌ Error al leer el archivo de transcripción: {e}")
        return
        
    fps = info.get("fps", 30.0)
    raw_segments = parse_transcription(text, fps)
    
    if not raw_segments:
        print("❌ Error: No se pudieron leer las oraciones de la transcripción.")
        return
        
    # Lógica Testimonio: Alternar entre pista 1 y pista 2
    # Cambiar de cámara cada ~5 a 10 segundos, pero siempre usando el FINAL de una oración para no cortar a la persona hablando.
    
    min_camera_time = 6.0
    current_speaker = 1 # 1 = Track 1, 2 = Track 2
    last_switch_time = 0.0
    
    final_cuts = []
    
    for seg in raw_segments:
        # Check if we should switch cameras at the END of this segment
        if seg["end"] - last_switch_time >= min_camera_time:
            final_cuts.append({
                "speaker": current_speaker,
                "start": last_switch_time,
                "end": seg["end"]
            })
            current_speaker = 2 if current_speaker == 1 else 1
            last_switch_time = seg["end"]
            
    if raw_segments and last_switch_time < raw_segments[-1]["end"]:
        final_cuts.append({
            "speaker": current_speaker,
            "start": last_switch_time,
            "end": raw_segments[-1]["end"]
        })
        
    print(f"✅ Se generaron {len(final_cuts)} cambios de cámara usando las pausas de la transcripción.")
    
    payload = {
        "cuts": final_cuts,
        "max_tracks": 2
    }
    
    jsx = f"applyMulticamCuts({json.dumps(json.dumps(payload))});"
    
    result = await jsx_eval(jsx)
    if isinstance(result, dict) and "error" in result:
        print(f"❌ Error en Premiere: {result['error']}")
    else:
        print("✅ ¡Testimonio editado con éxito! Revisa tu nueva secuencia para ver los cambios de cámara automáticos.")
