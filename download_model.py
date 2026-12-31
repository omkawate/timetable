"""One-time verified download. No academic data is read or transmitted."""
import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen

REPO='Qwen/Qwen2.5-1.5B-Instruct-GGUF'
FILENAME='qwen2.5-1.5b-instruct-q4_k_m.gguf'
DEST=Path(__file__).resolve().parent/'AI'/FILENAME


def download():
    DEST.parent.mkdir(exist_ok=True)
    print('Checking the official Qwen release...',flush=True)
    with urlopen('https://huggingface.co/api/models/'+REPO+'?blobs=true',timeout=45) as response:
        info=json.load(response)
    item=next(x for x in info['siblings'] if x['rfilename'].lower()==FILENAME)
    size=item['size']
    expected=item['lfs']['sha256']
    if DEST.exists() and DEST.stat().st_size==size:
        with DEST.open('rb') as src:
            digest = hashlib.sha256()
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
            if digest.hexdigest() == expected:
                print('Qwen already verified.')
                return
    url='https://huggingface.co/'+REPO+'/resolve/'+info['sha']+'/'+item['rfilename']
    temp=DEST.with_suffix('.part')
    digest=hashlib.sha256()
    try:
        with urlopen(url,timeout=120) as response,temp.open('wb') as out:
            while chunk:=response.read(1024*1024):
                out.write(chunk)
                digest.update(chunk)
                print(f'\rQwen download {out.tell()*100/size:5.1f}%',end='',flush=True)
        if temp.stat().st_size!=size or digest.hexdigest()!=expected:
            raise ValueError('Downloaded file failed verification. Retry the download.')
        os.replace(temp,DEST)
        print('\nVerified. Copy the entire SmartSched folder for offline use.')
    finally:
        temp.unlink(missing_ok=True)


if __name__=='__main__':
    download()
