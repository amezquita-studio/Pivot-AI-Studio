import os
import asyncio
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

async def jsx_eval(script, timeout=10.0):
    wrapper = f"JSON.stringify(eval({json.dumps(script)}))"
    async with httpx.AsyncClient(timeout=timeout) as client:
        res = await client.post(f"{BRIDGE_URL}/execute", headers=PIVOT_HEADERS, json={"script": wrapper})
        data = res.json()
        if data.get("result") == "EvalScript error." or "error" in data:
            raise Exception(f"JSX Error: {data}")
        raw = data.get("result", "")
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw

async def get_clip_info():
    """Obtiene info del primer clip en V1 de la secuencia activa."""
    return await jsx_eval("""
    (function(){
        var seq = app.project.activeSequence;
        if (!seq) return {error: "No hay secuencia activa"};
        var videoTracks = seq.videoTracks;
        if (!videoTracks || videoTracks.numTracks === 0) return {error: "La secuencia no tiene pistas de video"};
        var track = videoTracks[0];
        if (!track || track.clips.numItems === 0) return {error: "No hay clips en V1"};
        var clip = track.clips[0];
        var item = clip.projectItem;
        
        // Limpiamos in/out points del origin media para asegurar que leemos la duracion real 
        item.clearInPoint();
        item.clearOutPoint();
        
        var ticks = seq.timebase;
        var fps = 254016000000 / ticks;
        
        // Obtenemos duracion a partir del mediapath usando ffmpeg/ffprobe despues en python si es necesario,
        // pero podemos intentarlo directamente a traves de ExtenScript:
        // Pero mas seguro: en ExtendScript no hay modo fiable de obtener duration de projectItem. 
        // usaremos el outPoint maximo despues de un clear!
        var dur_ticks = item.getOutPoint().ticks;
        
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
            seqName: seq.name,
            name: item.name,
            path: resolveMediaPath(item),
            clipDurationSec: item.getOutPoint().seconds,
            fps: fps
        };
    })();
    """)

async def insert_cuts(clip_path, segments_sec, seq_name, fps):
    """
    Usa createNewSequenceFromClips para evitar cuadros de diálogo (hereda los ajustes del video original),
    luego la limpia e inserta exactamente los fragmentos de voz calculados.
    """
    jsx = f"""
    (function(){{
        try {{
            var proj = app.project;
            var targetItem = null;
            function searchBin(bin) {{
                for (var i = 0; i < bin.children.numItems; i++) {{
                    var item = bin.children[i];
                    if (item.type === ProjectItemType.CLIP && item.getMediaPath() === {json.dumps(clip_path)}) {{
                        targetItem = item; return;
                    }} else if (item.type === ProjectItemType.BIN) {{ searchBin(item); }}
                }}
            }}
            searchBin(proj.rootItem);
            
            if (!targetItem) return {{error: "Clip no encontrado en el Root de Proyecto. Por favor asegurate de que esta importado."}};

            // Restaurar los puntos de entrada/salida del item de proyecto original en caso de que hayan quedado 
            // recortados por una ejecución anterior cancelada.
            targetItem.clearInPoint();
            targetItem.clearOutPoint();

            // 1. Duplicar la secuencia activa de manera nativa (esto garantiza 0 dialogos y copia exacta)
            var activeSeq = proj.activeSequence;
            if (!activeSeq) return {{error: "No hay secuencia activa para duplicar"}};
            
            var cloneSuccess = activeSeq.clone();
            if (!cloneSuccess) return {{error: "No se pudo duplicar la secuencia"}};
            
            // Encontrar la nueva copia
            var newSeq = null;
            for (var s = 0; s < proj.sequences.numSequences; s++) {{
                var sq = proj.sequences[s];
                if (sq.sequenceID !== activeSeq.sequenceID) {{
                    if (sq.name === activeSeq.name + " copia" || sq.name === activeSeq.name + " Copy" || sq.name.indexOf(activeSeq.name) !== -1) {{
                        newSeq = sq;
                    }}
                }}
            }}
            
            // Forzar buscar la ultima agregada por si cambia el idioma
            if (!newSeq) newSeq = proj.sequences[proj.sequences.numSequences - 1];
            
            if (!newSeq) return {{error: "No se encontro la nueva secuencia tras clonar"}};
            
            // Renombrar a lo que pidio el usuario
            newSeq.name = {json.dumps(seq_name)};
            proj.openSequence(newSeq.sequenceID || newSeq);
            
            // 2. Limpiarla por completo usando QE (ya que la crea con el clip original entero adentro)
            app.enableQE();
            var qeSeq = qe.project.getActiveSequence();
            if (qeSeq) {{
                for (var v = 0; v < qeSeq.numVideoTracks; v++) {{
                    var vTrack = qeSeq.getVideoTrackAt(v);
                    if (vTrack) {{ for(var c = vTrack.numItems - 1; c >= 0; c--) {{ try {{ vTrack.getItemAt(c).remove(false, false); }} catch(e){{}} }} }}
                }}
                for (var a = 0; a < qeSeq.numAudioTracks; a++) {{
                    var aTrack = qeSeq.getAudioTrackAt(a);
                    if (aTrack) {{ for(var c = aTrack.numItems - 1; c >= 0; c--) {{ try {{ aTrack.getItemAt(c).remove(false, false); }} catch(e){{}} }} }}
                }}
            }}

            // 3. Insertar los segmentos de la IA
            var track = newSeq.videoTracks[0];
            var segments = {json.dumps(segments_sec)};
            var currentTime = 0; // en segundos
            
            for (var i = 0; i < segments.length; i++) {{
                var seg = segments[i];
                var inSec = seg[0];
                var outSec = seg[1];
                var durSec = outSec - inSec;
                
                try {{
                    targetItem.setInPoint(inSec, 4);
                    targetItem.setOutPoint(outSec, 4);
                    track.insertClip(targetItem, currentTime); /* v1.1.0: segundos como número, no "12.5s" */
                    currentTime += durSec;
                }} catch(err) {{
                    targetItem.clearInPoint(); targetItem.clearOutPoint();
                    return {{error: "Loop failed " + i + " inSec=" + inSec + " outSec=" + outSec + ". " + err.message}};
                }}
            }}
            
            // Restaurar a la normalidad el ProjectItem despues de todos los cortes
            targetItem.clearInPoint();
            targetItem.clearOutPoint();
            
            return {{success: true, inserted: segments.length, seqName: newSeq.name}};
        }} catch(e) {{
            return {{error: "JSX: " + e.message + " (linea " + e.line + ")"}};
        }}
    }})();
    """
    
    result = await jsx_eval(jsx, timeout=300.0)
    if isinstance(result, dict) and "error" in result:
        raise Exception(result["error"])
    return result


async def run_jump_cutter(umbral_db=-14.0, min_silence=0.1, padding_in_frames=5, padding_out_frames=8):
    """
    Elimina silencios copiando la secuencia activa fiel a la original.
    """
    
    # 1. Info del clip
    info = await get_clip_info()
    if isinstance(info, dict) and "error" in info:
        return {"status": "error", "message": info["error"]}
    
    ruta = info["path"]
    fps = float(info["fps"])
    duracion_clip = float(info["clipDurationSec"])
    seq_name = info["seqName"]
    
    # 2. FFmpeg (ASYNC)
    ffmpeg_exe = descargar_ffmpeg()
    cmd = [ffmpeg_exe, "-i", ruta, "-af",
           f"silencedetect=noise={umbral_db}dB:d={min_silence}",
           "-f", "null", "-"]
    
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    _, stderr_data = await proc.communicate()
    salida = stderr_data.decode("utf-8", errors="ignore")
    
    # 3. Parsear silencios
    cortes_silencio = []
    inicio_silencio = None
    for linea in salida.split('\n'):
        if "silence_start" in linea:
            try:
                inicio_silencio = float(linea.split("silence_start: ")[1])
            except (IndexError, ValueError):
                pass
        elif "silence_end" in linea and inicio_silencio is not None:
            try:
                fin_silencio = float(linea.split("silence_end: ")[1].split(" ")[0])
                cortes_silencio.append((inicio_silencio, fin_silencio))
                inicio_silencio = None
            except (IndexError, ValueError):
                pass
    
    if not cortes_silencio:
        return {"status": "warning", "message": f"No se detectaron silencios con umbral {umbral_db}dB."}
        
    # 4. Invertir silencios a voz, con padding exacto de DaVinci Code Studio
    hablado = []
    tiempo_actual = 0.0
    
    if cortes_silencio[0][0] < 3.0:
        tiempo_actual = cortes_silencio[0][1]
        cortes_a_procesar = cortes_silencio[1:]
    else:
        cortes_a_procesar = cortes_silencio
        
    for s_inicio, s_fin in cortes_a_procesar:
        if s_inicio > tiempo_actual:
            hablado.append((tiempo_actual, s_inicio))
        tiempo_actual = s_fin
        
    if tiempo_actual < duracion_clip:
        duracion_final = duracion_clip - tiempo_actual
        if duracion_final >= min_silence:
            hablado.append((tiempo_actual, duracion_clip))
    
    # Calculo matematico preciso:
    # Retrasar inSec (agregar frames al inicio)
    # Adelantar outSec (agregar frames al final)
    # y fusionar solapamientos
    hablado_fusionado = []
    padding_in_sec = padding_in_frames / fps
    padding_out_sec = padding_out_frames / fps
    
    for h_inicio, h_fin in hablado:
        in_sec = max(0, h_inicio - padding_in_sec)
        out_sec = min(duracion_clip, h_fin + padding_out_sec)
        
        if not hablado_fusionado:
            hablado_fusionado.append([in_sec, out_sec])
        else:
            ultimo = hablado_fusionado[-1]
            if in_sec <= ultimo[1]:  # Solapamiento
                ultimo[1] = max(ultimo[1], out_sec)
            else:
                hablado_fusionado.append([in_sec, out_sec])
                
    if not hablado_fusionado:
         return {"status": "warning", "message": "No quedaron fragmentos de voz validos."}
    
    # 5. Insertar en Premiere
    new_name = f"{seq_name} (MCP Silencios)"
    result = await insert_cuts(ruta, hablado_fusionado, new_name, fps)
    
    return {
        "status": "success",
        "message": f"Listo: Generados {result['inserted']} cortes en copia exacta '{result['seqName']}'.",
        "silencios_detectados": len(cortes_silencio),
        "cortes_generados": result["inserted"]
    }

