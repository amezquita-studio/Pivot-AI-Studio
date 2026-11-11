// ========== YOUTUBE v1.1.0 (pastilla + panel con pestañas) ==========
const ytInlineStats = document.getElementById('yt-inline-stats');
const ytDashboardPopup = document.getElementById('yt-dashboard-popup');
const dashAnalyzeBtn = document.getElementById('dash-analyze-btn');
const dashIdeasBtn = document.getElementById('dash-ideas-btn');
const dashAuthBtn = document.getElementById('dash-auth-btn');
const ytEl = id => document.getElementById(id);
const ytState = { stats: null, analytics: null, updated: 0, loading: false };

const ytFmt = n => (n === undefined || n === null || isNaN(n)) ? '-' : Number(n).toLocaleString('es-CO');
const ytShort = n => {
    if (n === undefined || n === null || isNaN(n)) return '-';
    n = Number(n);
    if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(n >= 1e7 ? 0 : 1).replace('.0', '') + ' M';
    if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace('.0', '') + ' mil';
    return String(n);
};
const ytDur = s => {
    if (!s && s !== 0) return '-';
    s = Math.round(s);
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`;
};
function ytDelta(cur, prev) {
    if (cur === undefined || prev === undefined || prev === null) return { txt: '', cls: 'yt2-flat' };
    if (!prev) return cur ? { txt: 'nuevo', cls: 'yt2-up' } : { txt: '', cls: 'yt2-flat' };
    const pct = ((cur - prev) / Math.abs(prev)) * 100;
    if (Math.abs(pct) < 1) return { txt: '= igual', cls: 'yt2-flat' };
    return { txt: `${pct > 0 ? '▲' : '▼'} ${Math.abs(pct).toFixed(0)} %`, cls: pct > 0 ? 'yt2-up' : 'yt2-down' };
}
function ytCountry(code) {
    let name = code;
    try { name = new Intl.DisplayNames(['es'], { type: 'region' }).of(code) || code; } catch (e) {}
    let flag = '';
    if (/^[A-Z]{2}$/.test(code)) flag = String.fromCodePoint(...code.split('').map(c => 127397 + c.charCodeAt(0))) + ' ';
    return flag + name;
}
function ytBar(label, pct, val) {
    const w = Math.max(0, Math.min(100, Number(pct) || 0));
    return `<div class="yt2-bar"><span class="lbl" title="${escapeHtml(label)}">${escapeHtml(label)}</span><span class="trk"><span class="fill" style="display:block;width:${w}%"></span></span><span class="val">${escapeHtml(val)}</span></div>`;
}
function ytOpenUrl(url) {
    const u = safeHttpUrl(url);
    if (u && window.cep && window.cep.util) window.cep.util.openURLInDefaultBrowser(u);
}

// ---------- Abrir / cerrar ----------
function ytToggle(open) {
    const show = open !== undefined ? open : ytDashboardPopup.style.display !== 'flex';
    ytDashboardPopup.style.display = show ? 'flex' : 'none';
    ytInlineStats.classList.toggle('open', show);
    ytInlineStats.setAttribute('aria-expanded', show ? 'true' : 'false');
    if (show && ytState.updated && Date.now() - ytState.updated > 30 * 60 * 1000) loadYouTubeStats(true);
}
ytInlineStats.addEventListener('click', e => {
    e.stopPropagation();
    if (ytInlineStats.getAttribute('data-license-locked') === 'true') {
        showLicensePopup('El panel de YouTube requiere una licencia activa. Ingresa tu clave para desbloquearlo.');
        return;
    }
    ytToggle();
});
ytInlineStats.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ytInlineStats.click(); } });
document.addEventListener('click', e => {
    if (ytDashboardPopup.style.display === 'flex' && !ytInlineStats.contains(e.target) && !ytDashboardPopup.contains(e.target)) ytToggle(false);
});
document.addEventListener('keydown', e => { if (e.key === 'Escape' && ytDashboardPopup.style.display === 'flex') ytToggle(false); });
ytEl('yt2-close').addEventListener('click', () => ytToggle(false));
ytEl('yt2-refresh').addEventListener('click', () => loadYouTubeStats(true));
ytEl('yt2-open').addEventListener('click', () => {
    const s = ytState.stats || {};
    const ch = s.customUrl ? `https://www.youtube.com/${s.customUrl.startsWith('@') ? s.customUrl : '@' + s.customUrl}` :
        `https://www.youtube.com/channel/${localStorage.getItem('youtubeChannel') || ''}`;
    ytOpenUrl(ch);
});
document.querySelectorAll('[data-yt-tab]').forEach(b => b.addEventListener('click', () => {
    document.querySelectorAll('[data-yt-tab]').forEach(x => x.classList.toggle('active', x === b));
    document.querySelectorAll('[data-yt-panel]').forEach(p => { p.hidden = p.getAttribute('data-yt-panel') !== b.getAttribute('data-yt-tab'); });
}));

// ---------- Datos ----------
function ytRunProxy(args) {
    return new Promise(resolve => {
        const proxyPath = path.join(realExtPathRoot, '..', 'search_proxy.py');
        let out = '';
        let proc;
        try {
            proc = spawn(PYTHON_CMD, ['-u', proxyPath].concat(args), { windowsHide: true, env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
        } catch (e) { resolve({ error: 'No se pudo iniciar Python: ' + e.message }); return; }
        proc.stdout.setEncoding('utf8');
        proc.stdout.on('data', d => { out += d; });
        proc.on('error', e => resolve({ error: 'No se pudo iniciar Python: ' + e.message }));
        proc.on('close', () => {
            try { resolve(JSON.parse(out.trim().split('\n').pop())); }
            catch (e) { resolve({ error: 'Respuesta inesperada de YouTube.' }); }
        });
    });
}

function ytSaveCache() {
    try { localStorage.setItem('yt2Cache', JSON.stringify({ stats: ytState.stats, analytics: ytState.analytics, updated: ytState.updated })); } catch (e) {}
}

async function loadYouTubeStats(force) {
    const ytKey = localStorage.getItem('youtubeAPI') || '';
    const ytChannel = localStorage.getItem('youtubeChannel') || '';
    if (!ytKey || !ytChannel) { ytInlineStats.style.display = 'none'; return; }
    ytInlineStats.style.display = 'inline-flex';

    if (!force && !ytState.stats) {
        try {
            const c = JSON.parse(localStorage.getItem('yt2Cache') || '{}');
            if (c.stats) { ytState.stats = c.stats; ytState.analytics = c.analytics || null; ytState.updated = c.updated || 0; ytRender(); }
        } catch (e) {}
    }
    if (ytState.loading) return;
    ytState.loading = true;
    ytEl('yt2-refresh').classList.add('spin');
    const data = await ytRunProxy(['youtube_stats', ytChannel, ytKey]);
    if (data.stats) {
        ytState.stats = data.stats;
    } else if (!ytState.stats) {
        ytEl('yt-channel-name').textContent = 'Revisa la llave';
        ytInlineStats.title = data.error || 'Error de YouTube';
    }
    const ana = await ytRunProxy(['youtube_analytics', '_', '_']);
    ytState.loading = false;
    ytEl('yt2-refresh').classList.remove('spin');
    if (ana.analytics) { ytState.analytics = ana.analytics; ytState.authNeeded = false; }
    else { ytState.authNeeded = !!ana.auth_required || !ytState.analytics; ytState.authError = ana.auth_required ? '' : (ana.error || ''); }
    ytState.updated = Date.now();
    ytSaveCache();
    ytRender();
}
// Compatibilidad con código anterior
function fetchYouTubeAnalytics() { return loadYouTubeStats(true); }

// ---------- Pintar ----------
function ytRender() {
    const s = ytState.stats;
    if (s) {
        ytEl('yt-channel-name').textContent = s.channelName || 'Tu canal';
        ytEl('yt-subs-count').textContent = s.hiddenSubscribers ? 'oculto' : ytShort(s.subscribersRaw !== undefined ? s.subscribersRaw : s.subscribers);
        ytEl('yt-vids-count').textContent = s.videoCount || '';
        const thumb = safeHttpUrl(s.thumbnail);
        if (thumb) { ytEl('yt-channel-thumb').src = thumb; ytEl('dash-yt-thumb').src = thumb; }
        ytEl('dash-yt-name').textContent = s.channelName || 'Tu canal';
        ytEl('dash-yt-handle').textContent = s.customUrl ? (s.customUrl.startsWith('@') ? s.customUrl : '@' + s.customUrl) : '';
        ytEl('dash-yt-subs').textContent = s.hiddenSubscribers ? 'Oculto' : (s.subscribersRaw !== undefined ? ytFmt(s.subscribersRaw) : s.subscribers);
        ytEl('dash-yt-views').textContent = s.viewsRaw !== undefined ? ytShort(s.viewsRaw) : s.views;
        ytEl('dash-yt-vids').textContent = s.videosRaw !== undefined ? ytFmt(s.videosRaw) : s.videoCount;
    }

    const a = ytState.analytics;
    const connected = !!a && !ytState.authNeeded;
    ytEl('dash-yt-auth-container').style.display = connected ? 'none' : 'flex';
    ytEl('dash-yt-analytics').style.display = connected ? 'block' : 'none';
    ytEl('dash-yt-thumb').classList.toggle('connected', connected);
    if (!connected && ytState.authError) {
        ytEl('yt2-auth-msg').textContent = ytState.authError;
        ytEl('yt2-auth-msg').className = 'yt2-msg';
    }

    const trend = ytEl('yt-pill-trend');
    trend.textContent = ''; trend.className = 'yt2-pill-trend';
    if (!a) return;
    const cmp = a.compare || {};
    if (cmp.views) {
        const d = ytDelta(cmp.views[0], cmp.views[1]);
        trend.textContent = d.txt.replace(' %', '%');
        trend.className = 'yt2-pill-trend ' + d.cls;
        trend.title = 'Vistas de los últimos 28 días comparadas con los 28 anteriores';
    }

    // Resumen 28 días
    const card = (label, value, cur, prev) => {
        const d = ytDelta(cur, prev);
        return `<div class="yt2-card"><span>${label}</span><b>${value}</b><i class="${d.cls}">${d.txt || '&nbsp;'}</i></div>`;
    };
    const c = k => cmp[k] || [undefined, undefined];
    ytEl('yt2-kpi28').innerHTML = [
        card('Vistas', ytShort(c('views')[0] !== undefined ? c('views')[0] : a.views_28), c('views')[0], c('views')[1]),
        card('Horas vistas', ytFmt(c('watch_hours')[0] !== undefined ? c('watch_hours')[0] : a.watch_time_hours_28), c('watch_hours')[0], c('watch_hours')[1]),
        card('Suscriptores netos', (c('subs_net')[0] > 0 ? '+' : '') + ytFmt(c('subs_net')[0] !== undefined ? c('subs_net')[0] : a.subs_gained_28), c('subs_net')[0], c('subs_net')[1]),
        card('Duración media', ytDur(a.avg_view_duration_sec_28)),
        card('% del video visto', a.avg_view_pct_28 !== undefined ? `${a.avg_view_pct_28}%` : '-'),
        card('Me gusta', ytShort(c('likes')[0]), c('likes')[0], c('likes')[1]),
        card('Comentarios', ytShort(c('comments')[0]), c('comments')[0], c('comments')[1]),
        card('Compartidos', ytShort(c('shares')[0]), c('shares')[0], c('shares')[1])
    ].join('');
    ytEl('yt2-kpi365').innerHTML = [
        card('Vistas', ytShort(a.views_365)),
        card('Horas vistas', ytFmt(a.watch_time_hours)),
        card('Suscriptores', `+${ytFmt(a.subs_gained_365)}` + (a.subs_lost_365 ? ` / −${ytFmt(a.subs_lost_365)}` : '')),
        card('Duración media', ytDur(a.avg_view_duration_sec))
    ].join('');
    ytDrawChart(a.daily || []);

    // Contenido
    const kindLabel = { video: 'Video', short: 'Short', live: 'Directo' };
    const recent = a.recent_videos || [];
    ytEl('yt2-recent').innerHTML = recent.length ? recent.map(v => {
        const date = v.published ? new Date(v.published).toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }) : '';
        return `<button type="button" class="yt2-video" data-yt-video="${escapeHtml(v.id)}" data-yt-kind="${escapeHtml(v.kind)}">
            <img src="${escapeHtml(safeHttpUrl(v.thumb))}" alt="" loading="lazy">
            <span class="txt"><span class="t" title="${escapeHtml(v.title)}">${escapeHtml(v.title)}</span>
            <span class="m"><span class="yt2-kind ${escapeHtml(v.kind)}">${kindLabel[v.kind] || 'Video'}</span><span>👁 ${ytShort(v.views)}</span><span>👍 ${ytShort(v.likes)}</span><span>💬 ${ytShort(v.comments)}</span><span>${escapeHtml(date)}</span></span></span>
        </button>`;
    }).join('') : '<div class="yt2-empty">Sin datos de publicaciones recientes.</div>';

    const reg = a.recent_50_regular || 0, sh = a.recent_50_shorts || 0, lv = a.recent_50_lives || 0, tot = reg + sh + lv;
    ytEl('yt2-mix').innerHTML = tot ? `<div class="yt2-split"><div style="width:${reg / tot * 100}%;background:#7a3ef8"></div><div style="width:${sh / tot * 100}%;background:#e040fb"></div><div style="width:${lv / tot * 100}%;background:#ff3b3b"></div></div>
        <div class="yt2-legend"><span style="--c:#7a3ef8">Videos ${reg}</span><span style="--c:#e040fb">Shorts ${sh}</span><span style="--c:#ff3b3b">Directos ${lv}</span></div>` : '<div class="yt2-empty">Sin datos.</div>';

    const top = a.top_videos_by_subs || [];
    ytEl('dash-top-videos').innerHTML = top.length ? top.map((v, i) => `<button type="button" class="yt2-video" data-yt-video="${escapeHtml(v.video_id)}">
        <span class="yt2-rank">${i + 1}</span>
        <span class="txt"><span class="t" title="${escapeHtml(v.title)}">${escapeHtml(v.title)}</span>
        <span class="m"><span class="yt2-up">+${ytFmt(v.subs_gained)} suscriptores</span><span>👁 ${ytShort(v.views)}</span><span>${ytFmt(v.watch_hours)} h</span></span></span>
    </button>`).join('') : '<div class="yt2-empty">Sin datos.</div>';

    // Audiencia
    const subPct = Number(a.audience_subscribed_pct) || 0, unsubPct = Number(a.audience_unsubscribed_pct) || 0;
    ytEl('yt2-subs-split').innerHTML = (subPct + unsubPct) ? `<div class="yt2-split"><div style="width:${subPct}%;background:#3ddc84"></div><div style="width:${unsubPct}%;background:#ffb74d"></div></div>
        <div class="yt2-legend"><span style="--c:#3ddc84">Suscritos ${subPct}%</span><span style="--c:#ffb74d">No suscritos ${unsubPct}%</span></div>` : '<div class="yt2-empty">Sin datos.</div>';
    ytEl('dash-age-groups').innerHTML = (a.age_groups || []).map(g => ytBar(`${g.age} años`, g.pct, `${Number(g.pct) || 0}%`)).join('') || '<div class="yt2-empty">YouTube no comparte edades con pocas vistas.</div>';
    const cTotal = (a.top_countries || []).reduce((s2, x) => s2 + (x.views || 0), 0);
    ytEl('dash-countries-list').innerHTML = (a.top_countries || []).map(x => ytBar(ytCountry(x.country), cTotal ? x.views / cTotal * 100 : 0, ytShort(x.views))).join('') || '<div class="yt2-empty">Sin datos.</div>';
    const trafficNames = { YT_SEARCH: 'Búsqueda de YouTube', EXT_URL: 'Enlaces externos', RELATED_VIDEO: 'Videos sugeridos', YT_OTHER_PAGE: 'Otras páginas de YouTube', NOTIFICATION: 'Notificaciones', SUBSCRIBER: 'Feed de suscripciones', NO_LINK_OTHER: 'Directo u otros', PLAYLIST: 'Listas de reproducción', YT_CHANNEL: 'Página del canal', SHORTS: 'Feed de Shorts', END_SCREEN: 'Pantallas finales', ANNOTATION: 'Tarjetas', ADVERTISING: 'Anuncios', CAMPAIGN_CARD: 'Campañas', HASHTAGS: 'Hashtags', SOUND_PAGE: 'Página de sonido', LIVE_REDIRECT: 'Redirección en vivo' };
    const tTotal = (a.traffic_sources || []).reduce((s2, x) => s2 + (x.views || 0), 0);
    ytEl('dash-traffic-sources').innerHTML = (a.traffic_sources || []).map(x => ytBar(trafficNames[x.source] || x.source, tTotal ? x.views / tTotal * 100 : 0, `${tTotal ? Math.round(x.views / tTotal * 100) : 0}%`)).join('') || '<div class="yt2-empty">Sin datos.</div>';
    const devNames = { MOBILE: '📱 Celular', DESKTOP: '💻 Computador', TABLET: '📲 Tablet', TV: '📺 TV', GAME_CONSOLE: '🎮 Consola', UNKNOWN_PLATFORM: 'Otro' };
    const dTotal = (a.devices || []).reduce((s2, x) => s2 + (x.views || 0), 0);
    ytEl('dash-devices').innerHTML = (a.devices || []).map(x => ytBar(devNames[x.device] || x.device, dTotal ? x.views / dTotal * 100 : 0, `${dTotal ? Math.round(x.views / dTotal * 100) : 0}%`)).join('') || '<div class="yt2-empty">Sin datos.</div>';

    ytEl('yt2-updated').textContent = ytState.updated ? `Actualizado ${new Date(ytState.updated).toLocaleString('es-CO', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })} · YouTube tarda 1 a 2 días en consolidar datos` : '';
}

function ytDrawChart(daily) {
    const svg = ytEl('yt2-chart');
    if (!daily.length) { svg.innerHTML = '<text x="150" y="48" fill="#777784" font-size="10" text-anchor="middle">Sin datos diarios</text>'; ytEl('yt2-chart-range').textContent = ''; return; }
    const W = 300, H = 90, pad = 4;
    const vals = daily.map(d => d.v);
    const max = Math.max(1, ...vals);
    const x = i => pad + (i * (W - 2 * pad)) / Math.max(1, daily.length - 1);
    const y = v => H - pad - (v / max) * (H - 2 * pad - 10);
    const pts = daily.map((d, i) => `${x(i).toFixed(1)},${y(d.v).toFixed(1)}`).join(' ');
    const area = `${x(0).toFixed(1)},${H - pad} ${pts} ${x(daily.length - 1).toFixed(1)},${H - pad}`;
    const fmtD = s => { try { return new Date(s + 'T12:00:00').toLocaleDateString('es-CO', { day: 'numeric', month: 'short' }); } catch (e) { return s; } };
    const best = vals.indexOf(max);
    svg.innerHTML = `<defs><linearGradient id="yt2g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#7a3ef8" stop-opacity="0.45"/><stop offset="1" stop-color="#7a3ef8" stop-opacity="0"/></linearGradient></defs>
        <polygon points="${area}" fill="url(#yt2g)"/>
        <polyline points="${pts}" fill="none" stroke="#a98bff" stroke-width="1.6" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
        ${daily.map((d, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(d.v).toFixed(1)}" r="${i === best ? 2.6 : 1.4}" fill="${i === best ? '#00c6fe' : '#a98bff'}"><title>${escapeHtml(fmtD(d.d))}: ${ytFmt(d.v)} vistas</title></circle>`).join('')}
        <text x="${Math.min(W - 40, Math.max(4, x(best) - 20)).toFixed(1)}" y="${Math.max(9, y(max) - 4).toFixed(1)}" fill="#c8c8d0" font-size="8">máx ${ytShort(max)}</text>`;
    ytEl('yt2-chart-range').textContent = `${fmtD(daily[0].d)} – ${fmtD(daily[daily.length - 1].d)}`;
}

ytDashboardPopup.addEventListener('click', e => {
    const v = e.target.closest('[data-yt-video]');
    if (!v) return;
    const id = v.getAttribute('data-yt-video');
    if (!/^[\w-]{6,20}$/.test(id)) return;
    ytOpenUrl(v.getAttribute('data-yt-kind') === 'short' ? `https://www.youtube.com/shorts/${id}` : `https://www.youtube.com/watch?v=${id}`);
});

// ---------- Conectar Analytics ----------
dashAuthBtn.addEventListener('click', () => {
    const msg = ytEl('yt2-auth-msg');
    dashAuthBtn.disabled = true;
    dashAuthBtn.textContent = 'Abriendo el navegador...';
    msg.className = 'yt2-msg ok';
    msg.textContent = 'Autoriza el acceso en la ventana del navegador y vuelve aquí.';
    const authPath = path.join(realExtPathRoot, '..', 'yt_auth.py');
    let out = '', errOut = '';
    let proc;
    try { proc = spawn(PYTHON_CMD, ['-u', authPath], { windowsHide: true }); }
    catch (e) { dashAuthBtn.disabled = false; dashAuthBtn.textContent = 'Conectar'; msg.className = 'yt2-msg'; msg.textContent = 'No se pudo iniciar Python.'; return; }
    proc.stdout.setEncoding('utf8'); proc.stderr.setEncoding('utf8');
    proc.stdout.on('data', d => { out += d; });
    proc.stderr.on('data', d => { errOut += d; });
    const timer = setTimeout(() => pivotKillTree(proc), 5 * 60 * 1000);
    const finish = () => { clearTimeout(timer); dashAuthBtn.disabled = false; dashAuthBtn.textContent = 'Conectar'; };
    proc.on('error', e => { finish(); msg.className = 'yt2-msg'; msg.textContent = 'No se pudo iniciar Python: ' + e.message; });
    proc.on('close', () => {
        finish();
        let data = null;
        try { data = JSON.parse(out.trim().split('\n').pop()); } catch (e) {}
        if (data && data.success) {
            msg.className = 'yt2-msg ok';
            msg.textContent = '¡Conectado! Cargando tus métricas...';
            loadYouTubeStats(true);
        } else {
            msg.className = 'yt2-msg';
            msg.textContent = (data && data.error) ? `No se pudo conectar: ${data.error}` : 'No se completó la conexión (¿se cerró el navegador o pasaron 5 minutos?).';
            if (errOut) console.error('yt_auth:', errOut);
        }
    });
});

// ---------- Acciones con IA ----------
dashAnalyzeBtn.addEventListener('click', () => {
    const ytKey = localStorage.getItem('youtubeAPI') || '';
    const ytChannel = localStorage.getItem('youtubeChannel') || '';
    if (!ytKey || !ytChannel) return;
    ytToggle(false);
    promptInput.value = `/action youtube ${ytKey} ${ytChannel}`;
    handleSend('📊 Estrategia de YouTube para mi video');
});
dashIdeasBtn.addEventListener('click', () => {
    const ytKey = localStorage.getItem('youtubeAPI') || '';
    const ytChannel = localStorage.getItem('youtubeChannel') || '';
    if (!ytKey || !ytChannel) return;
    ytToggle(false);
    promptInput.value = `/action ideas_nicho ${ytKey} ${ytChannel}`;
    handleSend('💡 Ideas de nicho para mi canal');
});

loadYouTubeStats();

