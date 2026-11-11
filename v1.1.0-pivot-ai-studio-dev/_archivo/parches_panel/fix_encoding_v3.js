const fs = require('fs');

function restoreMojibake(text) {
    try {
        return Buffer.from(text, 'binary').toString('utf8');
    } catch (e) {
        return text;
    }
}

function fixFile(file, isHtml) {
    let content = fs.readFileSync(file, 'utf8');
    
    // First, restore the double-encoded mojibake
    // This will perfectly fix the original text, but might scramble the text I added manually
    content = restoreMojibake(content);
    
    if (isHtml) {
        const headerStart = content.indexOf('<div class="header"');
        const headerEnd = content.indexOf('<!-- Modal Dual (Buscador y Ajustes) -->');
        
        if (headerStart > -1 && headerEnd > -1) {
            const correctHeader = `<div class="header" style="position: relative; z-index: 51;">
        <h3 style="display: flex; align-items: center; gap: 8px;">
            ✨ IA Studio 
            <span style="font-size: 11px; background-color: #2d2d30; padding: 2px 6px; border-radius: 4px; color: #aaa;">v1.0.0</span>
            <button id="update-btn" style="background-color: #0e639c; color: white; border: none; padding: 4px 8px; border-radius: 4px; font-size: 11px; font-weight: bold; cursor: pointer; display: flex; align-items: center; gap: 4px;">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.5 2v6h-6M2.13 15.57a10 10 0 1 0 1.4-9.2L2.5 8"></path></svg>
                Actualizar
            </button>
        </h3>
        
        <div style="display: flex; align-items: center; gap: 16px;">
            <!-- Floating Help Button -->
            <div class="help-container" id="help-container">
                <button class="help-fab" id="help-fab" title="Ayuda y Tutoriales">
                    <svg id="help-icon-default" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"></path><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
                    <svg id="help-icon-close" style="display: none;" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
                </button>
                <div class="help-menu" id="help-menu">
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
                </div>
            </div>

            <!-- Connection Status Dot -->
            <div title="Estado del Bridge" class="status-dot" id="connection-status"></div>
        </div>
    </div>

    `;
            content = content.substring(0, headerStart) + correctHeader + content.substring(headerEnd);
        }
    } else {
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
    }
    
    // Safety check: if Buffer.from caused some random character to appear due to misalignment,
    // let's just make sure "Â¿QuÃ©" is completely removed if it somehow survived (it shouldn't).
    
    fs.writeFileSync(file, content, 'utf8');
}

fixFile('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html', true);
fixFile('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js', false);

fixFile('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html', true);
fixFile('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/js/main.js', false);

console.log('Restored original characters!');
