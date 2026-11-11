# Aplica "Más IAs" (uso: python3 ais_apply.py <premiere-mcp-bridge> <src>)
import sys, os
pmb, src = sys.argv[1], sys.argv[2]
def rd(p):
    raw = open(p, 'rb').read(); return raw.decode('utf-8').replace('\r\n', '\n'), b'\r\n' in raw
def wr(p, s, crlf):
    if crlf: s = s.replace('\n', '\r\n')
    open(p, 'wb').write(s.encode('utf-8'))
p = os.path.join(pmb, 'index.html'); s, crlf = rd(p)
assert 'id="ai2-box"' not in s
anchor = '                <hr style="border: 0; border-top: 1px solid #333; margin: 12px 0;">'
i = s.index('id="claude-api"'); j = s.index(anchor, i)
s = s[:j] + open(os.path.join(src, 'ais_html.html'), encoding='utf-8').read() + s[j:]
wr(p, s, crlf); print('html ok')
p = os.path.join(pmb, 'js', 'main.js'); s, crlf = rd(p)
assert 'MÁS IAs v1.1.0' not in s
wr(p, s.rstrip('\n') + '\n' + open(os.path.join(src, 'ais_append.js'), encoding='utf-8').read(), crlf); print('js ok')
p = os.path.join(pmb, 'css', 'styles.css'); s, crlf = rd(p)
assert 'Más IAs v1.1.0' not in s
wr(p, s.rstrip('\n') + '\n' + open(os.path.join(src, 'ais_append.css'), encoding='utf-8').read(), crlf); print('css ok')
