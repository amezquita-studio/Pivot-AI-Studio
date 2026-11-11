with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'Métricas Principales' in line or 'DURACIÓN MEDIA' in line or 'NUEVOS SUBS' in line or 'Top Países' in line or 'Fuentes de Tráfico' in line or 'SUBS GANADOS' in line or 'VIDEOS' in line or 'SHORTS' in line or 'LIVES' in line or 'Dispositivos' in line:
        print(f'{i+1}: {repr(line.strip().encode("utf-8").decode("ascii", "ignore"))}')

