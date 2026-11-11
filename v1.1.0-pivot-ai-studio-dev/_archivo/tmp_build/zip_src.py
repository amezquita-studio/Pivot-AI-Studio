import os, zipfile, sys, time
t=time.time()
root='.'
EXD={'_archivo','experimental','__pycache__','.git','dist','bin','_backups'}
out='_archivo/tmp_build/plugin_src.zip'
n=0
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for dp,dn,fn in os.walk(root):
        dn[:]=[d for d in dn if d not in EXD]
        for f in fn:
            if f in ('.env','config.json','license.json','yt_tokens.json','google_oauth_client.json','bridge.config.json') or f.endswith('_state.json') or f=='intent_vars.json': continue
            p=os.path.join(dp,f); z.write(p, os.path.relpath(p,root)); n+=1
print('files',n,'size',os.path.getsize(out),'t',round(time.time()-t,1))
