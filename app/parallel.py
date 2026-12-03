"""Generation-only elective policy and measurable batch utilization."""
from collections import defaultdict
from .resources import elective_code, booking_key, student_units, affected_units, group_options


def elective_problems(config):
    from .combined import blocks
    problems=[]
    for block in blocks(config):
        groups=[g for g in config.groups if g.id in block.group_ids]
        if len(groups)!=len(block.group_ids):
            problems.append(block.name+': select every participating division.')
        if sum(o.students for o in block.options)!=sum(g.strength for g in groups):
            problems.append(block.name+': option enrollment must total the selected student count.')
        counts=set();teachers=[]
        for option in block.options:
            subject=next(s for s in config.subjects if s.id==option.subject_id)
            members=[o for o in config.offerings if o.subject_id==option.subject_id and o.group_id in block.group_ids]
            if len(members)!=len(block.group_ids) or {o.group_id for o in members}!=set(block.group_ids):
                problems.append(subject.code+': each selected division needs exactly one lecture assignment.')
            if len({(o.teacher_id,o.lectures) for o in members})!=1 or any(o.batch_id or o.labs or o.tutorials or o.projects or not o.lectures for o in members):
                problems.append(subject.code+': combined assignments need the same teacher and lecture count, whole divisions, and no practical components.')
            counts.update(o.lectures for o in members)
            if members:teachers.append(members[0].teacher_id)
        if len(counts)!=1:problems.append(block.name+': options need matching weekly lecture counts.')
        if len(set(teachers))!=len(teachers):problems.append(block.name+': simultaneous options need different teachers.')
    return problems


def audit_electives(config,entries):
    from .combined import blocks
    errors=elective_problems(config)
    scheduled={e['group_id'] for e in entries}
    for block in blocks(config):
        if not scheduled.intersection(block.group_ids):continue
        if not set(block.group_ids)<=scheduled:
            errors.append(block.name+': all participating divisions must be scheduled together.')
        alternatives=[]
        for option in block.options:
            copies=[]
            for o in config.offerings:
                if o.group_id not in block.group_ids or o.subject_id!=option.subject_id:continue
                copies.append(sorted((e['day'],e['slot'],e['duration'],e['room_id']) for e in entries if e['offering_id']==o.id and e['kind']=='lecture'))
            if len(copies)!=len(block.group_ids) or any(c!=copies[0] for c in copies[1:]):
                errors.append(block.name+': combined copies must share every time and room.')
            if copies:alternatives.append([(d,s,n) for d,s,n,r in copies[0]])
        if any(t!=alternatives[0] for t in alternatives[1:]):errors.append(block.name+': options must run at the same times.')
    return errors


def batch_metrics(config,entries):
    occupied=defaultdict(set)
    offerings={o.id:o for o in config.offerings}
    for e in entries:
        for p in range(e['slot'],e['slot']+e['duration']):
            occupied[e['group_id'],e['day'],p].update(affected_units(config,offerings[e['offering_id']]))
    missing=partial=full=0
    for g in config.groups:
        units=student_units(config,g)
        if len(units)<2 or group_options(config,g): continue
        for d in range(len(config.settings.days)):
            for p in config.settings.available(d):
                count=len(occupied[g.id,d,p])
                if count:
                    missing+=len(units)-count
                    partial+=count<len(units)
                    full+=count==len(units)
    return {'missing_batch_periods':missing,'partial_periods':partial,'full_periods':full,
            'note':'Parallel batches are optimized while exact hours, teachers, rooms and two-hour labs stay mandatory. Shared tutorial teachers may require partial batch periods.'}
