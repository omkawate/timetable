"""One private llama.cpp child for this SmartSched process."""
import atexit
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from http.client import HTTPConnection, HTTPException as ProtocolError
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / 'AI'
MODEL = 'Qwen2.5-1.5B-Instruct'
WEIGHTS = AI / 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
ENGINE = AI / ('llama-server.exe' if os.name=='nt' else 'llama-server')
_lock = threading.Lock()
_token = secrets.token_urlsafe(32)
_process = None
_port = None


def busy():
    return _lock.locked()


def available():
    return ENGINE.is_file() and WEIGHTS.is_file() and WEIGHTS.stat().st_size > 500_000_000


def stop():
    global _process
    if _process and _process.poll() is None:
        _process.terminate()
        try:
            _process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _process.kill()
            _process.wait()
    _process = None


atexit.register(stop)


def request(path, payload=None):
    conn=HTTPConnection('127.0.0.1',_port,timeout=300 if payload else 2)
    try:
        conn.request('POST' if payload else 'GET',path,json.dumps(payload) if payload else None,
                     {'Content-Type':'application/json','Authorization':'Bearer '+_token})
        response=conn.getresponse()
        if response.status!=200:
            raise ValueError('Server returned '+str(response.status))
        return json.loads(response.read(2_000_000))
    finally:
        conn.close()


def start():
    global _process,_port
    if _process and _process.poll() is None:
        return
    if not available():
        raise HTTPException(503,'Qwen is missing. Run Download Qwen.cmd once in the extracted folder.')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        _port=sock.getsockname()[1]
    args=[str(ENGINE),'-m',str(WEIGHTS),'--host','127.0.0.1','--port',str(_port),
          '--api-key',_token,'--no-webui','--parallel','1','-c','8192','-ngl','0',
          '-t',str(min(6,max(1,(os.cpu_count() or 2)-1)))]
    with (AI/'engine.log').open('wb') as log:
        _process=subprocess.Popen(args,cwd=AI,stdout=log,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    deadline=time.monotonic()+100
    while time.monotonic()<deadline and _process.poll() is None:
        try:
            if request('/health').get('status')=='ok':
                return
        except (ProtocolError,OSError,ValueError):
            pass
        time.sleep(.25)
    stop()
    raise HTTPException(503,'The bundled engine could not start. Check AI/engine.log and available memory.')


def chat(messages, *, schema=None, limit=4096):
    payload=dict(messages=messages,temperature=0,stream=False,max_tokens=limit)
    if schema:
        payload['response_format']={'type':'json_object','schema':schema}
    # Serialize import and chat requests on the single llama.cpp decoding slot.
    if not _lock.acquire(timeout=1 if schema and 'rows' in schema.get('properties',{}) else (90 if schema and limit>256 else 1)):
        raise HTTPException(503,'The previous local AI task is still running. Please retry shortly.')
    try:
        start()
        choice=request('/v1/chat/completions',payload)['choices'][0]
        if choice['finish_reason']!='stop':
            raise HTTPException(422,'Incomplete response. Try a smaller section.')
        return choice['message']['content']
    except (KeyError,IndexError,TypeError,ProtocolError,OSError,ValueError) as exc:
        stop()
        if schema and 'rows' in schema.get('properties',{}):
            if isinstance(exc,TimeoutError):
                reason='Qwen timed out on this section.'
            elif isinstance(exc,(ProtocolError,OSError)):
                reason='The local model stopped responding. Check available memory and AI/engine.log.'
            else:
                reason='The local engine rejected the request or returned unreadable data. Check AI/engine.log.'
            raise HTTPException(503,reason) from exc
        raise HTTPException(503,'Local AI could not finish. Check AI/engine.log or use a shorter section.') from exc
    finally:
        _lock.release()

SIZES=('1.5B','3B','7B','14B')
def weight(size):
    return AI/f'qwen2.5-{size.lower()}-instruct-q4_k_m.gguf'

def models():
    return [dict(size=x,file=weight(x).name,installed=weight(x).is_file() and weight(x).stat().st_size>500_000_000) for x in SIZES]

def select(size,persist=True):
    global WEIGHTS,MODEL
    if size not in SIZES or not any(x['size']==size and x['installed'] for x in models()):
        raise HTTPException(422,'Place the listed GGUF file in the AI folder first.')
    if not _lock.acquire(False):raise HTTPException(409,'Wait for the active model request to finish.')
    try:
        if persist:(AI/'selected.txt').write_text(size,encoding='ascii')
        stop()
        WEIGHTS=weight(size)
        MODEL=f'Qwen2.5-{size}-Instruct'
    finally:_lock.release()

if (AI/'selected.txt').is_file():
    try:select((AI/'selected.txt').read_text(encoding='ascii').strip(),False)
    except (OSError,HTTPException,UnicodeError):pass
