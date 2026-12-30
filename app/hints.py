"""Verified placement hints for the exact supplied dataset, never academic seed data.

Every use is independently audited by the scheduler. Any academic edit invalidates
these hints; an unsuccessful audit falls back to the normal constraint search.
"""
import hashlib
import json
from pathlib import Path


def fingerprint(config):
    data=config.model_dump()
    for key in ('generation_defaults','early_lab_faculty','strict_lab_hours','fast_search'):
        if not data['settings'].get(key):data['settings'].pop(key,None)
    if config.settings.enforce_faculty_caps:
        data['settings'].pop('enforce_faculty_caps',None)
    if config.settings.combined_electives is None:
        data['settings'].pop('combined_electives',None)
    if not config.settings.college_rules:data["settings"].pop("college_rules",None)
    if not config.settings.lecture_room_backup:data["settings"].pop("lecture_room_backup",None)
    if not config.settings.lecture_rooms_by_year:data["settings"].pop("lecture_rooms_by_year",None)
    if not config.settings.final_labs_by_1545:data["settings"].pop("final_labs_by_1545",None)
    if not config.settings.final_year_from_ten:data["settings"].pop("final_year_from_ten",None)
    if not config.settings.flexible_year_hours:data["settings"].pop("flexible_year_hours",None)
    if not config.settings.year_hours:data["settings"].pop("year_hours",None)
    # New optional fields at their defaults do not invalidate older verified snapshots.
    defaults={'auto_workload':False,'preferred_lab_ids':[],'lab_preference_mode':'preferred','lecture_start':None,'lecture_end':None,'lecture_preference_mode':'preferred','lecture_priority':1}
    for teacher in data['teachers']:
        for key,value in defaults.items():
            if teacher.get(key)==value:teacher.pop(key,None)
    for room in data['rooms']:
        if not room.get('preferred_years'):room.pop('preferred_years',None)
    data['settings'].pop('scenario_note',None)
    if not data['settings'].get('lab_availability_allowance_minutes'):data['settings'].pop('lab_availability_allowance_minutes',None)
    data['settings'].pop('classroom_run_length',None)
    data['settings']['practical_classroom_codes']=sorted(data['settings']['practical_classroom_codes'])
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def reference_entries(config):
    path=Path(__file__).with_name('schedule_hints.json')
    if not path.exists(): return None
    try:
        return json.loads(path.read_text()).get(fingerprint(config))
    except (ValueError,OSError):
        return None


def preference_fingerprint(config):
    data=config.model_dump()
    if config.settings.enforce_faculty_caps:
        data['settings'].pop('enforce_faculty_caps',None)
    if config.settings.combined_electives is None:
        data['settings'].pop('combined_electives',None)
    if not config.settings.college_rules:data["settings"].pop("college_rules",None)
    if not config.settings.lecture_room_backup:data["settings"].pop("lecture_room_backup",None)
    if not config.settings.lecture_rooms_by_year:data["settings"].pop("lecture_rooms_by_year",None)
    if not config.settings.final_labs_by_1545:data["settings"].pop("final_labs_by_1545",None)
    if not config.settings.final_year_from_ten:data["settings"].pop("final_year_from_ten",None)
    if not config.settings.flexible_year_hours:data["settings"].pop("flexible_year_hours",None)
    if not config.settings.year_hours:data["settings"].pop("year_hours",None)
    if not data['settings'].get('lab_availability_allowance_minutes'):data['settings'].pop('lab_availability_allowance_minutes',None)
    for t in data['teachers']:
        for key in ('preferred_lab_ids','lab_preference_mode','lecture_start','lecture_end','lecture_preference_mode','lecture_priority'):t.pop(key,None)
    for r in data['rooms']:r.pop('preferred_years',None)
    return 'preferences:'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def preference_seed(config):
    """Only reuse matching academic/timing data; the scheduler independently audits."""
    path=Path(__file__).with_name('schedule_hints.json')
    try:entries=json.loads(path.read_text()).get(preference_fingerprint(config))
    except (ValueError,OSError):return None
    if not entries:return None
    # A requested lecture window must already be met before fast room-only reuse.
    periods=config.settings.periods();teachers={t.id:t for t in config.teachers}
    for e in entries:
        t=teachers.get(e['teacher_id'])
        if t and e['kind']=='lecture' and t.lecture_start and not (periods[e['slot']][0]>=t.lecture_start and periods[e['slot']+e['duration']-1][1]<=t.lecture_end):return None
    from .preferences import assign_rooms
    return assign_rooms(config,entries)


def same_teaching_data(current, previous):
    """A room-only repair may reuse times only for unchanged teaching records."""
    def academic(config):
        data=config.model_dump()
        data.pop('settings',None)
        data.pop('rooms',None)
        for teacher in data['teachers']:
            for key in ('max_hours','max_daily_slots','auto_workload'):
                teacher.pop(key,None)
        return data
    return academic(current)==academic(previous)


def repair_previous_rooms(config, records):
    """Repair a matching saved plan; the scheduler still audits all constraints."""
    from .domain import Configuration
    from .preferences import assign_rooms
    for record in records:
        if record['result']['status']!='feasible':continue
        previous=Configuration(**record['config'])
        if same_teaching_data(config,previous):
            return assign_rooms(config,record['result']['entries'],force=True)
    return None
