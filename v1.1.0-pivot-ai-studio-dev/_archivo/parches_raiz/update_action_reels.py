import re
import os

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/modules/action_reels.py'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Read intent_vars.json to get count and duration
insert_idx = text.find('dur_secs = int(dur % 60)') + len('dur_secs = int(dur % 60)')
setup_code = """
    
    # NLP variables
    num_reels = 15
    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            with open(vars_file, "r") as f:
                iv = json.load(f)
                num_reels = iv.get("count", 15)
                # clear it so it doesn't affect future runs
                try: os.remove(vars_file) 
                except: pass
    except Exception as e:
        pass
"""
text = text[:insert_idx] + setup_code + text[insert_idx:]

# 2. Replace the hardcoded 15 in the text prompt
text = re.sub(r'EXACTAMENTE 15 MOMENTOS', 'EXACTAMENTE {num_reels} MOMENTOS', text)
text = re.sub(r'las 15 IDEAS', 'las {num_reels} IDEAS', text)
text = re.sub(r'Los 15 Reels', 'Los {num_reels} Reels', text)
text = re.sub(r'EXACTAMENTE 15 reels', 'EXACTAMENTE {num_reels} reels', text)
text = re.sub(r'HAZ LOS 15 DE UNA SOLA VEZ', 'HAZ LOS {num_reels} DE UNA SOLA VEZ', text)
text = re.sub(r'HAZ LOS 15 REELS', 'HAZ LOS {num_reels} REELS', text)
text = re.sub(r'los 15 MOMENTOS', 'los {num_reels} MOMENTOS', text)
text = re.sub(r'exactamente 15 reels', 'exactamente {num_reels} reels', text)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated action_reels.py to use NLP count!")

