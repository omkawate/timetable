"""Read-only lab rotation within the existing student timetable."""
from time import monotonic
from collections import defaultdict
from ortools.sat.python import cp_model
from .resources import eligible_rooms,lab_allowance_sessions
from .analytics import analyze

def suggest(record,c,selected,force=False):
    entries=record['result']['entries']
    cal=c.settings
    periods=cal.periods()
    offers={o.id:o for o in c.offerings}
    teachers={t.id:t for t in c.teachers}
    grades={g.id:g.semester for g in c.groups}
    batches={b.id:b.name for b in c.batches}
    rooms={r.id:r.name for r in c.rooms}
    subjects={s.id:s.name for s in c.subjects}
    labs={i:e for i,e in enumerate(entries) if e['kind']=='lab' and e['teacher_id'] in teachers}
    late={i for i,e in labs.items() if lab_allowance_sessions(c,[e])}
    targets={i for i,e in labs.items() if not selected or e['teacher_id'] in selected}
    if not targets: return 'No matching labs in this version.'
    if not targets & late and not force:return 'No matching lab falls outside faculty hours.'
    groups={labs[i]["group_id"] for i in targets}
    model=cp_model.CpModel()
    room_busy=set()
    room_usage=defaultdict(list)
    assignments={}
    busy=set()
    for i,e in enumerate(entries):
        if i not in labs:
            for p in range(e['slot'],e['slot']+e['duration']):
                room_busy.add((e['room_id'],e['day'],p))
                busy.add((e['teacher_id'],e['day'],p))
    occupancy=defaultdict(list)
    destinations=defaultdict(list)
    options={}
    for i,e in labs.items():
        t=teachers[e['teacher_id']]
        valid={r.id for r in eligible_rooms(c,offers[e['offering_id']],'lab')}
        for j,d in labs.items():
            if i!=j:
                if any(e[k]!=d[k] for k in ('group_id','batch_id','duration')):continue
                if selected and e['group_id'] not in groups:continue
                if periods[d['slot']][0]<t.arrival or periods[d['slot']+d['duration']-1][1]>t.departure:continue
                if (e['day'],e['slot'])==(d['day'],d['slot']):continue
            keys=[(t.id,d['day'],p) for p in range(d['slot'],d['slot']+d['duration'])]
            if busy.intersection(keys):continue
            x=model.NewBoolVar(f'{i}_{j}')
            choices=[]
            for room in sorted(valid | {e['room_id']} if i==j else valid,key=str):
                if selected and e['group_id'] not in groups and room!=e['room_id']:continue
                cells=[(room,d['day'],p) for _,_,p in keys]
                if room_busy.intersection(cells):continue
                y=model.NewBoolVar(f'room_{i}_{j}_{room}')
                assignments[i,j,room]=y
                choices.append(y)
                for key in cells:room_usage[key].append(y)
            model.Add(sum(choices)==x)
            options[i,j]=x
            destinations[j].append(x)
            for key in keys:occupancy[key].append(x)
        model.AddExactlyOne([v for (a,b),v in options.items() if a==i])
    for j in labs:model.AddExactlyOne(destinations[j])
    for row in room_usage.values():model.AddAtMostOne(row)
    for row in occupancy.values():model.AddAtMostOne(row)
    goal=targets & late or targets
    moved=[v for (i,j),v in options.items() if i!=j]
    gain=[v for (i,j),v in options.items() if i!=j and i in goal]
    model.Add(sum(gain)>=1)
    factor=len(labs)+1
    changes=[v for (i,j,r),v in assignments.items() if r!=labs[i]['room_id']]
    model.Maximize(factor**2*sum(gain)-factor*sum(moved)-sum(changes))
    solver=cp_model.CpSolver()
    deadline=monotonic()+2.5
    solver.parameters.num_search_workers=1
    for _ in range(6):
        remaining=deadline-monotonic()
        if remaining<=0:break
        solver.parameters.max_time_in_seconds=min(remaining,1.2)
        if solver.Solve(model) not in (cp_model.FEASIBLE,cp_model.OPTIMAL):break
        swaps=[(i,j,r) for (i,j,r),v in assignments.items() if (i!=j or r!=labs[i]['room_id']) and solver.Value(v)]
        trial=list(entries)
        lines=[]
        for i,j,room in swaps:
            e,d=labs[i],dict(labs[j],room_id=room)
            trial[i]={**e,**{k:d[k] for k in ('day','slot','room_id')}}
            def where(x):
                return f"{cal.days[x['day']]} {periods[x['slot']][0]} Room {rooms.get(x['room_id'],'—')}"
            lines.append(f"• Sem {grades[e['group_id']]} {batches.get(e.get('batch_id'),e['group_id'])} · {subjects[e['subject_id']]} · {teachers[e['teacher_id']].name} · {where(e)} → {where(d)}")
        check=analyze({**record,'result':{**record['result'],'entries':trial}})
        if not check['hard_conflicts'] and not check['internal_gaps']:
            remaining=len(lab_allowance_sessions(c,trial))
            return '\n'.join([f"Audited proposal only. Labs outside hours across this version — {len(late)} before, {remaining} after. Apply these moves together."]+lines)
        rotated=[options[i,j] for i,j,_ in swaps if i!=j]
        model.Add(sum(rotated)<len(rotated))
    return 'No audited solution found within the search budget using existing batch lab slots. Wider changes may be necessary.'
