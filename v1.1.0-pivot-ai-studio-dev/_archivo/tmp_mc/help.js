

// ========== AYUDA Y ESTADO DE PIVOT v1.1.0 ==========
// Menú de ayuda nuevo (tarjetas cortas con acciones) y sensor de estado con diagnóstico completo:
// servidor interno, Premiere, Python y librerías, FFmpeg, IAs, internet y licencia. Morado pulsante = trabajando.
const PV_STATUS = { rows: {}, overall: 'checking', heavyAt: 0, lastLight: 0 };
(function pvHelpAndStatus() {
    const $ = id => document.getElementById(id);
    const helpBtn = $('pv-help-btn'), helpMenu = $('pv-help-menu');
    const stBtn = $('pv-status-btn'), stPop = $('pv-status-pop');
    if (!helpBtn || !stBtn) return;
    const cp = require('child_process');

    function setOpen(btn, pop, open) {
        pop.hidden = !open;
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    function closeAll() { setOpen(helpBtn, helpMenu, false); setOpen(stBtn, stPop, false); }
    helpBtn.addEventListener('click', e => {
        e.stopPropagation();
        const open = helpMenu.hidden;
        closeAll();
        setOpen(helpBtn, helpMenu, open);
        if (open) { const f = helpMenu.querySelector('.pv-help-item'); if (f) f.focus(); }
    });
    stBtn.addEventListener('click', e => {
        e.stopPropagation();
        const open = stPop.hidden;
        closeAll();
        setOpen(stBtn, stPop, open);
        if (open) runChecks(Date.now() - PV_STATUS.heavyAt > 60000);
    });
    document.addEventListener('click', e => {
        if (!$('pv-help').contains(e.target) && !$('pv-status').contains(e.target)) closeAll();
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeAll(); });
    helpMenu.addEventListener('keydown', e => {
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
        const items = Array.from(helpMenu.querySelectorAll('.pv-help-item'));
        const i = items.indexOf(document.activeElement);
        const n = items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length];
        if (n) { n.focus(); e.preventDefault(); }
    });

    // ---------------------------------------------------------------- diagnóstico
    const ICON = { ok: '🟢', warn: '🟡', err: '🔴', checking: '⚪' };
    const ORDER = ['bridge', 'premiere', 'python', 'ffmpeg', 'ia', 'internet', 'licencia'];
    const NAMES = { bridge: 'Servidor interno', premiere: 'Premiere Pro', python: 'Motor de Pivot (Python)', ffmpeg: 'FFmpeg (audio y video)', ia: 'Inteligencia artificial', internet: 'Internet', licencia: 'Licencia' };
    function setRow(id, state, text, action) {
        PV_STATUS.rows[id] = { state, text, action };
        renderRows();
        updateDot();
    }
    function openSettings() {
        closeAll();
        const b = $('open-search-btn');
        if (b) b.click();
        setTimeout(() => { const t = $('tab-settings'); if (t) t.click(); }, 60);
    }
    function renderRows() {
        const box = $('pv-status-rows');
        if (!box) return;
        box.innerHTML = '';
        ORDER.forEach(id => {
            const r = PV_STATUS.rows[id] || { state: 'checking', text: 'Revisando...' };
            const row = kitEl('div', 'pv-row ' + r.state);
            row.appendChild(kitEl('span', 'pv-row-ic', ICON[r.state] || '⚪'));
            const tx = kitEl('div', 'pv-row-tx');
            tx.appendChild(kitEl('b', '', NAMES[id]));
            tx.appendChild(kitEl('span', '', r.text));
            row.appendChild(tx);
            if (r.action) {
                const a = kitEl('button', 'pv-row-act', r.action.label);
                a.type = 'button';
                a.onclick = ev => { ev.stopPropagation(); r.action.run(); };
                row.appendChild(a);
            } else row.appendChild(kitEl('span', ''));
            box.appendChild(row);
        });
    }
    function overall() {
        const st = ORDER.map(id => (PV_STATUS.rows[id] || {}).state);
        if (st.includes('err')) return 'err';
        if (st.includes('warn')) return 'warn';
        if (st.includes('checking') || st.includes(undefined)) return 'checking';
        return 'ok';
    }
    function updateDot() {
        const dot = $('connection-status'), label = $('pv-status-label');
        if (!dot) return;
        const o = overall();
        PV_STATUS.overall = o;
        let busy = false;
        try { busy = !!pivotBusy; } catch (e) {}
        dot.classList.remove('active', 'warning', 'checking');
        if (o === 'ok') dot.classList.add('active');
        else if (o === 'warn') dot.classList.add('warning');
        else if (o === 'checking') dot.classList.add('checking');
        stBtn.classList.toggle('busy', busy);
        const txt = busy ? 'Trabajando' : { ok: 'Listo', warn: 'Revisar', err: 'Error', checking: 'Revisando' }[o];
        if (label) label.textContent = txt;
        const problems = ORDER.filter(id => PV_STATUS.rows[id] && PV_STATUS.rows[id].state !== 'ok').map(id => NAMES[id] + ': ' + PV_STATUS.rows[id].text);
        stBtn.title = busy ? 'Pivot está trabajando en una tarea' : (problems.length ? problems.join('\n') : 'Todo listo. Clic para ver el detalle.');
    }

    function httpPing() {
        return new Promise(resolve => {
            try {
                const req = require('http').request({ host: '127.0.0.1', port: PORT, path: '/ping', method: 'GET', timeout: 2500 }, res => { res.resume(); resolve(res.statusCode === 200); });
                req.on('error', () => resolve(false));
                req.on('timeout', () => { req.destroy(); resolve(false); });
                req.end();
            } catch (e) { resolve(false); }
        });
    }
    function checkBridge() {
        return httpPing().then(ok => {
            if (ok && isServerRunning) setRow('bridge', 'ok', `Activo en el puerto ${PORT}`);
            else if (ok) setRow('bridge', 'err', `El puerto ${PORT} lo usa otro programa u otra versión de Pivot. Cierra la otra o cambia el puerto en bridge.config.json.`, { label: 'Reintentar', run: () => runChecks(false) });
            else setRow('bridge', 'err', 'No arrancó. Cierra y vuelve a abrir el panel (Ventana > Extensiones).', { label: 'Recargar panel', run: () => location.reload() });
        });
    }
    function checkPremiere() {
        return new Promise(resolve => {
            let done = false;
            const t = setTimeout(() => { if (!done) { done = true; setRow('premiere', 'err', 'Premiere no responde. Espera a que termine lo que está haciendo o reinícialo.'); resolve(); } }, 6000);
            try {
                csInterface.evalScript("(function(){try{var s=app.project&&app.project.activeSequence;return 'OK|'+app.version+'|'+(s?String(s.name):'');}catch(e){return 'ERR|'+e;}})()", res => {
                    if (done) return;
                    done = true; clearTimeout(t);
                    const f = String(res || '').split('|');
                    if (f[0] === 'OK') setRow('premiere', 'ok', `Versión ${f[1]}` + (f[2] ? ` · secuencia "${f[2]}"` : ' · sin secuencia abierta'));
                    else setRow('premiere', 'err', 'No se pudo comunicar con Premiere. Recarga el panel.', { label: 'Recargar panel', run: () => location.reload() });
                    resolve();
                });
            } catch (e) { done = true; clearTimeout(t); setRow('premiere', 'err', 'No se pudo comunicar con Premiere.'); resolve(); }
        });
    }
    function checkPython() {
        return new Promise(resolve => {
            const code = "import sys;print(sys.version.split()[0]);m=[]\nfor n in ('numpy','dotenv','google.genai','requests'):\n  try: __import__(n)\n  except Exception: m.append(n)\nprint(','.join(m))";
            cp.execFile(PYTHON_CMD, ['-c', code], { timeout: 25000, windowsHide: true }, (err, out) => {
                const lines = String(out || '').trim().split(/\r?\n/);
                if (err && !/^\d+\.\d+/.test(lines[0] || '')) {
                    setRow('python', 'err', 'No encuentro Python. Instálalo (python.org, marca "Add to PATH") y vuelve a ejecutar el instalador de Pivot.', { label: 'Descargar', run: () => openUrl('https://www.python.org/downloads/') });
                } else if ((lines[1] || '').trim()) {
                    const miss = lines[1].trim().replace('dotenv', 'python-dotenv').replace('google.genai', 'google-genai');
                    setRow('python', 'err', `Python ${lines[0]}, pero faltan librerías: ${miss}. Vuelve a ejecutar el instalador de Pivot.`);
                } else setRow('python', 'ok', `Python ${lines[0]} · librerías completas`);
                resolve();
            });
        });
    }
    function checkFfmpeg() {
        return new Promise(resolve => {
            let p = 'ffmpeg';
            try { p = sv2FfmpegPath(); } catch (e) {}
            cp.execFile(p, ['-version'], { timeout: 10000, windowsHide: true }, (err, out) => {
                const m = String(out || '').match(/ffmpeg version (\S+)/);
                if (!err && m) setRow('ffmpeg', 'ok', `Versión ${m[1].split('-')[0]}${p === 'ffmpeg' ? '' : ' (incluido en Pivot)'}`);
                else setRow('ffmpeg', 'warn', 'No lo encuentro. Eliminar Silencios, Clips IA y Crear Reel lo necesitan: vuelve a ejecutar el instalador de Pivot.');
                resolve();
            });
        });
    }
    function checkIA() {
        const names = [];
        if (localStorage.getItem('geminiAPI')) names.push('Gemini');
        if (localStorage.getItem('claudeAPI')) names.push('Claude');
        if (localStorage.getItem('openaiAPI')) names.push('ChatGPT');
        try {
            const cfg = ai2ReadConfig();
            AI2_PROVIDERS.forEach(p => { if (ai2Enabled(cfg, p)) names.push(p.label.replace(' (compatible con OpenAI)', '').replace(/ \(.*\)$/, '')); });
        } catch (e) {}
        const go = { label: 'Ajustes API', run: openSettings };
        if (!names.length) setRow('ia', 'warn', 'No hay ninguna llave de IA. Sin ella solo funcionan las herramientas sin IA (silencios, multicámara por micrófonos).', go);
        else if (!names.includes('Gemini')) setRow('ia', 'ok', `${names.join(', ')}. Para escuchar audio y video, imagen, video y voz agrega Gemini.`, go);
        else setRow('ia', 'ok', names.join(', '));
        return Promise.resolve();
    }
    function checkInternet() {
        return new Promise(resolve => {
            const t0 = Date.now();
            try {
                const req = require('https').request({ host: 'generativelanguage.googleapis.com', path: '/', method: 'HEAD', timeout: 7000 }, res => {
                    res.resume();
                    const ms = Date.now() - t0;
                    setRow('internet', ms > 4000 ? 'warn' : 'ok', ms > 4000 ? `Conexión lenta (${(ms / 1000).toFixed(1)} s)` : `Conectado (${ms} ms)`);
                    resolve();
                });
                req.on('error', e => {
                    const dns = /ENOTFOUND|EAI_AGAIN/.test(e.code || e.message);
                    setRow('internet', 'warn', dns ? 'No se resuelven los nombres (DNS). Revisa tu conexión; Pivot intentará con DNS alternativo.' : 'Sin conexión. Las herramientas con IA no funcionarán.', { label: 'Reintentar', run: () => checkInternet() });
                    resolve();
                });
                req.on('timeout', () => req.destroy(new Error('timeout')));
                req.end();
            } catch (e) { setRow('internet', 'warn', 'No se pudo comprobar la conexión.'); resolve(); }
        });
    }
    function checkLicense() {
        try {
            const s = licenseState.status, plan = licenseState.planName ? ` · ${licenseState.planName}` : '';
            if (licenseState.isLicensed && s === 'grace') setRow('licencia', 'warn', 'Activa sin conexión con el servidor de licencias (período de gracia).');
            else if (licenseState.isLicensed) setRow('licencia', 'ok', 'Activa' + plan);
            else if (s === 'unknown') setRow('licencia', 'checking', 'Verificando...');
            else setRow('licencia', 'err', s === 'invalid' ? 'La licencia no es válida.' : s === 'expired_grace' ? 'Venció el período sin conexión. Conéctate a internet para verificarla.' : 'Sin licencia activa.',
                { label: 'Activar', run: () => { closeAll(); try { showLicensePopup(); } catch (e) {} } });
        } catch (e) { setRow('licencia', 'ok', 'No disponible'); }
        return Promise.resolve();
    }

    let running = null;
    function runChecks(heavy) {
        if (running) return running;
        const btn = $('pv-status-recheck');
        if (btn) btn.disabled = true;
        PV_STATUS.lastLight = Date.now();
        const jobs = [checkBridge(), checkPremiere(), checkIA(), checkLicense()];
        if (heavy || !PV_STATUS.heavyAt) {
            PV_STATUS.heavyAt = Date.now();
            ['python', 'ffmpeg', 'internet'].forEach(id => { if (!PV_STATUS.rows[id]) PV_STATUS.rows[id] = { state: 'checking', text: 'Revisando...' }; });
            jobs.push(checkPython(), checkFfmpeg(), checkInternet());
        }
        running = Promise.all(jobs).catch(() => {}).then(() => { running = null; if (btn) btn.disabled = false; updateDot(); });
        return running;
    }
    window.pivotRunStatusChecks = runChecks;
    $('pv-status-recheck').addEventListener('click', e => { e.stopPropagation(); ['python', 'ffmpeg', 'internet'].forEach(id => { PV_STATUS.rows[id] = { state: 'checking', text: 'Revisando...' }; }); renderRows(); runChecks(true); });

    function diagnosticText() {
        const lines = ['Diagnóstico de Pivot AI Studio', `Versión: ${(typeof PIVOT_ANALYTICS !== 'undefined' && PIVOT_ANALYTICS.appVersion) || ''}`,
            `Fecha: ${new Date().toISOString().slice(0, 16).replace('T', ' ')} UTC`];
        try { lines.push(`Sistema: ${process.platform} ${require('os').release()}`); } catch (e) {}
        ORDER.forEach(id => { const r = PV_STATUS.rows[id]; if (r) lines.push(`${ICON[r.state] || ''} ${NAMES[id]}: ${r.text}`); });
        try {
            const log = path.join(require('os').homedir(), '.pivot', 'last_error.log');
            if (fs.existsSync(log)) {
                const st = fs.statSync(log);
                lines.push('', `Último error (${new Date(st.mtimeMs).toISOString().slice(0, 16).replace('T', ' ')}):`, fs.readFileSync(log, 'utf8').split(/\r?\n/).slice(-12).join('\n'));
            }
        } catch (e) {}
        return lines.join('\n');
    }
    window.pivotDiagnosticText = diagnosticText;
    $('pv-status-copy').addEventListener('click', e => { e.stopPropagation(); kitCopy(diagnosticText(), $('pv-status-copy')); });
    $('pv-status-help').addEventListener('click', e => { e.stopPropagation(); closeAll(); showHelp('soporte'); });

    // El resto del panel sigue llamando a updateStatusIndicator (al guardar llaves, al arrancar el servidor)
    updateStatusIndicator = function () {
        if (!document.getElementById('pv-status-rows')) return;
        if (Date.now() - PV_STATUS.lastLight < 800) return;
        runChecks(false);
    };
    // Revisión ligera cada 30 s y al volver al panel; la completa cada 10 min. Trabajando: cada segundo.
    setInterval(() => { if (!document.hidden) runChecks(Date.now() - PV_STATUS.heavyAt > 600000); }, 30000);
    window.addEventListener('focus', () => { if (Date.now() - PV_STATUS.lastLight > 10000) runChecks(false); });
    let lastBusy = false;
    setInterval(() => {
        let b = false;
        try { b = !!pivotBusy; } catch (e) {}
        if (b !== lastBusy) { lastBusy = b; updateDot(); }
    }, 1000);
    renderRows();
    updateDot();
    setTimeout(() => runChecks(true), 1500);

    // ---------------------------------------------------------------- ayuda
    function openUrl(u) {
        try {
            if (window.cep && window.cep.util && window.cep.util.openURLInDefaultBrowser) { window.cep.util.openURLInDefaultBrowser(u); return; }
        } catch (e) {}
        const a = document.createElement('a'); a.href = u; a.target = '_blank'; document.body.appendChild(a); a.click(); a.remove();
    }
    function link(text, url) { const a = kitEl('a', '', text); a.href = url; a.target = '_blank'; return a; }
    function btn(text, fn) { const b = kitEl('button', '', text); b.type = 'button'; b.onclick = () => fn(b); return b; }
    function steps(items) {
        const ol = kitEl('ol', 'pv-steps');
        items.forEach(parts => {
            const li = document.createElement('li');
            (Array.isArray(parts) ? parts : [parts]).forEach(p => li.appendChild(typeof p === 'string' ? document.createTextNode(p) : p));
            ol.appendChild(li);
        });
        return ol;
    }
    function para(parts) {
        const p = kitEl('p', 'pv-p');
        (Array.isArray(parts) ? parts : [parts]).forEach(x => p.appendChild(typeof x === 'string' ? document.createTextNode(x) : x));
        return p;
    }
    function card(title, nodes) {
        const msgDiv = document.createElement('div');
        msgDiv.className = 'message ai';
        msgDiv.appendChild(createAIAvatar());
        const content = kitEl('div', 'msg-content');
        const c = kitEl('div', 'content-card-container kit-card pv-hcard');
        const head = kitEl('div', 'content-card-header');
        head.appendChild(kitEl('span', '', title));
        c.appendChild(head);
        const body = kitEl('div', 'content-card-body');
        nodes.forEach(n => body.appendChild(n));
        c.appendChild(body);
        content.appendChild(c);
        msgDiv.appendChild(content);
        chatContainer.appendChild(msgDiv);
        chatContainer.scrollTop = chatContainer.scrollHeight;
        try { if (greetingBox) greetingBox.style.display = 'none'; } catch (e) {}
    }
    function acts(list) { const d = kitEl('div', 'pv-acts'); list.forEach(x => d.appendChild(x)); return d; }

    function showHelp(kind) {
        if (kind === 'estado') { closeAll(); setOpen(stBtn, stPop, true); runChecks(true); return; }
        if (kind === 'ia') {
            card('🔑 Conectar una IA', [
                para('Pivot usa tu propia llave (API key): pagas solo lo que usas, directo al proveedor.'),
                steps([
                    ['Crea tu llave. Recomendada: ', link('Gemini', 'https://aistudio.google.com/apikey'), ' (escucha audio y video, crea imágenes, video y voz). También ', link('Claude', 'https://console.anthropic.com/settings/keys'), ', ', link('ChatGPT', 'https://platform.openai.com/api-keys'), ' o las de "Más IAs" (DeepSeek, Grok, Mistral, Ollama gratis en tu equipo...).'],
                    'Abre Ajustes API, pega la llave y pulsa Guardar. En "Más IAs" puedes usar "Probar conexión".',
                    'Elige la IA en el selector de arriba del chat. El sensor de estado se pondrá en verde.'
                ]),
                acts([btn('⚙️ Abrir Ajustes API', openSettings), link('📖 Tutorial paso a paso', 'https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/')])
            ]);
        } else if (kind === 'youtube') {
            card('📺 Conectar tu canal de YouTube', [
                para('Con tu canal conectado, Estrategia IA y el Kit de Publicación usan tus estadísticas reales.'),
                steps([
                    ['En ', link('Google Cloud', 'https://console.cloud.google.com/'), ' crea un proyecto y habilita YouTube Data API v3 y YouTube Analytics API.'],
                    'Configura la pantalla de consentimiento OAuth y agrega como usuario de prueba el correo que administra tu canal.',
                    'Copia tu ID de canal (YouTube > Configuración > Configuración avanzada).',
                    'En Pivot, abre YouTube, pulsa Conectar e inicia sesión con esa cuenta.'
                ]),
                acts([link('📖 Tutorial con capturas', 'https://pivotaistudio.com/conectar-tu-canal-de-youtube/')])
            ]);
        } else if (kind === 'analisis') {
            const cmp = kitEl('div', 'pv-cmp');
            const a = kitEl('div', ''); a.appendChild(kitEl('b', '', '🔊 Por audio')); a.appendChild(document.createTextNode('Mide la onda de sonido: encuentra silencios y pausas reales. Cortes más precisos; un poco más lento.'));
            const t = kitEl('div', ''); t.appendChild(kitEl('b', '', '📝 Por texto')); t.appendChild(document.createTextNode('Transcribe y entiende lo que se dice: ideal para elegir temas, ganchos y estructura. Muy rápido; los cortes exactos se afinan con el audio.'));
            cmp.appendChild(a); cmp.appendChild(t);
            card('🎙️ Análisis por audio o por texto', [
                cmp,
                para('Consejo: audio para podcasts y entrevistas donde importa el ritmo; texto para buscar ideas o armar un borrador rápido. Las herramientas nuevas (Clips IA, Estructura IA, Multicámara IA) combinan ambos automáticamente.'),
                acts([link('📖 Más información', 'https://pivotaistudio.com/analisis-por-audio-o-por-texto/')])
            ]);
        } else if (kind === 'soporte') {
            const nodes = [
                para('Antes de escribirnos, revisa el Estado de Pivot: muchas veces indica qué falta y cómo arreglarlo.'),
                steps([
                    'Pulsa "Copiar diagnóstico" (incluye el estado y el último error).',
                    ['Escríbenos en ', link('pivotaistudio.com/contacto', 'https://pivotaistudio.com/contacto/'), ', pega el diagnóstico y, si puedes, agrega una captura de pantalla.']
                ])
            ];
            const list = [btn('📋 Copiar diagnóstico', b => { runChecks(false).then(() => kitCopy(diagnosticText(), b)); }), btn('🚦 Ver estado', () => showHelp('estado')), link('💬 Contactar', 'https://pivotaistudio.com/contacto/')];
            try {
                const log = path.join(require('os').homedir(), '.pivot', 'last_error.log');
                if (fs.existsSync(log)) list.push(btn('📂 Ver último error', () => {
                    if (process.platform === 'win32') cp.exec(`explorer /select,"${log}"`); else cp.spawn('open', ['-R', log]);
                }));
            } catch (e) {}
            nodes.push(acts(list));
            card('💬 Contactar con soporte', nodes);
        }
    }
    window.pivotShowHelp = showHelp;
    helpMenu.querySelectorAll('.pv-help-item').forEach(it => it.addEventListener('click', e => {
        e.stopPropagation();
        closeAll();
        showHelp(it.getAttribute('data-help'));
    }));
})();
