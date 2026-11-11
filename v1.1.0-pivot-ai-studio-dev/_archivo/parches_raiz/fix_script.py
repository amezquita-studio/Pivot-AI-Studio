import os
import re

def fix_html():
    filepath = 'premiere-mcp-bridge/index.html'
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()

    # 1. Restore the charset on script tags
    text = text.replace('<script src="./js/CSInterface.js"></script>', '<script src="./js/CSInterface.js" charset="utf-8"></script>')
    text = text.replace('<script src="./js/main.js"></script>', '<script src="./js/main.js" charset="utf-8"></script>')
    text = text.replace('<script src="./js/voice_input.js"></script>', '<script src="./js/voice_input.js" charset="utf-8"></script>')

    # 2. Fix emojis in HTML
    text = re.sub(r'\xef\xbf\xbdx\x1d\x19\s*Activaci[óo]n', '🔒   Activación', text)
    text = re.sub(r'Tu periodo de prueba ha.*?\n.*?expirado', 'Tu periodo de prueba ha\n                expirado', text, flags=re.S)

    text = re.sub(r'\xef\xbf\xbdx.*?\s+VISTAS', '👁️ VISTAS', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+DURACI\S+N', '⏱️ DURACIÓN', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+SUBS', '📈 SUBS', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Audiencia', '👥 Audiencia', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Tipo de', '📊 Tipo de', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+VIDEOS', '🎥 VIDEOS', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+SHORTS', '📱 SHORTS', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+LIVES', '🔴 LIVES', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Top Videos', '🔥 Top Videos', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Top Pa\S+ses', '🌎 Top Países', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Grupos de', '👨‍👩‍👧‍👦 Grupos de', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Fuentes de', '🚦 Fuentes de', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Dispositivos', '💻 Dispositivos', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Estrategia', '🎯 Estrategia', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Generar Ide', '💡 Generar Ide', text)
    text = re.sub(r'\xef\xbf\xbdx \xef\xbf\xbd', '👥', text)
    text = re.sub(r'\xef\xbf\xbd \xef\xb8\x8f', '🎥', text)
    text = re.sub(r'altimos', 'últimos', text)
    text = re.sub(r'\xef\xbf\xbdx\x1c&', '⏱️', text)
    text = re.sub(r'\xef\xbf\xbdaltimos', 'últimos', text)

    # Clean UI dropdowns
    text = re.sub(r'class="model-selector" style="background: transparent; border: none; padding: 0 16px 0 4px; font-size: 12px; color: #d4d4d4;"', 'class="modern-select"', text)
    text = re.sub(r'class="model-selector-wrapper" style="[^"]+"', 'class="modern-select-wrapper"', text)
    text = re.sub(r'<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" style="position:absolute; right: 10px; pointer-events: none;"><polyline points="6 9 12 15 18 9"></polyline></svg>', '<svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>', text)
    text = text.replace('Gemini</option>', 'Gemini 2.5 Pro</option>')
    text = text.replace('Claude</option>', 'Claude 3.5 Sonnet</option>')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

def fix_js():
    filepath = 'premiere-mcp-bridge/js/main.js'
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()

    text = re.sub(r'\xef\xbf\xbdx.*?\s+Buscando en', '🔍 Buscando en', text)
    text = re.sub(r'\xef\xbf\xbdx.*?\s+Premium', '💎 Premium', text)
    text = re.sub(r'\xef\xbf\xbda\xef\xbf\xbd\xef\xb8\x8f Para usar', '💡 Para usar', text)
    text = re.sub(r'\xef\xbf\xbd \x19 \xef\xbf\xbda\"\xef\xb8\x8f Ajustes', '⚙️ Ajustes', text)
    text = re.sub(r'\xef\xbf\xbdS\xef\xbf\xbd Asistente de', '✨ Asistente de', text)
    text = re.sub(r'\xef\xbf\xbdR Error', '❌ Error', text)
    text = re.sub(r'\xef\xbf\xbda\"\xef\xb8\x8f Ejecutando', '⚙️ Ejecutando', text)
    text = re.sub(r'\xef\xbf\xbdS&', '✅', text)
    text = re.sub(r'\xef\xbf\xbdS\xef\xbf\xbd Pivot AI', '✨ Pivot AI', text)
    text = re.sub(r'\xef\xbf\xbdx}\xef\xbf\xbd</div>', '🎵</div>', text)
    text = re.sub(r'\xef\xbf\xbdx\x1cR', '📄', text)
    text = re.sub(r'\xef\xbf\xbdx}\xef\xbf\xbd', '🎵', text)
    text = re.sub(r'\xef\xbf\xbdx\x1c\xef\xbf\xbd', '▶️', text)
    text = re.sub(r'\xef\xbf\xbdx\xef\xbf\xbd\xef\xbf\xbd', '🐦', text)
    text = re.sub(r'\xef\xbf\xbdx\x1d\x14', '💼', text)
    text = re.sub(r'\xef\xbf\xbdS\xef\xbf\xbd Generado con', '✨ Generado con', text)
    text = re.sub(r'\xef\xbf\xbdx\x1c9 Copy', '📋 Copy', text)
    text = re.sub(r'\xef\xbf\xbdx\x18\xef\xbf\xbd\xef\xb8\x8f', '👁️', text)

    # Text strings fixed directly
    text = text.replace('Â¿CÃ³mo', '¿Cómo')
    text = text.replace('Â¿QuÃ©', '¿Qué')
    text = text.replace('anÃ¡lisis', 'análisis')
    text = text.replace('ayudarÃ¡', 'ayudará')
    text = text.replace('aÃ±adirla', 'añadirla')
    text = text.replace('versiÃ³n', 'versión')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

fix_html()
fix_js()
print('Fixes applied successfully.')

