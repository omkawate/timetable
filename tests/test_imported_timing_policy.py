from fastapi.testclient import TestClient

from app.analytics import analyze
from app.domain import Configuration
from app.main import app, scheduling_policy
from app.resources import teacher_available


def new_department():
    data = dict(groups=[], subjects=[], offerings=[], teachers=[], rooms=[
        dict(id='shared',name='Shared laboratory',kind='lab',capacity=80),
        dict(id='hall',name='Teaching hall',kind='classroom',capacity=80)])
    for i,semester in enumerate((3,3,3,5,5,5,7,7)):
        key = str(i)
        data['groups'].append(dict(id='group'+key,division='ABC'[i%3],semester=semester))
        data['subjects'].append(dict(id='course'+key,code='NEW'+key,name='Design '+key,semester=semester))
        data['teachers'].append(dict(id='staff'+key,name='Faculty '+key,max_hours=12,
                                    arrival='09:45' if i%2 else '09:00',departure='17:00'))
        data['offerings'].append(dict(id='work'+key,teacher_id='staff'+key,subject_id='course'+key,
                                      group_id='group'+key,lectures=2,labs=1))
    return Configuration(**data)


def test_after_departure_boundary():
    c=scheduling_policy(new_department())
    staff=c.teachers[1]
    assert not teacher_available(c,staff,'lab','09:00','11:00')
    assert teacher_available(c,staff,'lab','15:45','17:45')
    assert not teacher_available(c,staff,'lab','15:46','17:46')
    for kind in ('lecture','tutorial','project'):
        assert not teacher_available(c,staff,kind,'16:45','17:45')


def test_new_department_import_and_repeat(monkeypatch,tmp_path):
    monkeypatch.setenv('UNISCHED_DB',str(tmp_path/'fresh.db'))
    data=new_department()
    with TestClient(app) as client:
        preview=client.post('/api/import/preview',files={'file':('new.json',data.model_dump_json(),'application/json')})
        assert preview.status_code==200,preview.text
        current=client.get('/api/config').json()
        saved=client.put('/api/config',json={'configuration':preview.json()['configuration'],'revision':current['revision']})
        assert saved.status_code==200,saved.text
        assert client.get('/api/validate').json()['issues']==[]
        for i in range(2):
            response=client.post('/api/generations',json={'time_limit':15})
            assert response.status_code==200,response.text
            record=response.json()
            result=record['result']
            assert result['status']=='feasible',result['issues']
            assert len(result['entries'])==24
            assert len({e['group_id'] for e in result['entries']})==8
            assert analyze(record)['hard_conflicts']==0
            if i: assert result['summary']['reused_placements']
        assert client.get('/api/config').json()['configuration']==saved.json()['configuration']


def test_only_feasible_lab_uses_departure_allowance():
    from app.scheduler import generate
    c = scheduling_policy(Configuration(
        groups=[dict(id='Z',division='Z',semester=1)],
        subjects=[dict(id='studio',name='Studio',code='DES',semester=1)],
        offerings=[dict(id='practice',group_id='Z',subject_id='studio',teacher_id='staff',lectures=0,labs=1)],
        teachers=[dict(id='staff',name='Lab faculty',arrival='15:45',departure='17:00',max_hours=8)],
        rooms=[dict(id='studio_lab',name='Studio lab',kind='lab',capacity=80)],
        settings=dict(start_at_opening=False)
    ))
    result=generate(c,5)
    assert result['status']=='feasible', result['issues']
    entry,=result['entries']
    periods=c.settings.periods()
    assert periods[entry['slot']][0]=='15:45'
    assert periods[entry['slot']+entry['duration']-1][1]=='17:45'
    assert analyze(dict(config=c.model_dump(),result=result))['hard_conflicts']==0
