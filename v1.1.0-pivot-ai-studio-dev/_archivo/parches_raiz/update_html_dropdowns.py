import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Extract top-right-tools
match = re.search(r'(<div class="top-right-tools"[^>]*>)(.*?)(</div>\s*<textarea id="prompt-input")', text, re.DOTALL)

if match:
    new_html = """<div class="top-right-tools" style="position: absolute; top: 12px; right: 16px; display: flex; gap: 8px;">
                <!-- Modelo de IA -->
                <div class="modern-select-wrapper">
                    <select id="model-select" class="modern-select">
                        <option value="gemini" selected>Gemini 2.5 Pro</option>
                        <option value="claude">Claude 3.5 Sonnet</option>
                        <option value="chatgpt">ChatGPT</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Modo (Chat / Recursos) -->
                <div class="modern-select-wrapper">
                    <select id="mode-select" class="modern-select" style="color: #a78bfa;">
                        <option value="chat" selected>Chat</option>
                        <option value="recursos">Recursos</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Tipo de Recurso -->
                <div class="modern-select-wrapper" id="type-wrapper" style="display: none;">
                    <select id="type-select" class="modern-select">
                        <option value="imagen" selected>Imagen</option>
                        <option value="video">Video</option>
                        <option value="audio">Audio</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Ratio / Voz -->
                <div class="modern-select-wrapper" id="ratio-wrapper" style="display: none;">
                    <select id="ratio-select" class="modern-select">
                        <option value="16:9" selected>16:9</option>
                        <option value="9:16">9:16</option>
                        <option value="1:1">1:1</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
                <!-- Resolución / Tipo de Voz -->
                <div class="modern-select-wrapper" id="resolution-wrapper" style="display: none;">
                    <select id="resolution-select" class="modern-select">
                        <option value="1080p" selected>1080p</option>
                        <option value="2K">2K</option>
                        <option value="4K">4K</option>
                    </select>
                    <svg class="select-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>
                </div>
            </div>
            <textarea id="prompt-input" """
    
    text = text.replace(match.group(0), new_html)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated HTML logic in index.html!")

