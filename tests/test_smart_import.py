import json
import sqlite3
from io import BytesIO
from zipfile import ZipFile
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from app import smart_import as smart,storage
from app.main import app


@pytest.fixture
def client(tmp_path,monkeypatch):
    db=tmp_path/'test.db'
    with sqlite3.connect(f'file:{storage.DEFAULT_DB}?immutable=1',uri=True) as src,sqlite3.connect(db) as dst:
        src.backup(dst)
    monkeypatch.setenv('UNISCHED_DB',str(db))
    with TestClient(app) as test:
        yield test


def body(rows):
    return dict(rows=rows,revision=storage.get_config()['revision'],term=smart.terms.listing()['active'],department='it')


def test_import(client,tmp_path):
    before=storage.get_config()
    history=storage.get_generation(36)
    result=client.post('/api/smart/extract',json={'structured':True,'text':
        'SE|A||lecture|New subject|NEW44|RVB|3\nSE|A|A1|lab|Practical|NEW45|KJ|1\n|||timing|||PMN||09:15|17:00'})
    payload=body(result.json()['rows'])
    assert client.post('/api/smart/preview',json=payload).status_code==200
    assert client.post('/api/smart/commit',json=payload).status_code==422
    assert storage.get_config()==before
    payload['confirm']=True
    saved=client.post('/api/smart/commit',json=payload)
    assert saved.status_code==200,saved.text
    backup=tmp_path/'backups'/saved.json()['backup']
    with sqlite3.connect(backup) as db:
        assert db.execute('select revision from configuration').fetchone()[0]==before['revision']
    assert storage.get_generation(36)==history
    assert len(storage.get_config()['configuration']['offerings'])==len(before['configuration']['offerings'])+2
    assert client.post('/api/smart/commit',json=payload).status_code==409
    assert client.post('/api/smart/preview',json=body(payload['rows'])).status_code==422


def test_qwen_contract(client,monkeypatch):
    def simulate(messages,schema):
        assert messages[-1]['content']=='SE-A Test TEST42 RVB' and 'rows' in schema['properties']
        return json.dumps({'rows':[dict(year='SE',division='A',kind='lecture',faculty='RVB',subject='Test',code='TEST42')]})
    monkeypatch.setattr(smart.local_ai,'chat',simulate)
    rows=client.post('/api/smart/extract',json=dict(text='SE-A Test TEST42 RVB')).json()['rows']
    assert rows[0]['count']=='3'
    assert client.post('/api/smart/preview',json=body(rows)).status_code==200
    monkeypatch.setattr(smart.local_ai,'chat',lambda *args,**kwargs:'{')
    assert client.post('/api/smart/extract',json=dict(text='Test')).status_code==422


def test_files(client):
    word=BytesIO()
    with ZipFile(word,'w') as z:
        z.writestr('word/document.xml','<doc><p><t>SE A</t></p><p><t>RVB</t></p></doc>')
    excel=BytesIO()
    book=Workbook()
    book.active.append(['SE','A','RVB'])
    book.save(excel)
    for name,data,expected in [('plan.docx',word,'SE A\nRVB'),('plan.xlsx',excel,'SE\tA\tRVB')]:
        assert client.post('/api/smart/document',files=dict(file=(name,data.getvalue()))).json()['text']==expected


def test_atomic(client):
    previous=storage.get_config()
    rows=[dict(kind='timing',faculty='PMN',arrival='09:45',departure='17:45'),
          dict(kind='lab',year='SE',division='A',batch='A9',faculty='RVB',subject='New',code='N1',count='1')]
    assert client.post('/api/smart/commit',json={**body(rows),'confirm':True}).status_code==422
    assert storage.get_config()==previous


def test_local_explanation(client,monkeypatch):
    def simulate(messages,limit):
        assert 'Explain conflicts in this timetable' in messages[-1]['content']
        assert 'previous question' in messages[-1]['content']
        return 'Review the verified checks.'
    monkeypatch.setattr(smart.local_ai,'chat',simulate)
    data=client.post('/api/assistant/ask',json=dict(question='Explain conflicts in this timetable',generation_id=36,mode='qwen',history=[dict(role='user',content='previous question')])).json()
    assert data['mode']=='qwen' and data['local_answer']


def test_clash_question_while_busy(client):
    assert client.get('/favicon.ico').status_code==200
    with smart.local_ai._lock:
        result=client.post('/api/assistant/ask',json=dict(question='is it no clash?',generation_id=36,mode='qwen')).json()
    assert result['mode']=='local' and result['online_error'] is None
    assert 'no scheduling clashes' in result['answer']
    assert '4 labs' in result['answer']
    assert 'OpenAI' not in result['answer']

@pytest.mark.parametrize('question', [
    'which labs are out of faculty timing',
    'Are all practicals within assigned hours?',
    'Which labs run after departure in version 36?',
])
def test_lab_timing(client,question):
    result=client.post('/api/assistant/ask',json=dict(question=question,generation_id=36,mode='qwen')).json()
    assert result['mode']=='local'
    assert result['answer'].count('45 min after departure')==4
    assert result['answer'].count('Room ')==4
    assert 'Jore' in result['answer']

def test_chat_across_terms(client):
    def ask(question):
        data=client.post('/api/assistant/ask',json=dict(question=question,generation_id=36)).json()
        return data['answer']
    text=ask('Which labs are out of faculty timing in all versions?')
    with storage.connect() as db:
        ids=[r[0] for r in db.execute('SELECT id FROM generations')]
    assert all(f'Timetable #{i} ·' in text for i in ids)
    assert 'Odd' in text and 'Even' in text
    assert 'Timetable #35' in ask('Compare versions 35 and 36')
    assert 'Free faculty' in ask('Who is free Monday at 11 am?')
    assert 'Scheduled hours' in ask('faculty workload')
    assert 'Bhaskarwar' in ask('What if RVB changes arrival to 10:30?')
    before=storage.get_generation(36)
    assert 'lab' in ask('suggest changes to eliminate late labs').lower()
    assert before==storage.get_generation(36)

def test_offline_intent_paraphrases():
    from app.chat_intent import predict
    for question,label in [('practicals beyond duty hours','late'),('which teachers are available tomorrow','free'),
                           ('highest weekly teaching load','load'),('reschedule practical sessions','move'),
                           ('any timetable clashes','other')]:
        assert predict(question)==label


def test_fast_chat(client,monkeypatch):
    from app import chat_queries
    from app.chat_intent import EXAMPLES
    from pathlib import Path
    train=set(sum(EXAMPLES.values(),[]))
    assert len(train)>=200
    test=[line.split('|',1) for line in Path(__file__).with_name('chat_eval.txt').read_text().splitlines()]
    assert not train.intersection(q for _,q in test)
    def ask(question,**extra):
        return client.post('/api/assistant/ask',json=dict(question=question,generation_id=36,**extra)).json()['answer']
    first=ask('show RVB schedule')
    assert 'Bhaskarwar' in first
    assert ask('show RVB schedule')==first
    assert 'Bhaskarwar' not in ask('What about PMN?',history=[dict(role='user',content='show RVB schedule')])
    assert 'stay' not in ask('Which teachers have to stay past their shift for lab?').lower()
    assert '4 labs' in ask('Which teachers have to stay past their shift for lab?')
    assert 'Room 901' in ask('which labs are out of faculty timing')
    assert '17:45' in ask('which labs are out of faculty timing')
    with storage.connect() as db:
        db.execute("update generations set name='Changed version' where id=36")
    assert 'Changed version' in ask('show RVB schedule')
    monkeypatch.setattr(chat_queries,'query',lambda r,q,k:k)
    score=0
    for expected,q in test:
        records=[dict(id=i,name='',result=dict(status='feasible')) for i in chat_queries.resolve(q,36)]
        result=chat_queries.answer(records,q)
        score+=expected==(result.splitlines()[-1] if result else 'other')
    assert score>=36

def test_cross_version_context(client):
    def ask(q,v=36,history=()):
        return client.post('/api/assistant/ask',json=dict(question=q,generation_id=v,history=history)).json()
    question='use v36. who is free on monday at 10 to 11'
    before=ask(question)
    history=[dict(role='user',content=question)]
    after=ask('on same v31 also tell',history=history)
    assert after['versions']==[31]
    assert 'Monday 10:00–11:00' in after['answer']
    assert after['answer']==ask('Who is free Monday at 10 to 11?',31)['answer']
    assert before['answer'].splitlines()[2]!=after['answer'].splitlines()[2]
    for q,expected in [('Tuesday?', 'Tuesday 10:00–11:00'),('11 to 1','Tuesday 11:00–13:00'),
                       ('same for version 36','Tuesday 11:00–13:00'),('only rooms','Classrooms')]:
        history=[dict(role='user',content=after['facts']['resolved_question'])]
        after=ask(q,after['versions'][0],history)
        assert expected in after['answer']
    assert 'Free faculty' not in after['answer']
    assert after['versions']==[36]


def test_fast_import(client,monkeypatch):
    monkeypatch.setattr(smart,'qwen',lambda _:pytest.fail('unexpected model call'))
    text='Second Year – Division A\nOperating Systems (OS204) – RVB – 3 lectures per week\nOperating Systems Lab (OSL204) – A1 – KJ – 1 lab per week'
    result=client.post('/api/smart/extract',json={'text':text}).json()
    assert result['direct']
    assert [(r['code'],r['batch'],r['count']) for r in result['rows']]==[('OS204','','3'),('OSL204','A1','1')]
    word=BytesIO()
    with ZipFile(word,'w') as z:
        table=''.join('<tr>'+''.join(f'<tc><p><t>{v}</t></p></tc>' for v in line.split('|'))+'</tr>'
                      for line in ('Type|Year|Division|Batch|Faculty|Code','lecture|SE|B||RVB|OS204'))
        z.writestr('word/document.xml',f'<doc><tbl>{table}</tbl></doc>')
    data=client.post('/api/smart/document',files=dict(file=('test.docx',word.getvalue()))).json()
    row=client.post('/api/smart/extract',json=data).json()['rows'][0]
    assert (row['division'],row['faculty'],row['batch'])==('B','RVB','')


def test_section_fallback(client,monkeypatch):
    sections=['SE A\nSE|A||lecture|OS|OS204|RVB','TE B\nCloud Computing taught by KPR']
    calls=[]
    def model(text):
        calls.append(text)
        return [smart.Row(kind='lecture',faculty='KPR')]
    monkeypatch.setattr(smart,'qwen',model)
    plan=client.post('/api/smart/plan',json={'text':'\n'.join(sections)}).json()
    assert plan['sections']==sections
    for section in plan['sections']:
        assert client.post('/api/smart/extract',json={'text':section}).status_code==200
    assert calls==sections[1:]


def test_matrix_reader(client,monkeypatch):
    monkeypatch.setattr(smart,'qwen',lambda _:pytest.fail('unexpected model call'))
    text='''2. Third Year (TE)
Subject Name\tSubject Code\tDiv A\tDiv B
Cloud Computing\t2346112\tARR\tKPR
Practical / Laboratory
Professional Skill – 2996511 (NOL – 2)
Division Allocation: A – PJ, B – NS
Division A\tDivision B
A1 – NS\tB1 – NS'''
    rows=client.post('/api/smart/extract',json={'text':text}).json()['rows']
    assert [(r['faculty'],r['count']) for r in rows]==[('ARR','3'),('KPR','3'),('PJ','2'),('NS','2'),('NS','1'),('NS','1')]
    assert rows[-1]['batch']=='B1'
    assert client.post('/api/smart/extract',json={'text':text.replace('B1','C1')}).status_code==422
