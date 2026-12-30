from pathlib import Path
import sqlite3
import pytest
from fastapi.testclient import TestClient
from app import main,storage,terms,access

@pytest.fixture()
def browser(tmp_path,monkeypatch):
    path=tmp_path/'test.db'
    with sqlite3.connect(f'file:{storage.DEFAULT_DB}?immutable=1',uri=True) as src, sqlite3.connect(path) as db:
        src.backup(db)
    monkeypatch.setenv('UNISCHED_DB',str(path))
    with TestClient(main.app) as client:yield client

def test_copy(browser):
    original=storage.get_config()
    src=terms.listing()['active']
    terms.switch('2027–2028','Even',original['revision'])
    p=dict(action='copy',source=src,revision=storage.get_config()['revision'])
    route='/api/planning/change'
    assert browser.post(route,json=p).json()['offerings']==len(original['configuration']['offerings'])
    assert not storage.get_config()['configuration']['subjects']
    p['confirm']=True
    result=browser.post(route,json=p)
    assert result.status_code==200,result.text
    assert storage.get_config()['configuration']['offerings']==original['configuration']['offerings']
    assert browser.post(route,json=p).status_code==409
    p['revision']=result.json()['revision']
    assert browser.post(route,json=p).status_code==422

def test_permissions(browser):
    acct='/api/access/accounts'
    login='/api/access/login'
    data={'password':'Sample-only string','name':'Head'}
    assert browser.post(acct,json=dict(data,role='HOD')).status_code==200
    assert browser.get('/api/config').status_code==401
    assert browser.post(login,json=data).status_code==200
    r=storage.get_generation(36)
    if r['workflow']['state']=='draft':
        res=browser.patch('/api/generations/36/workflow',json=dict(revision=r['workflow']['revision'],action='approve'))
        assert res.status_code==200,res.text
    assert any('approve' in x[-1] for x in browser.get('/api/access/status').json()['history'])
    assert browser.post(acct,json=dict(data,name='Prof',role='Faculty',teacher='t1')).status_code==200
    assert browser.post(login,json=dict(data,name='Prof')).status_code==200
    assert browser.get('/api/access/phone').status_code==200
    assert browser.get('/api/config').status_code==403
    assert browser.get('/api/planning/backup').status_code==403
    assert browser.post(acct,json=dict(data,role='HOD')).status_code==403

def test_daily(browser):
    route='/api/planning/day/36'
    p=dict(day='2026-12-21')
    before=storage.get_generation(36)
    lines=browser.post(route,json=dict(p,kind='view')).json()['lines']
    x=next(x for x in lines if x['choices'] and x['entry']['kind']=='lecture')
    change=dict(p,kind='covered',item=x['id'],value=x['choices'][0])
    assert browser.post(route,json=change).status_code==200
    assert browser.post(route,json=dict(p,kind='holiday')).status_code==422
    assert browser.post(route,json=dict(change,remove=True)).status_code==200
    assert all(x['status']=='Holiday' for x in browser.post(route,json=dict(p,kind='holiday')).json()['lines'])
    assert storage.get_generation(36)==before

def test_alternatives(browser):
    r=browser.post('/api/studio/alternatives/36?locked=1,2&reduce_wait=true')
    assert r.status_code==200,r.text
    for p in r.json()['options']:
        src=storage.get_generation(36)['result']['entries']
        from app.copilot_api import pending
        entries=pending[p['token']][2]['entries']
        assert entries[1:3]==src[1:3]

def test_share_and_brand(browser,monkeypatch):
    import io,base64
    from PIL import Image
    from urllib.request import build_opener,ProxyHandler
    from openpyxl import load_workbook
    r=storage.get_generation(36)
    logo=io.BytesIO()
    Image.new('RGB',(16,16),'green').save(logo,'PNG')
    for fmt in ('pdf','xlsx'):
        response=browser.post('/api/planning/export/36/'+fmt,json=dict(college='Test Institute',logo=base64.b64encode(logo.getvalue()).decode()))
        assert response.status_code==200
        if fmt=='xlsx':assert load_workbook(io.BytesIO(response.content)).active['A1'].value=='Test Institute'
        else:assert response.content.startswith(b'%PDF')
    route='/api/access/share'
    body={'plan':36,'teacher':'t1'}
    if r['workflow']['state']=='draft':
        assert browser.post(route,json=body).status_code==403
        storage.change_workflow(36,r['workflow']['revision'],'approve')
    monkeypatch.setattr(access,'private_addresses',lambda:['127.0.0.1'])
    try:
        link=browser.post(route,json=body).json()
        assert link['matrix']
        phone=build_opener(ProxyHandler({})).open(link['link'],timeout=3).read()
        assert b'Approved weekly plan' in phone
    finally:access.stop(access.server)

def test_regeneration_lock(browser):
    before=storage.get_generation(36)
    es=before['result']['entries']
    pin=next(i for i,e in enumerate(es) if e['group_id']=='g4')
    res=browser.post('/api/planning/regenerate/36',json=dict(locks=[pin],group='g4'))
    assert res.status_code==200,res.text
    data=res.json()
    if 'option' in data:
        from app.copilot_api import pending
        revised=pending[data['option']['token']][2]['entries']
        assert es[pin] in revised
    else:assert 'retained' in data['note']
    assert storage.get_generation(36)==before

def test_bulk_and_rules(browser):
    c=storage.get_config()
    config=c['configuration']
    config['settings']['generation_defaults']={'final_year_from_ten':False}
    assert not main.default_plan(main.Configuration(**config)).settings.final_year_from_ten
    item=next(o for o in config['offerings'] if o['lectures'])
    new=next(t for t in config['teachers'] if t['id']!=item['teacher_id'])
    payload=dict(action='replace',revision=c['revision'],old=item['teacher_id'],new=new['id'],ids=[item['id']])
    preview=browser.post('/api/planning/change',json=payload)
    assert preview.status_code==200 and preview.json()['added']
    assert storage.get_config()['revision']==c['revision']
    assert browser.post('/api/planning/change',json=dict(payload,confirm=True)).status_code==200
