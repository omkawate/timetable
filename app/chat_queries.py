"""Read-only questions evaluated on historical configuration snapshots."""
import re
import json
from collections import OrderedDict
from threading import Lock
from . import storage
from .chat_context import SPAN, followup
from .availability import free_resources
from .analytics import analyze
from .domain import Configuration
from .resources import lab_allowance_sessions
from .chat_intent import predict
from .chat_solver import suggest

def resolve(question,default):
    q=question.lower()
    if re.search(r'which (?:saved )?(?:version|plan|timetable) (?:has|is) (?:the )?(?:fewest|least|best)',q) or re.search(r'\b(?:all|every|each) (?:saved )?(?:versions?|timetables?)\b',q):
        with storage.connect() as db:
            return [row[0] for row in db.execute('SELECT id FROM generations ORDER BY id DESC')]
    pattern=r'(?:\b(?:versions?|ver|v|timetables?|group)\s*(?:no\.?\s*)?#?\s*|#)(\d{1,9})\b'
    ids=[int(n) for n in re.findall(pattern,q)]
    pair=re.search(r'\b(\d+)\s*(?:and|or|vs\.?|versus|with|to|,)\s*(?:v|#)?(\d+)\b',q)
    if pair and re.search(r'compar|difference|versions|between|which version|better|\bvs\b|versus',q):
        ids.extend(map(int,pair.groups()))
    if any(i>2147483647 for i in ids):raise ValueError('Invalid version number.')
    if not ids and default:ids=[default]
    return list(dict.fromkeys(ids))

def time_of(q):
    q=q.replace('noon','12 pm').replace('a.m.','am').replace('p.m.','pm')
    q=re.sub(r'\b(?:version|timetable|v)\s*#?\d+','',q)

    m=re.search(r'\b(?:at|to|from|by)\s*(\d{1,2})(?:[:.]([0-5]\d))?\s*(am|pm)?\b',q)
    if not m:m=re.search(r'\b(\d{1,2})(?:[:.]([0-5]\d))?\s*(am|pm)\b',q)
    if not m:m=re.search(r'\b(\d{1,2})[:.]([0-5]\d)()\b',q)
    if not m:return None
    h=int(m[1])
    if h>23 or (m[3] and not 1<=h<=12):return None
    if m[3]:h=h%12+12*(m[3]=='pm')
    elif 1<=h<=6:h+=12
    return f'{h:02}:{m[2] or "00"}'

def query(r,q,kind):
    c=Configuration(**r['config'])
    s=c.settings
    p=s.periods()
    entries=r['result']['entries']
    def word(w):return w and re.search(r'(?<!\w)'+re.escape(w.lower())+r'(?!\w)',q)
    selected={t.id for t in c.teachers if word(t.short_code) or any(word(w) for w in t.name.split() if len(w)>3 and w.lower() not in ('faculty','external','department','mrs.','prof.'))}
    day=next((i for i,d in enumerate(s.days) if word(d) or word(d[:3])),None)
    clock=time_of(q)
    if kind=='cover':
        from .chat_tools import cover
        return cover(r,selected,day)
    if kind=='schedule':
        teachers={t.id:t.name for t in c.teachers}
        rooms={x.id:x.name for x in c.rooms}
        subjects={x.id:x for x in c.subjects}
        batches={x.id:x.name for x in c.batches}
        groups={x.id:x for x in c.groups}
        room=re.search(r'\b(?:classroom|room|lab)\s*#?\s*(\d{3,4})\b',q)
        sem=re.search(r'\bsem(?:ester)?\s*(\d+)\b',q)
        year=next((i for i,n in [(2,'second year'),(3,'third year'),(4,'final year'),(4,'fourth year'),(2,'se'),(3,'te'),(4,'be year')] if word(n)),None)
        div=re.search(r'\bdiv(?:ision)?\s*([a-z])\b',q)
        batch=re.search(r'\b([a-z]\d)\b',re.sub(r'\bv\d+','',q))
        codes={x.id for x in c.subjects if len(x.code)>2 and word(x.code)}
        typ=next((k for k,pattern in [('lecture','theory|lectures?|lec'),('tutorial','tutorials?'),('project','projects?'),('lab','labs?|practicals?')] if re.search(r'\b('+pattern+r')\b',q)),None)
        lines=[]
        for e in sorted(entries,key=lambda x:(x['day'],x['slot'])):
            g=groups[e['group_id']]
            name=batches.get(e.get('batch_id'),'')
            start,end=p[e['slot']][0],p[e['slot']+e['duration']-1][1]
            if selected and e['teacher_id'] not in selected or day is not None and day!=e['day']:continue
            if room and rooms.get(e['room_id'])!=room[1] or sem and g.semester!=int(sem[1]):continue
            if year and (g.semester+1)//2!=year or div and g.division.lower()!=div[1]:continue
            if batch and name.lower()!=batch[1] or typ and typ!=e['kind']:continue
            if codes and e['subject_id'] not in codes:continue
            if clock and not start<=clock<end:continue
            lines.append(f"{s.days[e['day']]} {start}–{end} · Sem {g.semester} {name or g.division} · {subjects[e['subject_id']].name} ({e['kind']}) · {teachers.get(e['teacher_id'],'Independent')} · {rooms.get(e['room_id'],'No room')}")
        return '\n'.join([f"{len(lines)} matching sessions."]+lines)
    if kind=='free':
        span=re.search(SPAN,q)
        if span:clock=time_of('at '+span[1])
        if day is None or clock is None:return 'Include a day and time, for example Monday at 11 AM.'
        slot=next((i for i,(a,b) in enumerate(p) if a<=clock<b),None)
        if slot is None:return 'That time is outside teaching periods.'
        duration=2 if re.search(r'\b(?:two|2)[ -](?:hour|period)',q) else 1
        if span:
            end=time_of('at '+span[2])
            stop=next((i for i,(_,b) in enumerate(p) if b==end and i>=slot),None)
            if stop is None or clock!=p[slot][0]:
                return 'Please use the start and end times of complete timetable periods.'
            duration=stop-slot+1
        try:f=free_resources(r,day,slot,duration)
        except ValueError as e:return str(e)
        names=[t['name'] for t in f['teachers'] if not selected or t['id'] in selected]
        lines=[f"{f['day']} {f['start']}–{f['end']}"]
        if 'only rooms' not in q and 'only labs' not in q:
            lines.append(f"Free faculty ({len(names)}) — "+(', '.join(names) or 'none'))
        if 'only faculty' not in q:
            for k in ('classrooms','labs'):
                if 'only labs' in q and k!='labs':continue
                if 'only rooms' in q and k!='classrooms':continue
                lines.append(f"{k.title()} ({len(f[k])}) — "+(', '.join(x['name'] for x in f[k]) or 'none'))
        return '\n'.join(lines)
    if kind=='move':
        return suggest(r,c,selected,bool(selected and re.search(r'move|shift|reschedule',q)))
    if kind=='arrival':
        if len(selected)!=1 or not clock:return 'Specify one faculty code and a new arrival time, for example RVB arrival at 9:45.'
        t=next(t for t in c.teachers if t.id in selected)
        if clock>=t.departure:return 'Arrival must be earlier than departure.'
        subjects={x.id:x.name for x in c.subjects}
        rows=[f"{s.days[e['day']]} {p[e['slot']][0]} · {subjects[e['subject_id']]} · {e['kind']}" for e in entries if e['teacher_id']==t.id and p[e['slot']][0]<clock]
        return '\n'.join([f"Preview for {t.name}, {clock}–{t.departure}. {len(rows)} sessions start before the proposed arrival."]+rows)
    if kind=='late':
        rows=lab_allowance_sessions(c,entries)
        subjects={x.id:x.name for x in c.subjects}
        rooms={x.id:x.name for x in c.rooms}
        batches={x.id:x.name for x in c.batches}
        groups={x.id:x for x in c.groups}
        lines=[]
        for e in sorted(rows,key=lambda x:(x['day'],x['slot'])):
            if selected and e['teacher_id'] not in selected or day is not None and day!=e['day']:continue
            g=groups[e['group_id']]
            offset=[]
            if e['minutes_before']:offset.append(f"{e['minutes_before']} min before arrival")
            if e['minutes_after']:offset.append(f"{e['minutes_after']} min after departure")
            lines.append(f"• {s.days[e['day']]} · Sem {g.semester} {batches.get(e.get('batch_id'),g.division)} · {subjects[e['subject_id']]} · Room {rooms.get(e['room_id'],'—')} · {e['teacher_name']} · {e['start']}–{e['end']} ({e['arrival']}–{e['departure']}) · {', '.join(offset)}")
        return '\n'.join([f'{len(lines)} labs outside regular faculty hours.']+lines)
    audit=analyze(r)
    if kind=='load':
        rows=sorted(audit['teachers'],key=lambda x:-x['hours'])
        lines=['Scheduled hours per week. '+('Caps enabled.' if s.enforce_faculty_caps else 'Caps disabled. Hours are ranked by workload.')]
        for t in rows:
            if selected and t['id'] not in selected:continue
            over=s.enforce_faculty_caps and (t['hours']>t['weekly_limit'] or max(t['daily'],default=0)>t['daily_limit'])
            if ('zero' in q or 'no teaching' in q) and t['hours']!=0:continue
            lines.append(f"{t['name']} · {t['hours']:g} h (lecture {t['lecture_hours']:g}, lab {t['lab_hours']:g}, tutorial {t['tutorial_hours']:g}, project {t['project_hours']:g})"+(' · over limit' if over else ''))
        return '\n'.join(lines)
    return f"{audit['hard_conflicts']} hard conflicts · {audit['internal_gaps']} gaps · {len(lab_allowance_sessions(c,entries))} labs outside hours · {audit['classroom_optimization']['classroom_changes']} classroom changes · {len(entries)} sessions"

def answer(records,question):
    q=question.lower()
    kind=predict(q)
    if q.strip(' !?.') in ('hi','hello','hey','help','what can you do','what can you do for me'):
        return 'I can check timing, find free faculty and rooms, compare versions, and test lab swaps. Try “Who is free Monday at 11 am?” or “Show late labs in all versions”.'
    if re.search(r'\b(absent|absence|substitute|substitutes|on leave|replacement teacher|cover for)\b',q):kind='cover'
    elif len(records)>1 and re.search(r'compar|difference|better|quality|\bvs\b|versus|which version',q) and 'workload' not in q:
        kind='compare'
    elif re.search(r'arriv|comes? (?:at|from)|start time',q) and re.search(r'change|what if|preview|arrival at',q):kind='arrival'
    elif re.search(r'clash|conflict|double.book|overlap',q) and not re.search('arrival|arrives|reports',q):kind='other'
    elif re.search(r'\b(free|vacant|available|unoccupied|unused|empty|substitution|vacancies)\b',q):kind='free'
    elif re.search(r'lab|practical',q) and re.search(r'\b(move|shift|reschedule|fix|eliminate|reduce|optimize|suggest)\b',q) and not re.search(r'(?:after|past|their|regular|duty|staff|outside|beyond|his|her|work|faculty) shift\b',q):kind='move'
    elif re.search('lab|practical',q) and re.search('outside|late|out of|departure|exception|beyond|before arrival|within|overtime|faculty timing|past .*shift|after .*shift|stay back',q):kind='late'
    elif re.search('workload|teaching hours|overload|teaching load|busiest',q):kind='load'
    elif re.search('clash|conflict|overlap',q):kind='other'
    elif re.search(r'\b(schedule|bookings|who teaches|who is teaching|room \d+|batch [a-z]\d|division [a-z])\b',q) and kind not in ('arrival','free'):kind='schedule'
    if kind=='free' and not re.search('free|availab|vacan|empty|unoccupied|open slot|unused|substitut|no (?:bookings|class|lecture)|cover|not teaching|spare|idle staff|can take',q):kind='other'
    if kind=='arrival' and not re.search('arriv|start|report|come|begin|gets to',q):kind='other'
    if kind=='compare' and len(records)==1:kind='other'
    if kind=='late' and not re.search('late|latecom|out|hour|tim|exceed|duty|departure|arrival|exception|shift|beyond|past',q):kind='other'
    if kind=='move' and not re.search('move|shift|reschedul|improve|fix|eliminate|reduce|optimi|suggest|adjust|reassign|rotate|rotation|swap|exchange|better|rearrange|alternative|fit labs|shuffle|resolve|minimi|different time',q):kind='other'
    if kind=='other' and len(records)==1:return None
    if kind=='move' and len(records)>1:return 'Choose one version for a solver preview. You can compare all versions first.'
    lines=[]
    for r in records:
        lines.append(f"Timetable #{r['id']} · {r.get('academic_term','')} · {r['name']}")
        lines.append(query(r,q,kind) if r['result']['status']=='feasible' else 'No feasible schedule recorded.')
    return '\n'.join(lines)

# A snapshot's content is the cache key. Replacing a database with one that
# reuses the same version IDs cannot reuse stale results.
def checked_answer(ids,question,entry,history=()):
    from fastapi import HTTPException
    from hashlib import sha256
    rows=[]
    fingerprint=sha256()
    with storage.connect() as db:
        for identifier in ids:
            row=db.execute('SELECT id,name,academic_term,config,result FROM generations WHERE id=?',(identifier,)).fetchone()
            if row is None:raise HTTPException(404,f'Timetable #{identifier} not found.')
            workflow=storage._workflow(db,identifier)
            for value in (*row,workflow):
                fingerprint.update(str(value).encode())
                fingerprint.update(b'\0')
            rows.append((row,workflow))
    if history and len(ids)==1 and entry is None:
        question=followup(question,history,json.loads(rows[0][0]['config'])['teachers'])
    key=(fingerprint.digest(),question,entry)
    with _lock:
        if key in _answers:
            _answers.move_to_end(key)
            return _answers[key]
    from .assistant import local_advice
    records=[]
    for row,workflow in rows:
        config=json.loads(row['config'])
        config.setdefault('settings',{}).setdefault('spread_lectures',False)
        records.append({**dict(row),'workflow':workflow,'config':config,'result':json.loads(row['result'])})
    text=answer(records,question) if entry is None else None
    if text is None:
        text,facts=local_advice(records,question,entry)
        if (entry is None and len(records)==1 and not facts.get('direct_check') and
            not re.search(r'clash|gap|audit|summary|conflict|classroom change|room change|replacement room|overlap|summari|quality|violations',question,re.I)
            and 'matching sessions' not in text):
            facts['needs_interpretation']=True
    else:
        facts={'direct_check':not question.lower().startswith(('explain ','why ')),'versions':ids}
    facts['resolved_question']=question
    if len(text)<100000 and 'No audited solution' not in text:
        with _lock:
            _answers[key]=(text,facts)
            if len(_answers)>64:_answers.popitem(last=False)
    return text,facts

_lock=Lock()
_answers=OrderedDict()
