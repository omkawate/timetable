"""Install an explicitly staged local SmartSched patch on next start."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import re,os,sys
ROOT=Path(__file__).resolve().parent
TOOLS={'restore_snapshot.py','Restore SmartSched.cmd','portable_start.py','download_model.py','offline_update.py','Stage SmartSched update.cmd','Download Qwen.cmd','requirements.txt'}

def contents(raw):
    with ZipFile(BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist())>35000000:raise ValueError('Select a small program update, not a full installer.')
        files={}
        for entry in z.infolist():
            if entry.is_dir():continue
            name=entry.filename
            if not (re.fullmatch(r'(app|static|pypdf)/[A-Za-z0-9_./-]+',name) or name in TOOLS or re.fullmatch(r'[A-Za-z_0-9-]+\.txt',name)):
                raise ValueError('Unexpected path '+name)
            if any(not part or part.startswith('.') or part.endswith('.') for part in name.split('/')):raise ValueError('Unsafe path')
            if name.lower() in files:raise ValueError('Duplicate path')
            data=z.read(entry)
            if name.endswith('.py'):compile(data,name,'exec')
            files[name.lower()]=(name,data)
        if 'app/main.py' not in files or 'static/index.html' not in files:raise ValueError('Not a SmartSched patch')
        return list(files.values())

def stage(root,raw):
    contents(raw)
    folder=root/'updates'
    folder.mkdir(exist_ok=True)
    (folder/'next.zip').write_bytes(raw)
    (folder/'approved.sha256').write_text(sha256(raw).hexdigest(),encoding='ascii')

def apply(root=ROOT):
    folder=root/'updates'
    approval=folder/'approved.sha256'
    if not approval.is_file():return False
    raw=(folder/'next.zip').read_bytes()
    if sha256(raw).hexdigest()!=approval.read_text(encoding='ascii'):raise ValueError('The approved update file changed.')
    files=contents(raw)
    original={}
    for name,data in files:
        path=root/name
        if path.resolve()!=path.absolute():raise ValueError('Linked destinations are not allowed.')
        original[name]=path.read_bytes() if path.exists() else None
    with ZipFile(folder/('previous-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.zip'),'w',ZIP_DEFLATED) as out:
        for name,data in original.items():
            if data is not None:out.writestr(name,data)
    done=[]
    try:
        for name,data in files:
            path=root/name
            path.parent.mkdir(exist_ok=True,parents=True)
            temp=path.with_name(path.name+'.updating')
            with temp.open('xb') as f:f.write(data)
            os.replace(temp,path)
            done.append(name)
        approval.unlink()
    except Exception:
        for name in reversed(done):
            if original[name] is None:(root/name).unlink()
            else:(root/name).write_bytes(original[name])
        raise
    return True

if __name__=='__main__':
    path=Path(input('Paste the path of a trusted SmartSched update ZIP and press Enter. ').strip().strip('"'))
    raw=path.read_bytes()
    print(len(contents(raw)),'program files. SHA-256',sha256(raw).hexdigest())
    print('Only install software from a trusted source. Database and AI folders stay unchanged.')
    if input('Type INSTALL to apply this package on the next launch. ')=='INSTALL':
        stage(ROOT,raw)
        print('Ready. Close SmartSched and reopen it.')
