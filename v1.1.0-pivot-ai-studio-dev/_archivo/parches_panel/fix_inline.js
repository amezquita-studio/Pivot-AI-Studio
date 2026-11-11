const fs = require('fs');

function addBOMAndFix(file) {
    let content = fs.readFileSync(file, 'utf8');
    
    // Fix remaining p👥 corruption
    content = content.replace(/p👥/g, 'px ');
    
    // Fix the License Header Activación Requerida
    content = content.replace(/x   Activación Requerida/g, '🔑 Activación Requerida');

    // Fix the Inline Widget
    const inlineWidgetStart = content.indexOf('<div id="yt-inline-stats"');
    const inlineWidgetEnd = content.indexOf('<!-- YouTube Dashboard Popup -->');
    
    if (inlineWidgetStart > -1 && inlineWidgetEnd > -1) {
        const correctInlineWidget = `<div id="yt-inline-stats"
                        style="display: none; align-items: center; gap: 10px; background: linear-gradient(135deg, rgba(255, 0, 0, 0.15), rgba(255, 0, 0, 0.05)); padding: 6px 14px; border-radius: 24px; border: 1px solid rgba(255, 0, 0, 0.3); margin-left: auto; margin-right: auto; cursor: pointer; transition: all 0.3s ease; box-shadow: 0 4px 12px rgba(255, 0, 0, 0.1);">
                        <img id="yt-channel-thumb" src=""
                            style="width: 20px; height: 20px; border-radius: 50%; object-fit: cover; border: 1px solid rgba(255,255,255,0.2);">
                        <span id="yt-channel-name"
                            style="font-size: 12px; color: #fff; font-weight: 600; max-width: 100px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; letter-spacing: 0.2px;">Cargando...</span>
                        <div style="display: flex; gap: 4px; font-size: 11px; color: #ccc;">
                            <span title="Suscriptores">👥 <span id="yt-subs-count">-</span></span>
                            <span title="Videos Subidos" style="margin-left: 4px;">🎬 <span id="yt-vids-count">-</span></span>
                        </div>
                    </div>

                    `;
        content = content.substring(0, inlineWidgetStart) + correctInlineWidget + content.substring(inlineWidgetEnd);
    }

    // Add BOM if missing
    if (content.charCodeAt(0) !== 0xFEFF) {
        content = '\uFEFF' + content;
    }
    
    fs.writeFileSync(file, content, 'utf8');
}

function addBOMToJS(file) {
    let content = fs.readFileSync(file, 'utf8');
    if (content.charCodeAt(0) !== 0xFEFF) {
        content = '\uFEFF' + content;
    }
    fs.writeFileSync(file, content, 'utf8');
}

addBOMAndFix('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html');
addBOMToJS('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js');

addBOMAndFix('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html');
addBOMToJS('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/js/main.js');

console.log('Fixed inline widget, CSS bugs, and added BOM!');
