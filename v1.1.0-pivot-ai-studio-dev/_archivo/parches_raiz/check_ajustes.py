import re
with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    text = f.read()
matches = re.findall(r'.{0,10}Ajustes API', text)
for i, match in enumerate(matches):
    print(f"{i+1}: {repr(match.encode('utf-8').decode('ascii', 'ignore'))}")

