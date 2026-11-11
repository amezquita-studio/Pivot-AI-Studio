

// ========== IMPORTAR ADJUNTOS DEL CHAT v1.1.0 ==========
// Importa los archivos a la carpeta "Pivot - Archivos" del proyecto. Si se pide, pone SOLO las imágenes
// en la línea de tiempo, en el cursor, en una pista de video vacía (nunca encima de tus clips).
function pivotImportFiles(cfgStr) {
    var cfg = JSON.parse(cfgStr);
    var proj = app.project, root = proj.rootItem, bin = null;
    for (var i = 0; i < root.children.numItems; i++) {
        var c = root.children[i];
        if (c && c.type === ProjectItemType.BIN && String(c.name) === "Pivot - Archivos") { bin = c; break; }
    }
    if (!bin) bin = root.createBin("Pivot - Archivos");
    if (!bin) return { error: "No pude crear la carpeta en el proyecto." };
    var before = bin.children.numItems;
    proj.importFiles(cfg.paths, true, bin, false);
    var imported = bin.children.numItems - before;
    var placed = 0, trackNo = 0;
    var seq = proj.activeSequence;
    if (cfg.timeline && seq && cfg.images && cfg.images.length) {
        var items = [];
        for (var k = 0; k < bin.children.numItems; k++) {
            var it = bin.children[k];
            for (var n = 0; n < cfg.images.length; n++) {
                if (String(it.name) === cfg.images[n]) { items.push(it); break; }
            }
        }
        if (items.length) {
            app.enableQE();
            var vt = seq.videoTracks, ti = vt.numTracks - 1;
            if (ti < 0 || !pzTrackEmpty(vt[ti])) {
                var bf = vt.numTracks, qs = qe.project.getActiveSequence();
                try { qs.addTracks(1, bf, 0); } catch (e) {}
                if (seq.videoTracks.numTracks === bf) { try { qs.addTracks(1, bf, 0, 1, 0, 0, 0); } catch (e2) {} }
                vt = seq.videoTracks;
                ti = vt.numTracks === bf ? -1 : vt.numTracks - 1;
            }
            if (ti >= 0) {
                var t = seq.getPlayerPosition().seconds;
                for (var m = 0; m < items.length; m++) {
                    try {
                        vt[ti].overwriteClip(items[m], t);
                        var last = vt[ti].clips[vt[ti].clips.numItems - 1];
                        t = last ? last.end.seconds : t + 5;
                        placed++;
                    } catch (e3) {}
                }
                trackNo = ti + 1;
            }
        }
    }
    return { imported: imported, placed: placed, track: trackNo };
}
