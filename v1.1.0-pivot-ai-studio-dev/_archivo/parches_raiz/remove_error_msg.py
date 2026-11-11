import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# I will replace the text assignment with just ignoring it or putting standard text
old_text = 'if (dashName) dashName.textContent = "Error de Conexión (YouTube Analytics)";'
new_text = 'if (dashName) dashName.textContent = "YouTube Analytics (Sin conexión)";'

if old_text in text:
    text = text.replace(old_text, new_text)
else:
    # Handle possible encoding issues
    text = re.sub(r'if \(dashName\) dashName\.textContent = "Error de Conexi.n \(YouTube Analytics\)";', new_text, text)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Replaced Error de Conexion message")

