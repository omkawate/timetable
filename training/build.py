"""Build synthetic scheduling queries. No student records, names or live schedules."""
import json,itertools,random
from pathlib import Path
root=Path(__file__).resolve().parent
rng=random.Random(36)
templates={
'late': ['Which labs end after departure','Which practicals start before arrival','Who stays late for lab duty','List labs outside staff timing','Count labs beyond working hours','Audit practical overtime','Identify labs exceeding faculty hours','Which lab bookings fall outside the assigned shift','Are there lab timing exceptions','Check practicals against duty hours'],
'free':['Which professors are available','Who has a free period','Show vacant classrooms','List unoccupied laboratories','Which staff are not teaching','Find free rooms and faculty','Who can take a substitute lecture','Which labs are empty','Find unused teaching rooms','List available faculty'],
'load':['Calculate teaching hours for','Break down the teaching load of','How many hours per week does this professor teach —','Show the workload by lecture and lab for','Count teaching periods assigned to','Explain the total weekly hours of','Which subjects contribute to the workload of','Show practical and theory hours for','Compute scheduled teaching time for','List weekly workload totals for'],
'move':['Can we reschedule late labs','Move practicals closer to lunch','Suggest a lab swap to reduce overtime','Find alternative slots for practicals','Shift late labs inside faculty hours','How can I move labs without clashes','Repair practical timing exceptions','Reduce lab overtime without moving lectures','Reschedule lab bookings while keeping projects fixed','Suggest changes to lab allocations'],
'arrival':['What if {f} arrives at {t}','Preview arrival at {t} for {f}','Which classes are affected if {f} starts at {t}','Test a change in arrival to {t} for {f}','Check the impact if {f} reports at {t}','What if {f} comes at {t}','Would an arrival at {t} work for {f}','Evaluate a new start time of {t} for {f}','If {f} arrives at {t} which labs need rescheduling','What happens when {f} begins duty at {t}'],
'schedule':['Show the schedule for','List the assigned classes of','Which batches are taught by','Show the lecture timetable for','Find all lab bookings of','Show teaching rooms used by','Who teaches alongside','List classes in time order for','Display the faculty timetable of','Show the first and last sessions of'],
'compare':['Compare the quality of','Which timetable has fewer clashes between','Compare practical timings in','List differences between','Which has fewer gaps between','Contrast room changes in','Which version is better between','Compare teaching schedules in','Compare student waiting times in','Compare project allocations in'],
'other':['Check for faculty clashes','Are there conflicting rooms','Which students have overlapping classes','Audit the timetable for collisions','Look for lab double bookings','Are professors booked twice','Check classroom overlaps','Find any simultaneous teacher bookings','List resource conflicts','Check for timetable clashes']}
codes='RVB GMA PMN JRG RJ NYM KPR AAD HAK JSP KAJ VGK ADM SUK DPK SK'.split()
days='Monday Tuesday Wednesday Thursday Friday'.split()
times=['09:00','09:45','10:00','11:00','12:00','13:45','14:45','15:45','16:45']
system='Choose a read-only timetable query. Return JSON with task, faculty, day, time. Tasks: free, late, load, arrival, schedule, clashes, cover, clarify. Use clarify for changes and comparisons. Leave unspecified filters empty.'
out=[]
for label,forms in templates.items():
    examples={}
    for i,form in enumerate(forms):
        for j in range(13 if i<5 else 12):
            f=codes[(i+j)%len(codes)]
            d=days[(i+j)%5]
            t=times[(j//5+i)%len(times)]
            task={'move':'clarify','compare':'clarify','other':'clashes'}.get(label,label)
            if label=='arrival':q=form.format(f=f,t=t);d=''
            elif label=='free':q=f'{form} on {d} at {t}';f=''
            elif label in ('load','schedule'):q=f'{form} {f}';d=t=''
            elif label=='compare':q=f'{form} v{12+j} and v{26+i}';d=t=f=''
            else:
                scope=['on '+x for x in days]+['in version '+str(n) for n in range(29,37)]
                q=form+' '+scope[j];d=days[j] if j<5 and label!='move' else '';f=t=''
            q+='?'
            answer=dict(task=task,faculty=f,day=d,time=t)
            assert q not in examples
            examples[q]=answer
    for q,a in examples.items():
        out.append(dict(label=label,messages=[dict(role='system',content=system),dict(role='user',content=q),dict(role='assistant',content=json.dumps(a))]))
assert len({x['messages'][1]['content'] for x in out})==1000
rng.shuffle(out)
(root/'questions.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in out),encoding='utf8')
(root.parent/'app'/'faculty_questions.txt').write_text(''.join('['+k+']\n'+''.join(x['messages'][1]['content']+'\n' for x in out if x['label']==k) for k in templates),encoding='utf8')
