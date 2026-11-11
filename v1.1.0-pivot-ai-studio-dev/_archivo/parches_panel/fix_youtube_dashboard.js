const fs = require('fs');

function fixHtml(file) {
    let content = fs.readFileSync(file, 'utf8');

    // 1. Fix 1p👥solid, 8p👥24p👥rgba
    content = content.replace(/p👥/g, 'px ');
    content = content.replace(/1px solid/g, '1px solid');
    
    // 2. Fix the corrupted YouTube Dashboard Headers and Text
    content = content.replace(/altimos 365 días/g, 'Últimos 365 días');
    content = content.replace(/TIEMPO VISUALIZACI N/g, 'TIEMPO VISUALIZACIÓN');
    content = content.replace(/x & altimos 28 días/g, '📅 Últimos 28 días');
    
    // 3. Fix the actions dashboard
    const dashboardStart = content.indexOf('<div class="suggestions-row" id="actions-dashboard">');
    const dashboardEnd = content.indexOf('</div>\n    </div>\n\n    <script src="./js/CSInterface.js"></script>');
    
    if (dashboardStart > -1 && dashboardEnd > -1) {
        // The user wants to SHOW: Estrategia IA, Extraer Reels, Eliminar Silencios, Contenido Redes, Editar Hooks.
        // And Segmentos, Recursos IA as "PRÓXIMAMENTE".
        // HIDE ALL OTHERS (Miniatura, Crear Reel con IA, Multicámara AI, Separar Locutores, Tomas Falsas, Biblioteca, Subtítulos, Estructura, Laboratorio)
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

            <!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>✂️</span> Segmentos</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧠</span> Recursos IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>

            <!-- Los demás botones están ocultos para la Beta -->
        `;
        content = content.substring(0, dashboardStart) + correctDashboard + content.substring(dashboardEnd);
    }
    
    fs.writeFileSync(file, content, 'utf8');
}

function fixJs(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // Fix any remaining corrupted text in main.js
    content = content.replace(/BÒºsqueda YT/g, 'Búsqueda YT');
    
    fs.writeFileSync(file, content, 'utf8');
}

fixHtml('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js');

fixHtml('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/js/main.js');

console.log('Fixed YouTube dashboard UI and Actions Dashboard!');
