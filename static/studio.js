'use strict';
const $=id=>document.getElementById(id), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const opt=(id,label)=>`<option value="${esc(id)}">${esc(label)}</option>`;
const section=(name,body)=>`<section><h2>${esc(name)}</h2>${body}</section>`;
const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(h=>'<th>'+esc(h)+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
const labels={score:'Quality / 100',hard:'Hard conflicts',faculty:'Faculty clashes',classrooms:'Classroom clashes',labs:'Lab room clashes',gaps:'Student gaps',late:'Lab timing exceptions',minutes:'Minutes outside hours',tutorials:'Tutorials held / required',completion:'Subject hours (%)',changes:'Lecture room changes'};
const tabs=['Audit','Alternatives','Compare','Edit timetable','Faculty leave','Backups & AI'];
const params=new URLSearchParams(location.search);
let tab=params.has('request')?3:params.has('alternatives')?1:params.has('leave')?4:0,r,c,versions=[],busy=false,options='',redo=[],drag=null;
const version=()=>Number($('version').value);
const note=t=>$('notice').textContent=t;
const get=(list,id)=>list.find(x=>x.id===id);
const name=(list,id)=>get(list,id)?.name||'—';
const groups=()=>c.groups.filter(g=>r.result.entries.some(e=>e.group_id===g.id)).map(g=>opt(g.id,`${g.department_id} · Sem ${g.semester} · Div ${g.division}`)).join('');
async function api(path,data){
 const res=await fetch('/api/'+path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const json=await res.json();
 if(!res.ok)throw Error(typeof json.detail==='string'?json.detail:'Review the selected details.');
 return json;
}
async function run(work){
 if(busy)return;
 busy=true;note('Checking…');$('view').inert=true;$('tabs').inert=true;$('version').disabled=true;
 try{await work();if($('notice').textContent==='Checking…')note('');}catch(e){note(e.message);}
 finally{busy=false;$('version').disabled=false;$('view').inert=false;$('tabs').inert=false;}
}
async function refresh(id){
 versions=(await api('generations')).filter(g=>g.status==='feasible');
 options=versions.map(g=>opt(g.id,'#'+g.id+' · '+g.name)).join('');
 $('version').innerHTML=options;
 if(versions.some(g=>g.id===Number(id)))$('version').value=id;
}
function metrics(a){
 return '<div class="metrics">'+Object.entries(labels).map(([key,label])=>`<div class="metric">${label}<b class="${['hard','gaps','late'].includes(key)&&a[key]?'warn':''}">${esc(a[key])}</b></div>`).join('')+'</div>';
}
function changes(items){return items.length?table(['Before','After'],items.map(x=>[x.before,x.after])):'<p>No changes.</p>';}
function card(x){
 return `<article><h3>${esc(x.title)} · ${x.report.score}/100</h3><p>${x.report.late} late labs · ${x.report.gaps} gaps · ${x.report.hard} hard conflicts · ${x.changes.length} changes</p>${changes(x.changes)}<button class="primary" data-save="${esc(x.token)}">Approve and save new draft</button></article>`;
}
function heading(a){return '#'+a.id+' · '+a.term+' · '+a.name;}
async function render(){
 $('tabs').innerHTML=tabs.map((t,i)=>`<button data-tab="${i}" class="${i===tab?'active':''}">${t}</button>`).join('');
 $('view').innerHTML='';
 if(version()){r=await api('generations/'+version());c=r.config;}
 $('undo').disabled=!r?.result.parent_generation_id;$('redo').disabled=!redo.length;
 if(!version()&&tab!==5){note('Generate a successful timetable in the active term first.');return;}
 if(tab===0){
  const a=await api('studio/audit/'+version());
  $('view').innerHTML=section(heading(a),`<div class="row"><button class="primary" id="print">Print or save PDF</button><strong class="${a.hard?'warn':'good'}">${a.hard?'Review violations before publishing':'No hard conflicts detected'}</strong></div><p>Quality starts with the subject-hour completion percentage. Deductions are 10 per hard violation, 3 per gap, 1 per 45 minutes outside hours and 0.1 per lecture room change. This score is advisory.</p>${metrics(a)}<pre>${esc([...a.issues,...a.exceptions].join('\n'))}</pre>`)+section('Departments',table(['Department','Divisions','Scheduled sessions','Faculty','Labs'],a.departments.map(d=>[d.name,d.divisions,d.sessions,d.faculty,d.labs])));
  $('print').onclick=()=>window.print();
 }
 if(tab===1){
  $('view').innerHTML=section('Generate alternatives',`<p>Check timing repairs and classroom continuity. The original stays unchanged. Only successful, audited alternatives appear.</p><div class="row"><select id="scope">${opt('','All scheduled divisions')+groups()}</select><label><input id="fixed" type="checkbox"> Keep all lectures fixed</label><label><input id="less-wait" type="checkbox"> Prioritize shorter faculty gaps during timing repair</label><details><summary>Lock sessions during this search</summary><div style="max-height:240px;overflow:auto">${r.result.entries.map((e,i)=>`<div><label><input type="checkbox" class="pin" value="${i}"> ${esc(c.settings.days[e.day])} P${e.slot+1} · Sem ${get(c.groups,e.group_id).semester} ${esc(get(c.groups,e.group_id).division)} ${esc(name(c.batches,e.batch_id))} · ${esc(name(c.subjects,e.subject_id))} · ${esc(name(c.teachers,e.teacher_id))}</label></div>`).join('')}</div></details><button id="solve"  class="primary">Find alternatives</button><button id="regenerate">Regenerate with locks</button></div><p>Regeneration uses this saved version’s data and rules. It keeps the checked sessions and other divisions fixed. Search limit 45 seconds. Review before saving a draft.</p><label><input id="remember" type="checkbox"> Remember these choices after approval on this browser</label><div id="results"></div>`);
  const prefs=JSON.parse(localStorage.getItem('studio-prefs-'+r.academic_term)||'{}');
  $('fixed').checked=!!prefs.fixed;
  if(get(c.groups,prefs.group))$('scope').value=prefs.group;
  $('remember').checked=!!prefs.saved;
  $('scope').onchange=$('fixed').onchange=()=>$('results').innerHTML='';
  document.querySelectorAll('.pin,#less-wait').forEach(x=>x.onchange=()=>$('results').innerHTML='');
  $('regenerate').onclick=()=>run(async()=>{
   const locks=Array.from(document.querySelectorAll('.pin:checked'),x=>Number(x.value));
   $('results').innerHTML='';
   const result=await api('planning/regenerate/'+version(),{locks,group:$('scope').value,lectures:$('fixed').checked});
   $('results').innerHTML=result.option?card(result.option):'<p>'+esc(result.note)+'</p>';
  });
  $('solve').onclick=()=>run(async()=>{
   const pins=Array.from(document.querySelectorAll('.pin:checked'),x=>x.value).join(',');
   const result=await api('studio/alternatives/'+version()+'?group='+encodeURIComponent($('scope').value)+'&labs_only='+$('fixed').checked+'&locked='+pins+'&reduce_wait='+$('less-wait').checked,{});
   const best=result.options[0];
   $('results').innerHTML=`<p>Original score ${result.original.score}. ${esc(result.note)}</p><strong>${best&&best.report.score>result.original.score?'Recommended · '+esc(best.title):'Recommendation · keep the original'}</strong>`+result.options.map(card).join('');
  });
 }
 if(tab===2){
  $('view').innerHTML=section('Compare saved versions',`<select id="other">${options}</select><div id="diff"></div>`);
  $('other').value=versions.find(g=>g.id!==version())?.id||version();
  const compare=async()=>{
   const d=await api('studio/compare/'+version()+'/'+$('other').value);
   const [a,b]=d.reports;
   $('diff').innerHTML='<p>'+(!d.comparable?'These versions use different inputs or divisions. Compare with care.':a.score===b.score?'Equal advisory scores.':'Higher score · #'+(a.score>b.score?a.id:b.id))+'</p>'+table(['Measure','#'+a.id,'#'+b.id],Object.keys(labels).map(k=>[labels[k],a[k],b[k]]))+'<h3>Session differences</h3>'+changes(d.changes);
  };
  $('other').onchange=()=>run(compare);await compare();
 }
 if(tab===3)await editor();
 if(tab===4){
  $('view').innerHTML=section('Faculty leave and cover',`<p>Record a date for shared faculty across terms. Leave marks affect these cover suggestions. They do not rewrite saved timetables or recurring generation rules.</p><div class="row"><select id="teacher">${c.teachers.map(t=>opt(t.id,t.name)).join('')}</select><input id="date" type="date" required><button data-leave="check">Check cover</button><button data-leave="record" class="primary">Record leave</button><button data-leave="remove">Remove leave</button></div><pre id="cover"></pre>`);
  $('date').value=new Date(Date.now()-new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
  $('date').onchange=$('teacher').onchange=()=>$('cover').textContent='';
 }
 if(tab===5){
  const data=await api('studio/settings');
  $('view').innerHTML=section('Offline model',`<p>Selected · ${esc(data.current)}. Place a compatible single-file Qwen2.5 Instruct Q4_K_M GGUF in the AI folder and reload. Larger models require more memory and can be slower.</p>`+table(['Size','Approx. RAM','File'],data.models.map((m,i)=>[m.size,['8 GB','8–12 GB','16 GB','24–32 GB'][i],m.file]))+data.models.filter(m=>m.installed).map(m=>`<button data-model="${esc(m.size)}">Use ${esc(m.size)}</button>`).join(' '))+section('Database backups',`<p>A snapshot is taken on the first launch each day. To restore, close SmartSched and open Restore SmartSched.cmd. Use Stage SmartSched update.cmd to approve a trusted offline patch for automatic installation on restart. Keep these files private. They contain academic data.</p><button class="primary" id="backup">Back up now</button><pre>${esc(data.backups.join('\n'))}</pre>`);
  $('backup').onclick=()=>run(async()=>{await api('studio/backup',{});await render();note('Verified database snapshot created.');});
 }
}
function editor(){
 const days=r.meta.days,periods=r.meta.periods,es=r.result.entries;
 $('view').innerHTML=section('Move a session',`<p>Drag a session onto another period for a conflict check. You can also select a session or type a request. Only approved changes create a draft.</p><div class="row"><input id="moveText" placeholder="Shift PMN’s Friday lab to Wednesday"><button id="parse">Find session</button></div><div class="row" id="request"><select id="division">${groups()}</select></div><div id="grid" class="scroll"></div><div class="row"><select id="session"></select><select id="day">${days.map((x,i)=>opt(i,x)).join('')}</select><select id="period">${opt('','Find a valid time')+periods.map((x,i)=>opt(i,x[0])).join('')}</select><button id="check" class="primary">Check move</button></div><div id="checked"></div>`);
 function label(e){
  return [get(c.subjects,e.subject_id)?.code,e.kind,get(c.batches,e.batch_id)?.name,get(c.teachers,e.teacher_id)?.short_code,name(c.rooms,e.room_id)].filter(Boolean).join(' · ');
 }
 function list(indices){
  $('session').innerHTML=indices.map(i=>opt(i,days[es[i].day]+' '+periods[es[i].slot][0]+' · Sem '+get(c.groups,es[i].group_id).semester+' · '+label(es[i]))).join('');
 }
 function grid(){
  const items=es.map((e,i)=>({...e,i})).filter(e=>e.group_id===$('division').value);
  list(items.map(e=>e.i));
  $('grid').innerHTML='<table><tr><th>Day</th>'+periods.map(x=>'<th>'+esc(x[0])+'</th>').join('')+'</tr>'+days.map((day,d)=>'<tr><th>'+esc(day)+'</th>'+periods.map((_,p)=>`<td data-cell="${d},${p}">${items.filter(e=>e.day===d&&p>=e.slot&&p<e.slot+e.duration).map(e=>`<button draggable="true" class="session" data-index="${e.i}">${esc(label(e))}</button>`).join('')}</td>`).join('')+'</tr>').join('')+'</table>';
  $('checked').innerHTML='';
 }
 async function check(){
  $('checked').innerHTML='';
  if(!$('session').value)throw Error('Select a session first.');
  const data=await api('studio/move/'+version(),{index:Number($('session').value),day:Number($('day').value),slot:$('period').value===''?null:Number($('period').value),keep_room:$('period').value!==''});
  $('checked').innerHTML=card(data);
 }
 $('division').onchange=grid;grid();
 $('check').onclick=()=>run(check);
 for(const id of ['session','day','period'])$(id).onchange=()=>$('checked').innerHTML='';
 $('grid').onclick=e=>{if(e.target.dataset.index){$('session').value=e.target.dataset.index;$('checked').innerHTML='';}};
 $('grid').ondragstart=e=>{drag=e.target.dataset.index;e.dataTransfer.setData('text/plain',drag);};
 $('grid').ondragover=e=>{e.preventDefault();e.target.closest('td')?.classList.add('drop');};
 $('grid').ondragleave=e=>e.target.closest('td')?.classList.remove('drop');
 $('grid').ondrop=e=>{
  e.preventDefault();const td=e.target.closest('td');
  if(!td||drag==null)return;
  td.classList.remove('drop');
  const [day,period]=td.dataset.cell.split(',');
  if(!Array.from($('session').options).some(x=>x.value===drag))grid();
  $('session').value=drag;drag=null;$('day').value=day;$('period').value=period;
  run(check);
 };
 function parse(){
  const q=$('moveText').value.toLowerCase(),words=q.match(/[a-z0-9]+/g)||[];
  const found=days.map((x,i)=>[i,q.indexOf(x.toLowerCase())]).filter(x=>x[1]>=0).sort((a,b)=>a[1]-b[1]);
  const t=c.teachers.find(t=>t.short_code&&words.includes(t.short_code.toLowerCase()));
  if(found.length!==2||!t)throw Error('Include a faculty code and two full day names, for example Shift PMN Friday lab to Wednesday.');
  const matches=es.map((e,i)=>({...e,i})).filter(e=>e.teacher_id===t.id&&e.day===found[0][0]&&(!q.includes('lab')||e.kind==='lab')&&(!/lecture|theory/.test(q)||e.kind==='lecture'));
  if(!matches.length)throw Error('No matching class in this version. Check the source day and faculty code.');
  $('division').value=matches[0].group_id;grid();list(matches.map(e=>e.i));
  $('day').value=found[1][0];$('period').value='';
  const time=q.match(/at\s+(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)?/);
  if(time){
   let h=Number(time[1]);if(h<7&&time[3]!=='am')h+=12;
   const slot=periods.findIndex(x=>x[0]===String(h).padStart(2,'0')+':'+(time[2]||'00'));
   if(slot<0)throw Error('Select a valid period.');
   $('period').value=String(slot);
  }
  if(matches.length>1){note('Several sessions match. Select the correct batch below the grid, then check the move.');return;}
  return check();
 }
 $('parse').onclick=()=>run(parse);
 if(params.has('request')){$('moveText').value=params.get('request');params.delete('request');return parse();}
}
document.addEventListener('click',e=>{
 const d=e.target.dataset;
 if(d.tab!=null)run(async()=>{tab=Number(d.tab);await render();});
 if(d.save)run(async()=>{
  const data=await api('copilot/'+d.save+'/approve',{});
  if($('remember'))localStorage.setItem('studio-prefs-'+r.academic_term,JSON.stringify($('remember').checked?{saved:true,fixed:$('fixed').checked,group:$('scope').value}:{}));
  redo=[];await refresh(data.id);tab=0;await render();note('Saved draft #'+data.id+'. The original was preserved.');
 });
 if(d.leave)run(async()=>{
  const data=await api('studio/leave/'+version(),{day:$('date').value,teacher:$('teacher').value,action:d.leave});
  $('cover').textContent='On leave — '+(data.absent.join(', ')||'none')+'\n\n'+data.text;
 });
 if(d.model)run(async()=>{await api('studio/model/'+d.model,{});await render();});
});
$('version').onchange=()=>run(async()=>{redo=[];await render();});
$('undo').onclick=()=>run(async()=>{
 const parent=r.result.parent_generation_id;
 if(!versions.some(g=>g.id===parent))throw Error('Parent version is not available in the active term.');
 redo.push(r.id);$('version').value=parent;await render();note('Viewing the parent. Both versions are still saved.');
});
$('redo').onclick=()=>run(async()=>{$('version').value=redo.pop();await render();});
run(async()=>{
 const explicit=(params.get('request')||'').match(/(?:\bv(?:ersion)?\s*|#)(\d+)/i);
 const id=explicit?.[1]||params.get('id');
 await refresh(id);
 if(id&&Number(id)!==version()){params.delete('request');note('Requested version unavailable in this term. Check the selected source.');}
 await render();
});
