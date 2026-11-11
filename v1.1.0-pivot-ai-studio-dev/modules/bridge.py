# modules/bridge.py — Comunicación con el bridge JSX de Premiere Pro
import json
import httpx
from modules.config import BRIDGE_URL, BRIDGE_HEADERS

async def jsx_eval(script, timeout=300.0):
    """Ejecuta un script JSX en Premiere y devuelve el resultado JSON."""
    try:
        wrapper = (
            "try {"
            f"  var result = eval({json.dumps(script)});"
            "  if (typeof result === 'undefined') { 'OK' } else if (typeof result === 'object') { JSON.stringify(result) } else { String(result) };"
            "} catch(e) { JSON.stringify({error: e.message, line: e.line}); }"
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.post(f"{BRIDGE_URL}/execute", json={"script": wrapper}, headers=BRIDGE_HEADERS)
            if res.status_code in (401, 403):
                return {"error": "El bridge de Premiere rechazó la conexión (token). Cierra y vuelve a abrir el panel de Pivot."}
            data = res.json()
            if "error" in data:
                return {"error": data["error"]}
            
            raw = data.get("result", "{}")
            try:
                return json.loads(raw)
            except:
                return raw
    except httpx.TimeoutException:
        return {"error": "Premiere está ocupado procesando o tardó demasiado en responder (Timeout)."}
    except Exception as e:
        err_msg = str(e)
        return {"error": err_msg if err_msg else repr(e)}

async def get_active_sequence_info():
    """Obtiene información de la secuencia activa en Premiere."""
    info_jsx = """
    (function(){
        var seq = app.project.activeSequence;
        if (!seq) {
            if (app.project.sequences && app.project.sequences.numSequences > 0) {
                seq = app.project.sequences[0];
            }
        }
        if (!seq) return {error: "No hay secuencia activa. Por favor, crea una secuencia en tu línea de tiempo e importa un video en la pista V1."};
        var videoTracks = seq.videoTracks;
        if (!videoTracks || videoTracks.numTracks === 0) return {error: "La secuencia no tiene pistas de video"};
        var track = videoTracks[0];
        if (!track || track.clips.numItems === 0) return {error: "No hay clips de video en V1"};
        var clip = track.clips[0];
        var item = clip.projectItem;
        var dur = 300;
        if (track.clips.numItems > 0) {
            var lastClip = track.clips[track.clips.numItems - 1];
            if (lastClip && lastClip.end) {
                dur = parseFloat(lastClip.end.seconds);
            }
        }
        
        var inPoint = clip.inPoint ? parseFloat(clip.inPoint.seconds) : 0;
        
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
        
        var isNested = item.isSequence ? item.isSequence() : false;
        
        return {
            seqName: seq.name,
            name: item.name,
            path: resolveMediaPath(item),
            duration: dur,
            inPoint: inPoint,
            fps: (seq.timebase && parseFloat(seq.timebase) > 0) ? (254016000000 / parseFloat(seq.timebase)) : 30,
            isNestedSequence: isNested
        };
    })();
    """
    return await jsx_eval(info_jsx)

