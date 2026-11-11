import json
import re
import sys

log_path = r'C:\Users\soyjh\.gemini\antigravity\brain\74b54977-a984-4f8e-b918-9858021c4ec4\.system_generated\logs\transcript.jsonl'
with open(log_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

found = False
for line in reversed(lines):
    if 'DOCTYPE html' in line:
        data = json.loads(line)
        content = json.dumps(data)
        matches = re.findall(r'<!DOCTYPE html>.*?</html>', content, re.IGNORECASE | re.DOTALL)
        for match in matches:
            # Reconstruct the escaped newlines and quotes
            match = match.replace('\\n', '\n').replace('\\r', '\r').replace('\\"', '"')
            if len(match) > 40000:
                print('FOUND IT IN LOG! Length:', len(match))
                with open('premiere-mcp-bridge/index.html', 'w', encoding='utf-8') as out:
                    out.write(match)
                found = True
                sys.exit(0)

print('Not found in log')

