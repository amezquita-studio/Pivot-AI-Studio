

// ========== ESTRUCTURA IA v2 (v1.1.0) ==========
(function () {
    const modal = document.getElementById('struct-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'structForm';
    let fileText = '', fileName = '';
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const clean = () => Array.from(modal.querySelectorAll('#sx2-clean button.on')).map(b => b.getAttribute('data-v'));
    const SEGS = ['orden', 'fidelidad', 'ritmo', 'fuente', 'pistas'];
    function refresh() {
        const file = segVal('fuente') === 'archivo';
        $('sx2-seq-opts').style.display = file ? 'none' : '';
        $('sx2-file-opts').style.display = file ? '' : 'none';
        $('sx2-tr-field').style.display = file ? 'none' : '';
    }
    function save() {
        try {
            const s = { clean: clean(), type: $('sx2-type').value, dur: $('sx2-dur').value, tr: $('sx2-tr').value, ins: $('sx2-ins').value };
            SEGS.forEach(k => { s[k] = segVal(k); });
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            if (Array.isArray(s.clean)) modal.querySelectorAll('#sx2-clean button').forEach(b => b.classList.toggle('on', s.clean.includes(b.getAttribute('data-v'))));
            SEGS.forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.type) $('sx2-type').value = s.type;
            if (s.dur) $('sx2-dur').value = s.dur;
            if (s.tr) $('sx2-tr').value = s.tr;
            if (s.ins !== undefined) $('sx2-ins').value = s.ins;
        } catch (e) {}
    }
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); refresh(); save();
    }));
    $('sx2-clean').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { b.classList.toggle('on'); save(); } });
    ['sx2-type', 'sx2-dur', 'sx2-tr', 'sx2-ins'].forEach(id => $(id).addEventListener('change', save));
    $('sx2-file-btn').addEventListener('click', () => {
        const input = document.createElement('input');
        input.type = 'file'; input.accept = '.txt,.srt,.csv,.vtt';
        input.onchange = ev => {
            const f = ev.target.files[0]; if (!f) return;
            const r = new FileReader();
            r.onload = x => { fileText = String(x.target.result || ''); fileName = f.name; $('sx2-file-name').textContent = `✅ ${f.name}`; };
            r.readAsText(f);
        };
        input.click();
    });
    $('sx2-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });
    window.openStructModal = function () { load(); refresh(); modal.style.display = 'flex'; };

    $('sx2-run').addEventListener('click', () => {
        const fuente = segVal('fuente');
        if (fuente === 'archivo' && !fileText.trim()) { $('sx2-file-name').textContent = 'Elige primero el archivo de la transcripción.'; return; }
        const c = clean();
        const opts = {
            estructura: $('sx2-type').value, duracion: $('sx2-dur').value === 'libre' ? 'libre' : parseInt($('sx2-dur').value, 10),
            orden: segVal('orden'), fidelidad: segVal('fidelidad'), ritmo: segVal('ritmo'),
            tomas: c.includes('tomas'), repeticiones: c.includes('repeticiones'), muletillas: c.includes('muletillas'), marcadores: c.includes('marcadores'),
            instrucciones: $('sx2-ins').value.trim(), fuente, pistas: segVal('pistas'), transcripcion: $('sx2-tr').value
        };
        if (fuente === 'archivo') opts.texto = fileText;
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `estructura_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action estructura_v2 @file:' + tmpFile;
            const tname = $('sx2-type').options[$('sx2-type').selectedIndex].text;
            handleSend(`🧱 Estructura IA · ${tname}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar la estructura: ${err.message}`, 'ai');
        }
    });
})();

function renderStructCards(res) {
    if (!res || !Array.isArray(res.sections)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `🧱 ${res.new_name}`));
    head.appendChild(kitEl('span', 'kit-meta', res.engine || ''));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const stats = kitEl('div', 'sx2-stats');
    [[`${res.orig} → ${res.final}`, 'duración'], [`${res.fragments_used}/${res.fragments_total}`, 'fragmentos usados'],
     [String(res.takes || 0), 'tomas repetidas'], [String(res.repeats || 0), 'palabras repetidas'], [String(res.fillers || 0), 'muletillas']]
        .forEach(([v, l]) => { const b = kitEl('div', 'sx2-stat'); b.appendChild(kitEl('b', '', v)); b.appendChild(kitEl('span', '', l)); stats.appendChild(b); });
    body.appendChild(stats);
    if (res.summary) body.appendChild(kitEl('div', 'kit-summary', res.summary));
    if (!res.words_ok) body.appendChild(kitEl('div', 'kit-note', 'ℹ️ Sin tiempos por palabra: se ordenaron frases completas, sin recortar muletillas dentro de ellas.'));

    const box = kitEl('div', 'content-section');
    const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', 'ESTRUCTURA DE LA NUEVA SECUENCIA'));
    const cp = kitEl('button', 'content-copy-btn', '📋 Copiar guion');
    cp.onclick = () => kitCopy(res.sections.map(s => `[${s.clock}] ${s.title.toUpperCase()}\n${s.text}`).join('\n\n'), cp);
    sh.appendChild(cp); box.appendChild(sh);
    res.sections.forEach(s => {
        const row = kitEl('details', 'sx2-sec');
        const sum = kitEl('summary', '');
        sum.appendChild(kitEl('span', 'st-time', s.clock));
        sum.appendChild(kitEl('b', '', s.title));
        sum.appendChild(kitEl('span', 'kit-meta', `${Math.round(s.seconds)} s`));
        row.appendChild(sum);
        row.appendChild(kitEl('div', 'sx2-text', s.text));
        box.appendChild(row);
    });
    body.appendChild(box);

    if ((res.removed || []).length) {
        const rb = kitEl('details', 'sx2-sec sx2-removed');
        const sum = kitEl('summary', '');
        sum.appendChild(kitEl('b', '', `🗑️ Lo que la IA quitó (${res.removed.length})`));
        rb.appendChild(sum);
        res.removed.forEach(r => {
            const row = kitEl('div', 'st-marker');
            row.appendChild(kitEl('span', 'st-time', r.clock));
            const t = kitEl('div', 'st-marker-text');
            t.appendChild(kitEl('b', '', r.reason || 'eliminado'));
            t.appendChild(kitEl('div', 'kit-clip-why', r.text));
            row.appendChild(t);
            rb.appendChild(row);
        });
        body.appendChild(rb);
    }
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
