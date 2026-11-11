import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('x\x1d Explorador', '🔍 Explorador')
text = text.replace('a" Ajustes API', '⚙️ Ajustes API')
text = text.replace('x} Pexels', '🖼️ Pexels')
text = text.replace('x\x1c Pixabay', '📸 Pixabay')
text = text.replace('x} Freepik', '🎨 Freepik')

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Popup icons replaced!")

