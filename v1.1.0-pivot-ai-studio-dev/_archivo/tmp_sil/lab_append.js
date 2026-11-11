

// ========== LABORATORIO IA v2 (v1.1.0) ==========
// Ruedas con iconos propios (clic o desplazamiento), "Auto" en cada una, luz/estilo/movimiento,
// director de fotografía IA, variaciones, imagen de referencia y galería de resultados.
const LAB2_SVG = {
    auto: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6"/>',
    cinema: '<rect x="2" y="10" width="13" height="9" rx="2"/><circle cx="6" cy="6.5" r="3"/><circle cx="12.5" cy="6.5" r="2.5"/><path d="M15 12.5l6-3v9l-6-3z"/>',
    film: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 3v18M16 3v18M4 7.5h4M4 12h4M4 16.5h4M16 7.5h4M16 12h4M16 16.5h4"/>',
    imax: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="6.6" r="1.8"/><circle cx="12" cy="17.4" r="1.8"/><circle cx="6.6" cy="12" r="1.8"/><circle cx="17.4" cy="12" r="1.8"/>',
    dslr: '<path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="3.5"/>',
    phone: '<rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18.5h2"/><circle cx="12" cy="6" r="1"/>',
    drone: '<rect x="9" y="10" width="6" height="4" rx="1"/><path d="M9 11L6.5 8.5M15 11l2.5-2.5M9 13l-2.5 2.5M15 13l2.5 2.5M3 8.5h7M14 8.5h7M3 15.5h7M14 15.5h7"/>',
    action: '<rect x="5" y="6" width="14" height="11" rx="2"/><circle cx="14" cy="11.5" r="3"/><path d="M8 9h2M10 17v3h4v-3"/>',
    vhs: '<rect x="2" y="6" width="20" height="13" rx="2"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="12" r="2"/><path d="M10 12h4M6.5 19l2-3h7l2 3"/>',
    prime: '<rect x="3" y="7" width="12" height="10" rx="1.5"/><path d="M15 9h4v6h-4M7 7v10M11 7v10"/>',
    anamorphic: '<ellipse cx="12" cy="12" rx="9.5" ry="5.5"/><ellipse cx="12" cy="12" rx="4" ry="2.2"/><path d="M1.5 12h1M21.5 12h1"/>',
    vintage: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="5.5"/><circle cx="12" cy="12" r="2"/><path d="M12 3.5v2M20.5 12h-2"/>',
    macro: '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5M10 7v6M7 10h6"/>',
    fisheye: '<circle cx="12" cy="12" r="9"/><path d="M3 12c4-3.5 14-3.5 18 0M3 12c4 3.5 14 3.5 18 0M12 3c-3.5 4-3.5 14 0 18M12 3c3.5 4 3.5 14 0 18"/>',
    tele: '<rect x="2" y="9" width="6" height="6" rx="1"/><rect x="8" y="8" width="8" height="8" rx="1"/><rect x="16" y="6.5" width="6" height="11" rx="1"/>',
    golden: '<path d="M3 17h18M6.5 17a5.5 5.5 0 0 1 11 0M12 6v2.5M5.5 9.5l1.6 1.6M18.5 9.5l-1.6 1.6M2.5 20h19"/>',
    night: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5z"/><path d="M17 4v3M15.5 5.5h3"/>',
    neon: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    studio: '<rect x="3" y="4" width="12" height="11" rx="1"/><path d="M15 6.5l5-2v13l-5-2M9 15v6M6 21h6"/>',
    window: '<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M12 3v18M4 12h16"/>',
    cloud: '<path d="M7 18h10a4 4 0 0 0 .4-8 6 6 0 0 0-11.6 1.6A3.3 3.3 0 0 0 7 18z"/>',
    backlight: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    lowkey: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
    clapper: '<path d="M3 10h18v10H3z"/><path d="M3 10l1.6-5.5 16.2-.1L19.3 10M8.5 4.4L7 10M13.5 4.4L12 10M18.5 4.4L17 10"/>',
    eye: '<path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    gem: '<path d="M6 3.5h12l3.5 5.5L12 21 2.5 9z"/><path d="M2.5 9h19M9 3.5L12 21M15 3.5L12 21"/>',
    star: '<path d="M12 3l2.6 5.6 6.1.7-4.5 4.2 1.2 6L12 16.6 6.6 19.5l1.2-6L3.3 9.3l6.1-.7z"/>',
    cube: '<path d="M12 2.5l8.5 4.8v9.4L12 21.5l-8.5-4.8V7.3z"/><path d="M12 12l8.5-4.7M12 12v9.5M12 12L3.5 7.3"/>',
    polaroid: '<rect x="4" y="3" width="16" height="18" rx="1"/><rect x="7" y="6" width="10" height="9"/>',
    tripod: '<rect x="7" y="3.5" width="10" height="6" rx="1"/><path d="M12 9.5v4M12 13.5L6 21M12 13.5L18 21M12 13.5V21"/>',
    dolly: '<rect x="3" y="4" width="18" height="16" rx="2"/><rect x="8.5" y="9" width="7" height="6"/><path d="M3 4l5.5 5M21 4l-5.5 5M3 20l5.5-5M21 20l-5.5-5"/>',
    orbit: '<ellipse cx="12" cy="13" rx="10" ry="4.5"/><circle cx="12" cy="10" r="2.5"/><path d="M18.5 9.2l2.4.8-.6 2.4"/>',
    rise: '<rect x="9" y="12" width="6" height="4" rx="1"/><path d="M9 13l-3-2.5M15 13l3-2.5M3 10.5h6M15 10.5h6M12 9V2.5M9 5l3-3 3 3"/>',
    handheld: '<path d="M2.5 12c2-4 4-4 6 0s4 4 6 0 4-4 6 0"/><path d="M2.5 17c2-2 4-2 6 0s4 2 6 0 4-2 6 0" opacity=".5"/>',
    pan: '<path d="M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4"/>',
    crane: '<path d="M4 21h8M8 21V9l11-5M8 9l3 4M19 4v4"/><rect x="16.5" y="8" width="5" height="3.5" rx=".8"/>',
    track: '<circle cx="6" cy="12" r="2.5"/><path d="M11 12h10M17 8l4 4-4 4"/>'
};
const LAB2_WHEELS = [
    { key: 'camera', title: 'Cámara', items: [
        ['auto', 'Auto', ''], ['cinema', 'Cine digital 8K', 'modular 8K digital cinema camera'], ['film', 'Película 35 mm', '35mm film camera with natural film grain'],
        ['imax', 'IMAX 65 mm', '65mm IMAX large-format film camera'], ['dslr', 'Réflex full frame', 'full-frame DSLR camera'], ['phone', 'Smartphone', 'modern smartphone camera'],
        ['drone', 'Dron', 'aerial drone camera'], ['action', 'Cámara de acción', 'wide immersive action camera'], ['vhs', 'VHS', 'VHS camcorder, retro 90s look']] },
    { key: 'lens', title: 'Lente', items: [
        ['auto', 'Auto', ''], ['prime', 'Prime cálido', 'warm cinema prime lens'], ['anamorphic', 'Anamórfico', 'anamorphic lens, oval bokeh and horizontal flares'],
        ['vintage', 'Vintage', 'vintage lens with soft glow'], ['macro', 'Macro', 'macro lens, extreme close-up detail'], ['fisheye', 'Ojo de pez', 'fisheye lens'],
        ['tele', 'Teleobjetivo', 'telephoto lens with compressed perspective']] },
    { key: 'focal', title: 'Focal', focal: true, items: [['auto', 'Auto', ''], ['14', '14', '14mm'], ['24', '24', '24mm'], ['35', '35', '35mm'], ['50', '50', '50mm'], ['85', '85', '85mm'], ['135', '135', '135mm'], ['200', '200', '200mm']] },
    { key: 'aperture', title: 'Apertura', aperture: true, items: [['auto', 'Auto', ''], ['1.2', 'f/1.2', 'f/1.2'], ['1.4', 'f/1.4', 'f/1.4'], ['2', 'f/2', 'f/2'], ['2.8', 'f/2.8', 'f/2.8'], ['4', 'f/4', 'f/4'], ['5.6', 'f/5.6', 'f/5.6'], ['8', 'f/8', 'f/8'], ['11', 'f/11', 'f/11'], ['16', 'f/16', 'f/16']] },
    { key: 'light', title: 'Luz', items: [
        ['auto', 'Auto', ''], ['golden', 'Hora dorada', 'golden hour'], ['night', 'Noche', 'blue hour night'], ['neon', 'Neón', 'neon'], ['studio', 'Estudio', 'soft studio'],
        ['window', 'Ventana', 'soft natural window'], ['cloud', 'Nublado', 'overcast diffuse'], ['backlight', 'Contraluz', 'backlit rim'], ['lowkey', 'Dramática', 'low-key dramatic chiaroscuro']] },
    { key: 'style', title: 'Estilo', items: [
        ['auto', 'Auto', ''], ['clapper', 'Cine', 'cinematic color-graded'], ['eye', 'Documental', 'documentary realism'], ['dslr', 'Fotorrealista', 'photorealistic'],
        ['gem', 'Comercial', 'high-end commercial advertising'], ['star', 'Anime', 'anime illustration'], ['cube', 'Render 3D', '3D animated render'],
        ['lowkey', 'Cine negro', 'black and white film noir'], ['polaroid', 'Retro', 'retro analog film']] },
    { key: 'movement', title: 'Movimiento', video: true, items: [
        ['auto', 'Auto', ''], ['tripod', 'Fija', 'static tripod shot'], ['dolly', 'Dolly in', 'slow dolly in'], ['orbit', 'Órbita', 'orbit around the subject'],
        ['rise', 'Dron sube', 'rising aerial drone shot'], ['handheld', 'En mano', 'handheld camera'], ['pan', 'Paneo', 'smooth pan'], ['crane', 'Grúa', 'crane up'], ['track', 'Seguimiento', 'tracking shot following the subject']] }
];
const LAB2_STORE = 'lab2State';
let lab2Ref = '';

function lab2Icon(name) {
    return `<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${LAB2_SVG[name] || LAB2_SVG.auto}</svg>`;
}
function lab2FocalIcon(mm) {
    const fov = { 14: 104, 24: 84, 35: 63, 50: 47, 85: 28, 135: 18, 200: 12 }[mm] || 60;
    const a = fov / 2 * Math.PI / 180, L = 15, cx = 12, cy = 21;
    const x1 = cx - L * Math.sin(a), y1 = cy - L * Math.cos(a), x2 = cx + L * Math.sin(a), y2 = y1;
    return `<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M${cx} ${cy}L${x1.toFixed(1)} ${y1.toFixed(1)}M${cx} ${cy}L${x2.toFixed(1)} ${y2.toFixed(1)}"/><path d="M${x1.toFixed(1)} ${y1.toFixed(1)}Q${cx} ${(y1 - 3).toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" opacity=".6"/></svg>`;
}
function lab2IrisIcon(f) {
    const r = Math.max(1.2, 7.6 - Math.log2(parseFloat(f) / 1.2) * 1.75);
    const pts = [];
    for (let i = 0; i < 6; i++) { const t = Math.PI / 6 + i * Math.PI / 3; pts.push(`${(12 + r * Math.cos(t)).toFixed(1)},${(12 + r * Math.sin(t)).toFixed(1)}`); }
    return `<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><circle cx="12" cy="12" r="9.5"/><polygon points="${pts.join(' ')}" fill="currentColor" fill-opacity=".18"/></svg>`;
}

function lab2State() { try { return JSON.parse(localStorage.getItem(LAB2_STORE) || '{}'); } catch (e) { return {}; } }
function lab2Save(patch) { try { localStorage.setItem(LAB2_STORE, JSON.stringify(Object.assign(lab2State(), patch))); } catch (e) {} }

function lab2Values() {
    const out = {}, labels = [];
    document.querySelectorAll('#lab2-wheels .lab2-wheel').forEach(w => {
        if (w.style.display === 'none') return;
        const opt = w.querySelector('.lab2-opt.active');
        if (opt && opt.getAttribute('data-prompt')) {
            out[w.getAttribute('data-key')] = opt.getAttribute('data-prompt');
            labels.push(opt.getAttribute('data-label'));
        }
    });
    return { values: out, labels };
}
function lab2UpdateSummary() {
    const s = document.getElementById('lab2-summary');
    if (!s) return;
    const { labels } = lab2Values();
    s.textContent = labels.length ? labels.join(' · ') : 'Todo en automático';
}
function lab2Select(wheel, opt, smooth) {
    wheel.querySelectorAll('.lab2-opt').forEach(o => o.classList.toggle('active', o === opt));
    const slider = wheel.querySelector('.lab2-slider');
    if (slider && opt) {
        const top = opt.offsetTop - slider.clientHeight / 2 + opt.clientHeight / 2;
        try { slider.scrollTo({ top, behavior: smooth ? 'smooth' : 'auto' }); } catch (e) { slider.scrollTop = top; }
    }
    const st = lab2State(); st.wheels = st.wheels || {}; st.wheels[wheel.getAttribute('data-key')] = opt ? opt.getAttribute('data-v') : 'auto';
    lab2Save({ wheels: st.wheels });
    lab2UpdateSummary();
}

(function lab2Build() {
    const host = document.getElementById('lab2-wheels');
    if (!host) return;
    const saved = (lab2State().wheels) || {};
    LAB2_WHEELS.forEach(w => {
        const wheel = document.createElement('div');
        wheel.className = 'lab2-wheel';
        wheel.setAttribute('data-key', w.key);
        if (w.video) wheel.setAttribute('data-video', '1');
        const title = document.createElement('div');
        title.className = 'lab2-wheel-title';
        title.textContent = w.title;
        const slider = document.createElement('div');
        slider.className = 'lab2-slider';
        w.items.forEach(([v, label, prompt]) => {
            const o = document.createElement('div');
            o.className = 'lab2-opt';
            o.setAttribute('data-v', v);
            o.setAttribute('data-label', v === 'auto' ? '' : (w.focal ? label + ' mm' : label));
            o.setAttribute('data-prompt', prompt);
            let icon;
            if (v === 'auto') icon = lab2Icon('auto');
            else if (w.focal) icon = lab2FocalIcon(parseInt(v, 10));
            else if (w.aperture) icon = lab2IrisIcon(v);
            else icon = lab2Icon(v);
            o.innerHTML = `<div class="lab2-ico">${icon}</div><div class="lab2-lbl">${w.focal && v !== 'auto' ? label + '<small>mm</small>' : label}</div>`;
            o.addEventListener('click', () => lab2Select(wheel, o, true));
            slider.appendChild(o);
        });
        // Al desplazar, se elige la opción que queda en el centro
        let t = null;
        slider.addEventListener('scroll', () => {
            clearTimeout(t);
            t = setTimeout(() => {
                const mid = slider.scrollTop + slider.clientHeight / 2;
                let best = null, d = 1e9;
                slider.querySelectorAll('.lab2-opt').forEach(o => {
                    const c = o.offsetTop + o.clientHeight / 2, dd = Math.abs(c - mid);
                    if (dd < d) { d = dd; best = o; }
                });
                if (best && !best.classList.contains('active')) lab2Select(wheel, best, false);
            }, 120);
        });
        wheel.appendChild(title);
        wheel.appendChild(slider);
        host.appendChild(wheel);
        const pick = slider.querySelector(`.lab2-opt[data-v="${saved[w.key] || 'auto'}"]`) || slider.querySelector('.lab2-opt');
        pick.classList.add('active');
    });
    // Centrar la opción guardada cuando el panel se muestre
    const panel = document.getElementById('lab-panel');
    const recenter = () => document.querySelectorAll('#lab2-wheels .lab2-wheel').forEach(wh => {
        const a = wh.querySelector('.lab2-opt.active'), s = wh.querySelector('.lab2-slider');
        if (a && s) s.scrollTop = a.offsetTop - s.clientHeight / 2 + a.clientHeight / 2;
    });
    if (panel && window.MutationObserver) new MutationObserver(() => { if (panel.style.display !== 'none') { lab2SyncType(); requestAnimationFrame(recenter); } }).observe(panel, { attributes: true, attributeFilter: ['style'] });

    const st = lab2State();
    const enh = document.getElementById('lab2-enhance');
    if (st.enhance === false) enh.classList.remove('on');
    enh.addEventListener('click', () => { enh.classList.toggle('on'); lab2Save({ enhance: enh.classList.contains('on') }); });
    const vars = document.getElementById('lab2-var');
    if (st.variations) vars.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === String(st.variations)));
    vars.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; vars.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); lab2Save({ variations: parseInt(b.getAttribute('data-v'), 10) }); });
    document.getElementById('lab2-reset').addEventListener('click', () => {
        document.querySelectorAll('#lab2-wheels .lab2-wheel').forEach(wh => lab2Select(wh, wh.querySelector('.lab2-opt[data-v="auto"]'), true));
    });
    // Imagen de referencia
    const refBox = document.getElementById('lab2-ref');
    const setRef = (p) => {
        lab2Ref = p || '';
        refBox.style.display = lab2Ref ? '' : 'none';
        document.getElementById('lab2-ref-btn').classList.toggle('on', !!lab2Ref);
        if (lab2Ref) {
            document.getElementById('lab2-ref-img').src = require('url').pathToFileURL(lab2Ref).href;
            document.getElementById('lab2-ref-name').textContent = path.basename(lab2Ref);
        }
    };
    window.lab2SetReference = setRef;
    document.getElementById('lab2-ref-btn').addEventListener('click', () => {
        const input = document.createElement('input');
        input.type = 'file'; input.accept = '.png,.jpg,.jpeg,.webp';
        input.onchange = ev => {
            const f = ev.target.files[0]; if (!f) return;
            if (f.path) { setRef(f.path); return; }
            const r = new FileReader();
            r.onload = x => {
                try {
                    const dir = path.join(require('os').tmpdir(), 'pivot');
                    fs.mkdirSync(dir, { recursive: true });
                    const dest = path.join(dir, `ref_${Date.now()}${path.extname(f.name) || '.png'}`);
                    fs.writeFileSync(dest, Buffer.from(x.target.result));
                    setRef(dest);
                } catch (err) { addMessage('❌ No pude leer la imagen: ' + err.message, 'ai'); }
            };
            r.readAsArrayBuffer(f);
        };
        input.click();
    });
    document.getElementById('lab2-ref-x').addEventListener('click', () => setRef(''));
    const modes = document.getElementById('lab2-ref-modes');
    modes.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; modes.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); });
    const typeSel = document.getElementById('type-select');
    if (typeSel) typeSel.addEventListener('change', lab2SyncType);
    lab2SyncType();
    lab2UpdateSummary();
})();

function lab2SyncType() {
    const t = (document.getElementById('type-select') || {}).value || 'imagen';
    document.querySelectorAll('#lab2-wheels .lab2-wheel[data-video]').forEach(w => { w.style.display = t === 'video' ? '' : 'none'; });
    const v = document.getElementById('lab2-var');
    if (v) v.style.display = t === 'imagen' ? '' : 'none';
    lab2UpdateSummary();
}

// Arma la orden para Python (laboratorio activo o modo Recursos simple)
function buildLabPayload(text, type, ratioOrVoice, resOrStyle) {
    try {
        const opts = { type, prompt: text };
        if (type === 'audio') {
            opts.voice = ratioOrVoice; opts.voice_style = resOrStyle;
        } else {
            opts.ratio = ratioOrVoice; opts.resolution = resOrStyle;
            if (window.isLaboratorioActive) {
                opts.lab = lab2Values().values;
                opts.enhance = document.getElementById('lab2-enhance').classList.contains('on');
                const vb = document.querySelector('#lab2-var button.on');
                opts.variations = type === 'imagen' && vb ? parseInt(vb.getAttribute('data-v'), 10) : 1;
                if (lab2Ref) {
                    opts.reference = lab2Ref;
                    const m = document.querySelector('#lab2-ref-modes button.on');
                    opts.ref_mode = m ? m.getAttribute('data-v') : 'estilo';
                }
            } else {
                opts.lab = {}; opts.enhance = false; opts.variations = 1;
            }
        }
        return labWriteJob(opts);
    } catch (e) {
        console.error('buildLabPayload', e);
        return null;
    }
}
function labWriteJob(opts) {
    const dir = path.join(require('os').tmpdir(), 'pivot');
    fs.mkdirSync(dir, { recursive: true });
    const file = path.join(dir, `lab_${Date.now()}.json`);
    fs.writeFileSync(file, JSON.stringify(opts), 'utf8');
    return '/action laboratorio @file:' + file;
}

function renderLabResult(res) {
    if (!res || !Array.isArray(res.items)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card lab2-card');
    const head = kitEl('div', 'content-card-header');
    const many = res.items.length > 1;
    const kindLbl = { imagen: many ? '🖼️ ' + res.items.length + ' imágenes' : '🖼️ Imagen', video: '🎥 Video', audio: '🎙️ Voz' }[res.type] || 'Recurso';
    head.appendChild(kitEl('span', '', `${kindLbl}${res.title ? ' · ' + res.title : ''}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.ratio, res.model].filter(Boolean).join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const grid = kitEl('div', 'lab2-grid' + (res.items.length > 1 ? ' multi' : ''));
    res.items.forEach(it => {
        const cell = kitEl('div', 'lab2-cell');
        const src = require('url').pathToFileURL(String(it.path)).href;
        let media;
        if (it.type === 'video') { media = document.createElement('video'); media.controls = true; media.loop = true; }
        else if (it.type === 'audio') { media = document.createElement('audio'); media.controls = true; }
        else { media = document.createElement('img'); media.alt = res.title || ''; media.onclick = () => cell.classList.toggle('zoom'); }
        media.src = src;
        cell.appendChild(media);
        const bar = kitEl('div', 'lab2-cell-bar');
        const imp = kitEl('button', 'content-copy-btn', '⬇️ A Premiere');
        imp.title = 'Importar a la carpeta Recursos IA del proyecto';
        imp.onclick = () => { imp.textContent = '⏳'; csInterface.evalScript(`importResourceFile(${jsxLiteral(it.path)})`, () => { imp.textContent = '✅ Importado'; }); };
        bar.appendChild(imp);
        if (it.type === 'image') {
            const anim = kitEl('button', 'content-copy-btn', '🎞️ Animar');
            anim.title = 'Convertir esta imagen en video';
            anim.onclick = () => {
                if (pivotBusy) { addMessage('⏳ Espera a que termine la tarea actual.', 'ai'); return; }
                const o = Object.assign({}, res.opts || {}, { type: 'video', reference: it.path, ref_mode: 'animar', variations: 1,
                    ratio: ['16:9', '9:16'].includes(res.ratio) ? res.ratio : '16:9', resolution: '720p' });
                promptInput.value = labWriteJob(o);
                handleSend(`🎞️ Animar imagen: ${(res.opts && res.opts.prompt || '').slice(0, 80)}`);
            };
            bar.appendChild(anim);
        }
        const open = kitEl('button', 'content-copy-btn', '📂');
        open.title = 'Ver en la carpeta';
        open.onclick = () => { try { const cp = require('child_process'); const p = String(it.path).replace(/\//g, process.platform === 'win32' ? '\\' : '/').replace(/"/g, ''); if (process.platform === 'win32') cp.exec(`explorer /select,"${p}"`); else cp.spawn('open', ['-R', p]); } catch (e) {} };
        bar.appendChild(open);
        cell.appendChild(bar);
        grid.appendChild(cell);
    });
    body.appendChild(grid);
    if (res.final_prompt && res.type !== 'audio') {
        const det = kitEl('details', 'sx2-sec');
        const sum = kitEl('summary', '');
        sum.appendChild(kitEl('b', '', res.final_prompt !== res.user_prompt ? '🎬 Prompt del director de fotografía' : '📝 Prompt usado'));
        det.appendChild(sum);
        det.appendChild(kitEl('div', 'sx2-text', res.final_prompt));
        body.appendChild(det);
    }
    const foot = kitEl('div', 'kit-foot');
    const again = kitEl('button', 'content-copy-btn', '🔁 Repetir');
    again.title = 'Generar otra versión con los mismos ajustes';
    again.onclick = () => {
        if (pivotBusy) { addMessage('⏳ Espera a que termine la tarea actual.', 'ai'); return; }
        promptInput.value = labWriteJob(res.opts || {});
        handleSend(`🔁 Repetir: ${(res.opts && res.opts.prompt || '').slice(0, 80)}`);
    };
    const copy = kitEl('button', 'content-copy-btn', '📋 Copiar prompt');
    copy.onclick = () => kitCopy(res.final_prompt || res.user_prompt || '', copy);
    const edit = kitEl('button', 'content-copy-btn', '✏️ Editar idea');
    edit.onclick = () => { promptInput.value = res.user_prompt || ''; promptInput.focus(); };
    [again, copy, edit].forEach(b => foot.appendChild(b));
    body.appendChild(foot);
    card.appendChild(body);
    content.appendChild(card);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}
