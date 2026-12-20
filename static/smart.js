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
function invalidate(){
 version++;
 el('confirm').hidden=true;el('agree').checked=false;el('save').disabled=true;
 el('changes').replaceChildren();message('');
 el('validate').disabled=!rows.length||!config;
 el('length').textContent=el('source').value.length+' / 8,000 characters';
}
function mode(){
 const ai=el('mode').value==='ai';
 el('extract').textContent=ai?'Read with Qwen':'Read structured rows';
 el('extract').disabled=!config||(ai&&!ready);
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
async function run(fn){try{await fn()}catch(e){message(e.message,true)}}
el('retry').onclick=()=>run(check);
el('mode').onchange=mode;
el('department').onchange=()=>{invalidate();warn()};
el('source').oninput=invalidate;
el('file').onchange=()=>run(async()=>{
 if(!el('file').files.length)return;
 const form=new FormData();form.append('file',el('file').files[0]);
 const page=el('pdf-page').value;
 const url='smart/document'+(page&&/\.pdf$/i.test(el('file').files[0].name)?'?page_number='+encodeURIComponent(page):'');
 const doc=await request(url,form);
 el('source').value=doc.text;invalidate();
 if(/\.(png|jpe?g)$/i.test(el('file').files[0].name))message('Review the OCR text carefully before extracting assignments.');

});
el('pdf-page').onchange=()=>el('file').onchange();
el('add').disabled=true;
el('add').onclick=()=>{rows.push({year:'',division:'',kind:'lecture',count:'3'});draw()};
el('extract').onclick=()=>run(async()=>{
 if(rows.length&&!confirm('Replace the current preview rows?'))return;
 invalidate();const id=version;
 el('extract').disabled=true;message('Reading academic data…');
 try{
  const result=await request('smart/extract',{text:el('source').value,structured:el('mode').value==='rows'});
  if(id===version){rows=result.rows;draw();el('title').scrollIntoView()}
 }finally{mode()}
});
el('validate').onclick=()=>run(async()=>{
 invalidate();const id=version;
 const data=await request('smart/preview',payload());
 if(id!==version)return;
 for(const text of data.messages){const li=document.createElement('li');li.textContent=text;el('changes').append(li)}
 message('Review the changes below. Nothing has been saved.');
 el('confirm').hidden=false;
});
el('agree').onchange=()=>{el('save').disabled=!el('agree').checked};
el('save').onclick=()=>run(async()=>{
 if(!el('agree').checked||el('confirm').hidden)return;
 const body={...payload(),confirm:true};invalidate();
 const data=await request('smart/commit',body);
 revision=data.revision;rows=[];draw();
 message('Imported '+data.imported+' rows. Backup saved in data/backups/'+data.backup);
});
run(async()=>{
 await check();
 const data=await request('config');config=data.configuration;revision=data.revision;
 for(const d of config.departments)el('department').add(new Option(d.name,d.id));
 el('department').value=config.groups[0]?.department_id||config.departments[0]?.id||'';
 el('add').disabled=false;mode();
});
