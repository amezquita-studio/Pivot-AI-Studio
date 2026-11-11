with open('premiere-mcp-bridge/js/main.js', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'dashAuthBtn' in line:
        print(f'{i+1}: {line.strip().encode("ascii", "ignore").decode("ascii")}')

