import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()

for match in re.finditer(r'status-dot', text):
    start = max(0, match.start() - 200)
    end = min(len(text), match.end() + 200)
    print(f'Match around index {match.start()}:\n{text[start:end].encode("ascii", "ignore").decode("ascii")}\n---')

