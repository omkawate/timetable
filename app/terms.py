"""Academic term workspaces with shared campus resources."""
import json
from . import storage
from .domain import Configuration

SHARED = ('teachers', 'rooms', 'departments', 'groups', 'batches')

def initialize():
    with storage.connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS academic_terms (
          name TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS active_term (
          id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL);
        INSERT OR IGNORE INTO active_term VALUES(1,'2026–2027 · Odd');
        """)
        row=db.execute('SELECT body FROM configuration WHERE id=1').fetchone()
        if row:
            db.execute('INSERT OR IGNORE INTO academic_terms VALUES(?,?)',
                       (db.execute('SELECT name FROM active_term WHERE id=1').fetchone()[0],row['body']))

def listing():
    initialize()
    with storage.connect() as db:
        return dict(active=db.execute('SELECT name FROM active_term').fetchone()[0],
                    names=[r[0] for r in db.execute('SELECT name FROM academic_terms ORDER BY name')])

def switch(year, season, revision):
    if int(year[5:]) != int(year[:4]) + 1:
        raise ValueError('Academic year must contain consecutive years, for example 2026–2027.')
    initialize()
    name=year+' · '+season
    with storage.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT body,revision FROM configuration WHERE id=1').fetchone()
        if row['revision']!=revision:raise storage.RevisionConflict('Reload before switching academic term.')
        current=json.loads(row['body'])
        active=db.execute('SELECT name FROM active_term').fetchone()[0]
        db.execute('INSERT OR REPLACE INTO academic_terms VALUES(?,?)',(active,json.dumps(current)))
        saved=db.execute('SELECT body FROM academic_terms WHERE name=?',(name,)).fetchone()
        if saved:
            target=json.loads(saved[0])
        else:
            target=json.loads(json.dumps(current))
            for key in ('generation_defaults','early_lab_faculty','strict_lab_hours','practical_classroom_codes'):
                target['settings'].pop(key,None)
            target['subjects']=[];target['offerings']=[];target['elective_sets']=[]
            target['settings']['combined_electives']=[]
            target['settings']['combined_elective_students']={}
            for g in target['groups']:
                g['semester']=((g['semester']+1)//2)*2-(1 if season=='Odd' else 0)
        target=shared_copy(target,current,season)
        # Stable division and batch identities are retained across terms.
        target=Configuration(**target).model_dump()
        db.execute('INSERT OR REPLACE INTO academic_terms VALUES(?,?)',(name,json.dumps(target)))
        db.execute('UPDATE active_term SET name=? WHERE id=1',(name,))
        db.execute('UPDATE configuration SET body=?,revision=revision+1 WHERE id=1',(json.dumps(target),))
    return listing()


def shared_copy(target, current, season):
    target=json.loads(json.dumps(target))
    for key in SHARED:
        target[key]=json.loads(json.dumps(current[key]))
    for group in target['groups']:
        group['semester']=((group['semester']+1)//2)*2-(1 if season=='Odd' else 0)
    return target


def sync_shared(db, current):
    """Update shared identities atomically; reject changes breaking another term."""
    active=db.execute('SELECT name FROM active_term WHERE id=1').fetchone()[0]
    for row in db.execute('SELECT name,body FROM academic_terms').fetchall():
        if row['name']==active:
            continue
        target=shared_copy(json.loads(row['body']),current,row['name'].split(' · ')[-1])
        try:
            target=Configuration(**target).model_dump()
        except ValueError as exc:
            raise storage.RevisionConflict('Shared resource change would invalidate '+row['name']+'. Update its assignments first.') from exc
        db.execute('UPDATE academic_terms SET body=? WHERE name=?',(json.dumps(target),row['name']))


def manage(name, year, season, revision, delete=False):
    """Rename/reclassify or remove an inactive term atomically."""
    if int(year[5:])!=int(year[:4])+1:raise ValueError('Use consecutive academic years.')
    target=year+' · '+season
    initialize()
    with storage.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        current=db.execute('SELECT body,revision FROM configuration WHERE id=1').fetchone()
        if current['revision']!=revision:raise storage.RevisionConflict('Reload before changing terms.')
        active=db.execute('SELECT name FROM active_term WHERE id=1').fetchone()[0]
        row=db.execute('SELECT body FROM academic_terms WHERE name=?',(name,)).fetchone()
        if not row:raise ValueError('Saved term not found.')
        if delete:
            if name==active:raise ValueError('Open another term before deleting this term.')
            # Retain immutable saved timetables; require explicit cleanup first.
            if db.execute('SELECT 1 FROM generations WHERE academic_term=? LIMIT 1',(name,)).fetchone():
                raise ValueError('Delete this term’s saved timetables first, then switch to another term to delete it.')
            db.execute('DELETE FROM academic_terms WHERE name=?',(name,))
        else:
            if target!=name and db.execute('SELECT 1 FROM academic_terms WHERE name=?',(target,)).fetchone():
                raise ValueError('That term already exists. Choose another year or semester.')
            data=json.loads(current['body'] if name==active else row['body'])
            if season!=name.split(' · ')[-1]:
                from .combined import blocks
                from .main import combined_enrollment
                previous=Configuration(**data)
                previous.settings.combined_elective_students=combined_enrollment(previous)
                data['settings']['combined_electives']=[b.model_dump() for b in blocks(previous)]
                data['settings']['combined_elective_students']={}
                for key in ('groups','subjects','elective_sets'):
                    for item in data[key]:item['semester']=((item['semester']+1)//2)*2-(1 if season=='Odd' else 0)
            data=Configuration(**data).model_dump()
            db.execute('UPDATE academic_terms SET name=?,body=? WHERE name=?',(target,json.dumps(data),name))
            db.execute('UPDATE generations SET academic_term=? WHERE academic_term=?',(target,name))
            if name==active:
                db.execute('UPDATE active_term SET name=? WHERE id=1',(target,))
                db.execute('UPDATE configuration SET body=? WHERE id=1',(json.dumps(data),))
        db.execute('UPDATE configuration SET revision=revision+1 WHERE id=1')
    return listing()
