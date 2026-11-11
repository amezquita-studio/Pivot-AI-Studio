import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Replace the alert that is bothering the user
old_text = """            } else if (data.error) {
                document.getElementById('dash-yt-auth-container').style.display = 'block';
                document.getElementById('dash-yt-analytics').style.display = 'none';
                console.error("Error analíticas:", data.error);
                alert("Hubo un error de conexión con YouTube Analytics. Revisa tu internet o adblocker:\\n" + data.error);
            }"""

new_text = """            } else if (data.error) {
                document.getElementById('dash-yt-auth-container').style.display = 'block';
                document.getElementById('dash-yt-analytics').style.display = 'none';
                console.error("Error analíticas:", data.error);
                // No mostrar alert molestoso, solo reflejarlo en la UI si está abierto
                const dashName = document.getElementById('dash-yt-name');
                if (dashName) dashName.textContent = "Error de Conexión (YouTube Analytics)";
            }"""

if old_text in text:
    text = text.replace(old_text, new_text)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Fixed alert in main.js")
else:
    print("Could not find the exact text in main.js")

