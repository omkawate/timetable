"""Local, short-lived proposals. Only explicit approval inserts a new draft."""
from collections import OrderedDict
import json
import re
import secrets
from threading import Lock
from time import monotonic
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel, Field
from . import storage,chat_queries
from .copilot import repair,verified_candidate
from .domain import Configuration
from .resources import lab_allowance_sessions
from .analytics import analyze

router=APIRouter(prefix='/api/copilot')
pending=OrderedDict()
mutex=Lock()
search=Lock()

class Request(BaseModel):
    question:str=Field(min_length=1,max_length=1500)
    generation_id:int|None=Field(default=None,ge=1)
    labs_only:bool=False

def describe(c,e):
    day=c.settings.days[e['day']]
    periods=c.settings.periods()
    room=next((r.name for r in c.rooms if r.id==e['room_id']),'—')
    return f"{day} {periods[e['slot']][0]}–{periods[e['slot']+e['duration']-1][1]} · Room {room}"

def label(c,e):
    g=next(g for g in c.groups if g.id==e['group_id'])
    name=next((b.name for b in c.batches if b.id==e.get('batch_id')),g.division)
    subject=next(x.name for x in c.subjects if x.id==e['subject_id'])
    teacher=next(t.name for t in c.teachers if t.id==e['teacher_id'])
    return f"Sem {g.semester} {name} · {subject} ({e['kind']}) · {teacher}"

def audit(r,c):
    a=analyze(r)
    late=lab_allowance_sessions(c,r['result']['entries'])
    return dict(conflicts=a['hard_conflicts'],gaps=a['internal_gaps'],late=len(late),
        rooms=a['classroom_optimization']['classroom_changes'],
        exceptions=[f"{label(c,e)} · {describe(c,e)} · faculty {e['arrival']}–{e['departure']}" for e in late])

@router.post('/preview')
def preview(payload:Request):
    q=payload.question.lower()
    try:ids=chat_queries.resolve(q,payload.generation_id)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    if len(ids)!=1:raise HTTPException(422,'Specify one version for a draft preview.')
    r=storage.get_generation(ids[0])
    if not r or r['result']['status']!='feasible':raise HTTPException(422,'Choose a saved feasible timetable.')
    c=Configuration(**r['config'])
    protected=set()
    for year,code in [(2,'second year|second-year|se'),(3,'third year|third-year|te')]:
        if re.search(r'\b('+code+r')\b',q) and re.search(r'preserve|protect|unchanged|lock|keep|do not|don.t|without',q):
            if not re.search(r'\b('+code+r') (?:theory|lectures?|lec)\b',q):
                protected.add(year)
    constraints=re.sub(r'\b(?:second.year|se) (?:lectures?|lec|theory)\b','',q)
    labs_only=payload.labs_only or bool(re.search('labs? only|only (?:move |change )?labs?|(?:all|third.year|te) (?:lectures?|theory)|(?:keep|preserve|protect|lock) (?:the )?lectures?|lectures? (?:fixed|unchanged)',constraints))
    focus={t.id for t in c.teachers if t.short_code and re.search(r'\b'+re.escape(t.short_code.lower())+r'\b',q)}
    scope='Fixed sessions include all second-year lectures, tutorials, projects and final-year sessions.'
    scope+=' All lectures stay fixed.' if labs_only or 3 in protected else ' Third-year lectures may move if necessary.'
    if protected:scope+=' Fully protected years — '+', '.join(map(str,sorted(protected)))+'.'
    if focus:scope+=' Target faculty — '+', '.join(t.name for t in c.teachers if t.id in focus)+'.'
    before=audit(r,c)
    output=dict(source=r['id'],name=r['name'],term=r['academic_term'],scope=scope,before=before)
    if not search.acquire(False):raise HTTPException(409,'Another proposal is being checked.')
    try:
        result=verified_candidate(r) if not (labs_only or protected or focus) else None
        note='Rechecked a saved solver proposal for this exact schedule. A wider search might improve it further.'
        if not result:result,note=repair(r,protected,focus,allow_te=False)
        if not result and not labs_only and 3 not in protected and before['late']:
            result,note=repair(r,protected,focus,allow_te=True,seconds=25)
    finally:search.release()
    if result is None:return dict(**output,note=note)
    after=audit({**r,'result':result},c)
    if after['conflicts'] or after['gaps'] or after['late']>=before['late']:
        return dict(**output,note='No proposal passed the final audit with fewer exceptions.')
    changes=[]
    for old,new in zip(r['result']['entries'],result['entries'],strict=True):
        if old==new:continue
        changes.append(dict(session=label(c,old),before=describe(c,old),after=describe(c,new)))
    result['solutions']=[f'Copilot draft based on #{r["id"]}. {len(changes)} changes.']+result['solutions'][1:]
    token=secrets.token_urlsafe(24)
    with mutex:
        pending[token]=(monotonic()+1800,r,result)
        if len(pending)>16:pending.popitem(last=False)
    return dict(**output,note=note,after=after,changes=changes,token=token)

@router.post('/{token}/approve')
def approve(token:str):
    with mutex:
        item=pending.pop(token,None)
    if not item or item[0]<monotonic():raise HTTPException(409,'Already saved or expired. Generate a fresh preview.')
    _,r,result=item
    audit_result=analyze({**r,'result':result})
    if audit_result['hard_conflicts'] or audit_result['internal_gaps']:raise HTTPException(409,'The audit blocked saving.')
    with storage.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT * FROM generations WHERE id=?',(r['id'],)).fetchone()
        if (not row or row['academic_term']!=r['academic_term'] or row['name']!=r['name'] or
            storage._workflow(db,r['id'])!=r['workflow'] or json.loads(row['result'])!=r['result']):
            raise HTTPException(409,'The source changed. Please preview again.')
        data=json.loads(row['config'])
        data.setdefault('settings',{}).setdefault('spread_lectures',False)
        if Configuration(**data).model_dump()!=r['config']:raise HTTPException(409,'The source configuration changed.')
        cur=db.execute('INSERT INTO generations(name,config_revision,config,result,academic_term) VALUES(?,?,?,?,?)',
            (f"Copilot draft · #{r['id']} · {r['name'][:48]}",row['config_revision'],row['config'],json.dumps(result),row['academic_term']))
        return dict(id=cur.lastrowid,term=row['academic_term'])
