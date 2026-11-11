import re
with open('c:/Users/soyjh/Documents/premiere-code-studio/modules/action_reels.py', 'r', encoding='utf-8') as f:
    text = f.read()

match = re.search(r'def handle_reels', text)
if match:
    print(text[match.start():match.start()+1500].encode('ascii', 'ignore').decode('ascii'))

