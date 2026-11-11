import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Rebuild the input-pill start
old_pill = '<div class="input-pill">\n            <textarea id="prompt-input" placeholder="Escribe un mensaje a Pivot AI..." rows="1"></textarea>'
new_pill = """<div class="input-pill" style="position: relative; padding-top: 48px; background-color: #212126;">
            
            <!-- Herramientas de generación superior derecha -->
            <div class="top-right-tools" style="position: absolute; top: 12px; right: 16px; display: flex; gap: 8px;">
                <!-- Modelo de IA -->
                <div class="modern-select-wrapper">
                    <select id="model-select" class="modern-select">
                        <option value="gemini" selected>Gemini 2.5 Pro</option>
                        <option value="claude">Claude 3.5 Sonnet</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Ratio -->
                <div class="modern-select-wrapper">
                    <select id="ratio-select" class="modern-select">
                        <option value="16:9" selected>16:9</option>
                        <option value="9:16">9:16</option>
                        <option value="1:1">1:1</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Resolución -->
                <div class="modern-select-wrapper">
                    <select id="resolution-select" class="modern-select">
                        <option value="1080p" selected>1080p</option>
                        <option value="2K">2K</option>
                        <option value="4K">4K</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Tipo de Recurso -->
                <div class="modern-select-wrapper">
                    <select id="type-select" class="modern-select">
                        <option value="video" selected>Video</option>
                        <option value="imagen">Imagen</option>
                        <option value="audio">Audio</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
            </div>

            <textarea id="prompt-input" placeholder="Escribe un mensaje a Pivot AI..." rows="1" style="margin-top: 4px; padding-left: 8px;"></textarea>"""

text = text.replace(old_pill, new_pill)

# 2. Add the attachment buttons to the start of input-tools-left
left_btn_target = '<div class="input-tools-left">'
left_btn_new = """<div class="input-tools-left">
                    <button class="tool-btn" id="upload-image-btn" title="Cargar Imagen">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect>
                            <circle cx="8.5" cy="8.5" r="1.5"></circle>
                            <polyline points="21 15 16 10 5 21"></polyline>
                        </svg>
                    </button>
                    <button class="tool-btn" id="upload-video-btn" title="Cargar Video">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polygon points="23 7 16 12 23 17 23 7"></polygon>
                            <rect x="1" y="5" width="15" height="14" rx="2" ry="2"></rect>
                        </svg>
                    </button>
                    <button class="tool-btn" id="upload-file-btn" title="Adjuntar Archivo">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"></path>
                        </svg>
                    </button>
                    <button class="tool-btn" id="voice-input-btn" title="Dictado por voz">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path>
                            <path d="M19 10v2a7 7 0 0 1-14 0v-2"></path>
                            <line x1="12" y1="19" x2="12" y2="23"></line>
                            <line x1="8" y1="23" x2="16" y2="23"></line>
                        </svg>
                    </button>"""

text = text.replace(left_btn_target, left_btn_new)

# 3. Fix the send button in input-tools-right
right_btn_old = """<div class="model-selector-wrapper">
                        <select id="model-select" class="model-selector">
                            <option value="gemini" selected>Gemini 2.5 Pro</option>
                            <option value="openai">GPT-4o</option>
                        </select>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                            stroke-width="2" style="position:absolute; right: 8px;">
                            <polyline points="6 9 12 15 18 9"></polyline>
                        </svg>
                    </div>
                    <button class="tool-btn" id="send-btn"
                        style="background-color: #e3e3e3; color: #1e1e1e; border-radius: 50%;">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                            stroke-width="2">
                            <line x1="22" y1="2" x2="11" y2="13"></line>
                            <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                        </svg>
                    </button>"""

right_btn_new = """<button class="tool-btn" id="send-btn" style="background-color: #a78bfa; color: white; border-radius: 50%; width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 12px rgba(167, 139, 250, 0.4);">
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <line x1="22" y1="2" x2="11" y2="13"></line>
                            <polygon points="22 2 15 22 11 13 2 9 22 2"></polygon>
                        </svg>
                    </button>"""

text = text.replace(right_btn_old, right_btn_new)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Safely patched input components.")

