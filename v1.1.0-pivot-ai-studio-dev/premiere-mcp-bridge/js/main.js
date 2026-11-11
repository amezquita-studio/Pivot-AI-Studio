// Este script se ejecuta en el navegador (Chromium/Node.js) embebido en Premiere
const express = require('express');

const app = express();

const csInterface = new CSInterface();
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const https = require('https');

// ========== SEGURIDAD DEL BRIDGE LOCAL (v1.1.0) ==========
// - Puerto configurable con premiere-mcp-bridge/bridge.config.json -> { "port": 3201 }
// - Token compartido en ~/.pivot/bridge_token, exigido en la cabecera X-Pivot-Token
// - Se rechaza cualquier petición que venga de un navegador (cabecera Origin) o con Host extraño
const crypto = require('crypto');
const os = require('os');

function getBridgeSettings() {
    let port = 3200;
    try {
        const extDir = fs.realpathSync(csInterface.getSystemPath(SystemPath.EXTENSION));
        const cfgPath = path.join(extDir, 'bridge.config.json');
        if (fs.existsSync(cfgPath)) {
            const c = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
            if (c && Number.isInteger(c.port) && c.port > 1024 && c.port < 65535) port = c.port;
        }
    } catch (e) {
        console.warn('[Pivot] bridge.config.json inválido, se usa el puerto 3200:', e.message);
    }

    let token = '';
    const dir = path.join(os.homedir(), '.pivot');
    const tokenPath = path.join(dir, 'bridge_token');
    try {
        if (fs.existsSync(tokenPath)) token = fs.readFileSync(tokenPath, 'utf8').trim();
        if (!/^[a-f0-9]{64}$/.test(token)) {
            token = crypto.randomBytes(32).toString('hex');
            fs.mkdirSync(dir, { recursive: true });
            fs.writeFileSync(tokenPath, token, { encoding: 'utf8', mode: 0o600 });
        }
    } catch (e) {
        token = token || crypto.randomBytes(32).toString('hex');
        console.error('[Pivot] No se pudo guardar el token del bridge:', e.message);
    }
    return { port, token };
}

const BRIDGE = getBridgeSettings();
const PORT = BRIDGE.port;
// Todos los procesos Python que lanza el panel heredan estas variables
process.env.PIVOT_BRIDGE_PORT = String(PORT);
process.env.PIVOT_BRIDGE_TOKEN = BRIDGE.token;

function bridgeTokenMatches(given) {
    if (typeof given !== 'string') return false;
    const a = Buffer.from(given, 'utf8'), b = Buffer.from(BRIDGE.token, 'utf8');
    if (a.length !== b.length) return false;
    return crypto.timingSafeEqual(a, b);
}

app.use((req, res, next) => {
    if (req.headers.origin) {
        return res.status(403).json({ error: 'Origen no permitido' });
    }
    const host = String(req.headers.host || '').split(':')[0];
    if (host !== '127.0.0.1' && host !== 'localhost') {
        return res.status(403).json({ error: 'Host no permitido' });
    }
    if (req.path !== '/ping' && !bridgeTokenMatches(req.headers['x-pivot-token'])) {
        return res.status(401).json({ error: 'Token del bridge inválido' });
    }
    next();
});
app.use(express.json({ limit: '50mb' }));

// ========== DETECT PYTHON EXECUTABLE PATH ==========
// v1.1.0: elegir el Python que TIENE las librerías de Pivot. El administrador de Python de Windows puede
// instalar una versión nueva (p. ej. 3.15) como "python" por defecto, vacía, y Pivot dejaba de funcionar.
const PIVOT_PY_LIBS = [['dotenv'], ['numpy'], ['google', 'genai'], ['requests']];
function pivotPyHasLibs(exe) {
    try {
        if (!exe || !fs.existsSync(exe)) return false;
        const dir = path.dirname(exe);
        const sps = [path.join(dir, 'Lib', 'site-packages'), path.join(dir, '..', 'lib', 'site-packages')];
        const m = /pythoncore-(\d+)\.(\d+)/i.exec(dir) || /Python(\d)(\d+)$/i.exec(dir);
        if (m && process.env.APPDATA) sps.push(path.join(process.env.APPDATA, 'Python', 'Python' + m[1] + m[2], 'site-packages'));
        return PIVOT_PY_LIBS.every(parts => sps.some(sp => fs.existsSync(path.join(sp, ...parts))));
    } catch (e) { return false; }
}
function pivotPythonCandidates() {
    const out = [];
    const add = p => { if (p && !out.includes(p) && fs.existsSync(p)) out.push(p); };
    const ver = name => { const m = /(\d+)\.?(\d+)/.exec(name); return m ? parseInt(m[1], 10) * 1000 + parseInt(m[2], 10) : 0; };
    const scan = (root, re) => {
        try {
            fs.readdirSync(root).filter(d => re.test(d)).sort((a, b) => ver(b) - ver(a))
                .forEach(d => add(path.join(root, d, 'python.exe')));
        } catch (e) {}
    };
    add(localStorage.getItem('customPythonPath'));
    if (process.platform === 'win32') {
        const local = process.env.LOCALAPPDATA || path.join(process.env.USERPROFILE || '', 'AppData', 'Local');
        scan(path.join(local, 'Python'), /^pythoncore-\d+\.\d+/i);          // administrador de Python (py install)
        scan(path.join(local, 'Programs', 'Python'), /^Python3\d+/i);        // instalador clásico de python.org
        scan(process.env.ProgramFiles || 'C:\\Program Files', /^Python3\d+/i);
        scan('C:\\', /^Python3\d+/i);
    }
    return out;
}
function pivotFindPythonWithLibs() {
    if (process.platform !== 'win32') return null;
    const cands = pivotPythonCandidates();
    const good = cands.find(pivotPyHasLibs);
    if (good) {
        if (localStorage.getItem('customPythonPath') !== good) localStorage.setItem('customPythonPath', good);
        return good;
    }
    // Sin archivos reconocibles: se pregunta al "python" del sistema
    try {
        const r = require('child_process').execFileSync('python', ['-c', 'import dotenv, numpy, google.genai, requests; print("OK")'],
            { timeout: 20000, windowsHide: true, stdio: 'pipe' }).toString();
        if (/OK/.test(r)) return 'python';
    } catch (e) {}
    return null;
}

function getPythonPath() {
    // v1.1.0: Python propio que trae el instalador (carpeta "python" junto al plugin): no depende del Python del equipo
    try {
        const own = path.join(fs.realpathSync(csInterface.getSystemPath(SystemPath.EXTENSION)), '..', 'python', 'python.exe');
        if (process.platform === 'win32' && fs.existsSync(own)) return own;
    } catch (e) {}
    try { const best = pivotFindPythonWithLibs(); if (best) return best; } catch (e) {}
    let customPath = localStorage.getItem('customPythonPath');
    if (customPath && customPath !== 'python' && fs.existsSync(customPath)) {
        return customPath;
    }

    try {
        const versionOutput = require('child_process').execSync('python --version', { stdio: 'pipe' }).toString();
        // El output correcto de python --version es del tipo "Python 3.x.y"
        // Evitamos emparejar mensajes de error que contengan la palabra "python"
        if (versionOutput && /^python\s+\d+/i.test(versionOutput.trim())) {
            return 'python';
        }
    } catch (e) {
        // Ignorar y seguir buscando
    }

    if (process.platform === 'win32') {
        const userProfile = process.env.USERPROFILE || 'C:\\Users\\' + (process.env.USERNAME || 'default');
        const possibleDirs = [
            path.join(userProfile, 'AppData', 'Local', 'Python'),
            path.join(userProfile, 'AppData', 'Local', 'Programs', 'Python'),
            'C:\\Program Files\\Python',
            'C:\\Program Files (x86)\\Python',
            'C:\\Python'
        ];

        for (const dir of possibleDirs) {
            if (fs.existsSync(dir)) {
                try {
                    const subdirs = fs.readdirSync(dir);
                    for (const subdir of subdirs) {
                        const fullSubdir = path.join(dir, subdir);
                        if (fs.statSync(fullSubdir).isDirectory()) {
                            const pyExe = path.join(fullSubdir, 'python.exe');
                            if (fs.existsSync(pyExe)) {
                                const stats = fs.statSync(pyExe);
                                if (stats.size > 10240) {
                                    localStorage.setItem('customPythonPath', pyExe);
                                    return pyExe;
                                }
                            }
                        }
                    }
                } catch(e) {}
                
                const pyExe = path.join(dir, 'python.exe');
                if (fs.existsSync(pyExe)) {
                    localStorage.setItem('customPythonPath', pyExe);
                    return pyExe;
                }
            }
        }
    } else {
        const possibleMacPaths = [
            '/usr/local/bin/python3',
            '/usr/bin/python3',
            '/opt/homebrew/bin/python3',
            '/Library/Frameworks/Python.framework/Versions/Current/bin/python3'
        ];
        for (const p of possibleMacPaths) {
            if (fs.existsSync(p)) {
                localStorage.setItem('customPythonPath', p);
                return p;
            }
        }
    }

    return 'python';
}

const PYTHON_CMD = getPythonPath();
console.log('Utilizando ejecutable de Python:', PYTHON_CMD);

// Helper para hacer peticiones HTTP evadiendo CORS de Chromium (usando Node.js nativo)
// DNS-over-HTTPS resolver using browser fetch (bypasses Node DNS blocks in CEP)
async function resolveDnsOverHttps(hostname) {
    try {
        const response = await window.fetch(`https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(hostname)}&type=A`, {
            headers: { 'accept': 'application/dns-json' }
        });
        const data = await response.json();
        if (data && data.Answer && data.Answer.length > 0) {
            const aRecord = data.Answer.find(ans => ans.type === 1);
            if (aRecord) return aRecord.data;
        }
    } catch (e) {
        console.warn('Cloudflare DoH failed:', e);
    }
    
    try {
        const response = await window.fetch(`https://dns.google/resolve?name=${encodeURIComponent(hostname)}&type=A`);
        const data = await response.json();
        if (data && data.Answer && data.Answer.length > 0) {
            const aRecord = data.Answer.find(ans => ans.type === 1);
            if (aRecord) return aRecord.data;
        }
    } catch (e) {
        console.warn('Google DoH failed:', e);
    }
    
    return null;
}

// Configurar servidores DNS públicos para Node (extra safety layer)
try {
    const dns = require('dns');
    dns.setServers(['8.8.8.8', '1.1.1.1']);
} catch(dnsErr) {
    console.warn('No se pudieron forzar los DNS en Node:', dnsErr);
}

// Helper para hacer peticiones HTTP evadiendo CORS de Chromium (usando Node.js nativo con fallback de DNS-over-HTTPS)
function nodeFetch(urlString, options = {}) {
    return new Promise(async (resolve, reject) => {
        const urlObj = new URL(urlString);
        const hostname = urlObj.hostname;
        const method = options.method || 'GET';
        const headers = { ...(options.headers || {}) };
        
        let postData = null;
        if (options.body) {
            postData = typeof options.body === 'object' ? JSON.stringify(options.body) : options.body;
            headers['Content-Length'] = Buffer.byteLength(postData);
            if (!headers['Content-Type']) {
                headers['Content-Type'] = 'application/json';
            }
        }

        const performRequest = (hostIp = null) => {
            return new Promise((resolveReq, rejectReq) => {
                const reqOptions = {
                    hostname: hostIp || hostname,
                    port: urlObj.port || 443,
                    path: urlObj.pathname + urlObj.search,
                    method: method,
                    headers: { ...headers },
                    // v1.1.0: el certificado SIEMPRE se verifica; al conectar por IP se valida contra el nombre real
                    rejectUnauthorized: true,
                    servername: hostname,
                    timeout: 20000
                };

                if (hostIp) {
                    reqOptions.headers['Host'] = hostname;
                }

                const req = https.request(reqOptions, (res) => {
                    let data = '';
                    res.on('data', chunk => data += chunk);
                    res.on('end', () => {
                        try {
                            const parsed = JSON.parse(data);
                            resolveReq({ statusCode: res.statusCode, body: parsed });
                        } catch (e) {
                            resolveReq({ statusCode: res.statusCode, rawBody: data });
                        }
                    });
                });

                req.on('error', (err) => rejectReq(err));
                req.on('timeout', () => req.destroy(new Error('Tiempo de espera agotado')));

                if (postData) {
                    req.write(postData);
                }
                req.end();
            });
        };

        const getCleanErrorMessage = (res) => {
            if (res && res.body) {
                if (typeof res.body === 'string') return res.body;
                if (res.body.message) return res.body.message;
                if (res.body.error) {
                    if (typeof res.body.error === 'string') return res.body.error;
                    if (typeof res.body.error === 'object' && res.body.error.message) return res.body.error.message;
                }
            }
            return `HTTP ${res.statusCode}`;
        };

        // 1. Intentar con DNS normal
        try {
            const res = await performRequest();
            if (res.statusCode >= 200 && res.statusCode < 300) {
                resolve(res.body || res.rawBody);
            } else {
                reject(new Error(getCleanErrorMessage(res)));
            }
        } catch (err) {
            // 2. Si falla por DNS (ENOTFOUND), intentar con DNS-over-HTTPS
            if (err.code === 'ENOTFOUND' || err.message.includes('ENOTFOUND')) {
                console.warn(`DNS local falló para ${hostname}. Intentando DNS-over-HTTPS...`);
                const ip = await resolveDnsOverHttps(hostname);
                if (ip) {
                    console.info(`DoH resolvió ${hostname} -> ${ip}. Reintentando petición por IP directa...`);
                    try {
                        const res = await performRequest(ip);
                        if (res.statusCode >= 200 && res.statusCode < 300) {
                            resolve(res.body || res.rawBody);
                        } else {
                            reject(new Error(getCleanErrorMessage(res)));
                        }
                        return;
                    } catch (retryErr) {
                        console.error('Reintento por IP falló:', retryErr);
                    }
                }
            }
            reject(new Error(`Error de conexión: ${err.message}`));
        }
    });
}

app.post('/execute', (req, res) => {
    const script = req.body.script;

    if (!script) {
        return res.status(400).json({ error: "No se proporcionó ningún script" });
    }

    // Ejecutamos el string de ExtendScript dentro de Premiere
    csInterface.evalScript(script, (result) => {
        // En ExtendScript, devolver un string nos llega aquí a result.
        // Si result es 'EvalScript error.', hubo un error de parseo en JSX.
        if (result === 'EvalScript error.') {
            res.status(500).json({ error: "Error de ejecución en JSX", result });
        } else {
            res.json({ success: true, result: result });
        }
    });
});

// Ping para comprobar conexión
const PIVOT_INSTANCE = crypto.randomBytes(8).toString('hex');
app.get('/ping', (req, res) => {
    res.json({ status: "ok", app: "pivot", instance: PIVOT_INSTANCE });
});

// v1.1.0: una copia anterior de este mismo panel (mismo token) libera el puerto cuando la nueva lo pide.
// Pasa al recargar o reabrir el panel: el servidor viejo podía quedarse con el puerto sin poder hablar con Premiere.
app.post('/pivot-shutdown', (req, res) => {
    res.json({ ok: true });
    setTimeout(() => {
        try { if (pivotServer) pivotServer.close(); } catch (e) {}
        isServerRunning = false;
    }, 50);
});

let isServerRunning = false;
let PIVOT_ACTIVE_PORT = PORT;
let pivotServer = null;
let pivotBridgeState = 'starting';   // starting | ok | moved | fail

function pivotSetPort(p) {
    PIVOT_ACTIVE_PORT = p;
    process.env.PIVOT_BRIDGE_PORT = String(p);   // los procesos Python que se lancen después usan este puerto
}

function pivotHttp(port, method, pth, timeout) {
    return new Promise(resolve => {
        try {
            const req = require('http').request({ host: '127.0.0.1', port, path: pth, method, timeout,
                headers: { 'Content-Type': 'application/json', 'X-Pivot-Token': BRIDGE.token } }, res => { res.resume(); resolve(res.statusCode); });
            req.on('error', () => resolve(0));
            req.on('timeout', () => { req.destroy(); resolve(0); });
            req.end('{}');
        } catch (e) { resolve(0); }
    });
}

function pivotListen(port) {
    return new Promise(resolve => {
        let settled = false, s;
        const fin = v => { if (!settled) { settled = true; resolve(v); } };
        try { s = app.listen(port, '127.0.0.1', () => fin(s)); } catch (e) { fin(e); return; }
        if (s && s.on) s.on('error', e => fin(e));
    });
}

async function pivotStartBridge() {
    const done = (srv, port, state) => {
        pivotServer = srv;
        pivotSetPort(port);
        isServerRunning = true;
        pivotBridgeState = state;
        srv.on('error', e => console.error('[Pivot] Servidor:', e));
        console.log(`Servidor HTTP activo en http://127.0.0.1:${port}`);
        updateStatusIndicator();
    };
    let r = await pivotListen(PORT);
    if (!(r instanceof Error)) return done(r, PORT, 'ok');
    if (r.code !== 'EADDRINUSE') {
        console.error('Error al iniciar el servidor:', r);
        pivotBridgeState = 'fail';
        updateStatusIndicator();
        return;
    }
    // 1) ¿Es una copia anterior de este panel? Se le pide que libere el puerto
    if (await pivotHttp(PORT, 'POST', '/pivot-shutdown', 1500) === 200) {
        await new Promise(res => setTimeout(res, 700));
        r = await pivotListen(PORT);
        if (!(r instanceof Error)) return done(r, PORT, 'ok');
    }
    // 2) Si no, se usa otro puerto libre (nunca el 3200 de Pivot normal)
    for (let p = PORT + 1; p <= PORT + 20; p++) {
        if (p === 3200) continue;
        r = await pivotListen(p);
        if (!(r instanceof Error)) {
            console.warn(`[Pivot] El puerto ${PORT} estaba ocupado; uso el ${p}.`);
            return done(r, p, 'moved');
        }
    }
    pivotBridgeState = 'fail';
    updateStatusIndicator();
}
pivotStartBridge();

// Al recargar o cerrar el panel se libera el puerto
window.addEventListener('beforeunload', () => { try { if (pivotServer) pivotServer.close(); } catch (e) {} });



function updateStatusIndicator() {
    const statusDot = document.getElementById('connection-status');
    if (!statusDot) return;
    
    // Default base state: red
    statusDot.classList.remove('active', 'warning');
    
    const hasAI = localStorage.getItem('geminiAPI') || 
                  localStorage.getItem('openaiAPI') || 
                  localStorage.getItem('claudeAPI');
                  
    if (isServerRunning && hasAI) {
        statusDot.classList.add('active'); // Verde
        statusDot.title = "Estado: Listo y conectado";
    } else if (isServerRunning && !hasAI) {
        statusDot.classList.add('warning'); // Amarillo
        statusDot.title = "No se detecta API de IA";
    } else if (!isServerRunning && hasAI) {
        statusDot.classList.add('warning'); // Amarillo
        statusDot.title = "No se pudo arrancar el servidor";
    } else {
        // Rojo
        statusDot.title = "Servidor inactivo y sin API";
    }
}

// UI Logic
const chatContainer = document.getElementById('chat-container');
const promptInput = document.getElementById('prompt-input');
const sendBtn = document.getElementById('send-btn');
const modal = document.getElementById('api-modal');
const openSearchBtn = document.getElementById('open-search-btn');
const closeModalBtn = document.getElementById('close-modal-btn');
const saveApisBtn = document.getElementById('save-apis-btn');

const greetingBox = document.getElementById('greeting-box');
const userNameDisplay = document.getElementById('user-name-display');

// ========== CONFIGURATION MANAGEMENT ==========
const extPathRoot = csInterface.getSystemPath(SystemPath.EXTENSION);
const realExtPathRoot = fs.realpathSync(extPathRoot);
const configFilePath = path.join(realExtPathRoot, '..', 'config.json');

function loadConfig() {
    try {
        if (fs.existsSync(configFilePath)) {
            const data = fs.readFileSync(configFilePath, 'utf8');
            const config = JSON.parse(data);
            for (let key in config) {
                if (config[key] !== undefined && config[key] !== null) {
                    localStorage.setItem(key, config[key]);
                }
            }
        }
    } catch (e) {
        console.error('Error cargando config.json:', e);
    }
}

function saveConfig() {
    // v1.1.0: se conservan las claves extra de config.json (modelos, transcribeMode, etc.)
    let existing = {};
    try { if (fs.existsSync(configFilePath)) existing = JSON.parse(fs.readFileSync(configFilePath, 'utf8')) || {}; } catch (e) { existing = {}; }
    const config = {
        ...existing,
        userName: localStorage.getItem('userName') || '',
        geminiAPI: localStorage.getItem('geminiAPI') || '',
        openaiAPI: localStorage.getItem('openaiAPI') || '',
        claudeAPI: localStorage.getItem('claudeAPI') || '',
        pexelsAPI: localStorage.getItem('pexelsAPI') || '',
        pixabayAPI: localStorage.getItem('pixabayAPI') || '',
        freepikAPI: localStorage.getItem('freepikAPI') || '',
        freesoundAPI: localStorage.getItem('freesoundAPI') || '',
        youtubeAPI: localStorage.getItem('youtubeAPI') || '',
        youtubeChannel: localStorage.getItem('youtubeChannel') || '',
        elevenlabsAPI: localStorage.getItem('elevenlabsAPI') || ''
    };
    try {
        fs.writeFileSync(configFilePath, JSON.stringify(config, null, 2), 'utf8');
        if (typeof updateStatusIndicator === 'function') {
            updateStatusIndicator();
        }
    } catch (e) {
        console.error('Error guardando config.json:', e);
    }
}

// Cargar configuración física primero
loadConfig();
updateStatusIndicator();

// Manejador global para abrir enlaces en el navegador por defecto
document.addEventListener('click', (e) => {
    const anchor = e.target.closest('a');
    if (anchor && anchor.href && (anchor.href.startsWith('http://') || anchor.href.startsWith('https://') || anchor.href.startsWith('file://'))) {
        // En CEP, los links con target="_blank" o href "http..." pueden abrir ventanas extrañas.
        // Interceptar y usar cep.util.openURLInDefaultBrowser asegurará que se abra en Chrome/Safari normal.
        if (anchor.href.startsWith('http://') || anchor.href.startsWith('https://')) {
            e.preventDefault();
            if (window.cep && window.cep.util && window.cep.util.openURLInDefaultBrowser) {
                window.cep.util.openURLInDefaultBrowser(anchor.href);
            } else {
                window.open(anchor.href, '_blank');
            }
        }
    }
});

// ========== LICENSE SYSTEM (FREEMIUS) ==========
const FREEMIUS_PRODUCT_ID = '32081'; // ID de producto de Freemius

// Premium actions that require license
const PREMIUM_ACTIONS = [
    '/action estrategia_ia',
    '/action crear_reel_ia',
    '/action crear_reel_v2',
    '/action kit_publicacion',
    '/action kit_regen',
    '/action estrategia_v2',
    '/action estructura_v2',
    '/action clips_ia',
    '/action multicam_ia',
    '/action zooms_auto',
    '/action zooms_v2',
    '/action multicam_v2',
    '/action laboratorio',
    '/action reels',
    '/action contenido',
    '/action estructura'
];

// Generate stable 32-character device UUID based on Registry MachineGuid (Windows) or ioreg UUID (Mac)
let deviceUuid = '';
let deviceTitle = 'Pivot AI Device';

try {
    const crypto = require('crypto');
    const { execSync } = require('child_process');
    const os = require('os');
    
    deviceTitle = os.hostname() || 'Pivot AI Device';
    
    function getDeviceId() {
        try {
            let machineGuid = '';
            if (process.platform === 'win32') {
                const output = execSync('REG QUERY HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Cryptography /v MachineGuid').toString();
                const match = /MachineGuid\s+REG_SZ\s+([a-fA-F0-9-]+)/.exec(output);
                if (match && match[1]) {
                    machineGuid = match[1];
                }
            } else if (process.platform === 'darwin') {
                const output = execSync("ioreg -rd1 -c IOPlatformExpertDevice | awk '/IOPlatformUUID/ { split($0, line, \"=\"); print line[2] }'").toString();
                machineGuid = output.replace(/"/g, "").trim();
            }
            
            if (machineGuid) {
                return crypto.createHash('md5').update(machineGuid).digest('hex'); // 32 chars
            }
        } catch (e) {
            // Ignorar y usar fallback
        }
        
        let fallbackUuid = localStorage.getItem('pivotDeviceIdFreemius');
        if (!fallbackUuid) {
            fallbackUuid = crypto.randomBytes(16).toString('hex');
            localStorage.setItem('pivotDeviceIdFreemius', fallbackUuid);
        }
        return fallbackUuid;
    }
    
    deviceUuid = getDeviceId();
} catch (nodeErr) {
    deviceUuid = localStorage.getItem('pivotDeviceIdFreemius');
    if (!deviceUuid) {
        deviceUuid = 'xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'.replace(/[x]/g, function() {
            return (Math.random() * 16 | 0).toString(16);
        });
        localStorage.setItem('pivotDeviceIdFreemius', deviceUuid);
    }
}

// ========== LICENSE FILE STORAGE (PERSISTENCE) ==========
const licenseFilePath = path.join(realExtPathRoot, '..', 'license.json');

function loadLicenseFromFile() {
    try {
        if (fs.existsSync(licenseFilePath)) {
            const data = fs.readFileSync(licenseFilePath, 'utf8');
            const lic = JSON.parse(data);
            if (lic && lic.licenseKey) {
                if (!localStorage.getItem('pivotLicenseKey')) localStorage.setItem('pivotLicenseKey', lic.licenseKey);
                if (!localStorage.getItem('pivotInstallId')) localStorage.setItem('pivotInstallId', lic.installId || '');
                if (!localStorage.getItem('pivotInstallApiToken')) localStorage.setItem('pivotInstallApiToken', lic.installApiToken || '');
                if (!localStorage.getItem('pivotLicensePlanName')) localStorage.setItem('pivotLicensePlanName', lic.planName || '');
                if (!localStorage.getItem('pivotLicenseLastValidated') && lic.lastValidated) localStorage.setItem('pivotLicenseLastValidated', String(lic.lastValidated));
            }
        }
    } catch (e) {
        console.error('Error cargando license.json:', e);
    }
}

function saveLicenseToFile() {
    try {
        const lic = {
            licenseKey: localStorage.getItem('pivotLicenseKey') || '',
            installId: localStorage.getItem('pivotInstallId') || '',
            installApiToken: localStorage.getItem('pivotInstallApiToken') || '',
            planName: localStorage.getItem('pivotLicensePlanName') || '',
            lastValidated: parseInt(localStorage.getItem('pivotLicenseLastValidated') || '0', 10) || 0
        };
        fs.writeFileSync(licenseFilePath, JSON.stringify(lic, null, 2), 'utf8');
    } catch (e) {
        console.error('Error guardando license.json:', e);
    }
}

// Cargar la licencia física en localStorage al arrancar
loadLicenseFromFile();

// License state
let licenseState = {
    isLicensed: false,
    licenseKey: localStorage.getItem('pivotLicenseKey') || '',
    installId: localStorage.getItem('pivotInstallId') || '',
    installApiToken: localStorage.getItem('pivotInstallApiToken') || '',
    planName: localStorage.getItem('pivotLicensePlanName') || '',
    status: 'unknown'
};

// Helper for HTTP JSON POST
function nodeJsonPost(urlString, jsonData) {
    return nodeFetch(urlString, {
        method: 'POST',
        body: jsonData
    });
}

// Check license status remotely (GET to Freemius)
async function checkLicenseRemote(licenseKey, installId) {
    try {
        const url = `https://api.freemius.com/v1/products/${FREEMIUS_PRODUCT_ID}/installs/${installId}/license.json?uid=${encodeURIComponent(deviceUuid)}&license_key=${encodeURIComponent(licenseKey)}`;
        const data = await nodeFetch(url);
        return data;
    } catch (e) {
        return { error: true, message: e.message };
    }
}

// Activate license remotely (POST to Freemius)
async function activateLicenseRemote(licenseKey) {
    try {
        const url = `https://api.freemius.com/v1/products/${FREEMIUS_PRODUCT_ID}/licenses/activate.json`;
        const payload = {
            uid: deviceUuid,
            license_key: licenseKey,
            title: deviceTitle
        };
        const data = await nodeJsonPost(url, payload);
        return data;
    } catch (e) {
        return { error: true, message: e.message };
    }
}

// Deactivate license remotely (POST to Freemius)
async function deactivateLicenseRemote(licenseKey, installId) {
    try {
        const url = `https://api.freemius.com/v1/products/${FREEMIUS_PRODUCT_ID}/licenses/deactivate.json?fields=id%2Cname%2Cslug`;
        const payload = {
            uid: deviceUuid,
            install_id: installId,
            license_key: licenseKey
        };
        const data = await nodeJsonPost(url, payload);
        return data;
    } catch (e) {
        return { error: true, message: e.message };
    }
}

// Show/Hide license popup
function showLicensePopup(message) {
    const licModal = document.getElementById('license-modal');
    if (message) {
        document.getElementById('license-message').textContent = message;
    }
    if (licModal) licModal.style.display = 'flex';
}

function hideLicensePopup() {
    const licModal = document.getElementById('license-modal');
    if (licModal) licModal.style.display = 'none';
}

// Update trial/license badge in popup
function updateLicenseBadge() {
    const badge = document.getElementById('license-trial-badge');
    if (!badge) return;

    if (licenseState.isLicensed && licenseState.status === 'grace') {
        badge.textContent = `⚠️ Sin verificar: ${licenseState.graceDaysLeft} día(s) de uso sin conexión`;
        badge.style.display = 'block';
        badge.style.color = '#f0ad4e';
        badge.style.backgroundColor = 'rgba(240, 173, 78, 0.1)';
        badge.style.borderColor = 'rgba(240, 173, 78, 0.3)';
    } else if (licenseState.isLicensed) {
        badge.textContent = '✅ Plan: ' + (licenseState.planName || 'Activo');
        badge.style.display = 'block';
        badge.style.color = '#4CAF50';
        badge.style.backgroundColor = 'rgba(76, 175, 80, 0.1)';
        badge.style.borderColor = 'rgba(76, 175, 80, 0.3)';
    } else if (!LICENSE_LOCK_ALL) {
        badge.textContent = '🆓 Versión gratis: Eliminar Silencios, Zooms y Galerías';
        badge.style.display = 'block';
        badge.style.color = '#c8b6ff';
        badge.style.backgroundColor = 'rgba(122, 62, 248, 0.12)';
        badge.style.borderColor = 'rgba(122, 62, 248, 0.35)';
    } else {
        badge.textContent = '🔒 Requiere Licencia';
        badge.style.display = 'block';
        badge.style.color = '#ff6b6b';
        badge.style.backgroundColor = 'rgba(255, 107, 107, 0.1)';
        badge.style.borderColor = 'rgba(255, 107, 107, 0.3)';
    }
}

// Apply license restrictions to UI (block/unblock premium tools)
function applyLicenseRestrictions(hasFullAccess) {
    document.querySelectorAll('.action-btn').forEach(btn => {
        const action = btn.getAttribute('data-action');
        if (LICENSE_LOCK_ALL || !PIVOT_FREE.buttons.includes(action)) {
            if (!hasFullAccess) {
                btn.classList.add('locked');
                btn.setAttribute('data-locked', 'true');
            } else {
                btn.classList.remove('locked');
                btn.removeAttribute('data-locked');
            }
        }
    });

    // YouTube widget lock
    const ytWidget = document.getElementById('yt-inline-stats');
    if (ytWidget) {
        ytWidget.setAttribute('data-license-locked', hasFullAccess ? 'false' : 'true');
    }

    // Laboratorio IA button lock
    const btnLab = document.getElementById('btn-laboratorio');
    if (btnLab) {
        if (!hasFullAccess) {
            btnLab.classList.add('locked');
            btnLab.setAttribute('data-locked', 'true');
        } else {
            btnLab.classList.remove('locked');
            btnLab.removeAttribute('data-locked');
        }
    }

    // mode-select (Recursos y Chat) dropdown lock
    const modeSelect = document.getElementById('mode-select');
    if (modeSelect) {
        if (!hasFullAccess) {
            modeSelect.value = 'chat';
            modeSelect.disabled = true;
            if (typeof updateDropdowns === 'function') {
                updateDropdowns();
            }
        } else {
            modeSelect.disabled = false;
        }
    }

    updateLicenseBadge();
}

// ========== LICENCIA v1.1.0: FALLA CERRADA CON PERIODO DE GRACIA ==========
// - Sin licencia válida el plugin queda bloqueado (LICENSE_LOCK_ALL = true).
//   Para volver al modelo "gratis + premium", poner LICENSE_LOCK_ALL = false.
// - Si no hay internet o Freemius no responde, se permite seguir usando el plugin
//   durante LICENSE_GRACE_DAYS días desde la última verificación correcta.
// - Solo una respuesta explícita de Freemius (cancelada / expirada) borra la licencia.
const LICENSE_GRACE_DAYS = 5; // días de uso Premium sin conexión; después pasa a la versión gratis hasta verificar
const LICENSE_LOCK_ALL = false; // v1.1.0 lanzamiento: versión gratis + premium (ver PIVOT_FREE más abajo)
const LICENSE_RECHECK_MS = 6 * 60 * 60 * 1000;

function getLicenseLastValidated() {
    const v = parseInt(localStorage.getItem('pivotLicenseLastValidated') || '0', 10);
    // Una fecha futura (reloj manipulado o archivo editado) no cuenta
    if (!v || isNaN(v) || v > Date.now() + 5 * 60 * 1000) return 0;
    return v;
}

function setLicenseLastValidated(ts) {
    localStorage.setItem('pivotLicenseLastValidated', String(ts));
    saveLicenseToFile();
}

function licenseGraceDaysLeft() {
    const last = getLicenseLastValidated();
    if (!last) return 0;
    return Math.max(0, LICENSE_GRACE_DAYS - (Date.now() - last) / 86400000);
}

function isNetworkFailure(message) {
    return /ENOTFOUND|ETIMEDOUT|ECONNREFUSED|ECONNRESET|EAI_AGAIN|ENETUNREACH|EHOSTUNREACH|socket hang up|getaddrinfo|Tiempo de espera/i.test(String(message || ''));
}

// 'valid' | 'invalid' | 'unknown'
function evaluateLicenseCheck(checkResult) {
    if (!checkResult || checkResult.error) return 'unknown';
    const isCancelled = checkResult.is_cancelled === true || checkResult.is_cancelled === 'true';
    let isExpired = false;
    if (checkResult.expiration) {
        const expDate = new Date(checkResult.expiration);
        if (!isNaN(expDate.getTime()) && expDate < new Date()) isExpired = true;
    }
    return (isCancelled || isExpired) ? 'invalid' : 'valid';
}

function clearSavedLicense() {
    localStorage.removeItem('pivotLicenseKey');
    localStorage.removeItem('pivotInstallId');
    localStorage.removeItem('pivotInstallApiToken');
    localStorage.removeItem('pivotLicensePlanName');
    localStorage.removeItem('pivotLicenseLastValidated');
    licenseState.licenseKey = '';
    licenseState.installId = '';
    licenseState.installApiToken = '';
    licenseState.planName = '';
    saveLicenseToFile();
}

// v1.1.0 lanzamiento: herramientas GRATIS (todo lo demás es Premium, incluido el chat con IA,
// los adjuntos, el dictado por voz, el modo Recursos, YouTube y el Laboratorio)
const PIVOT_FREE = {
    buttons: ['/action silencios_xml', '/action silencios', '/action zooms_auto'],
    commands: ['/action silencios_xml', '/action silencios', '/action zooms_v2', '/download stock:']
};

function isLicenseBlocked(commandText) {
    if (licenseState.isLicensed) return false;
    if (LICENSE_LOCK_ALL) return true;
    const t = String(commandText || '').trim();
    return !PIVOT_FREE.commands.some(a => t === a || t.indexOf(a + (a.endsWith(':') ? '' : ' ')) === 0);
}

// initial = true al arrancar (bloquea mientras verifica); false en las revisiones periódicas
async function initLicenseSystem(initial = true) {
    if (initial) applyLicenseRestrictions(false);

    const savedKey = licenseState.licenseKey;
    const savedInstallId = licenseState.installId;

    if (!savedKey || !savedInstallId) {
        licenseState.isLicensed = false;
        licenseState.status = 'none';
        applyLicenseRestrictions(false);
        // v1.1.0: sin licencia se usa la versión gratis (sin ventana al abrir)
        return;
    }

    // Licencias guardadas antes de v1.1.0 no tienen fecha: el periodo de gracia empieza hoy (una sola vez)
    if (!localStorage.getItem('pivotLicenseLastValidated') && !localStorage.getItem('pivotLicenseMigrated110')) {
        localStorage.setItem('pivotLicenseMigrated110', '1');
        setLicenseLastValidated(Date.now());
    }

    const checkResult = await checkLicenseRemote(savedKey, savedInstallId);
    let verdict = evaluateLicenseCheck(checkResult);

    // Error HTTP (no de red): se intenta revalidar activando de nuevo este mismo dispositivo
    if (verdict === 'unknown' && !isNetworkFailure(checkResult && checkResult.message)) {
        const act = await activateLicenseRemote(savedKey);
        if (act && !act.error && act.install_id) {
            licenseState.installId = act.install_id.toString();
            licenseState.installApiToken = act.install_api_token || licenseState.installApiToken;
            if (act.license_plan_name) licenseState.planName = act.license_plan_name;
            localStorage.setItem('pivotInstallId', licenseState.installId);
            localStorage.setItem('pivotInstallApiToken', licenseState.installApiToken);
            localStorage.setItem('pivotLicensePlanName', licenseState.planName);
            verdict = 'valid';
        } else {
            console.warn('[Pivot] Licencia: no se pudo verificar ni reactivar.', checkResult, act);
        }
    }

    if (verdict === 'valid') {
        licenseState.isLicensed = true;
        licenseState.status = 'verified';
        setLicenseLastValidated(Date.now());
        applyLicenseRestrictions(true);
        hideLicensePopup();
        return;
    }

    if (verdict === 'invalid') {
        licenseState.isLicensed = false;
        licenseState.status = 'invalid';
        // v1.1.0: la clave se conserva; al renovar, la siguiente verificación desbloquea solo
        licenseState.isLicensed = false;
        applyLicenseRestrictions(false);
        showLicensePopup('Tu licencia ha expirado o fue cancelada. Ingresa una nueva clave de licencia.');
        return;
    }

    // No se pudo verificar (sin internet o servidor caído)
    const daysLeft = licenseGraceDaysLeft();
    if (daysLeft > 0) {
        licenseState.isLicensed = true;
        licenseState.status = 'grace';
        licenseState.graceDaysLeft = Math.ceil(daysLeft);
        console.warn(`[Pivot] Licencia sin verificar. Periodo de gracia: ${licenseState.graceDaysLeft} día(s).`);
        applyLicenseRestrictions(true);
    } else {
        licenseState.isLicensed = false;
        licenseState.status = 'expired_grace';
        applyLicenseRestrictions(false);
        showLicensePopup(`No se pudo verificar tu licencia en los últimos ${LICENSE_GRACE_DAYS} días. Conéctate a internet y vuelve a abrir el panel, o ingresa tu clave de nuevo.`);
    }
}

setInterval(() => { initLicenseSystem(false).catch(e => console.error('[Pivot] Licencia:', e)); }, LICENSE_RECHECK_MS);


// License popup button handlers
const _licenseBtn = document.getElementById('verify-license-btn');
const _licenseInput = document.getElementById('license-input');
const _licenseError = document.getElementById('license-error');
const _closeLicenseBtn = document.getElementById('close-license-modal-btn');

if (_licenseBtn) {
    _licenseBtn.addEventListener('click', async () => {
        const key = _licenseInput.value.trim();
        if (!key) {
            _licenseError.textContent = 'Por favor ingresa una clave de licencia.';
            _licenseError.style.display = 'block';
            return;
        }

        _licenseBtn.disabled = true;
        _licenseBtn.textContent = 'Verificando...';
        _licenseError.style.display = 'none';

        // Intentar activar con la API de Freemius
        try {
            const result = await activateLicenseRemote(key);

            if (result && !result.error && result.install_id) {
                licenseState.isLicensed = true;
                licenseState.licenseKey = key;
                licenseState.installId = result.install_id.toString();
                licenseState.installApiToken = result.install_api_token || '';
                licenseState.planName = result.license_plan_name || 'Premium';
                
                localStorage.setItem('pivotLicenseKey', key);
                localStorage.setItem('pivotInstallId', licenseState.installId);
                localStorage.setItem('pivotInstallApiToken', licenseState.installApiToken);
                localStorage.setItem('pivotLicensePlanName', licenseState.planName);
                licenseState.status = 'verified';
                setLicenseLastValidated(Date.now());

                applyLicenseRestrictions(true);
                hideLicensePopup();
            } else {
                let errorMsg = 'Clave de licencia inválida. Verifica e intenta nuevamente.';
                if (result && result.message) {
                    errorMsg = result.message;
                } else if (result && result.error && result.error.message) {
                    errorMsg = result.error.message;
                }
                _licenseError.textContent = errorMsg;
                _licenseError.style.display = 'block';
            }
        } catch (activateErr) {
            _licenseError.textContent = 'Error de conexión con el servidor de licencias. Intenta de nuevo.';
            _licenseError.style.display = 'block';
        }

        _licenseBtn.disabled = false;
        _licenseBtn.textContent = 'Activar Licencia';
    });
}

if (_closeLicenseBtn) {
    _closeLicenseBtn.addEventListener('click', hideLicensePopup);
}

// Freemius Checkout purchase handler
const _purchaseBtn = document.getElementById('purchase');
if (_purchaseBtn) {
    _purchaseBtn.addEventListener('click', (e) => {
        e.preventDefault();
        const checkoutUrl = 'https://checkout.freemius.com/app/32081/plan/52618/';
        if (window.cep && window.cep.util && window.cep.util.openURLInDefaultBrowser) {
            window.cep.util.openURLInDefaultBrowser(checkoutUrl);
        } else {
            window.open(checkoutUrl, '_blank');
        }
    });
}

// Run license check on startup
initLicenseSystem();

// Estadísticas: se inicia al terminar de cargar main.js (PIVOT_ANALYTICS se declara más abajo)
setTimeout(() => {
    trackEvent('panel_open', {});
    const analyticsOptIn = document.getElementById('analytics-optin');
    if (analyticsOptIn) {
        analyticsOptIn.checked = analyticsEnabled();
        analyticsOptIn.addEventListener('change', () => {
            localStorage.setItem('pivotAnalytics', analyticsOptIn.checked ? 'on' : 'off');
        });
    }
}, 0);


// Load User Name
let userName = localStorage.getItem('userName');
if (!userName) {
    userName = prompt("¡Bienvenido a Pivot AI! ¿Cuál es tu nombre?") || "Editor";
    localStorage.setItem('userName', userName);
    saveConfig();
}
if (userNameDisplay) userNameDisplay.textContent = userName;

// Load APIs from localStorage (which is now synced with config.json)
document.getElementById('gemini-api').value = localStorage.getItem('geminiAPI') || '';
document.getElementById('openai-api').value = localStorage.getItem('openaiAPI') || '';
document.getElementById('claude-api').value = localStorage.getItem('claudeAPI') || '';
document.getElementById('pexels-api').value = localStorage.getItem('pexelsAPI') || '';
document.getElementById('freesound-api').value = localStorage.getItem('freesoundAPI') || '';
document.getElementById('pixabay-api').value = localStorage.getItem('pixabayAPI') || '';
document.getElementById('freepik-api').value = localStorage.getItem('freepikAPI') || '';
document.getElementById('youtube-api').value = localStorage.getItem('youtubeAPI') || '';
document.getElementById('youtube-channel').value = localStorage.getItem('youtubeChannel') || '';
document.getElementById('elevenlabs-api').value = localStorage.getItem('elevenlabsAPI') || '';

// Modal & Tabs Logic
const tabSearch = document.getElementById('tab-search');
const tabSettings = document.getElementById('tab-settings');
const contentSearch = document.getElementById('content-search');
const contentSettings = document.getElementById('content-settings');

tabSearch.addEventListener('click', () => {
    tabSearch.classList.add('active');
    tabSettings.classList.remove('active');
    contentSearch.classList.add('active');
    contentSettings.classList.remove('active');
});

tabSettings.addEventListener('click', () => {
    tabSettings.classList.add('active');
    tabSearch.classList.remove('active');
    contentSettings.classList.add('active');
    contentSearch.classList.remove('active');
});

openSearchBtn.addEventListener('click', () => modal.style.display = 'flex');
const closeModal = () => modal.style.display = 'none';
closeModalBtn.addEventListener('click', closeModal);

function updateModelDropdown() {
    const gemini = localStorage.getItem('geminiAPI');
    const openai = localStorage.getItem('openaiAPI');
    const claude = localStorage.getItem('claudeAPI');

    const select = document.getElementById('model-select');
    if (!select) return;

    select.innerHTML = ''; // Limpiar

    if (gemini) select.innerHTML += '<option value="gemini">Gemini</option>';
    if (openai) select.innerHTML += '<option value="openai">ChatGPT (GPT-4o)</option>';
    if (claude) select.innerHTML += '<option value="claude">Claude</option>';

    // Si no hay ninguna, poner Gemini como default indicando que falta
    if (!gemini && !openai && !claude) {
        select.innerHTML = '<option value="gemini">Gemini (Falta API Key)</option>';
    }
}

// Ejecutar al iniciar
updateModelDropdown();

saveApisBtn.addEventListener('click', () => {
    localStorage.setItem('geminiAPI', document.getElementById('gemini-api').value);
    localStorage.setItem('openaiAPI', document.getElementById('openai-api').value);
    localStorage.setItem('claudeAPI', document.getElementById('claude-api').value);
    localStorage.setItem('pexelsAPI', document.getElementById('pexels-api').value);
    localStorage.setItem('pixabayAPI', document.getElementById('pixabay-api').value);
    localStorage.setItem('freepikAPI', document.getElementById('freepik-api').value);
    localStorage.setItem('freesoundAPI', document.getElementById('freesound-api').value);
    localStorage.setItem('youtubeAPI', document.getElementById('youtube-api').value);
    localStorage.setItem('youtubeChannel', document.getElementById('youtube-channel').value);
    localStorage.setItem('elevenlabsAPI', document.getElementById('elevenlabs-api').value);

    // Guardar permanentemente en config.json
    saveConfig();

    // Actualizar el dropdown
    updateModelDropdown();

    // Cambiar visualmente al tab de búsqueda para mostrar éxito
    tabSearch.click();
    if (typeof sxRefresh === 'function') sxRefresh();

    // Intentar cargar estadísticas de YouTube con las nuevas credenciales
    loadYouTubeStats();
});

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
    if (show) {
        // que el panel nunca se salga por arriba de la ventana
        const avail = ytDashboardPopup.getBoundingClientRect().bottom - 12;
        ytDashboardPopup.style.maxHeight = Math.max(260, Math.min(avail, window.innerHeight * 0.85)) + 'px';
    }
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
    // v1.1.0: ahora vive en el menú de Estrategia IA (modo Retención con tu canal)
    if (typeof openStratModal === 'function') { openStratModal('retencion'); return; }
    promptInput.value = `/action youtube ${ytKey} ${ytChannel}`;
    handleSend('📊 Estrategia de YouTube para mi video');
});
dashIdeasBtn.addEventListener('click', () => {
    const ytKey = localStorage.getItem('youtubeAPI') || '';
    const ytChannel = localStorage.getItem('youtubeChannel') || '';
    if (!ytKey || !ytChannel) return;
    ytToggle(false);
    if (typeof openStratModal === 'function') { openStratModal('ideas'); return; }
    promptInput.value = `/action ideas_nicho ${ytKey} ${ytChannel}`;
    handleSend('💡 Ideas de nicho para mi canal');
});

loadYouTubeStats();



// ========== PERSONALIZAR PANEL v1.1.0 (botón +) ==========
// Muestra u oculta cada herramienta. La preferencia se guarda en este equipo.
(function () {
    const btn = document.getElementById('fx-toggle-btn');
    const pop = document.getElementById('fx-pop');
    if (!btn || !pop) return;
    const STORE = 'fxHidden';
    const TOOLBAR = [
        { key: 'tool:search', id: 'open-search-btn', label: '🔍 Buscador de recursos' },
        { key: 'tool:youtube', id: 'yt-inline-stats', label: '📺 Canal de YouTube' },
        { key: 'tool:image', id: 'upload-image-btn', label: '🖼️ Cargar imagen' },
        { key: 'tool:video', id: 'upload-video-btn', label: '🎞️ Cargar video' },
        { key: 'tool:file', id: 'upload-file-btn', label: '📎 Adjuntar archivo' },
        { key: 'tool:voice', id: 'voice-input-btn', label: '🎙️ Dictado por voz' }
    ];

    function actionItems() {
        const row = document.getElementById('actions-dashboard');
        if (!row) return [];
        return Array.from(row.querySelectorAll('button.suggestion-btn')).map(el => {
            const key = el.getAttribute('data-action') ? 'action:' + el.getAttribute('data-action') : 'id:' + el.id;
            const label = (el.textContent || '').replace(/\s+/g, ' ').trim();
            return { key, el, label };
        });
    }
    function toolbarItems() {
        return TOOLBAR.map(t => ({ key: t.key, el: document.getElementById(t.id), label: t.label })).filter(t => t.el);
    }
    function loadHidden() {
        try { return new Set(JSON.parse(localStorage.getItem(STORE) || '[]')); } catch (e) { return new Set(); }
    }
    function saveHidden(set) {
        try { localStorage.setItem(STORE, JSON.stringify(Array.from(set))); } catch (e) {}
    }

    function apply() {
        const hidden = loadHidden();
        actionItems().concat(toolbarItems()).forEach(it => it.el.classList.toggle('fx-hidden', hidden.has(it.key)));
        const all = actionItems();
        const visible = all.filter(it => !hidden.has(it.key)).length;
        const row = document.getElementById('actions-dashboard');
        let hint = document.getElementById('fx-empty-hint');
        if (row && !hint) {
            hint = document.createElement('div');
            hint.id = 'fx-empty-hint';
            hint.className = 'fx-empty-hint';
            hint.innerHTML = 'Ocultaste todas las herramientas. <button type="button">Mostrarlas</button>';
            hint.querySelector('button').addEventListener('click', e => { e.stopPropagation(); open(true); });
            row.parentNode.insertBefore(hint, row.nextSibling);
        }
        if (hint) hint.style.display = (all.length && !visible) ? 'block' : 'none';
        const total = all.length + toolbarItems().length;
        const shown = total - actionItems().concat(toolbarItems()).filter(it => hidden.has(it.key)).length;
        const count = document.getElementById('fx-count');
        if (count) count.textContent = `${shown} de ${total} visibles`;
    }

    function renderList(containerId, items) {
        const box = document.getElementById(containerId);
        const hidden = loadHidden();
        box.innerHTML = '';
        items.forEach(it => {
            const row = document.createElement('label');
            row.className = 'fx-item' + (hidden.has(it.key) ? ' off' : '');
            const input = document.createElement('input');
            input.type = 'checkbox';
            input.checked = !hidden.has(it.key);
            const sw = document.createElement('span');
            sw.className = 'fx-switch';
            sw.setAttribute('aria-hidden', 'true');
            const lbl = document.createElement('span');
            lbl.className = 'fx-label';
            lbl.textContent = it.label;
            input.addEventListener('change', () => {
                const h = loadHidden();
                if (input.checked) h.delete(it.key); else h.add(it.key);
                saveHidden(h);
                row.classList.toggle('off', !input.checked);
                apply();
                trackEvent('panel_customize', { item: it.key.slice(0, 40), visible: input.checked });
            });
            row.append(input, sw, lbl);
            box.appendChild(row);
        });
    }
    function render() {
        renderList('fx-list-actions', actionItems());
        renderList('fx-list-toolbar', toolbarItems());
        apply();
    }

    function open(show) {
        const willShow = show !== undefined ? show : pop.style.display !== 'flex';
        if (willShow) {
            render();
            if (typeof ytToggle === 'function') ytToggle(false);
            pop.style.display = 'flex';
            const avail = pop.getBoundingClientRect().bottom - 12;
            pop.style.maxHeight = Math.max(240, Math.min(avail, window.innerHeight * 0.85)) + 'px';
        } else {
            pop.style.display = 'none';
        }
        btn.classList.toggle('open', willShow);
        btn.setAttribute('aria-expanded', willShow ? 'true' : 'false');
    }

    btn.addEventListener('click', e => { e.stopPropagation(); open(); });
    document.getElementById('fx-close').addEventListener('click', () => open(false));
    document.addEventListener('click', e => { if (pop.style.display === 'flex' && !pop.contains(e.target) && !btn.contains(e.target)) open(false); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && pop.style.display === 'flex') open(false); });
    pop.querySelectorAll('[data-fx-all]').forEach(b => b.addEventListener('click', () => {
        const items = b.getAttribute('data-fx-all') === 'actions' ? actionItems() : toolbarItems();
        const h = loadHidden();
        items.forEach(it => h.delete(it.key));
        saveHidden(h);
        render();
    }));
    document.getElementById('fx-reset').addEventListener('click', () => { saveHidden(new Set()); render(); });

    apply();
    window.pivotApplyVisibility = apply;
})();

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
    // v1.1.0: las Galerías (buscador de recursos) son gratis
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
        const galeria = SX_PROVIDERS[item.provider] ? SX_PROVIDERS[item.provider].label : item.provider;
        handleSend(`📥 Importar ${SX_TYPE_SHORT[item.type] ? SX_TYPE_SHORT[item.type].toLowerCase() : 'recurso'} de ${galeria}${item.title ? ': ' + String(item.title).slice(0, 80) : ''}`);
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
tabSearch.addEventListener('click', () => sxRefresh());
function sxRefresh() {
    sxRenderChips();
    if (!sxState.results.length) sxShowIntro();
}
sxRenderChips();
sxShowIntro();


// Quick Actions Logic
document.querySelectorAll('.action-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        // License lock check: if premium tool is locked, show popup instead
        if (btn.getAttribute('data-locked') === 'true') {
            showLicensePopup('Esta herramienta requiere una licencia activa. Ingresa tu clave para desbloquearla.');
            return;
        }

        let actionCmd = btn.getAttribute('data-action');

        // v1.1.0: Multicámara IA (une Multicámara Auto. y Testimonio Auto.) abre su menú
        if (actionCmd === '/action multicam_ia') {
            openMulticamModal();
            return;
        }

        // v1.1.0: Clips IA (Reels, Hooks y Segmentos) abre su menú
        if (actionCmd === '/action clips_ia') {
            openClipsModal();
            return;
        }

        // v1.1.0: Estructura IA abre su formulario
        if (actionCmd === '/action estructura') {
            openStructModal();
            return;
        }

        // v1.1.0: Estrategia IA abre su menú de modos
        if (actionCmd === '/action estrategia_ia') {
            openStratModal();
            return;
        }

        // v1.1.0: Kit de Publicación (antes Contenido Redes) abre su formulario
        if (actionCmd === '/action kit_publicacion') {
            openKitModal();
            return;
        }

        // v1.1.0: Crear Reel con IA abre su formulario
        if (actionCmd === '/action crear_reel_ia') {
            openReelModal();
            return;
        }

        // v1.1.0: Zooms automáticos abre su menú
        if (actionCmd === '/action zooms_auto') {
            openZoomModal();
            return;
        }

        if (actionCmd === '/action silencios' || actionCmd === '/action silencios_xml') {
            window.currentSilenceAction = actionCmd;
            // v1.1.0: editor con audio real de la secuencia
            openSilenceModal();
            return;
        }

        if (actionCmd === '/action multicam') {
            let input = document.createElement('input');
            input.type = 'file';
            input.accept = '.csv,.txt';
            input.onchange = function(e) {
                let file = e.target.files[0];
                if (!file) return;
                let reader = new FileReader();
                reader.onload = function(evt) {
                    // v1.1.0: la transcripción va en un archivo temporal (antes en base64 por la
                    // línea de comandos, que falla en Windows con textos de más de ~24 KB)
                    try {
                        const tmpDir = path.join(require('os').tmpdir(), 'pivot');
                        fs.mkdirSync(tmpDir, { recursive: true });
                        const tmpFile = path.join(tmpDir, `transcripcion_${Date.now()}.txt`);
                        fs.writeFileSync(tmpFile, evt.target.result, 'utf8');
                        promptInput.value = actionCmd + ' @file:' + tmpFile;
                        handleSend();
                    } catch (err) {
                        addMessage(`\u274C No se pudo preparar la transcripción: ${err.message}`, 'ai');
                    }
                };
                reader.readAsText(file);
            };
            input.click();
            return;
        }

        // Para la acción de YouTube, inyectar las credenciales guardadas
        if (actionCmd === '/action youtube') {
            const ytKey = localStorage.getItem('youtubeAPI') || '';
            const ytChannel = localStorage.getItem('youtubeChannel') || '';
            if (!ytKey || !ytChannel) {
                addMessage('\u26A0\uFE0F Para usar Estrategia YouTube, necesitas colocar tu YouTube Data API Key y tu Channel ID en Ajustes API (la lupa \uD83D\uDD0D \u2699\uFE0F Ajustes).', 'ai');
                return;
            }
            actionCmd = `/action youtube ${ytKey} ${ytChannel}`;
        }

        promptInput.value = actionCmd;
        handleSend();
    });
});

// Helper: get user initials (first 2 letters)
function getUserInitials() {
    const name = localStorage.getItem('userName') || 'Editor';
    return name.substring(0, 2).toUpperCase();
}

// Helper: create AI avatar SVG (sparkle/plus icon)
function createAIAvatar() {
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.innerHTML = `<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2L13.09 8.26L18 6L14.74 10.91L21 12L14.74 13.09L18 18L13.09 15.74L12 22L10.91 15.74L6 18L9.26 13.09L3 12L9.26 10.91L6 6L10.91 8.26L12 2Z" fill="white"/>
    </svg>`;
    return avatar;
}

// Helper: create User avatar with initials
function createUserAvatar() {
    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.textContent = getUserInitials();
    return avatar;
}

// ========== SEGURIDAD DE LA INTERFAZ (v1.1.0) ==========
// Todo texto que venga de la IA, de Premiere o de internet se escapa antes de
// ponerlo en innerHTML: con Node activo, inyectar HTML equivale a ejecutar código.
function escapeHtml(value) {
    return String(value === undefined || value === null ? '' : value)
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function safeHttpUrl(u) {
    try { const p = new URL(String(u)); return (p.protocol === 'https:' || p.protocol === 'http:') ? p.href : ''; }
    catch (e) { return ''; }
}

// Funciones de hostscript.jsx que Python puede pedir (misma lista que modules/utils.py)
const JSX_ALLOWED = new Set(['createVerticalReels', 'createSegmentsSequence', 'createHooksSequence',
    'extractBestSegment', 'diarizeSpeakers', 'addMarkers', 'assembleAIVideo',
    'createCutSequence', 'applyMulticamCuts', 'importResourceFile']);

function jsxLiteral(v) {
    // JSON es JS válido salvo U+2028/U+2029 dentro de strings (ExtendScript es ES3)
    return JSON.stringify(v === undefined ? null : v).replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}

// Busca la línea "[JSX_CALL] {...}" emitida por modules/utils.emit_jsx y construye la llamada segura.
function extractJsxCall(output) {
    const lines = String(output).split(/\r?\n/);
    let call = null, error = null;
    const rest = [];
    for (const line of lines) {
        const t = line.trim();
        if (t.indexOf('[JSX_CALL] ') === 0 && (call || error)) {
            continue; // solo se ejecuta el primer comando
        }
        if (t.indexOf('[JSX_CALL] ') === 0 && !call && !error) {
            try {
                const obj = JSON.parse(t.slice(11));
                const okArgs = Array.isArray(obj.args) && obj.args.every(a => a === null || ['string', 'number', 'boolean'].indexOf(typeof a) !== -1);
                if (typeof obj.fn === 'string' && JSX_ALLOWED.has(obj.fn) && okArgs) {
                    call = `${obj.fn}(${obj.args.map(jsxLiteral).join(', ')})`;
                } else {
                    error = 'Comando de Premiere no permitido: ' + String(obj.fn);
                }
            } catch (e) {
                error = 'Comando de Premiere ilegible: ' + e.message;
            }
        } else if (t.indexOf('[JSX]') === 0) {
            error = 'Formato antiguo [JSX] bloqueado por seguridad.';
        } else {
            rest.push(line);
        }
    }
    return { call, error, message: rest.join('\n').trim() };
}

function addMessage(text, sender, trustedHtml = false) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${sender}`;

    // Avatar
    if (sender === 'ai') {
        msgDiv.appendChild(createAIAvatar());
    } else {
        msgDiv.appendChild(createUserAvatar());
    }

    // Content wrapper (label + bubble)
    const content = document.createElement('div');
    content.className = 'msg-content';

    // Add label for AI messages
    if (sender === 'ai') {
        const label = document.createElement('div');
        label.className = 'ai-label';
        label.innerHTML = '<img src="../logo-pivot-animated.svg" width="14" height="14" style="vertical-align: middle; margin-right: 4px;"> Pivot AI Studio';
        content.appendChild(label);
    }

    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    // Use innerHTML for AI messages to support basic formatting (bold, emojis)
    if (sender === 'ai') {
        // Convert **text** to <strong>text</strong>
        // trustedHtml solo para textos fijos del propio plugin (ayuda)
        let formatted = (trustedHtml ? String(text) : escapeHtml(text)).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        bubble.innerHTML = formatted;
    } else {
        bubble.textContent = text;
    }
    content.appendChild(bubble);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
    return msgDiv;
}

function showTyping() {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai typing';

    // AI Avatar
    msgDiv.appendChild(createAIAvatar());

    // Content wrapper
    const content = document.createElement('div');
    content.className = 'msg-content';

    const bubble = document.createElement('div');
    bubble.className = 'bubble typing-indicator';
    bubble.innerHTML = '<span></span><span></span><span></span>';
    content.appendChild(bubble);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
    return msgDiv;
}

// ========== ESTADÍSTICAS DE USO ANÓNIMAS (v1.1.0) ==========
// Sustituye a Google Tag Manager y Microsoft Clarity, que cargaban código remoto con
// acceso a Node y grababan la sesión (incluidas transcripciones y claves en pantalla).
// Ahora solo se envía el NOMBRE de la herramienta usada, la versión y el sistema,
// desde Node con el "Measurement Protocol" de Google Analytics 4. Sin scripts remotos.
// Para activarlo: GA4 > Administrar > Flujos de datos > (tu flujo) > Measurement Protocol
// > Crear secreto, y pegarlo en ga4ApiSecret.
const PIVOT_ANALYTICS = {
    ga4MeasurementId: 'G-H2T1XG081N',
    ga4ApiSecret: '',            // <- pegar aquí el secreto de Measurement Protocol
    defaultOn: true,             // el usuario puede desactivarlo en Ajustes
    appVersion: '1.1.0-dev'
};

function analyticsEnabled() {
    let v = null;
    try { v = localStorage.getItem('pivotAnalytics'); } catch (e) {}
    if (v === 'off') return false;
    if (v === 'on') return true;
    return PIVOT_ANALYTICS.defaultOn;
}

function analyticsClientId() {
    let id = localStorage.getItem('pivotAnalyticsId');
    if (!id) {
        // ID aleatorio propio de las estadísticas (no es el ID del equipo ni de la licencia)
        id = require('crypto').randomBytes(16).toString('hex');
        localStorage.setItem('pivotAnalyticsId', id);
    }
    return id;
}

function trackEvent(name, params = {}) {
    try {
        if (!analyticsEnabled() || !PIVOT_ANALYTICS.ga4ApiSecret || !PIVOT_ANALYTICS.ga4MeasurementId) return;
        const safeParams = {};
        Object.keys(params).forEach(k => {
            const v = params[k];
            if (typeof v === 'number' || typeof v === 'boolean') safeParams[k] = v;
            else if (typeof v === 'string') safeParams[k] = v.slice(0, 60);
        });
        safeParams.app_version = PIVOT_ANALYTICS.appVersion;
        safeParams.os = process.platform;
        safeParams.engagement_time_msec = 1;
        const body = JSON.stringify({ client_id: analyticsClientId(), events: [{ name: String(name).slice(0, 40), params: safeParams }] });
        const req = https.request({
            hostname: 'www.google-analytics.com',
            path: `/mp/collect?measurement_id=${encodeURIComponent(PIVOT_ANALYTICS.ga4MeasurementId)}&api_secret=${encodeURIComponent(PIVOT_ANALYTICS.ga4ApiSecret)}`,
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) },
            timeout: 8000
        }, res => res.resume());
        req.on('error', () => {});
        req.on('timeout', () => req.destroy());
        req.end(body);
    } catch (e) { /* las estadísticas nunca deben romper el panel */ }
}

// Nombre de la herramienta a partir del comando (nunca el texto del usuario)
function analyticsActionName(text) {
    const t = String(text || '').trim();
    if (t.indexOf('/action ') === 0) {
        const name = (t.split(/\s+/)[1] || '').toLowerCase();
        return /^[a-z_]{2,30}$/.test(name) ? name : 'action_otra';
    }
    if (t.indexOf('/download') === 0) return 'download';
    const modeSelect = document.getElementById('mode-select');
    return modeSelect ? ('chat_' + modeSelect.value) : 'chat';
}

// v1.1.0: procesos Python activos (para no lanzar dos a la vez y cerrarlos al recargar el panel)
const pivotChildren = new Set();
let pivotBusy = false;
// En Windows, kill() solo cierra python.exe; taskkill /T cierra también FFmpeg/Whisper que lanzó
function pivotKillTree(proc) {
    try {
        if (process.platform === 'win32' && proc && proc.pid) {
            spawn('taskkill', ['/PID', String(proc.pid), '/T', '/F'], { windowsHide: true });
        } else if (proc) {
            proc.kill();
        }
    } catch (e) {}
}
window.addEventListener('beforeunload', () => {
    pivotChildren.forEach(p => pivotKillTree(p));
});
const PIVOT_TASK_TIMEOUT_MS = 30 * 60 * 1000;

async function handleSend(displayText) {
    // v1.1.0: displayText = texto legible para el chat cuando el comando interno es largo o lleva llaves
    if (typeof displayText !== 'string') displayText = '';
    const text = promptInput.value.trim();
    if (!text) return;
    if (isLicenseBlocked(text)) {
        showLicensePopup(text.startsWith('/') ? 'Esta función es Premium. Ingresa tu clave para desbloquearla.' : 'El chat con IA es Premium. Ingresa tu clave para hablar con Pivot y pedirle ediciones.');
        return;
    }
    if (pivotBusy) {
        addMessage('\u23F3 Espera a que termine la tarea actual antes de enviar otra.', 'ai');
        return;
    }

    // Hide greeting box on first message
    if (greetingBox) {
        greetingBox.style.display = 'none';
    }

    const selectedModel = document.getElementById('model-select').value;

    // UI Update
    promptInput.value = '';
    promptInput.style.height = '20px';
    sendBtn.disabled = true;
    addMessage(displayText || text, 'user');

    const typingIndicator = showTyping();

    // Interceptar lógica de Generación Visual
    let finalPrompt = text;
    const modeSelect = document.getElementById('mode-select');
    const typeSelect = document.getElementById('type-select');
    
    // Solo si estamos en modo "Recursos IA" y NO es una acción de botón (/action)
    if (modeSelect && modeSelect.value === 'recursos' && !text.startsWith('/action')) {
        if (typeSelect && (typeSelect.value === 'imagen' || typeSelect.value === 'video' || typeSelect.value === 'audio')) {
            const ratio = document.getElementById('ratio-select') ? document.getElementById('ratio-select').value : '16:9';
            const res = document.getElementById('resolution-select') ? document.getElementById('resolution-select').value : '1080p';
            
            let argsObj = { type: typeSelect.value, ratio: ratio, resolution: res };
            const argsStr = JSON.stringify(argsObj);
            
            let extraInstructions = "";
            if (window.isLaboratorioActive) {
                const labCamera = document.getElementById('lab-camera');
                const labLens = document.getElementById('lab-lens');
                const labFocal = document.getElementById('lab-focal');
                const labAperture = document.getElementById('lab-aperture');
                
                let labFeatures = [];
                if (labCamera && labCamera.getAttribute('data-value')) labFeatures.push(`Shot on ${labCamera.getAttribute('data-value')}`);
                if (labLens && labLens.getAttribute('data-value')) labFeatures.push(`Lens: ${labLens.getAttribute('data-value')}`);
                if (labFocal && labFocal.getAttribute('data-value')) labFeatures.push(`Focal length: ${labFocal.getAttribute('data-value')}`);
                if (labAperture && labAperture.getAttribute('data-value')) labFeatures.push(`Aperture: ${labAperture.getAttribute('data-value')}`);
                
                if (labFeatures.length > 0) {
                    extraInstructions = `, ${labFeatures.join(', ')}, highly detailed, professional cinematography.`;
                }
            }
            
            // v1.1.0: Laboratorio IA v2 / Recursos (modelos vigentes, formato, resolución, voces, director IA, variaciones, referencia)
            const labJob = (typeof buildLabPayload === 'function') ? buildLabPayload(text, typeSelect.value, ratio, res) : null;
            finalPrompt = labJob || `/action generate_media_ui ${argsStr} ${text}${extraInstructions}`;
        }
    }



    // Call Python Script (ai_editor.py)
    try {
        // Obtenemos la ruta real resolviendo el symlink
        const extPath = csInterface.getSystemPath(SystemPath.EXTENSION);
        const realExtPath = fs.realpathSync(extPath);
        const scriptPath = path.join(realExtPath, '..', 'ai_editor.py');

        // Ejecutamos Python pasando el prompt y el modelo
        const analyticsAction = analyticsActionName(text);
        const analyticsStart = Date.now();
        trackEvent('tool_used', { tool: analyticsAction });
        const pythonProcess = spawn(PYTHON_CMD, ['-u', scriptPath, finalPrompt, selectedModel], {
            windowsHide: true,
            env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' }
        });
        pivotBusy = true;
        pivotChildren.add(pythonProcess);
        let finished = false;
        let timedOut = false;
        const killTimer = setTimeout(() => {
            timedOut = true;
            pivotKillTree(pythonProcess);
        }, PIVOT_TASK_TIMEOUT_MS);
        const finishRun = () => {
            if (finished) return false;
            finished = true;
            clearTimeout(killTimer);
            pivotChildren.delete(pythonProcess);
            pivotBusy = false;
            typingIndicator.remove();
            sendBtn.disabled = false;
            return true;
        };
        pythonProcess.on('error', (err) => {
            if (!finishRun()) return;
            addMessage(`\u274C No se pudo iniciar Python (${err.message}). Revisa que Python esté instalado o la ruta en Ajustes.`, 'ai');
        });

        let outputData = '';
        let errorData = '';

        pythonProcess.stdout.setEncoding('utf8');
        pythonProcess.stderr.setEncoding('utf8');

        pythonProcess.stdout.on('data', (data) => {
            const text = data.toString();
            outputData += text;
            chatContainer.appendChild(typingIndicator);
            chatContainer.scrollTop = chatContainer.scrollHeight;
        });

        pythonProcess.stderr.on('data', (data) => {
            errorData += data.toString();
        });

        pythonProcess.on('close', (code) => {
            if (!finishRun()) return;
            trackEvent('tool_result', { tool: analyticsAction, ok: code === 0, seconds: Math.round((Date.now() - analyticsStart) / 1000) });

            if (code !== 0) {
                if (timedOut) {
                    addMessage('\u23F1\uFE0F La tarea tardó más de 30 minutos y se detuvo. Prueba con un video más corto o revisa tu conexión.', 'ai');
                    return;
                }
                const friendly = outputData && outputData.indexOf('\u274C') !== -1;
                const errorMsg = friendly ? outputData.trim() : (errorData || outputData || `Error desconocido (código ${code})`);
                addMessage(friendly ? errorMsg : `\u274C Error:\n${errorMsg}`, 'ai');
                return;
            }

            // Parsear comandos especiales
            if (outputData.includes('[JSX_CALL]') || /^\s*\[JSX\]/m.test(outputData)) {
                const parsed = extractJsxCall(outputData);
                if (parsed.message) addMessage(parsed.message, 'ai');
                if (parsed.error || !parsed.call) {
                    addMessage(`\u274C ${parsed.error || 'No se recibió un comando válido para Premiere.'}`, 'ai');
                    return;
                }

                const msgDiv = addMessage(`\u2699\uFE0F Ejecutando comandos en Premiere...`, 'ai');
                const bubble = msgDiv.querySelector('.bubble');

                csInterface.evalScript(parsed.call, (res) => {
                    let extra;
                    try {
                        const p = JSON.parse(res);
                        if (p.error) extra = `\u274C Error Premiere: ${p.error}`;
                        else if (p.message) extra = `\u2705 ${p.message}`;
                        else if (p.success) extra = `\u2705 Listo.`;
                    } catch (e) {
                        extra = (res === 'EvalScript error.') ? '\u274C Premiere no pudo ejecutar el comando (EvalScript error).' : `Respuesta de Premiere: ${res}`;
                    }
                    if (extra) bubble.appendChild(document.createTextNode(`\n\n${extra}`));
                    chatContainer.scrollTop = chatContainer.scrollHeight;
                });
            } else if (outputData.includes('[LAB_RESULT]')) {
                const idx = outputData.indexOf('[LAB_RESULT]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderLabResult(JSON.parse(outputData.slice(idx + 12).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar el resultado: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[MEDIA_GENERATED]')) {
                const parts = outputData.split('[MEDIA_GENERATED]');
                const cleanMsg = parts[0].trim();
                const jsonText = parts[1].trim();

                if (cleanMsg) addMessage(cleanMsg, 'ai');

                try {
                    const data = JSON.parse(jsonText);
                    renderMediaCard(data);
                } catch (e) {
                    addMessage(`\u274C Error parseando media: ${e.message}`, 'ai');
                    console.error("JSON Error:", jsonText);
                }
            } else if (outputData.includes('[OPEN_TOOL]')) {
                const idx = outputData.indexOf('[OPEN_TOOL]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try { pivotOpenTool(JSON.parse(outputData.slice(idx + 11).trim())); } catch (e) { console.error('[OPEN_TOOL]', e); }
            } else if (outputData.includes('[ZOOM_RESULT]')) {
                const idx = outputData.indexOf('[ZOOM_RESULT]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderZoomCards(JSON.parse(outputData.slice(idx + 13).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar los zooms: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[MC_RESULT]')) {
                const idx = outputData.indexOf('[MC_RESULT]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderMulticamCards(JSON.parse(outputData.slice(idx + 11).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar el resultado: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[CLIPS_CARDS]')) {
                const idx = outputData.indexOf('[CLIPS_CARDS]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderClipsCards(JSON.parse(outputData.slice(idx + 13).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar los clips: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[STRUCT_CARDS]')) {
                const idx = outputData.indexOf('[STRUCT_CARDS]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderStructCards(JSON.parse(outputData.slice(idx + 14).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar la estructura: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[STRAT_CARDS]')) {
                const idx = outputData.indexOf('[STRAT_CARDS]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderStratCards(JSON.parse(outputData.slice(idx + 13).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar la estrategia: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[KIT_CARDS]')) {
                const idx = outputData.indexOf('[KIT_CARDS]');
                const cleanMsg = outputData.slice(0, idx).trim();
                if (cleanMsg) addMessage(cleanMsg, 'ai');
                try {
                    renderKitCards(JSON.parse(outputData.slice(idx + 11).trim()));
                } catch (e) {
                    addMessage(`\u274C No pude mostrar el kit: ${e.message}`, 'ai');
                }
            } else if (outputData.includes('[CONTENT_CARDS]')) {
                const parts = outputData.split('[CONTENT_CARDS]');
                const cleanMsg = parts[0].trim();
                const jsonText = parts[1].trim();

                if (cleanMsg) addMessage(cleanMsg, 'ai');

                try {
                    const data = JSON.parse(jsonText);
                    renderContentCards(data);
                } catch (e) {
                    addMessage(`\u274C Error parseando el contenido SEO: ${e.message}`, 'ai');
                    console.error("JSON Error:", jsonText);
                }
            } else {
                if (outputData.trim()) {
                    addMessage(outputData.trim(), 'ai');
                }
            }
        });

    } catch (err) {
        pivotBusy = false;
        typingIndicator.remove();
        sendBtn.disabled = false;
        addMessage(`Error de sistema: ${err.message}`, 'ai');
    }
}


// --- Voice Input Logic ---
let mediaRecorder;
let audioChunks = [];
let isRecording = false;

const voiceBtn = document.getElementById('voice-input-btn');
if (voiceBtn) {
    voiceBtn.addEventListener('click', async () => {
        if (!isRecording && isLicenseBlocked('voz')) {
            showLicensePopup('Esta función requiere una licencia activa. Ingresa tu clave para desbloquearla.');
            return;
        }
        if (!isRecording) {
            try {
                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                mediaRecorder = new MediaRecorder(stream);
                
                mediaRecorder.ondataavailable = (event) => {
                    if (event.data.size > 0) {
                        audioChunks.push(event.data);
                    }
                };

                mediaRecorder.onstop = async () => {
                    voiceBtn.style.color = '';
                    voiceBtn.style.animation = '';
                    
                    const promptInput = document.getElementById('prompt-input');
                    const oldPlaceholder = promptInput.placeholder;
                    promptInput.placeholder = "Transcribiendo audio (Whisper)...";
                    
                    const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                    audioChunks = [];
                    
                    const buffer = await audioBlob.arrayBuffer();
                    const uint8Array = new Uint8Array(buffer);
                    
                    const extPath = csInterface.getSystemPath(SystemPath.EXTENSION);
                    const realExtPath = fs.realpathSync(extPath);
                    const voiceTmpDir = path.join(require('os').tmpdir(), 'pivot');
                    fs.mkdirSync(voiceTmpDir, { recursive: true });
                    const audioPath = path.join(voiceTmpDir, `voz_${Date.now()}.webm`);
                    
                    fs.writeFileSync(audioPath, uint8Array);
                    
                    const pyPath = path.join(realExtPath, '..', 'transcribe.py');
                    const pyProc = spawn(PYTHON_CMD, ['-u', pyPath, audioPath], {
                        windowsHide: true,
                        cwd: path.join(realExtPath, '..'),
                        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', PATH: process.env.PATH + path.delimiter + path.join(realExtPath, '..') }
                    });
                    
                    let transcript = '';
                    let transcriptErr = '';
                    pyProc.stdout.setEncoding('utf8');
                    pyProc.stderr.setEncoding('utf8');
                    pyProc.stdout.on('data', (data) => { transcript += data; });
                    pyProc.stderr.on('data', (data) => { transcriptErr += data; });
                    pyProc.on('error', (err) => {
                        promptInput.placeholder = oldPlaceholder;
                        addMessage(`\u274C Dictado: no se pudo iniciar Python (${err.message}).`, 'ai');
                    });

                    pyProc.on('close', (code) => {
                        promptInput.placeholder = oldPlaceholder;
                        if (code !== 0) {
                            addMessage(`\u274C Dictado: ${(transcriptErr || transcript || 'error desconocido').trim().slice(-400)}`, 'ai');
                        } else if (transcript.trim()) {
                            promptInput.value = transcript.trim();
                            handleSend();
                        }
                        try {
                            fs.unlinkSync(audioPath);
                        } catch(e){}
                    });
                };

                mediaRecorder.start();
                isRecording = true;
                
                voiceBtn.style.color = '#ff4444';
                if (!document.getElementById('mic-pulse-style')) {
                    const style = document.createElement('style');
                    style.id = 'mic-pulse-style';
                    style.innerHTML = `@keyframes pulseRed { 0% { opacity: 1; } 50% { opacity: 0.4; } 100% { opacity: 1; } }`;
                    document.head.appendChild(style);
                }
                voiceBtn.style.animation = 'pulseRed 1.5s infinite';

            } catch (err) {
                console.error("Error al acceder al micrófono:", err);
                alert("No se pudo acceder al micrófono para dictado por voz.");
            }
        } else {
            if (mediaRecorder && mediaRecorder.state !== 'inactive') {
                mediaRecorder.stop();
                mediaRecorder.stream.getTracks().forEach(track => track.stop());
            }
            isRecording = false;
        }
    });
}

sendBtn.addEventListener('click', handleSend);
promptInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
    }
});

// Auto-resize textarea
promptInput.addEventListener('input', function () {
    this.style.height = '20px';
    this.style.height = (this.scrollHeight - 20) + 'px';
});

// Drag & Drop for promptInput
promptInput.addEventListener('dragover', (e) => {
    e.preventDefault();
    promptInput.style.border = '1px dashed #a78bfa';
});
promptInput.addEventListener('dragleave', (e) => {
    e.preventDefault();
    promptInput.style.border = 'none';
});
promptInput.addEventListener('drop', (e) => {
    e.preventDefault();
    promptInput.style.border = 'none';
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        let paths = [];
        for (let i = 0; i < e.dataTransfer.files.length; i++) {
            paths.push(`"${e.dataTransfer.files[i].path}"`);
        }
        promptInput.value += (promptInput.value ? ' ' : '') + paths.join(' ');
        promptInput.dispatchEvent(new Event('input')); // auto-resize
    }
});

// File input buttons
const uploadImageBtn = document.getElementById('upload-image-btn');
if (uploadImageBtn) {
    uploadImageBtn.addEventListener('click', () => {
        if (window.cep && window.cep.fs) {
            const result = window.cep.fs.showOpenDialog(false, false, 'Seleccionar Imagen', '', ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'tiff']);
            if (result.err === 0 && result.data && result.data.length > 0) {
                promptInput.value += (promptInput.value ? ' ' : '') + `"${result.data[0]}"`;
                promptInput.dispatchEvent(new Event('input'));
            }
        }
    });
}

const uploadVideoBtn = document.getElementById('upload-video-btn');
if (uploadVideoBtn) {
    uploadVideoBtn.addEventListener('click', () => {
        if (window.cep && window.cep.fs) {
            const result = window.cep.fs.showOpenDialog(false, false, 'Seleccionar Video', '', ['mp4', 'mov', 'avi', 'mkv', 'wmv', 'webm', 'flv']);
            if (result.err === 0 && result.data && result.data.length > 0) {
                promptInput.value += (promptInput.value ? ' ' : '') + `"${result.data[0]}"`;
                promptInput.dispatchEvent(new Event('input'));
            }
        }
    });
}

const uploadFileBtn = document.getElementById('upload-file-btn');
if (uploadFileBtn) {
    uploadFileBtn.addEventListener('click', () => {
        if (window.cep && window.cep.fs) {
            const result = window.cep.fs.showOpenDialog(false, false, 'Adjuntar Archivo', '', ['*']);
            if (result.err === 0 && result.data && result.data.length > 0) {
                promptInput.value += (promptInput.value ? ' ' : '') + `"${result.data[0]}"`;
                promptInput.dispatchEvent(new Event('input'));
            }
        }
    });
}

// Helper para renderizar media
function renderMediaCard(data) {
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());

    const msgContent = document.createElement('div');
    msgContent.className = 'msg-content';

    const label = document.createElement('div');
    label.className = 'ai-label';
    label.textContent = '✨ Pivot AI';
    msgContent.appendChild(label);

    const card = document.createElement('div');
    card.className = 'content-card-container';
    card.style.position = 'relative';
    card.style.padding = '4px';

    const mediaPath = data.path;
    const safePath = mediaPath; // v1.1.0: se escapa con jsxLiteral al llamar a Premiere
    const mediaSrc = escapeHtml(require('url').pathToFileURL(String(mediaPath)).href);
    
    if (data.type === 'video') {
        card.innerHTML = `<video src="${mediaSrc}" controls style="width: 100%; border-radius: 8px; display: block;"></video>`;
    } else if (data.type === 'audio') {
        card.innerHTML = `<div style="background: linear-gradient(135deg, #1a1a2e, #16213e); border-radius: 12px; padding: 20px; display: flex; align-items: center; gap: 12px;">
            <div style="font-size: 32px;">🎵</div>
            <div style="flex: 1;">
                <div style="color: #e0e0e0; font-size: 13px; font-weight: 600; margin-bottom: 8px;">Audio generado por IA</div>
                <audio src="${mediaSrc}" controls style="width: 100%; height: 36px;"></audio>
            </div>
        </div>`;
    } else {
        card.innerHTML = `<img src="${mediaSrc}" style="width: 100%; border-radius: 8px; display: block; object-fit: cover;">`;
    }

    // Botón de descargar / importar
    const downloadBtn = document.createElement('button');
    downloadBtn.className = 'tool-btn';
    downloadBtn.style.position = 'absolute';
    downloadBtn.style.top = '12px';
    downloadBtn.style.right = '12px';
    downloadBtn.style.backgroundColor = 'rgba(0,0,0,0.6)';
    downloadBtn.style.color = '#fff';
    downloadBtn.style.borderRadius = '50%';
    downloadBtn.style.width = '36px';
    downloadBtn.style.height = '36px';
    downloadBtn.style.border = '1px solid rgba(255,255,255,0.2)';
    downloadBtn.title = 'Importar a Premiere';
    downloadBtn.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>`;
    
    downloadBtn.onclick = () => {
        downloadBtn.innerHTML = '⏳';
        csInterface.evalScript(`importResourceFile(${jsxLiteral(safePath)})`, (res) => {
            downloadBtn.innerHTML = '✅';
            setTimeout(() => {
                downloadBtn.innerHTML = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>`;
            }, 2000);
        });
    };

    card.appendChild(downloadBtn);
    msgContent.appendChild(card);
    msgDiv.appendChild(msgContent);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}

// Helper para renderizar tarjetas de contenido SEO
function renderContentCards(data) {
    if (!data.networks || !Array.isArray(data.networks)) return;

    // Crear el contenedor general del mensaje con avatar
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());

    const msgContent = document.createElement('div');
    msgContent.className = 'msg-content';

    const label = document.createElement('div');
    label.className = 'ai-label';
    label.innerHTML = '<img src="../logo-pivot-animated.svg" width="14" height="14" style="vertical-align: middle; margin-right: 4px;"> Pivot AI Studio';
    msgContent.appendChild(label);

    data.networks.forEach(network => {
        const card = document.createElement('div');
        card.className = 'content-card-container';

        const header = document.createElement('div');
        header.className = 'content-card-header';

        // Icono según plataforma (básico)
        let icon = '📱';
        const netName = network.platform.toLowerCase();
        if (netName.includes('tiktok')) icon = '🎵';
        else if (netName.includes('youtube')) icon = '▶️';
        else if (netName.includes('instagram')) icon = '📸';
        else if (netName.includes('facebook')) icon = '📘';
        else if (netName.includes('twitter') || netName.includes('x')) icon = '🐦';
        else if (netName.includes('linkedin')) icon = '💼';

        header.innerHTML = `<span>${icon} ${escapeHtml(network.platform)}</span><span style="font-size:12px; font-weight:normal; color:#888;">\u2728 Generado con IA</span>`;
        card.appendChild(header);

        const body = document.createElement('div');
        body.className = 'content-card-body';

        if (network.sections && Array.isArray(network.sections)) {
            network.sections.forEach(sec => {
                const secDiv = document.createElement('div');
                secDiv.className = 'content-section';

                const secHeader = document.createElement('div');
                secHeader.className = 'content-section-header';
                secHeader.innerHTML = `<span>${escapeHtml(sec.title)}</span>`;

                const copyBtn = document.createElement('button');
                copyBtn.className = 'content-copy-btn';
                copyBtn.innerHTML = `📋 Copy`;
                copyBtn.onclick = () => {
                    navigator.clipboard.writeText(sec.content);
                    copyBtn.innerHTML = `\u2705 Copied`;
                    setTimeout(() => {
                        copyBtn.innerHTML = `📋 Copy`;
                    }, 2000);
                };

                secHeader.appendChild(copyBtn);
                secDiv.appendChild(secHeader);

                const secContent = document.createElement('div');
                secContent.className = 'content-section-content';
                secContent.textContent = sec.content;
                secDiv.appendChild(secContent);

                body.appendChild(secDiv);
            });
        }

        card.appendChild(body);
        msgContent.appendChild(card);
    });

    msgDiv.appendChild(msgContent);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}

// ====== SILENCE EDITOR v1.1.0 (audio real + vista previa en vivo) ======
// Lee el audio del primer clip de la secuencia con FFmpeg, dibuja la forma de onda y
// marca en rojo, en tiempo real, lo que se va a eliminar con los ajustes actuales.
// Usa la misma lógica que el motor de Python (silencedetect + margen), así lo que ves
// es lo que se corta.
const silenceModal = document.getElementById('silence-modal');
const closeSilenceModalBtn = document.getElementById('close-silence-modal-btn');
const runSilenceBtn = document.getElementById('run-silence-btn');

const SV2 = {
    RATE: 4000,           // Hz del audio de análisis (suficiente para niveles)
    WIN: 0.01,            // ventana de nivel: 10 ms
    VIEW: 20,             // segundos visibles en el editor
    MAX_SECONDS: 3600,    // como máximo se analiza 1 h para la vista previa
    DB_MIN: -60, DB_MAX: 0,
    source: null,         // {path, name, inPoint, fps}
    peaks: null,          // Float32Array dB por ventana de 10 ms
    autoThr: null,        // umbral automático calculado
    duration: 0,
    viewStart: 0,
    removes: [],          // rangos a eliminar (segundos del archivo)
    loadingFor: '',
    audio: null, audioStart: -1, playing: false, raf: 0,
    dragThr: false
};

const sv2 = id => document.getElementById(id);
const sv2Els = {
    canvas: sv2('sv2-canvas'), msg: sv2('sv2-wave-msg'), source: sv2('sv2-source'),
    thr: sv2('sv2-thr'), min: sv2('sv2-min'), pad: sv2('sv2-pad'),
    thrVal: sv2('sv2-thr-val'), minVal: sv2('sv2-min-val'), padVal: sv2('sv2-pad-val'),
    auto: sv2('sil-auto'), precision: sv2('sil-precision'), fillers: sv2('sil-fillers'), autoInfo: sv2('sv2-auto-info'),
    scrub: sv2('sv2-scrub'), time: sv2('sv2-time'), dur: sv2('sv2-dur'), play: sv2('sv2-play'), skip: sv2('sv2-skip'),
    stats: sv2('sv2-stats')
};

function sv2Fmt(t) {
    t = Math.max(0, t || 0);
    const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = Math.floor(t % 60);
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0');
}

function sv2FfmpegPath() {
    const bundled = path.join(realExtPathRoot, 'bin', process.platform === 'win32' ? 'ffmpeg.exe' : 'ffmpeg');
    return fs.existsSync(bundled) ? bundled : 'ffmpeg';
}

// ---------- Ajustes guardados ----------
function sv2LoadSettings() {
    try {
        const s = JSON.parse(localStorage.getItem('sv2Settings') || '{}');
        if (s.thr !== undefined) sv2Els.thr.value = s.thr;
        if (s.min !== undefined) sv2Els.min.value = s.min;
        if (s.pad !== undefined) sv2Els.pad.value = s.pad;
        if (s.auto !== undefined) sv2Els.auto.checked = !!s.auto;
        if (s.precision !== undefined) sv2Els.precision.checked = !!s.precision;
        if (s.fillers !== undefined) sv2Els.fillers.checked = !!s.fillers;
        if (sv2Els.fillers.checked && !sv2Els.precision.checked) sv2Els.fillers.checked = false;
        if (s.skip !== undefined) sv2Els.skip.checked = !!s.skip;
    } catch (e) {}
}
function sv2SaveSettings() {
    try {
        localStorage.setItem('sv2Settings', JSON.stringify({
            thr: sv2Els.thr.value, min: sv2Els.min.value, pad: sv2Els.pad.value, auto: sv2Els.auto.checked,
            precision: sv2Els.precision.checked, fillers: sv2Els.fillers.checked, skip: sv2Els.skip.checked
        }));
    } catch (e) {}
}

function sv2Settings() {
    const fps = (SV2.source && SV2.source.fps) || 30;
    const thr = (sv2Els.auto.checked && SV2.autoThr !== null) ? SV2.autoThr : parseFloat(sv2Els.thr.value);
    return { thr, min: parseFloat(sv2Els.min.value), padFrames: parseInt(sv2Els.pad.value, 10), pad: parseInt(sv2Els.pad.value, 10) / fps, fps };
}

// ---------- Análisis (misma lógica que modules/engine/audio.py) ----------
function sv2ComputeRemoves() {
    SV2.removes = [];
    if (!SV2.peaks) return;
    const { thr, min, pad } = sv2Settings();
    const p = SV2.peaks, w = SV2.WIN;
    let start = -1;
    const push = (a, b) => {
        if ((b - a) >= min && (b - a) > 2 * pad) SV2.removes.push([a + pad, b - pad]);
    };
    for (let i = 0; i < p.length; i++) {
        if (p[i] < thr) { if (start < 0) start = i; }
        else if (start >= 0) { push(start * w, i * w); start = -1; }
    }
    if (start >= 0) push(start * w, p.length * w);
}

function sv2AutoThreshold(samples) {
    // RMS en ventanas de 50 ms; ruido = percentil 10, voz = percentil 90; umbral al 40 %
    const n = Math.round(SV2.RATE * 0.05);
    const vals = [];
    for (let i = 0; i + n <= samples.length; i += n) {
        let acc = 0;
        for (let j = i; j < i + n; j++) acc += samples[j] * samples[j];
        const rms = Math.sqrt(acc / n);
        vals.push(rms > 0 ? 20 * Math.log10(rms) : -120);
    }
    if (vals.length < 20) return null;
    vals.sort((a, b) => a - b);
    const pct = q => vals[Math.min(vals.length - 1, Math.floor((vals.length - 1) * q))];
    const noise = Math.max(pct(0.10), -90), speech = pct(0.90);
    const thr = noise + 0.40 * Math.max(speech - noise, 6);
    return { thr: Math.round(Math.max(-55, Math.min(-25, thr))), noise: Math.round(noise), speech: Math.round(speech) };
}

// Decodifica a 16 kHz estéreo y calcula en streaming (memoria constante):
//  - picos por ventana de 10 ms, máximo entre canales (como silencedetect del motor)
//  - RMS de la mezcla mono por ventana de 50 ms (como el umbral automático del motor)
function sv2Decode(src) {
    return new Promise((resolve, reject) => {
        const RATE = 16000, CH = 2;
        const WIN = Math.round(RATE * SV2.WIN), RMSWIN = Math.round(RATE * 0.05);
        const args = ['-hide_banner', '-nostdin', '-v', 'error', '-i', src.path, '-t', String(SV2.MAX_SECONDS),
            '-vn', '-ac', String(CH), '-ar', String(RATE), '-f', 's16le', 'pipe:1'];
        const proc = spawn(sv2FfmpegPath(), args, { windowsHide: true });
        pivotChildren.add(proc);
        const peaks = [], rmsVals = [];
        let leftover = null, winFrames = 0, winMax = 0, rmsFrames = 0, rmsAcc = 0, errText = '';
        proc.stdout.on('data', chunk => {
            let buf = leftover ? Buffer.concat([leftover, chunk]) : chunk;
            const usable = buf.length - (buf.length % (2 * CH));
            let view;
            if (buf.byteOffset % 2 === 0) view = new Int16Array(buf.buffer, buf.byteOffset, usable / 2);
            else { const copy = new Uint8Array(usable); copy.set(buf.subarray(0, usable)); view = new Int16Array(copy.buffer); }
            for (let i = 0; i < view.length; i += CH) {
                const l = view[i] / 32768, r = view[i + 1] / 32768;
                const a = Math.max(l < 0 ? -l : l, r < 0 ? -r : r);
                if (a > winMax) winMax = a;
                const m = (l + r) / 2;
                rmsAcc += m * m;
                if (++winFrames === WIN) { peaks.push(winMax > 0 ? 20 * Math.log10(winMax) : -120); winFrames = 0; winMax = 0; }
                if (++rmsFrames === RMSWIN) { const v = Math.sqrt(rmsAcc / RMSWIN); rmsVals.push(v > 0 ? 20 * Math.log10(v) : -120); rmsFrames = 0; rmsAcc = 0; }
            }
            leftover = usable < buf.length ? buf.subarray(usable) : null;
        });
        proc.stderr.on('data', d => { errText += d.toString(); });
        proc.on('error', err => { pivotChildren.delete(proc); reject(new Error('No se pudo iniciar FFmpeg: ' + err.message)); });
        proc.on('close', code => {
            pivotChildren.delete(proc);
            if (winFrames > 0) peaks.push(winMax > 0 ? 20 * Math.log10(winMax) : -120);
            if (!peaks.length) return reject(new Error(errText.trim().slice(-200) || `FFmpeg terminó con código ${code}`));
            resolve({ peaks: Float32Array.from(peaks), auto: sv2AutoFromRms(rmsVals) });
        });
    });
}

function sv2AutoFromRms(vals) {
    if (vals.length < 20) return null;
    vals = vals.slice().sort((a, b) => a - b);
    const pct = q => vals[Math.min(vals.length - 1, Math.floor((vals.length - 1) * q))];
    const noise = Math.max(pct(0.10), -90), speech = pct(0.90);
    const thr = noise + 0.40 * Math.max(speech - noise, 6);
    return { thr: Math.round(Math.max(-55, Math.min(-25, thr))), noise: Math.round(noise), speech: Math.round(speech) };
}

function sv2BuildPeaks(samples) {
    const n = Math.round(SV2.RATE * SV2.WIN);
    const out = new Float32Array(Math.ceil(samples.length / n));
    for (let k = 0; k < out.length; k++) {
        let m = 0;
        const end = Math.min(samples.length, (k + 1) * n);
        for (let i = k * n; i < end; i++) { const a = Math.abs(samples[i]); if (a > m) m = a; }
        out[k] = m > 0 ? 20 * Math.log10(m) : -120;
    }
    return out;
}

async function sv2LoadSource() {
    if (!SV2.peaks) {
        sv2Els.msg.textContent = 'Cargando audio de la secuencia...';
        sv2Els.msg.style.display = 'flex';
    }
    const res = await new Promise(r => csInterface.evalScript('getSilencePreviewSource()', r));
    let src;
    try { src = JSON.parse(res); } catch (e) { src = { error: 'Premiere no respondió (' + res + ')' }; }
    if (!src || src.error) {
        SV2.source = null; SV2.peaks = null; SV2.loadingFor = '';
        sv2StopAudio(); SV2.audio = null; SV2.audioStart = -1;
        sv2Els.msg.style.display = 'flex';
        sv2Els.source.textContent = 'Sin vista previa';
        sv2Els.msg.textContent = (src && src.error ? src.error : 'No se pudo leer la secuencia') + ' Puedes ejecutar igualmente.';
        sv2Redraw();
        return;
    }
    const key = src.path + '|' + src.inPoint;
    if (SV2.loadingFor === key && SV2.peaks) { sv2Redraw(); return; }
    SV2.loadingFor = key;
    SV2.source = src;
    SV2.peaks = null;
    sv2StopAudio(); SV2.audio = null; SV2.audioStart = -1;
    sv2Els.msg.textContent = 'Cargando audio de la secuencia...';
    sv2Els.msg.style.display = 'flex';
    sv2Els.source.textContent = `${src.seqName || 'Secuencia'} · ${src.name || path.basename(src.path)} · ${(src.fps || 30).toFixed(2)} fps`;
    try {
        const decoded = await sv2Decode(src);
        if (SV2.loadingFor !== key) return;
        SV2.peaks = decoded.peaks;
        SV2.duration = SV2.peaks.length * SV2.WIN;
        const auto = decoded.auto;
        SV2.autoThr = auto ? auto.thr : null;
        sv2Els.autoInfo.textContent = auto ? `Ruido ${auto.noise} dB · voz ${auto.speech} dB → ${auto.thr} dB` : 'Se ajusta al ruido de tu grabación';
        SV2.viewStart = Math.max(0, Math.min((src.inPoint || 0), Math.max(0, SV2.duration - SV2.VIEW)));
        sv2Els.dur.textContent = sv2Fmt(SV2.duration);
        sv2Els.msg.style.display = 'none';
    } catch (e) {
        SV2.peaks = null;
        sv2Els.msg.style.display = 'flex';
        sv2Els.msg.textContent = 'No pude leer el audio para la vista previa: ' + e.message + ' Puedes ejecutar igualmente.';
    }
    sv2Update();
}

// ---------- Dibujo ----------
function sv2DbToY(db, h) {
    const d = Math.max(SV2.DB_MIN, Math.min(SV2.DB_MAX, db));
    return h - ((d - SV2.DB_MIN) / (SV2.DB_MAX - SV2.DB_MIN)) * h;
}

function sv2Redraw() {
    const cv = sv2Els.canvas;
    const dpr = window.devicePixelRatio || 1;
    const W = cv.clientWidth, H = cv.clientHeight;
    if (!W || !H) return;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const ctx = cv.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const top = 6, bottom = 18, h = H - top - bottom;

    // rejilla de dB
    ctx.font = '10px sans-serif';
    for (let db = -60; db <= 0; db += 10) {
        const y = top + sv2DbToY(db, h);
        ctx.strokeStyle = 'rgba(255,255,255,0.05)';
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.28)';
        if (db > -60) ctx.fillText(db + '', 4, y + 10);
    }
    if (!SV2.peaks) return;

    const t0 = SV2.viewStart, t1 = t0 + SV2.VIEW, pxPerSec = W / SV2.VIEW;
    const { thr, pad } = sv2Settings();

    // zonas que se eliminan (y su margen)
    for (const [a, b] of SV2.removes) {
        if (b < t0 || a > t1) continue;
        const x0 = (Math.max(a, t0) - t0) * pxPerSec, x1 = (Math.min(b, t1) - t0) * pxPerSec;
        ctx.fillStyle = 'rgba(255, 71, 105, 0.16)';
        ctx.fillRect(x0, top, x1 - x0, h);
        ctx.fillStyle = 'rgba(255, 71, 105, 0.7)';
        ctx.fillRect(x0, top + h + 4, x1 - x0, 4);
        ctx.fillStyle = 'rgba(255, 200, 80, 0.10)';
        const pw = pad * pxPerSec;
        if (a >= t0) ctx.fillRect(x0 - pw, top, pw, h);
        if (b <= t1) ctx.fillRect(x1, top, pw, h);
    }

    // forma de onda: una barra por píxel con el pico de esa columna
    const grad = ctx.createLinearGradient(0, top, 0, top + h);
    grad.addColorStop(0, '#00d2ff'); grad.addColorStop(1, '#7a3ef8');
    let ri = 0;
    for (let x = 0; x < W; x++) {
        const ta = t0 + x / pxPerSec, tb = t0 + (x + 1) / pxPerSec;
        const ia = Math.max(0, Math.floor(ta / SV2.WIN)), ib = Math.min(SV2.peaks.length, Math.ceil(tb / SV2.WIN));
        let m = -120;
        for (let i = ia; i < ib; i++) if (SV2.peaks[i] > m) m = SV2.peaks[i];
        if (m <= SV2.DB_MIN) continue;
        while (ri < SV2.removes.length && SV2.removes[ri][1] < ta) ri++;
        const removed = ri < SV2.removes.length && SV2.removes[ri][0] <= ta && SV2.removes[ri][1] >= tb;
        const y = top + sv2DbToY(m, h);
        ctx.fillStyle = removed ? 'rgba(160,160,175,0.35)' : grad;
        ctx.fillRect(x, y, 1, top + h - y);
    }

    // línea de umbral
    const ty = top + sv2DbToY(thr, h);
    ctx.setLineDash([5, 4]);
    ctx.strokeStyle = sv2Els.auto.checked ? '#00d2ff' : '#ffffff';
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(0, ty); ctx.lineTo(W, ty); ctx.stroke();
    ctx.setLineDash([]); ctx.lineWidth = 1;
    const label = `${Math.round(thr)} dB${sv2Els.auto.checked ? ' (auto)' : ''}`;
    ctx.font = 'bold 10px sans-serif';
    const lw = ctx.measureText(label).width + 10;
    ctx.fillStyle = 'rgba(20,20,26,0.9)';
    ctx.fillRect(W - lw - 6, ty - 9, lw, 16);
    ctx.fillStyle = '#fff';
    ctx.fillText(label, W - lw - 1, ty + 3);

    // regla de tiempo
    ctx.fillStyle = 'rgba(255,255,255,0.35)';
    ctx.font = '9px sans-serif';
    const step = SV2.VIEW <= 20 ? 2 : 5;
    for (let s = Math.ceil(t0 / step) * step; s <= t1; s += step) {
        const x = (s - t0) * pxPerSec;
        ctx.fillRect(x, H - 6, 1, 6);
        ctx.fillText(sv2Fmt(s), x + 3, H - 1);
    }

    // cabezal de reproducción
    if (SV2.audio && SV2.audioStart >= 0) {
        const t = SV2.audioStart + SV2.audio.currentTime;
        if (t >= t0 && t <= t1) {
            const x = (t - t0) * pxPerSec;
            ctx.fillStyle = '#ffffff';
            ctx.fillRect(x, top, 2, h);
        }
    }
}

function sv2Update() {
    const s = sv2Settings();
    sv2Els.thr.disabled = sv2Els.auto.checked && SV2.autoThr !== null;
    sv2Els.thr.closest('.sv2-control').classList.toggle('disabled', sv2Els.thr.disabled);
    if (sv2Els.thr.disabled) sv2Els.thr.value = Math.round(s.thr);
    sv2Els.thrVal.textContent = `${Math.round(s.thr)} dB${sv2Els.thr.disabled ? ' (auto)' : ''}`;
    sv2Els.minVal.textContent = `${s.min.toFixed(2)} s`;
    sv2Els.padVal.textContent = `${s.padFrames} frame${s.padFrames === 1 ? '' : 's'} (${s.pad.toFixed(2)} s)`;
    sv2ComputeRemoves();
    if (SV2.peaks) {
        const total = SV2.removes.reduce((acc, [a, b]) => acc + (b - a), 0);
        const pct = SV2.duration ? (total / SV2.duration) * 100 : 0;
        const partial = SV2.duration >= SV2.MAX_SECONDS - 1 ? ' (primera hora)' : '';
        sv2Els.stats.innerHTML = `Se eliminarían <b class="sv2-red">${sv2Fmt(total)}</b> en <b>${SV2.removes.length}</b> cortes · ` +
            `de <b>${sv2Fmt(SV2.duration)}</b> pasa a <b>${sv2Fmt(SV2.duration - total)}</b> (−${pct.toFixed(0)} %)${partial}`;
        const maxStart = Math.max(0, SV2.duration - SV2.VIEW);
        sv2Els.scrub.value = maxStart ? Math.round((SV2.viewStart / maxStart) * 1000) : 0;
        sv2Els.time.textContent = sv2Fmt(SV2.viewStart);
    } else {
        sv2Els.stats.innerHTML = '&nbsp;';
    }
    sv2SaveSettings();
    sv2Redraw();
}

// ---------- Reproducción ----------
function sv2StopAudio() {
    if (SV2.audio) { try { SV2.audio.pause(); } catch (e) {} }
    SV2.playing = false;
    cancelAnimationFrame(SV2.raf);
    sv2Els.play.classList.remove('playing');
    sv2Els.play.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"></polygon></svg>';
    sv2Redraw();
}

function sv2Tick() {
    if (!SV2.playing || !SV2.audio) return;
    const t = SV2.audioStart + SV2.audio.currentTime;
    if (sv2Els.skip.checked) {
        const r = SV2.removes.find(([a, b]) => t >= a && t < b);
        if (r) SV2.audio.currentTime = Math.min(SV2.VIEW, r[1] - SV2.audioStart);
    }
    if (SV2.audio.ended || t >= SV2.viewStart + SV2.VIEW) { sv2StopAudio(); return; }
    sv2Redraw();
    SV2.raf = requestAnimationFrame(sv2Tick);
}

async function sv2TogglePlay() {
    if (SV2.playing) { sv2StopAudio(); return; }
    if (!SV2.source || !SV2.peaks) return;
    const start = SV2.viewStart;
    const dir = path.join(require('os').tmpdir(), 'pivot');
    fs.mkdirSync(dir, { recursive: true });
    const wav = path.join(dir, 'vista_silencios.wav');
    sv2Els.play.disabled = true;
    try {
        if (SV2.audioStart !== start || !SV2.audio) {
            await new Promise((resolve, reject) => {
                const p = spawn(sv2FfmpegPath(), ['-hide_banner', '-nostdin', '-v', 'error', '-y', '-ss', String(start), '-t', String(SV2.VIEW),
                    '-i', SV2.source.path, '-vn', '-ac', '1', '-ar', '22050', wav], { windowsHide: true });
                p.on('error', reject);
                p.on('close', code => code === 0 ? resolve() : reject(new Error('FFmpeg no pudo preparar el fragmento')));
            });
            if (SV2.audio) SV2.audio.pause();
            SV2.audio = new Audio(require('url').pathToFileURL(wav).href + '?t=' + Date.now());
            SV2.audioStart = start;
        }
        SV2.audio.currentTime = 0;
        await SV2.audio.play();
        SV2.playing = true;
        sv2Els.play.classList.add('playing');
        sv2Els.play.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14"></rect><rect x="14" y="5" width="4" height="14"></rect></svg>';
        SV2.raf = requestAnimationFrame(sv2Tick);
    } catch (e) {
        sv2Els.stats.textContent = 'No se pudo reproducir el fragmento: ' + e.message;
    } finally {
        sv2Els.play.disabled = false;
    }
}

// ---------- Interacción ----------
function sv2CanvasY(e) {
    const r = sv2Els.canvas.getBoundingClientRect();
    return e.clientY - r.top;
}
function sv2YToDb(y) {
    const H = sv2Els.canvas.clientHeight, top = 6, h = H - top - 18;
    const frac = 1 - Math.max(0, Math.min(1, (y - top) / h));
    return SV2.DB_MIN + frac * (SV2.DB_MAX - SV2.DB_MIN);
}
sv2Els.canvas.addEventListener('mousedown', e => {
    if (!SV2.peaks) return;
    if (sv2Els.auto.checked) { sv2Els.auto.checked = false; } // arrastrar la línea pasa a modo manual
    SV2.dragThr = true;
    sv2Els.thr.value = Math.round(sv2YToDb(sv2CanvasY(e)));
    sv2Update();
});
window.addEventListener('mousemove', e => {
    if (!SV2.dragThr) return;
    sv2Els.thr.value = Math.round(sv2YToDb(sv2CanvasY(e)));
    sv2Update();
});
window.addEventListener('mouseup', () => { SV2.dragThr = false; });
sv2Els.canvas.addEventListener('wheel', e => {
    if (!SV2.peaks) return;
    e.preventDefault();
    const maxStart = Math.max(0, SV2.duration - SV2.VIEW);
    SV2.viewStart = Math.max(0, Math.min(maxStart, SV2.viewStart + (e.deltaY > 0 ? 2 : -2)));
    sv2StopAudio();
    sv2Update();
}, { passive: false });

['input', 'change'].forEach(ev => {
    [sv2Els.thr, sv2Els.min, sv2Els.pad, sv2Els.auto, sv2Els.precision, sv2Els.fillers, sv2Els.skip].forEach(el => el.addEventListener(ev, sv2Update));
});
// v1.1.0: precisión y muletillas se acoplan solo cuando el usuario cambia uno de ellos.
// Antes sv2Update() volvía a encender la precisión en cada cambio si muletillas estaba activo,
// así que era imposible apagarla y cada corrida transcribía con Whisper (lo más lento).
sv2Els.precision.addEventListener('change', () => { if (!sv2Els.precision.checked && sv2Els.fillers.checked) { sv2Els.fillers.checked = false; sv2Update(); } });
sv2Els.fillers.addEventListener('change', () => { if (sv2Els.fillers.checked && !sv2Els.precision.checked) { sv2Els.precision.checked = true; sv2Update(); } });
sv2Els.scrub.addEventListener('input', () => {
    const maxStart = Math.max(0, SV2.duration - SV2.VIEW);
    SV2.viewStart = (parseInt(sv2Els.scrub.value, 10) / 1000) * maxStart;
    sv2StopAudio();
    sv2Update();
});
sv2Els.play.addEventListener('click', sv2TogglePlay);
window.addEventListener('resize', () => { if (silenceModal.style.display === 'flex') sv2Redraw(); });

function openSilenceModal() {
    silenceModal.style.display = 'flex';
    sv2LoadSettings();
    sv2Update();
    sv2LoadSource().catch(e => { sv2Els.msg.textContent = 'Error: ' + e.message; });
}

closeSilenceModalBtn.addEventListener('click', () => {
    sv2StopAudio();
    silenceModal.style.display = 'none';
});

runSilenceBtn.addEventListener('click', () => {
    sv2StopAudio();
    silenceModal.style.display = 'none';
    const s = sv2Settings();
    const threshArg = sv2Els.auto.checked ? 'auto' : Math.round(parseFloat(sv2Els.thr.value));
    let extraArgs = '';
    if (sv2Els.precision.checked) extraArgs += ' --precision';
    if (sv2Els.fillers.checked) extraArgs += ' --muletillas';
    const actionBase = window.currentSilenceAction || '/action silencios_xml';
    promptInput.value = `${actionBase} --min_silence ${s.min.toFixed(3)} --thresh ${threshArg} --fps_padding ${s.padFrames}${extraArgs}`;
    handleSend();
});

sv2LoadSettings();


// Help Button JS Logic
document.addEventListener('DOMContentLoaded', () => {
    const helpFab = document.getElementById('help-fab');
    const helpMenu = document.getElementById('help-menu');
    if (helpFab && helpMenu) {
        helpFab.addEventListener('click', (e) => {
            e.stopPropagation();
            helpMenu.classList.toggle('show');
            document.getElementById('help-container').classList.toggle('show-overlay');
            const isMenuOpen = helpMenu.classList.contains('show');
            document.getElementById('help-icon-default').style.display = isMenuOpen ? 'none' : 'block';
            document.getElementById('help-icon-close').style.display = isMenuOpen ? 'block' : 'none';
        });

        document.addEventListener('click', (e) => {
            if (!helpMenu.contains(e.target) && !helpFab.contains(e.target)) {
                helpMenu.classList.remove('show');
                document.getElementById('help-container').classList.remove('show-overlay');
                document.getElementById('help-icon-default').style.display = 'block';
                document.getElementById('help-icon-close').style.display = 'none';
            }
        });

        const helpItems = helpMenu.querySelectorAll('.help-menu-item');
        helpItems.forEach(item => {
            item.addEventListener('click', () => {
                const tutorialType = item.getAttribute('data-tutorial');
                helpMenu.classList.remove('show');
                document.getElementById('help-container').classList.remove('show-overlay');
                document.getElementById('help-icon-default').style.display = 'block';
                document.getElementById('help-icon-close').style.display = 'none';
                
                // Add user question to chat
                let question = '';
                let answer = '';
                
                switch(tutorialType) {
                    case 'api':
                        question = '¿Cómo conectar una API de IA?';
                        answer = `🔌 ¿Cómo conectar una API de IA en tu editor de video IA?<br><br>Para activar las funciones más avanzadas de automatización en tu flujo de edicion de video, nuestro plugin necesita comunicarse con el "cerebro" de las mejores inteligencias artificiales del mercado. Al conectar tu propia clave API (API Key), conviertes este software en una potente Herramienta de IA que procesará tus contenidos al menor costo posible, directamente desde tu panel de Pivot AI de IA Video Pro.<br><br>🟢 1. API de OpenAI (ChatGPT)<br>Esta opción es excelente para la generación de guiones y la traducción ultra precisa de tus audios. Para obtener tu clave, inicia sesión en la Plataforma de desarrolladores de OpenAI (platform.openai.com), dirígete a la sección de "API Keys" en el panel lateral y haz clic en "Create new secret key".<br><br>👉 Para ver el tutorial paso a paso de OpenAI, presiona clic aquí:<br><a href="https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#chat-gpt" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#chat-gpt</a><br><br>🔵 2. API de Gemini (Google AI Studio)<br>La opción preferida para procesar grandes volúmenes de video de forma rápida y muy económica. Para conseguirla, entra en la consola oficial de Google AI Studio (aistudio.google.com) con tu cuenta de correo de Google, presiona el botón "Get API Key" en la parte superior izquierda y copia la clave generada.<br><br>👉 Para ver el tutorial paso a paso de Google Gemini, presiona clic aquí:<br><a href="https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#gemini" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#gemini</a><br><br>🟠 3. API de Claude (Anthropic)<br>La mejor IA para análisis de audio profundo y redacción con tono natural en tu plugin de premiere pro con IA. Para activarla, regístrate en la Consola de Anthropic (console.anthropic.com), ve a la pestaña "API Keys", genera una nueva llave secreta y pégala en el panel.<br><br>👉 Para ver el tutorial paso a paso de Claude Anthropic, presiona clic aquí:<br><a href="https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#claude" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/#claude</a><br><br>🎬 ¿Te perdiste en alguno de los pasos?<br>¿No sabes cómo cargar saldo a tus cuentas de API o tienes dudas de configuración? ¡No te preocupes! Hemos diseñado una guía detallada desde cero para principiantes.<br><br>En el siguiente enlace encontrarás el tutorial completo para conectar tu primera clave:<br><a href="https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/como-integrar-multiples-apis-de-ia/</a>`;
                        break;
                    case 'youtube':
                        question = '¿Cómo conectar mi canal de YouTube?';
                        answer = `📺 ¿Cómo conectar tu canal de YouTube en tu editor de video IA?<br><br>¡Sincroniza tus estadísticas nativas con tu Timeline! Al vincular tu canal, podrás ver el nombre de tu canal, tus videos cargados, tus Shorts, Lives y cantidad exacta de seguidores en tiempo real para usarlos como guía durante la edicion de video en tu Herramienta de IA preferida.<br><br>Sigue estos sencillos pasos técnicos para habilitar la conexión:<br><br>🔑 Paso 1: Configurar tu cuenta de desarrollador<br><br>Inicia sesión en la consola de Google Cloud (console.cloud.google.com) y crea un nuevo proyecto.<br><br>Ve a la biblioteca de servicios y busca y habilita estas dos APIs específicas: YouTube Data API v3 y YouTube Analytics API.<br><br>Configura la pantalla de consentimiento de OAuth para tu proyecto y añade tu cuenta de correo del canal como usuario de prueba.<br><br>🆔 Paso 2: Obtener tus IDs de usuario<br><br>Dirígete a la configuración avanzada de tu canal de YouTube para localizar y copiar tu ID de usuario de canal único.<br><br>🚀 Paso 3: Conexión en un solo clic<br><br>En la interfaz de tu panel Pivot AI de IA Video Pro, busca el popup de perfil de YouTube y haz clic en "Conectar".<br><br>Completa la autenticación segura iniciando sesión con la cuenta de Google que administra tu canal de YouTube ¡y listo! Tus métricas se importarán automáticamente.<br><br>👉 Para ver el tutorial completo paso a paso con capturas de pantalla, presiona clic aquí:<br><a href="https://pivotaistudio.com/conectar-tu-canal-de-youtube/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/conectar-tu-canal-de-youtube/</a>`;
                        break;
                    case 'analysis':
                        question = '¿Cómo funciona el análisis de audio o texto?';
                        answer = `🎙️ Análisis de Audio vs. Texto: ¿Cuál elegir en tu editor de video IA?<br><br>Nuestra Herramienta de IA te ofrece dos potentes métodos para analizar tus archivos y realizar automatizaciones en tu edicion de video. Ambos sistemas están integrados en Pivot AI de IA Video Pro, pero sus algoritmos trabajan de formas completamente distintas. Aquí te explicamos cuál debes seleccionar según las necesidades de tu proyecto:<br><br>🔊 1. Análisis basado en Audio (Precisión Acústica)<br>Este método procesa físicamente la onda sonora del clip para identificar variaciones de volumen, respiraciones y pausas dramáticas de los hablantes.<br><br>Ventaja: Es mucho más preciso al realizar los cortes en tu línea de tiempo, ya que es capaz de identificar silencios reales y separar los turnos de voz de forma orgánica.<br><br>Advertencia: Requiere un procesamiento matemático más pesado, por lo que el proceso es un poco más lento y demorado.<br><br>📝 2. Análisis basado en Texto / Transcripción (Velocidad Semántica)<br>Este sistema transcribe rápidamente la voz del video a texto y utiliza procesamiento de lenguaje natural para entender el contexto de las palabras y seleccionar ganchos lógicos.<br><br>Ventaja: Su velocidad de procesamiento es increíble, por lo que el resultado es mucho más rápido de obtener.<br><br>Advertencia: El resultado final es un poco más impreciso en los puntos exactos de corte. Debido a las limitaciones físicas del formato de texto, el algoritmo no es capaz de identificar los silencios o pausas por sí solo, lo que puede requerir que ajustes las palabras manualmente más adelante.<br><br>💡 Consejo de edición: Te recomendamos usar el Análisis de Audio para podcasts o entrevistas donde la sincronía y la naturalidad del ritmo sean vitales, y el Análisis de Texto para buscar ideas rápidas o estructurar borradores en tiempo récord.<br><br>Para ver más información ve a este link:<br><a href="https://pivotaistudio.com/analisis-por-audio-o-por-texto/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/analisis-por-audio-o-por-texto/</a>`;
                        break;
                    case 'strategy':
                        question = '¿Qué es el Sensor de estado?';
                        answer = `🟢🔴🟡 Sensor de funcionamiento: Diagnóstico y estado de tu plugin<br><br>Este botón de ayuda te explica cómo interpretar el sensor de funcionamiento, que actúa como un semáforo de conectividad en tiempo real para diagnosticar el estado del software.<br><br>El plugin de IA Video Pro funciona corriendo un miniservidor interno que da las instrucciones directamente a Premiere Pro, y se conecta con una clave API de IA (como la de Gemini, OpenAI o Claude) para dotar de inteligencia a Pivot AI. El sensor está ubicado estratégicamente arriba a la derecha, justo al lado derecho del menú de ayuda.<br><br>El sensor puede mostrar uno de los siguientes tres colores:<br><br>🔴 Color Rojo (Fallo Crítico):<br>Aparece cuando ambas conexiones fallan. Esto significa que ni el miniservidor interno del plugin está corriendo ni se ha detectado una clave API de IA válida.<br><br>🟡 Color Amarillo (Conexión Parcial):<br>Aparece cuando solo uno de los dos servicios está fallando (ya sea el miniservidor o la clave de la API).<br><br>Tip de uso: Si colocas el cursor del mouse sobre el sensor amarillo (hover), se desplegará una etiqueta flotante que te mostrará cuál de los dos elementos está caído para que puedas solucionarlo rápidamente.<br><br>🟢 Color Verde (Operatividad Total):<br>Aparece cuando todo corre perfectamente. Significa que tanto el miniservidor interno de comunicación como la API de IA (como Gemini) están validados, activos y listos para ejecutar tus comandos de edicion de video automatizados.<br><br>para más información ve al siguiente link:<br><a href="https://pivotaistudio.com/sensor-de-funcionamiento/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/sensor-de-funcionamiento/</a>`;
                        break;
                    case 'support':
                        question = '¿Cómo contactar con soporte?';
                        answer = `💬 Contactar con soporte: ¿Necesitas ayuda personalizada?<br><br>¡No estás solo! Si experimentas problemas técnicos con la instalación, la ejecución del servidor o la configuración de tus credenciales en tu editor de video IA, nuestro equipo de soporte técnico está disponible para ayudarte a resolver cualquier inconveniente rápidamente.<br><br>Antes de ponerte en contacto, te recomendamos verificar el color del Sensor de funcionamiento en la esquina superior derecha, ya que nos ayudará a diagnosticar tu caso de forma mucho más ágil.<br><br>Tienes a tu disposición los siguientes canales oficiales de asistencia:<br><br>✉️ 1. Soporte vía Correo Electrónico<br>Escríbenos directamente detallando tu problema, si es posible adjuntando capturas de pantalla o el código de error que muestra el panel. Respondemos en menos de 24 horas hábiles.<br><br>👉 Para enviarnos un mensaje de soporte técnico directo, presiona clic aquí:<br><a href="https://pivotaistudio.com/contacto/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/contacto/</a><br><br>💬 2. Chat de Soporte en Vivo<br>Si cuentas con una suscripción activa de IA Video Pro, tienes acceso prioritario a nuestro chat en vivo con técnicos especializados para resolver problemas del panel Pivot AI en tiempo real.<br><br>👉 Para iniciar una conversación de chat inmediata, presiona clic aquí:<br><a href="https://pivotaistudio.com/contacto/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/contacto/</a><br><br>👥 3. Comunidad Oficial de Creadores<br>Únete a nuestro servidor de Discord para compartir tus flujos de trabajo de edicion de video, descargar scripts creados por otros editores y recibir ayuda colaborativa de la comunidad.<br><br>👉 Para unirte gratis a nuestra comunidad de Discord, presiona clic aquí:<br><a href="https://pivotaistudio.com/contacto/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/contacto/</a><br><br>🎬 ¿Buscas una solución rápida por tu cuenta?<br>Contamos con una base de conocimientos interactiva que responde al 95% de las preguntas frecuentes de instalación y configuración de nuestra Herramienta de IA.<br><br>En el siguiente enlace encontrarás todos nuestros manuales y videos de resolución de problemas:<br><a href="https://pivotaistudio.com/contacto/" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">https://pivotaistudio.com/contacto/</a>`;
                        break;
                }
                
                // Add messages directly to the chat
                if (typeof addMessage === 'function') {
                    addMessage(question, 'user');
                    setTimeout(() => {
                        addMessage(answer, 'ai', true);
                    }, 500);
                }
            });
        });
    }
});




// ====== UI LOGIC FOR CHAT / RECURSOS ======
document.addEventListener('DOMContentLoaded', () => {
    const modeSelect = document.getElementById('mode-select');
    const typeWrapper = document.getElementById('type-wrapper');
    const ratioWrapper = document.getElementById('ratio-wrapper');
    const resolutionWrapper = document.getElementById('resolution-wrapper');
    const typeSelect = document.getElementById('type-select');
    const ratioSelect = document.getElementById('ratio-select');
    const resolutionSelect = document.getElementById('resolution-select');

    window.updateDropdowns = updateDropdowns;
    function updateDropdowns() {
        if (!modeSelect) return;
        
        const cameraWrapper = document.getElementById('camera-wrapper');
        const lensWrapper = document.getElementById('lens-wrapper');
        const focalWrapper = document.getElementById('focal-wrapper');
        const apertureWrapper = document.getElementById('aperture-wrapper');
        
        if (modeSelect.value === 'chat') {
            typeWrapper.style.display = 'none';
            ratioWrapper.style.display = 'none';
            resolutionWrapper.style.display = 'none';
            const labPanel = document.getElementById('lab-panel');
            if (labPanel) labPanel.style.display = 'none';
        } else {
            typeWrapper.style.display = 'inline-block';
            ratioWrapper.style.display = 'inline-block';
            resolutionWrapper.style.display = 'inline-block';

            const currentType = typeSelect.value;
            if (window.isLaboratorioActive) {
                typeSelect.innerHTML = `
                    <option value="imagen">Imagen</option>
                    <option value="video">Video</option>
                `;
                if (currentType === 'audio') {
                    typeSelect.value = 'imagen';
                } else {
                    typeSelect.value = currentType;
                }
            } else {
                typeSelect.innerHTML = `
                    <option value="imagen">Imagen</option>
                    <option value="video">Video</option>
                    <option value="audio">Audio</option>
                `;
                if (currentType) {
                    typeSelect.value = currentType;
                }
            }

            if (window.isLaboratorioActive && typeSelect.value !== 'audio') {
                const labPanel = document.getElementById('lab-panel');
                if (labPanel) labPanel.style.display = 'block';
            } else {
                const labPanel = document.getElementById('lab-panel');
                if (labPanel) labPanel.style.display = 'none';
            }

            if (typeSelect.value === 'audio') {
                ratioSelect.innerHTML = `
                    <option value="femenina" selected>Femenina</option>
                    <option value="masculina">Masculina</option>
                `;
                resolutionSelect.innerHTML = `
                    <option value="conversacion" selected>Conversación</option>
                    <option value="narracion">Narración</option>
                    <option value="personaje">Personaje</option>
                    <option value="redes sociales">Redes Sociales</option>
                    <option value="educativo">Educativo</option>
                    <option value="anuncio">Anuncio</option>
                    <option value="entretenimiento">Entretenimiento</option>
                `;
            } else {
                ratioSelect.innerHTML = `
                    <option value="16:9" selected>16:9</option>
                    <option value="9:16">9:16</option>
                    <option value="1:1">1:1</option>
                `;
                resolutionSelect.innerHTML = `
                    <option value="720p">720p</option>
                    <option value="1080p" selected>1080p</option>
                    <option value="2K">2K</option>
                    <option value="4K">4K</option>
                `;
            }
        }
    }

    if (modeSelect) modeSelect.addEventListener('change', updateDropdowns);
    if (typeSelect) typeSelect.addEventListener('change', updateDropdowns);
    
    // Configuración del botón Laboratorio
    window.isLaboratorioActive = false;
    const btnLaboratorio = document.getElementById('btn-laboratorio');
    if (btnLaboratorio) {
        btnLaboratorio.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (btnLaboratorio.getAttribute('data-locked') === 'true') {
                showLicensePopup('El Laboratorio IA requiere una licencia activa. Ingresa tu clave para desbloquearlo.');
                return;
            }
            window.isLaboratorioActive = !window.isLaboratorioActive;
            
            if (window.isLaboratorioActive) {
                btnLaboratorio.innerHTML = '<div style="display:flex; align-items:center; gap:8px;"><span class="lab2-btn-ico"></span> Laboratorio IA <div class="lab-switch on"></div></div>';
                btnLaboratorio.style.boxShadow = '0 0 10px rgba(167, 139, 250, 0.8)';
                if (modeSelect) {
                    modeSelect.value = 'recursos';
                    updateDropdowns();
                }
            } else {
                btnLaboratorio.innerHTML = '<div style="display:flex; align-items:center; gap:8px;"><span class="lab2-btn-ico"></span> Laboratorio IA <div class="lab-switch"></div></div>';
                btnLaboratorio.style.boxShadow = 'none';
                if (modeSelect) {
                    modeSelect.value = 'chat';
                    updateDropdowns();
                }
            }
        });
    }

    // Init state
    updateDropdowns();

    // ====== SETUP LAB SLIDERS ======
    const labOptions = {
        camera: [
            { val: "Modular 8K Digital", text: "Modular 8K Digital", sub: "DIGITAL", icon: "🎥" },
            { val: "35mm Film Camera", text: "35mm Film Camera", sub: "ANALOG", icon: "🎞️" },
            { val: "65mm IMAX", text: "65mm IMAX", sub: "CINEMA", icon: "🎬" },
            { val: "DSLR Full Frame", text: "DSLR Full Frame", sub: "PHOTO", icon: "📷" },
            { val: "Drone Camera", text: "Drone Camera", sub: "AERIAL", icon: "🚁" },
            { val: "Action Camera", text: "Action Camera", sub: "ACTION", icon: "🏃" },
            { val: "VHS Camcorder", text: "VHS Camcorder", sub: "RETRO", icon: "📼" }
        ],
        lens: [
            { val: "Warm Cinema Prime", text: "Warm Cinema Prime", sub: "SPHERICAL", icon: "🔍" },
            { val: "Anamorphic Lens", text: "Anamorphic Lens", sub: "ANAMORPHIC", icon: "👁️" },
            { val: "Vintage Lens", text: "Vintage Lens", sub: "CLASSIC", icon: "📻" },
            { val: "Macro Lens", text: "Macro Lens", sub: "CLOSE-UP", icon: "🔬" },
            { val: "Fisheye Lens", text: "Fisheye Lens", sub: "WIDE", icon: "🐟" },
            { val: "Telephoto Lens", text: "Telephoto Lens", sub: "ZOOM", icon: "🔭" }
        ],
        focal: [
            { val: "14mm", huge: "14", sub: "mm" },
            { val: "24mm", huge: "24", sub: "mm" },
            { val: "35mm", huge: "35", sub: "mm" },
            { val: "50mm", huge: "50", sub: "mm" },
            { val: "85mm", huge: "85", sub: "mm" },
            { val: "135mm", huge: "135", sub: "mm" },
            { val: "200mm", huge: "200", sub: "mm" }
        ],
        aperture: [
            { val: "f/1.2", text: "f/1.2", icon: "⭕" },
            { val: "f/1.4", text: "f/1.4", icon: "⭕" },
            { val: "f/2.8", text: "f/2.8", icon: "⭕" },
            { val: "f/4", text: "f/4", icon: "⭕" },
            { val: "f/5.6", text: "f/5.6", icon: "⭕" },
            { val: "f/8", text: "f/8", icon: "⭕" },
            { val: "f/11", text: "f/11", icon: "⭕" },
            { val: "f/16", text: "f/16", icon: "⭕" }
        ]
    };

    function populateSlider(id, items) {
        const slider = document.getElementById(id);
        if (!slider) return;
        
        let html = '';
        items.forEach(item => {
            html += `<div class="lab-option" data-value="${item.val}">`;
            if (item.huge) {
                html += `<div class="lab-huge">${item.huge}</div>`;
                if (item.sub) html += `<div class="lab-sub">${item.sub}</div>`;
            } else {
                if (item.icon) html += `<div class="lab-icon">${item.icon}</div>`;
                if (item.sub) html += `<div class="lab-sub">${item.sub}</div>`;
                if (item.text) html += `<div class="lab-text">${item.text}</div>`;
            }
            html += `</div>`;
        });
        
        // Añadir una barra de selección en el slider
        html += `<div class="lab-selection-bar"></div>`;
        
        slider.innerHTML = html;
        
        // Intersection Observer para detectar el elemento activo
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    // Remover active de los hermanos
                    Array.from(slider.querySelectorAll('.lab-option')).forEach(opt => opt.classList.remove('active'));
                    entry.target.classList.add('active');
                    slider.setAttribute('data-value', entry.target.getAttribute('data-value'));
                }
            });
        }, {
            root: slider,
            rootMargin: '-50% 0px -50% 0px', // Detect exactly center
            threshold: 0
        });
        
        slider.querySelectorAll('.lab-option').forEach(opt => observer.observe(opt));
    }

    populateSlider('lab-camera', labOptions.camera);
    populateSlider('lab-lens', labOptions.lens);
    populateSlider('lab-focal', labOptions.focal);
    populateSlider('lab-aperture', labOptions.aperture);

    // Botón cerrar lab-panel eliminado por solicitud del usuario
});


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


// ========== ESTRATEGIA IA v1.1.0 (une Estrategia IA y Estrategia de YouTube) ==========
const STRAT_REMOVE_JSX = "(function(){var s=app.project.activeSequence;if(!s)return JSON.stringify({error:'No hay secuencia activa.'});var ms=s.markers,del=[],m=ms.getFirstMarker();while(m){if(String(m.name||'').indexOf('(Pivot)')===0)del.push(m);m=ms.getNextMarker(m);}for(var i=0;i<del.length;i++){ms.deleteMarker(del[i]);}return JSON.stringify({success:true,removed:del.length});})()";

function stratJump(sec) {
    const ticks = String(Math.round(Math.max(0, Number(sec) || 0) * 254016000000));
    csInterface.evalScript(`(function(){var s=app.project.activeSequence;if(!s)return 'no';s.setPlayerPosition('${ticks}');return 'ok';})()`, () => {});
}

(function () {
    const modal = document.getElementById('strat-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'stratForm';
    let mode = 'director';
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const tipos = () => Array.from(modal.querySelectorAll('#st-tipos button.on')).map(b => b.getAttribute('data-v'));
    const ytCreds = () => ({ key: localStorage.getItem('youtubeAPI') || '', channel: localStorage.getItem('youtubeChannel') || '' });
    function setMode(m) {
        mode = m;
        modal.querySelectorAll('.st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === m));
        const show = (id, on) => { $(id).style.display = on ? '' : 'none'; };
        show('st-sec-tipos', m === 'director');
        show('st-sec-estilo', m === 'director');
        show('st-sec-marcas', m === 'director' || m === 'retencion');
        show('st-sec-ideas', m === 'ideas');
        show('st-sec-audio', m !== 'ideas');
        const yt = m === 'retencion' || m === 'ideas';
        const c = ytCreds();
        const hint = $('st-yt-hint');
        hint.style.display = yt ? '' : 'none';
        hint.classList.toggle('warn', yt && !(c.key && c.channel));
        hint.textContent = !yt ? '' : (c.key && c.channel)
            ? (m === 'retencion' ? 'Usa tus videos más vistos. Si conectaste YouTube Analytics en el panel del canal, también su retención real.' : 'Usa tus últimos 50 videos: los más vistos, los que crecen más rápido y los que menos funcionaron.')
            : 'Necesita tu YouTube API Key y tu Channel ID en Ajustes API.';
    }
    function save() {
        try {
            localStorage.setItem(STORE, JSON.stringify({ mode, tipos: tipos(), cantidad: segVal('cantidad'), reemplazar: segVal('reemplazar'),
                formato: segVal('formato'), cantidad_ideas: segVal('cantidad_ideas'), pistas: segVal('pistas'),
                tr: $('st-tr').value, estilo: $('st-estilo').value, tema: $('st-tema').value }));
        } catch (e) {}
    }
    function load() {
        try {
            const s = JSON.parse(localStorage.getItem(STORE) || '{}');
            if (Array.isArray(s.tipos) && s.tipos.length) modal.querySelectorAll('#st-tipos button').forEach(b => b.classList.toggle('on', s.tipos.includes(b.getAttribute('data-v'))));
            ['cantidad', 'reemplazar', 'formato', 'cantidad_ideas', 'pistas'].forEach(k => { if (s[k]) setSeg(k, s[k]); });
            if (s.tr) $('st-tr').value = s.tr;
            if (s.estilo !== undefined) $('st-estilo').value = s.estilo;
            if (s.tema !== undefined) $('st-tema').value = s.tema;
            return s.mode || 'director';
        } catch (e) { return 'director'; }
    }
    $('st-modes').addEventListener('click', e => { const b = e.target.closest('.st-mode'); if (b) { setMode(b.getAttribute('data-v')); save(); } });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v')); save();
    }));
    $('st-tipos').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { b.classList.toggle('on'); save(); } });
    ['st-tr', 'st-estilo', 'st-tema'].forEach(id => $(id).addEventListener('change', save));
    $('st-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    window.openStratModal = function (preset) {
        const saved = load();
        setMode(preset || saved);
        modal.style.display = 'flex';
    };

    $('st-run').addEventListener('click', () => {
        const c = ytCreds();
        if ((mode === 'retencion' || mode === 'ideas') && !(c.key && c.channel)) {
            $('st-yt-hint').classList.add('rl-warn'); setTimeout(() => $('st-yt-hint').classList.remove('rl-warn'), 900); return;
        }
        if (mode === 'director' && !tipos().length) {
            $('st-tipos').classList.add('rl-warn'); setTimeout(() => $('st-tipos').classList.remove('rl-warn'), 900); return;
        }
        const opts = {
            modo: mode, tipos: tipos(), cantidad: segVal('cantidad'), reemplazar: segVal('reemplazar') !== 'no',
            formato: segVal('formato'), cantidad_ideas: parseInt(segVal('cantidad_ideas'), 10) || 5, tema: $('st-tema').value.trim(),
            estilo: $('st-estilo').value.trim(), pistas: segVal('pistas'), transcripcion: $('st-tr').value
        };
        if (mode === 'retencion' || mode === 'ideas') { opts.yt_key = c.key; opts.yt_channel = c.channel; }
        const labels = { director: '🎬 Director de edición', retencion: '📈 Retención con tu canal', ideas: '💡 Ideas para tu canal', gancho: '🪝 Revisión del gancho' };
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `estrategia_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action estrategia_v2 @file:' + tmpFile;
            handleSend(`✨ Estrategia IA · ${labels[mode]}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar la estrategia: ${err.message}`, 'ai');
        }
    });
})();

function stratList(title, items, cls) {
    const box = kitEl('div', 'content-section');
    const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', title));
    box.appendChild(sh);
    const ul = kitEl('ul', 'st-list' + (cls ? ' ' + cls : ''));
    items.forEach(x => ul.appendChild(kitEl('li', '', x)));
    box.appendChild(ul);
    return box;
}

function renderStratCards(res) {
    if (!res || !res.mode) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `✨ ${res.title} · ${res.name || ''}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.engine].filter(Boolean).join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');

    if (res.mode === 'gancho' && res.score != null) {
        const sc = kitEl('div', 'st-score');
        const n = kitEl('div', 'st-score-num ' + (res.score >= 8 ? 'good' : res.score >= 5 ? 'mid' : 'bad'), `${res.score}/10`);
        sc.appendChild(n);
        sc.appendChild(kitEl('div', 'st-score-txt', res.verdict || ''));
        body.appendChild(sc);
    }
    if (res.summary) body.appendChild(kitEl('div', 'kit-summary', res.summary));
    if (res.data_note) body.appendChild(kitEl('div', 'kit-note st-data', res.data_note));
    if ((res.insights || []).length) body.appendChild(stratList('LO QUE RETIENE A TU AUDIENCIA', res.insights));

    if ((res.markers || []).length && res.mode !== 'gancho') {
        const box = kitEl('div', 'content-section');
        const sh = kitEl('div', 'content-section-header');
        sh.appendChild(kitEl('span', '', `${res.markers.length} MARCADORES EN TU SECUENCIA · CLIC EN EL MINUTO PARA IR`));
        const acts = kitEl('div', 'kit-head-actions');
        const cp = kitEl('button', 'content-copy-btn', '📋 Copiar');
        cp.onclick = () => kitCopy(res.markers.map(m => `[${m.clock}] ${m.label}: ${m.title}\n   ${m.comment}`).join('\n'), cp);
        const rm = kitEl('button', 'content-copy-btn', '🗑️ Quitar marcadores');
        rm.title = 'Borra de la secuencia activa solo los marcadores creados por Pivot';
        rm.onclick = () => csInterface.evalScript(STRAT_REMOVE_JSX, r => {
            let d = {}; try { d = JSON.parse(r); } catch (e) {}
            rm.textContent = d.error ? '⚠️ ' + d.error : `✅ ${d.removed || 0} quitados`;
        });
        acts.appendChild(cp); acts.appendChild(rm); sh.appendChild(acts);
        box.appendChild(sh);
        res.markers.forEach(m => {
            const row = kitEl('div', 'st-marker');
            const t = kitEl('button', 'st-time', m.clock);
            t.title = 'Ir a este momento en Premiere';
            t.onclick = () => stratJump(m.time);
            row.appendChild(t);
            const txt = kitEl('div', 'st-marker-text');
            const top = kitEl('div', 'st-marker-top');
            top.appendChild(kitEl('span', `st-badge st-c${m.color}`, `${m.emoji} ${m.label}`));
            top.appendChild(kitEl('b', '', m.title));
            txt.appendChild(top);
            if (m.comment) txt.appendChild(kitEl('div', 'kit-clip-why', m.comment));
            row.appendChild(txt);
            box.appendChild(row);
        });
        body.appendChild(box);
    }

    if (res.mode === 'gancho') {
        if ((res.opening || []).length) {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', 'ASÍ EMPIEZA TU VIDEO'));
            box.appendChild(sh);
            res.opening.forEach(l => {
                const row = kitEl('div', 'st-marker');
                const t = kitEl('button', 'st-time', l.clock); t.onclick = () => stratJump(l.time);
                row.appendChild(t); row.appendChild(kitEl('div', 'st-marker-text', l.text));
                box.appendChild(row);
            });
            body.appendChild(box);
        }
        if ((res.strengths || []).length) body.appendChild(stratList('LO QUE FUNCIONA', res.strengths, 'good'));
        if ((res.problems || []).length) body.appendChild(stratList('LO QUE FALLA', res.problems, 'bad'));
        (res.alternatives || []).forEach((a, i) => {
            const box = kitEl('div', 'content-section');
            const sh = kitEl('div', 'content-section-header'); sh.appendChild(kitEl('span', '', `GANCHO ALTERNATIVO ${i + 1}`));
            const cp = kitEl('button', 'content-copy-btn', '📋 Copiar'); cp.onclick = () => kitCopy(a.hook, cp);
            sh.appendChild(cp); box.appendChild(sh);
            const c = kitEl('div', 'content-section-content');
            c.appendChild(kitEl('b', '', a.hook));
            if (a.how) c.appendChild(kitEl('div', 'kit-clip-why', '🎬 ' + a.how));
            if (a.why) c.appendChild(kitEl('div', 'kit-clip-why', '💡 ' + a.why));
            box.appendChild(c); body.appendChild(box);
        });
        if ((res.tips || []).length) body.appendChild(stratList('CONSEJOS PARA EL INICIO', res.tips));
    }

    if (res.mode === 'ideas') {
        (res.ideas || []).forEach((it, i) => {
            const box = kitEl('div', 'st-idea');
            const top = kitEl('div', 'st-marker-top');
            top.appendChild(kitEl('span', 'st-badge st-c6', `${i + 1} · ${it.format || 'Video'}`));
            if (it.difficulty) top.appendChild(kitEl('span', 'kit-meta', `dificultad ${it.difficulty}`));
            const cp = kitEl('button', 'content-copy-btn', '📋');
            cp.title = 'Copiar idea';
            cp.onclick = () => kitCopy(`${it.title}\nMiniatura: ${it.thumbnail}\nGancho: ${it.hook}\nPor qué: ${it.why}`, cp);
            top.appendChild(cp);
            box.appendChild(top);
            box.appendChild(kitEl('div', 'st-idea-title', it.title));
            if (it.thumbnail) box.appendChild(kitEl('div', 'kit-clip-why', '🖼️ ' + it.thumbnail));
            if (it.hook) box.appendChild(kitEl('div', 'kit-clip-why', '🪝 ' + it.hook));
            if (it.why) box.appendChild(kitEl('div', 'kit-clip-why', '📈 ' + it.why));
            body.appendChild(box);
        });
    }

    if (res.txt) {
        const foot = kitEl('div', 'kit-foot');
        foot.appendChild(kitEl('span', 'kit-path', '💾 ' + res.txt));
        const open = kitEl('button', 'content-copy-btn', '📂 Abrir carpeta');
        open.onclick = () => {
            try {
                const cp = require('child_process');
                const p = String(res.txt).replace(/"/g, '');
                if (process.platform === 'win32') cp.exec(`explorer /select,"${p}"`);
                else cp.spawn('open', ['-R', p]);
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
        // v1.1.0: ventana con el recuadro de selección centrado exactamente sobre la rueda
        const win = document.createElement('div');
        win.className = 'lab2-win';
        win.appendChild(slider);
        wheel.appendChild(win);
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


// ========== MULTICÁMARA IA v1.1.0 (une Multicámara Auto. y Testimonio Auto.) ==========
(function () {
    const modal = document.getElementById('multicam-modal');
    if (!modal) return;
    const $ = id => document.getElementById(id);
    const STORE = 'multicamForm';
    let mode = 'conversacion';
    let tracks = { name: '', video: [], audio: [], ok: false };
    let csvText = '', csvName = '';
    let st = {};
    try { st = JSON.parse(localStorage.getItem(STORE) || '{}'); } catch (e) { st = {}; }
    const segVal = name => { const b = modal.querySelector(`.rl-seg[data-name="${name}"] button.on`); return b ? b.getAttribute('data-v') : ''; };
    const setSeg = (name, v) => {
        const seg = modal.querySelector(`.rl-seg[data-name="${name}"]`);
        const btn = seg && seg.querySelector(`button[data-v="${v}"]`);
        if (btn) seg.querySelectorAll('button').forEach(b => b.classList.toggle('on', b === btn));
    };
    const multiVals = name => Array.from(modal.querySelectorAll(`.rl-seg[data-multi="${name}"] button.on`)).map(b => b.getAttribute('data-v'));
    const SEG_NAMES = Array.from(modal.querySelectorAll('.rl-seg[data-name]')).map(s => s.getAttribute('data-name'));
    const RITMO_HINT = {
        conversacion: { tranquilo: 'Planos de al menos 2.5 s; varía después de 25 s.', normal: 'Planos de al menos 1.8 s; varía después de 14 s.', dinamico: 'Planos de al menos 1.2 s; varía después de 8 s.' },
        una_persona: { tranquilo: 'Cambia de ángulo cada 10-18 s.', normal: 'Cambia de ángulo cada 6-12 s.', dinamico: 'Cambia de ángulo cada 3-7 s.' }
    };
    const SRC_HINT = {
        microfonos: 'Gratis e instantáneo: usa el volumen de la pista de cada persona. Ideal si cada uno tiene su micrófono.',
        ia: 'Para un solo micrófono: Gemini escucha el audio y reconoce las voces (necesita la llave de Gemini).',
        csv: 'En Premiere: Texto > Transcripción > Exportar a CSV, con los oradores identificados.'
    };

    function save() {
        try {
            const s = Object.assign({}, st, { mode, wide: $('mc-wide').value, uso: multiVals('general_uso') });
            SEG_NAMES.forEach(k => { s[k] = segVal(k); });
            st = s;
            localStorage.setItem(STORE, JSON.stringify(s));
        } catch (e) {}
    }
    function vOptions(sel, withNone, noneLabel) {
        sel.innerHTML = '';
        if (withNone) { const o = document.createElement('option'); o.value = '0'; o.textContent = noneLabel; sel.appendChild(o); }
        tracks.video.forEach(t => {
            const o = document.createElement('option');
            o.value = String(t.i);
            o.textContent = `V${t.i}${t.name && t.name !== 'Video ' + t.i ? ' · ' + t.name : ''}${t.clips ? '' : ' (vacía)'}`;
            sel.appendChild(o);
        });
    }
    const cams = () => tracks.video.filter(t => t.cov >= 50).map(t => t.i);
    const voiceTracks = () => { const a = tracks.audio.filter(t => t.clips > 0); return a.length ? a : tracks.audio; };
    function rowKeys() {
        if (mode === 'una_persona') return [];
        if (segVal('fuente') === 'microfonos') return voiceTracks().map(t => ({ key: String(t.i), label: `🎚️ A${t.i}`, sub: t.name && t.name !== 'Audio ' + t.i ? t.name : '' }));
        const n = parseInt(segVal('personas'), 10) || 2;
        return Array.from({ length: n }, (_, k) => ({ key: String(k + 1), label: `👤 Persona ${k + 1}`, sub: '' }));
    }
    function defaultMap(keys) {
        const c = cams().length ? cams() : tracks.video.map(t => t.i);
        const m = {};
        keys.forEach((k, idx) => { m[k.key] = c[idx] || 0; });
        return m;
    }
    function buildMap() {
        const box = $('mc-map');
        box.innerHTML = '';
        if (!tracks.video.length) {
            box.appendChild(kitEl('div', 'mc-empty', tracks.ok ? 'Tu secuencia no tiene pistas de video.' : 'Abre la secuencia con tus cámaras en Premiere y pulsa ↻ Leer secuencia. Cada cámara va en su propia pista de video (V1, V2, V3...), sincronizadas.'));
            $('mc-wide').innerHTML = '<option value="0">Ninguno</option>';
            return;
        }
        const wideSel = $('mc-wide');
        const prevWide = wideSel.value || st.wide;
        vOptions(wideSel, true, 'Ninguno');
        if (mode === 'una_persona') {
            $('mc-map-title').textContent = 'Cámaras que se alternan';
            const saved = (st.camsSolo || []).filter(v => tracks.video.some(t => t.i === v));
            const on = saved.length ? saved : (cams().length ? cams() : tracks.video.map(t => t.i));
            const wrap = kitEl('div', 'rl-seg rl-multi mc-cams');
            tracks.video.forEach(t => {
                const b = kitEl('button', on.includes(t.i) ? 'on' : '', `🎥 V${t.i}${t.name && t.name !== 'Video ' + t.i ? ' · ' + t.name : ''}`);
                b.type = 'button';
                b.setAttribute('data-v', String(t.i));
                b.onclick = () => { b.classList.toggle('on'); st.camsSolo = Array.from(wrap.querySelectorAll('button.on')).map(x => parseInt(x.getAttribute('data-v'), 10)); save(); };
                wrap.appendChild(b);
            });
            box.appendChild(wrap);
        } else {
            const src = segVal('fuente');
            $('mc-map-title').textContent = src === 'microfonos' ? 'Micrófono de cada persona → su cámara' : 'Cámara de cada persona';
            const keys = rowKeys();
            const memKey = 'map_' + (src === 'microfonos' ? 'mics' : 'people');
            const saved = st[memKey] || {};
            const def = defaultMap(keys);
            keys.forEach(k => {
                const row = kitEl('div', 'mc-row');
                const name = kitEl('div', 'mc-row-name', k.label);
                if (k.sub) name.appendChild(kitEl('small', '', k.sub));
                row.appendChild(name);
                const sel = document.createElement('select');
                vOptions(sel, true, src === 'microfonos' ? 'No es una persona' : 'Sin cámara (plano general)');
                const v = saved[k.key] !== undefined && (saved[k.key] === 0 || tracks.video.some(t => t.i === saved[k.key])) ? saved[k.key] : def[k.key];
                sel.value = String(v || 0);
                sel.setAttribute('data-key', k.key);
                sel.onchange = () => { st[memKey] = Object.assign({}, st[memKey] || {}, { [k.key]: parseInt(sel.value, 10) }); save(); };
                row.appendChild(sel);
                box.appendChild(row);
            });
        }
        // plano general: lo guardado, o la cámara que sobra
        let w = prevWide && tracks.video.some(t => String(t.i) === String(prevWide)) ? String(prevWide) : '';
        if (!w && st.wide === undefined) {
            const used = mode === 'una_persona' ? [] : Array.from(box.querySelectorAll('select')).map(s => parseInt(s.value, 10));
            const extra = cams().filter(c => !used.includes(c));
            w = mode === 'conversacion' && extra.length ? String(extra[0]) : '0';
        }
        wideSel.value = w || '0';
    }
    function refreshUI() {
        const src = segVal('fuente');
        modal.querySelectorAll('#mc-modes .st-mode').forEach(b => b.classList.toggle('on', b.getAttribute('data-v') === mode));
        modal.querySelectorAll('[data-modes]').forEach(el => {
            let show = el.getAttribute('data-modes').split(' ').includes(mode);
            if (show && el.hasAttribute('data-src')) show = el.getAttribute('data-src').split(' ').includes(src);
            el.style.display = show ? '' : 'none';
        });
        $('mc-src-hint').textContent = SRC_HINT[src] || '';
        $('mc-ritmo-hint').textContent = (RITMO_HINT[mode] || {})[segVal('ritmo')] || '';
        $('mc-csv').textContent = csvName ? `📄 ${csvName} (cambiar)` : '📄 Elegir transcripción (.csv o .txt exportada de Premiere con oradores)';
        buildMap();
    }
    function readTracks(done) {
        $('mc-seq-info').textContent = 'Leyendo la secuencia...';
        const code = "(function(){var s=app.project.activeSequence;if(!s)return 'NOSEQ';var end=parseFloat(s.end)/254016000000;var out=[];" +
            "function rd(col,tag){for(var i=0;i<col.numTracks;i++){var t=col[i],n=t.clips.numItems,cov=0;for(var j=0;j<n;j++){var c=t.clips[j];cov+=c.end.seconds-c.start.seconds;}" +
            "out.push(tag+'|'+(i+1)+'|'+String(t.name).replace(/[|;]/g,' ')+'|'+n+'|'+(end>0?Math.round(100*cov/end):0));}}" +
            "rd(s.videoTracks,'V');rd(s.audioTracks,'A');return String(s.name).replace(/[|;]/g,' ')+';;'+out.join(';');})()";
        try {
            csInterface.evalScript(code, res => {
                tracks = { name: '', video: [], audio: [], ok: false };
                if (res && res !== 'NOSEQ' && res.indexOf(';;') >= 0 && res.indexOf('EvalScript error') < 0) {
                    const parts = res.split(';;');
                    tracks.name = parts[0];
                    tracks.ok = true;
                    (parts[1] || '').split(';').forEach(r => {
                        const f = r.split('|');
                        if (f.length < 5) return;
                        const t = { i: parseInt(f[1], 10), name: f[2], clips: parseInt(f[3], 10) || 0, cov: Math.min(100, parseInt(f[4], 10) || 0) };
                        (f[0] === 'V' ? tracks.video : tracks.audio).push(t);
                    });
                    const nv = tracks.video.filter(t => t.clips).length, na = tracks.audio.filter(t => t.clips).length;
                    $('mc-seq-info').textContent = `Secuencia "${tracks.name}": ${nv} pista(s) de video y ${na} de audio con clips. Cada cámara debe estar en su propia pista, sincronizada.`;
                } else {
                    $('mc-seq-info').textContent = res === 'NOSEQ' ? 'No hay una secuencia abierta en Premiere.' : 'No pude leer la secuencia.';
                }
                refreshUI();
                if (done) done();
            });
        } catch (e) {
            $('mc-seq-info').textContent = 'No pude leer la secuencia.';
            refreshUI();
        }
    }

    $('mc-modes').addEventListener('click', e => {
        const b = e.target.closest('.st-mode'); if (!b) return;
        mode = b.getAttribute('data-v');
        save(); refreshUI();
    });
    modal.querySelectorAll('.rl-seg[data-name]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        setSeg(seg.getAttribute('data-name'), b.getAttribute('data-v'));
        save(); refreshUI();
    }));
    modal.querySelectorAll('.rl-seg[data-multi]').forEach(seg => seg.addEventListener('click', e => {
        const b = e.target.closest('button'); if (!b) return;
        b.classList.toggle('on'); save();
    }));
    $('mc-wide').addEventListener('change', save);
    $('mc-refresh').addEventListener('click', () => readTracks());
    $('mc-csv').addEventListener('click', () => {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.csv,.txt';
        input.onchange = ev => {
            const file = ev.target.files[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = r => {
                csvText = String(r.target.result || '');
                csvName = file.name;
                const spk = {};
                (csvText.match(/(speaker|orador|hablante)\s*(\d+)/gi) || []).forEach(m => { spk[m.replace(/\D/g, '')] = 1; });
                const n = Object.keys(spk).length;
                if (n >= 2 && n <= 5) setSeg('personas', String(n));
                save(); refreshUI();
            };
            reader.readAsText(file);
        };
        input.click();
    });
    $('mc-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', e => { if (e.target === modal) modal.style.display = 'none'; });

    window.openMulticamModal = function () {
        SEG_NAMES.forEach(k => { if (st[k]) setSeg(k, st[k]); });
        if (Array.isArray(st.uso)) modal.querySelectorAll('.rl-seg[data-multi="general_uso"] button').forEach(b => b.classList.toggle('on', st.uso.includes(b.getAttribute('data-v'))));
        mode = 'conversacion'; // v1.1.0 lanzamiento: el modo Una persona (testimonio) está oculto
        refreshUI();
        modal.style.display = 'flex';
        readTracks();
    };

    function warn(el, msg) {
        if (el) { el.classList.remove('rl-warn'); void el.offsetWidth; el.classList.add('rl-warn'); }
        $('mc-seq-info').textContent = '⚠️ ' + msg;
    }
    $('mc-run').addEventListener('click', () => {
        if (!tracks.video.length) return warn($('mc-map'), 'Abre la secuencia con tus cámaras y pulsa ↻ Leer secuencia.');
        const wide = parseInt($('mc-wide').value, 10) || 0;
        const src = segVal('fuente');
        const opts = { modo: mode, ritmo: segVal('ritmo'), general: wide };
        if (mode === 'una_persona') {
            const c = Array.from($('mc-map').querySelectorAll('button.on')).map(b => parseInt(b.getAttribute('data-v'), 10)).filter(v => v !== wide);
            if (c.length + (wide ? 1 : 0) < 2) return warn($('mc-map'), 'Elige al menos 2 cámaras para alternar.');
            if (!c.length) return warn($('mc-map'), 'Elige al menos una cámara además del plano general.');
            opts.camaras = c;
        } else {
            const map = {};
            $('mc-map').querySelectorAll('select').forEach(s => { const v = parseInt(s.value, 10); if (v) map[s.getAttribute('data-key')] = v; });
            const n = Object.keys(map).length;
            if (src === 'microfonos' && n < 2) return warn($('mc-map'), 'Asigna una cámara a al menos 2 micrófonos. Si todos hablan por un solo micrófono, elige "La IA reconoce las voces".');
            if (src !== 'microfonos' && !n) return warn($('mc-map'), 'Asigna una cámara a cada persona.');
            if (new Set(Object.values(map).concat(wide ? [wide] : [])).size < 2) return warn($('mc-map'), 'Se necesitan al menos 2 cámaras distintas.');
            if (wide && Object.values(map).includes(wide)) return warn($('mc-wide'), `V${wide} es la cámara de una persona: elige otro plano general o "Ninguno".`);
            if (src === 'csv' && !csvText) return warn($('mc-csv'), 'Elige el archivo de transcripción.');
            Object.assign(opts, {
                fuente: src, map, reacciones: segVal('reacciones') !== 'no', anticipar: parseFloat(segVal('anticipar')) || 0,
                general_ambos: multiVals('general_uso').includes('ambos'), general_silencio: multiVals('general_uso').includes('silencio'),
                pistas: segVal('pistas') || 'todas', texto: src === 'csv' ? csvText : ''
            });
        }
        save();
        modal.style.display = 'none';
        try {
            const tmpDir = path.join(require('os').tmpdir(), 'pivot');
            fs.mkdirSync(tmpDir, { recursive: true });
            const tmpFile = path.join(tmpDir, `multicam_${Date.now()}.json`);
            fs.writeFileSync(tmpFile, JSON.stringify(opts), 'utf8');
            promptInput.value = '/action multicam_v2 @file:' + tmpFile;
            handleSend(`🎥 Multicámara IA · ${mode === 'conversacion' ? '🎙️ Conversación' : '🎬 Una persona'}`);
        } catch (err) {
            addMessage(`❌ No se pudo preparar Multicámara IA: ${err.message}`, 'ai');
        }
    });
})();

function renderMulticamCards(res) {
    if (!res || !Array.isArray(res.stats)) return;
    const msgDiv = document.createElement('div');
    msgDiv.className = 'message ai';
    msgDiv.appendChild(createAIAvatar());
    const content = kitEl('div', 'msg-content');
    const card = kitEl('div', 'content-card-container kit-card');
    const head = kitEl('div', 'content-card-header');
    head.appendChild(kitEl('span', '', `🎥 ${res.new_name}`));
    head.appendChild(kitEl('span', 'kit-meta', [res.duration, res.mode === 'una_persona' ? 'Una persona' : 'Conversación'].join(' · ')));
    card.appendChild(head);
    const body = kitEl('div', 'content-card-body');
    const chips = kitEl('div', 'kit-chips');
    [`✂️ ${res.cuts} cambios de cámara`, `⏱️ Plano promedio ${res.avg} s`, '🔒 Tu secuencia original no se tocó'].forEach(t => chips.appendChild(kitEl('span', 'kit-chip', t)));
    body.appendChild(chips);
    const bars = kitEl('div', 'mc-bars');
    res.stats.forEach(s => {
        const row = kitEl('div', 'mc-bar');
        row.appendChild(kitEl('span', 'mc-bar-name', `${s.cam} · ${s.label}`));
        const tr = kitEl('div', 'mc-bar-track');
        const fill = kitEl('div', 'mc-bar-fill');
        fill.style.width = Math.max(2, Math.min(100, s.pct)) + '%';
        tr.appendChild(fill);
        row.appendChild(tr);
        row.appendChild(kitEl('span', 'mc-bar-val', `${s.pct}% · ${Math.round(s.seconds)} s`));
        bars.appendChild(row);
    });
    body.appendChild(bars);
    if ((res.first || []).length) {
        body.appendChild(kitEl('div', 'kit-clip-why', 'Primeros cortes:'));
        const cuts = kitEl('div', 'mc-cuts');
        res.first.forEach(c => cuts.appendChild(kitEl('span', 'mc-cut', `${c.clock} ${c.cam}`)));
        body.appendChild(cuts);
    }
    body.appendChild(kitEl('div', 'kit-clip-why', '💡 Cada cámara sigue en su pista: si quieres cambiar un plano, alarga o recorta el clip de esa pista.'));
    card.appendChild(body);
    content.appendChild(card);
    msgDiv.appendChild(content);
    chatContainer.appendChild(msgDiv);
    chatContainer.scrollTop = chatContainer.scrollHeight;
}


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
                const req = require('http').request({ host: '127.0.0.1', port: PIVOT_ACTIVE_PORT, path: '/ping', method: 'GET', timeout: 2500 }, res => { res.resume(); resolve(res.statusCode === 200); });
                req.on('error', () => resolve(false));
                req.on('timeout', () => { req.destroy(); resolve(false); });
                req.end();
            } catch (e) { resolve(false); }
        });
    }
    function checkBridge() {
        if (pivotBridgeState === 'starting') {
            setRow('bridge', 'checking', 'Arrancando...');
            return new Promise(res => setTimeout(res, 1500)).then(checkBridge);
        }
        return httpPing().then(ok => {
            if (ok && isServerRunning) setRow('bridge', 'ok', `Activo en el puerto ${PIVOT_ACTIVE_PORT}` + (PIVOT_ACTIVE_PORT !== PORT ? ` (el ${PORT} estaba ocupado por una copia anterior del panel; se libera al reiniciar Premiere)` : ''));
            else setRow('bridge', 'err', 'El servidor interno no arrancó. Cierra Premiere por completo y vuelve a abrirlo.', { label: 'Reintentar', run: () => runChecks(false) });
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
                    setRow('python', 'err', `Python ${lines[0]} (${PYTHON_CMD}), pero faltan librerías: ${miss}. Pulsa Instalar (tarda unos minutos).`,
                        { label: 'Instalar', run: installPyLibs });
                } else setRow('python', 'ok', `Python ${lines[0]} · librerías completas`);
                resolve();
            });
        });
    }
    // v1.1.0: instala las librerías básicas de Pivot en el Python que usa el panel
    let pipRunning = false;
    function installPyLibs() {
        if (pipRunning) return;
        pipRunning = true;
        const pkgs = ['python-dotenv', 'numpy', 'google-genai', 'requests', 'httpx', 'openai', 'anthropic', 'pillow'];
        setRow('python', 'checking', 'Instalando librerías de Pivot... (no cierres Premiere)');
        addMessage(`📦 Instalando las librerías de Pivot en ${PYTHON_CMD}. Puede tardar unos minutos...`, 'ai');
        let log = '';
        let proc;
        try {
            proc = cp.spawn(PYTHON_CMD, ['-m', 'pip', 'install', '--upgrade', '--disable-pip-version-check'].concat(pkgs), { windowsHide: true });
        } catch (e) {
            pipRunning = false;
            setRow('python', 'err', 'No pude iniciar la instalación: ' + e.message);
            return;
        }
        proc.stdout.on('data', d => { log += d; });
        proc.stderr.on('data', d => { log += d; });
        proc.on('error', e => { log += e.message; });
        proc.on('close', code => {
            pipRunning = false;
            if (code === 0) addMessage('✅ Librerías instaladas. Si alguna herramienta seguía fallando, cierra y vuelve a abrir el panel.', 'ai');
            else addMessage('❌ No se pudieron instalar las librerías: ' + String(log).trim().split(/\r?\n/).slice(-4).join(' ').slice(0, 400), 'ai');
            checkPython().then(updateDot);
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
            else if (s === 'none' && !LICENSE_LOCK_ALL) setRow('licencia', 'ok', 'Versión gratis: Eliminar Silencios, Zooms y Galerías. El resto es Premium.',
                { label: 'Premium', run: () => { closeAll(); try { showLicensePopup('Activa Premium para usar el chat con IA, la voz, los adjuntos y todas las herramientas.'); } catch (e) {} } });
            else setRow('licencia', LICENSE_LOCK_ALL ? 'err' : 'warn', (s === 'invalid' ? 'La licencia no es válida o venció.' : s === 'expired_grace' ? 'Venció el período sin conexión. Conéctate a internet para verificarla.' : 'Sin licencia activa.') + (LICENSE_LOCK_ALL ? '' : ' Sigues con la versión gratis.'),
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


// ========== VERSIÓN GRATIS / PREMIUM y HERRAMIENTAS DESDE EL CHAT v1.1.0 ==========
// Gratis: Eliminar Silencios, Zooms automáticos, Galerías (buscador de recursos) y mostrar/ocultar funciones.
// Premium: chat con IA, adjuntos (imagen, video, archivo), dictado por voz, Chat/Recursos, YouTube y el resto de herramientas.
(function pivotPlanLocks() {
    const PREMIUM_TOOLS = ['upload-image-btn', 'upload-video-btn', 'upload-file-btn', 'voice-input-btn'];
    function refreshLocks() {
        const locked = typeof isLicenseBlocked === 'function' && isLicenseBlocked('adjuntos');
        PREMIUM_TOOLS.forEach(id => {
            const b = document.getElementById(id);
            if (!b) return;
            b.classList.toggle('locked', locked);
            if (locked) b.setAttribute('data-locked', 'true'); else b.removeAttribute('data-locked');
            const base = b.getAttribute('data-title') || b.getAttribute('title') || '';
            if (!b.getAttribute('data-title')) b.setAttribute('data-title', base);
            b.title = locked ? base + ' (Premium)' : base;
        });
    }
    // Se revisa antes que los clics propios de cada botón (fase de captura)
    document.addEventListener('click', e => {
        const b = e.target.closest && e.target.closest(PREMIUM_TOOLS.map(id => '#' + id).join(','));
        if (!b || !(typeof isLicenseBlocked === 'function' && isLicenseBlocked('adjuntos'))) return;
        if (b.id === 'voice-input-btn' && typeof isRecording !== 'undefined' && isRecording) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        showLicensePopup(b.id === 'voice-input-btn'
            ? 'Hablar con la IA por voz es Premium. Ingresa tu clave para desbloquearlo.'
            : 'Adjuntar imágenes, videos y archivos para la IA es Premium. Ingresa tu clave para desbloquearlo.');
    }, true);
    const orig = applyLicenseRestrictions;
    applyLicenseRestrictions = function (hasFullAccess) {
        orig(hasFullAccess);
        refreshLocks();
        try { if (typeof window.pivotRunStatusChecks === 'function') window.pivotRunStatusChecks(false); } catch (e) {}
    };
    refreshLocks();
})();

// La IA del chat (o la voz) abre la herramienta que corresponde, ya preparada
function pivotOpenTool(req) {
    if (!req || !req.tool) return;
    const p = req.preset || {};
    const t = req.tool;
    const premium = msg => { if (typeof isLicenseBlocked === 'function' && isLicenseBlocked('/action ' + t)) { showLicensePopup(msg); return true; } return false; };
    if (premium('Esta herramienta es Premium. Ingresa tu clave para desbloquearla.')) return;
    try {
        if (t === 'clips' && window.openClipsModal) openClipsModal(p.modo || 'reels');
        else if (t === 'estrategia' && window.openStratModal) openStratModal(p.modo || 'director');
        else if (t === 'estructura' && window.openStructModal) openStructModal();
        else if (t === 'kit' && window.openKitModal) openKitModal();
        else if (t === 'multicam' && window.openMulticamModal) openMulticamModal();
        else if (t === 'crear_reel' && window.openReelModal) {
            openReelModal();
            const ta = document.getElementById('rl-text');
            if (ta && req.text) { ta.value = req.text; ta.dispatchEvent(new Event('input')); }
        } else if (t === 'recursos') {
            const ms = document.getElementById('mode-select'), ts = document.getElementById('type-select');
            if (ms && !ms.disabled) {
                ms.value = 'recursos';
                if (typeof updateDropdowns === 'function') updateDropdowns();
                if (ts && p.tipo && ts.querySelector(`option[value="${p.tipo}"]`)) { ts.value = p.tipo; ts.dispatchEvent(new Event('change')); }
                ms.dispatchEvent(new Event('change'));
            }
            if (req.text) { promptInput.value = req.text; promptInput.dispatchEvent(new Event('input')); }
            promptInput.focus();
            addMessage('🎨 Modo Recursos listo. Revisa el tipo, el formato y la descripción, y pulsa enviar.', 'ai');
        }
    } catch (e) { console.error('[pivotOpenTool]', e); }
}


// v1.1.0: el botón "Actualizar" de la cabecera recarga el panel (antes no hacía nada)
(function () {
    const b = document.getElementById('update-btn');
    if (!b) return;
    b.title = 'Recargar el panel de Pivot';
    b.addEventListener('click', () => {
        try { if (typeof pivotBusy !== 'undefined' && pivotBusy) { addMessage('⏳ Espera a que termine la tarea actual antes de recargar el panel.', 'ai'); return; } } catch (e) {}
        location.reload();
    });
})();
