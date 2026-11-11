const fs = require('fs');

function fixHtml(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // Fix header icons
    content = content.replace('o IA Studio', '✨ IA Studio');
    content = content.replace('? IA Studio', '✨ IA Studio');
    
    // Fix emojis in menu
    const menuStart = content.indexOf('<div class="help-menu" id="help-menu">');
    const menuEnd = content.indexOf('</div>\n            </div>\n\n            <!-- Connection Status Dot -->');
    if (menuStart > -1 && menuEnd > -1) {
        const correctMenu = `<div class="help-menu" id="help-menu">
                    <div class="help-menu-item" data-tutorial="api">
                        <span class="help-menu-text">Conectar una API de IA</span>
                        <div class="help-menu-icon">🔑</div>
                    </div>
                    <div class="help-menu-item" data-tutorial="youtube">
                        <span class="help-menu-text">Conectar mi canal de YouTube</span>
                        <div class="help-menu-icon">📺</div>
                    </div>
                    <div class="help-menu-item" data-tutorial="analysis">
                        <span class="help-menu-text">Análisis de audio o texto</span>
                        <div class="help-menu-icon">🎙️</div>
                    </div>
                    <div class="help-menu-item" data-tutorial="strategy">
                        <span class="help-menu-text">Estrategia IA</span>
                        <div class="help-menu-icon">🎯</div>
                    </div>
                    <div class="help-menu-item" data-tutorial="support">
                        <span class="help-menu-text">Contactar con soporte</span>
                        <div class="help-menu-icon">💬</div>
                    </div>
                `;
        content = content.substring(0, menuStart) + correctMenu + content.substring(menuEnd);
    }
    
    // Also fix the license overlay text if it got corrupted
    content = content.replace('Y"\' Activacin Requerida', '🔑 Activación Requerida');
    
    fs.writeFileSync(file, content, 'utf8');
}

function fixJs(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // Fix switch block
    const switchStart = content.indexOf('switch(tutorialType) {');
    const switchEnd = content.indexOf('// Add messages directly to the chat');
    if (switchStart > -1 && switchEnd > -1) {
        const correctSwitch = `switch(tutorialType) {
                    case 'api':
                        question = '¿Cómo conectar una API de IA?';
                        answer = 'Para conectar una API de IA, necesitas obtener tu clave desde la plataforma correspondiente (OpenAI, Gemini, etc.) y añadirla en los ajustes de la extensión.\\n\\n<a href="https://iastudio.pro/tutoriales/api" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">🔗 Ver tutorial completo de conexión API</a>';
                        break;
                    case 'youtube':
                        question = '¿Cómo conectar mi canal de YouTube?';
                        answer = 'Para conectar tu canal de YouTube, ve a la sección de Ajustes y haz clic en "Conectar YouTube". Se abrirá una ventana para que autorices la aplicación con tu cuenta de Google.\\n\\n<a href="https://iastudio.pro/tutoriales/youtube" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">🔗 Ver tutorial de YouTube</a>';
                        break;
                    case 'analysis':
                        question = '¿Cómo funciona el análisis de audio o texto?';
                        answer = 'La extensión puede analizar el audio de tu secuencia en Premiere y generar resúmenes, extraer ganchos (hooks), o detectar silencios automáticamente.\\n\\n<a href="https://iastudio.pro/tutoriales/analisis" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">🔗 Ver tutorial de Análisis</a>';
                        break;
                    case 'strategy':
                        question = '¿Qué es la Estrategia IA?';
                        answer = 'Estrategia IA es un asistente especializado que te ayudará a planificar el contenido de tus videos para maximizar la retención y el engagement en redes sociales.\\n\\n<a href="https://iastudio.pro/tutoriales/estrategia" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">🔗 Ver tutorial de Estrategia IA</a>';
                        break;
                    case 'support':
                        question = '¿Cómo contactar con soporte?';
                        answer = 'Si tienes problemas técnicos, necesitas ayuda con tu licencia o quieres sugerir una función, nuestro equipo está listo para ayudarte.\\n\\n<a href="https://iastudio.pro/soporte" target="_blank" style="color: #a78bfa; text-decoration: none; font-weight: bold;">🔗 Abrir un ticket de soporte</a>';
                        break;
                }
                
                `;
        content = content.substring(0, switchStart) + correctSwitch + content.substring(switchEnd);
    }
    
    fs.writeFileSync(file, content, 'utf8');
}

// Fix premiere-code-studio
fixHtml('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js');

// Fix ia-editor-pro
fixHtml('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html');
fixJs('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/js/main.js');

console.log('Done!');
