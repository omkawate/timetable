"""Resolve conversational references before querying a fresh timetable snapshot."""
import re

VERSION=r'(?:\b(?:version|ver|v|timetable|group)\s*(?:no\.?\s*)?#?\s*|#)\d{1,9}\b'
DAY=r'\b(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b'
TIME=r'(?:[01]?\d|2[0-3])(?:[:.][0-5]\d)?(?:\s*[ap]\.?m\.?)?'
SPAN=rf'(?<![\w:.])({TIME})\s*(?:to|until|till|[-–—])\s*({TIME})(?!\w)'
WHEN=rf'(?:\b(?:from|at|between|by)\s+)?(?:{SPAN}|(?<!\w){TIME}(?!\w))'
FILLER=r'\b(?:same|also|too|again|repeat|this|that|it|one|ones|as|above|please|pls|tell|me|show|check|use|now|for|on|in|of|do|can|you|and|but|how|what|about|only|just|instead|then|the|with|give|there|too|time|day|slot|period|previous|next|latest|version|at|from|try|like|details|result|please|which|is|are|who|else)\b'

def clean(text):
    plain=re.sub(VERSION,' ',text.lower()).strip(' ?!.,')
    plain=re.sub(r'^use\s*[.,:]+\s*|\s+(?:in|for|on)$','',plain)
    return ' '.join(plain.split())

def followup(question,history,teachers):
    codes=[re.escape(t['short_code'].lower()) for t in teachers if t.get('short_code')]
    faculty=r'\b(?:'+'|'.join(codes)+r')\b' if codes else r'(?!)'
    def merge(old,raw):
        q=clean(raw)
        if not old or re.search(r'\b(?:compare|versus|all versions|vs)\b',old):
            return q
        prior=re.search(faculty,old)
        if prior and re.search(r'\b(he|she|his|her|their|they|him|them|that teacher)\b',q) and not re.search(faculty,q):
            if re.search(r'workload|hours|load',q):return 'teaching workload '+prior[0]
            if re.search(r'schedule|classes|lectures|labs',q):return 'show schedule '+prior[0]+' '+q
            if re.search(r'absent|leave|substitute|cover',q):q+=' '+prior[0]
            if re.search(r'free|available',q):q+=' '+prior[0]
        if re.search(r'\b(free|available|vacant|empty|unoccupied)\b',old):
            if re.fullmatch(r'(?:how many(?: of them| teachers| faculty| are free)?|count(?: them)?|who else)',q):
                return old
            if re.fullmatch(r'(?:and |show |what about |only )?(?:the )?(?:free )?(?:classrooms?|rooms?|labs?|faculty|teachers?)(?: only)?',q):
                target='labs' if 'lab' in q else 'rooms' if 'room' in q else 'faculty'
                return re.sub(r' only (labs|rooms|faculty)$','',old)+' only '+target
        if re.fullmatch(r'(?:why|explain|explain that|explain it|explain this|why so|can you explain)',q):
            return old
        # Recognize slot changes before interpreting a short message as a new topic.
        day=re.search(DAY,q)
        staff=re.search(faculty,q)
        timing=re.search(WHEN,q)
        remainder=q
        for pattern in (DAY,faculty,WHEN,FILLER):
            remainder=re.sub(pattern,' ',remainder)
        if remainder.strip(' ?!.,'):
            if re.search(r'\b(free|available|vacant|empty|unoccupied)\b',old):
                if re.search(r'\b(free|available|vacant|empty|unoccupied)\b',q):
                    if not day and re.search(DAY,old):q+=' '+re.search(DAY,old)[0]
                    if not timing and re.search(WHEN,old):q+=' '+re.search(WHEN,old)[0]
            return q
        if not (day or timing or staff or re.search(VERSION,raw,re.I) or re.search(r'\b(same|repeat|again|latest)\b',q)):
            return q
        if day:old=re.sub(DAY,' ',old)+' '+day[0]
        if staff:old=re.sub(faculty,' ',old)+' '+staff[0]
        if timing:
            value=re.sub(r'^(?:at|from|by|between)\s+','',timing[0])
            old=re.sub(WHEN,' ',old)+' at '+value
        return ' '.join(old.split())
    old=''
    for turn in history:
        if turn.role=='user':
            old=merge(old,turn.content)
    result=merge(old,question)
    if result==clean(question) and not re.search(VERSION,question,re.I):return question
    return result or question
