

// ========== CREAR REEL CON IA v1.1.0 (formulario) ==========
(function () {
    const modal = document.getElementById('reel-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'reelForm';
    const segs = Array.from(modal.querySelectorAll('.rl-seg'));
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        if (!seg) return;
        const btn = seg.querySelector(`button[data-v="${v}"]`);
        if (!btn) return;
        seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    function hint() {
        const words = ($('rl-text').value.trim().match(/\S+/g) || []).length;
        $('rl-count').textContent = `${words} palabra${words === 1 ? '' : 's'}` + (words > 150 ? ' · se ajustará a 40-60 s' : '');
        const v = segVal('visual'), f = segVal('fuente');
        let h;
        if (f === 'bancos') h = 'Gratis: busca en Pexels, Pixabay, Freepik y Openverse (con las llaves que tengas en Ajustes API).';
        else if (v === 'video') h = 'Video IA con Gemini Omni (usa más créditos). Si una escena falla o no alcanzan los créditos, usa una imagen IA animada o un recurso gratis.';
        else h = 'Imágenes IA con Gemini, animadas con movimiento de cámara. Si falla una, usa un recurso gratis.';
        $('rl-fuente-hint').textContent = h;
    }
    function save() {
        try {
            localStorage.setItem(STORE, JSON.stringify({
                modo: segVal('modo'), visual: segVal('visual'), fuente: segVal('fuente'), musica: segVal('musica'),
                voice: $('rl-voice').value, voiceStyle: $('rl-voice-style').value, musicStyle: $('rl-music-style').value,
                visualStyle: $('rl-visual-style').value
            }));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            ['modo', 'visual', 'fuente', 'musica'].forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.voice) $('rl-voice').value = s.voice;
            if (s.voiceStyle !== undefined) $('rl-voice-style').value = s.voiceStyle;
            if (s.musicStyle !== undefined) $('rl-music-style').value = s.musicStyle;
            if (s.visualStyle !== undefined) $('rl-visual-style').value = s.visualStyle;
        } catch (e) {}
    }
    segs.forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button');
        if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v'));
        hint(); save();
    }));
    ['rl-voice', 'rl-voice-style', 'rl-music-style', 'rl-visual-style'].forEach(id => $(id).addEventListener('change', save));
    $('rl-text').addEventListener('input', hint);
    $('rl-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    window.openReelModal = function () {
        load(); hint();
        modal.style.display = 'flex';
        setTimeout(() => $('rl-text').focus(), 50);
    };

    $('rl-run').addEventListener('click', () => {
        const text = $('rl-text').value.trim();
        if (!text) { $('rl-text').focus(); $('rl-count').textContent = 'Escribe el guion, el tema o las especificaciones.'; return; }
        const [gender, voiceName] = $('rl-voice').value.split('|');
        const opts = {
            texto: text, modo: segVal('modo'), visual: segVal('visual'), fuente: segVal('fuente'), musica: segVal('musica'),
            voz_genero: gender, voz_nombre: voiceName, voz_estilo: $('rl-voice-style').value.trim(),
            musica_estilo: $('rl-music-style').value.trim(), visual_estilo: $('rl-visual-style').value.trim()
        };
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `reel_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            save();
            modal.style.display = 'none';
            promptInput.value = '/action crear_reel_v2 @file:' + tmpFile;
            const short = text.length > 90 ? text.slice(0, 90) + '...' : text;
            handleSend(`🎬 Crear reel (${opts.visual === 'video' ? 'video' : 'imágenes'}, ${opts.fuente === 'bancos' ? 'bancos gratis' : 'IA'}): ${short}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar el reel: ${err.message}`, 'ai');
        }
    });
})();
