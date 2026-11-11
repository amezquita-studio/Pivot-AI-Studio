import re

with open('premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()
    
# Find the start of the input-wrapper
idx = text.find('<div class="input-wrapper">')
if idx != -1:
    print(text[idx:idx+1500])
else:
    print('Not found')

