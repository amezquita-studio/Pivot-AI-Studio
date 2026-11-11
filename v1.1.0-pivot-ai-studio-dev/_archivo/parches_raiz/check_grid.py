import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()

match = re.search(r'<div class="action-grid".*?</div>\s*</div>', text, re.DOTALL)
if match:
    print(text[match.start():match.start()+2500].encode('ascii', 'ignore').decode('ascii'))

