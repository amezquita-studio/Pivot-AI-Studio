import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Fix dash-yt-thumb typo and add status dot
if 'id="dash-yt-thumb"' in text:
    text = re.sub(
        r'<div id="yt-dashboard-popup"([^>]*)>',
        r'<div id="yt-dashboard-popup"\1>\n                        <div id="dash-yt-status-dot" style="position: absolute; top: 16px; right: 16px; width: 8px; height: 8px; border-radius: 50%; background-color: #ff4444; box-shadow: 0 0 6px #ff4444;"></div>',
        text
    )
    
    text = re.sub(
        r'border:\s*2psolid\s*#ff0000;?',
        r'border: 2px solid #ff4444;',
        text
    )

# Fix yt-channel-thumb border
text = re.sub(
        r'id="yt-channel-thumb"\s*src=""\s*style="width:\s*20px;\s*height:\s*20px;\s*border-radius:\s*50%;\s*object-fit:\s*cover;\s*border:\s*1px\s*solid\s*rgba\(255,\s*0,\s*0,\s*0\.3\);"',
        r'id="yt-channel-thumb" src="" style="width: 20px; height: 20px; border-radius: 50%; object-fit: cover; border: 2px solid #ff4444;"',
        text
    )

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated HTML borders and dot!")

