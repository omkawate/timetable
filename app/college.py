"""Reusable college rules for newly generated plans. Historical snapshots opt out."""
ROOMS = {2: ('705','709','303','809'), 3: ('801','803','809'), 4: ('801','803','809')}
STRICT = {'GMA','PMN','HAK','VGK','HKV','HV','KNS','KS','KAJ','KJ'}


def classroom_labs(config):
    codes=set(config.settings.practical_classroom_codes)
    subjects={s.id for s in config.subjects if s.code in codes}
    for o in config.offerings:
        if o.labs and o.subject_id in subjects:
            o.lab_room_type='classroom'
            o.lab_room_id=None


def prepare(config):
    config = config.model_copy(deep=True)
    classroom_labs(config)
    s = config.settings
    s.college_rules = True
    s.flexible_year_hours = True
    s.lecture_room_backup = False
    rooms = {r.name.strip(): r.id for r in config.rooms if r.kind == 'classroom'}
    for year, names in ROOMS.items():
        ids = [rooms[name] for name in names if name in rooms]
        if ids:
            s.lecture_rooms_by_year[str(year)] = ids
    subjects = {x.id:x for x in config.subjects}
    for o in config.offerings:
        subject = subjects[o.subject_id]
        if o.tutorials and '710' in rooms:
            o.tutorial_room_id = rooms['710']
        if o.labs and (subject.name.lower().strip() in {'professional skill','professional skills','professional skill lab','professional skills lab'} or subject.code.upper() in {'PS','PS-LAB','2996511'}):
            o.lab_room_type = 'classroom'
            o.lab_room_id = None
    return config


def allowed(settings, group, offering, kind, day, start, end):
    if not settings.college_rules:
        return True
    weekday = settings.days[day]
    year = (group.semester + 1)//2
    if year == 4 and settings.final_year_from_ten and start < '10:00':
        if not (kind == 'project' and weekday == 'Friday' and offering.projects == 3 and offering.teacher_id is None):
            return False
    if kind == 'lecture' and end > '16:45':
        return False
    if year == 4 and kind == 'lab' and group.division.strip().upper() == 'A' and weekday == 'Monday':
        return False
    if kind == 'project' and offering.teacher_id is None:
        if year == 3 and offering.projects == 1 and (offering.project_hours or settings.project_slots*settings.period_minutes/60) == 4:
            return weekday == 'Friday' and start == '13:45' and end == '17:45'
        if year == 4 and offering.projects == 3 and (offering.project_hours or settings.project_slots*settings.period_minutes/60) == 4:
            return (weekday, start, end) in {('Friday','09:00','13:00'), ('Friday','13:45','17:45'), ('Monday','13:45','17:45')}
    return True


def limit_day(settings, group, day):
    return settings.college_rules and not (group.semester in (7,8) and settings.days[day] == 'Friday')


def placement_hint(config, saved):
    """Match reimported offerings by course and batch. Only the audit permits reuse."""
    def keys(data):
        codes = {x['id']:x['code'] for x in data['subjects']}
        return {o['id']:(o['group_id'], codes[o['subject_id']], o['batch_id'],
                         o['teacher_id'], o['lectures'], o['labs'], o['tutorials'], o['projects'])
                for o in data['offerings']}

    current = keys(config.model_dump())
    lookup = {key:oid for oid,key in current.items()}
    if len(lookup) != len(current):
        return None
    previous = keys(saved['config'])
    # A reassigned course can retain its times only when both mappings are unique.
    def unique_courses(mapping):
        courses={}
        for oid,key in mapping.items():
            course=key[:3]+key[4:]
            courses[course]=oid if course not in courses else None
        return courses
    old,new=unique_courses(previous),unique_courses(current)
    assignments = {o.id:o for o in config.offerings}
    result = []
    for e in saved['result']['entries']:
        key=previous.get(e['offering_id'])
        oid=lookup.get(key)
        if key and not oid:
            course=key[:3]+key[4:]
            if old.get(course):
                oid=new.get(course)
        if oid:
            result.append(dict(e, offering_id=oid, subject_id=assignments[oid].subject_id,
                               teacher_id=assignments[oid].teacher_id))
    return result or None
