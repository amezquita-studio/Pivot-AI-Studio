import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

replacements = {
    'Mtricas Principales': 'Métricas Principales',
    'altimos 365 das': 'Últimos 365 días',
    'altimos 28 das': 'Últimos 28 días',
    '(ltimos 50)': '(últimos 50)',
    'Top Pases': 'Top Países',
    'Trfico': 'Tráfico',
    'x\x1c` Mtricas Principales': '📊 Métricas Principales',
    'x\x1c` Métricas Principales': '📊 Métricas Principales',
    'x\x1c SUBS GANADOS': '📈 SUBS GANADOS',
    'x\x1c& Últimos 28 días': '📅 Últimos 28 días',
    'x\x1c NUEVOS SUBS': '🚀 NUEVOS SUBS',
    'x} Tipo de Contenido': '🎭 Tipo de Contenido',
    'x\x1c VIDEOS': '🎥 VIDEOS',
    'x\x1c SHORTS': '📱 SHORTS',
    'x\x1d LIVES': '🔴 LIVES',
    'x  Top Videos (por suscriptores ganados)': '🔥 Top Videos (por suscriptores ganados)',
    'x\x1c Dispositivos': '💻 Dispositivos',
    'x\x1c DURACI\x1cN MEDIA': '⏱️ DURACIÓN MEDIA',
    'xR Top Países': '🌎 Top Países',
    'x\x1d\x14 Fuentes de Tráfico': '🚦 Fuentes de Tráfico',
    'xR Top Pases': '🌎 Top Países',
    'x\x1d\x14 Fuentes de Trfico': '🚦 Fuentes de Tráfico'
}

for old, new in replacements.items():
    text = text.replace(old, new)

# And clean any stray `x\x1c` or `x\x1d` if they still exist.
text = re.sub(r'x\x1c\s*DURACI\x1cN', '⏱️ DURACIÓN', text)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Replaced all broken stats icons!")

