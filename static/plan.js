'use strict';
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const option=(v,t)=>`<option value="${esc(v)}">${esc(t)}</option>`,options=(xs,fn=x=>x.name)=>xs.map(x=>option(x.id,fn(x))).join('');
const block=(title,body)=>`<section><h2>${esc(title)}</h2>${body}</section>`;
const btn=(id,name)=>`<button id="${id}" class="primary">${esc(name)}</button>`;
const table=(heads,body)=>'<div class="scroll"><table><thead><tr>'+heads.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+body.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const find=(xs,id)=>xs.find(x=>x.id===id)||{},name=(xs,id)=>find(xs,id).name||'—',teacher=t=>[t.short_code,t.name].filter(Boolean).join(' · ');
const key=x=>x.replace(/[^a-z0-9]/gi,'').toLowerCase();
let c,rev,terms,versions,r,tab=location.hash.slice(1)||'Rules',busy=false;
const params=new URLSearchParams(location.search);
function note(s,err=false){$('status').textContent=s;$('status').className=err?'warn':''}
async function api(path,data,method='POST'){
 const resp=await fetch('/api/'+path,data===undefined?{}:{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const v=await resp.json();if(!resp.ok)throw Error(typeof v.detail==='string'?v.detail:JSON.stringify(v.detail));return v;
}
async function run(fn){
 if(busy)return;busy=true;note('Checking…');$('desk').inert=$('tabs').inert=$('version').disabled=true;
 try{await fn();if($('status').textContent==='Checking…')note('')}catch(e){note(e.message,true)}
 finally{busy=false;$('desk').inert=$('tabs').inert=$('version').disabled=false}
}
const click=(id,fn)=>$(id).onclick=()=>run(fn);
function group(c,id){const g=find(c.groups,id);return 'Sem '+g.semester+' · '+g.division}
function describe(c,e){return [group(c,e.group_id),name(c.batches,e.batch_id),find(c.subjects,e.subject_id).code,e.kind].filter(x=>x&&x!=='—').join(' · ')}
const pages={Rules:rules,Assignments:assign,Simulation:simulate,Rooms:heat,Daily:daily,Publish:publish,Access:access};
async function show(){
 $('desk').innerHTML='';$('tabs').innerHTML=Object.keys(pages).map(x=>`<button class="${x===tab?'chosen':''}">${x}</button>`).join('');
 for(const button of $('tabs').children)button.onclick=()=>run(async()=>{tab=button.textContent;history.replaceState(null,'',location.pathname+'#'+tab);await show()});
 if(!['Rules','Assignments','Access'].includes(tab)){
  if(!$('version').value){note('Generate a feasible timetable for this term first.');return}
  r=await api('generations/'+$('version').value);
 }
 await (Object.hasOwn(pages,tab)?pages[tab]:rules)();
}
async function load(){
 const config=await api('config');rev=config.revision;c=config.configuration;
 terms=await api('academic-terms');$('term').textContent=terms.active;
 versions=(await api('generations')).filter(g=>g.status==='feasible');
 $('version').innerHTML=options(versions,g=>'#'+g.id+' · '+g.name);
 $('version').onchange=()=>run(show);
 await show();
}
async function rules(){
 const defs={minimize_changes:'Minimize changed session times when a previous plan exists',college_rules:'College rules including project days and year-wise rooms',final_year_from_ten:'Final year starts at 10 am',final_labs_by_1545:'Final-year labs end by 3:45 pm',balanced_days:'Spread practicals evenly',start_at_opening:'Require batches to start at opening',fast_search:'Stop at the first feasible time assignment'};
 const enabled={college_rules:true,final_year_from_ten:true,final_labs_by_1545:true,fast_search:true,...c.settings.generation_defaults};
 $('desk').innerHTML=block('Generation defaults',`<p>These settings apply to future runs for ${esc(terms.active)}. You can override them when generating.</p>`+Object.entries(defs).map(([k,v])=>`<label><input type="checkbox" id="${k}" ${enabled[k]?'checked':''}> ${v}</label>`).join('')+
 `<label><input type="checkbox" id="strict" ${c.settings.strict_lab_hours?'checked':''}> Require all labs within faculty hours</label><details><summary>Faculty whose labs must finish by 3:45 pm</summary>${c.teachers.map(t=>`<label><input type="checkbox" class="early" value="${esc(t.id)}" ${c.settings.early_lab_faculty.includes(t.id)?'checked':''}> ${esc(teacher(t))}</label>`).join('')}</details>
 <details><summary>Additional practicals allowed in classrooms</summary>${c.subjects.filter(s=>c.offerings.some(o=>o.subject_id===s.id&&o.labs)).map(s=>`<label><input class="auto" type="checkbox" value="${esc(s.code)}" ${c.settings.practical_classroom_codes.includes(s.code)?'checked':''}> ${esc(s.name)}</label>`).join('')}</details><br>${btn('save','Save term rules')}`)+block('Readiness check','<div id="readiness"></div>');
 click('save',async()=>{
  const next=structuredClone(c),s=next.settings;
  s.generation_defaults=Object.fromEntries(Object.keys(defs).map(k=>[k,$(k).checked]));
  s.strict_lab_hours=$('strict').checked;
  for(const [className,field] of [['early','early_lab_faculty'],['auto','practical_classroom_codes']])s[field]=[...document.querySelectorAll('.'+className+':checked')].map(x=>x.value);
  if(!confirm('Save these rules for '+terms.active+'? Run Generate All Divisions again before a partial rerun.'))return;
  await api('config',{configuration:next,revision:rev},'PUT');await load();note('Saved term rules.')
 });
 const a=await api('planning/check');
 const lines=[...a.issues.map(i=>i.problem+' '+i.suggestion),...a.checks,...a.notices];
 $('readiness').innerHTML=`<b>${c.groups.length} divisions · ${c.subjects.length} subjects · ${c.offerings.length} assignments</b><p>${a.issues.length} preflight problems · ${a.notices.length} coverage checks. Electives may intentionally omit divisions. Fewer warnings do not guarantee feasibility.</p>`+lines.map(x=>'<p>'+esc(x)+'</p>').join('');
}
function assign(){
 const choices=terms.names.filter(n=>n!==terms.active).map(n=>option(n,n)).join('');
 $('desk').innerHTML=block('Reuse a previous term',`<p>Open an empty term first. Copying brings across subjects, assignments and electives for the same semester parity. Shared resources and saved schedules stay in place.</p><div class="row"><select id="src">${choices}</select>${btn('compare','Compare assignments')}${btn('copy','Preview copy')}</div>`)+
 block('Replace a professor',`<div class="row">From <select id="old">${options(c.teachers,teacher)}</select> To <select id="new">${options(c.teachers,teacher)}</select></div><label><input id="every" type="checkbox" checked> Select all listed assignments</label><div id="choices" class="scroll"></div>${btn('replace','Preview replacement')}`)+block('Review changes','<div id="changes"></div>');
 if(params.get('source'))$('src').value=params.get('source');
 for(const k of ['old','new']){const t=c.teachers.find(t=>t.short_code&&params.get(k)&&key(t.short_code)===key(params.get(k)));if(t)$(k).value=t.id}
 for(const field of ['old','new'])if(params.has(field)&&key(find(c.teachers,$(field).value).short_code||'')!==key(params.get(field)))throw Error('Unknown faculty code. Select professors manually from the Assignments tab.');
 const clear=()=>$('changes').replaceChildren();
 function list(){
  clear();$('every').checked=true;
  $('choices').innerHTML=c.offerings.filter(o=>o.teacher_id===$('old').value).map(o=>`<label><input type="checkbox" class="choice" value="${esc(o.id)}" checked> ${esc(describe(c,o))} · ${esc(name(c.subjects,o.subject_id))} · ${['lectures','labs','tutorials','projects'].filter(k=>o[k]).join(', ')}</label>`).join('')||'No matching assignments.';
 }
 list();
 if(params.has('year')){
  $('every').checked=false;
  const kind=params.get('kind');
  for(const box of document.querySelectorAll('.choice')){
   const o=find(c.offerings,box.value),g=find(c.groups,o.group_id);
   box.checked=['','FE','SE','TE','BE'][Math.ceil(g.semester/2)]===params.get('year')&&g.division.toUpperCase()===params.get('division')&&(!kind||(kind.startsWith('LEC')?o.lectures:o.labs));
  }
 }
 $('old').onchange=list;$('new').onchange=$('src').onchange=$('choices').onchange=clear;
 $('every').onchange=()=>{clear();for(const x of document.querySelectorAll('.choice'))x.checked=$('every').checked};
 for(const action of ['copy','compare','replace'])click(action,async()=>{
  clear();
  const p={revision:rev,action,source:$('src').value,old:$('old').value,new:$('new').value,ids:[...document.querySelectorAll('.choice:checked')].map(x=>x.value)};
  const a=await api('planning/change',p);
  $('changes').innerHTML=`<b>${a.subjects} subjects · ${a.offerings} assignments</b><p>+ proposed or source only · − current only</p><pre>${esc([...a.added.map(x=>'+ '+x),...a.removed.map(x=>'− '+x)].join('\n')||'No assignment differences')}</pre>`+(action==='compare'?'':btn('apply','Back up and apply'));
  $('changes').scrollIntoView();
  if($('apply'))click('apply',async()=>{if(!confirm('Apply reviewed changes to '+terms.active+'?'))return;const saved=await api('planning/change',{...p,confirm:true});await load();note('Saved. Backup '+saved.backup)})
 });
}
function heat(){
 const m=r.config,es=r.result.entries;
 $('desk').innerHTML=block('Weekly room use',`<p>Occupied periods by room. Select a day to see assigned subjects.</p><select id="day">${m.settings.days.map((d,i)=>option(i,d)).join('')}</select><div id="heat"></div>`);
 function draw(){
 const n=r.meta.periods.length;
 $('heat').innerHTML='<div class="scroll"><table><tr><th>Room</th><th>Week</th>'+r.meta.periods.map(p=>'<th>'+esc(p[0])+'</th>').join('')+'</tr>'+m.rooms.map(x=>{
 const assigned=es.filter(e=>e.room_id===x.id);
 const load=new Set(assigned.flatMap(e=>Array.from({length:e.duration},(_,i)=>e.day*n+e.slot+i))).size;
 return '<tr><td>'+esc(x.name)+'</td><td>'+load+' periods</td>'+r.meta.periods.map((_,i)=>{
 const use=assigned.filter(e=>e.day===+$('day').value&&e.slot<=i&&i<e.slot+e.duration);
 return '<td class="'+(use.length?'busy':'free')+'">'+(use.length?esc(use.map(e=>describe(m,e)).join(' / ')):'Free')+'</td>'}).join('')+'</tr>'}).join('')+'</table></div>';
 }
 $('day').onchange=draw;draw();
}
function simulate(){
 const m=r.config;
 $('desk').innerHTML=block('What if a resource changes?',`<p>Check existing placements against a new arrival time or room closure. This is a read-only simulation.</p><div class="row"><select id="staff">${options(m.teachers,teacher)}</select><input type="time" id="start" value="10:00">${btn('arrive','Check arrival')}</div><br><div class="row"><select id="room">${options(m.rooms)}</select>${btn('close','Check closure')}</div><div id="effect"></div>`)+block('Optimize with locks','<a href="/static/studio.html?id='+r.id+'&alternatives=1">Compare alternatives, lock sessions and preview changes</a>');
 const room=m.rooms.find(x=>params.get('room')===x.name);if(room)$('room').value=room.id;
 function check(closed){
 const es=r.result.entries.filter(e=>closed?e.room_id===$('room').value:e.teacher_id===$('staff').value&&r.meta.periods[e.slot][0]<$('start').value);
 $('effect').innerHTML='<h3>'+es.length+' affected entries</h3>'+table(['Day','Time','Assignment','Faculty','Room'],es.map(e=>[m.settings.days[e.day],r.meta.periods[e.slot][0],describe(m,e),name(m.teachers,e.teacher_id),name(m.rooms,e.room_id)].map(esc)));
 }
 $('close').onclick=()=>check(true);$('arrive').onclick=()=>check(false);if(room)check(true);
}
async function daily(){
 const m=r.config,es=r.result.entries;
 const today=new Date(),local=new Date(today.getTime()-today.getTimezoneOffset()*60000).toISOString().slice(0,10);
 $('desk').innerHTML=block('Daily register',`<p>Date-specific changes for #${r.id} stay in this register. Weekly plans and published exports stay unchanged. <a href="/static/studio.html?id=${r.id}&leave=1">Record faculty leave</a></p>
 <div class="row"><input id="date" type="date" value="${local}"><button id="holiday">Holiday</button><select id="facility">${options(m.rooms)}</select><button id="closure">Close room</button></div>
 <div id="lines"></div>`)+block('Extra lecture',`<p>One additional single period per assignment on the selected day. Check student gaps and faculty workload before confirming.</p><div class="row"><select id="offering">${options(m.offerings.filter(o=>o.lectures&&!o.batch_id&&es.some(e=>e.offering_id===o.id)),o=>describe(m,o)+' · '+name(m.teachers,o.teacher_id))}</select><select id="slot">${r.meta.periods.map((p,i)=>option(i,p.join('–'))).join('')}</select><select id="extraRoom">${options(m.rooms.filter(x=>x.kind==='classroom'))}</select>${btn('extra','Add lecture')}</div>`);
 let state;
 async function refresh(kind='view',item='',value='',remove=false){
  const day=$('date').value;
  if(kind!=='view'&&!confirm((remove?'Remove ':'Record ')+kind+' for '+day+' on #'+r.id+'?'))return;
  const data=await api('planning/day/'+r.id,{day,kind,item,value,remove,slot:+$('slot').value,room:$('extraRoom').value});
  state=data;
  $('holiday').textContent=data.holiday?'Undo holiday':'Mark holiday';
  $('facility').onchange=()=>$('closure').textContent=data.closed.includes($('facility').value)?'Reopen room':'Close room';
  $('facility').onchange();
  const hours=ls=>(ls.reduce((sum,x)=>sum+x.entry.duration,0)*m.settings.period_minutes/60).toFixed(1);
  const flagged=data.lines.filter(x=>!['Scheduled','Completed'].includes(x.status));
  const lines=data.lines.sort((a,b)=>a.entry.slot-b.entry.slot);
  $('lines').innerHTML=`<p>${hours(lines)} session-hours · ${hours(lines.filter(x=>x.status==='Completed'))} completed · ${hours(flagged)} affected by leave, closures or holidays</p><p>Closed rooms · ${esc(data.closed.map(id=>name(m.rooms,id)).join(', ')||'None')}</p><small>Cover options check availability and lab eligibility. Verify teaching qualifications before assigning.</small>`+
  table(['Start','Session','Room','Professor','Status','Temporary cover','Record'],lines.map(({id,entry:e,status,teacher:t,choices})=>{
   const marked=k=>data.notes.some(([kind,item])=>kind===k&&item===id);
   const extra=id.startsWith('extra-');
   return [esc(r.meta.periods[e.slot][0]),esc(describe(m,e)),esc(name(m.rooms,e.room_id)),esc(name(m.teachers,t)),esc(status),
    extra||!e.teacher_id||data.holiday?'':marked('covered')?`<button data-undo="covered" data-id="${id}">Undo cover</button>`:`<select style="width:150px" id="sub${id}">${option('','Choose cover')+options(m.teachers.filter(x=>choices.includes(x.id)),teacher)}</select><button data-cover="${id}">Assign</button>`,
    extra?`<button data-undo="extra" data-id="${esc(e.offering_id)}">Cancel extra</button>`:marked('done')?`<button data-undo="done" data-id="${id}">Undo</button>`:status==='Scheduled'&&day<=local?`<button data-done="${id}">Complete</button>`:''];
  }));
  for(const b of $('lines').querySelectorAll('button'))b.onclick=()=>run(()=>{
   const a=b.dataset;
   if(a.undo)return refresh(a.undo,a.id,'',true);
   if(a.done)return refresh('done',a.done);
   return refresh('covered',a.cover,$('sub'+a.cover).value);
  });
 }
 $('date').onchange=()=>run(()=>{state=null;$('lines').replaceChildren();return refresh()});
 click('holiday',()=>refresh('holiday','','',state?.holiday));
 click('closure',()=>refresh('closed',$('facility').value,'',state?.closed.includes($('facility').value)));
 click('extra',()=>refresh('extra',$('offering').value));
 await refresh();
}
function download(blob,file){
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000);
}
function publish(){
 $('desk').innerHTML=block('Review and sign off',`<p>Timetable #${r.id} · ${esc(r.workflow.state)} · ${r.workflow.locked?'locked':'unlocked'}. Approval records the signed-in operator in activity history.</p><a href="/static/studio.html?id=${r.id}">Open audit</a> ${r.workflow.state!=='approved'&&!r.workflow.locked?btn('approve','Audit and approve'):''}`)+
 block('Faculty phone view',`<p>On a trusted private Wi-Fi network, share one approved weekly schedule for ten minutes. Anyone with the HTTP link can read it. The link is unencrypted. Keep it private. The editing server remains local.</p><div class="row"><select id="person">${options(r.config.teachers,teacher)}</select>${btn('share','Create QR link')}<button id="stop">Stop sharing</button></div><div id="qr"></div>`)+
 block('Export design',`<p>Customize the heading and logo for this download. Blank fields keep the original text.</p><div class="row"><input id="college" placeholder="College name" maxlength="90"><input id="department" placeholder="Department heading" maxlength="90"><input id="heading" placeholder="Term start date or note" maxlength="80"><label>Logo <input id="logo" type="file" accept="image/png,image/jpeg"></label><select id="scope">${Object.entries({group:'Divisions',teacher:'Professors',classroom:'Classrooms',lab:'Labs'}).map(([v,t])=>option(v,t)).join('')}</select>${btn('pdf','PDF')}${btn('xlsx','Excel')}</div>`);
 if($('approve'))click('approve',async()=>{
  if(!confirm('Approve timetable #'+r.id+' after review?'))return;
  await api('generations/'+r.id+'/workflow',{revision:r.workflow.revision,action:'approve'},'PATCH');await show();
 });
 for(const k of ['share','stop'])click(k,async()=>{
  $('qr').replaceChildren();
  const a=await api('access/share',{plan:r.id,teacher:$('person').value,stop:k==='stop'});
  if(!a.link){note('Sharing stopped.');return}
  const n=a.matrix.length;
  $('qr').innerHTML=`<p>${esc(a.link)}</p><svg viewBox="-4 -4 ${n+8} ${n+8}" shape-rendering="crispEdges">${a.matrix.map((row,y)=>row.map((v,x)=>v?`<rect x="${x}" y="${y}" width="1" height="1"/>`:'').join('')).join('')}</svg>`;
 });
 for(const fmt of ['pdf','xlsx'])click(fmt,async()=>{
  const file=$('logo').files[0];
  if(file?.size>500000)throw Error('Choose a logo smaller than 500 KB.');
  const logo=file?await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)}):'';
  const resp=await fetch('/api/planning/export/'+r.id+'/'+fmt,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({college:$('college').value,department:$('department').value,heading:$('heading').value,logo,view:$('scope').value})});
  if(!resp.ok)throw Error((await resp.json()).detail);
  download(await resp.blob(),'SmartSched-'+r.id+'-'+$('scope').value+'.'+fmt);
 });
}
async function access(){
 const a=await api('access/status');
 $('desk').innerHTML=block('Local sign-in',`<p>${a.enabled?'Signed in as '+esc(a.login)+' · '+esc(a.role):'Sign-in is optional. Create the HOD account first. Remember the password. This protects the application on this computer. Protect the data folder separately.'}</p>${a.enabled?'<form action="/api/access/logout" method="post"><button>Sign out</button></form>':''}`+
 (a.role==='HOD'?`<p>HOD manages approvals and accounts. Coordinators manage academic data and schedules. Faculty see their approved schedule only. Creating or updating a username signs everyone out.</p><p>Accounts · ${esc(a.accounts.join(', ')||'None')}</p><div class="row"><input id="username" placeholder="Username" autocomplete="off"><input id="password" type="password" placeholder="12+ characters" autocomplete="new-password"><select id="role"><option>HOD</option>${a.enabled?'<option>Coordinator</option><option>Faculty</option>':''}</select><select id="person" hidden>${options(c.teachers,teacher)}</select>${btn('account','Save account')}</div>`:''))+
 (a.role==='HOD'?block('Password-protected backup',`<p>Save an encrypted database copy or unlock an existing .ssbackup file. Keep your password safe. Accounts are stored separately. Automatic snapshots on disk remain unencrypted.</p><div class="row"><input type="password" id="phrase" placeholder="12+ characters" autocomplete="new-password">${btn('encrypt','Download encrypted copy')}<input type="file" id="encrypted" accept=".ssbackup">${btn('decrypt','Unlock to .db')}</div>`):'')+
 block('Recent activity',table(['UTC','Operator','Action'],a.history.map(row=>row.map(esc))));
 if(a.role!=='HOD')return;
 $('role').onchange=()=>$('person').hidden=$('role').value!=='Faculty';
 click('account',async()=>{
  if(!confirm('Save account '+$('username').value+' with '+$('role').value+' permissions?'))return;
  await api('access/accounts',{name:$('username').value,password:$('password').value,role:$('role').value,teacher:$('person').value});location.replace('/');
 });
 for(const mode of ['encrypt','decrypt'])click(mode,async()=>{
  const pass=$('phrase').value;if(pass.length<12)throw Error('Enter a password with at least 12 characters.');
  const enc=mode==='encrypt',file=$('encrypted').files[0];
  if(!enc&&!file)throw Error('Choose a backup to unlock.');
  const input=enc?await fetch('/api/planning/backup'):file;
  if(enc&&!input.ok)throw Error('Could not create backup.');
  const bytes=new Uint8Array(await input.arrayBuffer());
  const salt=enc?crypto.getRandomValues(new Uint8Array(16)):bytes.slice(0,16);
  const iv=enc?crypto.getRandomValues(new Uint8Array(12)):bytes.slice(16,28);
  const base=await crypto.subtle.importKey('raw',new TextEncoder().encode(pass),'PBKDF2',false,['deriveKey']);
  const secret=await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',iterations:600000,salt},base,{name:'AES-GCM',length:256},false,[mode]);
  try{
   const data=await crypto.subtle[mode]({name:'AES-GCM',iv},secret,enc?bytes:bytes.slice(28));
   download(new Blob(enc?[salt,iv,data]:[data]),enc?'SmartSched.ssbackup':'unisched.db');
   $('phrase').value='';
  }catch{throw Error('Check the backup file and password.')}
 });
}
run(load);
