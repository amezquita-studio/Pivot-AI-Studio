import re

def fix_html_safe():
    filepath = 'premiere-mcp-bridge/index.html'
    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        text = f.read()

    # 1. Add utf-8 charset to scripts
    text = text.replace('<script src="./js/CSInterface.js"></script>', '<script src="./js/CSInterface.js" charset="utf-8"></script>')
    text = text.replace('<script src="./js/main.js"></script>', '<script src="./js/main.js" charset="utf-8"></script>')
    text = text.replace('<script src="./js/voice_input.js"></script>', '<script src="./js/voice_input.js" charset="utf-8"></script>')

    # 2. Fix specific known emojis via literal string replacement to avoid regex disasters
    replacements = [
        ('x  Activación', '🔒   Activación'),
        ('x  Activación', '🔒   Activación'),
        ('x  VISTAS', '👁️ VISTAS'),
        ('x  DURACIN', '⏱️ DURACIÓN'),
        ('x  SUBS', '📈 SUBS'),
        ('x  Audiencia', '👥 Audiencia'),
        ('x  Tipo de', '📊 Tipo de'),
        ('x  VIDEOS', '🎥 VIDEOS'),
        ('x  SHORTS', '📱 SHORTS'),
        ('x  LIVES', '🔴 LIVES'),
        ('x  Top Videos', '🔥 Top Videos'),
        ('x  Top Pases', '🌎 Top Países'),
        ('x  Grupos de', '👨‍👩‍👧‍👦 Grupos de'),
        ('x  Fuentes de', '🚦 Fuentes de'),
        ('x  Dispositivos', '💻 Dispositivos'),
        ('x  Estrategia', '🎯 Estrategia'),
        ('x  Generar Ide', '💡 Generar Ide'),
        ('x ', '👥'),
        (' ️', '🎥')
    ]
    for old, new in replacements:
        text = text.replace(old, new)
        
    # Also replace raw corrupt unicode bytes if present
    text = text.replace('ï¿½x\x1d\x19', '🔒  ')
    text = text.replace('ï¿½', '')

    # 3. Clean up UI dropdowns (using string replace for safety)
    text = text.replace('class="model-selector" style="background: transparent; border: none; padding: 0 16px 0 4px; font-size: 12px; color: #d4d4d4;"', 'class="modern-select"')
    text = text.replace('class="model-selector-wrapper" style="background-color: #2a2a30; border-radius: 16px; border: 1px solid rgba(255,255,255,0.1); padding: 4px 10px;"', 'class="modern-select-wrapper"')
    text = text.replace('class="model-selector-wrapper" style="background-color: #2a2a30; border-radius: 16px; border: 1px solid rgba(255,255,255,0.1); padding: 4px 10px; width: 60px;"', 'class="modern-select-wrapper" style="width: 60px;"')
    text = text.replace('<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#888" stroke-width="2" style="position:absolute; right: 10px; pointer-events: none;"><polyline points="6 9 12 15 18 9"></polyline></svg>', '<svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>')
    
    text = text.replace('Gemini</option>', 'Gemini 2.5 Pro</option>')
    text = text.replace('Claude</option>', 'Claude 3.5 Sonnet</option>')

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

fix_html_safe()
print("Safe fixes applied.")

