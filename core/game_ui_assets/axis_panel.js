;(() => {
  const root = document.getElementById('axis-panel');
  if (!root) return;
  const launch = document.getElementById('axis-launch');
  const streamlined = root.classList.contains('ax-streamlined');
  if (launch) {
    launch.addEventListener('click', () => { root.open = !root.open; });
    root.addEventListener('toggle', () => {
      launch.setAttribute('aria-expanded', String(root.open));
      launch.textContent = (streamlined?'注目馬ピックアップ':'4軸比較')+(root.open?' ▴':' ▾');
    });
    for (const radio of document.querySelectorAll('input[name="lineup-view"]')) {
      radio.addEventListener('click', () => { root.open = false; });
    }
  }
  const find = selector => root.querySelector(selector);
  const data = JSON.parse(root.dataset.source);
  const rows = data.rows, filters = find('.ax-filters'), list = find('.ax-list');
  // A warm Streamlit worker may serve the previous panel markup with current assets.
  for(const r of rows) {
    r.leaders ??= {};
    r.pick ??= {};
    r.pick.checks ??= [];
    r.materials ??= [];
  }
  data.history ??= {};
  const sort = find('select'), only = find('[type=checkbox]'), file = find('[type=file]');
  let ranks = null, selected = -1, revision = 0;
  const ai = r => ranks ? ranks.get(r.no).old : r.ai;
  const layer = r => ranks ? ranks.get(r.no).layer : r.layer;
  const high = n => n >= 1 && n <= 3;
  const conditions = [
    ['純能力上位・AI4位以下','純能力3位以内',r => high(r.pure) && ai(r)>=4, r => '純能力'+r.pure+'位'],
    data.centralFlat?['中央追加','AI4〜6位・好材料2つ以上',r=>classify(r)?.group===6,()=> '中央追加']:
    ['前走中央で6着以下','地方出走・純能力3位以内',r => high(r.pure) && r.prev,r => '前走'+r.prev],
    ['休み明けの上位馬','70日以上・純能力3位以内',r => high(r.pure) && r.rest>=70,r => '休み明け '+r.rest+'日'],
    ['3層AIで上位に浮上','AI4〜6位・3層AI3位以内',r => ai(r)>=4 && ai(r)<=6 && high(layer(r)),()=> '3層AI上位'],
    ['適性・展開（参考）','AI4位以下・同条件＋4角＋末脚',r => ai(r)>=4 && r.match===true,()=> '適性・展開／参考']
  ];
  function node(parent, tag, text, cls) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    parent.append(el);
    return el;
  }
  function horseLabel(parent,r) {
    const label=node(parent,'strong',null,'ax-horse');
    const number=node(label,'span',r.no,'ax-number');
    const colors=data.frameColors[r.frame];
    if(Array.isArray(colors)) {
      number.style.backgroundColor=colors[0];
      number.style.color=colors[1];
    }
    number.title=(Array.isArray(colors)?r.frame+'枠':'枠番未取得')+' · 馬番 '+r.no;
    number.setAttribute('aria-label',number.title);
    label.append(document.createTextNode(r.name));
  }
  const pickOnly = find('[data-pick-only]');
  const labels = ['軸候補','相手候補','注目候補','穴候補','実力再注目馬','斤量減・距離上位','中央追加'];
  const shortLabels=['軸','相手','注目','穴','再注目','斤量減','中央追加'];
  const fields={ability:'純能力',gain:'上昇幅',jockey_place_rate:'騎手複勝率',distance:'距離指数',course:'コース指数',star:'同場同距離'};
  function review(r,rank) {
    const top=r.leaders, count=Object.keys(top).length;
    const ability=rank>=4 && top.ability && (top.star || count>=3);
    const lighter=top.distance && Number.isFinite(r.delta) && r.delta<=-2;
    const reasons=[];
    if(ability) reasons.push('上位'+count+'項目',...Object.entries(top).map(([k,v])=>fields[k]+v+'位'));
    if(lighter) reasons.push('距離指数'+top.distance+'位','前走比 斤量'+r.delta+'kg');
    return {group:ability?4:lighter?5:null,reasons};
  }
  const pct = (x,n) => n ? (100*x/n).toFixed(1)+'%（'+x+'/'+n+'）' : '未確認';
  function classify(r) {
    const rank=ai(r), p=r.pick;
    if(!Number.isInteger(rank) || rank<1) return null;
    const evidence=[];
    if(high(r.pure)) evidence.push('純能力'+r.pure+'位');
    if(high(p.star)) evidence.push('★同条件'+p.star+'位');
    if(p.last) evidence.push('前走'+p.last);
    const signals=evidence.length + Number(p.corner>=1 && p.corner<=4);
    const extra=review(r,rank);
    let group;
    if(signals>=2 && rank<=3) group=rank===1?0:1;
    else if(signals>=2 && rank<=6 && high(layer(r))) group=2;
    else if(rank>=4 && r.match===true) group=3;
    else if(extra.group!==null) group=extra.group;
    else if(data.centralFlat && rank>=4 && rank<=6 && signals>=2) group=6;
    else return null;
    const notes=[...new Set([...evidence.filter(t=>!(extra.group===4 && t.startsWith('★同条件'))),
      ...(r.match && rank>=4?r.materials:[]),...extra.reasons])];
    return {r,group,notes};
  }
  function watch(r) {
    const t=r.leaders, out=[];
    if(t.gain===1 && high(t.jockey_place_rate))
      out.push({kind:'上昇注目馬',why:'指数上昇幅1位・騎手複勝率'+t.jockey_place_rate+'位'});
    const fit=['distance','course','star'].filter(k=>high(t[k])).map(k=>fields[k]+t[k]+'位');
    if(r.pick.corner>=1 && r.pick.corner<=4 && fit.length)
      out.push({kind:'展開適性注目馬',why:fit.join('・')});
    return out;
  }
  function compareFive(field,picks,mode) {
    const ordered=field.slice().sort((a,b)=>ai(a)-ai(b));
    if(ordered.length<5 || !ordered.every((r,i)=>ai(r)===i+1)) return null;
    const picked=new Map(picks.map(p=>[p.r.no,p.group]));
    const five=[...ordered.filter(r=>picked.has(r.no)),...ordered.filter(r=>!picked.has(r.no))].slice(0,5);
    const outside=ordered.filter(r=>!five.includes(r) && watch(r).length);
    const add=outside.find(r=>watch(r)[0].kind==='上昇注目馬') || outside[0];
    const drop=ordered.slice().reverse().find(r=>five.includes(r) && picked.get(r.no)!==0);
    return {five,picked,add,drop,hold:mode==='nar' && drop && high(layer(drop))};
  }
  function showComparison(picks) {
    const box=find('.ax-swap');
    if(!box) return;
    box.replaceChildren();
    const plan=compareFive(rows,picks,data.mode);
    box.hidden=!plan || data.withdrawn || (data.mode==='jra' && !data.centralFlat);
    if(box.hidden) return;
    const {five,picked,add,drop,hold}=plan;
    const title=node(box,'div',null,'ax-five');
    node(title,'b','5頭比較');
    for(const r of five){
      const chip=node(title,'div',null,'ax-five-chip');
      horseLabel(chip,r);
      if(!picked.has(r.no)) node(chip,'small','AI補完');
      for(const w of watch(r)) node(chip,'small',w.kind);
    }
    if(!add || !drop){
      node(box,'small','5頭以外に入替条件に合う馬はいません。');
      return;
    }
    const pair=node(box,'div',null,'ax-pair');
    for(const r of [add,drop]){
      const side=node(pair,'div');
      node(side,'b',r===add?'追加候補':hold?'残す馬':'入れ替えると外れる馬');
      horseLabel(side,r);
      if(r===add) {
        for(const w of watch(r)) node(side,'small',w.kind+'　'+w.why);
      } else {
        const pick=picks.find(p=>p.r.no===r.no);
        node(side,'small',pick?labels[pick.group]+'　'+pick.notes.join('・'):'AI補完');
      }
    }
    node(box,'small',hold?'地方の3層AI上位馬を残すため、入替は見送り。':'比較用の候補です。5頭や自分の選択は変わりません。');
  }
  function syncLeaders(picks) {
    const groups=new Map(picks.map(({r,group})=>[r.no,group]));
    // The server assigns all top-five marks. Only blank outside-five cells
    // are eligible for the existing pickup label; never change an AI mark.
    if(streamlined) {
      document.querySelectorAll('[data-auto-star="true"]').forEach(el=>{
        const picked=groups.has(el.dataset.autoMarkNo);
        const glyph=el.dataset.autoMarkGlyph==='✓'?'✓':'☆';
        el.textContent=picked?glyph:'—';
        el.classList.toggle('mark-star',picked&&glyph==='☆');
        el.classList.toggle('mark-check',picked&&glyph==='✓');
        el.classList.toggle('mark-none',!picked);
        el.title=picked?'現行AI上位5頭外の既存注目馬（参考・加点なし）':(glyph==='✓'?'注目馬なし':'印なし');
        el.setAttribute('aria-label',picked?glyph+' '+el.title:el.title);
      });
      document.querySelectorAll('[data-nar-material-variant]').forEach(el=>{
        const picked=groups.has(el.dataset.narMaterialNo);
        el.hidden=(el.dataset.narMaterialVariant==='star')!==picked;
      });
    }
    const byNo=new Map(rows.map(r=>[r.no,r]));
    document.querySelectorAll('.flow-stat button[data-flow-no]').forEach(btn=>{
      btn.querySelector('.flow-rating')?.remove();
      const r=byNo.get(btn.dataset.flowNo);
      if(!r) return;
      const group=groups.get(r.no), top=high(layer(r));
      const extra=watch(r).map(w=>w.kind==='上昇注目馬'?'上昇':'展開');
      if(group===undefined && !top && !extra.length) return;
      const text=[shortLabels[group],...extra,top?'3層上位':''].filter(Boolean).join('・');
      const badge=node(btn,'em',text,'flow-rating');
      badge.dataset.role=group??'layer';
      badge.title=(labels[group]||'')+(group>=3?'（参考）':'')+(top?'　3層AI上位':'');
      btn.insertBefore(badge,btn.querySelector('small'));
    });
  }
  function renderPicks(key) {
    const picks=rows.map(classify).filter(Boolean).sort((a,b)=>a.group-b.group || ai(a.r)-ai(b.r));
    if(only.checked) picks.sort((a,b)=>key(a.r)-key(b.r)||a.r.no-b.r.no);

    const cards=find('.ax-pick-cards'), stats=find('.ax-pick-stats');
    cards.replaceChildren();
    stats.replaceChildren();
    const mode=data.mode==='jra'?'中央':'地方';
    find('.ax-pick-count').textContent = picks.length ?
      picks.length+'頭　'+mode+'・過去の3着内率' : 'ピックアップ馬なし';
    if(!picks.length) only.checked=false;
    only.disabled=pickOnly.disabled=!picks.length;
    const active=streamlined?Boolean(window.keibaComparison?.pickupOnly?.()):only.checked;
    pickOnly.setAttribute('aria-pressed',String(active));
    pickOnly.textContent=active?'全頭に戻る':'注目馬だけ比較';
    if(streamlined) window.keibaComparison?.setPickupNos?.(picks.map(({r})=>r.no));
    for (const [i,label] of labels.entries()) {
      const h=data.history[label];
      if(!h) continue;
      const box=node(stats,'div');
      node(box,'b',label+'　'+h.races+'R');
      node(box,'small','1着 '+pct(h.win,h.wn));
      node(box,'small','3着内 '+pct(h.hit,h.n));
      node(box,'small','AI'+[1,2,4][i]+'位から順に選ぶと '+pct(h.base,h.n));
    }
    if(!picks.length) node(cards,'small','条件がそろった馬はいません。');
    for (const {r,group,notes} of picks) {
      const card=node(cards,'div',null,'ax-pick ax-c'+group);
      const title=node(card,'div');
      node(title,'span',labels[group]+(group>=3?'・参考':''));
      horseLabel(title,r);
      node(card,'small',r.form?.[r.form.length-1] || '当日馬体重未取得');
      if(streamlined && r.compact) {
        const metrics=node(card,'div',null,'ax-compact-metrics');
        node(metrics,'b','純能力 '+(Number.isFinite(r.compact.ability)?r.compact.ability.toFixed(1):'—'));
        node(metrics,'b','単 '+(Number.isFinite(r.compact.odds)&&r.compact.odds>0?r.compact.odds+'倍':'—'));
        if(r.compact.comments?.length) node(card,'small',r.compact.comments.join(' ／ '),'ax-current-comments');
      }
      node(card,'div',notes.join(' ／ '),'ax-pick-notes');
      const caveats=[...r.pick.checks];
      if(r.rest>=70 && !caveats.some(t=>t.startsWith('休み明け'))) caveats.push('休み明け '+r.rest+'日');
      if(caveats.length) node(card,'small','確認点　'+caveats.join('・'),'ax-caution');
      const h=data.history[labels[group]];
      if(h && h.n>0) node(card,'small','過去3着内 '+pct(h.hit,h.n),'ax-pick-rate');
    }
    try { syncLeaders(picks); }
    catch(error) { console.warn('項目別バッジを表示できません',error); }
    try { showComparison(picks); }
    catch(error) {
      const panel=find('.ax-swap');
      if(panel) panel.hidden=true;
      console.warn('5頭比較を表示できません',error);
    }
    return picks.map(x=>x.r);
  }
  if(streamlined) {
    document.addEventListener('keiba-pickup-filter',event=>{
      pickOnly.setAttribute('aria-pressed',String(event.detail));
      pickOnly.textContent=event.detail?'全頭に戻る':'注目馬だけ比較';
    });
    pickOnly.onclick=()=>window.keibaComparison?.setPickupOnly?.(!window.keibaComparison?.pickupOnly?.());
  } else pickOnly.onclick=()=>only.click();
  function draw() {
    const key = r => Number(({ai:ai(r),pure:r.pure,no:r.no,layer:layer(r)})[sort.value] ?? 999);
    const picked=renderPicks(key);
    if(streamlined) return; // Only the existing pickup criteria and five-horse summary remain visible.
    filters.replaceChildren();
    conditions.forEach(([label, hint, test],i) => {
      const hits = rows.filter(test);
      const missing = [!rows.some(r=>ai(r)) || !rows.some(r=>r.pure),
        !data.centralFlat && (data.mode!=='nar' || !rows.some(r=>r.pure)),
        !rows.some(r=>r.pure && r.rest), !ranks && !data.layerKind,
        !rows.some(r=>ai(r)>=4 && r.match!=null)][i];
      const b = node(filters,'button',null,'ax-c'+i);
      b.type = 'button';
      b.setAttribute('aria-pressed',String(i===selected));
      node(b,'b',label);
      node(b,'small',hint);
      if(!missing && hits.length) hits.forEach(r=>horseLabel(b,r));
      else node(b,'span',missing ? (i===3?'3層未取得':i===1 && data.mode!=='nar'?'地方のみ':'未確認') :
        i===4 && rows.some(r=>ai(r)>=4 && r.match==null) ? '一部判定保留':'該当なし');
      b.disabled = missing || !hits.length;
      b.onclick = () => { selected = selected===i ? -1:i; only.checked=false; draw();};
    });
    sort.querySelector('[value=layer]').disabled = !ranks && !data.layerKind;
    const pool=rows.filter(r=>ai(r)>=4);
    const unknown=pool.filter(r=>r.match==null).length;
    find('.ax-cover').textContent=pool.length ?
      '適性・展開　AI4位以下 '+pool.length+'頭中 '+unknown+'頭は判定保留'+
      (unknown ? '（同条件・末脚などが未取得。馬一覧の一括更新で補完）':'') : '適性・展開　AI4位以下の対象なし／順位未取得';
    const shown = only.checked ? picked : selected>=0 ? rows.filter(conditions[selected][2]) : rows.slice();
    shown.sort((a,b)=>key(a)-key(b)||a.no-b.no);
    find('.ax-tools strong').textContent = (ranks ? ranks.kind+'・CSV順位　':data.layerKind==='replay'?'3層AI 再計算（参考）　':
      data.layerKind==='new_reference'?'3層AI 生成時保存　':'3層AI未取得　')+shown.length+'/'+rows.length+'頭';
    list.replaceChildren();
    const headers=['馬番・馬名','純能力','適性','状態','展開','注目理由'];
    const head=node(list,'div',null,'ax-grid ax-header');
    headers.forEach(h=>node(head,'b',h));
    for(const r of shown){
      const entry=node(list,'details',null,'ax-entry');
      const grid=node(entry,'summary',null,'ax-grid');
      const id=node(grid,'div');
      horseLabel(id,r);
      [r.power,r.fit,r.form,r.pace].forEach((lines,i)=>{
        const cell=node(grid,'div');
        node(cell,'span',headers[i+1],'ax-mobile');
        lines.forEach((s,j)=>node(cell,j?'small':'b',s));
        if(i===2) for(const check of r.pick.checks) node(cell,'small',check,'ax-caution');
      });
      const badges=node(grid,'div');
      const pick=classify(r);
      if(pick) {
        node(badges,'span',labels[pick.group]+(pick.group>=3?'（参考）':''),pick.group===4?'ax-c4-review':'ax-c'+pick.group);
        review(r,ai(r)).reasons.forEach(t=>node(badges,'span',t,'ax-note'));
      }
      for(const w of watch(r)) node(badges,'span',w.kind+'　'+w.why,'ax-note');
      conditions.forEach((c,i)=>{ if(!(data.centralFlat && i===1) && c[2](r)) node(badges,'span',c[3](r),'ax-c'+i); });
      if (badges.childElementCount) {
        if (high(layer(r)) && !conditions[3][2](r)) node(badges,'span','3層AI上位','ax-c3');
        r.materials.forEach(v=>node(badges,'span',v,'ax-note'));
      }
      if(!badges.childElementCount) badges.textContent='—';
      const past=node(entry,'div',null,'ax-history');
      r.history.forEach((line,i)=>node(past,'div',['前走','2走前','3走前'][i]+'　'+line));
    }
  }
  // Read RFC-style quoted fields, including escaped quotes and embedded newlines.
  function parse(text) {
    let row=[], field='', quoted=false, header, kind, stamp;
    const result=new Map(), roster=new Map(rows.map(r=>[r.no,r.name]));
    if(data.withdrawn || !data.day || !/^\d{12}$/.test(data.race) || !rows.length) throw Error();
    function consume() {
      if(!header){
        header=row;
        if(new Set(header).size!==header.length) throw Error();
        return;
      }
      const get=k=>row[header.indexOf(k)];
      if(get('race_id')!==data.race) return;
      const no=get('no'), version=get('trial_version'), type=get('trial_kind');
      const batch=[type,get('source_sha256'),get('frozen_at'),get('created')].join('|');
      if(row.length!==header.length || get('date')!==data.day || get('mode')!==data.mode ||
         version!=='layered_legacy75_25_20261216_trial1' || !['retrospective_replay','prospective_prestart'].includes(type) ||
         !/^[a-f0-9]{64}$/.test(get('source_sha256')) || !get('frozen_at') || !get('created') ||
         (stamp && stamp!==batch) || result.has(no) || !roster.has(no) || roster.get(no)!==get('name') ||
         Number(get('n'))!==rows.length) throw Error();
      stamp=batch;
      kind=type==='retrospective_replay'?'後ろ向き試走':'発走前表記・未監査';
      result.set(no,{old:Number(get('old_rank')),layer:Number(get('layered_rank'))});
    }
    for(let i=0;i<=text.length;i++){
      const ch=text[i]??'\n';
      if(ch==='"'){
        if(quoted && text[i+1]==='"'){field+='"';i++;}
        else quoted=!quoted;
      } else if(!quoted && (ch===',' || ch==='\n')){
        row.push(field);field='';
        if(ch==='\n'){consume();row=[];}
      } else if(ch!=='\r') field+=ch;
    }
    if(quoted || result.size!==rows.length) throw Error();
    for(const k of ['old','layer']){
      const values=new Set([...result.values()].map(v=>v[k]));
      if(!rows.every((_,i)=>values.has(i+1))) throw Error();
    }
    result.kind=kind;
    return result;
  }
  function reset(){only.checked=false;selected=-1;draw();}
  function clear(){
    revision++;ranks=null;sort.value='ai';find('[role=status]').textContent='';reset();
  }
  file.onchange=async()=>{
    const f=file.files[0];clear();
    const id=revision;
    if(!f) return;
    try{
      if(f.size>20000000) throw Error();
      const text=await f.text();
      if(id!==revision) return;
      ranks=parse(text.replace(/^\uFEFF/,''));
      find('[role=status]').textContent=f.name+'　全頭照合済み・'+ranks.kind;
      draw();
    }catch{
      if(id!==revision) return;
      clear();file.value='';
      find('[role=status]').textContent='読込不可。20MB以内の固定5方式CSVで、対象日・レース・版・全頭の馬番・馬名・順位を確認してください。';
    }
  };
  find('[data-clear]').onclick=()=>{file.value='';clear();};
  find('[data-reset]').onclick=reset;
  only.onchange=()=>{selected=-1;draw();};
  sort.onchange=draw;
  root.addEventListener('toggle',()=>{if(root.open && !list.children.length) draw();});
  if(root.open) draw();
  else {
    try { const picks=rows.map(classify).filter(Boolean); syncLeaders(picks); if(streamlined) window.keibaComparison?.setPickupNos?.(picks.map(({r})=>r.no)); }
    catch(error) { console.warn('項目別バッジを表示できません',error); }
  }
})();
