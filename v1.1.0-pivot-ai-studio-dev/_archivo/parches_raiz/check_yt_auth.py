with open('yt_auth.py', 'r', encoding='utf-8') as f:
    text = f.read()
idx = text.find('with open(token_path, "w")')
if idx != -1:
    print(text[max(0, idx-200):idx+500].encode('ascii', 'ignore').decode('ascii'))
else:
    print('Not found')

