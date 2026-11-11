import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Improve YT button design
old_yt_style = 'style="display: none; align-items: center; gap: 8px; background: rgba(255,0,0,0.1); padding: 4px 10px; border-radius: 12px; border: 1px solid rgba(255,0,0,0.2); margin-left: 8px; cursor: pointer; transition: background 0.2s;"'
# handle potential typo in original file:
old_yt_style2 = 'style="display: none; align-items: center; gap: 8px; background: rgba(255,0,0,0.1); padding: 4px 10px; border-radius: 12px; border: 1px solid rgba(255,0,0,0.2); margin-left: 8px; cursor: pointer; transition: background 0.2s;"'
# Wait, my read_yt_full showed `padding: 4p10px; border-radius: 12px; border: 1psolid rgba(255,0,0,0.2);`
# It might have been corrupted when saving previously. Let's just use regex to replace the style attribute of the yt-inline-stats div.

text = re.sub(
    r'<div id="yt-inline-stats"[\s\n]*style=".*?"',
    r'<div id="yt-inline-stats"\n                        style="display: none; align-items: center; gap: 10px; background: linear-gradient(135deg, rgba(255, 0, 0, 0.15), rgba(255, 0, 0, 0.05)); padding: 6px 14px; border-radius: 24px; border: 1px solid rgba(255, 0, 0, 0.3); margin-left: auto; margin-right: auto; cursor: pointer; transition: all 0.3s ease; box-shadow: 0 4px 12px rgba(255, 0, 0, 0.1);"',
    text
)

text = re.sub(
    r'<img id="yt-channel-thumb" src=""[\s\n]*style="width: 16px; height: 16px; border-radius: 50%; object-fit: cover;">',
    r'<img id="yt-channel-thumb" src=""\n                            style="width: 20px; height: 20px; border-radius: 50%; object-fit: cover; border: 1px solid rgba(255,255,255,0.2);">',
    text
)

text = re.sub(
    r'<span id="yt-channel-name"[\s\n]*style="font-size: 11px; color: #fff; font-weight: 500; max-width: 80px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">',
    r'<span id="yt-channel-name"\n                            style="font-size: 12px; color: #fff; font-weight: 600; max-width: 100px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; letter-spacing: 0.2px;">',
    text
)


# 2. Move buttons from left to right
# Extract the 4 buttons from left
buttons_regex = r'(<button class="tool-btn" id="upload-image-btn" title="Cargar Imagen">.*?</button>\s*<button class="tool-btn" id="upload-video-btn" title="Cargar Video">.*?</button>\s*<button class="tool-btn" id="upload-file-btn" title="Adjuntar Archivo">.*?</button>\s*<button class="tool-btn" id="voice-input-btn" title="Dictado por voz">.*?</button>)'

match = re.search(buttons_regex, text, re.DOTALL)
if match:
    buttons_html = match.group(1)
    # Remove them from the text
    text = text.replace(buttons_html, '')
    
    # Insert them into input-tools-right before the send button
    right_start = '<div class="input-tools-right">'
    text = text.replace(right_start, right_start + '\n                    ' + buttons_html)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Applied layout and design tweaks!")

