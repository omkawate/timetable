import json
import sqlite3
from pathlib import Path
import pytest
from app import main, storage
from app.analytics import analyze
from app.resources import eligible_rooms, teacher_available

@pytest.fixture
def database(tmp_path,monkeypatch):
    path=tmp_path/'copy.db'
    monkeypatch.setenv('UNISCHED_DB',str(path))
    with sqlite3.connect(f'file:{storage.DEFAULT_DB}?immutable=1',uri=True) as source, sqlite3.connect(path) as destination:
        source.backup(destination)
    return storage.get_config()

def test_full_plan(database):
    before=storage.get_generation(36)
    record=main.generate_timetable(main.GenerateRequest(time_limit=10))
    assert record['result']['status']=='feasible'
    assert not analyze(record)['hard_conflicts']
    assert storage.get_generation(36)==before and storage.get_config()==database
    assert record['result']['entries']==before['result']['entries']
    assert len(record['result']['entries'])==276
    assert len(record['result']['lab_availability_exceptions'])==4
    for e in record['result']['entries']:
        if e['kind']=='project' and e['group_id'] in ('g4','g5','g6'):
            assert (e['day'],e['slot'])==(4,4)

@pytest.mark.parametrize('group,semester',[('g4',6),('g7',8),('g4',5)])
def test_fresh_plan(database,group,semester):
    c=database['configuration']
    c['groups']=[dict(g,semester=semester) for g in c['groups'] if g['id']==group]
    c['batches']=[b for b in c['batches'] if b['group_id']==group]
    c['offerings']=[dict(o,id='new'+str(i)) for i,o in enumerate(c['offerings']) if o['group_id']==group]
    for s in c['subjects']:
        if s['id'] in {o['subject_id'] for o in c['offerings']}:
            s['semester']=semester
    with storage.connect() as db:
        db.execute('DELETE FROM generations')
        db.execute('DELETE FROM academic_terms')
    storage.save_config(c,database['revision'])
    record=main.generate_timetable(main.GenerateRequest(time_limit=10))
    assert record['result']['status']=='feasible',record['result']['issues']
    assert not analyze(record)['hard_conflicts']
    projects={(e['day'],e['slot']) for e in record['result']['entries'] if e['kind']=='project'}
    assert projects==({(4,4)} if semester in (5,6) else {(0,4),(4,0),(4,4)})

def test_rules(database):
    c=main.default_plan(main.Configuration(**database['configuration']))
    for o in c.offerings:
        if o.tutorials:
            assert {r.name for r in eligible_rooms(c,o,'tutorial')}=={'710'}
        if o.subject_id=='even-s26' and o.labs:
            assert o.lab_room_type=='classroom'
    for t in c.teachers:
        if t.short_code=='RVB':
            assert not teacher_available(c,t,'lab','11:00','13:00')
        if t.short_code in ('PMN','HKV','KAJ'):
            assert not teacher_available(c,t,'lab','15:45','17:45')

def test_reimport(database):
    c=database['configuration']
    for i,o in enumerate(c['offerings']):
        o['id']='imported'+str(i)
    storage.save_config(c,database['revision'])
    record=main.generate_timetable(main.GenerateRequest(time_limit=10))
    assert record['result']['status']=='feasible'
    assert all(e['offering_id'].startswith('imported') for e in record['result']['entries'])
    assert not analyze(record)['hard_conflicts']


def test_version36_faculty_hours(database):
    record = storage.get_generation(36)
    plan = main.Configuration(**record['config'])
    teachers = {t.id:t for t in plan.teachers}
    expected = {t.id:(t.arrival,t.departure) for t in plan.teachers}
    actual = {t['id']:(t['arrival'],t['departure']) for t in database['configuration']['teachers']}
    assert actual == expected
    periods = plan.settings.periods()
    late = []
    for entry in record['result']['entries']:
        if not entry['teacher_id']:
            continue
        teacher = teachers[entry['teacher_id']]
        start = periods[entry['slot']][0]
        finish = periods[entry['slot']+entry['duration']-1][1]
        assert start >= teacher.arrival
        if finish > teacher.departure:
            assert entry['kind'] == 'lab'
            assert (teacher.departure,finish) == ('17:00','17:45')
            late.append((entry['day'],teacher.short_code))
    assert sorted(late) == [(0,'RJ'),(1,'RJ'),(2,'JRG'),(3,'NYM')]


def test_coordinated_generation(database):
    from fastapi import HTTPException
    request=dict(time_limit=20,coordinated=True,fast_search=True,revision=database['revision'])
    full=main.generate_timetable(main.GenerateRequest(**request))
    assert len(full['result']['scope']['scheduled_group_ids'])==8
    partial=main.generate_timetable(main.GenerateRequest(**request,group_ids=['g4']))
    assert partial['result']['status']=='feasible'
    assert not analyze(partial)['hard_conflicts']
    assert partial['result']['scope']['locked_sessions']==240
    with pytest.raises(HTTPException) as exc:
        main.generate_timetable(main.GenerateRequest(**request,group_ids=['g4'],continue_latest=False))
    assert exc.value.status_code==409


def test_term_rules(database):
    from app import terms
    config=main.Configuration(**database['configuration'])
    t=next(x for x in config.teachers if x.short_code=='RVB')
    config.settings.early_lab_faculty=[t.id]
    config.settings.strict_lab_hours=True
    config.settings.practical_classroom_codes=['2996511']
    assert not teacher_available(config,t,'lab','15:45','17:45')
    revision=storage.save_config(config.model_dump(),database['revision'])
    terms.switch('2027–2028','Odd',revision)
    new=storage.get_config()
    assert not any(new['configuration']['settings'][k] for k in ('early_lab_faculty','strict_lab_hours','practical_classroom_codes'))
    terms.switch('2026–2027','Even',new['revision'])
    assert storage.get_config()['configuration']['settings']['early_lab_faculty']==[t.id]
