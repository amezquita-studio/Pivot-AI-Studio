import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/js/main.js', 'r', encoding='utf-8') as f:
    text = f.read()

for match in re.finditer(r'connection-status', text):
    start = max(0, match.start() - 500)
    end = min(len(text), match.end() + 500)
    print(f'Match around index {match.start()}:\n{text[start:end].encode("ascii", "ignore").decode("ascii")}\n---')

