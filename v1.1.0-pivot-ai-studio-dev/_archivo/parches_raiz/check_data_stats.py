with open('premiere-mcp-bridge/js/main.js', 'r', encoding='utf-8') as f:
    text = f.read()
idx = text.find('if (data.stats)')
if idx != -1:
    print(text[idx:idx+1500].encode('ascii', 'ignore').decode('ascii'))

