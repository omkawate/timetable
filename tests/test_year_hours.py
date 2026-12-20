import json
import sqlite3
from pathlib import Path

from app.domain import Configuration
from app.scheduler import generate
from app.analytics import analyze
from app.resources import teacher_available, year_available, preference_cost


def configuration():
    source = Path(__file__).resolve().parents[1] / 'data/backups/before-eight-division-demo.db'
    with sqlite3.connect(f'file:{source}?immutable=1', uri=True) as db:
        config = Configuration(**json.loads(db.execute('SELECT body FROM configuration').fetchone()[0]))
    config.settings.lab_availability_allowance_minutes = 0
    config.settings.year_hours = True
    config.settings.start_at_opening = False
    return config


def test_conflicting_shifts_and_reusable_draft():
    c = configuration()
    group = next(g for g in c.groups if g.semester == 7)
    assignments = [o for o in c.offerings if o.group_id == group.id and o.labs]
    early = assignments[0]
    late = next(o for o in assignments if o.teacher_id != early.teacher_id)
    c.offerings = [early, late]
    c.settings.combined_electives = []  # This fixture isolates two lab assignments.
    teachers = {t.id:t for t in c.teachers}
    teachers[early.teacher_id].arrival, teachers[early.teacher_id].departure = '09:00', '16:45'
    teachers[late.teacher_id].arrival, teachers[late.teacher_id].departure = '09:45', '17:45'
    assert not teacher_available(c, teachers[early.teacher_id], 'lab', '15:45', '17:45')
    assert teacher_available(c, teachers[late.teacher_id], 'lab', '15:45', '17:45')
    assert not year_available(c.settings, next(g for g in c.groups if g.semester == 5), '15:45', '17:45')
    assert preference_cost(c, late, 'lab', None, '11:00', '13:00') < preference_cost(c, late, 'lab', None, '15:45', '17:45')
    result = generate(c, 10, [group.id])
    assert result['status'] == 'feasible', result['issues']
    assert not analyze({'config':c.model_dump(),'result':result})['hard_conflicts']
    repeated = generate(c, 10, [group.id], initial_entries=result['entries'], reuse_requested=True)
    assert repeated['summary']['reused_placements']


def test_full_week_capacity():
    result = generate(configuration(), 5)
    assert any(i['code']=='LAB_WINDOW_CAPACITY' and '103' in i['problem'] and '90' in i['problem'] for i in result['issues'])


def test_final_year_earliest_start_holds_during_fallback():
    c = configuration()
    final = next(g for g in c.groups if g.semester == 7)
    second = next(g for g in c.groups if g.semester == 3)
    c.settings.flexible_year_hours = True
    assert year_available(c.settings, final, '09:00', '11:00')
    c.settings.final_year_from_ten = True
    for flexible in (False, True):
        c.settings.flexible_year_hours = flexible
        assert not year_available(c.settings, final, '09:00', '11:00')
        assert year_available(c.settings, final, '10:00', '11:00')
        assert year_available(c.settings, second, '09:00', '11:00')


def test_final_practicals_end_by_1545_even_in_flexible_search():
    c = configuration()
    c.settings.final_labs_by_1545 = True
    c.settings.final_year_from_ten = True
    for flexible in (False, True):
        c.settings.flexible_year_hours = flexible
        for semester in (7, 8):
            group = c.groups[-1].model_copy(update={'semester': semester})
            assert year_available(c.settings, group, '13:45', '15:45', 'lab')
            assert not year_available(c.settings, group, '14:45', '16:45', 'lab')
            assert year_available(c.settings, group, '15:45', '16:45', 'lecture')
            assert not year_available(c.settings, group, '09:00', '11:00', 'lab')
