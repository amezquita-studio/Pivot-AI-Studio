import os

history_dir = r'C:\Users\soyjh\AppData\Roaming\Code\User\History'
found = False
for root, _, files in os.walk(history_dir):
    for f in files:
        if f == 'entries.json': continue
        path = os.path.join(root, f)
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f2:
                text = f2.read()
            if len(text) > 30000 and 'id="prompt-input"' in text and 'id="chat-container"' in text:
                print(f'FOUND BACKUP: {path}')
                with open('premiere-mcp-bridge/index.html', 'w', encoding='utf-8') as dest:
                    dest.write(text)
                found = True
                break
        except Exception as e:
            pass
    if found: break

if found:
    print('Restored from VS Code history.')
else:
    print('No backup found.')

