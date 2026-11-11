import os, zipfile, time, sys
t=time.time()
src=os.path.expanduser('~/mnt/Local--Python/pythoncore-3.14-64')
out='_archivo/tmp_build/py314_base.zip'
SKIP_DIRS={'site-packages','test','idlelib','ensurepip','__pycache__','turtledemo','demos','nmake','Doc','include','libs','share','Scripts'}
n=0
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for dp,dn,fn in os.walk(src):
        dn[:]=[d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if f.endswith(('.lib','.sh','.pyc','.cat')) or f=='__install__.json': continue
            p=os.path.join(dp,f); z.write(p, os.path.relpath(p,src)); n+=1
print('files',n,'size',os.path.getsize(out),'t',round(time.time()-t,1))
