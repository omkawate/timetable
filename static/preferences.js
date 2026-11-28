'use strict';
async function loadFacultyDetails(){
 const node=document.getElementById('faculty-load-details');if(!node)return;
 const id=document.getElementById('workload-source').value;
 const hours=n=>Number(n.toFixed(2));
 try{
  const report=await api('/api/faculty-workload/breakdown'+(id?'?generation_id='+encodeURIComponent(id):''));
  if(!node.isConnected)return;
  const rows=report.rows.map(t=>{
   const detail=t.details.length?table(['Subject','Division / batch','Type','Weekly calculation','Hours'],t.details.map(d=>cells([
    esc(d.subject)+' · '+esc(d.code),d.scope.map(esc).join(' + '),esc(d.kind),
    d.count+' × '+d.minutes+' min',hours(d.hours)]))):'No teaching sessions in this source.';
   const edit=id?'':`<button class="button small" data-action="edit-faculty" data-id="${esc(t.id)}">Edit preferences</button>`;
   return cells([esc(t.name),...['lecture','lab','tutorial','project'].map(k=>hours(t.hours[k])),hours(t.total),t.limit,
    `<details><summary>Show calculation</summary>${detail}<strong>Total: ${hours(t.total)} h/week</strong></details>`+edit]);
  });
  node.innerHTML='<p>'+esc(report.scope)+'</p>'+table(['Faculty','Lectures (h)','Labs (h)','Tutorials (h)','Projects (h)',id?'Scheduled h/week':'Assigned h/week','Weekly limit (h)','Calculation'],rows);
 }catch(e){if(node.isConnected)node.textContent=e.message;}
}
const renderBeforePreferences=render;
render=function(){renderBeforePreferences();loadFacultyDetails();
};
const actionBeforePreferences=action;
action=async function(name,node){if(name!=='reset-data')return actionBeforePreferences(name,node);
 openModal('Delete all data','Start a new semester',`<form id="modal-form"><div class="modal-body"><p>This clears faculty, subjects, assignments, divisions, batches, rooms and elective sets. College timings are retained. A backup is saved automatically in data/backups.</p><p><a href="/api/config.json" class="button">Download academic backup first</a></p><label><input type="checkbox" name="delete_history"> Also delete saved timetable history</label><label class="field">Type DELETE ALL DATA<input name="confirmation" required autocomplete="off"></label></div><div class="form-error" id="form-error"></div><div class="form-actions">${btn('Cancel','close-modal')}<button type="submit" class="button danger">Delete all data</button></div></form>`,async form=>{
 if(form.elements.confirmation.value!=='DELETE ALL DATA')throw Error('Type DELETE ALL DATA exactly to confirm.');
 const result=await api('/api/reset-academic-data',jsonOptions('POST',{revision:state.revision,confirmation:'DELETE ALL DATA',delete_history:form.elements.delete_history.checked}));
 state.config=result.configuration;state.revision=result.revision;state.history=await api('/api/generations');state.generation=null;state.department='';state.target='';state.batch='';state.search='';state.tab='teachers';closeModal();render();toast('Academic data cleared. Backup: '+result.backup);
 });
};
