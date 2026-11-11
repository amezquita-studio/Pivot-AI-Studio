with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'Estrategia YouTube' in line or 'Generar Ideas de Nicho' in line:
        print(f'{i+1}: {repr(line.strip())}')

