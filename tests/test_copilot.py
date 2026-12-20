from test_smart_import import client
from app import storage
from app.analytics import analyze

def test_approval(client):
    r=storage.get_generation(32)
    count=len(storage.generations())
    p=client.post('/api/copilot/preview',json={'question':'Take version 32, resolve faculty timing exceptions, keep second-year lectures unchanged, preserve Friday projects and generate the best possible alternative.'}).json()
    assert p['before']['late']==19
    assert p['after']['late']<19 and p['changes']
    assert 'Third-year lectures may move' in p['scope']
    assert len(storage.generations())==count
    path='/api/copilot/'+p['token']+'/approve'
    saved=client.post(path).json()
    assert client.post(path).status_code==409
    new=storage.get_generation(saved['id'])
    assert r==storage.get_generation(32)
    assert new['config']==r['config'] and new['academic_term']==r['academic_term']
    assert new['workflow']['state']=='draft' and not new['workflow']['locked']
    assert new['result']['parent_generation_id']==32
    assert analyze(new)['hard_conflicts']==0
    assert analyze(new)['internal_gaps']==0
    for x,y in zip(r['result']['entries'],new['result']['entries'],strict=True):
        if x['kind']!='lab':assert x==y

def test_reject_stale(client):
    p=client.post('/api/copilot/preview',json={'question':'Improve timing v32','labs_only':True}).json()
    with storage.connect() as db:
        db.execute("UPDATE generations SET name='New name' WHERE id=32")
    assert client.post('/api/copilot/'+p['token']+'/approve').status_code==409

def test_protection(client):
    p=client.post('/api/copilot/preview',json={'question':'Fix late labs version 36, keep second year and third year unchanged.'}).json()
    assert p['before']['late']==4
    assert 'token' not in p
    assert client.post('/api/copilot/preview',json={'question':'Fix late labs versions 35 and 36'}).status_code==422

def test_version36_preview(client):
    source=storage.get_generation(36)
    q='Take version 36, resolve faculty timing exceptions, keep second-year lectures unchanged, preserve Friday projects and generate the best possible alternative.'
    data=client.post('/api/copilot/preview',json={'question':q}).json()
    assert data['before']['late']==4 and data['after']['late']==3
    assert data['after']['conflicts']==data['after']['gaps']==0
    assert data['after']['rooms']==data['before']['rooms']
    assert storage.get_generation(36)==source
    new=client.post('/api/copilot/'+data['token']+'/approve').json()
    entries=storage.get_generation(new['id'])['result']['entries']
    groups={g['id']:g['semester'] for g in source['config']['groups']}
    for e,o in zip(entries,source['result']['entries'],strict=True):
        if o['kind'] in ('tutorial','project') or groups[o['group_id']]==8 or (o['kind']=='lecture' and groups[o['group_id']]==4):
            assert e==o
    assert storage.get_generation(36)==source
