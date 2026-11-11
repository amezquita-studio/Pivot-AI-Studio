with open('premiere-mcp-bridge/js/main.js', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if '\uFFFD' in line:
        print(f'{i+1}: {line.strip().encode("ascii", "ignore").decode("ascii")}')

