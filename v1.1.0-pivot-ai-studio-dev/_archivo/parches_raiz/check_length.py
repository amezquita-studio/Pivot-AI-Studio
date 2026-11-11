import json
with open('c:/Users/soyjh/Documents/premiere-code-studio/config.json', 'r', encoding='utf-8') as f:
    config = json.load(f)
print(f"geminiAPI length: {len(config.get('geminiAPI', ''))}")

