

// ========== ZOOMS AUTOMÁTICOS v1.1.0 ==========
(function () {
    const modal = document.getElementById('zoom-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'zoomForm';
    let src = 'ia', prev = 0;
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const SEG_NAMES = Array.from(modal.querySelectorAll('.rl-seg[data-name]')).map(s => s.getAttribute('data-name'));
    const STYLE_HINT = {
        mixto: 'La IA elige el estilo de cada zoom según la frase.',
        suave: 'Acercamiento lento durante toda la frase: reflexión, emoción, historias.',
        rapido: 'Entra en 0,3 s y se mantiene; sale suave en frases largas: énfasis y datos fuertes.',
        corte: 'Salto instantáneo de encuadre (punch-in): humor, sorpresa, remates.'
    };
    function save() {
        try {
            const s = { src, ins: $('zm-ins').value, tr: $('zm-tr').value };
            SEG_NAMES.forEach(k => { s[k] = segVal(k); });
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function refresh() {
        modal.querySelectorAll('#zm-src .st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === src));
        modal.querySelectorAll('[data-src]').forEach(el => { el.style.display = el.getAttribute('data-src') === src ? '' : 'none'; });
        $('zm-style-hint').textContent = STYLE_HINT[segVal('estilo')] || '';
        const rm = $('zm-remove');
        rm.hidden = !prev;
        rm.textContent = `🧹 Quitar los ${prev} zoom(s) de Pivot de esta secuencia`;
    }
    function check() {
        try {
            csInterface.evalScript('pivotZoomsCheck()', res => {
                const f = String(res || '').split('|');
                if (f[0] === 'SEQ' || f[0] === 'NOSEQ') {
                    $('zm-adj').hidden = !!f[1];
                    prev = parseInt(f[2], 10) || 0;
                } else { $('zm-adj').hidden = true; prev = 0; }
                refresh();
            });
        } catch (e) { $('zm-adj').hidden = true; }
    }
    $('zm-src').addEventListener('click', e => {
        const b = e.target.closest('.st-mode'); if (!b) return;
        src = b.getAttribute('data-v'); save(); refresh();
    });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); save(); refresh();
    }));
    ['zm-ins', 'zm-tr'].forEach(id => $(id).addEventListener('change', save));
    $('zm-recheck').addEventListener('click', check);
    $('zm-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    function send(opts, label) {
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `zooms_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action zooms_v2 @file:' + tmpFile;
            handleSend(label);
        } catch (err) {
            addMessage(`❌ No se pudo preparar Zooms automáticos: ${err.message}`, 'ai');
        }
    }
    $('zm-remove').addEventListener('click', () => send({ quitar: true }, '🧹 Quitar zooms de Pivot'));
    $('zm-run').addEventListener('click', () => {
        if (!$('zm-adj').hidden) {
            const box = $('zm-adj');
            box.classList.remove('rl-warn'); void box.offsetWidth; box.classList.add('rl-warn');
            return;
        }
        save();
        send({
            fuente: src, cantidad: segVal('cantidad'), estilo: segVal('estilo'),
            intensidad: segVal('intensidad') === 'auto' ? (src === 'ia' ? 'auto' : 'media') : segVal('intensidad'),
            centro: segVal('centro'), efecto: segVal('efecto'), reemplazar: segVal('reemplazar') !== 'no',
            instrucciones: src === 'ia' ? $('zm-ins').value.trim() : '', pistas: segVal('pistas'), transcripcion: $('zm-tr').value
        }, `🔎 Zooms automáticos · ${src === 'ia' ? '✨ Frases interesantes' : '🔊 Énfasis de la voz'}`);
    });
    window.openZoomModal = function () {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            SEG_NAMES.forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.src) src = s.src;
            if (s.ins !== undefined) $('zm-ins').value = s.ins;
            if (s.tr) $('zm-tr').value = s.tr;
        } catch (e) {}
        refresh();
        modal.style.display = 'flex';
        check();
    };
})();

function renderZoomCards(res) {
    if (!res) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    if (res.need_adj) {
        head.appendChild(kitEl('span', '', '🔎 Falta una capa de ajuste'));
        card.appendChild(head);
        const body = kitEl('div', 'content-card-body');
        body.appendChild(kitEl('div', 'kit-note', 'En el panel Proyecto: botón Nuevo elemento (o Archivo > Nuevo) > Capa de ajuste > Aceptar. Solo una vez por proyecto; luego vuelve a pulsar Zooms automáticos.'));
        const again = kitEl('button', 'content-copy-btn', '🔎 Abrir Zooms automáticos');
        again.onclick = () => openZoomModal();
        body.appendChild(again);
        card.appendChild(body);
    } else {
        head.appendChild(kitEl('span', '', `🔎 ${res.done} zooms · ${res.name}`));
        head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.engine === 'voz' ? 'por la voz' : res.engine].filter(Boolean).join(' · ')));
        card.appendChild(head);
        const body = kitEl('div', 'content-card-body');
        const chips = kitEl('div', 'kit-chips');
        [`🎚️ Pista V${res.track}${res.created ? ' (nueva)' : ''}`, `✨ ${res.effect}`, res.removed ? `🧹 ${res.removed} anteriores reemplazados` : '', '🔒 Tus clips no se tocaron']
            .filter(Boolean).forEach(t => chips.appendChild(kitEl('span', 'kit-chip', t)));
        body.appendChild(chips);
        const ST = { suave: '🐢 Suave', rapido: '⚡ Rápido', corte: '✂️ Corte' };
        (res.items || []).forEach(it => {
            const row = kitEl('div', 'kit-clip');
            row.appendChild(kitEl('span', 'kit-clip-time', it.clock));
            const tx = kitEl('div', 'kit-clip-text', `${ST[it.style] || it.style} · ${it.scale}% · ${it.seconds} s`);
            if (it.text) tx.appendChild(kitEl('div', 'kit-clip-why', '“' + it.text + '”'));
            if (it.why) tx.appendChild(kitEl('div', 'kit-clip-why', '💡 ' + it.why));
            row.appendChild(tx);
            body.appendChild(row);
        });
        body.appendChild(kitEl('div', 'kit-clip-why', '💡 Cada zoom es una capa de ajuste "Pivot Zoom": muévela, alárgala o bórrala como cualquier clip. Ajusta la escala en Controles de efectos.'));
        card.appendChild(body);
    }
    content.appendChild(card);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}
