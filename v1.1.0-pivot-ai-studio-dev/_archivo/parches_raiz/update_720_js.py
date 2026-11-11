import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

old_res = """                resolutionSelect.innerHTML = `
                    <option value="1080p" selected>1080p</option>
                    <option value="2K">2K</option>
                    <option value="4K">4K</option>
                `;"""

new_res = """                resolutionSelect.innerHTML = `
                    <option value="720p">720p</option>
                    <option value="1080p" selected>1080p</option>
                    <option value="2K">2K</option>
                    <option value="4K">4K</option>
                `;"""

if old_res in text:
    text = text.replace(old_res, new_res)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Replaced in main.js!")
else:
    print("Not found in main.js, it might have different spacing. Let's try regex.")
    text = re.sub(
        r'resolutionSelect\.innerHTML\s*=\s*`\s*<option value="1080p" selected>1080p</option>\s*<option value="2K">2K</option>\s*<option value="4K">4K</option>\s*`;',
        r'resolutionSelect.innerHTML = `\n                    <option value="720p">720p</option>\n                    <option value="1080p" selected>1080p</option>\n                    <option value="2K">2K</option>\n                    <option value="4K">4K</option>\n                `;',
        text
    )
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Replaced in main.js using regex!")

