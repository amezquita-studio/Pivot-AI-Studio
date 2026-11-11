const fs = require('fs');

function fixHtml(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // 1. Remove U+FFFD at the very beginning if it exists
    if (content.charCodeAt(0) === 0xFFFD) {
        content = content.substring(1);
    }
    
    // 2. Fix the header license emoji
    content = content.replace(/\uFFFDx   Activación Requerida/g, '🔑 Activación Requerida');
    content = content.replace(/\uFFFD\uFFFD\uFFFD Activación Requerida/g, '🔑 Activación Requerida'); // just in case
    
    // 3. Replace the entire actions-dashboard block
    const dashboardStart = content.indexOf('<div class="suggestions-row" id="actions-dashboard">');
    const dashboardEnd = content.indexOf('</div>\n    </div>\n\n    <script src="./js/CSInterface.js"></script>');
    
    if (dashboardStart > -1 && dashboardEnd > -1) {
        const correctDashboard = `<div class="suggestions-row" id="actions-dashboard">
            <!-- 1. Botones IA (Siempre de primeros, con animación y degradado) -->
            <button class="suggestion-btn action-btn btn-ia-gradient" data-action="/action estrategia_ia">
                <span>✨</span> Estrategia IA
            </button>

            <!-- 2. Botones Activos Regulares -->
            <button class="suggestion-btn action-btn" data-action="/action reels" style="background-color: #1a1a22;">
                <span>📱</span> Extraer Reels
            </button>
            <button class="suggestion-btn action-btn" data-action="/action silencios"
                style="background-color: #1a1a22;">
                <span>🔇</span> Eliminar Silencios
            </button>
            <button class="suggestion-btn action-btn" data-action="/action contenido"
                style="background-color: #1a1a22;">
                <span>📌</span> Contenido Redes
            </button>
            <button class="suggestion-btn action-btn" data-action="/action hooks" style="background-color: #1a1a22;">
                <span>🪝</span> Editar Hooks
            </button>
            <button class="suggestion-btn action-btn" data-action="/action segmentos"
                style="background-color: #1a1a22;">
                <span>✂️</span> Segmentos
            </button>
            <button class="suggestion-btn action-btn" data-action="/action miniatura"
                style="background-color: #1a1a22;">
                <span>🖼️</span> Miniatura
            </button>

            <!-- 3. Botones Próximamente (Desactivados al final) -->
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🤖</span> Crear Reel con IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🎥</span> Multicámara AI</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🗣️</span> Separar Locutores</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>♻️</span> Tomas Falsas</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📚</span> Biblioteca</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📝</span> Subtítulos</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📐</span> Estructura</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧪</span> Laboratorio</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
        `;
        content = content.substring(0, dashboardStart) + correctDashboard + content.substring(dashboardEnd);
    }
    
    fs.writeFileSync(file, content, 'utf8');
}

function fixJs(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // 1. Remove U+FFFD at the very beginning
    if (content.charCodeAt(0) === 0xFFFD) {
        content = content.substring(1);
    }
    
    // 2. Fix the specific corrupted strings
    content = content.replace(/\uFFFDx \uFFFD️ \$\{data\.stats\.views \|\| '0'\} Vistas Totales/g, "👁️ ${data.stats.views || '0'} Vistas Totales");
    
    content = content.replace(/const countryEmojis = \{.*?\};/g, "const countryEmojis = { US: '🇺🇸', MX: '🇲🇽', CO: '🇨🇴', AR: '🇦🇷', ES: '🇪🇸', CL: '🇨🇱', PE: '🇵🇪', VE: '🇻🇪', EC: '🇪🇨', BR: '🇧🇷', DO: '🇩🇴', GT: '🇬🇹', HN: '🇭🇳', SV: '🇸🇻', PA: '🇵🇦', CR: '🇨🇷', BO: '🇧🇴', PY: '🇵🇾', UY: '🇺🇾', NI: '🇳🇮', CU: '🇨🇺', GB: '🇬🇧', FR: '🇫🇷', DE: '🇩🇪', IN: '🇮🇳' };");
    content = content.replace(/const emoji = countryEmojis\[c\.country\] \|\| '[^']+';/g, "const emoji = countryEmojis[c.country] || '🌎';");
    
    content = content.replace(/const deviceIcons = \{.*?\};/g, "const deviceIcons = { MOBILE: '📱', DESKTOP: '💻', TABLET: '📱', TV: '📺', GAME_CONSOLE: '🎮' };");
    content = content.replace(/const icon = deviceIcons\[d\.device\] \|\| '[^']+';/g, "const icon = deviceIcons[d.device] || '🖥️';");
    
    content = content.replace(/\uFFFDx  Buscando en/g, "🔍 Buscando en");
    content = content.replace(/\uFFFDx   Premium/g, "👑 Premium");
    
    fs.writeFileSync(file, content, 'utf8');
}

fixHtml('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js');

fixHtml('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/js/main.js');

console.log('Corruption permanently removed!');
