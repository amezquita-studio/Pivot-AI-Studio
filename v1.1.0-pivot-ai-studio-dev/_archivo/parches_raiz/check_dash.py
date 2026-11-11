with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()
idx = text.find('dash-yt-name')
if idx != -1:
    print(text[max(0, idx-300):idx+300].encode('ascii', 'ignore').decode('ascii'))
else:
    print('Not found')

