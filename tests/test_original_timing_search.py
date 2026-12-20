import json,sqlite3
from pathlib import Path
from app.domain import Configuration
from app.resources import effective_limits
from app.analytics import analyze
from app.hints import reference_entries

ROOT=Path(__file__).resolve().parents[1]

def test_original_academic_data_and_availability_restored():
    def read(path):
        with sqlite3.connect(path) as db:return json.loads(db.execute('select body from configuration').fetchone()[0])
    # Pin the odd-term restoration check to release 11ad5db, independent of the active semester.
    current=json.loads(Path(__file__).with_name('odd_timing_snapshot.json').read_text());original=read(ROOT/'data/backups/before-eight-division-demo.db')
    assert current['settings'].pop('lab_availability_allowance_minutes')==45
    assert Configuration(**current)==Configuration(**original)
    c=Configuration(**current)
    c.settings.start_at_opening=False;c.settings.balanced_days=True;c.settings.prefer_parallel_batches=True
    c.settings.classroom_run_length=2;c.settings.combined_elective_students={'IS':60,'STQA':60}
    c=effective_limits(c)
    entries=json.loads((ROOT/'app/schedule_hints.json').read_text())['search-only-original-timings-repair']
    assert len({e['group_id'] for e in entries})==8
    audit=analyze({'config':c.model_dump(),'result':{'status':'feasible','entries':entries}})
    assert audit['hard_conflicts']>0  # Deliberately not a verified/cached answer.
    assert reference_entries(c) is None
    assert any('outside working hours' in v for v in audit['violations'])
