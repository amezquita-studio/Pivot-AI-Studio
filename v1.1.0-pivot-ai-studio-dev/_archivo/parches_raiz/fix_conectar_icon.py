import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

# I will replace `x\x1d Conectar` with `🔗 Conectar`
text = text.replace('x\x1d Conectar', '🔗 Conectar')

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Fixed Conectar icon!")

