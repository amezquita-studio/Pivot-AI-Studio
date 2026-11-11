with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
idx = text.find('yt-inline-stats')
if idx != -1:
    print(text[idx-200:idx+800].encode('ascii', 'ignore').decode('ascii'))

