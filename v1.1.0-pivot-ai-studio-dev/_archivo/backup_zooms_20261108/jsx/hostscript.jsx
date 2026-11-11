// hostscript.jsx
// Este archivo contiene funciones base si quisieramos utilizarlas, 
// o simplemente escucha las llamadas evalScript.

// Por practicidad publicaremos funciones que sirvan de acceso rápido al Bridge.

function pingApp() {
    return "Premiere Pro está conectado.";
}

// Envuelve la ejecución para cazar errores y convertirlos a String para el Bridge
function safeExecute(jsxCode) {
    try {
        var result = eval(jsxCode);
        if (typeof result === "undefined") return "Completado";
        if (typeof result === "object") return JSON.stringify(result);
        return String(result);
    } catch (err) {
        return "ERROR_JSX: " + err.message + " (Línea: " + err.line + ")";
    }
}

// ==== FASE 2: EXTRACCIÓN AUTOMÁTICA DE REELS ====

// Obtiene la ruta del archivo de video de la pista V1
function getActiveSequenceMedia() {
    var seq = app.project.activeSequence;
    if (!seq) {
        if (app.project.sequences && app.project.sequences.numSequences > 0) {
            seq = app.project.sequences[0];
        }
    }
    if (!seq) return JSON.stringify({ error: "No hay ninguna secuencia activa. Por favor, crea una secuencia en tu línea de tiempo e importa un video en la pista V1." });

    var videoTracks = seq.videoTracks;
    if (videoTracks.numTracks === 0) return JSON.stringify({ error: "La secuencia no tiene pistas de video." });

    var v1 = videoTracks[0];
    if (v1.clips.numItems === 0) return JSON.stringify({ error: "No hay clips en la pista V1." });

    // Buscar el primer clip válido
    for (var i = 0; i < v1.clips.numItems; i++) {
        var clip = v1.clips[i];
        if (clip.projectItem && clip.projectItem.getMediaPath) {
            var mediaPath = clip.projectItem.getMediaPath();
            if (mediaPath) {
                return JSON.stringify({ success: true, path: mediaPath, name: clip.projectItem.name });
            }
        }
    }

    return JSON.stringify({ error: "No se encontró ningún archivo multimedia físico en la pista V1." });
}

function createVerticalReels(videoPath, timestampsJson) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var parsedStamps = JSON.parse(timestampsJson);
        if (!parsedStamps || parsedStamps.length === 0) return JSON.stringify({ error: "No se proporcionaron cortes." });

        // 1. Recopilar información de TODOS los clips de TODAS las pistas
        //    ANTES de clonar, para preservar audio mejorado y otros cambios
        var originalClips = [];

        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            var track = seq.videoTracks[v];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'video',
                    trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            var atrack = seq.audioTracks[a];
            for (var c = 0; c < atrack.clips.numItems; c++) {
                var clip = atrack.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'audio',
                    trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia activa." });

        // 2. Clonar la secuencia y limpiarla
        var newSeqName = "Reels - " + seq.name;

        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }

        app.project.activeSequence.clone();

        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }

        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia de Reels." });

        app.project.openSequence(newSeq.sequenceID);

        // Limpiar la nueva secuencia
        for (var v = 0; v < newSeq.videoTracks.numTracks; v++) {
            var track = newSeq.videoTracks[v];
            for (var c = track.clips.numItems - 1; c >= 0; c--) {
                track.clips[c].remove(1, 0);
            }
        }
        for (var a = 0; a < newSeq.audioTracks.numTracks; a++) {
            var atrack = newSeq.audioTracks[a];
            for (var c = atrack.clips.numItems - 1; c >= 0; c--) {
                atrack.clips[c].remove(1, 0);
            }
        }

        // Cambiar a vertical
        var settings = newSeq.getSettings();
        if (settings) {
            settings.videoFrameWidth = 1080;
            settings.videoFrameHeight = 1920;
            newSeq.setSettings(settings);
        }

        // 3. Obtener el clip de V1 para calcular la correspondencia source-timeline
        var primaryClip = null;
        for (var ci = 0; ci < originalClips.length; ci++) {
            var clip = originalClips[ci];
            if (clip.trackType === 'video' && clip.trackIndex === 0) {
                primaryClip = clip;
                break;
            }
        }
        if (!primaryClip && originalClips.length > 0) {
            primaryClip = originalClips[0];
        }

        var V1_sourceIn = primaryClip ? primaryClip.sourceIn : 0;
        var V1_timelineStart = primaryClip ? primaryClip.timelineStart : 0;

        // 4. Insertar los reels usando clips de TODAS las pistas mapeados al timeline
        var reelsArray = parsedStamps;
        var gapSecs = 60;
        if (parsedStamps.hooks) {
            reelsArray = parsedStamps.hooks;
            if (parsedStamps.gap_seconds) {
                gapSecs = parsedStamps.gap_seconds;
            }
        }

        var currentInsertTicks = "0";

        for (var i = 0; i < reelsArray.length; i++) {
            var reel = reelsArray[i];
            // v1.1.0: un reel que empieza en 0 s ya no se descarta (0 es "falso" en JS)
            var fragments = reel.fragments ? reel.fragments : ((reel.start !== undefined && reel.start !== null && reel.start !== '') ? [reel] : []);

            for (var j = 0; j < fragments.length; j++) {
                var stamp = fragments[j];
                var fragStart = stamp.start;  // in primary clip's source coordinates
                var fragEnd = stamp.end;
                
                // Map fragment source coordinates to active sequence timeline coordinates
                var timeStart = fragStart - V1_sourceIn + V1_timelineStart;
                var timeEnd = fragEnd - V1_sourceIn + V1_timelineStart;

                // For each clip in the original sequence
                for (var ci = 0; ci < originalClips.length; ci++) {
                    var clipInfo = originalClips[ci];

                    // Check overlap of this clip with the fragment timeline range [timeStart, timeEnd]
                    var overlapTimelineStart = Math.max(timeStart, clipInfo.timelineStart);
                    var overlapTimelineEnd = Math.min(timeEnd, clipInfo.timelineEnd);

                    if (overlapTimelineStart < overlapTimelineEnd - 0.01) {
                        var offsetInFrag = overlapTimelineStart - timeStart;
                        var offsetTime = new Time();
                        offsetTime.seconds = offsetInFrag;

                        var insertTicks = (parseInt(currentInsertTicks) + parseInt(offsetTime.ticks)).toString();

                        // Calculate the correct source in point for this clip based on the timeline overlap
                        var overlapSourceIn = clipInfo.sourceIn + (overlapTimelineStart - clipInfo.timelineStart);
                        var overlapDuration = overlapTimelineEnd - overlapTimelineStart;

                        clipInfo.projectItem.setInPoint(overlapSourceIn, 4);
                        clipInfo.projectItem.setOutPoint(overlapSourceIn + overlapDuration, 4);

                        var targetTrack;
                        if (clipInfo.trackType === 'video') {
                            targetTrack = newSeq.videoTracks[clipInfo.trackIndex];
                        } else {
                            targetTrack = newSeq.audioTracks[clipInfo.trackIndex];
                        }

                        targetTrack.overwriteClip(clipInfo.projectItem, insertTicks);
                    }
                }

                // Accumulate the duration of this fragment in EXACT ticks to avoid floating point 1-frame gaps
                var tStart = new Time(); tStart.seconds = timeStart;
                var tEnd = new Time(); tEnd.seconds = timeEnd;
                var fragTicks = parseInt(tEnd.ticks) - parseInt(tStart.ticks);
                currentInsertTicks = (parseInt(currentInsertTicks) + fragTicks).toString();
            }

            // Add gap after each reel
            var gapTime = new Time();
            gapTime.seconds = gapSecs;
            currentInsertTicks = (parseInt(currentInsertTicks) + parseInt(gapTime.ticks)).toString();
        }

        // 5. Limpiar in/out de todos los ProjectItems
        var cleanedIds = {};
        for (var ci = 0; ci < originalClips.length; ci++) {
            var pItem = originalClips[ci].projectItem;
            var itemId = "";
            try { itemId = pItem.nodeId; } catch(e) { itemId = "item_" + ci; }
            if (!cleanedIds[itemId]) {
                pItem.clearInPoint();
                pItem.clearOutPoint();
                cleanedIds[itemId] = true;
            }
        }

        return JSON.stringify({ success: true, message: "¡Secuencia de Reels verticales generada con éxito! Se preservaron todos los archivos de la secuencia original (incluyendo audio mejorado)." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

// ==== FASE 5: SEGMENTACIÓN INTELIGENTE (CORTES + GAPS) ====
function createSegmentsSequence(videoPath, segmentsJson) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var parsedSegments = JSON.parse(segmentsJson);
        if (!parsedSegments || parsedSegments.length === 0) return JSON.stringify({ error: "No se proporcionaron segmentos válidos." });

        // 1. Recopilar información de TODOS los clips de TODAS las pistas
        //    ANTES de clonar, para preservar audio mejorado y otros cambios
        var originalClips = [];

        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            var track = seq.videoTracks[v];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'video',
                    trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            var atrack = seq.audioTracks[a];
            for (var c = 0; c < atrack.clips.numItems; c++) {
                var clip = atrack.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'audio',
                    trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia activa." });

        // 2. Clonar la secuencia y limpiarla
        var newSeqName = "Segmentos - " + seq.name;

        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }

        app.project.activeSequence.clone();

        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }

        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia de Segmentos." });

        app.project.openSequence(newSeq.sequenceID);

        // Limpiar la nueva secuencia
        for (var v = 0; v < newSeq.videoTracks.numTracks; v++) {
            var track = newSeq.videoTracks[v];
            for (var c = track.clips.numItems - 1; c >= 0; c--) {
                track.clips[c].remove(1, 0);
            }
        }
        for (var a = 0; a < newSeq.audioTracks.numTracks; a++) {
            var atrack = newSeq.audioTracks[a];
            for (var c = atrack.clips.numItems - 1; c >= 0; c--) {
                atrack.clips[c].remove(1, 0);
            }
        }

        // 3. Obtener el clip de V1 para correspondencia
        var primaryClip = null;
        for (var ci = 0; ci < originalClips.length; ci++) {
            var clip = originalClips[ci];
            if (clip.trackType === 'video' && clip.trackIndex === 0) {
                primaryClip = clip;
                break;
            }
        }
        if (!primaryClip && originalClips.length > 0) {
            primaryClip = originalClips[0];
        }

        var V1_sourceIn = primaryClip ? primaryClip.sourceIn : 0;
        var V1_timelineStart = primaryClip ? primaryClip.timelineStart : 0;

        // 4. Mapear cada segmento al timeline e insertar todos los clips de todas las pistas
        var currentTimeOffset = 0;
        var gapSecs = 60;

        for (var i = 0; i < parsedSegments.length; i++) {
            var seg = parsedSegments[i];
            var segStart = seg.start;  // in primary clip's source coordinates
            var segEnd = seg.end;
            
            // Map segment source coordinates to active sequence timeline coordinates
            var timeStart = segStart - V1_sourceIn + V1_timelineStart;
            var timeEnd = segEnd - V1_sourceIn + V1_timelineStart;
            var segDuration = timeEnd - timeStart;

            // For each clip in the original sequence
            for (var ci = 0; ci < originalClips.length; ci++) {
                var clipInfo = originalClips[ci];

                // Check overlap of this clip with the timeline range [timeStart, timeEnd]
                var overlapTimelineStart = Math.max(timeStart, clipInfo.timelineStart);
                var overlapTimelineEnd = Math.min(timeEnd, clipInfo.timelineEnd);

                if (overlapTimelineStart < overlapTimelineEnd - 0.01) {
                    var offsetInSegment = overlapTimelineStart - timeStart;
                    var insertSec = currentTimeOffset + offsetInSegment;

                    var insertTime = new Time();
                    insertTime.seconds = insertSec;

                    // Calculate the correct source in point
                    var overlapSourceIn = clipInfo.sourceIn + (overlapTimelineStart - clipInfo.timelineStart);
                    var overlapDuration = overlapTimelineEnd - overlapTimelineStart;

                    clipInfo.projectItem.setInPoint(overlapSourceIn, 4);
                    clipInfo.projectItem.setOutPoint(overlapSourceIn + overlapDuration, 4);

                    var targetTrack;
                    if (clipInfo.trackType === 'video') {
                        targetTrack = newSeq.videoTracks[clipInfo.trackIndex];
                    } else {
                        targetTrack = newSeq.audioTracks[clipInfo.trackIndex];
                    }

                    targetTrack.overwriteClip(clipInfo.projectItem, insertTime.ticks);
                }
            }

            // Avanzar posición en la línea de tiempo
            currentTimeOffset += segDuration;

            // Agregar gap de 60s
            if (i < parsedSegments.length - 1) {
                currentTimeOffset += gapSecs;
            }
        }

        // 5. Limpiar in/out de todos los ProjectItems usados
        var cleanedIds = {};
        for (var ci = 0; ci < originalClips.length; ci++) {
            var pItem = originalClips[ci].projectItem;
            var itemId = "";
            try { itemId = pItem.nodeId; } catch(e) { itemId = "item_" + ci; }
            if (!cleanedIds[itemId]) {
                pItem.clearInPoint();
                pItem.clearOutPoint();
                cleanedIds[itemId] = true;
            }
        }

        return JSON.stringify({ success: true, message: "¡Secuencia de Segmentos generada con éxito! Se preservaron todos los archivos de la secuencia original (incluyendo audio mejorado)." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

function extractBestSegment(videoPath, startStr, endStr, topic) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var startSec = parseFloat(startStr);
        var endSec = parseFloat(endStr);
        
        var originalClips = [];
        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            var track = seq.videoTracks[v];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'video',
                    trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }
        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            var atrack = seq.audioTracks[a];
            for (var c = 0; c < atrack.clips.numItems; c++) {
                var clip = atrack.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'audio',
                    trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia." });

        var newSeqName = topic ? topic : "Mejores Momentos - " + seq.name;
        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }

        app.project.activeSequence.clone();

        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }

        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia." });
        app.project.openSequence(newSeq.sequenceID);

        // Limpiar la nueva secuencia
        for (var v = 0; v < newSeq.videoTracks.numTracks; v++) {
            var track = newSeq.videoTracks[v];
            for (var c = track.clips.numItems - 1; c >= 0; c--) {
                track.clips[c].remove(1, 0);
            }
        }
        for (var a = 0; a < newSeq.audioTracks.numTracks; a++) {
            var atrack = newSeq.audioTracks[a];
            for (var c = atrack.clips.numItems - 1; c >= 0; c--) {
                atrack.clips[c].remove(1, 0);
            }
        }

        var primaryClip = null;
        for (var ci = 0; ci < originalClips.length; ci++) {
            if (originalClips[ci].trackType === 'video' && originalClips[ci].trackIndex === 0) {
                primaryClip = originalClips[ci];
                break;
            }
        }
        if (!primaryClip && originalClips.length > 0) primaryClip = originalClips[0];

        var V1_sourceIn = primaryClip ? primaryClip.sourceIn : 0;
        var V1_timelineStart = primaryClip ? primaryClip.timelineStart : 0;

        var timeStart = startSec - V1_sourceIn + V1_timelineStart;
        var timeEnd = endSec - V1_sourceIn + V1_timelineStart;
        var insertSec = 0;

        for (var ci = 0; ci < originalClips.length; ci++) {
            var clipInfo = originalClips[ci];
            var overlapTimelineStart = Math.max(timeStart, clipInfo.timelineStart);
            var overlapTimelineEnd = Math.min(timeEnd, clipInfo.timelineEnd);

            if (overlapTimelineStart < overlapTimelineEnd - 0.01) {
                var offsetInSegment = overlapTimelineStart - timeStart;
                var insertTime = new Time();
                insertTime.seconds = insertSec + offsetInSegment;

                var overlapSourceIn = clipInfo.sourceIn + (overlapTimelineStart - clipInfo.timelineStart);
                var overlapDuration = overlapTimelineEnd - overlapTimelineStart;

                clipInfo.projectItem.setInPoint(overlapSourceIn, 4);
                clipInfo.projectItem.setOutPoint(overlapSourceIn + overlapDuration, 4);

                var targetTrack = clipInfo.trackType === 'video' ? newSeq.videoTracks[clipInfo.trackIndex] : newSeq.audioTracks[clipInfo.trackIndex];
                targetTrack.overwriteClip(clipInfo.projectItem, insertTime.ticks);
            }
        }

        var cleanedIds = {};
        for (var ci = 0; ci < originalClips.length; ci++) {
            var pItem = originalClips[ci].projectItem;
            var itemId = "";
            try { itemId = pItem.nodeId; } catch(e) { itemId = "item_" + ci; }
            if (!cleanedIds[itemId]) {
                pItem.clearInPoint();
                pItem.clearOutPoint();
                cleanedIds[itemId] = true;
            }
        }

        return JSON.stringify({ success: true, message: "Segmento extraído con éxito." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

// ==== SEPARACIÓN DE ORADORES (DIARIZACIÓN) ====
function diarizeSpeakers(videoPath, diarizeJson) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var data = JSON.parse(diarizeJson);
        var speakers = data.speakers || [];
        var segments = data.segments || [];

        if (segments.length === 0) return JSON.stringify({ error: "No se encontraron segmentos." });

        // 1. Clonar la secuencia (para no dañar la original)
        var newSeqName = "Oradores - " + seq.name;
        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }
        seq.clone();
        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }
        if (!newSeq) return JSON.stringify({ error: "Error al clonar secuencia." });
        app.project.openSequence(newSeq.sequenceID);

        // 2. Recopilar todos los tiempos de corte únicos (en segundos de timeline)
        var cutTimesMap = {};
        for (var i = 0; i < segments.length; i++) {
            var s = parseFloat(segments[i].start);
            var e = parseFloat(segments[i].end);
            if (s > 0) cutTimesMap[s.toFixed(2)] = s;
            if (e > 0) cutTimesMap[e.toFixed(2)] = e;
        }
        // Convertir a array y ordenar
        var cutTimes = [];
        for (var key in cutTimesMap) { cutTimes.push(cutTimesMap[key]); }
        cutTimes.sort(function (a, b) { return a - b; });

        // 3. Realizar los cortes en la pista V1 (y A1 si existe)
        // Para cada tiempo de corte, buscar el clip que lo contiene y dividirlo
        var vTrack = newSeq.videoTracks[0];

        for (var t = 0; t < cutTimes.length; t++) {
            var cutSec = cutTimes[t];
            var cutTime = new Time();
            cutTime.seconds = cutSec;

            // Buscar el clip en V1 que contiene este tiempo
            for (var c = 0; c < vTrack.clips.numItems; c++) {
                var clip = vTrack.clips[c];
                var clipStartSec = clip.start.seconds;
                var clipEndSec = clip.end.seconds;

                // El corte cae DENTRO de este clip (no en los bordes)
                if (cutSec > clipStartSec + 0.02 && cutSec < clipEndSec - 0.02) {
                    // Calcular el source-offset para el punto de corte
                    var sourceOffset = cutSec - clipStartSec;
                    var origInPoint = clip.inPoint.seconds;

                    // Parte 1: desde el inicio del clip hasta el punto de corte
                    // (simplemente acortamos el clip actual por la derecha)
                    clip.end = cutTime;

                    // Parte 2: desde el punto de corte hasta el final original
                    // Insertar un nuevo clip para la segunda parte
                    var projItem = clip.projectItem;
                    var newInPoint = origInPoint + sourceOffset;

                    projItem.setInPoint(newInPoint, 4);
                    projItem.setOutPoint(origInPoint + (clipEndSec - clipStartSec), 4);

                    // Usar overwriteClip para colocar en la posición exacta sin desplazar
                    vTrack.overwriteClip(projItem, cutTime.ticks);

                    // Limpiar in/out del ProjectItem para no afectar otros usos
                    projItem.clearInPoint();
                    projItem.clearOutPoint();

                    break; // Pasamos al siguiente tiempo de corte
                }
            }
        }

        // 4. Aplicar colores a todos los clips resultantes
        // Función helper para asignar color de etiqueta a un clip
        function setClipColor(clipItem, colorIdx) {
            try {
                // Método 1: Propiedad directa del TrackItem
                clipItem.label = colorIdx;
            } catch (e1) { }
            try {
                // Método 2: A través del ProjectItem (solo si no es compartido)
                if (clipItem.projectItem && clipItem.projectItem.setColorLabel) {
                    clipItem.projectItem.setColorLabel(colorIdx);
                }
            } catch (e2) { }
        }

        var coloredCount = 0;

        // Colorear clips de VIDEO
        for (var c = 0; c < vTrack.clips.numItems; c++) {
            var clip = vTrack.clips[c];
            var clipMid = (clip.start.seconds + clip.end.seconds) / 2;

            for (var s = 0; s < segments.length; s++) {
                var segStart = parseFloat(segments[s].start);
                var segEnd = parseFloat(segments[s].end);
                if (clipMid >= segStart && clipMid < segEnd) {
                    setClipColor(clip, parseInt(segments[s].color));
                    coloredCount++;
                    break;
                }
            }
        }

        // Colorear clips de AUDIO (pista A1)
        if (newSeq.audioTracks.numTracks > 0) {
            var aTrack = newSeq.audioTracks[0];
            for (var c = 0; c < aTrack.clips.numItems; c++) {
                var aClip = aTrack.clips[c];
                var aClipMid = (aClip.start.seconds + aClip.end.seconds) / 2;
                for (var s = 0; s < segments.length; s++) {
                    var segStart = parseFloat(segments[s].start);
                    var segEnd = parseFloat(segments[s].end);
                    if (aClipMid >= segStart && aClipMid < segEnd) {
                        setClipColor(aClip, parseInt(segments[s].color));
                        break;
                    }
                }
            }
        }

        return JSON.stringify({ success: true, message: "¡Diarización completada! " + cutTimes.length + " cortes + " + coloredCount + " clips coloreados. Video 100% intacto." });
    } catch (e) {
        return JSON.stringify({ error: "Error diarización: " + e.message });
    }
}



// ==== FASE 3: ELIMINAR SILENCIOS ====
function createCutSequence(videoPath, timestampsJson, suffixName, isVertical, isTimelineTime) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var parsedStamps = JSON.parse(timestampsJson);
        if (!parsedStamps || parsedStamps.length === 0) return JSON.stringify({ error: "No se proporcionaron cortes." });

        // 1. Recopilar información de TODOS los clips de TODAS las pistas
        //    ANTES de clonar, para preservar audio mejorado y otros cambios
        var originalClips = [];

        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            var track = seq.videoTracks[v];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'video',
                    trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            var atrack = seq.audioTracks[a];
            for (var c = 0; c < atrack.clips.numItems; c++) {
                var clip = atrack.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'audio',
                    trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia activa." });

        // 2. Clonar la secuencia y limpiarla
        var primaryClip = null;
        for (var ci = 0; ci < originalClips.length; ci++) {
            var clip = originalClips[ci];
            if (clip.trackType === 'video' && clip.trackIndex === 0) {
                primaryClip = clip;
                break;
            }
        }
        if (!primaryClip && originalClips.length > 0) {
            primaryClip = originalClips[0];
        }

        var V1_sourceIn = primaryClip ? primaryClip.sourceIn : 0;
        var V1_timelineStart = primaryClip ? primaryClip.timelineStart : 0;

        var newSeqName = seq.name + " - " + suffixName;

        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }

        app.project.activeSequence.clone();

        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }
        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia." });

        app.project.openSequence(newSeq.sequenceID);

        // Limpiar la nueva secuencia
        for (var v = 0; v < newSeq.videoTracks.numTracks; v++) {
            var track = newSeq.videoTracks[v];
            for (var c = track.clips.numItems - 1; c >= 0; c--) {
                track.clips[c].remove(1, 0);
            }
        }
        for (var a = 0; a < newSeq.audioTracks.numTracks; a++) {
            var atrack = newSeq.audioTracks[a];
            for (var c = atrack.clips.numItems - 1; c >= 0; c--) {
                atrack.clips[c].remove(1, 0);
            }
        }

        if (isVertical) {
            var settings = newSeq.getSettings();
            if (settings) {
                settings.videoFrameWidth = 1080;
                settings.videoFrameHeight = 1920;
                newSeq.setSettings(settings);
            }
        }

        // 3. Mapear cada corte al timeline e insertar todos los clips de todas las pistas sin espacios
        //    Usamos ticks (enteros) en vez de seconds (flotantes) para evitar gaps de 1 frame por redondeo
        var currentInsertTicks = "0";

        // Helper: sumar dos strings de ticks usando aritmética de enteros pura.
        // ExtendScript no tiene BigInt, así que sumamos dígito a dígito para
        // evitar la pérdida de precisión que causa gaps de 1 frame.
        function addTickStrings(a, b) {
            a = String(a); b = String(b);
            // Pad shorter string with leading zeros
            while (a.length < b.length) a = "0" + a;
            while (b.length < a.length) b = "0" + b;
            var result = "";
            var carry = 0;
            for (var idx = a.length - 1; idx >= 0; idx--) {
                var sum = parseInt(a.charAt(idx), 10) + parseInt(b.charAt(idx), 10) + carry;
                carry = Math.floor(sum / 10);
                result = String(sum % 10) + result;
            }
            if (carry > 0) result = String(carry) + result;
            // Remove leading zeros but keep at least "0"
            result = result.replace(/^0+/, "") || "0";
            return result;
        }

        // Helper: restar dos strings de ticks (a - b) usando aritmética de enteros pura.
        function subtractTickStrings(a, b) {
            a = String(a); b = String(b);
            while (a.length < b.length) a = "0" + a;
            while (b.length < a.length) b = "0" + b;
            var result = "";
            var borrow = 0;
            for (var idx = a.length - 1; idx >= 0; idx--) {
                var diff = parseInt(a.charAt(idx), 10) - parseInt(b.charAt(idx), 10) - borrow;
                if (diff < 0) { diff += 10; borrow = 1; } else { borrow = 0; }
                result = String(diff) + result;
            }
            result = result.replace(/^0+/, "") || "0";
            return result;
        }

        for (var i = 0; i < parsedStamps.length; i++) {
            var stamp = parsedStamps[i];
            var stampStart = stamp.start;  // in primary clip's source coordinates
            var stampEnd = stamp.end;

            // Map segment source coordinates to active sequence timeline coordinates
            var timeStart = stampStart;
            var timeEnd = stampEnd;

            if (!isTimelineTime) {
                timeStart = stampStart - V1_sourceIn + V1_timelineStart;
                timeEnd = stampEnd - V1_sourceIn + V1_timelineStart;
            }

            // Compute start/end ticks directly for this stamp (máxima precisión)
            var tStartTime = new Time();
            tStartTime.seconds = timeStart;
            var tEndTime = new Time();
            tEndTime.seconds = timeEnd;

            // Stamp duration in ticks = tEnd.ticks - tStart.ticks (exact integer subtraction)
            var stampDurTicks = subtractTickStrings(tEndTime.ticks, tStartTime.ticks);

            // For each clip in the original sequence
            for (var ci = 0; ci < originalClips.length; ci++) {
                var clipInfo = originalClips[ci];

                // Check overlap of this clip with the timeline range [timeStart, timeEnd]
                var overlapTimelineStart = Math.max(timeStart, clipInfo.timelineStart);
                var overlapTimelineEnd = Math.min(timeEnd, clipInfo.timelineEnd);

                if (overlapTimelineStart < overlapTimelineEnd - 0.001) {
                    // Tiempos exactos en Ticks para la superposición
                    var tOverlapStart = new Time();
                    tOverlapStart.seconds = overlapTimelineStart;
                    var tOverlapEnd = new Time();
                    tOverlapEnd.seconds = overlapTimelineEnd;

                    var tClipTimelineStart = new Time();
                    tClipTimelineStart.seconds = clipInfo.timelineStart;
                    var tClipSourceIn = new Time();
                    tClipSourceIn.seconds = clipInfo.sourceIn;

                    // Offset dentro de este stamp para la inserción
                    var offsetTimeTicks = subtractTickStrings(tOverlapStart.ticks, tStartTime.ticks);
                    var insertTicks = addTickStrings(currentInsertTicks, offsetTimeTicks);

                    // Duración exacta del clip superpuesto en Ticks
                    var overlapDurTicks = subtractTickStrings(tOverlapEnd.ticks, tOverlapStart.ticks);

                    // Punto de entrada exacto en el source en Ticks
                    var offsetFromClipStartTicks = subtractTickStrings(tOverlapStart.ticks, tClipTimelineStart.ticks);
                    var correctSourceInTicks = addTickStrings(tClipSourceIn.ticks, offsetFromClipStartTicks);
                    
                    var tCorrectSourceIn = new Time();
                    tCorrectSourceIn.ticks = correctSourceInTicks;

                    var correctSourceOutTicks = addTickStrings(correctSourceInTicks, overlapDurTicks);
                    var tCorrectSourceOut = new Time();
                    tCorrectSourceOut.ticks = correctSourceOutTicks;

                    clipInfo.projectItem.setInPoint(tCorrectSourceIn.seconds, 4);
                    clipInfo.projectItem.setOutPoint(tCorrectSourceOut.seconds, 4);

                    var targetTrack;
                    if (clipInfo.trackType === 'video') {
                        targetTrack = newSeq.videoTracks[clipInfo.trackIndex];
                    } else {
                        targetTrack = newSeq.audioTracks[clipInfo.trackIndex];
                    }

                    targetTrack.overwriteClip(clipInfo.projectItem, insertTicks);
                }
            }

            // Accumulate stamp duration in ticks (exact integer subtraction, zero drift)
            currentInsertTicks = addTickStrings(currentInsertTicks, stampDurTicks);
        }

        // 4. Limpiar in/out de todos los ProjectItems
        var cleanedIds = {};
        for (var ci = 0; ci < originalClips.length; ci++) {
            var pItem = originalClips[ci].projectItem;
            var itemId = "";
            try { itemId = pItem.nodeId; } catch(e) { itemId = "item_" + ci; }
            if (!cleanedIds[itemId]) {
                pItem.clearInPoint();
                pItem.clearOutPoint();
                cleanedIds[itemId] = true;
            }
        }

        return JSON.stringify({ success: true, message: "Secuencia generada con " + parsedStamps.length + " cortes limpios preservando la edición original." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

// ==== FASE 4: ENSAMBLADOR DE VIDEO IA ====
function assembleAIVideo(dataJson) {
    try {
        var data = JSON.parse(dataJson);

        // Ensure root bin
        var root = app.project.rootItem;

        // 1. Import files
        var filesToImport = [data.audio_path];
        if (data.music_path) filesToImport.push(data.music_path);
        if (data.video_path) filesToImport.push(data.video_path);
        for (var i = 0; i < data.images.length; i++) {
            filesToImport.push(data.images[i]);
        }

        app.project.importFiles(filesToImport, false, root, false);

        // Wait for Premiere to register imported files
        $.sleep(2000);

        // Find imported items by matching filenames
        var audioItem = null;
        var musicItem = null;
        var videoItem = null;
        var imageItems = [];

        // Extract just the filename from a full path
        function getFileName(path) {
            if (!path) return "";
            var normalized = path.replace(/\\\\/g, "/").replace(/\\/g, "/");
            var parts = normalized.split("/");
            return parts[parts.length - 1];
        }
        
        // Strip extension from filename
        function getBaseName(filename) {
            var dot = filename.lastIndexOf(".");
            return dot > 0 ? filename.substring(0, dot) : filename;
        }

        var audioName = getFileName(data.audio_path);
        var musicName = data.music_path ? getFileName(data.music_path) : "";
        var videoName = data.video_path ? getFileName(data.video_path) : "";
        var imageNames = [];
        for (var i = 0; i < data.images.length; i++) {
            imageNames.push(getFileName(data.images[i]));
        }
        
        // Match by name OR by mediaPath
        function matchesFile(item, targetName) {
            if (!targetName) return false;
            var itemName = item.name || "";
            // Exact match
            if (itemName === targetName) return true;
            // Match without extension (Premiere sometimes strips it)
            if (itemName === getBaseName(targetName)) return true;
            // Match via media path
            try {
                var mediaPath = item.getMediaPath ? item.getMediaPath() : "";
                if (mediaPath) {
                    var mediaFile = getFileName(mediaPath);
                    if (mediaFile === targetName) return true;
                }
            } catch(e) {}
            return false;
        }

        function findItems(item) {
            if (!item) return;
            if (item.type === ProjectItemType.BIN) {
                for (var i = 0; i < item.children.numItems; i++) {
                    findItems(item.children[i]);
                }
            } else {
                if (!audioItem && matchesFile(item, audioName)) {
                    audioItem = item;
                } else if (!musicItem && matchesFile(item, musicName)) {
                    musicItem = item;
                } else if (!videoItem && matchesFile(item, videoName)) {
                    videoItem = item;
                } else {
                    for (var k = 0; k < imageNames.length; k++) {
                        if (matchesFile(item, imageNames[k])) {
                            imageItems.push(item);
                            break;
                        }
                    }
                }
            }
        }
        findItems(root);

        if (!audioItem) return JSON.stringify({ error: "No se pudo encontrar el audio importado." });

        // Create sequence with title
        var seqTitle = data.title ? ("Reel IA - " + data.title) : "Reel Generado por IA";
        app.project.createNewSequence(seqTitle, "Placeholder");
        var seq = app.project.activeSequence;
        var settings = seq.getSettings();
        if (settings) {
            settings.videoFrameWidth = 1080;
            settings.videoFrameHeight = 1920;
            seq.setSettings(settings);
        }

        // Insert Audio on A1
        var aTrack1 = seq.audioTracks[0];
        aTrack1.insertClip(audioItem, 0);

        var audioDuration = 0;
        if (aTrack1.clips.numItems > 0) {
            audioDuration = aTrack1.clips[0].end.seconds;
        } else {
            audioDuration = 30; // fallback
        }

        // Insert Music on A2
        if (musicItem) {
            var aTrack2 = seq.audioTracks[1];
            if (aTrack2) {
                musicItem.setOutPoint(audioDuration, 4);
                aTrack2.insertClip(musicItem, 0);

                // Reduce volume to -20 dB
                if (aTrack2.clips.numItems > 0) {
                    var mClip = aTrack2.clips[0];
                    for (var c = 0; c < mClip.components.numItems; c++) {
                        var comp = mClip.components[c];
                        if (comp.displayName === "Volume" || comp.displayName === "Volumen") {
                            for (var p = 0; p < comp.properties.numItems; p++) {
                                var prop = comp.properties[p];
                                if (prop.displayName === "Level" || prop.displayName === "Nivel") {
                                    prop.setValue(-20, true);
                                }
                            }
                        }
                    }
                }
            }
        }

        // Insert Visual Content
        var vTrack = seq.videoTracks[0];

        if (videoItem) {
            // VIDEO MODE: Insert video trimmed to audio duration
            videoItem.setOutPoint(audioDuration, 4);
            vTrack.insertClip(videoItem, 0);
        } else if (imageItems.length > 0) {
            // IMAGE MODE: Distribute images evenly across audio duration
            var timePerImage = audioDuration / imageItems.length;
            var currentTime = new Time();
            currentTime.seconds = 0;

            for (var i = 0; i < imageItems.length; i++) {
                var imgItem = imageItems[i];
                imgItem.setOutPoint(timePerImage, 4);
                vTrack.insertClip(imgItem, currentTime.ticks);

                // Apply Ken Burns effect (Scale 100 → 115)
                var clip = vTrack.clips[vTrack.clips.numItems - 1];
                for (var c = 0; c < clip.components.numItems; c++) {
                    var comp = clip.components[c];
                    if (comp.displayName === "Motion" || comp.displayName === "Movimiento") {
                        var scaleProp = null;
                        for (var p = 0; p < comp.properties.numItems; p++) {
                            var prop = comp.properties[p];
                            if (prop.displayName === "Scale" || prop.displayName === "Escala") {
                                scaleProp = prop;
                                break;
                            }
                        }
                        if (scaleProp) {
                            scaleProp.setTimeVarying(true);
                            var startSec = i * timePerImage;
                            var endSec = (i + 1) * timePerImage;
                            var startTime = new Time();
                            startTime.seconds = startSec;
                            var endTime = new Time();
                            endTime.seconds = endSec;
                            scaleProp.addKey(startTime.ticks);
                            scaleProp.setValueAtKey(startTime.ticks, 100, true);
                            scaleProp.addKey(endTime.ticks);
                            scaleProp.setValueAtKey(endTime.ticks, 115, true);
                        }
                    }
                }

                // Advance insert time
                var insertedClip = vTrack.clips[vTrack.clips.numItems - 1];
                var newTicks = parseInt(currentTime.ticks) + parseInt(insertedClip.duration.ticks);
                currentTime.ticks = newTicks.toString();
            }
        }

        return JSON.stringify({ success: true, message: "¡Reel '" + seqTitle + "' ensamblado y listo! Duración: " + Math.round(audioDuration) + "s" });
    } catch (e) {
        return JSON.stringify({ error: "Error Ensamblando: " + e.message });
    }
}

// ==== EDITOR DE HOOKS: Coloca los momentos más impactantes al inicio ====
// Estructura: Hook1 + 60s vacío + Hook2 + 60s vacío + ... + Video Completo
function createHooksSequence(videoPath, hooksJson) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var data = JSON.parse(hooksJson);
        var hooks = data.hooks;
        var gapSeconds = data.gap_seconds || 60;
        var videoType = data.video_type || "segmento";

        if (!hooks || hooks.length === 0) return JSON.stringify({ error: "No se proporcionaron hooks." });

        // 1. Recopilar información de TODOS los clips de TODAS las pistas
        //    ANTES de clonar o realizar cualquier desplazamiento, para preservar audios y ediciones
        var originalClips = [];

        for (var v = 0; v < seq.videoTracks.numTracks; v++) {
            var track = seq.videoTracks[v];
            for (var c = 0; c < track.clips.numItems; c++) {
                var clip = track.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'video',
                    trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        for (var a = 0; a < seq.audioTracks.numTracks; a++) {
            var atrack = seq.audioTracks[a];
            for (var c = 0; c < atrack.clips.numItems; c++) {
                var clip = atrack.clips[c];
                originalClips.push({
                    projectItem: clip.projectItem,
                    trackType: 'audio',
                    trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds),
                    timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds)
                });
            }
        }

        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia activa." });

        // 2. Clonar la secuencia activa
        var primaryClip = null;
        for (var ci = 0; ci < originalClips.length; ci++) {
            var clip = originalClips[ci];
            if (clip.trackType === 'video' && clip.trackIndex === 0) {
                primaryClip = clip;
                break;
            }
        }
        if (!primaryClip && originalClips.length > 0) {
            primaryClip = originalClips[0];
        }

        var V1_sourceIn = primaryClip ? primaryClip.sourceIn : 0;
        var V1_timelineStart = primaryClip ? primaryClip.timelineStart : 0;

        var typeLabels = { "reel": "Reel", "segmento": "Segmento", "largo": "Largo" };
        var typeLabel = typeLabels[videoType] || "Video";
        var newSeqName = "Hooks + " + seq.name;

        var existingIds = {};
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            existingIds[app.project.sequences[i].sequenceID] = true;
        }

        seq.clone();

        var newSeq = null;
        for (var i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) {
                newSeq = s;
                newSeq.name = newSeqName;
                break;
            }
        }
        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia de hooks." });

        app.project.openSequence(newSeq.sequenceID);

        // 3. Calcular cuánto espacio necesitan los hooks + gaps al inicio
        var totalHooksDuration = 0;
        for (var i = 0; i < hooks.length; i++) {
            var frags = hooks[i].fragments || [];
            for (var j = 0; j < frags.length; j++) {
                totalHooksDuration += (frags[j].end - frags[j].start);
            }
        }
        var totalGaps = hooks.length * gapSeconds;
        var shiftSeconds = totalHooksDuration + totalGaps;

        // 4. Desplazar TODO el contenido existente de la nueva secuencia hacia la derecha
        var shiftTime = new Time();
        shiftTime.seconds = shiftSeconds;

        for (var v = 0; v < newSeq.videoTracks.numTracks; v++) {
            var track = newSeq.videoTracks[v];
            for (var c = track.clips.numItems - 1; c >= 0; c--) {
                var clip = track.clips[c];
                var newStartTicks = parseInt(clip.start.ticks) + parseInt(shiftTime.ticks);
                clip.move(newStartTicks.toString());
            }
        }
        for (var a = 0; a < newSeq.audioTracks.numTracks; a++) {
            var atrack = newSeq.audioTracks[a];
            for (var c = atrack.clips.numItems - 1; c >= 0; c--) {
                var clip = atrack.clips[c];
                var newStartTicks = parseInt(clip.start.ticks) + parseInt(shiftTime.ticks);
                clip.move(newStartTicks.toString());
            }
        }

        // 5. Insertar los hooks al inicio usando clips de TODAS las pistas
        var currentInsertTime = new Time();
        currentInsertTime.seconds = 0;

        for (var i = 0; i < hooks.length; i++) {
            var hook = hooks[i];
            var fragments = hook.fragments || [];

            for (var j = 0; j < fragments.length; j++) {
                var frag = fragments[j];
                var fragStart = frag.start;
                var fragEnd = frag.end;

                var timeStart = fragStart - V1_sourceIn + V1_timelineStart;
                var timeEnd = fragEnd - V1_sourceIn + V1_timelineStart;
                var fragDuration = timeEnd - timeStart;

                for (var ci = 0; ci < originalClips.length; ci++) {
                    var clipInfo = originalClips[ci];

                    var overlapTimelineStart = Math.max(timeStart, clipInfo.timelineStart);
                    var overlapTimelineEnd = Math.min(timeEnd, clipInfo.timelineEnd);

                    if (overlapTimelineStart < overlapTimelineEnd - 0.01) {
                        var offsetInFrag = overlapTimelineStart - timeStart;
                        var insertSec = parseFloat(currentInsertTime.seconds) + offsetInFrag;

                        var insertTime = new Time();
                        insertTime.seconds = insertSec;

                        var overlapSourceIn = clipInfo.sourceIn + (overlapTimelineStart - clipInfo.timelineStart);
                        var overlapDuration = overlapTimelineEnd - overlapTimelineStart;

                        clipInfo.projectItem.setInPoint(overlapSourceIn, 4);
                        clipInfo.projectItem.setOutPoint(overlapSourceIn + overlapDuration, 4);

                        var targetTrack;
                        if (clipInfo.trackType === 'video') {
                            targetTrack = newSeq.videoTracks[clipInfo.trackIndex];
                        } else {
                            targetTrack = newSeq.audioTracks[clipInfo.trackIndex];
                        }

                        targetTrack.overwriteClip(clipInfo.projectItem, insertTime.ticks);
                    }
                }

                var newSec = parseFloat(currentInsertTime.seconds) + fragDuration;
                currentInsertTime.seconds = newSec;
            }

            // Gap de 60 segundos después de cada hook
            var newSecWithGap = parseFloat(currentInsertTime.seconds) + gapSeconds;
            currentInsertTime.seconds = newSecWithGap;
        }

        // 6. Limpiar in/out de todos los ProjectItems
        var cleanedIds = {};
        for (var ci = 0; ci < originalClips.length; ci++) {
            var pItem = originalClips[ci].projectItem;
            var itemId = "";
            try { itemId = pItem.nodeId; } catch(e) { itemId = "item_" + ci; }
            if (!cleanedIds[itemId]) {
                pItem.clearInPoint();
                pItem.clearOutPoint();
                cleanedIds[itemId] = true;
            }
        }

        var summary = "¡Secuencia '" + newSeqName + "' creada con éxito! Se han colocado " + hooks.length + " hooks al inicio usando la edición activa y se desplazó el video completo original.";
        return JSON.stringify({ success: true, message: summary });

    } catch (e) {
        return JSON.stringify({ error: "Error creando hooks: " + e.message });
    }
}

// ==== AGREGAR MARCADORES (SUGERENCIAS IA) ====
function addMarkers(markersJson) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var data = JSON.parse(markersJson);
        var markers = data.markers;

        if (!markers || markers.length === 0) return JSON.stringify({ error: "No se proporcionaron marcadores." });

        var seqMarkers = seq.markers;

        for (var i = 0; i < markers.length; i++) {
            var m = markers[i];
            var newMarker = seqMarkers.createMarker(parseFloat(m.time));
            if (newMarker) {
                newMarker.name = m.title || "Sugerencia IA";
                newMarker.comments = m.comments || "";
                // Colores de marcador: 0=Green, 1=Red, 2=Purple, 3=Orange, 4=Yellow, 5=White, 6=Blue, 7=Cyan
                if (m.color !== undefined && newMarker.setColorByIndex) {
                    newMarker.setColorByIndex(parseInt(m.color));
                }
            }
        }

        return JSON.stringify({ success: true, message: "¡Se han añadido " + markers.length + " marcadores con sugerencias en la línea de tiempo!" });
    } catch (e) {
        return JSON.stringify({ error: "Error añadiendo marcadores: " + e.message });
    }
}

// ==== RECURSOS IA: Importar recursos generados por IA a una carpeta específica ====
function getOrCreateResourcesBin() {
    var root = app.project.rootItem;
    var bin = null;
    for (var i = 0; i < root.children.numItems; i++) {
        var child = root.children[i];
        if (child.type === ProjectItemType.BIN && child.name === "Recursos IA") {
            bin = child;
            break;
        }
    }
    if (!bin) {
        bin = root.createBin("Recursos IA");
    }
    return bin;
}

function importResourceFile(filePath) {
    try {
        var bin = getOrCreateResourcesBin();
        var filesToImport = [filePath];
        app.project.importFiles(filesToImport, false, bin, false);
        return JSON.stringify({ success: true, message: "Recurso importado con éxito en la carpeta 'Recursos IA'." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}
function exportActiveSequenceToXML(xmlPath) {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa para exportar." });
        
        var normalizedPath = new File(xmlPath).fsName;
        var success = seq.exportAsFinalCutProXML(normalizedPath, 1);
        if (success) {
            return JSON.stringify({ success: true, path: normalizedPath });
        } else {
            return JSON.stringify({ error: "Error interno al exportar FCP XML." });
        }
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

function importXMLSequence(xmlPath) {
    try {
        if (!File(xmlPath).exists) {
            return JSON.stringify({ error: "El archivo XML no existe en la ruta: " + xmlPath });
        }
        
        var p = app.project;
        var root = p.rootItem;
        var targetBin = null;
        
        // Buscar si ya existe la carpeta "XML - Brutos" en la raíz
        for (var i = 0; i < root.children.numItems; i++) {
            var item = root.children[i];
            if (item.type === ProjectItemType.BIN && item.name === "XML - Brutos") {
                targetBin = item;
                break;
            }
        }
        
        // Si no existe, crearla
        if (!targetBin) {
            targetBin = root.createBin("XML - Brutos");
        }
        
        var normalizedPath = new File(xmlPath).fsName;
        var filesToImport = [normalizedPath];
        app.project.importFiles(filesToImport, true, targetBin, false);
        
        // --- REORGANIZACIÓN POST-IMPORTACIÓN ---
        // Extraer la Secuencia a la raíz y dejar solo los videos en XML - Brutos
        function organizeBin(bin) {
            // Iteramos al revés porque al mover/eliminar items cambia la longitud del arreglo
            for (var i = bin.children.numItems - 1; i >= 0; i--) {
                var child = bin.children[i];
                if (child.type === ProjectItemType.SEQUENCE) {
                    // Mover secuencia a la raíz del proyecto
                    child.moveBin(root);
                } else if (child.type === ProjectItemType.BIN) {
                    // Si Premiere creó una sub-carpeta (suele hacerlo al importar XML)
                    organizeBin(child);
                    // Después de vaciarla (si quedó vacía o solo con media), movemos la media a XML - Brutos
                    for (var j = child.children.numItems - 1; j >= 0; j--) {
                        var subChild = child.children[j];
                        if (subChild.type === ProjectItemType.CLIP) {
                            subChild.moveBin(targetBin);
                        }
                    }
                    // Opcional: Eliminar la subcarpeta si quedó vacía (ExtendScript no tiene un método directo y seguro para borrar bins fácilmente sin riesgos, 
                    // así que lo dejamos como subcarpeta organizativa o vacía).
                }
            }
        }
        
        organizeBin(targetBin);
        
        // Finalmente, por si Premiere aún duplica, intentamos consolidar duplicados.
        // NOTA IMPORTANTE: Para que Premiere no importe el video de nuevo,
        // el usuario DEBE desactivar la opción "Allow duplicate media during project import" en Preferencias.
        if (app.project.consolidateDuplicates) {
            app.project.consolidateDuplicates();
        }
        
        return JSON.stringify({ success: true, message: "Secuencia XML importada con éxito." });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}

// ===================================================================
// applyMulticamCuts (v1.1.0): portada desde hostscript.js (antes faltaba aquí,
// por eso Multicámara y Testimonio fallaban). Crea una copia de la secuencia,
// deja el audio intacto y en video muestra la pista del hablante activo.
// payloadJson: {"cuts":[{"start":s,"end":s,"speaker":n}], "max_tracks":n}
// ===================================================================
function applyMulticamCuts(payloadJson) {
    var touchedItems = [];
    function rememberItem(pItem) {
        for (var k = 0; k < touchedItems.length; k++) { if (touchedItems[k] === pItem) return; }
        touchedItems.push(pItem);
    }
    function restoreItems() {
        for (var k = 0; k < touchedItems.length; k++) {
            try { touchedItems[k].clearInPoint(); touchedItems[k].clearOutPoint(); } catch (e2) {}
        }
    }
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });

        var payload = JSON.parse(payloadJson);
        var cuts = payload.cuts;
        if (!cuts || cuts.length === 0) return JSON.stringify({ error: "No se proporcionaron cortes válidos." });

        // 1. Información de los clips originales
        var originalClips = [];
        var v, a, c, clip;
        for (v = 0; v < seq.videoTracks.numTracks; v++) {
            var vTrack = seq.videoTracks[v];
            for (c = 0; c < vTrack.clips.numItems; c++) {
                clip = vTrack.clips[c];
                if (!clip.projectItem) continue;
                originalClips.push({ projectItem: clip.projectItem, trackType: 'video', trackIndex: v,
                    timelineStart: parseFloat(clip.start.seconds), timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds) });
            }
        }
        for (a = 0; a < seq.audioTracks.numTracks; a++) {
            var aTrack = seq.audioTracks[a];
            for (c = 0; c < aTrack.clips.numItems; c++) {
                clip = aTrack.clips[c];
                if (!clip.projectItem) continue;
                originalClips.push({ projectItem: clip.projectItem, trackType: 'audio', trackIndex: a,
                    timelineStart: parseFloat(clip.start.seconds), timelineEnd: parseFloat(clip.end.seconds),
                    sourceIn: parseFloat(clip.inPoint.seconds) });
            }
        }
        if (originalClips.length === 0) return JSON.stringify({ error: "No hay clips en la secuencia." });

        var numVideoTracks = seq.videoTracks.numTracks;

        // 2. Clonar la secuencia
        var existingIds = {};
        var i;
        for (i = 0; i < app.project.sequences.numSequences; i++) existingIds[app.project.sequences[i].sequenceID] = true;
        seq.clone();
        var newSeq = null;
        for (i = 0; i < app.project.sequences.numSequences; i++) {
            var s = app.project.sequences[i];
            if (!existingIds[s.sequenceID]) { newSeq = s; newSeq.name = "PivotAI Multicam - " + seq.name; break; }
        }
        if (!newSeq) return JSON.stringify({ error: "Error al crear la secuencia Multicam." });
        app.project.openSequence(newSeq.sequenceID);

        // 3. Vaciar la copia
        for (v = 0; v < newSeq.videoTracks.numTracks; v++) {
            for (c = newSeq.videoTracks[v].clips.numItems - 1; c >= 0; c--) newSeq.videoTracks[v].clips[c].remove(1, 0);
        }
        for (a = 0; a < newSeq.audioTracks.numTracks; a++) {
            for (c = newSeq.audioTracks[a].clips.numItems - 1; c >= 0; c--) newSeq.audioTracks[a].clips[c].remove(1, 0);
        }

        var ci, info, t;
        // 4. Video según el hablante activo (primero: overwriteClip de video también pone su audio enlazado)
        var skipped = 0, placed = 0;
        for (i = 0; i < cuts.length; i++) {
            var cut = cuts[i];
            var trackIdx = parseInt(cut.speaker, 10) - 1;
            var cStart = parseFloat(cut.start), cEnd = parseFloat(cut.end);
            if (isNaN(trackIdx) || trackIdx < 0 || trackIdx >= numVideoTracks || isNaN(cStart) || isNaN(cEnd) || cEnd <= cStart) { skipped++; continue; }
            for (ci = 0; ci < originalClips.length; ci++) {
                info = originalClips[ci];
                if (info.trackType !== 'video' || info.trackIndex !== trackIdx) continue;
                var oStart = Math.max(cStart, info.timelineStart);
                var oEnd = Math.min(cEnd, info.timelineEnd);
                if (oStart >= oEnd) continue;
                var newIn = info.sourceIn + (oStart - info.timelineStart);
                rememberItem(info.projectItem);
                info.projectItem.setInPoint(newIn, 4);
                info.projectItem.setOutPoint(newIn + (oEnd - oStart), 4);
                t = new Time(); t.seconds = oStart;
                newSeq.videoTracks[trackIdx].overwriteClip(info.projectItem, t.ticks);
                placed++;
            }
        }
        // 5. Audio intacto encima (así gana el audio limpio original)
        for (ci = 0; ci < originalClips.length; ci++) {
            info = originalClips[ci];
            if (info.trackType !== 'audio') continue;
            rememberItem(info.projectItem);
            info.projectItem.setInPoint(info.sourceIn, 4);
            info.projectItem.setOutPoint(info.sourceIn + (info.timelineEnd - info.timelineStart), 4);
            t = new Time(); t.seconds = info.timelineStart;
            newSeq.audioTracks[info.trackIndex].overwriteClip(info.projectItem, t.ticks);
        }

        restoreItems();
        return JSON.stringify({ success: true, placed: placed, skipped: skipped });
    } catch (e) {
        restoreItems();
        return JSON.stringify({ error: e.message + " (línea " + e.line + ")" });
    }
}

// ===================================================================
// getSilencePreviewSource (v1.1.0): archivo de audio que el editor de silencios
// muestra en vista previa (primer clip de A1; si no hay, primer clip de V1).
// ===================================================================
function getSilencePreviewSource() {
    try {
        var seq = app.project.activeSequence;
        if (!seq) return JSON.stringify({ error: "No hay secuencia activa." });
        var fps = 30;
        try { var tb = parseFloat(seq.timebase); if (tb > 0) fps = 254016000000 / tb; } catch (e1) {}
        function firstClip(tracks) {
            if (!tracks || tracks.numTracks === 0) return null;
            var t = tracks[0];
            for (var c = 0; c < t.clips.numItems; c++) {
                var k = t.clips[c];
                var p = "";
                try { p = k.projectItem ? k.projectItem.getMediaPath() : ""; } catch (e2) { p = ""; }
                if (p) return k;
            }
            return null;
        }
        var clip = firstClip(seq.audioTracks) || firstClip(seq.videoTracks);
        if (!clip) return JSON.stringify({ error: "No encontré clips con audio en la secuencia." });
        return JSON.stringify({
            path: clip.projectItem.getMediaPath(),
            name: clip.projectItem.name,
            inPoint: parseFloat(clip.inPoint.seconds),
            fps: fps,
            seqName: seq.name
        });
    } catch (e) {
        return JSON.stringify({ error: e.message });
    }
}
