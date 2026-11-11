import re

filepath = 'premiere-mcp-bridge/index.html'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

old_res = """<select id="resolution-select" class="modern-select">
                        <option value="1080p" selected>1080p</option>
                        <option value="2K">2K</option>
                        <option value="4K">4K</option>
                    </select>"""

new_res = """<select id="resolution-select" class="modern-select">
                        <option value="720p">720p</option>
                        <option value="1080p" selected>1080p</option>
                        <option value="2K">2K</option>
                        <option value="4K">4K</option>
                    </select>"""

if old_res in text:
    text = text.replace(old_res, new_res)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Replaced in index.html!")
else:
    print("Not found in index.html, it might have different spacing. Let's try regex.")
    text = re.sub(
        r'<select id="resolution-select" class="modern-select">\s*<option value="1080p" selected>1080p</option>\s*<option value="2K">2K</option>\s*<option value="4K">4K</option>\s*</select>',
        r'<select id="resolution-select" class="modern-select">\n                        <option value="720p">720p</option>\n                        <option value="1080p" selected>1080p</option>\n                        <option value="2K">2K</option>\n                        <option value="4K">4K</option>\n                    </select>',
        text
    )
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Replaced in index.html using regex!")

