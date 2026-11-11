import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

replacements = [
    (r'\uFFFDx.*?\uFFFD️ \$\{data\.stats\.views', r'👁️ ${data.stats.views'),
    (r'\uFFFDx.*?\uFFFD\s*Buscando en', r'🔍 Buscando en'),
    (r'\uFFFDx\s+Premium', r'💎 Premium'),
    (r'\uFFFDx\s+\$\{g\.name\}', r'🏷️ ${g.name}'),
    (r'\uFFFDa Para usar Estrategia', r'⚠️ Para usar Estrategia'),
    (r'\uFFFDa"\s*Ajustes', r'⚙️ Ajustes'),
    (r'\uFFFDS Asistente de Edici\uFFFDn', r'🤖 Asistente de Edición'),
    (r'\uFFFDS Asistente de Edición', r'🤖 Asistente de Edición'),
    (r'\uFFFDR Error', r'❌ Error'),
    (r'\uFFFDa"\s*Ejecutando', r'⚙️ Ejecutando'),
    (r'\uFFFDS&\s*\$\{', r'✅ ${'),
    (r'\uFFFDS\s*Pivot AI', r'✨ Pivot AI'),
    (r'<div style="font-size: 32px;">\uFFFDx}</div>', r'<div style="font-size: 32px;">🖼️</div>'),
    (r"downloadBtn\.innerHTML = '\uFFFDS&'", r"downloadBtn.innerHTML = '✅'"),
    (r"icon = '\uFFFDx R'", r"icon = '📱'"),
    (r"icon = '\uFFFDx}'", r"icon = '🎵'"),
    (r"icon = '\uFFFDx '", r"icon = '▶️'"),
    (r"icon = '\uFFFDx '", r"icon = '📸'"),
    (r"icon = '\uFFFDx '", r"icon = '📘'"),
    (r"icon = '\uFFFDx'", r"icon = '𝕏'"),
    (r"icon = '\uFFFDx  '", r"icon = '💼'"),
    (r'\uFFFDS Generado', r'✨ Generado'),
    (r'\uFFFDx 9 Copy', r'📋 Copy'),
    (r'\uFFFDS&\s*Copied', r'✅ Copied')
]

for pattern, replacement in replacements:
    text = re.sub(pattern, replacement, text)

# Catch anything missed
text = re.sub(r'\uFFFDR', '❌', text)
text = re.sub(r'\uFFFDa"', '⚙️', text)
text = re.sub(r'\uFFFDa', '⚠️', text)
text = re.sub(r'\uFFFDS&', '✅', text)
text = re.sub(r'\uFFFDS', '✨', text)
text = re.sub(r'\uFFFDx\x18\uFFFD️', '👁️', text)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Repaired icons in main.js!")

