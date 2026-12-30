"""Academic resource rules independent of the solver implementation."""
def elective_code(config, offering):
    from .combined import option_info
    info=option_info(config,offering)
    if not info:return None
    if config.settings.combined_electives is None:
        return next(s.code for s in config.subjects if s.id==offering.subject_id)
    return info[0].id+'/'+info[1].subject_id



def group_options(config, group):
    return sorted({elective_code(config,o) for o in config.offerings if o.group_id == group.id and elective_code(config,o)})


def elective_entry(config, entry):
    return entry['kind']=='lecture' and bool(elective_code(config,next(o for o in config.offerings if o.id==entry['offering_id'])))


def student_units(config, group):
    batches = [b for b in config.batches if b.group_id == group.id]
    units = [b.id for b in batches]
    if sum(b.strength for b in batches) < group.strength or not units:
        units.append('division:'+group.id)
    from .combined import blocks
    from itertools import product
    families=[]
    for block in blocks(config):
        if group.id in block.group_ids:
            families.append([next(s.code for s in config.subjects if s.id==o.subject_id) if config.settings.combined_electives is None else block.id+'/'+o.subject_id for o in block.options])
    return [u+"::"+"||".join(codes) for u in units for codes in product(*families)] if families else units

def affected_units(config, offering):
    group = next(g for g in config.groups if g.id == offering.group_id)
    units=student_units(config,group)
    if offering.batch_id: units=[u for u in units if u.split('::')[0]==offering.batch_id]
    code=elective_code(config,offering)
    return [u for u in units if code in u.split('::')[-1].split('||')] if code else units

def session_specs(config, offering):
    return [('lecture', offering.lectures, config.settings.lecture_slots),
            ('lab', offering.labs, config.settings.lab_slots),
            ('tutorial', offering.tutorials, int(offering.tutorial_hours*60/config.settings.period_minutes) if offering.tutorial_hours is not None else config.settings.lecture_slots),
            ('project', offering.projects, int(offering.project_hours*60/config.settings.period_minutes) if offering.project_hours is not None else config.settings.project_slots)]

def teaching_slots(config, offering):
    return sum(count*duration for _,count,duration in session_specs(config, offering))

def eligible_rooms(config, offering, kind):
    group = next(g for g in config.groups if g.id == offering.group_id)
    if unreserved_project(offering,kind): return []
    size = next(b.strength for b in config.batches if b.id == offering.batch_id) if offering.batch_id else group.strength
    code=elective_code(config,offering) if kind=='lecture' else None
    if code:
        from .combined import option_info
        size=option_info(config,offering)[1].students
    fixed = offering.tutorial_room_id if kind == 'tutorial' else group.room_id if kind == 'lecture' else (offering.project_room_id or offering.lab_room_id) if kind == 'project' else offering.lab_room_id
    expected = next(r.kind for r in config.rooms if r.id==offering.project_room_id) if kind == 'project' and offering.project_room_id else 'classroom' if kind in ('lecture','tutorial') else offering.lab_room_type if kind == 'lab' else 'lab'
    teacher=next((t for t in config.teachers if t.id==offering.teacher_id),None)
    required=teacher.preferred_lab_ids if teacher and expected=='lab' and kind in ('lab','project') and teacher.lab_preference_mode=='required' else []
    allotted=config.settings.lecture_rooms_by_year.get(str((group.semester+1)//2)) if kind=="lecture" else None
    if config.settings.college_rules and any(r.name.strip() in {'705','709','303','710','801','803','809'} for r in config.rooms):
        from .college import ROOMS
        names = ROOMS.get((group.semester+1)//2)
        if kind == 'tutorial':
            allotted = {r.id for r in config.rooms if r.name.strip() == '710'}
        elif kind == 'lecture' and names:
            allotted = {r.id for r in config.rooms if r.name.strip() in names}
    return [room for room in config.rooms if not (config.settings.college_rules and kind=="lecture" and room.name.strip()=="710") and (config.settings.lecture_room_backup or allotted is None or room.id in allotted) and room.kind == expected and (not required or room.id in required) and (not fixed or room.id == fixed)
            and (kind=="lecture" or room.capacity >= size) and room.department_id in (None, group.department_id)
            and (not room.eligible_years or (group.semester+1)//2 in room.eligible_years)]


def booking_key(config, offering, kind):
    """Every lab batch reserves its own laboratory and teacher time."""
    code=elective_code(config,offering) if kind=='lecture' else None
    if code:
        group=next(g for g in config.groups if g.id==offering.group_id)
        return ('combined',group.department_id,group.semester,code,offering.teacher_id)
    return ('single',offering.id,kind)


def booking_members(config, offering, kind):
    key=booking_key(config,offering,kind)
    if key[0]=='single': return [offering]
    return [o for o in config.offerings if booking_key(config,o,kind)==key]


def unreserved_project(offering, kind):
    return kind=='project' and offering.teacher_id is None


def lecture_allowed(teacher,kind,start,end):
    return not (teacher and kind=='lecture' and teacher.lecture_start and teacher.lecture_preference_mode=='required') or (start>=teacher.lecture_start and end<=teacher.lecture_end)


def preference_cost(config,offering,kind,room_id,start,end):
    teacher=next((t for t in config.teachers if t.id==offering.teacher_id),None)
    room=next((r for r in config.rooms if r.id==room_id),None)
    group=next(g for g in config.groups if g.id==offering.group_id)
    cost=0
    allotted=config.settings.lecture_rooms_by_year.get(str((group.semester+1)//2))
    if kind=='lecture' and room_id and config.settings.lecture_room_backup and allotted and room_id not in allotted:
        cost+=10000
    if config.settings.flexible_year_hours and start!='00:00':
        if (group.semester in (7,8) and start<'10:00') or (group.semester in (3,4,5,6) and end>'16:45'):
            cost+=20
    if config.settings.year_hours and kind=='lab' and start!='00:00':
        if teacher and end>teacher.departure:
            cost+=10000 if config.settings.college_rules else 10
        if group.semester in (7,8) and (start,end)!=('11:00','13:00'):
            cost+=5
        if teacher and teacher.arrival=='09:45' and teacher.departure=='17:45' and start!='15:45':
            cost+=1
    if teacher:
        if kind=='lecture' and teacher.lecture_start and not (start>=teacher.lecture_start and end<=teacher.lecture_end):cost+=10*teacher.lecture_priority
        if kind in ('lab','project') and room and room.kind=='lab' and teacher.preferred_lab_ids and room_id not in teacher.preferred_lab_ids:cost+=10
    if room:
        year=(group.semester+1)//2
        favored={r.id for r in eligible_rooms(config,offering,kind) if year in r.preferred_years}
        if (favored and room.id not in favored) or (room.preferred_years and year not in room.preferred_years):cost+=1
    return cost


def faculty_workload(config):
    rows={t.id:dict(id=t.id,name=t.name,lecture=0,lab=0,tutorial=0,project=0) for t in config.teachers};seen=set()
    for o in config.offerings:
        if not o.teacher_id:continue
        for kind,count,duration in session_specs(config,o):
            if not count:continue
            key=booking_key(config,o,kind)
            if key in seen:continue
            seen.add(key);rows[o.teacher_id][kind]+=count*duration*config.settings.period_minutes/60
    for t in config.teachers:
        r=rows[t.id];r['total']=sum(r[k] for k in ('lecture','lab','tutorial','project'))
        available=sum(config.settings.period_minutes/60 for day in range(len(config.settings.days)) for p in config.settings.available(day) if config.settings.periods()[p][0]>=t.arrival and config.settings.periods()[p][1]<=t.departure)
        r.update(weekly_limit=t.max_hours,available_hours=available,auto_workload=t.auto_workload)
    return list(rows.values())


def effective_limits(config):
    import math
    config=config.model_copy(deep=True);loads={r['id']:r for r in faculty_workload(config)}
    for t in config.teachers:
        if t.auto_workload and config.settings.enforce_faculty_caps:
            t.max_hours=min(60,max(1,math.ceil(loads[t.id]['total'])))
            t.max_daily_slots=max([1]+[len(faculty_available_slots(config,t,d)) for d in range(len(config.settings.days))])
    return config


def year_available(settings, group, start, end, kind=None):
    if settings.college_rules and group.semester in (7,8) and kind in (None,"project"):
        return True
    if settings.final_labs_by_1545 and group.semester in (7, 8) and kind == 'lab' and end > '15:45':
        return False
    if settings.final_year_from_ten and group.semester in (7, 8) and start < '10:00':
        return False
    if settings.flexible_year_hours:
        return start >= '09:00' and end <= '17:45'
    if not settings.year_hours:
        return True
    if group.semester in (7, 8):
        return start >= '10:00' and end <= '17:45'
    if group.semester in (3, 4, 5, 6):
        return start >= '09:00' and end <= '16:45'
    return True


def teacher_available(config,teacher,kind,start,end):
    """Explicit lab-only allowance; never modifies recorded working hours."""
    from .calendar import minutes
    if teacher is None:return True
    allowance=config.settings.lab_availability_allowance_minutes if kind=='lab' else 0
    if kind=='lab':
        if config.settings.strict_lab_hours and (start<teacher.arrival or end>teacher.departure):
            return False
        if teacher.id in config.settings.early_lab_faculty and end>'15:45':
            return False
    if config.settings.college_rules and kind=='lab':
        from .college import STRICT
        code=(teacher.short_code or '').upper()
        if code in STRICT:
            allowance=0
        if code=='RVB' and start<'13:45':
            return False
    before=0 if config.settings.year_hours else allowance
    return minutes(start)>=minutes(teacher.arrival)-before and minutes(end)<=minutes(teacher.departure)+allowance


def faculty_available_slots(config,teacher,day):
    s=config.settings;periods=s.periods()
    slots={p for p in s.available(day) if teacher_available(config,teacher,'lecture',*periods[p])}
    for o in config.offerings:
        if o.teacher_id!=teacher.id or not o.labs:continue
        for kind,count,duration in session_specs(config,o):
            if kind!='lab' or not count:continue
            for p in s.available(day):
                if s.fits(day,p,duration) and teacher_available(config,teacher,'lab',periods[p][0],periods[p+duration-1][1]):slots.update(range(p,p+duration))
    return slots


def lab_allowance_sessions(config,entries):
    teachers={t.id:t for t in config.teachers};periods=config.settings.periods();result=[]
    from .calendar import minutes
    for e in entries:
        t=teachers.get(e['teacher_id'])
        if not t or e['kind']!='lab':continue
        start,end=periods[e['slot']][0],periods[e['slot']+e['duration']-1][1]
        before=max(0,minutes(t.arrival)-minutes(start));after=max(0,minutes(end)-minutes(t.departure))
        if before or after:result.append({**e,'teacher_name':t.name,'start':start,'end':end,'arrival':t.arrival,'departure':t.departure,'minutes_before':before,'minutes_after':after})
    return result
