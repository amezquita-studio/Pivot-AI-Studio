with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
start = text.find('<div id="yt-inline-stats"')
end = text.find('</div>', text.find('</div>', start) + 6)
if start != -1 and end != -1:
    print(text[start:end+100].encode('ascii', 'ignore').decode('ascii'))

