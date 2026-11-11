import re
import os

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix the duplicate const server
text = text.replace("const server = const server = app.listen(PORT, '127.0.0.1', () => {", "const server = app.listen(PORT, '127.0.0.1', () => {")

# Remove the duplicated server.on('error') block
dup_block = """server.on('error', (e) => {
    if (e.code === 'EADDRINUSE') {
        console.log(`El puerto ${PORT} ya está en uso. Asumiendo que el servidor ya está activo.`);
        isServerRunning = true;
        updateStatusIndicator();
    } else {
        console.error('Error iniciando el servidor:', e);
    }
});"""

if text.count("server.on('error'") > 1:
    text = text.replace(dup_block, "", 1) # remove one instance of it if perfectly matching
    # or just use regex to remove the second block
    
with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Syntax errors fixed!")

