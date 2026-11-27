import io,json,shutil,sqlite3,time
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from app.main import app
from app.domain import Configuration
from app.analytics import analyze
from app.presentation import layouts
from app.exports import excel
from app.hints import reference_entries
from app.exchange import configuration_csv_v2,parse_extended_csv,configuration_excel,parse_upload

ROOT=Path(__file__).resolve().parents[1]

def test_all_eight_repeat_generation_and_required_lab(monkeypatch,tmp_path):
    db=tmp_path/'demo.db';shutil.copyfile(ROOT/'tests/demo_unisched.db',db);monkeypatch.setenv('UNISCHED_DB',str(db))
    with TestClient(app) as client:
        original=client.get("/api/config").json()
        overloaded=json.loads(json.dumps(original))
        overloaded["configuration"]["settings"]["days"]=overloaded["configuration"]["settings"]["days"][:4]
        assert client.put("/api/config",json=overloaded).status_code==200
        for repeat in range(3):
            start=time.monotonic()
            response=client.post('/api/generations',json={'time_limit':5,'continue_latest':False})
            assert response.status_code==200,response.text
            result=response.json()['result']
            assert result['status']=='infeasible'
            assert any(i['code']=='LAB_WINDOW_CAPACITY' for i in result['issues'])
        payload=client.get('/api/config').json()
        payload['configuration']=original['configuration']
        teacher=next(t for t in payload['configuration']['teachers'] if t['id']=='t6')
        teacher.update(preferred_lab_ids=['lab6'],lab_preference_mode='required')
        assert client.put('/api/config',json=payload).status_code==200
        group=next(o['group_id'] for o in payload['configuration']['offerings'] if o['teacher_id']=='t6' and o['labs'])
        response=client.post('/api/generations',json={'group_ids':[group],'time_limit':20,'continue_latest':False})
        assert response.status_code==200,response.text
        g=response.json();assert g['result']['status']=='feasible'
        assert group in {e['group_id'] for e in g['result']['entries']}
        assert analyze(g)['hard_conflicts']==0
        assert all(e['room_id']=='lab6' for e in g['result']['entries'] if e['teacher_id']=='t6' and e['kind']=='lab')

def test_demo_changes_are_explicit_and_exported():
    def read(path):
        with sqlite3.connect(path) as db:return Configuration(**json.loads(db.execute('select body from configuration').fetchone()[0]))
    c=read(ROOT/'tests/demo_unisched.db');old=read(ROOT/'data/backups/before-eight-division-demo.db')
    changed=[t.id for t,b in zip(c.teachers,old.teachers) if (t.arrival,t.departure)!=(b.arrival,b.departure)]
    assert changed==['t9','t10','t19','t22','t23']
    for name in ('offerings','subjects','groups','batches','rooms'):assert getattr(c,name)==getattr(old,name)
    entries=reference_entries(c);assert entries and len({e['group_id'] for e in entries})==8
    g={'config':c.model_dump(),'result':{'status':'feasible','entries':entries}}
    assert analyze(g)['hard_conflicts']==0
    official={t.id:t for t in old.teachers};restored=c.model_copy(deep=True)
    for t in restored.teachers:t.arrival=official[t.id].arrival;t.departure=official[t.id].departure
    assert reference_entries(restored) is None
    assert analyze({'config':restored.model_dump(),'result':g['result']})['hard_conflicts']>0
    assert all('DEMO:' in layout['headers'][3] for layout in layouts(g))
    assert all('DEMO:' in sheet['A4'].value for sheet in load_workbook(io.BytesIO(excel(g))))
    for imported in [parse_extended_csv(configuration_csv_v2(c)),parse_upload(configuration_excel(c),'data.xlsx')]:assert imported.settings.scenario_note==c.settings.scenario_note
