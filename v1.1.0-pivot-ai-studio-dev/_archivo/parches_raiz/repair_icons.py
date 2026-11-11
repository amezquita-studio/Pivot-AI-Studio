import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

replacements = [
    (r'\uFFFDx\s+Activaci\uFFFDn Requerida', '🔒 Activación Requerida'),
    (r'\uFFFDx\s+Explorador', '🔍 Explorador'),
    (r'\uFFFDa"\s*Ajustes API', '⚙️ Ajustes API'),
    (r'\uFFFDx}\s*Pexels', '🖼️ Pexels'),
    (r'\uFFFDx\s+Pixabay', '📸 Pixabay'),
    (r'\uFFFDx}\s*Freepik', '🎨 Freepik'),
    (r'\uFFFDx\s+Gemini API Key', '✨ Gemini API Key'),
    (r'\uFFFDx\s+ChatGPT API Key', '🤖 ChatGPT API Key'),
    (r'\uFFFDx\s+Claude API Key', '🧠 Claude API Key'),
    (r'\uFFFDx}"\s*ElevenLabs API Key', '🎙️ ElevenLabs API Key'),
    (r'\uFFFD\s+YouTube Data API Key', '▶️ YouTube Data API Key'),
    (r'\uFFFDx\s+ID de tu Canal', '📺 ID de tu Canal'),
    (r'Configuraci\uFFFDn\s+Configuraci\uFFFDn', 'Configuración    Configuración'),
    (r'\uFFFDx\s+<span id="yt-subs-count"', '👥 <span id="yt-subs-count"'),
    (r'\uFFFD\s+<span id="yt-videos-count"', '🎥 <span id="yt-videos-count"'),
    (r'\uFFFDx\s+-\s+Vistas Totales', '👁️ - Vistas Totales'),
    (r'\uFFFDx\s+Conectar', '🔗 Conectar'),
    (r'\uFFFDx `\s+M\uFFFDtricas Principales', '📊 Métricas Principales'),
    (r'\uFFFDltimos', 'Últimos'),
    (r'\uFFFDltimos 365 d\uFFFDas', 'Últimos 365 días'),
    (r'\uFFFDx.*?\uFFFD\s*TIEMPO VISUALIZACI\uFFFDN', '⏱️ TIEMPO VISUALIZACIÓN'),
    (r'\uFFFDx\s+DURACI\uFFFDN MEDIA', '⏱️ DURACIÓN MEDIA'),
    (r'\uFFFDx.*?\uFFFD️\s*VISTAS\s*\(365D\)', '👁️ VISTAS (365D)'),
    (r'\uFFFDx\s+SUBS GANADOS', '📈 SUBS GANADOS'),
    (r'\uFFFDx &\s*\uFFFDltimos 28 d\uFFFDas', '📅 Últimos 28 días'),
    (r'\uFFFDx.*?\uFFFD️\s*VISTAS', '👁️ VISTAS'),
    (r'\uFFFDx.*?\uFFFD️\s*NUEVOS SUBS', '🚀 NUEVOS SUBS'),
    (r'\uFFFDx\s+Audiencia', '👥 Audiencia'),
    (r'\uFFFDx}\s+Tipo de Contenido', '🎭 Tipo de Contenido'),
    (r'\uFFFDx\s+VIDEOS', '🎥 VIDEOS'),
    (r'\uFFFDx\s+SHORTS', '📱 SHORTS'),
    (r'\uFFFDx\s+LIVES', '🔴 LIVES'),
    (r'\uFFFDx\s+Top Videos', '🔥 Top Videos'),
    (r'\uFFFDxR\s+Top Pa\uFFFDses', '🌎 Top Países'),
    (r'\uFFFDx\s+Grupos de Edad', '👨‍👩‍👧‍👦 Grupos de Edad'),
    (r'\uFFFDx\s+Fuentes de Tr\uFFFDfico', '🚦 Fuentes de Tráfico'),
    (r'\uFFFDx\s+Dispositivos', '💻 Dispositivos'),
    (r'\uFFFDx `\s+Estrategia YouTube', '🎯 Estrategia YouTube'),
    (r'\uFFFDx\s+Generar Ideas de Nicho', '💡 Generar Ideas de Nicho')
]

for pattern, replacement in replacements:
    text = re.sub(pattern, replacement, text)

# Catch any leftover missing ones
text = re.sub(r'\uFFFDx\x18\uFFFD️', '👁️', text)
text = re.sub(r'\uFFFDx\x18\uFFFD', '⏱️', text)
text = re.sub(r'\uFFFDx ` M\uFFFDtricas Principales', '📊 Métricas Principales', text)
text = re.sub(r'\uFFFDx `', '🎯', text)
text = re.sub(r'\uFFFD', '', text)  # remove any stray uFFFD

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Icons successfully repaired!")

