"""Offline review, department reporting and draft tools."""
from collections import Counter
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import json,os,sqlite3,secrets
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from . import storage,copilot_api as cp,local_ai
from .analytics import analyze
from .domain import Configuration
from .editing import edit_result
from .resources import session_specs,eligible_rooms,lab_allowance_sessions
from .copilot import repair,verified_candidate
from .chat_tools import cover

router=APIRouter(prefix='/api/studio')

def record(i):
    r=storage.get_generation(i)
    if not r or r['result']['status']!='feasible':raise HTTPException(404,'Choose a successful saved timetable.')
    return r

def report(r):
    c=Configuration(**r['config'])
    a=analyze(r)
    es=r['result']['entries']
    rooms={x.id:x.kind for x in c.rooms}
    clashes=Counter()
    for issue in a['violations']:
        if 'overlapping sessions' in issue:
            key,ident=issue.split(' ',2)[:2]
            clashes[rooms.get(ident.rstrip(':'),'classroom') if key=='room' else key]+=1
    groups={e['group_id'] for e in es}
    actual=Counter()
    for e in es:actual[e['offering_id'],e['kind']]+=e['duration']
    planned=filled=tutorials=0
    for o in c.offerings:
        if o.group_id not in groups:continue
        for kind,n,d in session_specs(c,o):
            planned+=n*d
            filled+=min(n*d,actual[o.id,kind])
            if kind=='tutorial':tutorials+=n
    exceptions=lab_allowance_sessions(c,es)
    minutes=sum(x['minutes_before']+x['minutes_after'] for x in exceptions)
    changes=a['classroom_optimization']['classroom_changes']
    percent=round(100*filled/planned,1) if planned else 0
    score=max(0,round(percent-10*a['hard_conflicts']-3*a['internal_gaps']-minutes/45-.1*changes,1))
    departments=[]
    for dept in c.departments:
        ids={g.id for g in c.groups if g.department_id==dept.id and g.id in groups}
        subset=[e for e in es if e['group_id'] in ids]
        if subset:departments.append(dict(name=dept.name,divisions=len(ids),sessions=len(subset),faculty=len({e['teacher_id'] for e in subset if e['teacher_id']}),labs=sum(e['kind']=='lab' for e in subset)))
    return dict(id=r['id'],name=r['name'],term=r['academic_term'],score=score,faculty=clashes['teacher'],classrooms=clashes['classroom'],labs=clashes['lab'],
        gaps=a['internal_gaps'],hard=a['hard_conflicts'],late=len(exceptions),minutes=minutes,changes=changes,
        tutorials=f"{sum(e['kind']=='tutorial' for e in es)}/{tutorials}",completion=percent,issues=a['violations'],
        exceptions=[cp.label(c,e)+' · '+cp.describe(c,e) for e in exceptions],departments=departments)

@router.get('/audit/{identifier}')
def audit(identifier:int):
    return report(record(identifier))

def difference(r,other):
    def rows(rec):
        c=Configuration(**rec['config'])
        indices=Counter()
        out={}
        for e in rec['result']['entries']:
            key=(e['offering_id'],e['kind'])
            indices[key]+=1
            label=cp.label(c,e) if e.get('teacher_id') else f"{e['group_id']} · Independent project"
            out[key,indices[key]]=label+' · '+cp.describe(c,e)
        return out
    old,new=rows(r),rows(other)
    return [dict(before=old.get(k,'—'),after=new.get(k,'—')) for k in dict.fromkeys([*old,*new]) if old.get(k)!=new.get(k)]

@router.get('/compare/{first}/{second}')
def compare(first:int,second:int):
    a,b=record(first),record(second)
    return dict(reports=[report(a),report(b)],changes=difference(a,b),comparable=a['config']==b['config'] and {e['group_id'] for e in a['result']['entries']}=={e['group_id'] for e in b['result']['entries']})

def proposal(r,result,title):
    new={**r,'result':result}
    summary=report(new)
    if summary['hard'] or summary['gaps']:raise HTTPException(422,'The revised schedule failed validation.')
    token=secrets.token_urlsafe(24)
    with cp.mutex:
        cp.pending[token]=(cp.monotonic()+1800,r,result)
        if len(cp.pending)>16:cp.pending.popitem(last=False)
    return dict(token=token,title=title,report=summary,changes=difference(r,new))

class Move(BaseModel):
    index:int=Field(ge=0)
    day:int=Field(ge=0,le=6)
    slot:int|None=Field(default=None,ge=0,le=15)
    room:str|None=None
    keep_room:bool=False

@router.post('/move/{identifier}')
def move(identifier:int,m:Move):
    r=record(identifier)
    c=Configuration(**r['config'])
    es=r['result']['entries']
    if m.index>=len(es) or m.day>=len(c.settings.days):raise HTTPException(422,'Choose an existing session and day.')
    e=es[m.index]
    o=next(o for o in c.offerings if o.id==e['offering_id'])
    slots=[m.slot] if m.slot is not None else [e['slot']]+[p for p in c.settings.available(m.day) if p!=e['slot']]
    rooms=[m.room or e['room_id']]
    if not m.keep_room and not m.room:rooms.extend(x.id for x in eligible_rooms(c,o,e['kind']) if x.id!=e['room_id'])
    failures=Counter()
    baseline=len(lab_allowance_sessions(c,es))
    for slot in slots:
        if not c.settings.fits(m.day,slot,e['duration']):
            failures['Session crosses a break, blocked period or the end of the day.']+=1
            continue
        for rid in rooms:
            if (m.day,slot,rid)==(e['day'],e['slot'],e['room_id']):continue
            try:result,issues=edit_result(r,[SimpleNamespace(entry_index=m.index,day=m.day,slot=slot,room_id=rid)])
            except ValueError as exc:raise HTTPException(422,str(exc)) from exc
            if issues:
                failures.update(issues)
                if m.slot is not None and m.keep_room:break
                if any('teacher ' in issue or 'student ' in issue or 'internal gaps' in issue or 'faculty availability' in issue for issue in issues):break
                continue
            if len(result['lab_availability_exceptions'])>baseline:
                failures['This move would increase faculty timing exceptions.']+=1
                continue
            return proposal(r,result,'Requested move')
    reason=' '.join(x[0] for x in failures.most_common(5))
    for teacher in c.teachers:reason=reason.replace('teacher '+teacher.id+':',teacher.name+':')
    for room in c.rooms:reason=reason.replace('room '+room.id+':','Room '+room.name+':')
    for batch in c.batches:reason=reason.replace('student '+batch.id+':','Batch '+batch.name+':')
    raise HTTPException(422,'No valid single move found. '+(reason or 'Select a different time or room.'))

@router.post('/alternatives/{identifier}')
def alternatives(identifier:int,group:str='',labs_only:bool=False,locked:str='',reduce_wait:bool=False):
    try:locks={int(i) for i in locked.split(',') if i}
    except ValueError:raise HTTPException(422,'Invalid lock selection.')
    r=record(identifier)
    c=Configuration(**r['config'])
    if any(i<0 or i>=len(r['result']['entries']) for i in locks):raise HTTPException(422,'Unknown session.')
    if group and group not in {g.id for g in c.groups}:raise HTTPException(422,'Unknown division.')
    if not cp.search.acquire(False):raise HTTPException(409,'A search is running.')
    results=[]
    try:
        base=report(r)
        if not group and not labs_only and not locks and not reduce_wait:
            match=verified_candidate(r)
            if match:results.append(('Rechecked timing repair',match))
        res,note=repair(r,seconds=4,allow_te=False,only_group=group,locks=locks,reduce_wait=reduce_wait)
        if res:results.append(('Lab timing repair',res))
        if not results and not labs_only:
            res,note=repair(r,seconds=6,allow_te=True,only_group=group,locks=locks,reduce_wait=reduce_wait)
            if res:results.append(('Third-year lecture and lab repair',res))
        # Look for different audited classroom allocations at the same times.
        from .classrooms import classroom_metrics
        source=results[0][1] if results else r['result']
        es=source['entries']
        count=0
        for change in classroom_metrics(c,es)['changes']:
            if group and change['group_id']!=group:continue
            if labs_only:break
            for offset,room in [(0,change['from_room']),(-1,change['to_room'])]:
                index=next((i for i,e in enumerate(es) if e['group_id']==change['group_id'] and e['kind']=='lecture' and e['day']==change['day'] and e['slot']==change['slot']+offset),None)
                if index is None or index in locks:continue
                e=es[index]
                if group and any(x['group_id']!=group and x['day']==e['day'] and x['slot']==e['slot'] and x['teacher_id']==e['teacher_id'] for x in es):continue
                count+=1
                alt,issues=edit_result({**r,'result':source},[SimpleNamespace(entry_index=index,day=e['day'],slot=e['slot'],room_id=room)])
                if not issues and classroom_metrics(c,alt['entries'])['classroom_changes']<classroom_metrics(c,es)['classroom_changes']:
                    results.append(('Room continuity option '+str(len(results)+1),alt))
                if len(results)>=3 or count>=16:break
            if len(results)>=3 or count>=16:break
        options=[]
        for title,result in results:
            if any(result['entries'][i]!=r['result']['entries'][i] for i in locks):continue
            if group and any(x!=y and x['group_id']!=group for x,y in zip(r['result']['entries'],result['entries'])):continue
            if any(result['entries']==old['entries'] for _,old in results[:results.index((title,result))]):continue
            options.append(proposal(r,result,title))
        options.sort(key=lambda x:(-x['report']['score'],len(x['changes'])))
        return dict(original=base,options=options,note=note if not options else 'Ranked by audit score, then fewest changes.')
    finally:cp.search.release()

class Leave(BaseModel):
    teacher:str
    day:date
    action:str='check'

def leave_table(db):
    db.execute('CREATE TABLE IF NOT EXISTS faculty_leave(teacher TEXT,day TEXT,PRIMARY KEY(teacher,day))')

@router.post('/leave/{identifier}')
def leave(identifier:int,payload:Leave):
    r=record(identifier)
    c=Configuration(**r['config'])
    if not any(t.id==payload.teacher for t in c.teachers):raise HTTPException(422,'Unknown faculty member.')
    day=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][payload.day.weekday()]
    with storage.connect() as db:
        leave_table(db)
        key=(payload.teacher,payload.day.isoformat())
        if payload.action=='record':db.execute('INSERT OR IGNORE INTO faculty_leave VALUES(?,?)',key)
        if payload.action=='remove':db.execute('DELETE FROM faculty_leave WHERE teacher=? AND day=?',key)
        absent={row[0] for row in db.execute('SELECT teacher FROM faculty_leave WHERE day=?',(key[1],))}
    text=cover(r,{payload.teacher},c.settings.days.index(day),absent) if day in c.settings.days else 'No teaching day in this calendar.'
    return dict(text=text,absent=[t.name for t in c.teachers if t.id in absent])

def backups():
    return Path(os.environ.get('UNISCHED_DB',storage.DEFAULT_DB)).parent/'snapshots'

def snapshot(daily=False):
    root=backups()
    root.mkdir(parents=True,exist_ok=True)
    path=root/(date.today().isoformat()+('-startup' if daily else '-'+secrets.token_hex(4))+'.db')
    if not path.exists():
        temp=path.with_suffix('.'+secrets.token_hex(4)+'.tmp')
        with storage.connect() as src:
            dest=sqlite3.connect(temp)
            try:
                src.backup(dest)
                if dest.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise sqlite3.DatabaseError("Snapshot check failed")
            finally:dest.close()
        temp.replace(path)
    return path.name

@router.post('/backup')
def backup():
    return {'file':snapshot()}

@router.get('/settings')
def settings():
    return dict(backups=sorted([x.name for x in backups().glob('*.db')],reverse=True),models=local_ai.models(),current=local_ai.MODEL)

@router.post('/model/{size}')
def change(size:str):
    local_ai.select(size)
    return settings()
