with open('premiere-mcp-bridge/html_pieces.txt', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

idx = text.find('<div class="input-tools-left">')
if idx != -1:
    print(text[idx:idx+2500].encode('ascii', 'ignore').decode('ascii'))

