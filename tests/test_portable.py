import hashlib
import json
from io import BytesIO
import pytest
from fastapi import HTTPException
from app import local_ai
import download_model


def test_download_verify_and_reuse(tmp_path,monkeypatch):
    path=tmp_path/'qwen.gguf'
    monkeypatch.setattr(download_model,'DEST',path)
    contents=b'GGUF miniature test only'
    meta={'sha':'version','siblings':[dict(rfilename=download_model.FILENAME,
        size=len(contents),lfs={'sha256':hashlib.sha256(contents).hexdigest()})]}
    responses=[json.dumps(meta).encode(),b'invalid',json.dumps(meta).encode(),contents,json.dumps(meta).encode()]
    monkeypatch.setattr(download_model,'urlopen',lambda *args,**kwargs:BytesIO(responses.pop(0)))
    with pytest.raises(ValueError):
        download_model.download()
    assert not path.exists()
    download_model.download()
    download_model.download()
    assert path.read_bytes()==contents and not responses


def test_llama_protocol(monkeypatch):
    monkeypatch.setattr(local_ai,'start',lambda:None)
    def reply(path,payload):
        assert path=='/v1/chat/completions'
        assert payload['response_format']['schema']=={'type':'object'}
        return {'choices':[{'message':{'content':'{}'},'finish_reason':'stop'}]}
    monkeypatch.setattr(local_ai,'request',reply)
    assert local_ai.chat([],schema={'type':'object'})=='{}'


def test_offline_missing_model(tmp_path,monkeypatch):
    monkeypatch.setattr(local_ai,'WEIGHTS',tmp_path/'absent.gguf')
    with pytest.raises(HTTPException) as err:
        local_ai.chat([])
    assert err.value.status_code==503


def test_busy_request_waits_and_then_runs(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    entered,release=Event(),Event()
    monkeypatch.setattr(local_ai,'start',lambda:None)
    def reply(path,payload):
        entered.set()
        assert release.wait(3)
        return {'choices':[{'message':{'content':'OK'},'finish_reason':'stop'}]}
    monkeypatch.setattr(local_ai,'request',reply)
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(local_ai.chat,[])
        assert entered.wait(2)
        second=pool.submit(local_ai.chat,[])
        assert local_ai.busy()
        release.set()
        assert first.result()==second.result()=='OK'
    assert not local_ai.busy()
