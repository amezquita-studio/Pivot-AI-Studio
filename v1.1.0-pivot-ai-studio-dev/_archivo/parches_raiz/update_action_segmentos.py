import re
import os

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/modules/action_segmentos.py'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Read intent_vars.json to get count
insert_idx = text.find('dur_secs = int(dur % 60)') + len('dur_secs = int(dur % 60)')
setup_code = """
    
    # NLP variables
    num_segmentos = 6
    try:
        from modules.config import BASE_DIR
        vars_file = os.path.join(BASE_DIR, "intent_vars.json")
        if os.path.exists(vars_file):
            import json
            with open(vars_file, "r") as f:
                iv = json.load(f)
                num_segmentos = iv.get("count", 6)
                try: os.remove(vars_file) 
                except: pass
    except Exception as e:
        pass
"""
text = text[:insert_idx] + setup_code + text[insert_idx:]

# 2. Replace the hardcoded 6 in the text prompt
text = re.sub(r'MÁXIMO de 6 segmentos', 'MÁXIMO de {num_segmentos} segmentos', text)
text = re.sub(r'MÁXIMO 6 segmentos', 'MÁXIMO {num_segmentos} segmentos', text)
text = re.sub(r'len\(final_merged\) > 6:', 'len(final_merged) > num_segmentos:', text)

# Optimize segments needs num_segmentos
optimize_code_old = """def optimize_segments(raw_segments, total_duration):"""
optimize_code_new = """def optimize_segments(raw_segments, total_duration, num_segmentos=6):"""
text = text.replace(optimize_code_old, optimize_code_new)

text = text.replace('len(final_merged) > 6:', 'len(final_merged) > num_segmentos:')

text = text.replace('optimized = optimize_segments(raw_json, dur)', 'optimized = optimize_segments(raw_json, dur, num_segmentos)')

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated action_segmentos.py to use NLP count!")

