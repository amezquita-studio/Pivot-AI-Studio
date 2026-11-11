import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Remove the injected green logic from loadYouTubeStats
green_logic = """                // Color connected (Green)
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#10b981';
                    statusDot.style.boxShadow = '0 0 8px #10b981';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#10b981';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#10b981';"""

text = text.replace(green_logic, "")

# 2. Remove the injected red logic from loadYouTubeStats
red_logic = """                // Color disconnected (Red)
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#ff4444';
                    statusDot.style.boxShadow = '0 0 8px #ff4444';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#ff4444';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#ff4444';"""

text = text.replace(red_logic, "")

# 3. Inject the green logic into fetchYouTubeAnalytics success block
# Let's find: document.getElementById('dash-yt-analytics').style.display = 'flex';
# And inject the green logic right after it.

new_success = """document.getElementById('dash-yt-analytics').style.display = 'flex';

                // SUCCESS: Turn Green
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#10b981';
                    statusDot.style.boxShadow = '0 0 8px #10b981';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#10b981';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#10b981';"""

text = text.replace("document.getElementById('dash-yt-analytics').style.display = 'flex';", new_success)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Restored strictly analytics-based color logic!")

