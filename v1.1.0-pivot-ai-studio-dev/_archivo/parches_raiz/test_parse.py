import json
import re

text = '''[
    {
        "reel_id": 1,
        "fragments": [
            {"start": "01:05.0", "end": "01:12.5"},
            {"start": "01:15.0", "end": "01:40.0"}
        ]
    },
    {
        "reel_id": 2,
        "fragments": [
            {"start": "02:10.0", "end": "02:50.0"}
        ]
    }
]'''

text = text.strip()
if text.startswith('```json'): text = text[7:]
if text.endswith('```'): text = text[:-3]
text = text.strip()

parsed_json = []
try:
    parsed_json = json.loads(text)
except json.JSONDecodeError as e:
    parsed_json = []

if not parsed_json or not isinstance(parsed_json, list):
    import re
    parsed_json = []
    reel_blocks = re.split(r'"reel_id"\s*:', text)[1:]
    for i, block in enumerate(reel_blocks):
        reel = {'reel_id': i + 1, 'fragments': []}
        for match in re.finditer(r'"start"\s*:\s*"([^"]+)"\s*,\s*"end"\s*:\s*"([^"]+)"', block):
            reel['fragments'].append({'start': match.group(1), 'end': match.group(2)})
        if reel['fragments']:
            parsed_json.append(reel)

print(f'Parsed: {len(parsed_json)} reels')

# Test fallback logic
total_valid_reels = parsed_json
dur = 20.0
inPoint = 0.0

if len(total_valid_reels) < 15:
    faltan = 15 - len(total_valid_reels)
    current_scan_time = 0.0
    required_gap = 45.0
    
    while faltan > 0:
        if current_scan_time + 30.0 > dur:
            current_scan_time = 0.0
            required_gap -= 15.0
            if required_gap < 0:
                required_gap = 0.0
        
        conflict = False
        if required_gap > 0:
            for r in total_valid_reels:
                try:
                    # In test, start might be a string like '01:05.0', fallback expects float
                    e_s = 0.0 # dummy
                except:
                    pass
        
        if not conflict:
            s1 = current_scan_time
            e1 = min(s1 + 14.5, dur - 1.0)
            s2 = min(e1 + 0.5, dur - 0.5)
            e2 = min(s2 + 14.5, dur)
            
            reel = {
                'reel_id': len(total_valid_reels) + 1,
                'fragments': [
                    {'start': round(max(0.0, s1) + inPoint, 2), 'end': round(max(0.1, e1) + inPoint, 2)},
                    {'start': round(max(0.0, s2) + inPoint, 2), 'end': round(max(0.1, e2) + inPoint, 2)}
                ]
            }
            total_valid_reels.append(reel)
            faltan -= 1
            current_scan_time += 45.0
        else:
            current_scan_time += 10.0

print(f'Total reels generated: {len(total_valid_reels)}')

