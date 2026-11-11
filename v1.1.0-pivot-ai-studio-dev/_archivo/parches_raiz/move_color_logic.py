import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Remove the color overrides from fetchYouTubeAnalytics
# Success block
text = re.sub(
    r'const statusDot = document\.getElementById\(\'dash-yt-status-dot\'\);\s*if \(statusDot\) \{\s*statusDot\.style\.backgroundColor = \'#10b981\';\s*statusDot\.style\.boxShadow = \'0 0 8px #10b981\';\s*\}\s*const popupThumb = document\.getElementById\(\'dash-yt-thumb\'\);\s*if \(popupThumb\) popupThumb\.style\.borderColor = \'#10b981\';\s*const mainThumb = document\.getElementById\(\'yt-channel-thumb\'\);\s*if \(mainThumb\) mainThumb\.style\.borderColor = \'#10b981\';',
    '',
    text
)

# Error block
text = re.sub(
    r'const statusDot = document\.getElementById\(\'dash-yt-status-dot\'\);\s*if \(statusDot\) \{\s*statusDot\.style\.backgroundColor = \'#ff4444\';\s*statusDot\.style\.boxShadow = \'0 0 8px #ff4444\';\s*\}\s*const popupThumb = document\.getElementById\(\'dash-yt-thumb\'\);\s*if \(popupThumb\) popupThumb\.style\.borderColor = \'#ff4444\';\s*const mainThumb = document\.getElementById\(\'yt-channel-thumb\'\);\s*if \(mainThumb\) mainThumb\.style\.borderColor = \'#ff4444\';',
    '',
    text
)

# 2. Inject color updates into loadYouTubeStats

new_success_stats = """if (data.stats) {
                // Color connected (Green)
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#10b981';
                    statusDot.style.boxShadow = '0 0 8px #10b981';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#10b981';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#10b981';
                
                // Widget inline"""

text = text.replace("if (data.stats) {\n                // Widget inline", new_success_stats)

new_error_stats = """} else if (data.error) {
                // Color disconnected (Red)
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#ff4444';
                    statusDot.style.boxShadow = '0 0 8px #ff4444';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#ff4444';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#ff4444';
                
                document.getElementById('yt-channel-name').textContent = 'Error API';"""

text = text.replace("} else if (data.error) {\n                document.getElementById('yt-channel-name').textContent = 'Error API';", new_error_stats)

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(text)

print("Moved color logic to loadYouTubeStats!")

