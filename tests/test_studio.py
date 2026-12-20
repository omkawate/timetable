from test_smart_import import client
from app import storage,local_ai,studio
from restore_snapshot import restore
from reportlab.pdfgen import canvas
from io import BytesIO
import sqlite3,json

def test_tools(client,monkeypatch):
    res=client.get('/api/studio/audit/36').json()
    assert res['late']==4 and res['hard']==0 and res['completion']==100 and res['tutorials']=='9/9'
    assert res['departments']
    assert client.get('/api/studio/compare/35/36').json()['changes']
    response=client.post('/api/studio/alternatives/36').json()
    assert len(response['options'])>=2
    assert response['options'][0]['report']['score']>res['score']
    assert all(not x['report']['hard'] and not x['report']['gaps'] for x in response['options'])
    r=storage.get_generation(36)
    e=r['result']['entries'][129]
    d=client.post('/api/studio/move/36',json={'index':129,'day':1,'slot':2,'keep_room':True})
    assert d.status_code==422 and 'overlapping' in d.text
    assert storage.get_generation(36)==r
    ids={t['short_code']:t['id'] for t in r['config']['teachers']}
    for action in ('record','check','remove'):
        result=client.post('/api/studio/leave/36',json={'day':'2027-01-06','teacher':ids['JRG'],'action':action}).json()
        assert bool(result['absent'])==(action!='remove')
        assert 'Wednesday' in result['text']
    monkeypatch.setattr(local_ai,'available',lambda:True)
    monkeypatch.setattr(local_ai,'chat',lambda *a,**kwargs:json.dumps(dict(task='load',faculty='PMN',day='',time='')))
    result=client.post('/api/assistant/interpret',json=dict(question='how many hours for her?',generation_id=36)).json()
    assert 'Pallavi' in result['answer'] and 'Bhaskarwar' not in result['answer']
    monkeypatch.setattr(local_ai,'chat',lambda *a,**kw:'{"task":"edit"}')
    assert client.post('/api/assistant/interpret',json=dict(question='do this',generation_id=36)).status_code==422

def test_pdf(client):
    doc=BytesIO()
    pdf=canvas.Canvas(doc)
    pdf.drawString(20,100,'SE A Maths 3 lectures')
    pdf.save()
    data=client.post('/api/smart/document',files={'file':('term.pdf',doc.getvalue())})
    assert 'Maths' in data.json()['text']

def test_snapshot_restore(client,tmp_path):
    name=client.post('/api/studio/backup').json()['file']
    src=studio.backups()/name
    root=tmp_path/'restore'
    folder=root/'data'/'snapshots'
    folder.mkdir(parents=True)
    snapshot=folder/name
    snapshot.write_bytes(src.read_bytes())
    restore(root,snapshot)
    previous=restore(root,snapshot)
    assert previous.exists()
    with sqlite3.connect(root/'data'/'unisched.db') as db:
        assert db.execute('SELECT count(*) FROM generations').fetchone()[0]>=24

def test_ocr(client):
    import shutil,pytest
    from PIL import Image,ImageDraw,ImageFont
    if not shutil.which('tesseract'):pytest.skip('Tesseract unavailable')
    try:font=ImageFont.truetype('DejaVuSans.ttf',49)
    except OSError:pytest.skip('No test font')
    img=Image.new('RGB',(1100,130),'white')
    ImageDraw.Draw(img).text((32,26),'OPERATING SYSTEMS 3 LECTURES',font=font,fill='black')
    stream=BytesIO()
    img.save(stream,'PNG')
    result=client.post('/api/smart/document',files={'file':('test.png',stream.getvalue())})
    assert 'OPERATING SYSTEMS' in result.json()['text']

def test_update(tmp_path):
    from offline_update import stage,apply
    from zipfile import ZipFile
    import pytest
    data=tmp_path/'data'
    data.mkdir()
    db=data/'unisched.db'
    db.write_bytes(b'unmodified')
    stream=BytesIO()
    with ZipFile(stream,'w') as archive:
        archive.writestr('app/main.py','version=5')
        archive.writestr('static/index.html','app')
    stage(tmp_path,stream.getvalue())
    assert apply(tmp_path) and not apply(tmp_path)
    assert db.read_bytes()==b'unmodified'
    assert (tmp_path/'app'/'main.py').read_text()=='version=5'
    with ZipFile(stream,'a') as archive:archive.writestr('data/unisched.db','replacement')
    with pytest.raises(ValueError):stage(tmp_path,stream.getvalue())

def test_voice_followup_and_cover(client):
    post=lambda q,h=[]:client.post('/api/assistant/ask',json=dict(generation_id=36,question=q,history=h)).json()['answer']
    assert 'Bhaskarwar' in post('how many hours does she teach?',[{'role':'user','content':'show RVB schedule'}])
    assert 'Gaidhane' in post('JRG is absent Wednesday. Who can cover?')
