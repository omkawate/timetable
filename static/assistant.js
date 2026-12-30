'use strict';
/* Read-only advice; all actionable room alternatives originate in the local audit. */
const assistantState={generation:'',entry:'',mode:'auto',messages:[],record:null,status:null,busy:false};
const memoryKey='smartsched.conversation.v1';
function rememberChat(){
 const a=assistantState;
 try{
  if(!a.messages.length){localStorage.removeItem(memoryKey);return;}
  const messages=a.messages.slice(-40).map(m=>({...m,text:m.text.startsWith('Checking the meaning')?'Repeat this question to retry the local model.':m.text.replace(/\n\nQwen is preparing an explanation…$/,'').slice(0,16000)+(m.text.length>16000?'\n[Saved preview shortened. Repeat the question for the full report.]':'')}));
  localStorage.setItem(memoryKey,JSON.stringify({generation:a.generation,messages}));
 }catch(e){console.warn('Chat storage unavailable');}
}
try{
 const saved=JSON.parse(localStorage.getItem(memoryKey));
 if(saved&&Array.isArray(saved.messages)&&/^\d*$/.test(saved.generation)){
  assistantState.generation=saved.generation;
  assistantState.messages=saved.messages.filter(m=>['user','assistant'].includes(m.role)&&typeof m.text==='string').slice(-40);
 }
}catch(e){console.warn('Could not restore chat');}
function assistantPage(){
 const draft=sessionStorage.getItem('termDraft');
 if(draft)queueMicrotask(()=>{const box=$('#assistant-question');if(box){box.value=draft;sessionStorage.removeItem('termDraft')}});
 const a=assistantState;
 return pageHeading('TIMETABLE ASSISTANT','Ask about your timetable.','Try “Use 2027-28 Odd”, “Change PS to auto classroom”, “Keep RVB labs by 3:45”, “Show term rules” or “Generate all divisions”. The last 20 exchanges stay in this browser until you clear the conversation.')+`${copilotPanel()}<section class="panel panel-body"><details id="chat-options"><summary>Optional settings and room checks</summary><div class="form-grid"><div class="field"><label for="assistant-plan">Timetable scope</label><select id="assistant-plan">${optionsHTML([['','Automatic · latest feasible timetable'],...state.history.map(g=>[g.id,`#${g.id} · ${g.name} · ${g.status}`])],a.generation)}</select></div><div class="field"><label for="assistant-session">Session for a room check</label><select id="assistant-session" ${a.generation?'':'disabled'}><option value="">Choose a timetable first</option></select></div><div class="field"><label for="assistant-mode">Assistant mode</label><select id="assistant-mode">${optionsHTML([['auto','Instant checks · Qwen for explanations'],['local','Local checks · no API key'],['qwen','Qwen explanation + local checks']],a.mode)}</select></div></div></details><p id="assistant-status" class="inline-help">Loading assistant status…</p><p class="inline-help" id="assistant-online-note" ${a.mode==='qwen'?'':'hidden'}>Qwen explains the local checks on this computer. Verify its answer against the checks below. No timetable is changed.</p><div class="button-row"><button class="button small" data-action="assistant-example" data-question="Is there a replacement classroom for this session?">Find another room</button><button class="button small" data-action="assistant-example" data-question="Explain conflicts and gaps in these timetables.">Explain conflicts</button><button class="button small" data-action="assistant-example" data-question="How can I reduce classroom changes?">Classroom continuity</button><button class="button small" data-action="assistant-example" data-question="Explain the faculty workload.">Faculty workload</button></div></section><section class="panel panel-body section-spacer"><div id="assistant-messages" class="assistant-messages" aria-live="polite">${a.messages.map(assistantMessage).join('')||'<p class="inline-help">Try “Compare versions 35 and 36”, “Show late labs in all versions” or “Who is free Monday at 11 AM?”</p>'}</div><form id="assistant-form"><div class="field"><label for="assistant-question">Your question</label><button type="button" class="button small" id="dictate">Voice input · offline</button><span id="speech-note" aria-live="polite"></span><textarea id="assistant-question" rows="3" maxlength="1500" required placeholder="Ask about any version or compare saved plans…"></textarea></div><div class="form-error" id="assistant-error" role="alert"></div><div class="button-row section-spacer"><button class="button primary" type="submit" ${a.busy?'disabled':''}>${a.busy?'Checking…':'Ask assistant'}</button><button class="button" type="button" data-action="assistant-clear">Clear conversation</button></div></form></section>`;
}
function assistantMessage(m){
 return `<article class="assistant-message ${m.role}"><strong>${m.role==='user'?'You':m.mode==='qwen'?'Qwen explanation':'Local timetable checks'}</strong>${m.scope?`<small>${esc(m.scope)}</small>`:''}<div class="assistant-answer">${esc(m.text)}</div>${m.error?`<p class="form-error">${esc(m.error)}</p>`:''}${m.local?`<details><summary>Verified local checks</summary><div class="assistant-answer">${esc(m.local)}</div></details>`:''}</article>`;
}
async function loadAssistant(){
 try{
  assistantState.status=await api('/api/assistant/status');
  if(state.page!=='assistant')return;
  const s=assistantState.status;
  $('#assistant-status').textContent=s.busy?'Qwen is busy. Verified checks are still available.':s.qwen_available?'Checks run locally. Start with “Explain” or “Why” to add a Qwen explanation.':'Local checks ready. Run Download Qwen.cmd to enable Qwen.';
  if($('#chat-options')?.open)await loadAssistantSessions();
 }catch(e){if($('#assistant-status'))$('#assistant-status').textContent=e.message;}
}
document.addEventListener('toggle',event=>{
 if(event.target.id==='chat-options'&&event.target.open)loadAssistantSessions().catch(e=>{$('#assistant-error').textContent=e.message;});
},true);
async function loadAssistantSessions(){
 const a=assistantState,id=a.generation;
 a.record=null;
 const select=$('#assistant-session');if(!select)return;
 select.disabled=true;
 if(!id){select.innerHTML='<option value="">Select one timetable for a session check</option>';return;}
 select.innerHTML='<option value="">Loading sessions…</option>';
 const record=await api('/api/generations/'+id);
 if(state.page!=='assistant'||a.generation!==id)return;
 a.record=record;const m=maps(record.config),meta=record.meta;
 select.innerHTML=optionsHTML([['','Whole timetable summary'],...record.result.entries.map((e,i)=>[i,`${meta.days[e.day]} ${meta.periods[e.slot][0]} · ${groupName(m.groups[e.group_id],record.config)} · ${m.subjects[e.subject_id].code}${e.batch_id?' · '+m.batches[e.batch_id].name:''} · ${m.rooms[e.room_id]?.name||'Independent project'}`])],a.entry);
 select.disabled=record.result.status!=='feasible';
}
const actionBeforeAssistant=action;
action=async function(name,node){
 if(name==='assistant-example'){$('#assistant-question').value=node.dataset.question;$('#assistant-question').focus();return;}
 if(name==='assistant-clear'){if(assistantState.busy)return;assistantState.messages=[];assistantState.generation='';assistantState.entry='';rememberChat();render();return;}
 return actionBeforeAssistant(name,node);
};
document.addEventListener('change',async event=>{
 try{
  if(event.target.id==='assistant-plan'){assistantState.generation=event.target.value;assistantState.entry='';rememberChat();await loadAssistantSessions();}
  if(event.target.id==='assistant-session')assistantState.entry=event.target.value;
  if(event.target.id==='assistant-mode'){assistantState.mode=event.target.value;$('#assistant-online-note').hidden=event.target.value!=='qwen';}
 }catch(e){if($('#assistant-error'))$('#assistant-error').textContent=e.message;}
});
document.addEventListener('submit',async event=>{
 if(event.target.id!=='assistant-form')return;
 event.preventDefault();const a=assistantState;if(a.busy)return;
 let question=$('#assistant-question').value.trim();
 try{if(await schedulingCommand(question))return}
 catch(error){$('#assistant-error').textContent=error.message;return}
 if(/\b(?:tomorrow|today)\b/i.test(question)){
  const now=new Date();
  if(/\btomorrow\b/i.test(question))now.setDate(now.getDate()+1);
  question=question.replace(/\b(?:tomorrow|today)\b/ig,now.toLocaleDateString('en-US',{weekday:'long'}));
 }
 if(/\b(?:move|shift|reschedule)\b/i.test(question)&&/\b(?:to|onto) (?:mon|tue|wed|thu|fri|sat|sun)/i.test(question)){
  location.href='/static/studio.html?request='+encodeURIComponent(question)+'&id='+encodeURIComponent(a.generation||state.history.find(g=>g.status==='feasible')?.id||'');return;
 }if(!question)return;
 const latest=state.history.find(g=>g.status==='feasible');
 const id=(/\blatest\b/i.test(question)?latest?.id:a.generation)||latest?.id;
 if(copilot.busy)return;
 if(wantsRepair(question)){await previewCopilot(question,id);return;}
 let scope=id?'Timetable #'+id:'Saved timetables';
 const history=a.messages.filter(m=>!m.failed&&!m.error&&(m.role==='user'||m.scope===scope)).slice(-6).map(m=>({role:m.role,content:(m.resolved||m.text).slice(0,900)}));
 const explain=a.mode==='qwen'||(a.mode==='auto'&&a.status?.qwen_available&&/^(explain|why|how can|suggest|describe|hello|hi\b)/i.test(question));
 const payload={question,history,mode:'local',generation_id:id?Number(id):null,entry_index:a.entry!==''?Number(a.entry):null};
 const message={role:'user',text:question,scope};a.messages.push(message);a.busy=true;
 const button=event.target.querySelector('[type="submit"]');button.disabled=true;button.textContent='Checking…';$('#assistant-error').textContent='';
 try{
  const response=await api('/api/assistant/ask',jsonOptions('POST',payload));
  if(response.versions?.length){
   const ids=response.versions;
   scope=ids.length===1?'Timetable #'+ids[0]:ids.length+' saved versions';
   message.scope=scope;
   if(ids.length===1&&String(ids[0])!==String(a.generation)){a.generation=String(ids[0]);a.entry='';}
  }
  message.resolved=response.facts?.resolved_question||question;
  const reply={role:'assistant',scope,mode:'local',text:response.answer};
  a.messages.push(reply);
  if(response.facts.needs_interpretation&&a.mode!=='local'&&a.status?.qwen_available&&response.versions.length===1){
   reply.text='Checking the meaning of your question with offline Qwen…';
   api('/api/assistant/interpret',jsonOptions('POST',{...payload,generation_id:response.versions[0]})).then(result=>{
     if(result.resolved)message.resolved=result.resolved;
     reply.text=(result.resolved?'Checked “'+result.resolved+'”\n\n':'')+result.answer;
   }).catch(e=>{reply.text='Try including a faculty code, weekday or session type.';reply.error=e.message;}).finally(()=>{
    const i=a.messages.indexOf(reply);
    if(i<0)return;
    rememberChat();
    const node=$('#assistant-messages')?.children[i];
    if(node)node.outerHTML=assistantMessage(reply);
   });
  }else if(explain&&response.answer.length<=8000){
   const verified=reply.text;
   reply.text+='\n\nQwen is preparing an explanation…';
   const target=response.versions?.length===1?response.versions[0]:payload.generation_id;
   const request={...payload,mode:'qwen',explain:true,generation_id:target,
    history:target===payload.generation_id?history:[],question:message.resolved.slice(0,1500),entry_index:target===payload.generation_id?payload.entry_index:null};
   api('/api/assistant/ask',jsonOptions('POST',request)).then(result=>{
    reply.text=verified;
    if(result.mode==='qwen'&&result.local_answer===verified){
     reply.text+='\n\nQwen explanation\n'+result.answer;
    }else if(result.online_error)reply.error=result.online_error;
   }).catch(e=>{reply.text=verified;reply.error=e.message;}).finally(()=>{
    const index=a.messages.indexOf(reply);
    const el=$('#assistant-messages')?.children[index];
    if(index>=0)rememberChat();
    if(index>=0&&el&&state.page==='assistant')el.outerHTML=assistantMessage(reply);
   });
  }
 }catch(e){message.failed=true;a.messages.push({role:'assistant',scope,mode:'local',text:'The request could not be completed.',error:e.message});}
 finally{a.busy=false;rememberChat();if(state.page==='assistant'){render();const box=$('#assistant-messages');box.scrollTop=box.scrollHeight;$('#assistant-question').focus();}}
});

document.addEventListener('keydown',event=>{
 if(event.target.id==='assistant-question'&&event.key==='Enter'&&!event.shiftKey&&!event.isComposing){
  event.preventDefault();event.target.form.requestSubmit();
 }
});

document.addEventListener('click',async e=>{
 if(e.target.id!=='dictate')return;
 const note=$('#speech-note'), Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 try{
  if(!Speech||!('processLocally' in Speech.prototype)||!Speech.available)throw Error('Local speech recognition is unavailable in this browser. Type your question instead.');
  const language=await Speech.available({langs:['en-US'],processLocally:true});
  if(language!=='available')throw Error('An installed English (US) offline speech pack is required.');
  const mic=new Speech();mic.lang='en-US';mic.processLocally=true;
  mic.onresult=ev=>{const box=$('#assistant-question');if(box){box.value=ev.results[0][0].transcript;box.focus();}note.textContent='Review before sending.';};
  mic.onerror=ev=>note.textContent='Microphone error — '+ev.error;
  mic.onend=()=>{if(note.textContent==='Listening…')note.textContent='Stopped.';};
  mic.start();note.textContent='Listening…';
 }catch(error){note.textContent=error.message;}
});
// Only recognized local commands can propose scheduling changes.
async function schedulingCommand(question){
 const q=question.trim().replace(/[.?!]+$/,'').replace(/autoclasrrom/ig,'auto classroom');
 const copy=q.match(/^copy (20\d\d)[–-](\d{2}|\d{4}) (odd|even)(?: to (20\d\d)[–-](\d{2}|\d{4}) (odd|even))?$/i);
 const replacement=q.match(/^replace (\w+) with (\w+)(?: for (SE|TE|BE)[ -]([A-Z])(?: (labs?|lectures?|practicals?))?(?: only)?)?$/i);
 const closure=q.match(/(?:remove|close|block) (?:class)?room (\d+)/i);
 if(copy||replacement||closure||/^(check completeness|show missing assignments|show room usage|show alternatives)$/i.test(q)){
  const args=new URLSearchParams();
  let page='Assignments';
  if(copy){
   function label(i){
    const y=Number(copy[i]);
    if(!String(y+1).endsWith(copy[i+1]))throw Error('Check academic year.');
    return y+'–'+(y+1)+' · '+(/odd/i.test(copy[i+2])?'Odd':'Even');
   }
   if(copy[4]&&(await api('/api/academic-terms')).active!==label(4))throw Error('Open '+label(4)+' first, then repeat your copy request.');
   args.set('source',label(1));
  }else if(replacement){
   for(const [i,k] of ['old','new','year','division','kind'].entries())if(replacement[i+1])args.set(k,replacement[i+1].toUpperCase());
  }else if(closure){page='Simulation';args.set('room',closure[1])}
  else if(/alternatives/i.test(q)){location.href='/static/studio.html?alternatives=1';return true}
  else page=/room/i.test(q)?'Rooms':'Rules';
  location.href='/static/plan.html?'+args+'#'+page;return true;
 }
 const term=q.match(/\b(20\d\d)\s*[-–/]\s*(\d{4}|\d{2})\s*(?:·\s*)?(odd|even)\b/i);
 const command=q.replace(term?.[0]||'','').replace(/^(?:please\s+)?(?:for|in|use|open|switch to)\s*[,.:]?\s*/i,'').trim();
 const generate=/^generate (?:all|every) (?:divisions?|divs?)$/i.test(command);
 const lock=command.match(/^(?:keep|lock) (SE|TE|BE)(?: unchanged| fixed)?$/i);
 const early=command.match(/^(?:keep|finish|set|remove) ([a-z0-9]+)(?:'s)? labs? (?:before|by) (?:3:45\s*(?:pm)?|15:45)$/i);
 const rooms=command.match(/^(?:change|shift|move|set|assign) (.+?)(?: labs?)? (?:to|in) (?:an? |the )?(?:(?:auto(?:matic)?|any|free)\s*)?class?ro{1,2}ms?$/i);
 const strict=/^(?:keep all labs (?:within|inside) faculty (?:hours|timings?)|enforce strict lab hours|allow lab overtime)$/i.test(command);
 const project=/^(?:keep|set|reserve) (?:friday (?:afternoon|second half) for (?:te|third year) (?:mini )?projects?|(?:te|third year) (?:mini )?projects? (?:on )?friday (?:afternoon|second half))$/i.test(command);
 const reset=/^reset (?:term|scheduling) rules$/i.test(command);
 const rules=/^show (?:term|scheduling) rules$/i.test(command);
 if(!(generate||lock||early||rooms||strict||project||reset||rules||(term&&!command)))return false;
 const data=await api('/api/academic-terms');
 if(term){
  const year=Number(term[1]),end=year+1;
  if(!String(end).endsWith(term[2]))throw Error('Enter consecutive academic years.');
  const season=term[3].toLowerCase()==='odd'?'Odd':'Even';
  const label=year+'–'+end+' · '+season;
  if(label!==data.active){
   if(!confirm((data.names.includes(label)?'Open ':'Create an empty term and open ')+label+'?'+(command?' Review the instruction after switching.':'')))return true;
   await api('/api/academic-terms/switch',jsonOptions('POST',{year:year+'–'+end,season,revision:state.revision}));
   sessionStorage.setItem('termDraft',command);
   location.reload();return true;
  }
 }
 const c=structuredClone(state.config),s=c.settings;
 if(generate||lock||project){
  const year=lock?{SE:2,TE:3,BE:4}[lock[1].toUpperCase()]:0;
  const ids=c.groups.filter(g=>Math.ceil(g.semester/2)!==year).map(g=>g.id);
  if(lock&&ids.length===c.groups.length)throw Error('No matching year to lock.');
  if(project&&!c.offerings.some(o=>o.projects===1&&!o.teacher_id&&c.groups.some(g=>g.id===o.group_id&&[5,6].includes(g.semester))))throw Error('Add an independent TE mini project in Academic setup first.');
  generationModal(ids);return true;
 }
 let description='';
 if(rooms){
  const name=rooms[1].toLowerCase();
  const matches=c.subjects.filter(x=>[x.name.toLowerCase(),x.code.toLowerCase()].includes(name)||(name==='ps'&&(/^(professional skills?)( lab)?$/i.test(x.name)||x.code==='2996511')));
  if(matches.length!==1)throw Error('Use a unique subject code from '+data.active+'.');
  const subject=matches[0],n=c.offerings.filter(o=>o.subject_id===subject.id&&o.labs).length;
  if(!n)throw Error('No assigned labs for '+subject.name+' in '+data.active+'.');
  s.practical_classroom_codes=[...new Set([...s.practical_classroom_codes,subject.code])];
  description='Use automatic eligible classrooms for '+n+' '+subject.name+' lab assignments, overriding fixed lab rooms.';
 }else if(early){
  const t=c.teachers.find(t=>t.short_code?.toUpperCase()===early[1].toUpperCase());
  if(!t)throw Error('Unknown faculty code. Check Academic setup.');
  const remove=/^remove/i.test(command);
  s.early_lab_faculty=s.early_lab_faculty.filter(id=>id!==t.id);
  if(!remove)s.early_lab_faculty.push(t.id);
  description=(remove?'Remove':'Require')+' a 3:45 pm lab finish for '+t.name+'.';
 }else if(strict){
  s.strict_lab_hours=!/^allow/i.test(command);
  description=s.strict_lab_hours?'Require all labs inside faculty hours. This may make generation infeasible.':'Restore the usual lab timing allowance.';
 }else if(reset){
  s.strict_lab_hours=false;s.early_lab_faculty=[];s.practical_classroom_codes=[];
  description='Clear extra lab rules. Version 36 defaults still apply when enabled.';
 }else{
  alert(data.active+'\nExtra automatic classrooms: '+(s.practical_classroom_codes.join(', ')||'none')+'\nLabs by 3:45 pm: '+(c.teachers.filter(t=>s.early_lab_faculty.includes(t.id)).map(t=>t.name).join(', ')||'none')+'\nStrict lab hours: '+(s.strict_lab_hours?'yes':'no')+'\nVersion 36 includes automatic PS classrooms and independent four-hour TE projects on Friday afternoon.');
  return true;
 }
 if(confirm(data.active+'\n'+description+'\nSave for future generation? Saved timetables stay unchanged.')){
  if(JSON.stringify(c.settings)!==JSON.stringify(state.config.settings))await saveConfig(c);
  render();toast('Rule saved for '+data.active+'. Generate All Divisions to apply.');
 }
 return true;
}
