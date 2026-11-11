

// ========== MULTICÁMARA IA v1.1.0 (une Multicámara Auto. y Testimonio Auto.) ==========
(function () {
    const modal = document.getElementById('multicam-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'multicamForm';
    let mode = 'conversacion';
    let tracks = { name: '', video: [], audio: [], ok: false };
    let csvText = '', csvName = '';
    let st = {};
    try { st = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { st = {}; }
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const multiVals = name => Array.from(modal.querySelectorAll(`.rl-seg[data-multi="${name}"] button.on`)).map(b => b.getAttribute('data-v'));
    const SEG_NAMES = Array.from(modal.querySelectorAll('.rl-seg[data-name]')).map(s => s.getAttribute('data-name'));
    const RITMO_HINT = {
        conversacion: { tranquilo: 'Planos de al menos 2.5 s; varía después de 25 s.', normal: 'Planos de al menos 1.8 s; varía después de 14 s.', dinamico: 'Planos de al menos 1.2 s; varía después de 8 s.' },
        una_persona: { tranquilo: 'Cambia de ángulo cada 10-18 s.', normal: 'Cambia de ángulo cada 6-12 s.', dinamico: 'Cambia de ángulo cada 3-7 s.' }
    };
    const SRC_HINT = {
        microfonos: 'Gratis e instantáneo: usa el volumen de la pista de cada persona. Ideal si cada uno tiene su micrófono.',
        ia: 'Para un solo micrófono: Gemini escucha el audio y reconoce las voces (necesita la llave de Gemini).',
        csv: 'En Premiere: Texto > Transcripción > Exportar a CSV, con los oradores identificados.'
    };

    function save() {
        try {
            const s = Object.assign({}, st, { mode, wide: $('mc-wide').value, uso: multiVals('general_uso') });
            SEG_NAMES.forEach(k => { s[k] = segVal(k); });
            st = s;
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function vOptions(sel, withNone, noneLabel) {
        sel.innerHTML = '';
        if (withNone) { const o = document.createElement('option'); o.value = '0'; o.textContent = noneLabel; sel.appendChild(o); }
        tracks.video.forEach(t => {
            const o = document.createElement('option');
            o.value = String(t.i);
            o.textContent = `V${t.i}${t.name && t.name !== 'Video ' + t.i ? ' · ' + t.name : ''}${t.clips ? '' : ' (vacía)'}`;
            sel.appendChild(o);
        });
    }
    const cams = () => tracks.video.filter(t => t.cov >= 50).map(t => t.i);
    const voiceTracks = () => { const a = tracks.audio.filter(t => t.clips > 0); return a.length ? a : tracks.audio; };
    function rowKeys() {
        if (mode === 'una_persona') return [];
        if (segVal('fuente') === 'microfonos') return voiceTracks().map(t => ({ key: String(t.i), label: `🎚️ A${t.i}`, sub: t.name && t.name !== 'Audio ' + t.i ? t.name : '' }));
        const n = parseInt(segVal('personas'), 10) || 2;
        return Array.from({ length: n }, (_, k) => ({ key: String(k + 1), label: `👤 Persona ${k + 1}`, sub: '' }));
    }
    function defaultMap(keys) {
        const c = cams().length ? cams() : tracks.video.map(t => t.i);
        const m = {};
        keys.forEach((k, idx) => { m[k.key] = c[idx] || 0; });
        return m;
    }
    function buildMap() {
        const box = $('mc-map');
        box.innerHTML = '';
        if (!tracks.video.length) {
            box.appendChild(kitEl('div', 'mc-empty', tracks.ok ? 'Tu secuencia no tiene pistas de video.' : 'Abre la secuencia con tus cámaras en Premiere y pulsa ↻ Leer secuencia. Cada cámara va en su propia pista de video (V1, V2, V3...), sincronizadas.'));
            $('mc-wide').innerHTML = '<option value="0">Ninguno</option>';
            return;
        }
        const wideSel = $('mc-wide');
        const prevWide = wideSel.value || st.wide;
        vOptions(wideSel, true, 'Ninguno');
        if (mode === 'una_persona') {
            $('mc-map-title').textContent = 'Cámaras que se alternan';
            const saved = (st.camsSolo || []).filter(v => tracks.video.some(t => t.i === v));
            const on = saved.length ? saved : (cams().length ? cams() : tracks.video.map(t => t.i));
            const wrap = kitEl('div', 'rl-seg rl-multi mc-cams');
            tracks.video.forEach(t => {
                const b = kitEl('button', on.includes(t.i) ? 'on' : '', `🎥 V${t.i}${t.name && t.name !== 'Video ' + t.i ? ' · ' + t.name : ''}`);
                b.type = 'button';
                b.setAttribute('data-v', String(t.i));
                b.onclick = () => { b.classList.toggle('on'); st.camsSolo = Array.from(wrap.querySelectorAll('button.on')).map(x => parseInt(x.getAttribute('data-v'), 10)); save(); };
                wrap.appendChild(b);
            });
            box.appendChild(wrap);
        } else {
            const src = segVal('fuente');
            $('mc-map-title').textContent = src === 'microfonos' ? 'Micrófono de cada persona → su cámara' : 'Cámara de cada persona';
            const keys = rowKeys();
            const memKey = 'map_' + (src === 'microfonos' ? 'mics' : 'people');
            const saved = st[memKey] || {};
            const def = defaultMap(keys);
            keys.forEach(k => {
                const row = kitEl('div', 'mc-row');
                const name = kitEl('div', 'mc-row-name', k.label);
                if (k.sub) name.appendChild(kitEl('small', '', k.sub));
                row.appendChild(name);
                const sel = document.createElement('select');
                vOptions(sel, true, src === 'microfonos' ? 'No es una persona' : 'Sin cámara (plano general)');
                const v = saved[k.key] !== undefined && (saved[k.key] === 0 || tracks.video.some(t => t.i === saved[k.key])) ? saved[k.key] : def[k.key];
                sel.value = String(v || 0);
                sel.setAttribute('data-key', k.key);
                sel.onchange = () => { st[memKey] = Object.assign({}, st[memKey] || {}, { [k.key]: parseInt(sel.value, 10) }); save(); };
                row.appendChild(sel);
                box.appendChild(row);
            });
        }
        // plano general: lo guardado, o la cámara que sobra
        let w = prevWide && tracks.video.some(t => String(t.i) === String(prevWide)) ? String(prevWide) : '';
        if (!w && st.wide === undefined) {
            const used = mode === 'una_persona' ? [] : Array.from(box.querySelectorAll('select')).map(s => parseInt(s.value, 10));
            const extra = cams().filter(c => !used.includes(c));
            w = mode === 'conversacion' && extra.length ? String(extra[0]) : '0';
        }
        wideSel.value = w || '0';
    }
    function refreshUI() {
        const src = segVal('fuente');
        modal.querySelectorAll('#mc-modes .st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === mode));
        modal.querySelectorAll('[data-modes]').forEach(el => {
            let show = el.getAttribute('data-modes').split(' ').includes(mode);
            if (show && el.hasAttribute('data-src')) show = el.getAttribute('data-src').split(' ').includes(src);
            el.style.display = show ? '' : 'none';
        });
        $('mc-src-hint').textContent = SRC_HINT[src] || '';
        $('mc-ritmo-hint').textContent = (RITMO_HINT[mode] || {})[segVal('ritmo')] || '';
        $('mc-csv').textContent = csvName ? `📄 ${csvName} (cambiar)` : '📄 Elegir transcripción (.csv o .txt exportada de Premiere con oradores)';
        buildMap();
    }
    function readTracks(done) {
        $('mc-seq-info').textContent = 'Leyendo la secuencia...';
        const code = "(function(){var s=app.project.activeSequence;if(!s)return 'NOSEQ';var end=parseFloat(s.end)/254016000000;var out=[];" +
            "function rd(col,tag){for(var i=0;i<col.numTracks;i++){var t=col[i],n=t.clips.numItems,cov=0;for(var j=0;j<n;j++){var c=t.clips[j];cov+=c.end.seconds-c.start.seconds;}" +
            "out.push(tag+'|'+(i+1)+'|'+String(t.name).replace(/[|;]/g,' ')+'|'+n+'|'+(end>0?Math.round(100*cov/end):0));}}" +
            "rd(s.videoTracks,'V');rd(s.audioTracks,'A');return String(s.name).replace(/[|;]/g,' ')+';;'+out.join(';');})()";
        try {
            csInterface.evalScript(code, res => {
                tracks = { name: '', video: [], audio: [], ok: false };
                if (res && res !== 'NOSEQ' && res.indexOf(';;') >= 0 && res.indexOf('EvalScript error') < 0) {
                    const parts = res.split(';;');
                    tracks.name = parts[0];
                    tracks.ok = true;
                    (parts[1] || '').split(';').forEach(r => {
                        const f = r.split('|');
                        if (f.length < 5) return;
                        const t = { i: parseInt(f[1], 10), name: f[2], clips: parseInt(f[3], 10) || 0, cov: Math.min(100, parseInt(f[4], 10) || 0) };
                        (f[0] === 'V' ? tracks.video : tracks.audio).push(t);
                    });
                    const nv = tracks.video.filter(t => t.clips).length, na = tracks.audio.filter(t => t.clips).length;
                    $('mc-seq-info').textContent = `Secuencia "${tracks.name}": ${nv} pista(s) de video y ${na} de audio con clips. Cada cámara debe estar en su propia pista, sincronizada.`;
                } else {
                    $('mc-seq-info').textContent = res === 'NOSEQ' ? 'No hay una secuencia abierta en Premiere.' : 'No pude leer la secuencia.';
                }
                refreshUI();
                if (done) done();
            });
        } catch (e) {
            $('mc-seq-info').textContent = 'No pude leer la secuencia.';
            refreshUI();
        }
    }

    $('mc-modes').addEventListener('click', e => {
        const b = e.target.closest('.st-mode'); if (!b) return;
        mode = b.getAttribute('data-v');
        save(); refreshUI();
    });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v'));
        save(); refreshUI();
    }));
    modal.querySelectorAll('.rl-seg[data-multi]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        b.classList.toggle('on'); save();
    }));
    $('mc-wide').addEventListener('change', save);
    $('mc-refresh').addEventListener('click', () => readTracks());
    $('mc-csv').addEventListener('click', () => {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.csv,.txt';
        input.onchange = ev => {
            const file = ev.target.files[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = r => {
                csvText = String(r.target.result || '');
                csvName = file.name;
                const spk = {};
                (csvText.match(/(speaker|orador|hablante)\s*(\d+)/gi) || []).forEach(m => { spk[m.replace(/\D/g, '')] = 1; });
                const n = Object.keys(spk).length;
                if (n >= 2 && n <= 5) setSeg('personas', String(n));
                save(); refreshUI();
            };
            reader.readAsText(file);
        };
        input.click();
    });
    $('mc-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    window.openMulticamModal = function () {
        SEG_NAMES.forEach(k => { if (st[k]) setSeg(k, st[k]); });
        if (Array.isArray(st.uso)) modal.querySelectorAll('.rl-seg[data-multi="general_uso"] button').forEach(b => b.classList.toggle('on', st.uso.includes(b.getAttribute('data-v'))));
        mode = st.mode || 'conversacion';
        refreshUI();
        modal.style.display = 'flex';
        readTracks();
    };

    function warn(el, msg) {
        if (el) { el.classList.remove('rl-warn'); void el.offsetWidth; el.classList.add('rl-warn'); }
        $('mc-seq-info').textContent = '⚠️ ' + msg;
    }
    $('mc-run').addEventListener('click', () => {
        if (!tracks.video.length) return warn($('mc-map'), 'Abre la secuencia con tus cámaras y pulsa ↻ Leer secuencia.');
        const wide = parseInt($('mc-wide').value, 10) || 0;
        const src = segVal('fuente');
        const opts = { modo: mode, ritmo: segVal('ritmo'), general: wide };
        if (mode === 'una_persona') {
            const c = Array.from($('mc-map').querySelectorAll('button.on')).map(b => parseInt(b.getAttribute('data-v'), 10)).filter(v => v !== wide);
            if (c.length + (wide ? 1 : 0) < 2) return warn($('mc-map'), 'Elige al menos 2 cámaras para alternar.');
            if (!c.length) return warn($('mc-map'), 'Elige al menos una cámara además del plano general.');
            opts.camaras = c;
        } else {
            const map = {};
            $('mc-map').querySelectorAll('select').forEach(s => { const v = parseInt(s.value, 10); if (v) map[s.getAttribute('data-key')] = v; });
            const n = Object.keys(map).length;
            if (src === 'microfonos' && n < 2) return warn($('mc-map'), 'Asigna una cámara a al menos 2 micrófonos. Si todos hablan por un solo micrófono, elige "La IA reconoce las voces".');
            if (src !== 'microfonos' && !n) return warn($('mc-map'), 'Asigna una cámara a cada persona.');
            if (new Set(Object.values(map).concat(wide ? [wide] : [])).size < 2) return warn($('mc-map'), 'Se necesitan al menos 2 cámaras distintas.');
            if (wide && Object.values(map).includes(wide)) return warn($('mc-wide'), `V${wide} es la cámara de una persona: elige otro plano general o "Ninguno".`);
            if (src === 'csv' && !csvText) return warn($('mc-csv'), 'Elige el archivo de transcripción.');
            Object.assign(opts, {
                fuente: src, map, reacciones: segVal('reacciones') !== 'no', anticipar: parseFloat(segVal('anticipar')) || 0,
                general_ambos: multiVals('general_uso').includes('ambos'), general_silencio: multiVals('general_uso').includes('silencio'),
                pistas: segVal('pistas') || 'todas', texto: src === 'csv' ? csvText : ''
            });
        }
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `multicam_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action multicam_v2 @file:' + tmpFile;
            handleSend(`🎥 Multicámara IA · ${mode === 'conversacion' ? '🎙️ Conversación' : '🎬 Una persona'}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar Multicámara IA: ${err.message}`, 'ai');
        }
    });
})();

function renderMulticamCards(res) {
    if (!res || !Array.isArray(res.stats)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `🎥 ${res.new_name}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.mode === 'una_persona' ? 'Una persona' : 'Conversación'].join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const chips = kitEl('div', 'kit-chips');
    [`✂️ ${res.cuts} cambios de cámara`, `⏱️ Plano promedio ${res.avg} s`, '🔒 Tu secuencia original no se tocó'].forEach(t => chips.appendChild(kitEl('span', 'kit-chip', t)));
    body.appendChild(chips);
    const bars = kitEl('div', 'mc-bars');
    res.stats.forEach(s => {
        const row = kitEl('div', 'mc-bar');
        row.appendChild(kitEl('span', 'mc-bar-name', `${s.cam} · ${s.label}`));
        const tr = kitEl('div', 'mc-bar-track');
        const fill = kitEl('div', 'mc-bar-fill');
        fill.style.width = Math.max(2, Math.min(100, s.pct)) + '%';
        tr.appendChild(fill);
        row.appendChild(tr);
        row.appendChild(kitEl('span', 'mc-bar-val', `${s.pct}% · ${Math.round(s.seconds)} s`));
        bars.appendChild(row);
    });
    body.appendChild(bars);
    if ((res.first || []).length) {
        body.appendChild(kitEl('div', 'kit-clip-why', 'Primeros cortes:'));
        const cuts = kitEl('div', 'mc-cuts');
        res.first.forEach(c => cuts.appendChild(kitEl('span', 'mc-cut', `${c.clock} ${c.cam}`)));
        body.appendChild(cuts);
    }
    body.appendChild(kitEl('div', 'kit-clip-why', '💡 Cada cámara sigue en su pista: si quieres cambiar un plano, alarga o recorta el clip de esa pista.'));
    card.appendChild(body);
    content.appendChild(card);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}
