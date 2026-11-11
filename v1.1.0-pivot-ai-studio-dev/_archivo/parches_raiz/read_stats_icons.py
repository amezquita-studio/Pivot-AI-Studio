with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8', errors='ignore') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'Métricas Principales' in line or 'DURACIN' in line or 'SUBS GANADOS' in line or 'altimos' in line or 'NUEVOS SUBS' in line or 'Tipo de Contenido' in line or 'VIDEOS' in line or 'SHORTS' in line or 'LIVES' in line or 'Top Videos' in line or 'Top Pases' in line or 'Fuentes de Trfico' in line or 'Dispositivos' in line:
        print(f'{i+1}: {repr(line.strip())}')

