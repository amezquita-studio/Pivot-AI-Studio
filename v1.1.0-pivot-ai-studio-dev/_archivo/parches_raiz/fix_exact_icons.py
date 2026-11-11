import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('x\x1c` Estrategia YouTube', '🎯 Estrategia YouTube')
text = text.replace('x\x19 Generar Ideas de Nicho', '💡 Generar Ideas de Nicho')

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Icons in index.html replaced!")

