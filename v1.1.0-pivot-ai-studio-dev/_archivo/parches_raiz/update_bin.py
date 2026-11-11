import re

files = [
    'premiere-mcp-bridge/jsx/hostscript.js',
    'premiere-mcp-bridge/jsx/hostscript.jsx'
]

for filepath in files:
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            text = f.read()
            
        text = text.replace('"recursos IA"', '"Recursos IA"')
        text = text.replace("'recursos IA'", "'Recursos IA'")
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f"Updated {filepath}")
    except Exception as e:
        print(f"Error reading {filepath}: {e}")

