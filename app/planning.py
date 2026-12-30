"""Term planning and dated overlays. Saved generation snapshots stay immutable."""
from collections import Counter
from datetime import date
from typing import Literal
import json
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from . import storage,terms,studio
from .domain import Configuration
from .resources import eligible_rooms,teacher_available,affected_units
from .scheduler import preflight

router=APIRouter(prefix='/api/planning')

def reject(message):
    raise HTTPException(422,message)

def current():
    state=storage.get_config()
    return state['revision'],Configuration(**state['configuration'])

def readiness(c):
    from .main import default_plan
    notices=[]
    for s in c.subjects:
        for g in c.groups:
            if (g.department_id,g.semester)!=(s.department_id,s.semester):continue
            os=[o for o in c.offerings if o.group_id==g.id and o.subject_id==s.id]
            key=f'Sem {g.semester} {g.division} · {s.code}'
            if not os:
                notices.append(key+' — no assignment')
                continue
            for kind in ('labs','tutorials'):
                if s.course_type!=kind[:-1] and not any(getattr(o,kind) for o in os):continue
                ids={o.batch_id for o in os if getattr(o,kind)}
                missing=[b.name for b in c.batches if b.group_id==g.id and b.id not in ids]
                if missing and None not in ids:notices.append(key+' — missing '+kind+' for '+', '.join(missing))
            if s.course_type in ('theory','mixed') and not any(o.lectures for o in os):
                notices.append(key+' — check missing theory')
    plan=default_plan(c)
    problems=preflight(plan)
    checks=[]
    for attr,label in [('strict_lab_hours','Use standard lab allowances'),('final_labs_by_1545','Allow later final-year labs'),('final_year_from_ten','Allow earlier final-year starts')]:
        if problems and getattr(plan.settings,attr):
            trial=plan.model_copy(deep=True)
            setattr(trial.settings,attr,False)
            remaining=preflight(trial)
            if len(remaining)<len(problems):checks.append(f'{label} — {len(problems)-len(remaining)} fewer preflight warnings')
    return dict(notices=notices,issues=problems,checks=checks)

@router.get('/check')
def check():
    rev,c=current()
    return dict(revision=rev,**readiness(c))

def assignment_map(c):
    subjects={s.id:s.code for s in c.subjects}
    groups={g.id:f'{g.department_id} · Sem {g.semester} {g.division}' for g in c.groups}
    batches={b.id:b.name for b in c.batches}
    teachers={t.id:t.name for t in c.teachers}
    return Counter(f'{groups[o.group_id]} {batches.get(o.batch_id,"")} · {subjects[o.subject_id]} · {teachers.get(o.teacher_id,"Independent")} · {k} × {getattr(o,k)}'
        for o in c.offerings for k in ('lectures','labs','tutorials','projects') if getattr(o,k))

class Edit(BaseModel):
    revision:int
    action:Literal['copy','replace','compare']
    source:str=''
    old:str=''
    new:str=''
    ids:list[str]=Field(default_factory=list)
    confirm:bool=False

@router.post('/change')
def change(p:Edit,request:Request):
    rev,c=current()
    if p.revision!=rev:raise HTTPException(409,'Reload the page. Academic data changed.')
    prev=assignment_map(c)
    if p.action=='replace':
        if p.old==p.new or not p.ids or not any(t.id==p.new for t in c.teachers):reject('Select different professors and at least one assignment.')
        selected=[o for o in c.offerings if o.id in p.ids and o.teacher_id==p.old]
        if len(selected)!=len(p.ids):reject('Check the selected assignments.')
        for o in selected:
            if o.labs and not next(t.lab_eligible for t in c.teachers if t.id==p.new):reject('Replacement is not eligible for labs.')
            o.teacher_id=p.new
    else:
        active=terms.listing()['active']
        if p.action=='copy' and (c.offerings or c.subjects or c.elective_sets):
            reject('Open an empty destination term before copying. Existing data is protected.')
        with storage.connect() as db:
            row=db.execute('SELECT body FROM academic_terms WHERE name=?',(p.source,)).fetchone()
        if not row or p.source==active:reject('Choose a different saved term.')
        if p.action=='copy' and p.source.split(' · ')[-1]!=active.split(' · ')[-1]:
            reject('Copy Odd to Odd or Even to Even to preserve semester numbers.')
        old=Configuration(**json.loads(row[0]))
        if p.action=='compare':c=old
        else:
            c.subjects,c.offerings,c.elective_sets=old.subjects,old.offerings,old.elective_sets
            c.settings.combined_electives=old.settings.combined_electives
            c.settings.combined_elective_students=old.settings.combined_elective_students
    try:c=Configuration(**c.model_dump())
    except ValueError as exc:reject(str(exc)[:400])
    nxt=assignment_map(c)
    result=dict(added=list((nxt-prev).elements()),removed=list((prev-nxt).elements()),subjects=len(c.subjects),offerings=len(c.offerings))
    if p.confirm and p.action!='compare':
        request.state.event=p.action+' '+terms.listing()['active']
        result['backup']=studio.snapshot()
        try:result['revision']=storage.save_config(c.model_dump(),rev)
        except storage.RevisionConflict as exc:raise HTTPException(409,str(exc))
    return result

@router.get('/backup')
def backup():
    return FileResponse(studio.backups()/studio.snapshot(),headers={'Cache-Control':'no-store'})

def calendar(db):
    db.execute('CREATE TABLE IF NOT EXISTS daily_notes(plan INTEGER,day TEXT,kind TEXT,item TEXT,value TEXT,PRIMARY KEY(plan,day,kind,item))')
    studio.leave_table(db)

class Event(BaseModel):
    day:date
    kind:Literal['view','holiday','closed','covered','done','extra']
    item:str=''
    value:str=''
    slot:int=Field(default=0,ge=0)
    room:str=''
    remove:bool=False

@router.post('/day/{plan}')
def daily(plan:int,p:Event,request:Request):
    r=studio.record(plan)
    c=Configuration(**r['config'])
    s=c.settings
    weekday=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][p.day.weekday()]
    if weekday not in s.days:reject('This is not a teaching day.')
    d=s.days.index(weekday)
    key=(plan,p.day.isoformat())
    sessions={str(i):e for i,e in enumerate(r['result']['entries']) if e['day']==d}
    offers={o.id:o for o in c.offerings}
    teachers={t.id:t for t in c.teachers}
    rooms={x.id:x for x in c.rooms}
    periods=s.periods()
    with storage.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        calendar(db)
        absent={x[0] for x in db.execute('SELECT teacher FROM faculty_leave WHERE day=?',(key[1],))}
        notes={(x['kind'],x['item']):x['value'] for x in db.execute('SELECT * FROM daily_notes WHERE plan=? AND day=?',key)}
        if p.kind=='holiday':p.item='all'
        if p.kind!='view':
            if p.remove:notes.pop((p.kind,p.item),None)
            else:
                if p.kind=='closed' and p.item not in rooms:reject('Choose a room.')
                if p.kind in ('covered','done') and p.item not in sessions:reject('Choose a scheduled session.')
                if p.kind=='covered' and p.value not in teachers:reject('Select a professor.')
                if p.kind=='extra':
                    o=offers.get(p.item)
                    if not o or not o.lectures or o.batch_id or p.room not in rooms:reject('Choose a division lecture and room.')
                    from .resources import elective_code,year_available
                    from .college import allowed
                    if elective_code(c,o):reject('Combined electives require coordinated editing.')
                    g=next(g for g in c.groups if g.id==o.group_id)
                    if p.slot>=len(periods) or not s.fits(d,p.slot,1) or s.lecture_slots!=1:reject('Choose an available single period.')
                    if not allowed(s,g,o,'lecture',d,*periods[p.slot]) or not year_available(s,g,*periods[p.slot],'lecture'):reject('Outside permitted lecture hours.')
                    if p.room not in {x.id for x in eligible_rooms(c,o,'lecture')}:reject('Room is not eligible for this lecture.')
                    p.value=json.dumps([p.slot,p.room])
                notes[p.kind,p.item]=p.value
        holiday=('holiday','all') in notes
        closed={k for kind,k in notes if kind=='closed'}
        if holiday and any(k in ('covered','extra','done') for k,_ in notes) and not p.remove:
            if p.kind!='view':reject('Remove covers, completed sessions and extras before marking a holiday.')
        for (kind,k),value in notes.items():
            if kind=='extra':
                o=offers[k];slot,room=json.loads(value)
                sessions['extra-'+k]=dict(teacher_id=o.teacher_id,group_id=o.group_id,room_id=room,offering_id=k,subject_id=o.subject_id,kind='lecture',slot=slot,duration=1)
        lines=[]
        for k,e in sessions.items():
            start=e['slot'];end=start+e['duration']
            t=notes.get(('covered',k),e['teacher_id'])
            changed=('covered',k) in notes or k.startswith('extra-')
            clashes=[x for j,x in sessions.items() if j!=k and x['slot']<end and start<x['slot']+x['duration']]
            busy={notes.get(('covered',j),x['teacher_id']) for j,x in sessions.items() if j!=k and x['slot']<end and start<x['slot']+x['duration']}
            def fits(a):
                return a.id not in absent|busy and (e['kind']!='lab' or a.lab_eligible) and a.arrival<=periods[start][0] and a.departure>=periods[end-1][1]
            if changed and p.kind!='view' and not p.remove:
                if not t or not fits(teachers[t]) or e['room_id'] in closed:reject('Check staff availability, leave and room closures.')
                if k.startswith('extra-') and any(x['room_id']==e['room_id'] or x['group_id']==e['group_id'] for x in clashes):reject('Room or division is busy.')
            status='Holiday' if holiday else 'Room closed' if e['room_id'] in closed else 'Absent' if t in absent else 'Scheduled'
            if ('done',k) in notes:
                if p.kind=='done' and not p.remove and (p.day>date.today() or status!='Scheduled'):reject('Only elapsed teaching dates and available sessions can be marked complete.')
                if status=='Scheduled':status='Completed'
            lines.append(dict(id=k,entry=e,teacher=t,status=status,choices=[a.id for a in c.teachers if fits(a) and a.id!=e['teacher_id']]))
        if p.kind!='view':
            request.state.event=('undo ' if p.remove else '')+p.kind+' '+key[1]
            db.execute('DELETE FROM daily_notes WHERE plan=? AND day=? AND kind=? AND item=?',(*key,p.kind,p.item))
            if not p.remove:db.execute('INSERT INTO daily_notes VALUES(?,?,?,?,?)',(*key,p.kind,p.item,p.value))
        return dict(lines=lines,closed=sorted(closed),holiday=holiday,notes=list(notes))

class Brand(BaseModel):
    college:str=Field(default='',max_length=90)
    department:str=Field(default='',max_length=90)
    heading:str=Field(default='',max_length=80)
    logo:str=Field(default='',max_length=700000)
    view:Literal['teacher','group','classroom','lab']='group'

@router.post('/export/{plan}/{fmt}')
def branded(plan:int,fmt:Literal['pdf','xlsx'],p:Brand):
    from fastapi.responses import Response
    from . import exports
    import base64,io
    r=studio.record(plan)
    if p.logo:
        from PIL import Image
        try:
            raw=base64.b64decode(p.logo,validate=True)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in ('JPEG','PNG') or max(image.size)>1600:reject('Use a smaller PNG or JPEG.')
                image.thumbnail((160,160))
                stream=io.BytesIO()
                image.convert('RGBA').save(stream,'PNG')
                r['logo']=stream.getvalue()
        except (ValueError,OSError,Image.DecompressionBombError):reject('Use a readable PNG or JPEG logo.')
    r['branding']={0:p.college,1:p.department,3:p.heading}
    return Response((exports.pdf if fmt=='pdf' else exports.excel)(r,p.view),media_type='application/octet-stream')

class Rerun(BaseModel):
    locks:list[int]=Field(default_factory=list,max_length=1200)
    group:str=''
    lectures:bool=False

@router.post('/regenerate/{plan}')
def regenerate(plan:int,p:Rerun):
    from .main import generation_lock
    from .scheduler import generate
    if not generation_lock.acquire(False):raise HTTPException(409,'Another generation is running.')
    try:
        r=studio.record(plan)
        c=Configuration(**r['config'])
        es=r['result']['entries']
        ids={e['group_id'] for e in es}
        if p.group and p.group not in ids:reject('Unknown division.')
        if any(i<0 or i>=len(es) for i in p.locks):reject('Unknown session.')
        if ids!={g.id for g in c.groups}:reject('Choose a complete coordinated timetable.')
        pins=[e for i,e in enumerate(es) if i in p.locks or p.lectures and e['kind']=='lecture']
        targets=[p.group] if p.group else sorted(ids)
        result=generate(c,45,targets,es,search_entries=es,pins=pins,minimize_changes=True)
        if result['status']!='feasible':
            return dict(note=' '.join(i['problem']+' '+i['suggestion'] for i in result['issues'][:4]))
        def identity(e):
            return tuple(e.get(k) for k in ('offering_id','group_id','kind','day','slot','duration','teacher_id','room_id','batch_id'))
        after=Counter(map(identity,result['entries']))
        if any(not after[identity(e)] for e in es if e in pins or e['group_id'] not in targets):
            reject('A fixed placement changed. No draft created.')
        if after==Counter(map(identity,es)):return dict(note='The search retained all original placements. No duplicate draft created.')
        return dict(option=studio.proposal(r,result,'Regenerated from the selected snapshot'))
    finally:generation_lock.release()
