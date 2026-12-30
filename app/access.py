"""Optional workstation accounts and short-lived, approved, read-only phone views."""
import base64,hashlib,html,json,os,secrets,socket,threading,time,ipaddress
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from fastapi import APIRouter,HTTPException,Request
from fastapi.responses import HTMLResponse,JSONResponse,RedirectResponse,Response
from pydantic import BaseModel,Field
from typing import Literal
from . import storage,studio
from .analytics import analyze

router=APIRouter(prefix='/api/access')
mutex=threading.Lock()
sessions={}
failures=[]
server=None

def path():
    return Path(os.environ.get('UNISCHED_DB',storage.DEFAULT_DB)).parent/'accounts.json'

def users():
    return json.loads(path().read_text(encoding='utf8')) if path().exists() else {}

def password(value,salt):
    return hashlib.pbkdf2_hmac('sha256',value.encode(),bytes.fromhex(salt),600000).hex()

def actor(req):
    accounts=users()
    if not accounts:return 'Local','HOD'
    token=req.cookies.get('ss_access','')
    login,expiry=sessions.get(token,('',0))
    if expiry>time.monotonic() and login in accounts:return login,accounts[login]['role']
    return '',''

async def guard(req,call):
    url=req.url.path
    if req.method not in ('GET','HEAD') and req.headers.get('sec-fetch-site')=='cross-site':
        return JSONResponse({'detail':'Open the application directly.'},403)
    if url in ('/static/login.html','/api/access/login','/favicon.ico'):return await call(req)
    login,role=actor(req)
    if not role:
        if url.startswith('/api/'):return JSONResponse({'detail':'Sign in again.'},401)
        return RedirectResponse('/static/login.html')
    if role=='Faculty' and url not in ('/api/access/phone','/api/access/logout'):
        if url.startswith('/api/'):return JSONResponse({'detail':'Faculty view only.'},403)
        return RedirectResponse('/api/access/phone')
    if role!='HOD' and (url.startswith('/api/access/accounts') or url.endswith('/workflow') or url in ('/api/planning/backup','/api/access/share','/api/reset-academic-data','/api/academic-terms/manage') or req.method=='DELETE'):
        return JSONResponse({'detail':'HOD access required.'},403)
    response=await call(req)
    if url.startswith('/api/'):response.headers['Cache-Control']='no-store'
    if url.startswith('/api/') and req.method in ('POST','PATCH','PUT','DELETE') and response.status_code<300 and (
        req.method in ('PUT','PATCH','DELETE') or url.endswith(('/commit','/approve','/switch','/manage','/edits','/accounts')) or url=='/api/generations' or getattr(req.state,'event',None) or '/studio/leave/' in url):
        with storage.connect() as db:
            history(db)
            db.execute("INSERT INTO activity VALUES(datetime('now'),?,?)",(login,req.method+' '+('/api/copilot/approve' if url.endswith('/approve') else url)+' '+getattr(req.state,'event','')))
    return response

def history(db):
    db.execute('CREATE TABLE IF NOT EXISTS activity(utc TEXT,operator TEXT,action TEXT)')

@router.get('/status')
def status(req:Request):
    login,role=actor(req)
    with storage.connect() as db:
        history(db)
        rows=[list(x) for x in db.execute('SELECT * FROM activity ORDER BY rowid DESC LIMIT 50')]
    return dict(login=login,role=role,history=rows,accounts=list(users()) if role=='HOD' else [],enabled=bool(users()))

class Login(BaseModel):
    name:str=Field(pattern='^[A-Za-z0-9_.-]{1,40}$')
    password:str=Field(max_length=128)

class Account(Login):
    role:Literal['HOD','Coordinator','Faculty']
    teacher:str=''

@router.post('/accounts')
def account(p:Account):
    with mutex:
        accounts=users()
        if not accounts and p.role!='HOD':raise HTTPException(422,'Create the HOD account first.')
        if len(p.password)<12:raise HTTPException(422,'Choose at least 12 characters.')
        if p.role=='Faculty' and not any(t['id']==p.teacher for t in storage.get_config()['configuration']['teachers']):
            raise HTTPException(422,'Choose a faculty member.')
        if p.name in accounts and accounts[p.name]['role']=='HOD' and p.role!='HOD':raise HTTPException(422,'Cannot demote HOD.')
        salt=secrets.token_hex(16)
        accounts[p.name]=dict(role=p.role,teacher=p.teacher,salt=salt,hash=password(p.password,salt))
        temp=path().with_suffix('.tmp')
        with temp.open('w',encoding='utf8') as f:json.dump(accounts,f)
        temp.replace(path())
        sessions.clear()
    return {'ok':True}

@router.post('/login')
def login(p:Login):
    with mutex:
        now=time.monotonic()
        failures[:]=[x for x in failures if x>now-60]
        if len(failures)>=10:raise HTTPException(429,'Too many attempts. Wait a minute.')
        a=users().get(p.name)
        if not a or not secrets.compare_digest(password(p.password,a['salt']),a['hash']):
            failures.append(now)
            raise HTTPException(401,'Invalid login.')
        token=secrets.token_urlsafe(32)
        sessions[token]=(p.name,now+28800)
        out=JSONResponse({'ok':True})
        out.set_cookie('ss_access',token,httponly=True,samesite='strict',max_age=28800)
        return out

@router.post('/logout')
def logout(req:Request):
    sessions.pop(req.cookies.get('ss_access',''),None)
    out=RedirectResponse('/',303)
    out.delete_cookie('ss_access')
    return out

def mobile(r,tid):
    if r['workflow']['state']!='approved':raise HTTPException(403,'Approve the timetable first.')
    m=r['config']
    names={x['id']:x['name'] for k in ('rooms','teachers','subjects','batches') for x in m[k]}
    groups={x['id']:f"Sem {x['semester']} · {x['division']}" for x in m['groups']}
    if not any(x['id']==tid for x in m['teachers']):raise HTTPException(404,'Unknown teacher.')
    esc=html.escape
    parts=[f'<h2>{esc(names[tid])}</h2><p>{esc(r["academic_term"])} · #{r["id"]} · Approved weekly plan</p>']
    for e in sorted(r['result']['entries'],key=lambda e:(e['day'],e['slot'])):
        if e['teacher_id']!=tid:continue
        periods=r['meta']['periods']
        parts.append('<article><b>'+esc(r['meta']['days'][e['day']]+' '+periods[e['slot']][0]+'–'+periods[e['slot']+e['duration']-1][1])+'</b><br>'+esc(' · '.join(filter(None,[names[e['subject_id']],e['kind'],groups[e['group_id']],names.get(e.get('batch_id')),names.get(e['room_id'])])))+'</article>')
    return ''.join(parts)

HEAD='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartSched</title><style>body{font:16px/1.6 system-ui;max-width:660px;margin:auto;padding:20px;background:#f4f6ff;color:#223}article{padding:14px;background:white;border-radius:12px;margin:10px 0}b{color:#5346ce}</style>'

@router.get('/phone')
def phone(req:Request):
    account=users().get(actor(req)[0],{})
    body=next((mobile(studio.record(x['id']),account['teacher']) for x in storage.generations() if x['workflow']['state']=='approved' and x['status']=='feasible' and account.get('teacher')), 'No approved timetable in the active term.')
    return HTMLResponse(HEAD+body+'<form method="post" action="/api/access/logout"><button>Sign out</button></form>',headers={'Cache-Control':'no-store'})

class Share(BaseModel):
    plan:int
    teacher:str
    stop:bool=False

def stop(instance):
    global server
    with mutex:
        if instance and server is instance:
            server.shutdown()
            server.server_close()
            server=None

def private_addresses():
    try:
        return [x for x in socket.gethostbyname_ex(socket.gethostname())[2] if any(ipaddress.ip_address(x) in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))]
    except OSError:return []

@router.post('/share')
def share(p:Share):
    global server
    stop(server)
    if p.stop:return {'stopped':True}
    r=studio.record(p.plan)
    body=(HEAD+mobile(r,p.teacher)).encode()
    if analyze(r)['hard_conflicts']:raise HTTPException(422,'Audit failed.')
    ips=private_addresses()
    if not ips:raise HTTPException(422,'Connect to a trusted private Wi-Fi network first.')
    secret='/'+secrets.token_urlsafe(24)
    class View(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path!=secret or studio.record(p.plan)['workflow']!=r['workflow']:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type','text/html;charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.end_headers()
            self.wfile.write(body)
    with mutex:
        if server:raise HTTPException(409,'A link is already running.')
        server=ThreadingHTTPServer((ips[0],0),View)
        link=f'http://{ips[0]}:{server.server_port}{secret}'
        threading.Thread(target=server.serve_forever,daemon=True).start()
        timer=threading.Timer(600,stop,args=(server,))
        timer.daemon=True
        timer.start()
    from reportlab.graphics.barcode.qrencoder import QRCode,QRErrorCorrectLevel
    q=QRCode(None,QRErrorCorrectLevel.M)
    q.addData(link);q.make()
    return dict(link=link,matrix=q.modules)
