import copy,io,json,shutil,sqlite3,time
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from app.main import app
from app.domain import Configuration
from app.resources import teacher_available
from app.scheduler import generate
from app.analytics import analyze
from app.exports import excel
from app.presentation import layouts
from app.exchange import configuration_csv_v2,parse_extended_csv,configuration_excel,parse_upload
ROOT=Path(__file__).resolve().parents[1]

def test_lab_only_boundaries_and_solver():
 c=Configuration(teachers=[{'id':'t','name':'Prof','arrival':'09:45','departure':'17:00','max_hours':10,'max_daily_slots':8}],subjects=[{'id':'s','name':'Subject','code':'SUB','semester':3}],groups=[{'id':'g1','semester':3,'division':'A'},{'id':'g2','semester':3,'division':'B'}],rooms=[{'id':'lab','name':'Lab','kind':'lab','capacity':200}],offerings=[{'id':'o1','group_id':'g1','subject_id':'s','teacher_id':'t','lectures':0,'labs':1},{'id':'o2','group_id':'g2','subject_id':'s','teacher_id':'t','lectures':0,'labs':1}],settings={'days':['Monday'],'start_at_opening':False,'lab_availability_allowance_minutes':45,'blocked':[{'day':'Monday','slot':p,'reason':'Unavailable'} for p in [2,3,4,5]]})
 t=c.teachers[0]
 for start,end in [('09:00','11:00'),('15:45','17:45')]:assert teacher_available(c,t,'lab',start,end)
 for kind in ['lecture','tutorial','project']:
  assert not teacher_available(c,t,kind,'09:00','10:00')
  assert not teacher_available(c,t,kind,'16:45','17:45')
 assert not teacher_available(c,t,'lab','08:59','10:59')
 assert not teacher_available(c,t,'lab','15:46','17:46')
 assert teacher_available(c,t,'lecture','10:00','11:00')
 r=generate(c,10,random_seed=42);assert r['status']=='feasible',r
 assert {e['slot'] for e in r['entries']}=={0,6}
 assert not analyze({'config':c.model_dump(),'result':r})['hard_conflicts']
 c.settings.lab_availability_allowance_minutes=0
 assert analyze({'config':c.model_dump(),'result':r})['hard_conflicts']==2
 assert generate(c,5)['status']=='infeasible'

def test_all_eight_repeated_and_exports(monkeypatch,tmp_path):
 db=tmp_path/'test.db';shutil.copyfile(ROOT/'data/unisched.db',db);monkeypatch.setenv('UNISCHED_DB',str(db))
 with TestClient(app) as client:
  for i in range(3):
   start=time.monotonic();resp=client.post('/api/generations',json={'time_limit':5,'continue_latest':False});assert resp.status_code==200,resp.text
   g=resp.json();assert g['result']['status']=='feasible';assert len({e['group_id'] for e in g['result']['entries']})==8
   a=analyze(g);assert a['hard_conflicts']==0 and a['internal_gaps']==0
   assert len(g['result']['lab_availability_exceptions'])==1
   assert g['result']['lab_availability_exceptions'][0]['minutes_after']==45
   c=Configuration(**g['config']);teachers={t.id:t for t in c.teachers};p=c.settings.periods()
   for e in g['result']['entries']:
    if e['kind']=='lecture':assert teachers[e['teacher_id']].arrival<=p[e['slot']][0] and p[e['slot']][1]<=teachers[e['teacher_id']].departure
   print('All eight, repeat',i+1,round(time.monotonic()-start,3),'seconds')
  ls=layouts(g);assert all('Lab-only availability allowance' in l['headers'][3] for l in ls)
  assert sum('*' in cell['text'] for l in ls for cell in l['cells'])==1
  book=load_workbook(io.BytesIO(excel(g)));assert len(book.worksheets)==8
  assert all('Lab-only availability allowance' in sheet['A4'].value for sheet in book)
  for imported in [parse_extended_csv(configuration_csv_v2(c)),parse_upload(configuration_excel(c),'data.xlsx')]:assert imported.settings.lab_availability_allowance_minutes==45
