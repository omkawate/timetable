'use strict';
async function openCombinedElectives(){
 try{
  const blocks=await api('/api/combined-electives');
  const groupNames=ids=>ids.map(id=>{const g=state.config.groups.find(g=>g.id===id);return g?groupName(g):id;}).join(' + ');
  openModal('Combined electives','Applies only to the active academic term, in any odd or even semester.',
   '<div class="modal-body"><p>Each option combines its selected divisions into one lecture. Options run simultaneously with different teachers and classrooms. Keep one matching theory assignment per subject and division, with the same teacher and lecture count across those divisions.</p><button class="button primary" id="add-combined">Add combination</button>'+blocks.map((b,i)=>`<section class="panel panel-body"><strong>${esc(b.name)}</strong><p>${esc(groupNames(b.group_ids))}</p><p>${b.options.map(o=>esc(state.config.subjects.find(s=>s.id===o.subject_id)?.code||o.subject_id)+' · '+o.students+' students').join(' / ')}</p><button class="button" data-combined-edit="${i}">Edit</button> <button class="button danger" data-combined-delete="${i}">Remove</button></section>`).join('')+(!blocks.length?'<p>No combined electives in this term.</p>':'')+'</div>');
  document.getElementById('add-combined').onclick=()=>editCombined(blocks,null);
  document.querySelectorAll('[data-combined-edit]').forEach(b=>b.onclick=()=>editCombined(blocks,Number(b.dataset.combinedEdit)));
  document.querySelectorAll('[data-combined-delete]').forEach(b=>b.onclick=async()=>{
   const index=Number(b.dataset.combinedDelete);
   if(!confirm('Remove '+blocks[index].name+'? Its subjects and assignments will remain.'))return;
   try{await saveCombined(blocks.filter((_,i)=>i!==index));await openCombinedElectives();}catch(e){toast(e.message);}
  });
 }catch(e){toast(e.message);}
}
async function saveCombined(blocks){
 const next=structuredClone(state.config);
 next.settings.combined_electives=blocks;
 next.settings.combined_elective_students={};
 await saveConfig(next);
}
function editCombined(blocks,index){
 const current=index===null?{name:'',group_ids:[],options:[]}:blocks[index];
 const first=state.config.groups.find(g=>current.group_ids.includes(g.id));
 const scopes=[...new Map(state.config.groups.map(g=>[g.department_id+'|'+g.semester,[g.department_id+'|'+g.semester,(departmentOf(g.department_id)?.code||g.department_id)+' · '+years[g.semester]+' · Sem '+g.semester]])).values()];
 if(!scopes.length){toast('Add divisions and subjects in this term first.');return;}
 openModal(index===null?'Add combined electives':'Edit combined electives','Select divisions and at least two subjects from one department and semester.',
  '<form id="modal-form"><div class="modal-body">'+inputField('name','Combination name',current.name,'text','required maxlength="100" placeholder="e.g. Department electives"')+selectField('scope','Department / semester',scopes,first?first.department_id+'|'+first.semester:scopes[0][0])+'<div id="combined-fields"></div><p>Option student counts must total the selected divisions’ strength. Changing this setup affects future generations; saved timetables remain unchanged.</p></div><div id="form-error" class="form-error"></div><div class="form-actions"><button type="button" class="button" id="back-combined">Back</button><button type="submit" class="button primary">Save combination</button></div></form>',async form=>{
   const fd=new FormData(form),subjectIds=fd.getAll('combined_subject');
   const updated={id:current.id||('combo-'+crypto.randomUUID()),name:form.elements.name.value.trim(),group_ids:fd.getAll('combined_group'),options:subjectIds.map(id=>({subject_id:id,students:Number(form.elements['students-'+id].value)}))};
   const next=blocks.slice();if(index===null)next.push(updated);else next[index]=updated;
   await saveCombined(next);await openCombinedElectives();
  });
 const form=document.getElementById('modal-form');
 function draw(){
  const [dept,semester]=form.elements.scope.value.split('|');
  const groups=state.config.groups.filter(g=>g.department_id===dept&&g.semester===Number(semester));
  const subjects=state.config.subjects.filter(s=>s.department_id===dept&&s.semester===Number(semester));
  document.getElementById('combined-fields').innerHTML='<h3>Divisions</h3>'+groups.map(g=>`<label class="checkbox-field"><input type="checkbox" name="combined_group" value="${esc(g.id)}" ${current.group_ids.includes(g.id)?'checked':''}>${esc(g.division)} · ${g.strength} students</label>`).join('')+'<h3>Subject options and combined student counts</h3>'+subjects.map(s=>{const opt=current.options.find(o=>o.subject_id===s.id);return `<div class="field"><label><input type="checkbox" name="combined_subject" value="${esc(s.id)}" ${opt?'checked':''}> ${esc(s.code)} · ${esc(s.name)}</label><input aria-label="${esc(s.code)} combined students" name="students-${esc(s.id)}" type="number" min="1" max="2000" value="${opt?.students||''}" placeholder="Students taking this option"></div>`;}).join('');
 }
 form.elements.scope.onchange=draw;draw();document.getElementById('back-combined').onclick=()=>openCombinedElectives();
}
