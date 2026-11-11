import os
import re

directory = r'C:\Users\soyjh\Documents\pivot-ai-studio'

for root, dirs, files in os.walk(directory):
    for file in files:
        if file.endswith('.py'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            # Quitar las lineas completas de "Respuesta de Pivot AI" o "Respuesta de Pivot AI"
            # o los que tienen (OpenAI) / (Gemini)
            original = content
            content = re.sub(r'print\([\'"]\s*\\n\?\?\s*Respuesta de (Pivot AI|Pivot AI).*?[\'"]\)\s*\n?', '', content)
            content = re.sub(r'print\([\'"]\?\?\s*Respuesta de (Pivot AI|Pivot AI).*?[\'"]\)\s*\n?', '', content)
            content = re.sub(r'print\([\'"]\\n\?\?\s*Respuesta de (Pivot AI|Pivot AI).*?[\'"]\)\s*\n?', '', content)
            # Para los que usan f-strings
            content = re.sub(r'print\(f[\'"]\\n\?\?\s*Respuesta de (Pivot AI|Pivot AI).*?[\'"]\)\s*\n?', '', content)
            # Para el modulo ai_editor.py que tiene \xef\xbf\xbdS\xef\xbf\xbd
            content = re.sub(r'print\([\'"].*?Respuesta de (Pivot AI|Pivot AI).*?[\'"]\)\s*\n?', '', content)

            if content != original:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"Cleaned {filepath}")

