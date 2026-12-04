'use strict';
const $ = (s,root=document)=>root.querySelector(s);
const $$ = (s,root=document)=>[...root.querySelectorAll(s)];
const esc = v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
 plus:'M12 5v14M5 12h14',close:'m6 6 12 12M6 18 18 6',check:'m5 12 4 4L19 6',
 search:'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
 calendar:'M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2',
 file:'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h5',
 paperclip:'m21 11-8.8 8.8a6 6 0 0 1-8.5-8.5L12.5 2.5a4 4 0 0 1 5.7 5.7l-8.8 8.8a2 2 0 0 1-2.8-2.8L15 5.8',
 layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',upload:'M12 16V4m-5 5 5-5 5 5M4 16v5h16v-5',
 info:'M12 10v7M12 7h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 user:'M20 21v-2a7 7 0 0 0-14 0v2M17 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 leaf:'M20 3C8 2 2 9 5 16c6 6 15-1 15-13ZM5 20 16 9',building:'M3 21h18M5 21V4h14v17M9 8h1M14 8h1M9 12h1M14 12h1M10 21v-5h4v5',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 activity:'M3 3h18v18H3zM7 8h10M7 12h10M7 16h6',clock:'M12 7v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 image:'M3 3h18v18H3zM3 17l6-6 4 4 3-3 5 5M9 7h.01',
};
const icon=(name)=>`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]||paths.file}"></path></svg>`;
function icons(root=document){$$('[data-icon]',root).forEach(el=>{el.outerHTML=icon(el.dataset.icon);});}
const fmtDate=v=>v?new Intl.DateTimeFormat('pt-BR',{timeZone:'UTC'}).format(new Date(v+'T12:00:00Z')):'—';
const shortDate=v=>fmtDate(v).slice(0,5);
const stamp=v=>new Intl.DateTimeFormat('pt-BR',{dateStyle:'short',timeStyle:'short',timeZone:'America/Sao_Paulo'}).format(new Date(v));
const fmtSize=n=>n>1024*1024?`${(n/1024/1024).toFixed(1)} MB`:`${Math.max(1,Math.round(n/1024))} KB`;
const normalize=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const statusClass=s=>s==='Concluída'?'done':s==='Em andamento'?'in-progress':s==='Com impedimento'?'blocked':'';
const badge=s=>`<span class="status ${statusClass(s)}">${esc(s)}</span>`;
const scenarioLabel={comum:'Comum aos dois cenários',catadores:'A — Catadores',limpeza:'B — Limpeza urbana'};
const state={view:'overview',cycle:1,department:'',status:'',search:'',plan:null,activities:[],records:[],files:[],formKey:null,saving:false};
let toastTimer;
function toast(message,error=false){const t=$('#toast');t.textContent=message;t.classList.toggle('error',error);t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,6000);}
async function api(url,options={}){const r=await fetch(url,options);if(!r.ok){let msg;try{const d=await r.json();msg=typeof d.detail==='string'?d.detail:'Confira os campos e tente novamente.';}catch{msg='Não foi possível acessar o servidor.';}throw new Error(msg);}return r.json();}
function dept(id){return state.plan.departments.find(d=>d.id===id);}
function activity(id){return state.activities.find(a=>a.id===id);}
function actor(id){const d=dept(id);return `<span class="actor-label" style="--actor:${d.color}">${icon(id==='sema'?'leaf':id==='infra'?'building':'layers')}${esc(d.name)}</span>`;}
function empty(title,text,button=false){return `<div class="empty-state"><span class="empty-icon">${icon('file')}</span><h3>${esc(title)}</h3><p>${esc(text)}</p>${button?'<button class="button secondary" data-new-record>Novo registro</button>':''}</div>`;}
function initOptions(){
 const deps=state.plan.departments;
 $('#department-filters').innerHTML=`<button class="department-chip selected" data-department="">Todas as áreas</button>`+deps.map(d=>`<button class="department-chip" data-department="${d.id}"><span class="chip-marker" style="color:${d.color}"></span>${esc(d.name)}</button>`).join('');
 for(const s of ['#form-department','#report-department'])for(const d of deps)$(s).insertAdjacentHTML('beforeend',`<option value="${d.id}">${esc(d.full_name)}</option>`);
 for(const s of ['#form-cycle','#report-cycle','#records-cycle'])for(const c of state.plan.cycles)$(s).insertAdjacentHTML('beforeend',`<option value="${c.id}">Ciclo ${c.id} — ${esc(c.title)}</option>`);
 $('#cycle-tabs').innerHTML=`<button class="cycle-tab" data-cycle="0">Todos</button>`+state.plan.cycles.map(c=>`<button class="cycle-tab" data-cycle="${c.id}">Ciclo ${c.id}</button>`).join('');
 $('#meetings').innerHTML=state.plan.cycles.map(c=>{const d=new Date(c.meeting+'T12:00:00Z');return `<div class="meeting"><span class="meeting-date"><strong>${d.getUTCDate()}</strong><span>${new Intl.DateTimeFormat('pt-BR',{month:'short',timeZone:'UTC'}).format(d).replace('.','')}</span></span><div class="meeting-info"><strong>Validação do ciclo ${c.id}</strong><span>${d.getUTCFullYear()} · Quinta-feira</span></div></div>`;}).join('');
 $('#upload-limit').textContent=`Até ${state.plan.max_files} arquivos, ${state.plan.max_upload_mb} MB por arquivo`;
}
function renderStats(){
 const done=state.activities.filter(a=>a.status==='Concluída').length;const total=state.activities.length;const files=state.records.reduce((s,r)=>s+r.attachments.length,0);const pct=Math.round(done/total*100);
 $('#stats').innerHTML=[['activity','Atividades do plano',total,'Distribuídas nos quatro ciclos'],['check','Atividades concluídas',`${done} de ${total}`,`${pct}% das atividades do plano`],['file','Registros realizados',state.records.length,'Atualizações de todas as áreas'],['paperclip','Evidências anexadas',files,'Fotos, relatórios e documentos']].map(([i,l,n,c])=>`<article class="stat-card"><div><span class="stat-label">${l}</span><div class="stat-number">${n}</div><span class="stat-caption">${c}</span></div><span class="stat-icon">${icon(i)}</span></article>`).join('');
}
function matchedActivities(cycle=null){return state.activities.filter(a=>(cycle===null||!cycle||a.cycle===cycle)&&(!state.department||a.department===state.department)&&(!state.status||a.status===state.status)&&(!state.search||normalize(a.title+' '+a.purpose+' '+a.deliverables.join(' ')).includes(normalize(state.search))));}
function recordMatches(r,includeCycle=true){const a=activity(r.activity_id);return(!state.department||r.department===state.department)&&(!state.status||r.status===state.status)&&(!state.search||normalize(r.title+' '+r.description+' '+r.responsible+' '+a.title).includes(normalize(state.search)))&&(!includeCycle||!$('#records-cycle').value||r.cycle===Number($('#records-cycle').value))&&(!includeCycle||!$('#records-start').value||r.activity_date>=$('#records-start').value)&&(!includeCycle||!$('#records-end').value||r.activity_date<=$('#records-end').value)&&(!includeCycle||!$('#records-scenario').value||r.scenario===$('#records-scenario').value);}
function renderOverview(){
 $('#cycle-grid').innerHTML=state.plan.cycles.map(c=>{const list=state.activities.filter(a=>a.cycle===c.id&&(!state.department||a.department===state.department));const completed=list.filter(a=>a.status==='Concluída').length;const count=list.reduce((s,a)=>s+a.record_count,0);if((state.search||state.status)&&!matchedActivities(c.id).length)return '';return `<button class="cycle-card" data-open-cycle="${c.id}"><span class="cycle-card-head"><span class="cycle-index">CICLO ${c.id}</span><span class="cycle-date">${shortDate(c.start)} a ${shortDate(c.end)}</span></span><h3>${esc(c.title)}</h3><span class="cycle-sub">${list.length} atividades · ${count} registros</span><span class="progress-track"><span class="progress-fill" style="width:${completed/list.length*100||0}%;display:block"></span></span><span class="cycle-progress"><span>${completed} de ${list.length} concluídas</span><strong>${Math.round(completed/list.length*100)||0}%</strong></span></button>`;}).join('');
 if(!$('#cycle-grid').innerHTML)$('#cycle-grid').innerHTML=empty('Nenhum ciclo nesta seleção','Altere os filtros para consultar as atividades do plano.');
 const recent=state.records.filter(r=>recordMatches(r,false)).slice(0,4);
 $('#recent-records').innerHTML=recent.length?`<div class="records-stack">${recent.map(r=>recordCard(r,true)).join('')}</div>`:empty('O histórico começa com o primeiro registro','Registre uma atividade e reúna as evidências do trabalho realizado.',true);
}
function activityCard(a){return `<article class="activity-card" style="--actor:${dept(a.department).color}"><div class="activity-top">${actor(a.department)}${badge(a.status)}</div><h3>${esc(a.title)}</h3><p class="activity-purpose">${esc(a.purpose)}</p><div class="activity-metadata"><span>${icon('calendar')}${fmtDate(a.start)} a ${fmtDate(a.end)}</span><span>${icon('file')}${a.record_count} registros</span><span>${icon('paperclip')}${a.file_count} evidências</span></div><details class="deliveries"><summary>Consultar as ${a.deliverables.length} entregas previstas</summary><ol>${a.deliverables.map(d=>`<li>${esc(d)}</li>`).join('')}</ol></details><div class="activity-actions"><button class="text-btn" data-activity-history="${a.id}">Ver histórico da atividade</button><button class="button secondary" data-record-activity="${a.id}">${icon('plus')}Registrar atualização</button></div></article>`;}
function renderActivities(){
 $$('#cycle-tabs button').forEach(b=>b.classList.toggle('active',Number(b.dataset.cycle)===state.cycle));
 const c=state.plan.cycles.find(c=>c.id===state.cycle);
 $('#cycle-heading').innerHTML=c?`<div class="cycle-banner"><h2>${esc(c.title)}</h2><p>${fmtDate(c.start)} a ${fmtDate(c.end)} · Reunião de validação em ${fmtDate(c.meeting)}</p></div>`:'';
 const list=matchedActivities(state.cycle);$('#activities-count').textContent=`${list.length} atividade(s) nesta seleção. Os dois cenários de execução permanecem em análise.`;
 $('#activity-list').innerHTML=list.length?list.map(activityCard).join(''):empty('Nenhuma atividade encontrada','Altere a área, a situação ou a busca para consultar outras atividades.');
}
function attachments(r,full=false){return r.attachments.length?`<div class="attachments">${r.attachments.map(f=>f.is_image?`<button type="button" class="attachment-photo" data-image-id="${f.id}" aria-label="Ver fotografia: ${esc(f.original_name)}"><img src="${f.preview_url}" alt="${esc(f.original_name)}" loading="lazy"></button>`:`<a class="attachment" href="${f.url}" download>${icon('file')}<span>${esc(f.original_name)}</span></a>`).join('')}</div>`:'';}
function recordCard(r,compact=false){const a=activity(r.activity_id);return `<article class="record-card" id="record-${r.id}" style="--actor:${dept(r.department).color}"><div class="record-heading">${actor(r.department)}${badge(r.status)}</div><h3>${esc(r.title)}</h3><div class="record-meta"><span>${icon('user')}${esc(r.responsible)}</span><span>${icon('calendar')}${fmtDate(r.activity_date)}</span></div><p class="record-plan-label">Ciclo ${r.cycle} · ${esc(scenarioLabel[r.scenario])}</p><p class="record-description ${compact?'clamped':''}">${esc(r.description)}</p>${compact?'':`<p class="record-plan-label">Atividade: ${esc(a.title)}</p>${r.deliverable_index!==null?`<p class="record-plan-label">Entrega ${r.deliverable_index+1}: ${esc(a.deliverables[r.deliverable_index])}</p>`:''}${attachments(r,true)}<p class="record-plan-label">Recebido em ${stamp(r.created_at)} (Brasília) · Identificação autodeclarada</p>`}<div class="record-actions">${compact?`<button class="text-btn" data-record-detail="${r.id}">Ver registro e evidências</button>`:''}<span>${r.attachments.length} anexo(s)</span></div></article>`;}
function renderRecords(){
 const start=$('#records-start').value,end=$('#records-end').value;
 if(start&&end&&start>end){$('#record-count').textContent='Período inválido.';$('#all-records').innerHTML=empty('Confira as datas','A data inicial deve ser anterior à data final.');return;}
 const rows=state.records.filter(r=>recordMatches(r));$('#record-count').textContent=`${rows.length} registro(s) encontrado(s). Clique nas fotografias para ampliar.`;
 $('#all-records').innerHTML=rows.length?`<div class="records-stack">${rows.map(r=>recordCard(r,false)).join('')}</div>`:empty('Nenhum registro nesta seleção','As atividades realizadas aparecerão aqui com responsável, data e anexos.',true);
}
function reportFilters(){const p=new URLSearchParams();for(const [id,name] of [['report-cycle','cycle'],['report-department','department'],['report-scenario','scenario'],['report-start','start'],['report-end','end']]){const val=$('#'+id).value;if(val)p.set(name,val);}return p;}
function renderReportSummary(){
 const f=reportFilters(),start=f.get('start'),end=f.get('end');if(start&&end&&start>end){$('#report-summary').textContent='Confira o período: a data inicial deve ser anterior à final.';return;}
 const rows=state.records.filter(r=>(!f.get('cycle')||r.cycle===Number(f.get('cycle')))&&(!f.get('department')||r.department===f.get('department'))&&(!f.get('scenario')||r.scenario===f.get('scenario'))&&(!start||r.activity_date>=start)&&(!end||r.activity_date<=end));$('#report-summary').textContent=`A exportação incluirá ${rows.length} registro(s) e ${rows.reduce((s,r)=>s+r.attachments.length,0)} evidência(s).`;
}
function setView(view,scroll=true){
 if(!['overview','activities','records','reports'].includes(view))return;
 state.view=view;
 $$('.view').forEach(e=>e.hidden=e.id!==view+'-view');
 $$('[data-view]').filter(e=>e.closest('nav')).forEach(b=>b.classList.toggle('active',b.dataset.view===view));
 $('#shared-filters').hidden=view==='reports';
 const labels={overview:['Acompanhamento do projeto','Quatro ciclos. Três frentes de trabalho. Todas as entregas em um só lugar.'],activities:['Atividades do plano','Registre o avanço de cada frente e acompanhe as entregas previstas.'],records:['Histórico de atividades','Ações realizadas, responsáveis e evidências, organizados para consulta.'],reports:['Relatórios do projeto','Selecione o período e baixe os registros com suas evidências.']};
 $('#page-title').textContent=labels[view][0];$('#page-description').textContent=labels[view][1];
 if(view==='overview')renderOverview();if(view==='activities')renderActivities();if(view==='records')renderRecords();if(view==='reports')renderReportSummary();
 if(scroll)window.scrollTo({top:0,behavior:'smooth'});
}
function redraw(){renderStats();$$('[data-department]').forEach(b=>b.classList.toggle('selected',b.dataset.department===state.department));renderOverview();renderActivities();renderRecords();renderReportSummary();}
async function refresh(){const [a,r]=await Promise.all([api('/api/activities'),api('/api/records')]);state.activities=a.activities;state.records=r.records;redraw();}
function formActivities(preselect=null){
 const d=$('#form-department').value,c=Number($('#form-cycle').value);const list=state.activities.filter(a=>(!d||a.department===d)&&(!c||a.cycle===c));
 $('#form-activity').innerHTML='<option value="">Selecione a atividade</option>'+list.map(a=>`<option value="${a.id}">${esc(a.title)}</option>`).join('');if(preselect)$('#form-activity').value=preselect;formDeliverables();
}
function formDeliverables(){const a=activity($('#form-activity').value);$('#form-deliverable').innerHTML='<option value="">Registro geral da atividade</option>'+(a?a.deliverables.map((d,i)=>`<option value="${i}">Entrega ${i+1} — ${esc(d)}</option>`).join(''):'');}
function openRecord(id=null){
 $('#record-form').reset();state.files=[];state.formKey=crypto.randomUUID();renderFiles();$('#form-error').hidden=true;
 const a=id?activity(id):null;$('#form-department').value=a?a.department:state.department;$('#form-cycle').value=a?a.cycle:(state.view==='activities'&&state.cycle?state.cycle:'');
 formActivities(a?.id);$('#form-date').value=state.plan.today;
 try{$('#form-responsible').value=localStorage.getItem('coleta-responsavel')||'';}catch{}
 $('#record-dialog').showModal();
}
function renderFiles(){
 $('#file-list').innerHTML=state.files.map((f,i)=>`<div class="selected-file">${icon('file')}<div><strong>${esc(f.name)}</strong><small>${fmtSize(f.size)}</small></div><button class="icon-button" type="button" data-remove-file="${i}" aria-label="Remover ${esc(f.name)}">${icon('close')}</button></div>`).join('');
}
function addFiles(files){
 for(const f of files){if(state.files.length>=state.plan.max_files){toast(`Envie até ${state.plan.max_files} arquivos por registro.`,true);break;}if(f.size>state.plan.max_upload_mb*1024*1024){toast(`${f.name} ultrapassa ${state.plan.max_upload_mb} MB.`,true);continue;}if(!/\.(jpg|jpeg|png|webp|pdf|docx|xlsx|pptx|odt|ods|csv)$/i.test(f.name)){toast('Formato não permitido: '+f.name,true);continue;}if(!state.files.some(x=>x.name===f.name&&x.size===f.size&&x.lastModified===f.lastModified))state.files.push(f);}
 renderFiles();
}
async function submitRecord(event){
 event.preventDefault();if(state.saving)return;
 if(!$('#form-activity').value){$('#form-activity').reportValidity();return;}
 const a=activity($('#form-activity').value);if($('#form-department').value!==a.department||Number($('#form-cycle').value)!==a.cycle){toast('Selecione a área e o ciclo correspondentes à atividade.',true);return;}
 const data=new FormData($('#record-form'));if(!data.get('deliverable_index'))data.delete('deliverable_index');data.set('idempotency_key',state.formKey);state.files.forEach(f=>data.append('files',f));
 state.saving=true;$('#submit-record').disabled=true;$('#submit-record').textContent='Salvando registro…';$('#form-error').hidden=true;
 try{const saved=await api('/api/records',{method:'POST',body:data});try{localStorage.setItem('coleta-responsavel',data.get('responsible'));}catch{}$('#record-dialog').close();state.formKey=null;state.files=[];toast('Atividade registrada com sucesso.');await refresh();}
 catch(error){$('#form-error').textContent=error.message;$('#form-error').hidden=false;$('#form-error').scrollIntoView({block:'nearest'});}
 finally{state.saving=false;$('#submit-record').disabled=false;$('#submit-record').innerHTML=icon('check')+'Salvar registro';}
}
function history(id,recordId=null){const a=activity(id);const rows=state.records.filter(r=>r.activity_id===id);$('#detail-title').textContent=`Ciclo ${a.cycle} · ${dept(a.department).name}`;$('#detail-content').innerHTML=`<div class="detail-context"><h3>${esc(a.title)}</h3><p>${rows.length} registro(s) no histórico. Cada atualização preserva as informações anteriores.</p></div>`+(rows.length?`<div class="records-stack">${(recordId?rows.filter(r=>r.id===recordId):rows).map(r=>recordCard(r,false)).join('')}</div>`:empty('Nenhum registro para esta atividade','Use “Registrar atualização” para incluir uma atividade realizada.'));
 $('#detail-dialog').showModal();
}
function openImage(id){const f=state.records.flatMap(r=>r.attachments).find(f=>f.id===id);if(!f)return;$('#full-image').src=f.preview_url;$('#full-image').alt=f.original_name;$('#image-download').href=f.url;$('#image-dialog').showModal();}
async function downloadExport(button){
 const p=reportFilters();if(p.get('start')&&p.get('end')&&p.get('start')>p.get('end')){toast('Confira o intervalo de datas.',true);return;}
 const prior=button.innerHTML;button.disabled=true;button.textContent='Preparando arquivo…';
 try{const res=await fetch('/api/'+button.dataset.export+'?'+p);if(!res.ok){let msg='Não foi possível gerar a exportação.';try{msg=(await res.json()).detail||msg;}catch{}throw new Error(msg);}const blob=await res.blob();const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=button.dataset.export==='report.pdf'?'relatorio-araripina.pdf':button.dataset.export==='records.csv'?'atividades-araripina.csv':'atividades-e-evidencias-araripina.zip';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);toast('Arquivo preparado para download.');}catch(e){toast(e.message,true);}finally{button.innerHTML=prior;button.disabled=false;}
}
function events(){
 document.addEventListener('click',e=>{
  const close=e.target.closest('[data-close]');if(close){if(state.saving&&close.dataset.close==='record-dialog')return;$('#'+close.dataset.close).close();return;}
  const nav=e.target.closest('[data-view]');if(nav){setView(nav.dataset.view);return;}
  const dep=e.target.closest('[data-department]');if(dep){state.department=dep.dataset.department;redraw();return;}
  const cycle=e.target.closest('[data-open-cycle]');if(cycle){state.cycle=Number(cycle.dataset.openCycle);setView('activities');return;}
  const tab=e.target.closest('[data-cycle]');if(tab){state.cycle=Number(tab.dataset.cycle);renderActivities();return;}
  const record=e.target.closest('[data-record-activity]');if(record){openRecord(record.dataset.recordActivity);return;}
  if(e.target.closest('[data-new-record]')){openRecord();return;}
  const hist=e.target.closest('[data-activity-history]');if(hist){history(hist.dataset.activityHistory);return;}
  const detail=e.target.closest('[data-record-detail]');if(detail){const r=state.records.find(r=>r.id===detail.dataset.recordDetail);if(r)history(r.activity_id,r.id);return;}
  const image=e.target.closest('[data-image-id]');if(image){openImage(image.dataset.imageId);return;}
  const rem=e.target.closest('[data-remove-file]');if(rem){state.files.splice(Number(rem.dataset.removeFile),1);renderFiles();return;}
  const exp=e.target.closest('[data-export]');if(exp){downloadExport(exp);return;}
 });
 $('#new-record').addEventListener('click',()=>openRecord());
 $('#clear-filters').addEventListener('click',()=>{state.department='';state.search='';state.status='';$('#search').value='';$('#status-filter').value='';for(const i of ['records-start','records-end','records-scenario','records-cycle'])$('#'+i).value='';redraw();});
 $('#search').addEventListener('input',e=>{state.search=e.target.value;renderOverview();renderActivities();renderRecords();});
 $('#status-filter').addEventListener('change',e=>{state.status=e.target.value;renderOverview();renderActivities();renderRecords();});
 for(const s of ['#records-cycle','#records-start','#records-end','#records-scenario'])$(s).addEventListener('change',renderRecords);
 for(const s of ['#report-cycle','#report-department','#report-scenario','#report-start','#report-end'])$(s).addEventListener('change',renderReportSummary);
 $('#form-department').addEventListener('change',()=>formActivities());$('#form-cycle').addEventListener('change',()=>formActivities());$('#form-activity').addEventListener('change',formDeliverables);
 $('#record-form').addEventListener('submit',submitRecord);
 $('#record-dialog').addEventListener('cancel',e=>{if(state.saving)e.preventDefault();});
 $('#form-files').addEventListener('change',e=>{addFiles(e.target.files);e.target.value='';});
 const z=$('#drop-zone');for(const type of ['dragenter','dragover'])z.addEventListener(type,e=>{e.preventDefault();z.classList.add('drag-over');});for(const type of ['dragleave','drop'])z.addEventListener(type,e=>{e.preventDefault();z.classList.remove('drag-over');if(type==='drop')addFiles(e.dataTransfer.files);});
 $('.identity').addEventListener('click',e=>{e.preventDefault();setView('overview');});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!state.saving)refresh().catch(()=>{});});
 setInterval(()=>{if(!document.hidden&&!state.saving&&!$('#record-dialog').open)refresh().catch(()=>{});},45000);
}
async function start(){icons();try{state.plan=await api('/api/plan');initOptions();await refresh();events();$('#load-state').hidden=true;$('#app').hidden=false;setView('overview',false);}catch(e){$('#load-state').innerHTML=empty('Não foi possível carregar o painel',e.message)+`<button class="button secondary" id="reload">Tentar novamente</button>`;$('#reload').addEventListener('click',()=>location.reload());}}
start();
