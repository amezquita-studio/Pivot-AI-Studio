import re

filepath = 'c:/Users/soyjh/Documents/premiere-code-studio/modules/action_reels.py'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Replace hardcoded 15 with num_reels dynamically
text = text.replace(">= 15:", ">= num_reels:")
text = text.replace("< 15:", "< num_reels:")
text = text.replace("faltan = 15 -", "faltan = num_reels -")
text = text.replace("los 15 Reels", "los {num_reels} Reels")
text = text.replace("menos de 15, distribuir", "menos de {num_reels}, distribuir")

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)
print("Replaced all hardcoded reel counts successfully.")

