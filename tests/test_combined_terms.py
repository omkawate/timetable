import pytest
from app.domain import Configuration
from app.scheduler import generate,preflight
from app.analytics import analyze
from app.resources import faculty_workload
from app import terms,storage
from test_academic_terms import database


def configuration(semester):
    return Configuration(**dict(
        teachers=[dict(id='t'+str(i),name='Professor '+str(i),max_hours=1,arrival='09:00',departure='17:45') for i in range(2)],
        subjects=[dict(id='s'+str(i),name='Option '+str(i),code='OPT'+str(i),semester=semester) for i in range(2)],
        groups=[dict(id='g'+str(i),division=chr(65+i),semester=semester,strength=20) for i in range(3)],
        rooms=[dict(id='r'+str(i),name='Room '+str(i),kind='classroom',capacity=60) for i in range(2)],
        offerings=[dict(id='o'+str(i)+str(j),subject_id='s'+str(i),teacher_id='t'+str(i),group_id='g'+str(j),lectures=2,labs=0) for i in range(2) for j in range(3)],
        settings=dict(enforce_faculty_caps=False,start_at_opening=False,spread_lectures=False,combined_electives=[dict(id='choice',name='Choices',group_ids=['g0','g1','g2'],options=[dict(subject_id='s0',students=30),dict(subject_id='s1',students=30)])])))

@pytest.mark.parametrize('semester',[1,2,3,4,5,6,7,8])
def test_all_semesters_and_three_divisions(semester):
    c=configuration(semester)
    assert not preflight(c)
    r=generate(c,5,random_seed=42)
    assert r['status']=='feasible',r
    assert analyze(dict(config=c.model_dump(),result=r))['hard_conflicts']==0
    assert len(r['entries'])==12
    assert all(row['total']==2 for row in faculty_workload(c))
    for day,slot in {(e['day'],e['slot']) for e in r['entries']}:
        entries=[e for e in r['entries'] if (e['day'],e['slot'])==(day,slot)]
        assert len(entries)==6
        assert len({e['room_id'] for e in entries})==2


def test_missing_assignments_and_same_teacher_rejected():
    c=configuration(8);c.offerings.pop()
    assert any(p['code']=='COMBINED_ELECTIVES' for p in preflight(c))
    c=configuration(8)
    for o in c.offerings:o.teacher_id='t0'
    assert any(p['code']=='COMBINED_ELECTIVES' for p in preflight(c))


def test_term_rename_reclassify_delete(database):
    before=storage.get_config();old_history=storage.generations()
    terms.manage('2026–2027 · Odd','2027–2028','Even',before['revision'])
    assert terms.listing()['names']==['2027–2028 · Even']
    assert all(g['semester']%2==0 for g in storage.get_config()['configuration']['groups'])
    assert storage.generations()==old_history
    terms.switch('2028–2029','Odd',storage.get_config()['revision'])
    empty=storage.get_config();assert empty['configuration']['settings']['combined_electives']==[]
    terms.switch('2027–2028','Even',empty['revision'])
    terms.manage('2028–2029 · Odd','2028–2029','Odd',storage.get_config()['revision'],True)
    assert terms.listing()['names']==['2027–2028 · Even']
    with pytest.raises(ValueError):terms.manage('2027–2028 · Even','2027–2028','Even',storage.get_config()['revision'],True)


def test_interval_solver_and_export_round_trip():
    from app.interval_search import solve_intervals
    from app.exchange import configuration_excel,parse_upload
    c=configuration(8)
    restored=parse_upload(configuration_excel(c),'combined.xlsx')
    assert restored.settings.combined_electives==c.settings.combined_electives
    from app.domain import Room
    c.rooms.append(Room(id='lab',name='Lab',kind='lab',capacity=60))
    result=solve_intervals(c,5,42)
    assert result is not None
    # Interval solver returns entries as a candidate for the normal final audit.
    entries=result['entries'] if isinstance(result,dict) else result
    assert analyze(dict(config=c.model_dump(),result=dict(status='feasible',entries=entries)))['hard_conflicts']==0


def test_two_independent_blocks_in_same_divisions():
    from app.combined import CombinedBlock,CombinedOption
    c=configuration(6)
    for i in range(2):
        c.teachers.append(c.teachers[i].model_copy(update={'id':'extra-t'+str(i),'name':'Extra professor '+str(i)}))
        c.subjects.append(c.subjects[i].model_copy(update={'id':'extra-s'+str(i),'code':'EX'+str(i)}))
        for j in range(3):
            c.offerings.append(c.offerings[i*3+j].model_copy(update={'id':'extra-o'+str(i)+str(j),'teacher_id':'extra-t'+str(i),'subject_id':'extra-s'+str(i),'lectures':1}))
    c.settings.combined_electives.append(CombinedBlock(id='second',name='Other choices',group_ids=['g0','g1','g2'],options=[CombinedOption(subject_id='extra-s0',students=30),CombinedOption(subject_id='extra-s1',students=30)]))
    result=generate(c,5,random_seed=42)
    assert result['status']=='feasible'
    assert analyze(dict(config=c.model_dump(),result=result))['hard_conflicts']==0
