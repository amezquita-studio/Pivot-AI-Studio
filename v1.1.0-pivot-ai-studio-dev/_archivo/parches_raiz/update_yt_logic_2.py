import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

success_block = """            } else if (data.analytics) {
                const a = data.analytics;
                document.getElementById('dash-yt-auth-container').style.display = 'none';
                document.getElementById('dash-yt-analytics').style.display = 'flex';

                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#10b981';
                    statusDot.style.boxShadow = '0 0 8px #10b981';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#10b981';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#10b981';"""

error_block = """            } else if (data.error) {
                document.getElementById('dash-yt-auth-container').style.display = 'block';
                document.getElementById('dash-yt-analytics').style.display = 'none';
                console.error("Error analíticas:", data.error);
                
                const statusDot = document.getElementById('dash-yt-status-dot');
                if (statusDot) {
                    statusDot.style.backgroundColor = '#ff4444';
                    statusDot.style.boxShadow = '0 0 8px #ff4444';
                }
                const popupThumb = document.getElementById('dash-yt-thumb');
                if (popupThumb) popupThumb.style.borderColor = '#ff4444';
                const mainThumb = document.getElementById('yt-channel-thumb');
                if (mainThumb) mainThumb.style.borderColor = '#ff4444';
            }"""

# Inject success block
text = re.sub(
    r'\} else if \(data\.analytics\) \{\s*const a = data\.analytics;\s*document\.getElementById\(\'dash-yt-auth-container\'\)\.style\.display = \'none\';\s*document\.getElementById\(\'dash-yt-analytics\'\)\.style\.display = \'flex\';',
    success_block,
    text
)

# Inject error block (since I already removed dashName override previously)
# Wait! Let's check what error block looks like currently.

