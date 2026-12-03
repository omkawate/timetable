from app.domain import Configuration
from app.scheduler import generate, preflight
from app.analytics import analyze
from app.hints import same_teaching_data


def example():
    return Configuration(teachers=[dict(id='t',name='Faculty',arrival='09:00',departure='17:00',max_hours=1,max_daily_slots=1)],
        subjects=[dict(id='s',name='Subject',code='S',semester=3)],
        groups=[dict(id='g',semester=3,division='A',strength=20)],
        rooms=[dict(id='r',name='Lab',kind='lab',capacity=30)],
        offerings=[dict(id='o',teacher_id='t',subject_id='s',group_id='g',lectures=0,labs=1)],
        settings=dict(enforce_faculty_caps=False,start_at_opening=False,days=['Monday']))


def test_caps_removed_but_timings_and_audit_remain():
    c=example()
    assert not preflight(c)
    result=generate(c,5,random_seed=42)
    assert result['status']=='feasible'
    audit=analyze(dict(config=c.model_dump(),result=result))
    assert audit['hard_conflicts']==0
    assert audit['teachers'][0]['hours']==2
    c.settings.enforce_faculty_caps=True
    assert any(p['code']=='TEACHER_LOAD' for p in preflight(c))
    assert analyze(dict(config=c.model_dump(),result=result))['hard_conflicts']>0
    c.settings.enforce_faculty_caps=False
    c.teachers[0].arrival='16:00'
    assert generate(c,5)['status']=='infeasible'


def test_repair_only_unchanged_teaching_data():
    c=example();old=c.model_copy(deep=True)
    c.teachers[0].max_hours=40;c.rooms[0].name='New room'
    assert same_teaching_data(c,old)
    c.teachers[0].arrival='10:00'
    assert not same_teaching_data(c,old)
