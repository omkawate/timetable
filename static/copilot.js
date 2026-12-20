'use strict';
const copilot={preview:null,busy:false,error:'',saved:null,labsOnly:false};
function copilotPanel(){
 const c=copilot,p=c.preview;
 const summary=(label,a)=>`<p><strong>${label}</strong> · ${a.late} labs outside hours · ${a.conflicts} hard conflicts · ${a.gaps} student gaps · ${a.rooms} classroom changes</p>`;
 const late=a=>a.exceptions.length?`<details><summary>View ${a.late} timing exceptions</summary><ul>${a.exceptions.map(row=>`<li>${esc(row)}</li>`).join('')}</ul></details>`:'';
 return `<section class="panel panel-body section-spacer" id="copilot">
 <div class="button-row"><strong>Timetable Copilot</strong>
 <button class="button small" id="copilot-example" ${c.busy?'disabled':''}>Try a timing repair</button>
 <label><input type="checkbox" id="copilot-labs" ${c.labsOnly?'checked':''} ${c.busy?'disabled':''}> Keep all lectures fixed</label></div>
 <p class="inline-help">Ask to reduce faculty timing exceptions in one version. The original stays unchanged. Review every move before saving a separate draft.</p>
 ${c.busy?'<p role="status">Checking alternative placements and validating the timetable…</p>':''}
 ${c.error?`<p class="form-error">${esc(c.error)}</p>`:''}
 ${p?`<h3>Version #${p.source} · ${esc(p.term)}</h3><p>${esc(p.name)}</p><p>${esc(p.scope)}</p>
 ${summary('Original',p.before)}${late(p.before)}
 ${p.after?`${summary('Proposed draft',p.after)}${late(p.after)}
 <h3>${p.changes.length} changed sessions</h3>
 <div style="overflow:auto;max-height:340px"><table><thead><tr><th>Session</th><th>Original</th><th>Proposed</th></tr></thead>
 <tbody>${p.changes.map(row=>`<tr><td>${esc(row.session)}</td><td>${esc(row.before)}</td><td>${esc(row.after)}</td></tr>`).join('')}</tbody></table></div>`:''}
 <p>${esc(p.note)}</p>
 ${c.saved?`<p role="status">Saved draft #${c.saved.id} in ${esc(c.saved.term)}. Find it under Timetables.</p>`:''}
 <div class="button-row">${p.token&&!c.saved?`<button class="button primary" id="copilot-approve" ${c.busy?'disabled':''}>Approve and save new draft</button>`:''}
 <button class="button" id="copilot-close" ${c.busy?'disabled':''}>${c.saved?'Close':'Dismiss'}</button></div>`:''}</section>`;
}
function repaintCopilot(){
 const node=$('#copilot');
 if(node)node.outerHTML=copilotPanel();
}
function wantsRepair(q){
 return /\b(copilot|resolve|repair|reduce|fix|eliminate|optimise|optimize|improve|generate|propose)\b/i.test(q)&&/\b(timing|timings|exceptions?|late|overtime|copilot)\b/i.test(q);
}
async function previewCopilot(question,id){
 const c=copilot;
 if(c.busy)return;
 Object.assign(c,{busy:true,preview:null,error:'',saved:null});
 repaintCopilot();
 $('#copilot')?.scrollIntoView({block:'center'});
 const a=assistantState;
 try{
  const p=await api('/api/copilot/preview',jsonOptions('POST',{question,generation_id:id?Number(id):null,labs_only:c.labsOnly}));
  c.preview=p;
  const scope='Timetable #'+p.source;
  a.generation=String(p.source);a.entry='';
  a.messages.push({role:'user',scope,text:question},{role:'assistant',scope,text:p.after?
   `Copilot found ${p.changes.length} changes. Timing exceptions drop from ${p.before.late} to ${p.after.late}. Review the proposal above. No draft has been saved yet.`:p.note});
  rememberChat();
 }catch(e){c.error=e.message;}
 finally{c.busy=false;if(state.page==='assistant'){render();$('#copilot')?.scrollIntoView({block:'start'});}}
}
document.addEventListener('change',e=>{if(e.target.id==='copilot-labs')copilot.labsOnly=e.target.checked;});
document.addEventListener('click',async e=>{
 const c=copilot;
 if(c.busy)return;
 if(e.target.id==='copilot-example'){
  const id=assistantState.generation||state.history.find(g=>g.status==='feasible')?.id;
  const box=$('#assistant-question');
  box.value='Take '+(id?'version '+id:'the latest timetable')+', resolve faculty timing exceptions, keep second-year lectures unchanged, preserve Friday projects and generate the best possible alternative.';
  box.focus();
 }
 if(e.target.id==='copilot-close'){c.preview=null;c.error='';repaintCopilot();}
 if(e.target.id==='copilot-approve'&&c.preview?.token&&!c.saved){
  c.busy=true;c.error='';repaintCopilot();
  try{
   c.saved=await api('/api/copilot/'+c.preview.token+'/approve',{method:'POST'});
   state.history=await api('/api/generations');
   state.analyticsCache={};
   const count=$('#schedule-count');if(count)count.textContent=state.history.filter(g=>g.status==='feasible').length;
  }catch(err){c.error=err.message;}
  finally{c.busy=false;repaintCopilot();}
 }
});
