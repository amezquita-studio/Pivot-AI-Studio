with open('c:/Users/soyjh/Documents/premiere-code-studio/ai_editor.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i in range(max(0, 110), min(len(lines), 160)):
    print(f'{i+1}: {lines[i].strip().encode("ascii", "ignore").decode("ascii")}')

