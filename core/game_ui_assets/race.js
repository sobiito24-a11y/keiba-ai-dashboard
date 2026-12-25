(()=>{
'use strict';
const data=JSON.parse(document.getElementById('race-data').textContent);
const host=document.getElementById('selected-card');
const buttons=[...document.querySelectorAll('[data-select]')];
let selected=-1;
function resize(){if(typeof window.keibaFrameResize==='function'){window.keibaFrameResize();return;}parent.postMessage({isStreamlitMessage:true,type:'streamlit:setFrameHeight',height:Math.ceil(document.documentElement.getBoundingClientRect().height)},'*');}
const horseMap=new Map((data.horses||data.names.map((n,i)=>({no:n.split(' ')[0],sort:{}}))).map((h,i)=>[String(h.no),{...h,index:i}]));
let selectedHorse=null;
const comparison=data.experience==='race-comparison'?window.keibaComparison:null;
if(!comparison&&window.keibaComparison){window.keibaComparison.dispose();delete window.keibaComparison;}
const manualKey='keiba-manual-comparison:'+data.race_key;
let manualSelection=new Set();
if(data.experience==='race-comparison'){
 try{const saved=JSON.parse(sessionStorage.getItem(manualKey)||'[]');if(Array.isArray(saved))manualSelection=new Set(saved.map(String).filter(no=>horseMap.has(no)));}catch(e){}
}
function persistManual(){try{sessionStorage.setItem(manualKey,JSON.stringify([...manualSelection]));}catch(e){}}
function applyManualFilter(){
 const filter=document.getElementById('lineup-filter');if(!filter)return;
 const onlySelected=filter.value==='selected';let visible=0;
 document.querySelectorAll('tr[data-horse]').forEach(row=>{
  const checked=manualSelection.has(row.dataset.horse);row.hidden=onlySelected&&!checked;row.classList.toggle('user-selected',checked);
  const input=row.querySelector('[data-user-check]');if(input)input.checked=checked;
  const detail=[...document.querySelectorAll('[data-detail-horse]')].find(e=>e.dataset.detailHorse===row.dataset.horse);if(detail)detail.hidden=row.hidden;
  if(!row.hidden)visible++;
 });
 document.getElementById('selection-count').textContent='自分の✓ '+manualSelection.size+'頭 / 表示 '+visible+'頭';
 document.getElementById('lineup-empty').hidden=visible>0;
 resize();
}
const compactDetail=document.getElementById('compact-detail');
let compactNo=null;
function compactClose(clear=true){
 if(!compactDetail||compactDetail.hidden)return;
 const previous=compactNo;compactDetail.hidden=true;compactNo=null;
 document.querySelectorAll('[data-compact-open]').forEach(b=>b.setAttribute('aria-expanded','false'));
 if(clear&&comparison)comparison.setOpenHorse(null);
 if(clear&&previous){const btn=[...document.querySelectorAll('[data-compact-open]')].find(b=>b.dataset.compactOpen===previous&&b.offsetParent);if(btn)btn.focus({preventScroll:true});}
 resize();
}
window.keibaCloseCompact=compactClose;
window.keibaRefreshCompact=()=>{
 if(!compactDetail||compactDetail.hidden||!comparison)return;
 const order=comparison.visibleOrder(),i=order.indexOf(compactNo);
 if(i<0){compactClose();return;}
 document.getElementById('compact-detail-count').textContent=(i+1)+' / '+order.length;
 document.getElementById('compact-prev').disabled=i<=0;
 document.getElementById('compact-next').disabled=i>=order.length-1;
};
function openCompact(no,restoring=false,force=false){
 no=String(no);const h=horseMap.get(no);
 if(!h||!compactDetail||!Array.isArray(data.compact_cards))return;
 if(compactNo===no&&!force&&!restoring){compactClose();return;}
 // If clicked from a separate panel, clear only filters that hide the horse.
 if(comparison&&!comparison.visibleOrder().includes(no)&&!restoring)comparison.prepareOpen(no);
 const root=document.getElementById('compact-lineup');
 if(root&&root.hidden){
   const basic=document.getElementById('lineup-view-compact-basic');
   if(basic)basic.click();
 }
 compactNo=no;compactDetail.hidden=false;
 document.getElementById('compact-detail-body').innerHTML=data.compact_cards[h.index];
 const legacy=compactDetail.querySelector('[data-compact-existing-detail]'); if(legacy)legacy.innerHTML=data.cards[h.index]||'';
 window.keibaRefreshCompact();
 const move=offset=>{const order=comparison.visibleOrder(),i=order.indexOf(compactNo),next=order[i+offset];if(i>=0&&next)openCompact(next,false,true);};
 document.getElementById('compact-prev').onclick=()=>move(-1);
 document.getElementById('compact-next').onclick=()=>move(1);
 document.getElementById('compact-close').onclick=()=>compactClose();
 document.querySelectorAll('[data-compact-open]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.compactOpen===no)));
 comparison.setOpenHorse(no);document.getElementById('selection-status').textContent=data.names[h.index]+'を表示中';
 resize();
 if(!restoring){compactDetail.focus({preventScroll:true});compactDetail.scrollIntoView({block:'start'});}
}
document.querySelectorAll('[data-compact-open]').forEach(b=>b.addEventListener('click',()=>openCompact(b.dataset.compactOpen)));
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&compactDetail&&!compactDetail.hidden&&!document.getElementById('compact-past-dialog')?.open)compactClose();});
function selectHorse(no,restoring=false){
 if(comparison&&comparison.isCompact()&&compactDetail){openCompact(no,restoring);return;}

 no=String(no);const h=horseMap.get(no);if(!h)return;
 const row=[...document.querySelectorAll('tr[data-horse]')].find(e=>e.dataset.horse===no);if(!row)return;
 const wasHidden=row.hidden;
 const old=document.querySelector('.lineup-detail');if(old)old.remove();
 document.querySelectorAll('[data-accordion]').forEach(b=>{b.setAttribute('aria-expanded','false');const p=document.getElementById(b.getAttribute('aria-controls'));p.hidden=true;p.innerHTML='';});
 document.getElementById('selected-section').hidden=true;
 document.querySelectorAll('[data-row]').forEach(r=>r.classList.toggle('selected',r.dataset.horse===no));
 document.querySelectorAll('[data-horse-open]').forEach(b=>b.setAttribute('aria-expanded','false'));
 if(selectedHorse===no&&!wasHidden&&!restoring){selectedHorse=null;if(comparison)comparison.setOpenHorse(null);row.classList.remove('selected');document.getElementById('selection-status').textContent='詳細を閉じました';resize();return;}
 selectedHorse=no;
 if(row.hidden&&!restoring){if(comparison)comparison.prepareOpen(no);else{const filter=document.getElementById('lineup-filter');if(filter){filter.value='all';applyManualFilter();}}}
 const detail=document.createElement('tr');detail.className='lineup-detail';detail.dataset.detailHorse=no;detail.hidden=row.hidden;
 const td=document.createElement('td');td.colSpan=Math.max(1,[...row.children].filter(cell=>getComputedStyle(cell).display!=='none').length);td.innerHTML='<div class="shared-horse-detail">'+data.cards[h.index]+'</div>';detail.appendChild(td);detail.id='horse-detail-'+no;row.after(detail);
 document.querySelectorAll('[data-horse-open]').forEach(b=>b.setAttribute('aria-expanded',String(b.dataset.horseOpen===no)));
 document.getElementById('selection-status').textContent=data.names[h.index]+'を表示中';
 if(comparison)comparison.setOpenHorse(no);
 try{sessionStorage.setItem('keiba-ui:'+data.race_key,no);}catch(e){}
 resize();if(data.experience==='race-comparison'&&!restoring)row.scrollIntoView({block:'nearest'});
}
function select(index){const h=data.horses[index];if(h)selectHorse(h.no);}
buttons.forEach(btn=>btn.addEventListener('click',()=>selectHorse(btn.dataset.select)));
document.querySelectorAll('[data-horse-open]').forEach(btn=>btn.addEventListener('click',()=>selectHorse(btn.dataset.horseOpen)));
document.querySelectorAll('[data-four-rank-open]').forEach(btn=>btn.addEventListener('click',()=>{
 const no=btn.dataset.fourRankOpen;
 if(selectedHorse!==no||!document.querySelector('.lineup-detail')) selectHorse(no);
 const panel=document.querySelector('.lineup-detail .four-rank-explanation');
 if(panel){panel.focus({preventScroll:true});panel.scrollIntoView({block:'nearest'});}
}));
document.querySelectorAll('[data-row]').forEach(row=>row.addEventListener('click',e=>{if(!e.target.closest('button,input,label,a,summary'))selectHorse(row.dataset.horse);}));
if(!comparison){
document.querySelectorAll('[data-user-check]').forEach(input=>input.addEventListener('change',()=>{
 const no=input.dataset.userCheck;if(input.checked)manualSelection.add(no);else manualSelection.delete(no);
 persistManual();applyManualFilter();
}));
const filterControl=document.getElementById('lineup-filter');if(filterControl)filterControl.addEventListener('change',applyManualFilter);
const clearControl=document.getElementById('clear-user-selection');if(clearControl)clearControl.addEventListener('click',()=>{manualSelection.clear();persistManual();applyManualFilter();});
}
function compareHorses(a,b,key,sign){
 const av=a.sort[key],bv=b.sort[key];
 const am=typeof av!=='number'||!Number.isFinite(av),bm=typeof bv!=='number'||!Number.isFinite(bv);
 if(am!==bm)return am?1:-1;
 if(!am&&av!==bv)return sign*(av-bv);
 if(am&&bm&&key==='score'){const ar=Number.isFinite(a.rank)?a.rank:Infinity,br=Number.isFinite(b.rank)?b.rank:Infinity;if(ar!==br)return ar-br;}
 return Number(a.no)-Number(b.no);
}
function sortCandidates(){
 const control=document.getElementById('candidate-sort');if(!control)return;
 const score=control.value==='score',key=score?'final_score':'no',sign=score?-1:1;
 const section=document.querySelector('.final-candidates');if(!section)return;
 section.dataset.order=control.value;
 section.querySelectorAll('.final-score').forEach(cell=>cell.hidden=!score);
 section.querySelector('.final-order-note').textContent=score?'選択中モデルの正式スコアが高い順。未取得は最後に表示します':'馬番順では最終評価スコアを表示しません';
 for(const container of section.querySelectorAll('.final-table tbody,.final-mobile')){
  const rows=[...container.children].filter(r=>r.hasAttribute('data-candidate-index'));
  rows.sort((a,b)=>compareHorses(data.horses[Number(a.dataset.candidateIndex)],data.horses[Number(b.dataset.candidateIndex)],key,sign));
  rows.forEach(row=>{
   container.appendChild(row);
   if(row.classList.contains('final-candidate-row')){
    const detail=container.querySelector('#final-desktop-detail-'+row.dataset.candidateIndex);if(detail)container.appendChild(detail);
   }
  });
 }
 resize();
}
function sortLineup(){
 const key=document.getElementById('lineup-sort').value;
 const sign=document.getElementById('lineup-direction').value==='asc'?1:-1;
 const body=document.querySelector('.table-scroll tbody');
 const rows=[...body.querySelectorAll('tr[data-horse]')];
 rows.sort((a,b)=>compareHorses(horseMap.get(a.dataset.horse),horseMap.get(b.dataset.horse),key,sign));
 rows.forEach(r=>{body.appendChild(r);const detail=[...body.querySelectorAll('[data-detail-horse]')].find(e=>e.dataset.detailHorse===r.dataset.horse);if(detail)body.appendChild(detail);});
 resize();
}
if(!comparison){
document.getElementById('lineup-sort').addEventListener('change',()=>{
 if(data.experience==='race-comparison')document.getElementById('lineup-direction').value=['score','distance','course'].includes(document.getElementById('lineup-sort').value)?'desc':'asc';
 sortLineup();
});
document.getElementById('lineup-direction').addEventListener('change',sortLineup);
sortLineup();
applyManualFilter();
}
function showMetric(key){
 const group=data.tabs.find(t=>t.key===key);if(!group)return;
 document.getElementById('selected-section').hidden=true;
 document.querySelectorAll('[data-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.tab===key)));
 document.getElementById('metric-count').textContent=group.label+' · 該当'+group.eligible+'頭／全'+group.total+'頭';
 document.getElementById('top-horses').classList.toggle('information',['information','candidates'].includes(group.kind));
 document.getElementById('top-horses').classList.toggle('candidate-layout',group.kind==='candidates');
 document.getElementById('top-horses').innerHTML=group.html;
 document.getElementById('metric-note').textContent=group.note;
 document.querySelectorAll('[data-top-select]').forEach(b=>b.addEventListener('click',()=>{select(Number(b.dataset.topSelect));}));
 document.querySelectorAll('[data-accordion]').forEach(btn=>btn.addEventListener('click',()=>accordion(Number(btn.dataset.accordion))));
 const candidateSort=document.getElementById('candidate-sort');if(candidateSort)candidateSort.addEventListener('change',sortCandidates);
 document.querySelectorAll('[data-final-toggle]').forEach(btn=>btn.addEventListener('click',()=>{
  const panel=document.getElementById(btn.getAttribute('aria-controls'));
  if(!panel)return;
  panel.hidden=!panel.hidden;btn.setAttribute('aria-expanded',String(!panel.hidden));resize();
 }));
 if(key==='final')sortCandidates();
 resize();
}
function accordion(index){
 const detail=document.querySelector('.lineup-detail');if(detail)detail.remove();selectedHorse=null;
 if(comparison)comparison.setOpenHorse(null);
 document.querySelectorAll('[data-horse-open]').forEach(b=>b.setAttribute('aria-expanded','false'));
 document.querySelectorAll('[data-row]').forEach(r=>r.classList.remove('selected'));
 const btn=document.querySelector('[data-accordion="'+index+'"]');if(!btn)return;
 const opening=btn.getAttribute('aria-expanded')!=='true';
 document.querySelectorAll('[data-accordion]').forEach(b=>{
  b.setAttribute('aria-expanded','false');const panel=document.getElementById(b.getAttribute('aria-controls'));panel.hidden=true;panel.innerHTML='';
 });
 if(opening){btn.setAttribute('aria-expanded','true');const panel=document.getElementById(btn.getAttribute('aria-controls'));panel.innerHTML=data.cards[index];panel.hidden=false;}
 resize();
}
document.querySelectorAll('[data-conclusion]').forEach(b=>b.addEventListener('click',()=>{
 showMetric('ability');const i=Number(b.dataset.conclusion);const target=document.querySelector('[data-accordion="'+i+'"]');
 if(target&&target.getAttribute('aria-expanded')!=='true')accordion(i);
}));
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>showMetric(b.dataset.tab)));
showMetric('ability');
if(window.keibaDetailRestoreHandler)document.removeEventListener('keiba:restore-detail',window.keibaDetailRestoreHandler);
window.keibaDetailRestoreHandler=event=>{if(comparison&&event.detail)selectHorse(event.detail.no,true);};
document.addEventListener('keiba:restore-detail',window.keibaDetailRestoreHandler);
if(window.keibaToggleResizeHandler)document.removeEventListener('toggle',window.keibaToggleResizeHandler,true);
window.keibaToggleResizeHandler=resize;document.addEventListener('toggle',resize,true);
let initial=0;try{initial=Number(sessionStorage.getItem('keiba-ui:'+data.race_key)||0);}catch(e){}
// The all-runner panel opens horse details on demand.
window.gameResizeObserver=new ResizeObserver(resize);window.gameResizeObserver.observe(document.body);
window.addEventListener('load',resize);
})();

/* Click any dated mini result to show only its own confirmed past-run card. */
(()=>{
 const dialog=document.getElementById('compact-past-dialog'), root=document.getElementById('compact-lineup');
 if(!dialog||!root)return;
 let opener=null;
 const body=document.getElementById('compact-past-content'),heading=document.getElementById('compact-past-heading'),close=document.getElementById('compact-past-close');
 root.addEventListener('click',event=>{
   const button=event.target.closest('button[data-compact-past-run]');
   if(!button||!root.contains(button))return;
   const template=button.parentElement.querySelector('template.compact-past-template');
   if(!template)return;
   opener=button;
   heading.textContent=button.dataset.compactPastTitle;
   body.replaceChildren(template.content.cloneNode(true));
   const rect=button.getBoundingClientRect();
   dialog.style.setProperty('--past-left',Math.max(12,Math.min(rect.left,innerWidth-Math.min(310,innerWidth-24)-12))+'px');
   dialog.style.setProperty('--past-top',Math.max(12,Math.min(rect.bottom+6,innerHeight-310))+'px');
   if(!dialog.open)dialog.showModal();
   close.focus({preventScroll:true});
 });
 close.addEventListener('click',()=>dialog.close());
 dialog.addEventListener('click',event=>{
   if(event.target===dialog){
     const r=dialog.getBoundingClientRect();
     if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();
   }
 });
 dialog.addEventListener('close',()=>{
   body.replaceChildren();
   if(opener&&opener.isConnected)opener.focus({preventScroll:true});
   opener=null;
 });
})();
