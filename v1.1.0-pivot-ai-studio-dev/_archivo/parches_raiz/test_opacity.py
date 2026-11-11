import asyncio
import json
from modules.bridge import jsx_eval

async def test_opacity():
    jsx = """
    (function(){
        try {
            var seq = app.project.activeSequence;
            var track = seq.videoTracks[0];
            var clip = track.clips[0];
            var opacityComp = null;
            for(var i=0; i<clip.components.numItems; i++){
                if(clip.components[i].matchName === "AE.ADBE Opacity"){
                    opacityComp = clip.components[i];
                    break;
                }
            }
            if(!opacityComp) return "No opacity comp";
            var opacityParam = opacityComp.properties[0]; // Usually the first property is the Opacity level
            
            opacityParam.setTimeVarying(true);
            opacityParam.addKey(clip.start.seconds + 1);
            opacityParam.setValueAtKey(clip.start.seconds + 1, 0, 1); // 0 opacity at 1s
            
            opacityParam.addKey(clip.start.seconds + 2);
            opacityParam.setValueAtKey(clip.start.seconds + 2, 100, 1); // 100 opacity at 2s
            
            return {
                compName: opacityComp.displayName,
                paramName: opacityParam.displayName,
                isTimeVarying: opacityParam.isTimeVarying()
            };
        } catch(e) { return e.message; }
    })();
    """
    res = await jsx_eval(jsx)
    print("Opacity test result:", res)

asyncio.run(test_opacity())
