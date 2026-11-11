import re

def rebuild_header():
    filepath = 'premiere-mcp-bridge/index.html'
    with open(filepath, 'r', encoding='utf-8') as f:
        text = f.read()

    new_header = """<div class="header" style="position: relative;">
        <!-- Círculo de estado a la izquierda -->
        <div id="connection-status" class="status-circle" title="Estado de la IA y Servidor Local" style="position: absolute; left: 16px; top: 50%; transform: translateY(-50%);"></div>
        <h3 style="margin-left: 24px;">✨ Pivot AI <span style="font-size: 10px; color: #888; margin-left: 4px; font-weight: normal;">v1.3.1</span></h3>
        <!-- Botón circular de versión/actualizar a la derecha -->
        <button id="update-btn" class="tool-btn" style="position: absolute; right: 16px; top: 50%; transform: translateY(-50%); width: 24px; height: 24px; border-radius: 50%; padding: 0; display: flex; align-items: center; justify-content: center; background-color: rgba(255,255,255,0.05);" title="Buscar Actualizaciones">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#a78bfa" stroke-width="2">
                <path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.59-9.5l1.25-1.25"></path>
            </svg>
        </button>
    </div>"""

    # DaVinci had:
    # <div class="header">
    #     <h3>✨ Pivot AI</h3>
    # </div>
    
    text = re.sub(r'<div class="header">\s*<h3>.*?Pivot AI</h3>\s*</div>', new_header, text)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

rebuild_header()
print("Successfully rebuilt the header!")

