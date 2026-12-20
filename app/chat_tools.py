"""Read-only offline Qwen tool selection and faculty cover checks."""
import json
import re
from fastapi import HTTPException
from . import local_ai,storage
from .availability import free_resources
from .domain import Configuration

TASKS={'free':'who is free','schedule':'show schedule','late':'labs outside faculty hours',
       'load':'show teaching workload','arrival':'preview arrival at','clashes':'check clashes',
       'cover':'find substitutes for','clarify':''}

def cover(record,selected,day,absent=()):
    c=Configuration(**record['config'])
    if len(selected)!=1 or day is None:
        return 'Which faculty member and weekday? For example, “JRG is absent Wednesday. Who can cover?”'
    staff=next(t for t in c.teachers if t.id in selected)
    entries=record['result']['entries']
    rows=[e for e in entries if e['teacher_id']==staff.id and e['day']==day]
    if not rows:return f"{staff.name} has no scheduled sessions on {c.settings.days[day]}."
    subjects={s.id:s.name for s in c.subjects}
    groups={g.id:g for g in c.groups}
    batches={b.id:b.name for b in c.batches}
    rooms={r.id:r.name for r in c.rooms}
    out=[f"Cover options for {staff.name} on {c.settings.days[day]}"]
    for e in sorted(rows,key=lambda e:e['slot']):
        f=free_resources(record,day,e['slot'],e['duration'])
        group=groups[e['group_id']]
        out.append(f"{f['start']}–{f['end']} · Sem {group.semester} {batches.get(e['batch_id'],group.division)} · {subjects[e['subject_id']]} ({e['kind']}) · {rooms.get(e['room_id'],'—')}")
        experienced={x['teacher_id'] for x in entries if x['subject_id']==e['subject_id'] and x['kind']==e['kind']}
        matches,other=[],[]
        for t in f['teachers']:
            if t['id'] in absent or t['id']==staff.id or (e['kind']=='lab' and not t['lab_eligible']):continue
            if any(t[key] is not None and t[key]<e['duration'] for key in ('remaining_daily_periods','remaining_weekly_hours')):continue
            (matches if t['id'] in experienced else other).append(t['name'])
        out.append('Also teaching this subject and session type — '+(', '.join(matches) or 'none available'))
        out.append('Other free faculty — '+(', '.join(other) or 'none'))
    out.append('Check qualifications and outside duties before assigning cover. No assignments changed.')
    return '\n'.join(out)

def interpret(identifier,question,history):
    """Only the requested saved snapshot is accessible. No model-provided commands."""
    r=storage.get_generation(identifier)
    if not r or r['result']['status']!='feasible':
        raise HTTPException(422,'Choose a successful saved version.')
    if not local_ai.available():
        raise HTTPException(409,'Qwen is not installed. Local timetable checks are available.')
    if local_ai.busy():raise HTTPException(409,'Qwen is busy. Local checks are still available.')
    c=Configuration(**r['config'])
    codes={t.short_code:t.name for t in c.teachers if t.short_code}
    fields={'task':list(TASKS),'faculty':['']+list(codes),'day':['']+c.settings.days}
    props={k:dict(type='string',enum=v) for k,v in fields.items()}
    props['time']={'type':'string','pattern':'^([0-2][0-9]:[0-5][0-9])?$'}
    schema=dict(type='object',properties=props,required=list(props),additionalProperties=False)
    prompt=('Choose one read-only timetable query. Use prior questions to resolve pronouns and follow-ups. '
            'Use empty strings for missing filters. Never invent a person, time or day. Time uses HH:MM. '
            'cover means a named teacher is absent. free means who is available. late means labs outside faculty hours. '
            'arrival is a hypothetical shift start. load means teaching hours. schedule lists classes. '
            'clashes checks collisions. Use clarify for changes, unsupported or ambiguous requests. '
            'Example: after "RVB schedule" then "how many hours does she teach?" choose load with faculty RVB. '
            'After "free Monday at 11" then "and Tuesday?" choose free Tuesday 11:00.')
    context=dict(faculty=codes,previous=[t.content[:300] for t in history if t.role=='user'][-5:],question=question)
    try:
        raw=local_ai.chat([dict(role='system',content=prompt),dict(role='user',content=json.dumps(context))],schema=schema,limit=96)
        plan=json.loads(raw)
        if not isinstance(plan,dict) or set(plan)!=set(props) or any(plan[k] not in values for k,values in fields.items()):raise ValueError
        time=plan['time']
        if not isinstance(time,str) or time and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',time):raise ValueError
    except (TypeError,ValueError,KeyError) as exc:
        raise HTTPException(422,'Please include a faculty code or a weekday and time.') from exc
    task=plan['task']
    code=plan['faculty']
    day=plan['day']
    if task=='clarify':return {'answer':'Please specify the timetable detail you need, such as a teacher’s workload, a lab timing check or free faculty at a given time.'}
    if task=='free' and not (day and time):return {'answer':'Which weekday and time should I check?'}
    if task=='arrival' and not (code and time):return {'answer':'Which faculty member and new arrival time should I check?'}
    if task=='cover' and not (code and day):return {'answer':'Who needs cover, and on which weekday?'}
    if task=='schedule' and not (code or day or time):return {'answer':'Whose schedule or which weekday should I check?'}
    if task in ('load','arrival','clashes'):day=''
    if task not in ('free','schedule','arrival'):time=''
    if task=='clashes':code=''
    if task=='arrival':q=f'preview {code} arrival at {time}'
    else:q=' '.join(x for x in [TASKS[task],code,day,'at '+time if time else ''] if x)
    from .chat_queries import query
    if task=='clashes':
        from .assistant import local_advice
        answer=local_advice([r],q)[0]
    else:answer=query(r,q.lower(),task)
    return dict(answer=answer,resolved=q)
