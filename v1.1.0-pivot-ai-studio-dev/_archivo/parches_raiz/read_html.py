import re
with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
match = re.search(r'<div class="top-right-tools".*?</div>\s*</div>\s*</div>\s*</div>', text, re.DOTALL)
if match:
    print(match.group(0)[:1500])

