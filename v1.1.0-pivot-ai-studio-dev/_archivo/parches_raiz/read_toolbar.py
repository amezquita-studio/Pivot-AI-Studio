with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
idx = text.find('<div class="input-toolbar">')
if idx != -1:
    print(text[idx:idx+2500])

