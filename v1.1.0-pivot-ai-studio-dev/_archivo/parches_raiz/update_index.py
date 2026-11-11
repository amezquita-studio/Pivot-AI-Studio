import re
import os

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

replacement = """
            <!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧠</span> Recursos IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🎬</span> Crear Reel con IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🎥</span> Multicámara AI</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🗣️</span> Separar Locutores</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>❌</span> Tomas Falsas</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📚</span> Biblioteca</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📝</span> Subtítulos</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🏗️</span> Estructura</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧪</span> Laboratorio</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
"""

# Find the start of the "3. Botones Próximamente" block
start_idx = text.find('<!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->')
end_idx = text.find('</div>', text.find('</button>', start_idx) + 9) # find end of actions-dashboard

if start_idx != -1 and end_idx != -1:
    # First, let's also move Segmentos up to the "Botones Activos Regulares" section!
    segmentos_active = """            <button class="suggestion-btn action-btn" data-action="/action segmentos" style="background-color: #1a1a22;">
                <span>✂️</span> Segmentos
            </button>
"""
    
    # insert before "<!-- 3. Botones Próximamente"
    text = text[:start_idx] + segmentos_active + text[start_idx:]
    
    # recalcute start_idx since we injected text
    start_idx = text.find('<!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->')
    # and find the end of the action-dashboard, which is right before the double closing div
    # Wait, let's just replace the exact block that exists there currently
    
    old_block = """            <!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>✂️</span> Segmentos</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn"
                style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧠</span> Recursos IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>"""
    
    text = text.replace(old_block, replacement)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Updated index.html successfully!")
else:
    print("Could not find blocks")

