

// ========== KIT DE PUBLICACIÓN v1.1.0 (antes Contenido Redes) ==========
(function () {
    const modal = document.getElementById('kit-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'kitForm';
    let fileText = '', fileName = '';
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const nets = () => Array.from(modal.querySelectorAll('#kit-nets button.on')).map(b => b.getAttribute('data-v'));
    const TEXT_IDS = ['kit-tr', 'kit-lang', 'kit-tone', 'kit-goal', 'kit-kw', 'kit-aud', 'kit-cta', 'kit-brand'];
    function refresh() {
        const file = segVal('fuente') === 'archivo';
        $('kit-seq-opts').style.display = file ? 'none' : '';
        $('kit-file-opts').style.display = file ? '' : 'none';
        $('kit-tr').closest('.rl-field').style.display = file ? 'none' : '';
        $('kit-src-hint').textContent = file ? 'Sube la transcripción si no quieres analizar el audio.' : 'Usa el audio de la secuencia activa tal como quedó editada.';
    }
    function save() {
        try {
            const s = { nets: nets(), fuente: segVal('fuente'), pistas: segVal('pistas'), emojis: segVal('emojis') };
            TEXT_IDS.forEach(id => { s[id] = $(id).value; });
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            if (Array.isArray(s.nets) && s.nets.length) modal.querySelectorAll('#kit-nets button').forEach(b => b.classList.toggle('on', s.nets.includes(b.getAttribute('data-v'))));
            ['fuente', 'pistas', 'emojis'].forEach(k => { if (s[k]) setSeg(k, s[k]); });
            TEXT_IDS.forEach(id => { if (s[id] !== undefined) $(id).value = s[id]; });
        } catch (e) {}
    }
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); refresh(); save();
    }));
    $('kit-nets').addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        b.classList.toggle('on'); save();
    });
    TEXT_IDS.forEach(id => $(id).addEventListener('change', save));
    $('kit-file-btn').addEventListener('click', () => {
        const input = document.createElement('input');
        input.type = 'file'; input.accept = '.srt,.vtt,.txt,.csv';
        input.onchange = ev => {
            const f = ev.target.files[0]; if (!f) return;
            const r = new FileReader();
            r.onload = x => { fileText = String(x.target.result || ''); fileName = f.name; $('kit-file-name').textContent = `✅ ${f.name}`; };
            r.readAsText(f);
        };
        input.click();
    });
    $('kit-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });
    window.openKitModal = function () { load(); refresh(); modal.style.display = 'flex'; };

    $('kit-run').addEventListener('click', () => {
        const redes = nets();
        if (!redes.length) { $('kit-nets').classList.add('rl-warn'); setTimeout(() => $('kit-nets').classList.remove('rl-warn'), 900); return; }
        const fuente = segVal('fuente');
        if (fuente === 'archivo' && !fileText.trim()) { $('kit-file-name').textContent = 'Elige primero el archivo de la transcripción.'; return; }
        const opts = {
            redes, fuente, pistas: segVal('pistas'), transcripcion: $('kit-tr').value, idioma: $('kit-lang').value,
            tono: $('kit-tone').value, objetivo: $('kit-goal').value, keywords: $('kit-kw').value.trim(),
            publico: $('kit-aud').value.trim(), cta: $('kit-cta').value.trim(), marca: $('kit-brand').value.trim(),
            emojis: segVal('emojis') !== 'no'
        };
        if (fuente === 'archivo') { opts.texto = fileText; opts.nombre = fileName.replace(/\.[^.]+$/, ''); }
        kitSend('/action kit_publicacion', opts, `🚀 Kit de Publicación: ${redes.length} red${redes.length === 1 ? '' : 'es'}${fuente === 'archivo' ? ' (desde ' + fileName + ')' : ''}`);
        save();
        modal.style.display = 'none';
    });
})();

function kitSend(cmd, payload, label) {
    try {
        const tmpDir = path.join(require('os').tmpdir(), 'pivot');
        fs.mkdirSync(tmpDir, { recursive: true });
        const tmpFile = path.join(tmpDir, `kit_${Date.now()}.json`);
        fs.writeFileSync(tmpFile, JSON.stringify(payload), 'utf8');
        promptInput.value = cmd + ' @file:' + tmpFile;
        handleSend(label);
    } catch (err) {
        addMessage(`❌ No se pudo preparar el kit: ${err.message}`, 'ai');
    }
}

function kitCopy(text, btn) {
    const done = () => { if (btn) { const o = btn.textContent; btn.textContent = '✅ Copiado'; setTimeout(() => { btn.textContent = o; }, 1500); } };
    try {
        navigator.clipboard.writeText(text).then(done, () => { kitCopyFallback(text); done(); });
    } catch (e) { kitCopyFallback(text); done(); }
}
function kitCopyFallback(text) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    ta.remove();
}

function kitEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
}

function kitCounter(text, limit) {
    if (!limit) return null;
    const n = Array.from(text || '').length;
    const c = kitEl('span', 'kit-count' + (n > limit ? ' over' : ''), `${n}/${limit}`);
    c.title = n > limit ? 'Pasa el límite de esta red' : 'Caracteres usados / límite de la red';
    return c;
}

function kitBuildNetworkCard(kit, card) {
    const wrap = kitEl('div', 'content-card-container kit-card');
    wrap.setAttribute('data-network', card.network);
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `${card.icon} ${card.label}`));
    const actions = kitEl('div', 'kit-head-actions');
    const copyAll = kitEl('button', 'content-copy-btn', '📋 Copiar todo');
    const regen = kitEl('button', 'content-copy-btn', '🔁 Regenerar');
    regen.title = 'Crear otra versión solo para esta red (no repite la transcripción)';
    actions.appendChild(copyAll); actions.appendChild(regen);
    head.appendChild(actions);
    wrap.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const chosen = {};
    (card.sections || []).forEach(sec => {
        const box = kitEl('div', 'content-section');
        const sh = kitEl('div', 'content-section-header');
        sh.appendChild(kitEl('span', '', sec.title.toUpperCase()));
        box.appendChild(sh);
        if (sec.kind === 'variants') {
            chosen[sec.key] = 0;
            const list = kitEl('div', 'kit-variants');
            (sec.items || []).forEach((it, i) => {
                const row = kitEl('div', 'kit-variant' + (i === 0 ? ' on' : ''));
                const txt = kitEl('div', 'kit-variant-text', it);
                row.appendChild(kitEl('span', 'kit-dot'));
                row.appendChild(txt);
                const cnt = kitCounter(it, sec.limit); if (cnt) row.appendChild(cnt);
                const cb = kitEl('button', 'content-copy-btn', '📋');
                cb.title = 'Copiar esta opción';
                cb.onclick = e => { e.stopPropagation(); kitCopy(it, cb); };
                row.appendChild(cb);
                row.onclick = () => { chosen[sec.key] = i; list.querySelectorAll('.kit-variant').forEach((r, j) => r.classList.toggle('on', j === i)); };
                list.appendChild(row);
            });
            box.appendChild(list);
        } else if (sec.kind === 'note') {
            box.appendChild(kitEl('div', 'kit-note', sec.content));
        } else {
            const cb = kitEl('button', 'content-copy-btn', '📋 Copiar');
            cb.onclick = () => kitCopy(sec.content, cb);
            const cnt = kitCounter(sec.content, sec.limit);
            const right = kitEl('div', 'kit-head-actions');
            if (cnt) right.appendChild(cnt);
            right.appendChild(cb);
            sh.appendChild(right);
            box.appendChild(kitEl('div', 'content-section-content', sec.content));
        }
        body.appendChild(box);
    });
    copyAll.onclick = () => {
        const parts = [];
        (card.sections || []).forEach(sec => {
            if (sec.kind === 'note' || sec.key === 'best_time') return;
            const v = sec.kind === 'variants' ? (sec.items || [])[chosen[sec.key] || 0] : sec.content;
            if (v) parts.push(`${sec.title}:\n${v}`);
        });
        kitCopy(parts.join('\n\n'), copyAll);
    };
    regen.onclick = () => {
        if (pivotBusy) { addMessage('⏳ Espera a que termine la tarea actual.', 'ai'); return; }
        kitSend('/action kit_regen', { kit_id: kit.kit_id, network: card.network }, `🔁 Regenerar ${card.label}`);
    };
    wrap.appendChild(body);
    return wrap;
}

function renderKitCards(kit) {
    if (!kit || !Array.isArray(kit.cards)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    if (kit.mode !== 'regen') {
        const sum = kitEl('div', 'content-card-container kit-card');
        const head = kitEl('div', 'content-card-header');
        head.appendChild(kitEl('span', '', `🚀 Kit de Publicación · ${kit.name}`));
        head.appendChild(kitEl('span', 'kit-meta', `${kit.duration} · ${kit.engine}`));
        sum.appendChild(head);
        const body = kitEl('div', 'content-card-body');
        if (kit.summary) body.appendChild(kitEl('div', 'kit-summary', kit.summary));
        if ((kit.keywords || []).length) {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', 'PALABRAS CLAVE SEO'));
            const cb = kitEl('button', 'content-copy-btn', '📋 Copiar'); cb.onclick = () => kitCopy(kit.keywords.join(', '), cb);
            sh.appendChild(cb); box.appendChild(sh);
            const chips = kitEl('div', 'kit-chips');
            kit.keywords.forEach(k => chips.appendChild(kitEl('span', 'kit-chip', k)));
            box.appendChild(chips); body.appendChild(box);
        }
        if ((kit.clips || []).length) {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', 'IDEAS DE CLIPS PARA SHORTS / REELS / TIKTOK'));
            box.appendChild(sh);
            kit.clips.forEach(c => {
                const row = kitEl('div', 'kit-clip');
                row.appendChild(kitEl('span', 'kit-clip-time', c.label));
                const t = kitEl('div', 'kit-clip-text');
                t.appendChild(kitEl('b', '', c.hook));
                t.appendChild(kitEl('div', 'kit-clip-why', c.why));
                row.appendChild(t);
                box.appendChild(row);
            });
            body.appendChild(box);
        }
        if ((kit.issues || []).length) body.appendChild(kitEl('div', 'kit-note', '⚠️ ' + kit.issues.join(' · ')));
        if (kit.txt) {
            const foot = kitEl('div', 'kit-foot');
            foot.appendChild(kitEl('span', 'kit-path', '💾 ' + kit.txt));
            const open = kitEl('button', 'content-copy-btn', '📂 Abrir carpeta');
            open.onclick = () => {
                try {
                    const cp = require('child_process');
                    const p = String(kit.txt).replace(/"/g, '');
                    if (process.platform === 'win32') cp.exec(`explorer /select,"${p}"`);
                    else cp.spawn('open', ['-R', p]);
                } catch (e) { kitCopy(kit.txt, open); }
            };
            foot.appendChild(open);
            body.appendChild(foot);
        }
        sum.appendChild(body);
        content.appendChild(sum);
    }
    kit.cards.forEach(card => content.appendChild(kitBuildNetworkCard(kit, card)));
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}
