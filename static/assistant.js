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
 const a=assistantState;
 return pageHeading('TIMETABLE ASSISTANT','Ask about your timetable.','Try “Who is free Monday at 10 in v36?” then “Same for v31”. The last 20 exchanges stay in this browser until you clear the conversation.')+`${copilotPanel()}<section class="panel panel-body"><details id="chat-options"><summary>Optional settings and room checks</summary><div class="form-grid"><div class="field"><label for="assistant-plan">Timetable scope</label><select id="assistant-plan">${optionsHTML([['','Automatic · latest feasible timetable'],...state.history.map(g=>[g.id,`#${g.id} · ${g.name} · ${g.status}`])],a.generation)}</select></div><div class="field"><label for="assistant-session">Session for a room check</label><select id="assistant-session" ${a.generation?'':'disabled'}><option value="">Choose a timetable first</option></select></div><div class="field"><label for="assistant-mode">Assistant mode</label><select id="assistant-mode">${optionsHTML([['auto','Instant checks · Qwen for explanations'],['local','Local checks · no API key'],['qwen','Qwen explanation + local checks']],a.mode)}</select></div></div></details><p id="assistant-status" class="inline-help">Loading assistant status…</p><p class="inline-help" id="assistant-online-note" ${a.mode==='qwen'?'':'hidden'}>Qwen explains the local checks on this computer. Verify its answer against the checks below. No timetable is changed.</p><div class="button-row"><button class="button small" data-action="assistant-example" data-question="Is there a replacement classroom for this session?">Find another room</button><button class="button small" data-action="assistant-example" data-question="Explain conflicts and gaps in these timetables.">Explain conflicts</button><button class="button small" data-action="assistant-example" data-question="How can I reduce classroom changes?">Classroom continuity</button><button class="button small" data-action="assistant-example" data-question="Explain the faculty workload.">Faculty workload</button></div></section><section class="panel panel-body section-spacer"><div id="assistant-messages" class="assistant-messages" aria-live="polite">${a.messages.map(assistantMessage).join('')||'<p class="inline-help">Try “Compare versions 35 and 36”, “Show late labs in all versions” or “Who is free Monday at 11 AM?”</p>'}</div><form id="assistant-form"><div class="field"><label for="assistant-question">Your question</label><button type="button" class="button small" id="dictate">Voice input · offline</button><span id="speech-note" aria-live="polite"></span><textarea id="assistant-question" rows="3" maxlength="1500" required placeholder="Ask about any version or compare saved plans…"></textarea></div><div class="form-error" id="assistant-error" role="alert"></div><div class="button-row section-spacer"><button class="button primary" type="submit" ${a.busy?'disabled':''}>${a.busy?'Checking…':'Ask assistant'}</button><button class="button" type="button" data-action="assistant-clear">Clear conversation</button></div></form></section>`;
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
