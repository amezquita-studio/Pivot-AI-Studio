// ========== BUSCADOR DE RECURSOS v1.1.0 ==========
// Galerías y tipos según lo que permite cada API (ver modules/stock.py).
// La búsqueda la hace Python (search_proxy.py stock ...) leyendo las llaves de config.json,
// así las llaves ya no viajan por la línea de comandos.
const SX_PROVIDERS = {
    pexels:    { label: 'Pexels',    key: 'pexelsAPI',    types: ['video', 'photo'], site: 'https://www.pexels.com', orientation: true },
    pixabay:   { label: 'Pixabay',   key: 'pixabayAPI',   types: ['video', 'photo', 'illustration', 'vector'], site: 'https://pixabay.com', orientation: true },
    freepik:   { label: 'Freepik',   key: 'freepikAPI',   types: ['photo', 'vector', 'psd', 'icon', 'video'], site: 'https://www.freepik.com', orientation: true, license: true },
    openverse: { label: 'Openverse', key: null,           types: ['photo', 'audio'], site: 'https://openverse.org', note: 'Creative Commons, sin llave' },
    freesound: { label: 'Freesound', key: 'freesoundAPI', types: ['audio'], site: 'https://freesound.org', note: 'Efectos de sonido' }
};
const SX_TYPES = {
    video: '🎬 Videos', photo: '📷 Fotos', illustration: '🖌️ Ilustraciones', vector: '✒️ Vectores',
    psd: '🧩 PSD', icon: '⭐ Iconos', audio: '🎵 Audio'
};
const SX_TYPE_SHORT = { video: 'Video', photo: 'Foto', illustration: 'Ilustración', vector: 'Vector', psd: 'PSD', icon: 'Icono', audio: 'Audio' };

const sxState = { provider: 'pexels', type: 'video', page: 1, query: '', loading: false, results: [], proc: null, audio: null, playingId: '' };
try {
    const saved = JSON.parse(localStorage.getItem('sxState') || '{}');
    if (saved.provider && SX_PROVIDERS[saved.provider]) sxState.provider = saved.provider;
    if (saved.type && SX_PROVIDERS[sxState.provider].types.includes(saved.type)) sxState.type = saved.type;
    else sxState.type = SX_PROVIDERS[sxState.provider].types[0];
} catch (e) {}

const searchInput = document.getElementById('stock-search-input');
const resultsGrid = document.getElementById('search-results-grid');
const loadMoreBtn = document.getElementById('load-more-btn');
const sxProvidersEl = document.getElementById('sx-providers');
const sxTypesEl = document.getElementById('sx-types');
const sxOrientation = document.getElementById('sx-orientation');
const sxLicense = document.getElementById('sx-license');
const sxCount = document.getElementById('sx-count');
const sxAttrib = document.getElementById('sx-attrib');

function sxHasKey(p) {
    const cfg = SX_PROVIDERS[p];
    return !cfg.key || !!(localStorage.getItem(cfg.key) || '').trim();
}

function sxSaveState() {
    try { localStorage.setItem('sxState', JSON.stringify({ provider: sxState.provider, type: sxState.type })); } catch (e) {}
}

function sxRenderChips() {
    sxProvidersEl.innerHTML = '';
    Object.keys(SX_PROVIDERS).forEach(p => {
        const cfg = SX_PROVIDERS[p];
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'sx-chip' + (p === sxState.provider ? ' active' : '');
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', p === sxState.provider ? 'true' : 'false');
        b.title = sxHasKey(p) ? (cfg.note || cfg.label) : `Falta la llave de ${cfg.label} (Ajustes API)`;
        b.innerHTML = `<span class="sx-dot ${sxHasKey(p) ? 'ok' : ''}"></span>${escapeHtml(cfg.label)}`;
        b.addEventListener('click', () => {
            if (sxState.provider === p) return;
            sxState.provider = p;
            if (!cfg.types.includes(sxState.type)) sxState.type = cfg.types[0];
            sxSaveState();
            sxRenderChips();
            if (sxState.query) sxSearch(false);
            else sxShowIntro();
        });
        sxProvidersEl.appendChild(b);
    });

    sxTypesEl.innerHTML = '';
    SX_PROVIDERS[sxState.provider].types.forEach(t => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'sx-chip' + (t === sxState.type ? ' active' : '');
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', t === sxState.type ? 'true' : 'false');
        b.textContent = SX_TYPES[t];
        b.addEventListener('click', () => {
            if (sxState.type === t) return;
            sxState.type = t;
            sxSaveState();
            sxRenderChips();
            if (sxState.query) sxSearch(false);
        });
        sxTypesEl.appendChild(b);
    });

    const cfg = SX_PROVIDERS[sxState.provider];
    document.getElementById('sx-orientation-wrap').style.display = (cfg.orientation && sxState.type !== 'audio' && sxState.type !== 'icon') ? '' : 'none';
    document.getElementById('sx-license-wrap').style.display = cfg.license ? '' : 'none';
    sxAttrib.innerHTML = `Resultados de <a href="${escapeHtml(cfg.site)}">${escapeHtml(cfg.label)}</a>. Revisa la licencia de cada recurso antes de publicarlo.`;
}

function sxShowMessage(html, isError = false) {
    resultsGrid.innerHTML = `<div class="sx-empty${isError ? ' error' : ''}">${html}</div>`;
    loadMoreBtn.style.display = 'none';
    sxCount.textContent = '';
}

function sxShowIntro() {
    const p = sxState.provider, cfg = SX_PROVIDERS[p];
    if (!sxHasKey(p)) {
        sxShowMessage(`Para buscar en ${escapeHtml(cfg.label)} necesitas su llave de API.<br><button type="button" id="sx-go-settings">Ir a Ajustes API</button>`);
        const go = document.getElementById('sx-go-settings');
        if (go) go.addEventListener('click', () => document.getElementById('tab-settings').click());
        return;
    }
    sxShowMessage(`Escribe qué buscas en ${escapeHtml(cfg.label)}.`);
}

function sxFmtDur(s) {
    if (s === null || s === undefined || isNaN(s)) return '';
    s = Math.round(Number(s));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function sxCard(item, index) {
    const type = item.type || 'photo';
    const thumb = escapeHtml(safeHttpUrl(item.thumb));
    const preview = escapeHtml(safeHttpUrl(item.preview));
    const tag = `${escapeHtml(SX_PROVIDERS[item.provider] ? SX_PROVIDERS[item.provider].label : item.provider)} · ${escapeHtml(SX_TYPE_SHORT[type] || type)}`;
    const dur = sxFmtDur(item.duration);
    const meta = [item.author ? `<b>${escapeHtml(item.author)}</b>` : '', escapeHtml(item.license || '')].filter(Boolean).join(' · ');
    const size = (item.width && item.height) ? ` · ${item.width}×${item.height}` : '';
    const prem = item.premium ? '<span class="sx-prem">Premium</span>' : '';
    const viewBtn = safeHttpUrl(item.page_url) ? `<button type="button" class="sx-btn ghost" data-sx-view="${index}" title="Ver en la galería">↗</button>` : '';

    if (type === 'audio') {
        return `<div class="sx-card audio" data-index="${index}">
            <div class="sx-media">
                <button type="button" class="sx-play" data-sx-play="${index}" aria-label="Escuchar">▶</button>
                ${thumb ? `<img src="${thumb}" alt="">` : `<span class="sx-audio-title">${escapeHtml(item.title || 'Sonido')}</span>`}
                ${dur ? `<span class="sx-dur">${dur}</span>` : ''}
            </div>
            <div class="sx-meta" title="${escapeHtml(item.title || '')}">${thumb ? `<b>${escapeHtml(item.title || 'Sonido')}</b> · ` : ''}${meta}</div>
            <div class="sx-actions">
                <button type="button" class="sx-btn primary" data-sx-get="${index}">Importar</button>${viewBtn}
            </div>
        </div>`;
    }
    return `<div class="sx-card ${type}" data-index="${index}">
        <div class="sx-media">
            <img src="${thumb}" alt="${escapeHtml(item.title || '')}" loading="lazy" onerror="this.style.visibility='hidden'">
            ${type === 'video' && preview ? `<video muted loop playsinline preload="none" data-src="${preview}"></video>` : ''}
            <span class="sx-tag">${tag}</span>${prem}
            ${dur ? `<span class="sx-dur">${dur}</span>` : ''}
            <div class="sx-actions">
                <button type="button" class="sx-btn primary" data-sx-get="${index}">${item.premium ? 'Importar (Premium)' : 'Importar'}</button>${viewBtn}
            </div>
        </div>
        <div class="sx-meta" title="${escapeHtml(item.title || '')}">${meta}${size}</div>
    </div>`;
}

function sxRender(newItems, append) {
    const start = append ? sxState.results.length : 0;
    if (!append) sxState.results = [];
    sxState.results = sxState.results.concat(newItems);
    const html = newItems.map((it, i) => sxCard(it, start + i)).join('');
    if (append) resultsGrid.insertAdjacentHTML('beforeend', html);
    else resultsGrid.innerHTML = html;
    sxCount.textContent = `${sxState.results.length} resultado${sxState.results.length === 1 ? '' : 's'}`;
}

function sxSearch(append) {
    if (sxState.loading) return;
    if (typeof isLicenseBlocked === 'function' && isLicenseBlocked('/action recursos')) {
        showLicensePopup('Esta función requiere una licencia activa. Ingresa tu clave para desbloquearla.');
        return;
    }
    const p = sxState.provider;
    if (!sxHasKey(p)) { sxShowIntro(); return; }
    if (!sxState.query) { sxShowIntro(); return; }
    sxState.page = append ? sxState.page + 1 : 1;
    sxState.loading = true;
    sxStopAudio();
    if (!append) {
        sxShowMessage(`Buscando "${escapeHtml(sxState.query)}" en ${escapeHtml(SX_PROVIDERS[p].label)}...`);
    } else {
        loadMoreBtn.textContent = 'Cargando...';
        loadMoreBtn.disabled = true;
    }
    const args = JSON.stringify({
        provider: p, query: sxState.query, type: sxState.type, page: sxState.page,
        orientation: sxOrientation.value, license: sxLicense.value
    });
    const proxyPath = path.join(realExtPathRoot, '..', 'search_proxy.py');
    let out = '', err = '';
    let proc;
    try {
        proc = spawn(PYTHON_CMD, ['-u', proxyPath, 'stock', args], {
            windowsHide: true, env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' }
        });
    } catch (e) {
        sxState.loading = false;
        sxShowMessage('No se pudo iniciar Python: ' + escapeHtml(e.message), true);
        return;
    }
    sxState.proc = proc;
    proc.stdout.setEncoding('utf8');
    proc.stderr.setEncoding('utf8');
    proc.stdout.on('data', d => { out += d; });
    proc.stderr.on('data', d => { err += d; });
    const done = () => {
        sxState.loading = false;
        sxState.proc = null;
        loadMoreBtn.textContent = 'Cargar más';
        loadMoreBtn.disabled = false;
    };
    proc.on('error', e => { done(); sxShowMessage('No se pudo iniciar Python: ' + escapeHtml(e.message), true); });
    proc.on('close', () => {
        done();
        let data;
        try { data = JSON.parse(out.trim().split('\n').pop()); }
        catch (e) { if (!append) sxShowMessage('La búsqueda falló. ' + escapeHtml((err || out || '').trim().slice(-300)), true); return; }
        if (data.error) {
            if (!append) sxShowMessage(escapeHtml(data.error), true);
            return;
        }
        const items = Array.isArray(data.results) ? data.results : [];
        if (!append && !items.length) {
            sxShowMessage(`No encontré resultados para "${escapeHtml(sxState.query)}". Prueba otra palabra (en inglés suele haber más).`);
            return;
        }
        sxRender(items, append);
        loadMoreBtn.style.display = data.has_more ? 'block' : 'none';
        trackEvent('stock_search', { provider: p, kind: sxState.type, results: items.length });
    });
}

// ---------- Vista previa de video al pasar el ratón ----------
resultsGrid.addEventListener('mouseover', e => {
    const card = e.target.closest('.sx-card');
    if (!card) return;
    const v = card.querySelector('video[data-src]');
    if (v && !v.src) {
        v.src = v.getAttribute('data-src');
        v.addEventListener('canplay', () => v.classList.add('ready'), { once: true });
    }
    if (v) { const pr = v.play(); if (pr && pr.catch) pr.catch(() => {}); }
});
resultsGrid.addEventListener('mouseout', e => {
    const card = e.target.closest('.sx-card');
    if (!card || card.contains(e.relatedTarget)) return;
    const v = card.querySelector('video');
    if (v) { v.pause(); try { v.currentTime = 0; } catch (err) {} }
});

// ---------- Audio ----------
function sxStopAudio() {
    if (sxState.audio) { try { sxState.audio.pause(); } catch (e) {} }
    sxState.audio = null;
    sxState.playingId = '';
    resultsGrid.querySelectorAll('.sx-play.playing').forEach(b => { b.classList.remove('playing'); b.textContent = '▶'; });
}

// ---------- Clics en tarjetas ----------
resultsGrid.addEventListener('click', e => {
    const playBtn = e.target.closest('[data-sx-play]');
    const getBtn = e.target.closest('[data-sx-get]');
    const viewBtn = e.target.closest('[data-sx-view]');
    if (playBtn) {
        const item = sxState.results[Number(playBtn.getAttribute('data-sx-play'))];
        if (!item) return;
        if (sxState.playingId === item.id) { sxStopAudio(); return; }
        sxStopAudio();
        const src = safeHttpUrl(item.preview);
        if (!src) return;
        sxState.audio = new Audio(src);
        sxState.playingId = item.id;
        playBtn.classList.add('playing');
        playBtn.textContent = '❚❚';
        sxState.audio.addEventListener('ended', sxStopAudio);
        sxState.audio.play().catch(() => sxStopAudio());
        return;
    }
    if (viewBtn) {
        const item = sxState.results[Number(viewBtn.getAttribute('data-sx-view'))];
        const url = item && safeHttpUrl(item.page_url);
        if (url && window.cep && window.cep.util) window.cep.util.openURLInDefaultBrowser(url);
        return;
    }
    if (getBtn) {
        const item = sxState.results[Number(getBtn.getAttribute('data-sx-get'))];
        if (!item) return;
        if (pivotBusy) {
            addMessage('⏳ Espera a que termine la descarga o tarea actual.', 'ai');
            closeModal();
            return;
        }
        sxStopAudio();
        const payload = {
            download: item.download, provider: item.provider, type: item.type, title: item.title, id: item.id,
            ext: item.ext, author: item.author, license: item.license, attribution: item.attribution || '', page_url: item.page_url
        };
        const b64 = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64');
        promptInput.value = `/download stock:${b64}`;
        closeModal();
        handleSend();
    }
});

document.getElementById('sx-form').addEventListener('submit', e => {
    e.preventDefault();
    const q = searchInput.value.trim();
    if (!q) return;
    sxState.query = q;
    sxSearch(false);
});
loadMoreBtn.addEventListener('click', () => sxSearch(true));
[sxOrientation, sxLicense].forEach(el => el.addEventListener('change', () => { if (sxState.query) sxSearch(false); }));

// Al abrir el buscador o volver de Ajustes, refrescar el estado de las llaves
function sxRefresh() {
    sxRenderChips();
    if (!sxState.results.length) sxShowIntro();
}
sxRenderChips();
sxShowIntro();

