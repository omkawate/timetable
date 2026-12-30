"""Offline lab repair with optional same-day third-year lecture moves."""
from collections import defaultdict
from types import SimpleNamespace
from ortools.sat.python import cp_model
from .domain import Configuration
from .resources import (affected_units, eligible_rooms, lab_allowance_sessions,
                        year_available, teacher_available)
from .college import allowed
from .resources import booking_key, lecture_allowed
from math import ceil
from .editing import edit_result



def repair(record, protected=(), focus=(), seconds=6, allow_te=True, only_group='', locks=(), reduce_wait=False):
    c=Configuration(**record['config'])
    s=c.settings
    periods=s.periods()
    days=range(len(s.days))
    teachers={t.id:t for t in c.teachers}
    offers={o.id:o for o in c.offerings}
    groups={g.id:g for g in c.groups}
    units={o.id:affected_units(c,o) for o in c.offerings}
    entries=record['result']['entries']
    before=lab_allowance_sessions(c,entries)
    if not before:return None,'All labs already fit regular faculty hours.'
    model=cp_model.CpModel()
    fixed=set()
    occupied=defaultdict(list)
    edges=set()
    choices={}
    movable={}
    lectures={}
    spread=defaultdict(list)
    late=[]
    targeted=[]
    moves=[]
    active=set()
    def keys(e,d,p):
        yield ('teacher',e['teacher_id'],d,p)
        for u in units[e['offering_id']]:
            yield ('student',u,d,p)
    for i,e in enumerate(entries):
        g=groups[e['group_id']]
        if (i not in locks and (not only_group or g.id==only_group) and allow_te and e['teacher_id'] in teachers and e['kind']=='lecture' and g.semester in (5,6)
                and 3 not in protected and e['duration']==1 and not e.get('batch_id')
                and booking_key(c,offers[e['offering_id']],'lecture')[0]=='single'):
            lectures[i]=e
            active.update(units[e['offering_id']])
            continue
        if (i not in locks and (not only_group or g.id==only_group) and e['kind']=='lab' and e['teacher_id'] in teachers and
                (g.semester+1)//2 not in protected and g.semester<7):
            movable[i]=e
            active.update(units[e['offering_id']])
            continue
        d=e['day']
        for p in range(e['slot'],e['slot']+e['duration']):
            fixed.update(keys(e,d,p))
            fixed.add(('room',e['room_id'],d,p))
        if e['kind']=='tutorial':
            for u in units[e['offering_id']]:
                edges.add((u,d,e['slot'],e['slot']+e['duration']-1))
    for i,e in lectures.items():
        t=teachers[e['teacher_id']]
        o=offers[e['offering_id']]
        valid={r.id for r in eligible_rooms(c,o,'lecture')}
        assigned=[]
        for d in days:
            for p in s.available(d):
                if d!=e["day"]:continue
                original=(d,p)==(e['day'],e['slot'])
                if periods[p][1]>'16:45' and not original:continue
                if not teacher_available(c,t,'lecture',*periods[p]) or not lecture_allowed(t,'lecture',*periods[p]):continue
                cells=list(keys(e,d,p))
                if fixed.intersection(cells):continue
                x=model.NewBoolVar('')
                model.AddHint(x,int(original))
                assigned.append(x)
                available=tuple(sorted(r for r in valid if ('room',r,d,p) not in fixed))
                if not available:model.Add(x==0)
                occupied['pool',tuple(sorted(valid)),d,p].append(x)
                choices[i,d,p]=x,available
                for key in cells:occupied[key].append(x)
                spread[o.id,d].append(x)
                if not original:moves.append(x)
        model.AddExactlyOne(assigned)
    if s.spread_lectures:
        for (oid,d),row in spread.items():
            model.Add(sum(row)<=ceil(offers[oid].lectures/len(days)))
    for i,e in movable.items():
        t=teachers[e['teacher_id']]
        o=offers[e['offering_id']]
        g=groups[e['group_id']]
        rooms=eligible_rooms(c,o,'lab')
        duration=e['duration']
        assigned=[]
        for d in days:
            for p,(start,_) in enumerate(periods):
                if not s.fits(d,p,duration):continue
                end=periods[p+duration-1][1]
                original=(d,p)==(e['day'],e['slot'])
                outside=start<t.arrival or end>t.departure
                if not original and (outside or not allowed(s,g,o,'lab',d,start,end) or
                    not year_available(s,g,start,end,'lab') or not teacher_available(c,t,'lab',start,end)):continue
                span=range(p,p+duration)
                block=[key for j in span for key in keys(e,d,j)]
                if fixed.intersection(block):continue
                x=model.NewBoolVar('')
                assigned.append(x)
                model.AddHint(x,int(original))
                if outside:
                    late.append(x)
                    if not focus or t.id in focus:targeted.append(x)
                if not original:moves.append(x)
                for key in block:occupied[key].append(x)
                pool=tuple(sorted(room.id for room in rooms))
                valid=[room for room in pool if not any(('room',room,d,j) in fixed for j in span)]
                if not valid:model.Add(x==0)
                for j in span: occupied['pool',pool,d,j].append(x)
                choices[i,d,p]=x,valid
        model.AddExactlyOne(assigned)
    for key,row in occupied.items():
        if key[0]=='pool':
            _,pool,d,j=key
            model.Add(sum(row)+sum(sum(occupied.get(('room',r,d,j),())) for r in pool)<=sum(('room',r,d,j) not in fixed for r in pool))
        else:model.AddAtMostOne(row)
    def used(key):
        if key in fixed:return 1
        return sum(occupied.get(key,()))
    for u in active:
        for d in days:
            slots=s.available(d)
            if not slots:continue
            filled=[]
            for p in slots:
                x=model.NewBoolVar('')
                model.Add(x==used(('student',u,d,p)))
                filled.append(x)
            model.AddAutomaton(filled,0,[1,2],[(0,0,0),(0,1,1),(1,1,1),(1,0,2),(2,0,2)])
            for a,p in enumerate(slots):
                if periods[p][0]<'10:00':
                    for b,q in enumerate(slots):
                        if periods[q][1]>'17:00':model.Add(filled[a]+filled[b]<=1)
            for unit,day,first,last in edges:
                if unit==u and day==d:
                    for a,p in enumerate(slots):
                        for b,q in enumerate(slots):
                            if p<first and q>last:model.Add(filled[a]+filled[b]<=1)
    for t in c.teachers:
        for d in days:
            daily=[used(('teacher',t.id,d,p)) for p in range(len(periods))]
            if s.enforce_faculty_caps:model.Add(sum(daily)<=t.max_daily_slots)
            if t.short_code in ('KAJ','KJ'):
                for a,(start,_) in enumerate(periods):
                    for b,(_,end) in enumerate(periods):
                        if start<'10:00' and end>'15:45':model.Add(daily[a]+daily[b]<=1)
    baseline=sum(1 for i,e in movable.items() if (not focus or e['teacher_id'] in focus) and lab_allowance_sessions(c,[e]))
    if not baseline:return None,'No eligible timing exceptions remain in the selected scope.'
    model.Add(sum(targeted)<baseline)
    factor=len(movable)+len(lectures)+1
    objective=sum(late)*factor+sum(moves)
    if reduce_wait:
        gaps=[]
        for t in c.teachers:
            for d in days:
                busy=[used(('teacher',t.id,d,p)) for p in range(len(periods))]
                for p in range(1,len(busy)-1):
                    before=model.NewBoolVar('')
                    after=model.NewBoolVar('')
                    model.AddMaxEquality(before,busy[:p])
                    model.AddMaxEquality(after,busy[p+1:])
                    gap=model.NewBoolVar('')
                    model.Add(gap>=before+after-1-busy[p])
                    gaps.append(gap)
        objective=sum(late)*factor*(len(gaps)+1)+sum(gaps)*factor+sum(moves)
    model.Minimize(objective)
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=seconds
    solver.parameters.num_search_workers=4
    status=solver.Solve(model)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        return None,'No improvement found with these protected sessions. A wider search may be needed.'
    solver.parameters.num_search_workers=2
    allocation=cp_model.CpModel()
    room_use=defaultdict(list)
    assignment={}
    for (i,d,p),(x,valid) in choices.items():
        if not solver.Value(x):continue
        variables=[]
        for r in valid:
            if any(('room',r,d,j) in fixed for j in range(p,p+entries[i]['duration'])):continue
            y=allocation.NewBoolVar('')
            variables.append(y)
            assignment[i,d,p,r]=y
            for j in range(p,p+entries[i]['duration']):room_use[r,d,j].append(y)
        allocation.AddExactlyOne(variables)
    for row in room_use.values():allocation.AddAtMostOne(row)
    if record['result'].get('summary',{}).get('classroom_optimization',{}).get('minimum_run_enforced'):
        # A room change must follow a full run of adjacent lectures in the same room.
        runs=defaultdict(dict)
        for (i,d,p,r),y in assignment.items():
            if i in lectures:runs[entries[i]['group_id'],d,p][r]=y
        for (group,d,p),options in runs.items():
            if not p or periods[p-1][1]!=periods[p][0]:continue
            prev=runs.get((group,d,p-1),{})
            for r,x in prev.items():
                switch=x-options.get(r,0)
                for back in range(2,s.classroom_run_length+1):
                    k=p-back
                    if k<0 or periods[k][1]!=periods[k+1][0]:
                        allocation.Add(switch<=0)
                        break
                    allocation.Add(switch<=runs.get((group,d,k),{}).get(r,0))
    allocation.Minimize(sum(y for (i,d,p,r),y in assignment.items() if entries[i]['room_id']!=r))
    solver.parameters.max_time_in_seconds=2
    if solver.Solve(allocation) not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        return None,'No compatible room assignment for the proposed times.'
    changes=[SimpleNamespace(entry_index=i,day=d,slot=p,room_id=r) for (i,d,p,r),v in assignment.items()
             if solver.Value(v) and (d,p,r)!=(entries[i]['day'],entries[i]['slot'],entries[i]['room_id'])]
    result,issues=edit_result(record,changes)
    if issues:return None,'Audit rejected the proposed changes. '+' '.join(issues[:3])
    return result,'Optimal timing count and number of time changes within this search scope.' if status==cp_model.OPTIMAL else 'Time-limited search. Further improvements may be possible.'

def snapshot_key(record):
    import hashlib,json
    settings=dict(record['config']['settings'])
    for key in ('fast_search','generation_defaults','early_lab_faculty','strict_lab_hours'):
        if not settings.get(key):settings.pop(key,None)
    payload=[dict(record['config'],settings=settings),record['result']['entries']]
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()


def verified_candidate(record):
    """Reuse audited edits only when all source placements and settings match."""
    import json
    from pathlib import Path
    path=Path(__file__).with_name('copilot_candidates.json')
    if not path.exists():return None
    candidate=json.loads(path.read_text(encoding='utf8')).get(snapshot_key(record))
    if not candidate:return None
    changes=[]
    entries=record['result']['entries']
    groups={g['id']:g['semester'] for g in record['config']['groups']}
    for i,d,p,r in candidate:
        old=entries[i]
        sem=groups[old['group_id']]
        if not ((old['kind']=='lab' and sem<7) or (old['kind']=='lecture' and sem in (5,6) and d==old['day'])):
            return None
        changes.append(SimpleNamespace(entry_index=i,day=d,slot=p,room_id=r))
    result,issues=edit_result(record,changes)
    return None if issues else result
