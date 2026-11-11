

// ========== CLIPS IA v1.1.0 (une Extraer Reels, Crear Hooks y Segmentos) ==========
(function () {
    const modal = document.getElementById('clips-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'clipsForm';
    let mode = 'reels';
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const SEG_NAMES = Array.from(modal.querySelectorAll('.rl-seg[data-name]')).map(s => s.getAttribute('data-name'));
    function setMode(m) {
        mode = m;
        modal.querySelectorAll('#cl-modes .st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === m));
        modal.querySelectorAll('[data-modes]').forEach(el => { el.style.display = el.getAttribute('data-modes').split(' ').includes(m) ? '' : 'none'; });
    }
    function save() {
        try {
            const s = { mode, tr: $('cl-tr').value, ins: $('cl-ins').value, fmt: {} };
            SEG_NAMES.forEach(k => { s[k] = segVal(k); });
            const prev = JSON.parse(localStorage.getItem(STORE) || '{}');
            s.fmt = Object.assign({}, prev.fmt || {}, { [mode]: segVal('formato') });
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            SEG_NAMES.forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.tr) $('cl-tr').value = s.tr;
            if (s.ins !== undefined) $('cl-ins').value = s.ins;
            return s;
        } catch (e) { return {}; }
    }
    function applyModeFormat(s) {
        // Reels en vertical y hooks en el formato original salvo que el usuario haya elegido otra cosa
        const fmt = (s && s.fmt && s.fmt[mode]) || (mode === 'reels' ? 'vertical' : 'original');
        setSeg('formato', fmt);
    }
    $('cl-modes').addEventListener('click', e => {
        const b = e.target.closest('.st-mode'); if (!b) return;
        setMode(b.getAttribute('data-v'));
        let s = {}; try { s = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (x) {}
        applyModeFormat(s); save();
    });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); save();
    }));
    ['cl-tr', 'cl-ins'].forEach(id => $(id).addEventListener('change', save));
    $('cl-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });
    window.openClipsModal = function (preset) {
        const s = load();
        setMode(preset || s.mode || 'reels');
        applyModeFormat(s);
        modal.style.display = 'flex';
    };

    $('cl-run').addEventListener('click', () => {
        const p = { reels: 'r_', hooks: 'h_', segmentos: 's_' }[mode];
        const opts = {
            modo: mode, cantidad: segVal(p + 'cantidad'), duracion: segVal(p + 'duracion'),
            corte: segVal('r_corte'), formato: mode === 'segmentos' ? 'original' : segVal('formato'),
            silencios: mode !== 'segmentos' && segVal('silencios') !== 'no',
            salida: mode === 'hooks' ? segVal('h_salida') : segVal('salida'),
            instrucciones: $('cl-ins').value.trim(), pistas: segVal('pistas'), transcripcion: $('cl-tr').value
        };
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `clips_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action clips_ia @file:' + tmpFile;
            const labels = { reels: '📱 Reels', hooks: '🪝 Hooks', segmentos: '✂️ Segmentos' };
            handleSend(`✂️ Clips IA · ${labels[mode]}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar Clips IA: ${err.message}`, 'ai');
        }
    });
})();

function renderClipsCards(res) {
    if (!res || !Array.isArray(res.items)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    const icon = { reels: '📱', hooks: '🪝', segmentos: '✂️' }[res.mode] || '✂️';
    head.appendChild(kitEl('span', '', `${icon} ${res.items.length} ${res.label} · ${res.name}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.engine].filter(Boolean).join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const tags = [];
    if (res.vertical) tags.push('📱 Vertical 1080x1920');
    if (res.silences) tags.push('✂️ Sin silencios');
    (res.sequences || []).forEach(s => tags.push(`🎬 ${s.name}`));
    const chips = kitEl('div', 'kit-chips');
    tags.forEach(t => chips.appendChild(kitEl('span', 'kit-chip', t)));
    body.appendChild(chips);
    res.items.forEach((it, i) => {
        const box = kitEl('div', 'st-idea');
        const top = kitEl('div', 'st-marker-top');
        top.appendChild(kitEl('span', 'st-time', it.range || it.clock));
        top.appendChild(kitEl('span', 'kit-meta', `${Math.round(it.seconds)} s${it.parts > 1 ? ' · ' + it.parts + ' fragmentos' : ''}`));
        if (it.score) top.appendChild(kitEl('span', 'st-badge ' + (it.score >= 85 ? 'st-c0' : it.score >= 70 ? 'st-c4' : 'st-c3'), `${it.score}/100`));
        const parts = [it.title, it.hook_text ? 'Texto en pantalla: ' + it.hook_text : '', it.caption ? 'Descripción: ' + it.caption : ''].filter(Boolean);
        const cp = kitEl('button', 'content-copy-btn', '📋');
        cp.title = 'Copiar título, texto y descripción';
        cp.onclick = () => kitCopy(parts.join('\n'), cp);
        top.appendChild(cp);
        box.appendChild(top);
        box.appendChild(kitEl('div', 'st-idea-title', `${i + 1}. ${it.title}`));
        if (it.hook_text) box.appendChild(kitEl('div', 'kit-clip-why', '🔤 ' + it.hook_text));
        if (it.why) box.appendChild(kitEl('div', 'kit-clip-why', '💡 ' + it.why));
        if (it.caption) box.appendChild(kitEl('div', 'kit-clip-why', '📝 ' + it.caption));
        if ((it.keywords || []).length) box.appendChild(kitEl('div', 'kit-clip-why', '🏷️ ' + it.keywords.join(', ')));
        body.appendChild(box);
    });
    if (res.txt) {
        const foot = kitEl('div', 'kit-foot');
        foot.appendChild(kitEl('span', 'kit-path', '💾 ' + res.txt));
        const open = kitEl('button', 'content-copy-btn', '📂 Abrir carpeta');
        open.onclick = () => {
            try {
                const cpx = require('child_process');
                const p = String(res.txt).replace(/"/g, '');
                if (process.platform === 'win32') cpx.exec(`explorer /select,"${p}"`);
                else cpx.spawn('open', ['-R', p]);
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
