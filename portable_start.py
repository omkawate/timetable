"""Portable Windows entry point."""
import ctypes
import os
from pathlib import Path
import socket
import threading
import time
import webbrowser

ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ['UNISCHED_DB']=str(ROOT/'data'/'unisched.db')
from offline_update import apply
if __name__=='__main__':
    if apply():print('Approved offline update installed.')
from download_model import DEST, download
import uvicorn


def browser(port):
    for _ in range(120):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.5):
                webbrowser.open(f'http://127.0.0.1:{port}/')
                return
        except OSError:
            time.sleep(.25)


def main():
    print('SmartSched | Designed & Developed by Om Kawate',flush=True)
    from app.local_ai import available
    if not available():
        box=ctypes.windll.user32.MessageBoxW
        if box(None,'Download the free Qwen model now (about 1.1 GB)?\n\nChoose Yes once on your first computer. After download, copy the entire folder for offline use. Choose No to use scheduling without AI.', 'SmartSched - Optional offline AI',0x24)==6:
            try:
                download()
            except Exception as exc:
                print('Download failed:',exc)
                box(None,'Qwen could not be downloaded. Run Download Qwen.cmd later. Scheduling is still available.', 'SmartSched',0x30)
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1',8000))
        except OSError:
            sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        print(f'Open http://127.0.0.1:{port} and keep this window open. Press Ctrl+C to stop.')
        threading.Thread(target=browser,args=(port,),daemon=True).start()
        uvicorn.Server(uvicorn.Config('app.main:app',host='127.0.0.1',port=port)).run(sockets=[sock])


if __name__=='__main__':
    main()
