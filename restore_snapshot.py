"""Offline recovery for the portable build. Run while SmartSched is closed."""
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

def check(conn):
    if conn.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Invalid SQLite database')
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'generations','configuration','academic_terms','active_term'}<=tables:
        raise ValueError('This is not a SmartSched snapshot.')

def restore(root,source):
    folder=root/'data'/'snapshots'
    if source.resolve().parent!=folder.resolve() or source.suffix!='.db' or not source.is_file():
        raise ValueError('Choose a snapshot from data/snapshots.')
    current=root/'data'/'unisched.db'
    safety=folder/('before-restore-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db')
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src:
        check(src)
        with closing(sqlite3.connect(current,timeout=2)) as dest:
            if dest.execute('PRAGMA page_count').fetchone()[0]:
                with closing(sqlite3.connect(safety)) as old:dest.backup(old)
            src.backup(dest)
            check(dest)
    return safety

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    files=sorted((root/'data'/'snapshots').glob('*.db'),key=lambda x:x.stat().st_mtime,reverse=True)
    if not files:sys.exit('No database snapshots found.')
    for i,path in enumerate(files):print(i+1,path.name)
    choice=input('Close SmartSched first. Enter backup number or press Enter to cancel. ')
    if not choice.isdigit() or not 1<=int(choice)<=len(files):sys.exit('Cancelled.')
    selected=files[int(choice)-1]
    if input(f'Replace the current database with {selected.name}? Type RESTORE to confirm. ')!='RESTORE':sys.exit('Cancelled.')
    print('Restored. Previous database backup location',restore(root,selected))
