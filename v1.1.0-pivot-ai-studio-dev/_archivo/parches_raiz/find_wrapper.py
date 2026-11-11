with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()

idx = text.find('class="input-wrapper"')
if idx != -1:
    print(text[idx:idx+1500].encode('ascii', 'ignore').decode('ascii'))
else:
    print('input-wrapper not found')

