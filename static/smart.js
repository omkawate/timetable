'use strict';
const el=id=>document.getElementById(id);
const fields={year:'Year',division:'Div',batch:'Batch',kind:'Type',subject:'Subject',code:'Code',faculty:'Faculty',count:'Weekly',arrival:'Arrival',departure:'Departure'};
let config,revision,term,ready=false,rows=[],version=0;
async function request(path,body){
 const result=await fetch('/api/'+path,body===undefined?{}:body instanceof FormData?{method:'POST',body}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const data=await result.json();
 if(!result.ok)throw Error(Array.isArray(data.detail)?data.detail.map(e=>e.msg).join(' · '):data.detail);
 return data;
}
function message(text,error=false){el('message').textContent=text;el('message').className=error?'error':''}
function state(text,error=false){
 el('progress').textContent=text;
 el('progress').style.color=error?'#a62e28':'#30469c';
}
function invalidate(){
 if(rows.length)state('Review '+rows.length+' rows, then select Validate rows. Nothing saved.');
 else state(el('source').value.trim()?'Text loaded. Select Read data to extract assignments.':'Choose a file or paste text to begin.');
 version++;
 el('confirm').hidden=true;el('agree').checked=false;el('save').disabled=true;
 el('changes').replaceChildren();message('');
 el('validate').disabled=!rows.length||!config;
 el('length').textContent=el('source').value.length+' / 8,000 characters';
}
let reading=false, retrySource='', completed=[];
function mode(){
 const ai=el('mode').value==='ai';
 el('extract').textContent=ai?'Read data':'Read structured rows';
 el('extract').disabled=!config||reading;
 el('help').open=!ai;
}
async function check(){
 const data=await request('smart/status');
 if(term && term!==data.term)throw Error('Active term changed. Reload this page.');
 term=data.term;ready=data.ready;el('term').textContent=term;
 el('badge').textContent=ready?data.model+' ready':'Qwen unavailable';
 el('setup').hidden=ready===true;mode();
}
function warn(){
 const warnings=new Set();
 const missing=[...new Set(rows.filter(r=>!r.code&&r.kind!=='timing').map(r=>r.subject))];
 const counts=['lecture','lab','tutorial','project','timing'].map(k=>[k,rows.filter(r=>r.kind===k).length]).filter(x=>x[1]);
 el('summary').textContent=counts.map(([k,n])=>n+' '+k+' rows').join(' · ')+(missing.length?' — Check missing codes for '+missing.join(', ')+'.':'');
 for(const row of rows.filter(r=>['lab','tutorial'].includes(r.kind))){
  const year=['','FE','SE','TE','BE'].indexOf(row.year.toUpperCase());
  const g=config.groups.find(x=>x.department_id===el('department').value&&Math.ceil(x.semester/2)===year&&x.division.toUpperCase()===row.division.toUpperCase());
  if(!g)continue;
  const batches=config.batches.filter(x=>x.group_id===g.id);
  const missing=batches.filter(b=>!rows.some(x=>x.kind===row.kind&&x.year===row.year&&x.division===row.division&&x.subject===row.subject&&x.batch===b.name));
  if(missing.length)warnings.add(row.subject+' · batches absent from this import — '+missing.map(b=>b.name).join(', '));
 }
 el('warnings').textContent=[...warnings].join(' • ');
}
function draw(){
 invalidate();warn();
 el('title').textContent='2   Review assignments ('+rows.length+')';
 const table=document.createElement('table'),head=table.insertRow();
 for(const title of ['#',...Object.values(fields),'']){const th=document.createElement('th');th.textContent=title;head.append(th)}
 rows.forEach((row,i)=>{
  const tr=table.insertRow();tr.insertCell().textContent=i+1;
  for(const [key,label] of Object.entries(fields)){
   const input=document.createElement(key==='kind'?'select':'input');
   if(key==='kind')for(const type of ['','lecture','lab','tutorial','project','timing'])input.add(new Option(type,type));
   input.value=row[key]||'';input.dataset.key=key;input.setAttribute('aria-label',label+' '+(i+1));
   input.oninput=()=>{row[key]=input.value;invalidate();warn()};
   tr.insertCell().append(input);
  }
  const remove=document.createElement('button');remove.textContent='Remove';remove.className='button small';
  remove.onclick=()=>{rows.splice(i,1);draw()};tr.insertCell().append(remove);
 });
 el('grid').replaceChildren(...(rows.length?[table]:[]));
}
function payload(){return {rows,term,revision,department:el('department').value}}
async function run(fn){try{await fn()}catch(e){state(e.message,true);message(e.message,true)}}
el('retry').onclick=()=>run(check);
el('mode').onchange=mode;
el('department').onchange=()=>{
 if((draft.size||rows.length)&&!confirm('Clear unsaved selections and preview to change department?')){
  el('department').value=el('department').dataset.previous;return;
 }
 el('department').dataset.previous=el('department').value;
 draft.clear();rows=[];draw();sheetSetup();
};
el('source').oninput=()=>{rows=[];draw()};

el('file').onchange=()=>run(async()=>{
 if(!el('file').files.length)return;
 const form=new FormData();form.append('file',el('file').files[0]);
 const page=el('pdf-page').value;
 const url='smart/document'+(page&&/\.pdf$/i.test(el('file').files[0].name)?'?page_number='+encodeURIComponent(page):'');
 if(rows.length&&!confirm('Replace the preview with a new file?'))return;
 rows=[];el('source').value='';draw();
 const fileVersion=version;
 state('Loading file… Nothing saved.');
 const doc=await request(url,form);
 if(fileVersion!==version)return;
 el('source').value=doc.text;invalidate();
 if(/\.(png|jpe?g)$/i.test(el('file').files[0].name))message('Review the OCR text carefully before extracting assignments.');

});
el('pdf-page').onchange=()=>el('file').onchange();
el('add').disabled=true;
el('add').onclick=()=>{rows.push({year:'',division:'',kind:'lecture',count:'3'});draw()};
el('extract').onclick=()=>run(async()=>{
 if(rows.length&&!confirm('Replace the current preview rows?'))return;
 fromSheet=false;rows=[];draw();const id=version;reading=true;mode();state("Reading assignments… Nothing saved.");
 const text=el('source').value, structured=el('mode').value==='rows';
 const key=JSON.stringify([text,structured,term,el('badge').textContent]);
 if(key!==retrySource){completed=[];retrySource=key}
 try{
  const sections=structured?[text]:(await request('smart/plan',{text})).sections;
  if(!sections.length)throw Error('Enter academic data first.');
  for(let i=completed.length;i<sections.length;i++){
   if(id!==version)return;
   const label='Section '+(i+1)+' of '+sections.length;
   state('Reading '+label+'… Nothing saved.');el('extract').textContent=label+'…';
   try{
    const result=await request('smart/extract',{text:sections[i],structured});
    if(id!==version)return;
    completed.push(result);
   }catch(e){throw Error('Not ready. '+completed.length+' of '+sections.length+' sections read. Nothing saved. '+e.message+' Select Read data to resume.')}
  }
  if(id!==version)return;
  const preview=completed.flatMap(x=>x.rows);
  if(preview.length>300)throw Error('Read up to 300 assignments at once.');
  rows=preview;draw();el('title').scrollIntoView();
  state('Ready for review · '+rows.length+' rows. Compare with your document, then select Validate rows. Nothing saved.');
  message(rows.length+' rows read '+(completed.every(x=>x.direct)?'without AI':'with local Qwen assistance')+'. Check each row before saving.');
  completed=[];
 }finally{reading=false;mode()}
});
el('validate').onclick=()=>run(async()=>{
 invalidate();const id=version;
 el('grid').querySelectorAll('.error').forEach(n=>{n.closest('tr').style.background='';n.remove()});
 let data;
 try{data=await request('smart/preview',payload())}
 catch(e){
  if(id!==version)return;
  const match=e.message.match(/^Row (\d+) /);
  const tr=match&&el('grid').querySelector('table')?.rows[Number(match[1])];
  if(tr){
   tr.style.background='#fff0e0';
   tr.scrollIntoView({block:'center'});
   const notice=document.createElement('div');
   notice.className='error';notice.textContent=e.message;
   tr.cells[0].append(notice);
   tr.addEventListener('input',()=>{notice.remove();tr.style.background=''}, {once:true});
  }
  throw Error('Not ready to save. '+e.message);
 }
 if(id!==version)return;
 for(const text of data.messages){const li=document.createElement('li');li.textContent=text;el('changes').append(li)}
 state('Validation passed. Review the changes below before confirming.');message('Validation passed. Review the changes below. Nothing has been saved.');
 el('confirm').hidden=false;
});
el('agree').onchange=()=>{state(el('agree').checked?'Ready to save. Select Back up & import.':'Review changes and confirm.');el('save').disabled=!el('agree').checked};
el('save').onclick=()=>run(async()=>{
 if(!el('agree').checked||el('confirm').hidden)return;
 const body={...payload(),confirm:true};invalidate();
 const data=await request('smart/commit',body);
 revision=data.revision;rows=[];if(fromSheet)draft.clear();fromSheet=false;draw();
 el('sheet-body').replaceChildren();sheetCount();
 el('sheet-info').textContent='Imported. Reload to see saved faculty.';
 const updated=await request('config');
 config=updated.configuration;revision=updated.revision;sheetSetup();
 state('Saved '+data.imported+' rows.');message('Imported '+data.imported+' rows. Backup saved in data/backups/'+data.backup);
});
run(async()=>{
 await check();
 const data=await request('config');config=data.configuration;revision=data.revision;
 for(const d of config.departments)el('department').add(new Option(d.name,d.id));
 el('department').value=config.groups[0]?.department_id||config.departments[0]?.id||'';
 el('department').dataset.previous=el('department').value;sheetSetup();el('add').disabled=false;mode();
});

// Drafts are scoped to one department and semester. The standard import review
// remains the only path to validation, backup and commit.
const draft=new Map(),mixedTypes=new Map();
let fromSheet=false;
function invalidateSheet(){
 if(fromSheet){
  rows=[];draw();fromSheet=false;
  state('Faculty selections changed. Review faculty assignments again.');
 }
}
const sessionField={lecture:'lectures',lab:'labs',tutorial:'tutorials'};
const sheetKey=(g,s,k,b)=>JSON.stringify([g.id,s.id,k,b?.id]);
function sheetCount(){
 const list=[...draft.values()], visible=list.filter(x=>x.sem===+el('sheet-sem').value&&(!el('sheet-kind').value||el('sheet-kind').value===x.row.kind));
 el('sheet-count').textContent=list.length+' selected across all semesters · '+visible.length+' shown';
 el('sheet-review').disabled=!list.length||reading;
}
function sheetSetup(){
 const sem=el('sheet-sem'),dept=el('department').value;
 const values=[...new Set(config.groups.filter(g=>g.department_id===dept).map(g=>g.semester))].sort((a,b)=>a-b);
 sem.replaceChildren(...values.map(n=>new Option(['First','Second','Third','Final'][Math.ceil(n/2)-1]+' Year · Semester '+n,n)));
 sheetRender();
}
function sheetRender(){
 const sem=+el('sheet-sem').value, dept=el('department').value;
 const match=x=>x.semester===sem&&x.department_id===dept;
 const groups=config.groups.filter(match).sort((a,b)=>a.division.localeCompare(b.division));
 const subjects=config.subjects.filter(match);
 const host=el('sheet-body');
 host.replaceChildren();
 const sorted=[...config.teachers].sort((a,b)=>a.name.localeCompare(b.name));
 const batches=groups.map(g=>config.batches.filter(b=>b.group_id===g.id).sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true})));
 const teachers=new Map(sorted.map(t=>[t.id,t]));
 const label=t=>[t.short_code,t.name].filter(Boolean).join(' · ');
 const put=(parent,tag,text)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n};
 const counts={lecture:0,lab:0,tutorial:0};
 let missing=false;
 for(const kind of Object.keys(counts)){
  if(el('sheet-kind').value&&el('sheet-kind').value!==kind)continue;
  const field=sessionField[kind],theory=kind==='lecture';
  const items=subjects.filter(s=>{
   const assigned=config.offerings.filter(o=>o.subject_id===s.id);
   if(assigned.some(o=>o[field]))return true;
   if(s.course_type==='mixed'){
    if(theory)return true;
    if(assigned.some(o=>o.labs||o.tutorials))return false;
    return (mixedTypes.get(s.id)||'lab')===kind;
   }
   return s.course_type===(theory?'theory':kind);
  });
  if(!items.length)continue;
  put(host,'h3',{lecture:'Theory lectures',lab:'Practical / Laboratory',tutorial:'Tutorials'}[kind]);
  const wrap=put(host,'div','');wrap.className='sheet-scroll';
  const table=put(wrap,'table',''),head=table.createTHead().insertRow();
  for(const name of ['Subject name','Subject code','Weekly',...groups.map(g=>'Division '+g.division)])put(head,'th',name);
  const body=table.createTBody();
  for(const s of items){
   const tr=body.insertRow();
   const subjectCell=tr.insertCell();subjectCell.textContent=s.name;tr.insertCell().textContent=s.code;
   if(!theory&&s.course_type==='mixed'&&!config.offerings.some(o=>o.subject_id===s.id&&(o.labs||o.tutorials))){
    const type=put(subjectCell,'select','');
    type.setAttribute('aria-label',s.code+' batch type');
    type.add(new Option('Lab','lab'));type.add(new Option('Tutorial','tutorial'));type.value=kind;
    type.onchange=()=>{
     if([...draft.values()].some(x=>x.subject===s.id&&x.row.kind===kind)){
      type.value=kind;el('sheet-error').textContent='Clear the batch selections for this subject before changing its type.';return;
     }
     mixedTypes.set(s.id,type.value);el('sheet-kind').value='';sheetRender();
    };
   }
   const freq=put(tr.insertCell(),'input','');
   freq.type='number';freq.min=1;freq.max=40;freq.setAttribute('aria-label',s.code+' weekly '+kind+' sessions');
   const slots=theory?config.settings.lecture_slots:kind==='lab'?config.settings.lab_slots:1;
   const hours=slots*config.settings.period_minutes/60;
   const standard=s.course_type==='mixed'&&!theory?1:s.weekly_hours/hours;
   const first=[...draft.values()].find(x=>x.subject===s.id&&x.row.kind===kind);
   freq.value=first?.row.count??(Number.isInteger(standard)?standard:'');
   freq.required=true;
   const keys=[];
   freq.oninput=()=>{invalidateSheet();for(const key of keys)if(draft.has(key))draft.get(key).row.count=freq.value};
   for(const [i,g] of groups.entries()){
    const cell=tr.insertCell();
    const existing=config.offerings.filter(o=>o.subject_id===s.id&&o.group_id===g.id&&o[field]);
    const targets=theory?[null]:batches[i];
    if(!targets.length){cell.textContent='Add lab batches first';missing=true}
    for(const b of targets){
     const key=sheetKey(g,s,kind,b);keys.push(key);
     const line=put(cell,'label',b?b.name:'');
     const saved=existing.filter(o=>!o.batch_id||o.batch_id===b?.id);
     if(saved.length){
      put(line,'span',saved.map(o=>{const t=teachers.get(o.teacher_id);return (t?.short_code||t?.name||'Assigned')+' × '+o[field]}).join(', ')+' · saved');
      continue;
     }
     counts[kind]++;
     const picker=put(line,'select','');
     picker.setAttribute('aria-label',[s.code,kind,b?.name||g.division].join(' '));
     picker.add(new Option('Select professor',''));
     for(const t of sorted)if(kind!=='lab'||t.lab_eligible)picker.add(new Option(label(t),t.id));
     picker.value=draft.get(key)?.teacher||'';
     picker.onchange=()=>{
      invalidateSheet();
      const t=teachers.get(picker.value);
      if(!t)draft.delete(key);
      else draft.set(key,{teacher:t.id,sem,subject:s.id,row:{
       year:['FE','SE','TE','BE'][Math.ceil(sem/2)-1],division:g.division,batch:b?.name||'',kind,
       subject:s.name,code:s.code,faculty:t.name,count:freq.value}});
      sheetCount();
     };
    }
   }
   freq.disabled=!keys.some(key=>draft.has(key))&&!tr.querySelector('select');
  }
 }
 el('sheet-info').textContent=!groups.length?'Add divisions for this department first.':!host.children.length?'No matching subjects. Add them in Subjects & courses.':
  Object.values(counts).reduce((a,b)=>a+b,0)+' open assignments. Weekly counts are sessions. Check mixed subjects and any blank counts.'+(missing?' Some divisions need batches.':'');
 sheetCount();
}
el('sheet-kind').onchange=el('sheet-sem').onchange=sheetRender;
el('sheet-review').onclick=()=>{
 const list=[...draft.values()];
 if(!list.length||reading)return;
 if(list.some(x=>!/^([1-9]|[1-3][0-9]|40)$/.test(x.row.count))){
  el('sheet-error').textContent='Enter weekly sessions from 1 to 40 for '+list.filter(x=>!Number.isInteger(+x.row.count)||+x.row.count<1||+x.row.count>40).map(x=>x.row.code).join(', ');return;
 }
 if(list.length>300){el('sheet-error').textContent='Review up to 300 assignments at once.';return}
 if(rows.length&&!confirm('Replace the previous preview with these selections?'))return;
 el('sheet-error').textContent='';
 fromSheet=true;rows=list.map(x=>({...x.row}));draw();
 el('title').scrollIntoView();
};

function draftKey(){return JSON.stringify(['faculty-grid',term,el('department').value])}
el('save-draft').onclick=()=>run(async()=>{
 if(!draft.size)throw Error('Select at least one professor first.');
 localStorage.setItem(draftKey(),JSON.stringify({revision,draft:[...draft],mixed:[...mixedTypes]}));
 state('Draft stored on this browser for the current department and term. No assignments imported.');
});
el('clear-draft').onclick=()=>{
 if(confirm('Delete the saved draft for this term and department? Current selections stay visible.')){
  localStorage.removeItem(draftKey());state('Browser draft deleted.');
 }
};
el('resume-draft').onclick=()=>run(async()=>{
 const saved=JSON.parse(localStorage.getItem(draftKey())||'null');
 if(!saved)throw Error('No saved draft in this browser for this department and term.');
 if(saved.revision!==revision)throw Error('Academic data changed. Recheck the assignments before entering them again.');
 if((draft.size||rows.length)&&!confirm('Replace unsaved selections and the current preview?'))return;
 rows=[];fromSheet=false;draw();draft.clear();mixedTypes.clear();
 for(const [k,v] of saved.draft)draft.set(k,v);
 for(const [k,v] of saved.mixed)mixedTypes.set(k,v);
 el('sheet-kind').value='';sheetRender();state('Draft restored. Review before importing.');
});
