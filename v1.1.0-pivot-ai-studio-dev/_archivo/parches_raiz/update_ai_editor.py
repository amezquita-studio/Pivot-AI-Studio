import re

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/ai_editor.py'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Replace the hardcoded string matching
old_mapping = r'if not prompt\.startswith\("/"\) and not has_active_flow:.*?prompt = "/action estrategia_ia"'

new_mapping = """if not prompt.startswith("/") and not has_active_flow:
        from modules.intent_router import parse_intent
        import json
        
        intent_data = parse_intent(prompt, selected_model)
        action = intent_data.get("action", "chat")
        
        if action != "chat":
            # Guardar variables extraidas (ej. count) para que los modulos las lean
            vars_file = os.path.join(BASE_DIR, "intent_vars.json")
            with open(vars_file, "w") as f:
                json.dump(intent_data, f)
            prompt = f"/action {action}"
        else:
            prompt = intent_data.get("prompt", prompt)"""

text = re.sub(old_mapping, new_mapping, text, flags=re.DOTALL)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated ai_editor.py to use intent_router!")

