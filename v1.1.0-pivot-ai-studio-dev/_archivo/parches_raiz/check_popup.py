with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()
idx = text.find('id="dash-yt-popup"')
if idx != -1:
    print(text[idx:idx+300].encode('ascii', 'ignore').decode('ascii'))

