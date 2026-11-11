import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

replacement = """            } else if (data.error) {
                document.getElementById('dash-yt-auth-container').style.display = 'block';
                document.getElementById('dash-yt-analytics').style.display = 'none';
                console.error("Error analíticas:", data.error);
                alert("Hubo un error de conexión con YouTube Analytics. Revisa tu internet o adblocker:\\n" + data.error);
            } else if (data.analytics) {"""

text = text.replace("} else if (data.analytics) {", replacement)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Added error handling to main.js!")

