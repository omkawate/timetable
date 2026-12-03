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
   return cells([esc(t.name),...['lecture','lab','tutorial','project'].map(k=>hours(t.hours[k])),hours(t.total),
    `<details><summary>Show calculation</summary>${detail}<strong>Total: ${hours(t.total)} h/week</strong></details>`+edit]);
  });
  node.innerHTML='<p>'+esc(report.scope)+'</p>'+table(['Faculty','Lectures (h)','Labs (h)','Tutorials (h)','Projects (h)',id?'Scheduled h/week':'Assigned h/week','Calculation'],rows);
 }catch(e){if(node.isConnected)node.textContent=e.message;}
}
const renderBeforePreferences=render;
render=function(){renderBeforePreferences();loadFacultyDetails();
};
const actionBeforePreferences=action;
action=async function(name,node){if(name!=='reset-data')return actionBeforePreferences(name,node);
 openModal('Clear active term','Shared resources and other terms are retained',`<form id="modal-form"><div class="modal-body"><p>This clears subjects, assignments and elective sets in the active term. Faculty, divisions, batches, rooms and other terms are retained. A backup is saved automatically in data/backups.</p><p><a href="/api/config.json" class="button">Download academic backup first</a></p><label><input type="checkbox" name="delete_history"> Also delete this term’s saved timetable history</label><label class="field">Type DELETE ALL DATA<input name="confirmation" required autocomplete="off"></label></div><div class="form-error" id="form-error"></div><div class="form-actions">${btn('Cancel','close-modal')}<button type="submit" class="button danger">Clear active term</button></div></form>`,async form=>{
 if(form.elements.confirmation.value!=='DELETE ALL DATA')throw Error('Type DELETE ALL DATA exactly to confirm.');
 const result=await api('/api/reset-academic-data',jsonOptions('POST',{revision:state.revision,confirmation:'DELETE ALL DATA',delete_history:form.elements.delete_history.checked}));
 state.config=result.configuration;state.revision=result.revision;state.history=await api('/api/generations');state.generation=null;state.department='';state.target='';state.batch='';state.search='';state.tab='teachers';closeModal();render();toast('Academic data cleared. Backup: '+result.backup);
 });
};

const renderBeforeTerms=render;
render=function(){
 renderBeforeTerms();
 const main=document.getElementById('main'),bar=document.createElement('div');
 bar.className='toolbar';main.prepend(bar);
 api('/api/academic-terms').then(data=>{
  if(!bar.isConnected)return;
  bar.innerHTML='<strong>Academic term: '+esc(data.active)+'</strong><button class="button" id="choose-term">Switch / add term</button><button class="button" id="combined-electives">Combined electives</button>';
  bar.querySelector('#combined-electives').onclick=()=>openCombinedElectives();
  bar.querySelector('button').onclick=()=>{
   openModal('Academic year and semester','Faculty, divisions, batches and rooms are shared. Subjects and assignments belong to each term.',
    '<form id="modal-form"><div class="modal-body">'+
    selectField('saved_term','Saved academic year / semester',[...data.names.map(name=>[name,name]),['new','Add a new term']],data.active)+
    inputField('year','Academic year',data.active.split(' · ')[0],'text','required placeholder="2026–2027"')+
    selectField('season','Semester',[['Odd','Odd'],['Even','Even']],data.active.split(' · ')[1])+
    '<p>Open term switches to or creates the year/semester entered above. Save changes renames the selected saved term.</p></div><div class="form-error" id="form-error"></div><div class="form-actions"><button class="button" type="button" id="rename-term">Save changes to selected term</button><button class="button danger" type="button" id="delete-term">Delete selected term</button><button class="button primary" type="submit">Open term</button></div></form>',async form=>{
     await api('/api/academic-terms/switch',jsonOptions('POST',{year:form.elements.year.value.trim().replace('-', '–'),season:form.elements.season.value,revision:state.revision}));
     location.reload();
    });
   const form=document.getElementById('modal-form');
   form.elements.saved_term.onchange=()=>{
    const selected=form.elements.saved_term.value;
    if(selected==='new'){form.elements.year.focus();return;}
    const [year,season]=selected.split(' · ');
    form.elements.year.value=year;form.elements.season.value=season;
   };
   const manageTerm=async(remove)=>{
    const name=form.elements.saved_term.value;
    if(name==='new'){document.getElementById('form-error').textContent='Select a saved term first.';return;}
    if(remove&&!confirm('Delete '+name+' and its subjects, assignments and combined electives? Shared resources are retained.'))return;
    try{
     await api('/api/academic-terms/manage',jsonOptions('POST',{name,year:form.elements.year.value.trim().replace('-', '–'),season:form.elements.season.value,revision:state.revision,delete:remove}));
     location.reload();
    }catch(e){document.getElementById('form-error').textContent=e.message;}
   };
   document.getElementById('rename-term').onclick=()=>manageTerm(false);
   document.getElementById('delete-term').onclick=()=>manageTerm(true);
  };
 }).catch(e=>bar.textContent=e.message);
};
