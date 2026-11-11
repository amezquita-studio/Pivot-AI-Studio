

// ========== ESTRATEGIA IA v1.1.0 (une Estrategia IA y Estrategia de YouTube) ==========
const STRAT_REMOVE_JSX = "(function(){var s=app.project.activeSequence;if(!s)return JSON.stringify({error:'No hay secuencia activa.'});var ms=s.markers,del=[],m=ms.getFirstMarker();while(m){if(String(m.name||'').indexOf('(Pivot)')===0)del.push(m);m=ms.getNextMarker(m);}for(var i=0;i<del.length;i++){ms.deleteMarker(del[i]);}return JSON.stringify({success:true,removed:del.length});})()";

function stratJump(sec) {
    const ticks = String(Math.round(Math.max(0, Number(sec) || 0) * 254016000000));
    csInterface.evalScript(`(function(){var s=app.project.activeSequence;if(!s)return 'no';s.setPlayerPosition('${ticks}');return 'ok';})()`, () => {});
}

(function () {
    const modal = document.getElementById('strat-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'stratForm';
    let mode = 'director';
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const tipos = () => Array.from(modal.querySelectorAll('#st-tipos button.on')).map(b => b.getAttribute('data-v'));
    const ytCreds = () => ({ key: localStorage.getItem('youtubeAPI') || '', channel: localStorage.getItem('youtubeChannel') || '' });
    function setMode(m) {
        mode = m;
        modal.querySelectorAll('.st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === m));
        const show = (id, on) => { $(id).style.display = on ? '' : 'none'; };
        show('st-sec-tipos', m === 'director');
        show('st-sec-estilo', m === 'director');
        show('st-sec-marcas', m === 'director' || m === 'retencion');
        show('st-sec-ideas', m === 'ideas');
        show('st-sec-audio', m !== 'ideas');
        const yt = m === 'retencion' || m === 'ideas';
        const c = ytCreds();
        const hint = $('st-yt-hint');
        hint.style.display = yt ? '' : 'none';
        hint.classList.toggle('warn', yt && !(c.key && c.channel));
        hint.textContent = !yt ? '' : (c.key && c.channel)
            ? (m === 'retencion' ? 'Usa tus videos más vistos. Si conectaste YouTube Analytics en el panel del canal, también su retención real.' : 'Usa tus últimos 50 videos: los más vistos, los que crecen más rápido y los que menos funcionaron.')
            : 'Necesita tu YouTube API Key y tu Channel ID en Ajustes API.';
    }
    function save() {
        try {
            localStorage.setItem(STORE, JSON.stringify({ mode, tipos: tipos(), cantidad: segVal('cantidad'), reemplazar: segVal('reemplazar'),
                formato: segVal('formato'), cantidad_ideas: segVal('cantidad_ideas'), pistas: segVal('pistas'),
                tr: $('st-tr').value, estilo: $('st-estilo').value, tema: $('st-tema').value }));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            if (Array.isArray(s.tipos) && s.tipos.length) modal.querySelectorAll('#st-tipos button').forEach(b => b.classList.toggle('on', s.tipos.includes(b.getAttribute('data-v'))));
            ['cantidad', 'reemplazar', 'formato', 'cantidad_ideas', 'pistas'].forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.tr) $('st-tr').value = s.tr;
            if (s.estilo !== undefined) $('st-estilo').value = s.estilo;
            if (s.tema !== undefined) $('st-tema').value = s.tema;
            return s.mode || 'director';
        } catch (e) { return 'director'; }
    }
    $('st-modes').addEventListener('click', e => { const b = e.target.closest('.st-mode'); if (b) { setMode(b.getAttribute('data-v')); save(); } });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); save();
    }));
    $('st-tipos').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { b.classList.toggle('on'); save(); } });
    ['st-tr', 'st-estilo', 'st-tema'].forEach(id => $(id).addEventListener('change', save));
    $('st-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    window.openStratModal = function (preset) {
        const saved = load();
        setMode(preset || saved);
        modal.style.display = 'flex';
    };

    $('st-run').addEventListener('click', () => {
        const c = ytCreds();
        if ((mode === 'retencion' || mode === 'ideas') && !(c.key && c.channel)) {
            $('st-yt-hint').classList.add('rl-warn'); setTimeout(() => $('st-yt-hint').classList.remove('rl-warn'), 900); return;
        }
        if (mode === 'director' && !tipos().length) {
            $('st-tipos').classList.add('rl-warn'); setTimeout(() => $('st-tipos').classList.remove('rl-warn'), 900); return;
        }
        const opts = {
            modo: mode, tipos: tipos(), cantidad: segVal('cantidad'), reemplazar: segVal('reemplazar') !== 'no',
            formato: segVal('formato'), cantidad_ideas: parseInt(segVal('cantidad_ideas'), 10) || 5, tema: $('st-tema').value.trim(),
            estilo: $('st-estilo').value.trim(), pistas: segVal('pistas'), transcripcion: $('st-tr').value
        };
        if (mode === 'retencion' || mode === 'ideas') { opts.yt_key = c.key; opts.yt_channel = c.channel; }
        const labels = { director: '🎬 Director de edición', retencion: '📈 Retención con tu canal', ideas: '💡 Ideas para tu canal', gancho: '🪝 Revisión del gancho' };
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `estrategia_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action estrategia_v2 @file:' + tmpFile;
            handleSend(`✨ Estrategia IA · ${labels[mode]}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar la estrategia: ${err.message}`, 'ai');
        }
    });
})();

function stratList(title, items, cls) {
    const box = kitEl('div', 'content-section');
    const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', title));
    box.appendChild(sh);
    const ul = kitEl('ul', 'st-list' + (cls ? ' ' + cls : ''));
    items.forEach(x => ul.appendChild(kitEl('li', '', x)));
    box.appendChild(ul);
    return box;
}

function renderStratCards(res) {
    if (!res || !res.mode) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `✨ ${res.title} · ${res.name || ''}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.engine].filter(Boolean).join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');

    if (res.mode === 'gancho' && res.score != null) {
        const sc = kitEl('div', 'st-score');
        const n = kitEl('div', 'st-score-num ' + (res.score >= 8 ? 'good' : res.score >= 5 ? 'mid' : 'bad'), `${res.score}/10`);
        sc.appendChild(n);
        sc.appendChild(kitEl('div', 'st-score-txt', res.verdict || ''));
        body.appendChild(sc);
    }
    if (res.summary) body.appendChild(kitEl('div', 'kit-summary', res.summary));
    if (res.data_note) body.appendChild(kitEl('div', 'kit-note st-data', res.data_note));
    if ((res.insights || []).length) body.appendChild(stratList('LO QUE RETIENE A TU AUDIENCIA', res.insights));

    if ((res.markers || []).length && res.mode !== 'gancho') {
        const box = kitEl('div', 'content-section');
        const sh = kitEl('div', 'content-section-header');
        sh.appendChild(kitEl('span', '', `${res.markers.length} MARCADORES EN TU SECUENCIA · CLIC EN EL MINUTO PARA IR`));
        const acts = kitEl('div', 'kit-head-actions');
        const cp = kitEl('button', 'content-copy-btn', '📋 Copiar');
        cp.onclick = () => kitCopy(res.markers.map(m => `[${m.clock}] ${m.label}: ${m.title}\n   ${m.comment}`).join('\n'), cp);
        const rm = kitEl('button', 'content-copy-btn', '🗑️ Quitar marcadores');
        rm.title = 'Borra de la secuencia activa solo los marcadores creados por Pivot';
        rm.onclick = () => csInterface.evalScript(STRAT_REMOVE_JSX, r => {
            let d = {}; try { d = JSON.parse(r); } catch (e) {}
            rm.textContent = d.error ? '⚠️ ' + d.error : `✅ ${d.removed || 0} quitados`;
        });
        acts.appendChild(cp); acts.appendChild(rm); sh.appendChild(acts);
        box.appendChild(sh);
        res.markers.forEach(m => {
            const row = kitEl('div', 'st-marker');
            const t = kitEl('button', 'st-time', m.clock);
            t.title = 'Ir a este momento en Premiere';
            t.onclick = () => stratJump(m.time);
            row.appendChild(t);
            const txt = kitEl('div', 'st-marker-text');
            const top = kitEl('div', 'st-marker-top');
            top.appendChild(kitEl('span', `st-badge st-c${m.color}`, `${m.emoji} ${m.label}`));
            top.appendChild(kitEl('b', '', m.title));
            txt.appendChild(top);
            if (m.comment) txt.appendChild(kitEl('div', 'kit-clip-why', m.comment));
            row.appendChild(txt);
            box.appendChild(row);
        });
        body.appendChild(box);
    }

    if (res.mode === 'gancho') {
        if ((res.opening || []).length) {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', 'ASÍ EMPIEZA TU VIDEO'));
            box.appendChild(sh);
            res.opening.forEach(l => {
                const row = kitEl('div', 'st-marker');
                const t = kitEl('button', 'st-time', l.clock); t.onclick = () => stratJump(l.time);
                row.appendChild(t); row.appendChild(kitEl('div', 'st-marker-text', l.text));
                box.appendChild(row);
            });
            body.appendChild(box);
        }
        if ((res.strengths || []).length) body.appendChild(stratList('LO QUE FUNCIONA', res.strengths, 'good'));
        if ((res.problems || []).length) body.appendChild(stratList('LO QUE FALLA', res.problems, 'bad'));
        (res.alternatives || []).forEach((a, i) => {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', `GANCHO ALTERNATIVO ${i + 1}`));
            const cp = kitEl('button', 'content-copy-btn', '📋 Copiar'); cp.onclick = () => kitCopy(a.hook, cp);
            sh.appendChild(cp); box.appendChild(sh);
            const c = kitEl('div', 'content-section-content');
            c.appendChild(kitEl('b', '', a.hook));
            if (a.how) c.appendChild(kitEl('div', 'kit-clip-why', '🎬 ' + a.how));
            if (a.why) c.appendChild(kitEl('div', 'kit-clip-why', '💡 ' + a.why));
            box.appendChild(c); body.appendChild(box);
        });
        if ((res.tips || []).length) body.appendChild(stratList('CONSEJOS PARA EL INICIO', res.tips));
    }

    if (res.mode === 'ideas') {
        (res.ideas || []).forEach((it, i) => {
            const box = kitEl('div', 'st-idea');
            const top = kitEl('div', 'st-marker-top');
            top.appendChild(kitEl('span', 'st-badge st-c6', `${i + 1} · ${it.format || 'Video'}`));
            if (it.difficulty) top.appendChild(kitEl('span', 'kit-meta', `dificultad ${it.difficulty}`));
            const cp = kitEl('button', 'content-copy-btn', '📋');
            cp.title = 'Copiar idea';
            cp.onclick = () => kitCopy(`${it.title}\nMiniatura: ${it.thumbnail}\nGancho: ${it.hook}\nPor qué: ${it.why}`, cp);
            top.appendChild(cp);
            box.appendChild(top);
            box.appendChild(kitEl('div', 'st-idea-title', it.title));
            if (it.thumbnail) box.appendChild(kitEl('div', 'kit-clip-why', '🖼️ ' + it.thumbnail));
            if (it.hook) box.appendChild(kitEl('div', 'kit-clip-why', '🪝 ' + it.hook));
            if (it.why) box.appendChild(kitEl('div', 'kit-clip-why', '📈 ' + it.why));
            body.appendChild(box);
        });
    }

    if (res.txt) {
        const foot = kitEl('div', 'kit-foot');
        foot.appendChild(kitEl('span', 'kit-path', '💾 ' + res.txt));
        const open = kitEl('button', 'content-copy-btn', '📂 Abrir carpeta');
        open.onclick = () => {
            try {
                const cp = require('child_process');
                const p = String(res.txt).replace(/"/g, '');
                if (process.platform === 'win32') cp.exec(`explorer /select,"${p}"`);
                else cp.spawn('open', ['-R', p]);
            } catch (e) { kitCopy(res.txt, open); }
        };
        foot.appendChild(open);
        body.appendChild(foot);
    }
    card.appendChild(body);
    content.appendChild(card);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}
