import os
import subprocess
import urllib.request
import zipfile
import json
import httpx
import time

BRIDGE_URL = "http://127.0.0.1:" + __import__("os").getenv("PIVOT_BRIDGE_PORT", "3200")
def _pivot_token():
    import os
    t = os.getenv("PIVOT_BRIDGE_TOKEN", "").strip()
    if t: return t
    try:
        return open(os.path.join(os.path.expanduser("~"), ".pivot", "bridge_token"), encoding="utf-8").read().strip()
    except OSError:
        return ""
PIVOT_HEADERS = {"X-Pivot-Token": _pivot_token()}

# ==============================================================================
# CONFIGURACIÓN DE INTELIGENCIA ARTIFICIAL
# ==============================================================================
import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv(_os.path.join(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))), ".env"))
except Exception:
    pass
HF_TOKEN = _os.getenv("HF_TOKEN", "")
# ==============================================================================

def descargar_ffmpeg():
    cache_dir = os.path.join(os.path.expanduser("~"), ".davinci_cache")
    os.makedirs(cache_dir, exist_ok=True)
    ffmpeg_exe = os.path.join(cache_dir, "ffmpeg.exe")
    
    if not os.path.exists(ffmpeg_exe):
        url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
        zip_path = os.path.join(cache_dir, "ffmpeg.zip")
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.namelist():
                if member.endswith("ffmpeg.exe"):
                    source = zip_ref.open(member)
                    target = open(ffmpeg_exe, "wb")
                    with source, target:
                        target.write(source.read())
                    break
        os.remove(zip_path)
    return ffmpeg_exe

async def get_active_clip_info():
    """ Obtiene info del clip activo en V1 de Premiere. """
    jsx_script = """
    (function(){
        try {
            var seq = app.project.activeSequence;
            if (!seq) return {error: "No hay secuencia activa"};
            
            var videoTracks = seq.videoTracks;
            if (!videoTracks || videoTracks.numTracks === 0) return {error: "La secuencia no tiene pistas de video"};
            var track = videoTracks[0];
            if (!track || track.clips.numItems === 0) return {error: "No hay clips en V1"};
            
            var targetClip = track.clips[0];
            var projItem = targetClip.projectItem;
            
            function resolveMediaPath(pItem) {
                if (pItem.isSequence()) {
                    var innerSeq = undefined;
                    for (var i = 0; i < app.project.sequences.numSequences; i++) {
                        if (app.project.sequences[i].sequenceID === pItem.nodeId || app.project.sequences[i].name === pItem.name) {
                            innerSeq = app.project.sequences[i];
                            break;
                        }
                    }
                    if (innerSeq) {
                        if (innerSeq.videoTracks && innerSeq.videoTracks.numTracks > 0 && innerSeq.videoTracks[0].clips.numItems > 0) {
                            return resolveMediaPath(innerSeq.videoTracks[0].clips[0].projectItem);
                        } else if (innerSeq.audioTracks && innerSeq.audioTracks.numTracks > 0 && innerSeq.audioTracks[0].clips.numItems > 0) {
                            return resolveMediaPath(innerSeq.audioTracks[0].clips[0].projectItem);
                        }
                    }
                    return "";
                }
                return pItem.getMediaPath() || "";
            }
            
            return {
                name: projItem.name,
                path: resolveMediaPath(projItem),
                duration: targetClip.duration.seconds,
                fps: 254016000000 / seq.timebase
            };
        } catch(e) { return {error: e.message}; }
    })();
    """
    wrapper = f"JSON.stringify(eval({json.dumps(jsx_script)}))"
    async with httpx.AsyncClient() as client:
        res = await client.post(f"{BRIDGE_URL}/execute", headers=PIVOT_HEADERS, json={"script": wrapper})
        result = json.loads(res.json()["result"])
        if "error" in result: raise Exception(result["error"])
        return result

async def insert_diarization_to_premiere(clip_path, secuencia_cortes, new_sequence_name):
    """
    secuencia_cortes format: [{"start": 0.0, "end": 2.0, "speaker": "SPEAKER_00"}, ...]
    """
    jsx_script = f"""
    (function(){{
        try {{
            var proj = app.project;
            var targetItem = null;
            function searchBin(bin) {{
                for (var i = 0; i < bin.children.numItems; i++) {{
                    var item = bin.children[i];
                    if (item.type === ProjectItemType.CLIP && item.getMediaPath() === {json.dumps(clip_path)}) {{
                        targetItem = item; return;
                    }} else if (item.type === ProjectItemType.BIN) searchBin(item);
                }}
            }}
            searchBin(proj.rootItem);
            
            if (!targetItem) return {{error: "No se encontró el clip en el Project Panel."}};
            
            var newSeq = proj.createNewSequenceFromClips({json.dumps(new_sequence_name)}, [targetItem], proj.rootItem);
            
            proj.openSequence(newSeq);
            app.enableQE();
            try {{
                var qeSeq = qe.project.getActiveSequence();
                if (qeSeq) {{
                    var vTrack = qeSeq.getVideoTrackAt(0);
                    if (vTrack && vTrack.numItems > 0) vTrack.getItemAt(0).remove();
                    
                    var aTrack = qeSeq.getAudioTrackAt(0);
                    if (aTrack && aTrack.numItems > 0) aTrack.getItemAt(0).remove();
                }}
            }} catch(eq) {{ }}
            
            var track = newSeq.videoTracks[0];
            
            var cortes = {json.dumps(secuencia_cortes)};
            var currentTime = 0; // en segundos
            
            /* v1.1.0: beginUndoGroup es de After Effects, no existe en Premiere */ 
            for(var i = 0; i < cortes.length; i++) {{
                var corte = cortes[i];
                targetItem.setInPoint(corte.start, 4);
                targetItem.setOutPoint(corte.end, 4);
                
                track.insertClip(targetItem, currentTime); /* v1.1.0: segundos como número, no "12.5s" */
                
                // Mover al final del corte
                currentTime += (corte.end - corte.start);
                
                // Renombrar el clip en la secuencia para identificar al hablante
                var index = track.clips.numItems - 1;
                if (index >= 0) {{
                    var inserted = track.clips[index];
                    var name = corte.speaker ? corte.speaker : "Silencio";
                    inserted.name = name;
                }}
            }}
            /* endUndoGroup eliminado */
            
            return {{success: true, inserted: cortes.length}};
        }} catch(e) {{ return {{error: "JSX Exception: " + e.message}}; }}
    }})();
    """
    wrapper = f"JSON.stringify(eval({json.dumps(jsx_script)}))"
    async with httpx.AsyncClient(timeout=300.0) as client:
        res = await client.post(f"{BRIDGE_URL}/execute", headers=PIVOT_HEADERS, json={"script": wrapper})
        result = json.loads(res.json()["result"])
        if "error" in result: raise Exception(result["error"])
        return result

async def run_diarization(padding_frames=5):
    """
    Función orquestadora de separación de voces por IA para MCP.
    """
    info = await get_active_clip_info()
    ruta_archivo = info["path"]
    fps = float(info["fps"]) if info.get("fps") else 30.0
    padding_sec = padding_frames / fps
    clip_name = info["name"]

    try:
        from pyannote.audio import Pipeline
        import torch
        import wave
        import numpy as np
    except ImportError as e:
        return {"status": "error", "message": f"Falta librería para usar Pyannote Diarization: {str(e)}. (pip install pyannote.audio torch)"}

    ffmpeg_exe = descargar_ffmpeg()
    
    wav_temporal = os.path.join(os.path.expanduser("~"), ".davinci_cache", "temp_diarization.wav")
    if os.path.exists(wav_temporal):
        os.remove(wav_temporal)

    # Convertir a 16kHz mono (requisito de la IA)
    cmd_extract = [ffmpeg_exe, "-i", ruta_archivo, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_temporal]
    subprocess.run(cmd_extract, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if not os.path.exists(wav_temporal):
        return {"status": "error", "message": "No se pudo extraer el audio del clip para analizarlo."}

    try:
        pipeline = Pipeline.from_pretrained("pyannote/speaker-diarization-3.1", token=HF_TOKEN)
        
        with wave.open(wav_temporal, 'rb') as wf:
            sr = wf.getframerate()
            n_ch = wf.getnchannels()
            raw_frames = wf.readframes(wf.getnframes())

        arr = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
        arr = arr.reshape(n_ch, -1) if n_ch > 1 else arr.reshape(1, -1)
        waveform_tensor = torch.tensor(arr)

        diarization = pipeline({"waveform": waveform_tensor, "sample_rate": sr})
        
        turnos = []
        locutores = {}
        contador = 0
        
        for speech_turn, _, speaker in diarization.itertracks(yield_label=True):
            if speaker not in locutores:
                contador += 1
                locutores[speaker] = f"Locutor {contador}"
                
            turnos.append({
                "speaker": locutores[speaker],
                "start": max(0.0, speech_turn.start - padding_sec),
                "end": speech_turn.end + padding_sec
            })
            
    except Exception as e:
        if os.path.exists(wav_temporal): os.remove(wav_temporal)
        return {"status": "error", "message": f"Error procesando la IA: {str(e)}"}

    if os.path.exists(wav_temporal):
        os.remove(wav_temporal)

    if not turnos:
        return {"status": "warning", "message": "No se detectaron voces en el audio."}

    # Fusionar turnos solapados y generar la línea de tiempo completa
    cortes = sorted(turnos, key=lambda x: x["start"])
    secuencia_final = []
    cursor = 0.0
    duracion_total = float(info["duration"])
    
    for t in cortes:
        if t["start"] > cursor:
            secuencia_final.append({"start": cursor, "end": t["start"], "speaker": None})
            
        inicio_real = max(cursor, t["start"])
        if t["end"] > inicio_real:
            secuencia_final.append({"start": inicio_real, "end": t["end"], "speaker": t["speaker"]})
            cursor = t["end"]
            
    if cursor < duracion_total:
        secuencia_final.append({"start": cursor, "end": duracion_total, "speaker": None})

    seq_name = f"Diarizado {time.strftime('%H%M%S')}"
    res = await insert_diarization_to_premiere(ruta_archivo, secuencia_final, seq_name)

    return {
        "status": "success",
        "message": f"Diarización completada. {len(locutores)} locutores encontrados. Secuencia creada: '{seq_name}'",
        "speakers": locutores
    }

