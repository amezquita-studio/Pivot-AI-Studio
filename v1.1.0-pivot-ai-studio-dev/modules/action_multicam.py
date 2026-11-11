import sys
import os
import json
import base64
import urllib.parse
import re
from modules.bridge import jsx_eval
from modules.utils import load_transcript_arg, parse_time as _parse_time_common

def parse_time(t_str, fps=30):
    # v1.1.0: usa el parser común. "HH:MM:SS.mmm" = milisegundos, "HH:MM:SS:FF" = fotogramas.
    v = _parse_time_common(t_str, fps)
    return v if v is not None else 0.0

def parse_transcription(text, fps=30):
    cuts = []
    lines = text.strip().split('\n')
    
    import csv
    try:
        dialect = csv.Sniffer().sniff(text[:1024]) if len(text) > 100 else csv.excel
        reader = csv.reader(lines, dialect)
    except:
        reader = csv.reader(lines)
        
    header = None
    speaker_idx = -1
    in_idx = -1
    out_idx = -1
    
    for row in reader:
        if not row: continue
        if not header:
            header_lower = [str(c).lower() for c in row]
            if any("speaker" in c or "orador" in c for c in header_lower):
                header = row
                for i, c in enumerate(header_lower):
                    if "speaker" in c or "orador" in c: speaker_idx = i
                    elif "in" == c or "entrada" in c or "inicio" in c: in_idx = i
                    elif "out" == c or "salida" in c or "fin" in c: out_idx = i
                continue
                
        if header and len(row) > max(speaker_idx, in_idx, out_idx) and speaker_idx != -1 and in_idx != -1 and out_idx != -1:
            spk = row[speaker_idx].strip()
            t_in = parse_time(row[in_idx].strip(), fps)
            t_out = parse_time(row[out_idx].strip(), fps)
            
            match = re.search(r'\d+', spk)
            spk_num = int(match.group()) if match else 1
            cuts.append({"speaker": spk_num, "start": t_in, "end": t_out})
            
    if not cuts:
        # Fallback regex
        for line in lines:
            spk_match = re.search(r'(Speaker|Orador)\s*(\d+)', line, re.IGNORECASE)
            times = re.findall(r'\d{2}:\d{2}:\d{2}[:.]\d+', line)
            if not times:
                times = re.findall(r'\d{2}:\d{2}[:.]\d+', line)
            if spk_match and len(times) >= 2:
                spk_num = int(spk_match.group(2))
                cuts.append({"speaker": spk_num, "start": parse_time(times[0], fps), "end": parse_time(times[1], fps)})

    return cuts

async def handle_multicam(prompt, info):
    print("🎥 Iniciando Sincronización Multicámara Automática...")
    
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
    cuts = parse_transcription(text, fps)
    
    if not cuts:
        print("❌ Error: No se encontraron marcas de tiempo de oradores válidas en el archivo.")
        print("Asegúrate de exportar la transcripción de Premiere como CSV incluyendo Oradores (Speakers) y Tiempos (In/Out).")
        return
        
    max_spk = max([c["speaker"] for c in cuts])
    print(f"✅ Se encontraron cortes para {max_spk} oradores. Procesando secuencias...")
    
    payload = {
        "cuts": cuts,
        "max_tracks": max_spk
    }
    
    jsx = f"applyMulticamCuts({json.dumps(json.dumps(payload))});"
    
    result = await jsx_eval(jsx)
    if isinstance(result, dict) and "error" in result:
        print(f"❌ Error en Premiere: {result['error']}")
    else:
        print("✅ ¡Edición Multicámara completada con éxito! Revisa tu nueva secuencia.")
