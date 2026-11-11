import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html', 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('id="prompt-input"')
if idx != -1:
    print(text[max(0, idx-1000):idx+1500].encode('ascii', 'ignore').decode('ascii'))

