# Aplica el Laboratorio IA v2 (uso: python3 lab_apply.py <carpeta premiere-mcp-bridge> <ai_editor.py> <carpeta con los archivos>)
import sys, os
pmb, aie, src = sys.argv[1], sys.argv[2], sys.argv[3]
def rd(p):
    raw = open(p, 'rb').read(); return raw.decode('utf-8'), b'\r\n' in raw
def wr(p, s, crlf):
    s = s.replace('\r\n', '\n')
    if crlf: s = s.replace('\n', '\r\n')
    open(p, 'wb').write(s.encode('utf-8'))
OFF = '<div style="display:flex; align-items:center; gap:8px;"><span>✨</span> Laboratorio IA <div class="lab-switch"></div></div>'
ON = '<div style="display:flex; align-items:center; gap:8px;"><span>🧪</span> Laboratorio IA <div class="lab-switch on"></div></div>'
NEW_OFF = '<div style="display:flex; align-items:center; gap:8px;"><span class="lab2-btn-ico"></span> Laboratorio IA <div class="lab-switch"></div></div>'
NEW_ON = '<div style="display:flex; align-items:center; gap:8px;"><span class="lab2-btn-ico"></span> Laboratorio IA <div class="lab-switch on"></div></div>'
# --- index.html
p = os.path.join(pmb, 'index.html'); s, crlf = rd(p); s = s.replace('\r\n', '\n')
assert 'class="lab2"' not in s
a = s.index('            <!-- Panel Flotante del Laboratorio IA -->')
b = s.index('            <textarea id="prompt-input"')
s = s[:a] + open(os.path.join(src, 'lab_html.html'), encoding='utf-8').read() + s[b:]
assert s.count(OFF) == 1; s = s.replace(OFF, NEW_OFF)
wr(p, s, crlf); print('html ok')
# --- main.js
p = os.path.join(pmb, 'js', 'main.js'); s, crlf = rd(p); s = s.replace('\r\n', '\n')
assert 'LABORATORIO IA v2' not in s
edits = [
 ("            finalPrompt = `/action generate_media_ui ${argsStr} ${text}${extraInstructions}`;",
  "            // v1.1.0: Laboratorio IA v2 / Recursos (modelos vigentes, formato, resolución, voces, director IA, variaciones, referencia)\n"
  "            const labJob = (typeof buildLabPayload === 'function') ? buildLabPayload(text, typeSelect.value, ratio, res) : null;\n"
  "            finalPrompt = labJob || `/action generate_media_ui ${argsStr} ${text}${extraInstructions}`;"),
 ("            } else if (outputData.includes('[MEDIA_GENERATED]')) {",
  "            } else if (outputData.includes('[LAB_RESULT]')) {\n"
  "                const idx = outputData.indexOf('[LAB_RESULT]');\n"
  "                const cleanMsg = outputData.slice(0, idx).trim();\n"
  "                if (cleanMsg) addMessage(cleanMsg, 'ai');\n"
  "                try {\n"
  "                    renderLabResult(JSON.parse(outputData.slice(idx + 12).trim()));\n"
  "                } catch (e) {\n"
  "                    addMessage(`\\u274C No pude mostrar el resultado: ${e.message}`, 'ai');\n"
  "                }\n"
  "            } else if (outputData.includes('[MEDIA_GENERATED]')) {"),
 ("btnLaboratorio.innerHTML = '" + ON + "';", "btnLaboratorio.innerHTML = '" + NEW_ON + "';"),
 ("btnLaboratorio.innerHTML = '" + OFF + "';", "btnLaboratorio.innerHTML = '" + NEW_OFF + "';"),
 ("    '/action clips_ia',", "    '/action clips_ia',\n    '/action laboratorio',"),
]
for o, n in edits:
    assert s.count(o) == 1, o[:80]; s = s.replace(o, n)
s = s.rstrip('\n') + '\n' + open(os.path.join(src, 'lab_append.js'), encoding='utf-8').read()
wr(p, s, crlf); print('js ok')
# --- styles.css
p = os.path.join(pmb, 'css', 'styles.css'); s, crlf = rd(p)
assert 'Laboratorio IA v2 (v1.1.0)' not in s
wr(p, s.replace('\r\n', '\n').rstrip('\n') + '\n' + open(os.path.join(src, 'lab_append.css'), encoding='utf-8').read(), crlf); print('css ok')
# --- ai_editor.py
if aie != '-':
    s, crlf = rd(aie); s = s.replace('\r\n', '\n')
    o = '    # --- Clips IA v1.1.0 (Reels, Hooks y Segmentos en un solo botón) ---'
    n = ('    # --- Laboratorio IA v2 / Recursos IA (v1.1.0): imagen, video y voz con modelos vigentes ---\n'
         '    if prompt.startswith("/action laboratorio"):\n'
         '        from modules.laboratorio import run as run_lab\n'
         '        await run_lab(prompt, selected_model)\n'
         '        sys.exit(0)\n\n' + o)
    assert s.count(o) == 1 and 'action laboratorio' not in s
    wr(aie, s.replace(o, n), crlf); print('ai_editor ok')
