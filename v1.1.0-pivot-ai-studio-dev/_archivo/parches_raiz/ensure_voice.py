with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
if 'voice_input.js' not in text:
    print('Missing voice_input.js')
    text = text.replace('<script src="./js/main.js"', '<script src="./js/voice_input.js" charset="utf-8"></script>\n    <script src="./js/main.js"')
    with open('premiere-mcp-bridge/index.html', 'w', encoding='utf-8') as f:
        f.write(text)
    print('Added voice_input.js')
else:
    print('voice_input.js already present')

