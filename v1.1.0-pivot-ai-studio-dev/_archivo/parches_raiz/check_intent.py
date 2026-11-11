import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/ai_editor.py', 'r', encoding='utf-8') as f:
    text = f.read()

match = re.search(r'# MAPEO DE INTENCIONES.*?estrategia_ia"', text, re.DOTALL)
if match:
    print(text[match.start():match.end()].encode('ascii', 'ignore').decode('ascii'))

