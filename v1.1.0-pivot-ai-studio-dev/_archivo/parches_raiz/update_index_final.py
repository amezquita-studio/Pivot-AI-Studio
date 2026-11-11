import re

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

replacement = """        <!-- Gemini-style Action Pills -->
        <div class="suggestions-row" id="actions-dashboard">
            <!-- 1. Botones IA (Siempre de primeros, con animación y degradado) -->
            <button class="suggestion-btn action-btn btn-ia-gradient" data-action="/action estrategia_ia">
                <span>✨</span> Estrategia IA
            </button>

            <!-- 2. Botones Activos Regulares -->
            <button class="suggestion-btn action-btn" data-action="/action reels" style="background-color: #1a1a22;">
                <span>📱</span> Extraer Reels
            </button>
            <button class="suggestion-btn action-btn" data-action="/action silencios" style="background-color: #1a1a22;">
                <span>🔇</span> Eliminar Silencios
            </button>
            <button class="suggestion-btn action-btn" data-action="/action contenido" style="background-color: #1a1a22;">
                <span>📌</span> Contenido Redes
            </button>
            <button class="suggestion-btn action-btn" data-action="/action hooks" style="background-color: #1a1a22;">
                <span>🪝</span> Editar Hooks
            </button>
            <button class="suggestion-btn action-btn" data-action="/action miniatura" style="background-color: #1a1a22;">
                <span>🖼️</span> Miniatura
            </button>
            <button class="suggestion-btn action-btn" data-action="/action segmentos" style="background-color: #1a1a22;">
                <span>✂️</span> Segmentos
            </button>

            <!-- 3. Botones Próximamente (Visibles pero deshabilitados) -->
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🎬</span> Crear Reel con IA</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🎥</span> Multicámara AI</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🗣️</span> Separar Locutores</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>❌</span> Tomas Falsas</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📚</span> Biblioteca</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>📝</span> Subtítulos</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🏗️</span> Estructura</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
            <button class="suggestion-btn" style="background-color: #2a2a2a; color: #666; border-color: #333; cursor: not-allowed; flex-direction: column; align-items: center; line-height: 1.2;">
                <div><span>🧪</span> Laboratorio</div>
                <div style="font-size: 9px; color: #ffeb3b; font-weight: bold; margin-top: 2px;">PRÓXIMAMENTE</div>
            </button>
        </div>"""

match = re.search(r'<!-- Gemini-style Action Pills -->.*?</div>\s*</div>\s*<script', text, re.DOTALL)
if match:
    new_text = text[:match.start()] + replacement + "\n    </div>\n\n    <script" + text[match.end():]
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_text)
    print("SUCCESS: index.html updated")
else:
    print("ERROR: block not found")

