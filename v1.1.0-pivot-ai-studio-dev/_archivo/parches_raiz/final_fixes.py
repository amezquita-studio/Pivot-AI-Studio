import re

# 1. Update index.html
filepath_html = 'premiere-mcp-bridge/index.html'
with open(filepath_html, 'r', encoding='utf-8') as f:
    text_html = f.read()

text_html = re.sub(
    r'<button class="tab-btn" id="tab-settings">.*?</button>',
    r'<button class="tab-btn" id="tab-settings">⚙️ Ajustes API</button>',
    text_html
)

with open(filepath_html, 'w', encoding='utf-8') as f:
    f.write(text_html)

# 2. Update main.js
filepath_js = 'premiere-mcp-bridge/js/main.js'
with open(filepath_js, 'r', encoding='utf-8') as f:
    text_js = f.read()

# Remove the lines that set the textContent to "YouTube Analytics (Sin conexión)"
text_js = re.sub(
    r'\s*const dashName = document\.getElementById\(\'dash-yt-name\'\);\s*if \(dashName\) dashName\.textContent = "YouTube Analytics \(Sin conexión\)";',
    '',
    text_js
)

with open(filepath_js, 'w', encoding='utf-8') as f:
    f.write(text_js)

print("Fixed tab settings and removed dashName override")

