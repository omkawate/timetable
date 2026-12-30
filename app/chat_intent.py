"""Small offline nearest-centroid classifier trained on synthetic questions."""
import re
import math
from collections import Counter
from functools import lru_cache

EXAMPLES={
 'late':['which labs are out of faculty timing','practicals outside working hours','show late labs','late lab class','which practicals are running late','labs exceeding staff shift','lab after departure','labs before arrival','practicals past duty time','lab timing exceptions','labs beyond faculty hours','labs not within assigned timings'],
 'free':['which faculty are free','available teachers','who is free on Monday','vacant rooms','empty classrooms','free labs','which professors are available','unoccupied laboratories','faculty availability at time'],
 'load':['faculty workload','highest teaching load','overloaded teachers','who has excessive workload','weekly teaching hours','how many hours does professor teach','faculty load breakdown','busiest professor','faculty with the most hours'],
 'move':['suggest changes to eliminate late labs','can we shift lab','move practical without disturbing other divisions','reschedule labs','fix late labs','optimize lab timings','suggest better slots for labs','reduce overtime in labs'],
 'other':['check conflicts','any clashes','show timetable','show labs','which labs','who teaches on Monday','classroom changes','faculty schedule','which batch','room change','explain conflicts','show faculty timing','hello','show lectures']
}
from pathlib import Path

for line in (Path(__file__).with_name('chat_training.txt').read_text(encoding='utf-8')+'\n'+Path(__file__).with_name('faculty_questions.txt').read_text(encoding='utf-8')).splitlines():
    if line.startswith('['):
        label=line.strip('[]')
    elif line.strip():
        EXAMPLES.setdefault(label,[]).append(line.strip())

def features(q):
    words=re.findall('[a-z]+',q.lower().replace('laboratory','lab').replace('practical','lab'))
    return Counter([w.rstrip('s') for w in words if w not in ('the','on','of','is','are','a','in','for','at')]+
                   [w[i:i+4] for w in words for i in range(len(w)-3)])
def unit(v):
    length=math.sqrt(sum(n*n for n in v.values())) or 1
    return {w:n/length for w,n in v.items()}
@lru_cache(maxsize=1)
def train():
    import json
    weights=Path(__file__).with_name("intent_weights.json")
    if weights.is_file():
        return json.loads(weights.read_text(encoding="utf8"))
    model={}
    for label,examples in EXAMPLES.items():
        v=Counter()
        for example in examples:
            v.update(unit(features(example)))
        model[label]=(unit(v),[unit(features(ex)) for ex in examples])
    return model
@lru_cache(maxsize=128)
def predict(q):
    x=unit(features(q))
    def cosine(v):
        return sum(n*v.get(w,0) for w,n in x.items())
    score,label=max((.35*cosine(center)+.65*max(map(cosine,examples)),label)
                    for label,(center,examples) in train().items())
    return label if score>=.32 else 'other'
