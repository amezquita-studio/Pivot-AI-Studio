

// ========== MÁS IAs v1.1.0 (APIs compatibles con OpenAI) ==========
// La lista coincide con COMPAT de modules/llm.py. El modelo es opcional: si se deja vacío, Pivot usa el
// recomendado y, si deja de existir, elige otro de la lista del proveedor automáticamente.
const AI2_PROVIDERS = [
    { key: 'deepseek', label: 'DeepSeek', icon: '🐋', base: 'https://api.deepseek.com', model: 'deepseek-v4-pro', link: 'https://platform.deepseek.com/api_keys', note: 'Muy económico, excelente en razonamiento.' },
    { key: 'grok', label: 'Grok (xAI)', icon: '✖️', base: 'https://api.x.ai/v1', model: 'grok-4.7', link: 'https://console.x.ai', note: 'De xAI.' },
    { key: 'mistral', label: 'Mistral', icon: '🌬️', base: 'https://api.mistral.ai/v1', model: 'mistral-large-latest', link: 'https://console.mistral.ai/api-keys', note: 'Europeo, muy bueno en español.' },
    { key: 'groq', label: 'Groq', icon: '⚡', base: 'https://api.groq.com/openai/v1', model: 'openai/gpt-oss-120b', link: 'https://console.groq.com/keys', note: 'Respuestas ultrarrápidas; tiene plan gratis.' },
    { key: 'openrouter', label: 'OpenRouter', icon: '🔀', base: 'https://openrouter.ai/api/v1', model: 'openrouter/auto', link: 'https://openrouter.ai/keys', note: 'Una sola llave para cientos de modelos (Llama, Qwen, Claude, GPT...).' },
    { key: 'kimi', label: 'Kimi (Moonshot)', icon: '🌙', base: 'https://api.moonshot.ai/v1', model: '', link: 'https://platform.moonshot.ai', note: 'Contexto muy largo.' },
    { key: 'qwen', label: 'Qwen (Alibaba)', icon: '🧧', base: 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1', model: 'qwen-max', link: 'https://modelstudio.console.alibabacloud.com', note: 'Si tu cuenta usa otra dirección, cámbiala en URL.', showBase: true },
    { key: 'ollama', label: 'Ollama (en tu equipo)', icon: '🦙', base: 'http://localhost:11434/v1', model: '', link: 'https://ollama.com/download', note: 'Gratis y privado: los modelos corren en tu computador. Sin llave.', nokey: true, showBase: true },
    { key: 'custom', label: 'Otra IA (compatible con OpenAI)', icon: '🧩', base: '', model: '', link: '', note: 'Cualquier servicio con API compatible con OpenAI (Together, Fireworks, LM Studio...).', showBase: true, needModel: true }
];

function ai2ReadConfig() {
    try { return fs.existsSync(configFilePath) ? (JSON.parse(fs.readFileSync(configFilePath, 'utf8')) || {}) : {}; } catch (e) { return {}; }
}
function ai2Enabled(cfg, p) {
    if (p.nokey) return !!cfg[p.key + 'Enabled'];
    return !!String(cfg[p.key + 'API'] || '').trim() && !!(p.base || String(cfg[p.key + 'BaseURL'] || '').trim());
}

function ai2Render() {
    const list = document.getElementById('ai2-list');
    if (!list) return;
    const cfg = ai2ReadConfig();
    list.innerHTML = '';
    let on = 0;
    AI2_PROVIDERS.forEach(p => {
        const enabled = ai2Enabled(cfg, p);
        if (enabled) on++;
        const row = document.createElement('details');
        row.className = 'ai2-row' + (enabled ? ' on' : '');
        row.setAttribute('data-key', p.key);
        const sum = document.createElement('summary');
        sum.innerHTML = `<span class="ai2-dot"></span><span class="ai2-ico">${p.icon}</span><b></b><small></small>`;
        sum.querySelector('b').textContent = p.label;
        sum.querySelector('small').textContent = enabled ? 'activa' : '';
        row.appendChild(sum);
        const body = document.createElement('div');
        body.className = 'ai2-body';
        const note = document.createElement('div');
        note.className = 'ai2-note';
        note.textContent = p.note;
        if (p.link) {
            const a = document.createElement('a');
            a.href = p.link; a.textContent = p.nokey ? ' Descargar Ollama' : ' Obtener llave';
            note.appendChild(a);
        }
        body.appendChild(note);
        const field = (label, cls, type, val, ph) => {
            const l = document.createElement('label');
            l.className = 'ai2-field';
            l.innerHTML = `<span></span><input class="${cls}" type="${type}">`;
            l.querySelector('span').textContent = label;
            const i = l.querySelector('input');
            i.value = val || ''; i.placeholder = ph || '';
            body.appendChild(l);
            return i;
        };
        if (p.nokey) {
            const l = document.createElement('label');
            l.className = 'ai2-check';
            l.innerHTML = '<input type="checkbox" class="ai2-enabled"> <span>Usar Ollama de este equipo</span>';
            l.querySelector('input').checked = !!cfg[p.key + 'Enabled'];
            body.appendChild(l);
        } else {
            field('Llave (API Key)', 'ai2-api', 'password', cfg[p.key + 'API'], 'Pega aquí tu llave');
        }
        if (p.showBase) field('URL de la API', 'ai2-base', 'text', cfg[p.key + 'BaseURL'], p.base || 'https://.../v1');
        const mi = field(p.needModel ? 'Modelo (obligatorio)' : 'Modelo (opcional)', 'ai2-model', 'text', cfg[p.key + 'Model'],
            p.model ? `Automático (${p.model})` : 'Automático: el primero disponible');
        const dl = document.createElement('datalist');
        dl.id = 'ai2-dl-' + p.key;
        mi.setAttribute('list', dl.id);
        body.appendChild(dl);
        const bar = document.createElement('div');
        bar.className = 'ai2-bar';
        const test = document.createElement('button');
        test.type = 'button'; test.className = 'content-copy-btn'; test.textContent = '🔌 Probar conexión';
        const res = document.createElement('span');
        res.className = 'ai2-res';
        test.onclick = () => ai2Test(p, row, res, dl);
        bar.appendChild(test); bar.appendChild(res);
        body.appendChild(bar);
        row.appendChild(body);
        list.appendChild(row);
    });
    const c = document.getElementById('ai2-count');
    if (c) c.textContent = on ? `${on} activa${on === 1 ? '' : 's'}` : 'DeepSeek, Grok, Mistral, Groq, OpenRouter, Kimi, Qwen, Ollama y otras';
}

function ai2Test(p, row, res, dl) {
    const key = p.nokey ? '' : (row.querySelector('.ai2-api') || {}).value || '';
    const baseIn = row.querySelector('.ai2-base');
    const base = ((baseIn && baseIn.value.trim()) || p.base || '').replace(/\/+$/, '');
    if (!base) { res.textContent = '⚠️ Falta la URL'; return; }
    if (!p.nokey && !key.trim()) { res.textContent = '⚠️ Falta la llave'; return; }
    res.textContent = '⏳ Probando...';
    try {
        const u = new URL(base + '/models');
        const mod = u.protocol === 'http:' ? require('http') : require('https');
        const req = mod.request(u, { method: 'GET', headers: Object.assign({ 'User-Agent': 'PivotAIStudio' }, key ? { Authorization: 'Bearer ' + key.trim() } : {}), timeout: 15000 }, r => {
            let data = '';
            r.on('data', d => { data += d; });
            r.on('end', () => {
                if (r.statusCode === 401 || r.statusCode === 403) { res.textContent = '❌ La llave no es válida'; return; }
                if (r.statusCode >= 400) { res.textContent = `❌ Respondió ${r.statusCode}`; return; }
                let ids = [];
                try { const j = JSON.parse(data); ids = (j.data || j.models || []).map(x => typeof x === 'string' ? x : (x.id || x.name || x.model)).filter(Boolean); } catch (e) {}
                dl.innerHTML = '';
                ids.slice(0, 300).forEach(id => { const o = document.createElement('option'); o.value = id; dl.appendChild(o); });
                res.textContent = ids.length ? `✅ Conectado · ${ids.length} modelos (elige uno en Modelo o déjalo en automático)` : '✅ Conectado';
            });
        });
        req.on('timeout', () => req.destroy(new Error('tiempo agotado')));
        req.on('error', e => { res.textContent = '❌ ' + (p.nokey ? 'Ollama no responde. ¿Está abierto?' : 'Sin conexión: ' + e.message); });
        req.end();
    } catch (e) { res.textContent = '❌ ' + e.message; }
}

function ai2Save() {
    const cfg = ai2ReadConfig();
    document.querySelectorAll('#ai2-list .ai2-row').forEach(row => {
        const k = row.getAttribute('data-key');
        const val = cls => { const i = row.querySelector('.' + cls); return i ? i.value.trim() : null; };
        const api = val('ai2-api'), base = val('ai2-base'), model = val('ai2-model');
        const en = row.querySelector('.ai2-enabled');
        if (api !== null) cfg[k + 'API'] = api;
        if (base !== null) cfg[k + 'BaseURL'] = base;
        if (model !== null) cfg[k + 'Model'] = model;
        if (en) cfg[k + 'Enabled'] = en.checked;
    });
    try { fs.writeFileSync(configFilePath, JSON.stringify(cfg, null, 2), 'utf8'); } catch (e) { console.error('ai2Save', e); }
    ai2Render();
    updateModelDropdown();
}

// El selector de IA ahora incluye las IAs configuradas y recuerda la última elegida
updateModelDropdown = function () {
    const select = document.getElementById('model-select');
    if (!select) return;
    const cfg = ai2ReadConfig();
    const opts = [];
    if (localStorage.getItem('geminiAPI')) opts.push(['gemini', 'Gemini']);
    if (localStorage.getItem('claudeAPI')) opts.push(['claude', 'Claude']);
    if (localStorage.getItem('openaiAPI')) opts.push(['openai', 'ChatGPT']);
    AI2_PROVIDERS.forEach(p => { if (ai2Enabled(cfg, p)) opts.push([p.key, p.label.replace(' (compatible con OpenAI)', '')]); });
    select.innerHTML = '';
    if (!opts.length) opts.push(['gemini', 'Gemini (Falta API Key)']);
    opts.forEach(([v, t]) => { const o = document.createElement('option'); o.value = v; o.textContent = t; select.appendChild(o); });
    let last = '';
    try { last = localStorage.getItem('pivotModel') || ''; } catch (e) {}
    if (last && opts.some(o => o[0] === last)) select.value = last;
};
(function ai2Init() {
    ai2Render();
    updateModelDropdown();
    const sel = document.getElementById('model-select');
    if (sel) sel.addEventListener('change', () => { try { localStorage.setItem('pivotModel', sel.value); } catch (e) {} });
    const btn = document.getElementById('save-apis-btn');
    if (btn) btn.addEventListener('click', ai2Save);
})();
