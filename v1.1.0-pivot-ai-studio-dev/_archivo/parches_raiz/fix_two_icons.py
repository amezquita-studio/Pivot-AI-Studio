import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

# Fix the two specific missing ones
text = re.sub(r'\uFFFDx\x1c`\s*Estrategia YouTube', '🎯 Estrategia YouTube', text)
text = re.sub(r'\uFFFDx\x19\s*Generar Ideas de Nicho', '💡 Generar Ideas de Nicho', text)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Fixed the two dropdown icons!")

