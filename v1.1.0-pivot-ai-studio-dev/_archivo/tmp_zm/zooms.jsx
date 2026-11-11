

// ========== ZOOMS AUTOMÁTICOS v1.1.0 ==========
// Pone capas de ajuste con un efecto de zoom (Transformar o Aumentar) en una pista de video VACÍA arriba de todo.
// Nunca toca ni se superpone a los clips existentes: si la pista superior tiene algo, crea una pista nueva.
// Las capas se llaman "Pivot Zoom" para poder quitarlas o reemplazarlas después.
var PZ_NAME = "Pivot Zoom";
var PZ_ADJ_RE = /adjustment layer|capa de ajuste|calque d.effets|einstellungsebene|livello di regolazione|camada de ajuste|pivot zoom/i;

function pzSecs(t) {
    try { if (t && t.seconds !== undefined) return t.seconds; } catch (e) {}
    try { if (t && t.secs !== undefined) return parseFloat(t.secs); } catch (e2) {}
    try { if (t && t.ticks !== undefined) return parseFloat(t.ticks) / 254016000000; } catch (e3) {}
    return NaN;
}
function pzTime(sec) { var t = new Time(); t.seconds = sec; return t; }

function pzFindAdj(bin, depth) {
    if (!bin || depth > 6) return null;
    var best = null;
    for (var i = 0; i < bin.children.numItems; i++) {
        var it = bin.children[i];
        if (!it) continue;
        if (it.type === ProjectItemType.BIN) {
            var r = pzFindAdj(it, depth + 1);
            if (r && !best) best = r;
            continue;
        }
        if (it.type !== ProjectItemType.CLIP) continue;
        var isAdj = false;
        try { if (typeof it.isAdjustmentLayer === "function") isAdj = it.isAdjustmentLayer(); } catch (e) {}
        if (!isAdj && PZ_ADJ_RE.test(String(it.name))) {
            var mp = "";
            try { mp = it.getMediaPath(); } catch (e2) {}
            var seqLike = false;
            try { seqLike = it.isSequence(); } catch (e3) {}
            isAdj = !mp && !seqLike;
        }
        if (isAdj) return it;
    }
    return best;
}

function pzTrackEmpty(track) { return track.clips.numItems === 0; }

function pzRemove(seq) {
    var n = 0;
    for (var t = seq.videoTracks.numTracks - 1; t >= 0; t--) {
        var tr = seq.videoTracks[t];
        for (var i = tr.clips.numItems - 1; i >= 0; i--) {
            var c = tr.clips[i];
            if (String(c.name) === PZ_NAME) { try { c.remove(false, false); n++; } catch (e) {} }
        }
    }
    return n;
}

function pzFindProp(comp, re, exclude, fallback) {
    for (var i = 0; i < comp.properties.numItems; i++) {
        var p = comp.properties[i], nm = String(p.displayName);
        if (re.test(nm) && !(exclude && exclude.test(nm))) return p;
    }
    return (fallback !== undefined && fallback < comp.properties.numItems) ? comp.properties[fallback] : null;
}

function pzKey(prop, clip, seqT, val) {
    var kt = clip.inPoint.seconds + (seqT - clip.start.seconds);
    prop.addKey(kt);
    prop.setValueAtKey(kt, val, true);
}

function pzApplyOne(clip, z, cfg, W, H) {
    var comp = clip.components[clip.components.numItems - 1];
    var magnify = cfg.effect === "magnify";
    var scaleP;
    if (magnify) {
        scaleP = pzFindProp(comp, /^magnification$|^aumento$|ampliaci/i, null, 2);
        try { var link = pzFindProp(comp, /^link$|^vincular|^v.nculo/i, null, 3); if (link) link.setValue(0, true); } catch (e) {}
        try { var shape = pzFindProp(comp, /^shape$|^forma$/i, null, 0); if (shape) shape.setValue(1, true); } catch (e2) {}
        try { var size = pzFindProp(comp, /^size$|^tama/i, null, 4); if (size) size.setValue(Math.max(W, H) * 1.6, true); } catch (e3) {}
        try {
            var ctr = pzFindProp(comp, /^center$|^centro$/i, null, 1);
            if (ctr) {
                var cv = ctr.getValue(), fy = cfg.center === "rostro" ? 0.4 : 0.5;
                ctr.setValue((cv && cv[0] > 1.5) ? [W / 2, H * fy] : [0.5, fy], true);
            }
        } catch (e4) {}
    } else {
        scaleP = pzFindProp(comp, /scale|escala/i, /uniform|width|ancho|anchura|sesgo|skew/i, 3);
        try { var uni = pzFindProp(comp, /uniform|uniforme/i, null, 2); if (uni && uni.getValue() !== true) uni.setValue(true, true); } catch (e5) {}
        if (cfg.center === "rostro") {
            try {
                var anc = pzFindProp(comp, /anchor|anclaje/i, null, 0), pos = pzFindProp(comp, /^position$|^posici/i, null, 1);
                var av = anc.getValue(), px = (av && av[0] > 1.5);
                var target = px ? [W / 2, H * 0.4] : [0.5, 0.4];
                anc.setValue(target, true); pos.setValue(target, true);
            } catch (e6) {}
        }
    }
    if (!scaleP) return "no encontré la propiedad de escala";
    var s = z.s, e = z.e, Z = z.scale;
    if (z.style === "corte") {
        try { scaleP.setTimeVarying(false); } catch (e7) {}
        scaleP.setValue(Z, true);
        return "";
    }
    scaleP.setTimeVarying(true);
    if (z.style === "suave") {
        pzKey(scaleP, clip, s, 100);
        pzKey(scaleP, clip, e - 0.02, Z);
    } else { // rapido: entra en ~0.3 s y se mantiene; sale suave si el plano es largo
        pzKey(scaleP, clip, s, 100);
        pzKey(scaleP, clip, Math.min(e - 0.05, s + 0.3), Z);
        if (e - s > 2.5) { pzKey(scaleP, clip, e - 0.35, Z); pzKey(scaleP, clip, e - 0.02, 100); }
    }
    return "";
}

function pivotZooms(cfgStr) {
    var cfg = JSON.parse(cfgStr);
    var seq = app.project.activeSequence;
    if (!seq) return { error: "No hay una secuencia abierta." };
    var removed = cfg.replace || cfg.only_remove ? pzRemove(seq) : 0;
    if (cfg.only_remove) return { removed: removed };
    var adj = pzFindAdj(app.project.rootItem, 0);
    if (!adj) return { error: "NO_ADJ", removed: removed };
    app.enableQE();
    var W = seq.frameSizeHorizontal, H = seq.frameSizeVertical;
    var vt = seq.videoTracks, ti = vt.numTracks - 1, created = false;
    if (ti < 0 || !pzTrackEmpty(vt[ti])) {
        var before = vt.numTracks, qs = qe.project.getActiveSequence();
        try { qs.addTracks(1, before, 0); } catch (e) {}
        if (seq.videoTracks.numTracks === before) { try { qs.addTracks(1, before, 0, 1, 0, 0, 0); } catch (e2) {} }
        if (seq.videoTracks.numTracks === before) return { error: "No pude crear una pista de video nueva. Agrega una pista vacía arriba de todo y vuelve a intentarlo.", removed: removed };
        vt = seq.videoTracks; ti = vt.numTracks - 1; created = true;
    }
    var track = vt[ti];
    var fxNames = cfg.effect === "magnify" ? ["Magnify", "Aumentar", "Agrandir", "Vergrößern", "Ingrandimento", "Ampliar"] : ["Transform", "Transformar", "Transformer", "Transformieren", "Trasforma"];
    var fx = null;
    for (var f = 0; f < fxNames.length && !fx; f++) { try { fx = qe.project.getVideoEffectByName(fxNames[f]); } catch (e3) {} }
    if (!fx) return { error: "No encontré el efecto " + fxNames[1] + " en tu Premiere.", removed: removed };
    var fps = 30;
    try { fps = 1 / seq.getSettings().videoFrameRate.seconds; } catch (e4) {}
    var tol = 0.6 / fps, done = 0, errors = [];
    var zs = cfg.zooms;
    for (var k = 0; k < zs.length; k++) {
        var z = zs[k];
        try {
            var clip = null, tries = [z.s, String(Math.round(z.s * 254016000000))];
            for (var tt = 0; tt < tries.length && !clip; tt++) {
                try { track.overwriteClip(adj, tries[tt]); } catch (eo) {}
                for (var i = 0; i < track.clips.numItems; i++) {
                    if (Math.abs(track.clips[i].start.seconds - z.s) < tol) { clip = track.clips[i]; break; }
                }
            }
            if (!clip) { errors.push(k + ": no se insertó"); continue; }
            clip.end = pzTime(z.e);
            try { clip.name = PZ_NAME; } catch (e5) {}
            var qtr = qe.project.getActiveSequence().getVideoTrackAt(ti), qc = null;
            for (var j = 0; j < qtr.numItems; j++) {
                var it = qtr.getItemAt(j);
                if (!it || String(it.type) === "Empty") continue;
                if (Math.abs(pzSecs(it.start) - z.s) < tol) { qc = it; break; }
            }
            if (!qc) { errors.push(k + ": sin acceso al clip para el efecto"); continue; }
            var nComp = clip.components.numItems;
            qc.addVideoEffect(fx);
            // volver a leer el clip para ver el efecto nuevo
            for (var i2 = 0; i2 < track.clips.numItems; i2++) {
                if (Math.abs(track.clips[i2].start.seconds - z.s) < tol) { clip = track.clips[i2]; break; }
            }
            if (clip.components.numItems <= nComp) { errors.push(k + ": no se aplicó el efecto"); continue; }
            var msg = pzApplyOne(clip, z, cfg, W, H);
            if (msg) errors.push(k + ": " + msg); else done++;
        } catch (err) { errors.push(k + ": " + err.message); }
    }
    return { done: done, total: zs.length, track: ti + 1, created: created, removed: removed, errors: errors.slice(0, 5) };
}

function pivotZoomsCheck() {
    var seq = app.project.activeSequence;
    var adj = pzFindAdj(app.project.rootItem, 0);
    var n = 0;
    if (seq) {
        for (var t = 0; t < seq.videoTracks.numTracks; t++) {
            var tr = seq.videoTracks[t];
            for (var i = 0; i < tr.clips.numItems; i++) if (String(tr.clips[i].name) === PZ_NAME) n++;
        }
    }
    return (seq ? "SEQ" : "NOSEQ") + "|" + (adj ? String(adj.name).replace(/\|/g, " ") : "") + "|" + n;
}
