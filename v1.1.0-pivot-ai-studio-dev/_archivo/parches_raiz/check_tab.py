with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'tab-settings' in line:
        print(f'{i+1}: {repr(line.strip().encode("utf-8").decode("ascii", "ignore"))}')

