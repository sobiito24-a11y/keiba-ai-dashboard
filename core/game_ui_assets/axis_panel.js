;(() => {
  const root = document.getElementById('axis-panel');
  if (!root) return;
  const launch = document.getElementById('axis-launch');
  if (launch) {
    launch.addEventListener('click', () => { root.open = !root.open; });
    root.addEventListener('toggle', () => {
      launch.setAttribute('aria-expanded', String(root.open));
      launch.textContent = root.open ? '4軸比較 ▴' : '4軸比較 ▾';
    });
    for (const radio of document.querySelectorAll('input[name="lineup-view"]')) {
      radio.addEventListener('click', () => { root.open = false; });
    }
  }
  const find = selector => root.querySelector(selector);
  const data = JSON.parse(root.dataset.source);
  const rows = data.rows, filters = find('.ax-filters'), list = find('.ax-list');
  const sort = find('select'), only = find('[type=checkbox]'), file = find('[type=file]');
  let ranks = null, selected = -1, revision = 0;
  const ai = r => ranks ? ranks.get(r.no).old : r.ai;
  const layer = r => ranks ? ranks.get(r.no).layer : r.layer;
  const high = n => n >= 1 && n <= 3;
  const conditions = [
    ['純能力上位・AI4位以下','純能力3位以内',r => high(r.pure) && ai(r)>=4, r => '純能力'+r.pure+'位・AI'+ai(r)+'位'],
    ['前走中央で6着以下','地方出走・純能力3位以内',r => high(r.pure) && r.prev,r => '前走'+r.prev],
    ['休み明けの上位馬','70日以上・純能力3位以内',r => high(r.pure) && r.rest>=70,r => '休み明け '+r.rest+'日'],
    ['3層AIで上位に浮上','AI4〜6位・3層AI3位以内',r => ai(r)>=4 && ai(r)<=6 && high(layer(r)),r => '3層AI '+layer(r)+'位'],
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
  let picking = false;
  const labels = ['軸候補','相手候補','注目候補','穴候補'];
  const pct = (x,n) => n ? (100*x/n).toFixed(1)+'%（'+x+'/'+n+'）' : '未確認';
  function classify(r) {
    const rank=ai(r), p=r.pick;
    if(!Number.isInteger(rank) || rank<1) return null;
    const evidence=[];
    if(high(r.pure)) evidence.push('純能力'+r.pure+'位');
    if(high(p.star)) evidence.push('★同条件'+p.star+'位');
    if(p.last) evidence.push('前走'+p.last);
    if(p.corner>=1 && p.corner<=4) evidence.push('想定4角'+p.corner+'番手');
    let group;
    if(evidence.length>=2 && rank<=3) group=rank===1?0:1;
    else if(evidence.length>=2 && rank<=6 && high(layer(r))) group=2;
    else if(rank>=4 && r.match===true) group=3;
    else return null;
    const notes = r.match && rank>=4 ? [...new Set([...evidence,...r.materials])] : evidence;
    return {r,group,notes};
  }
  function renderPicks() {
    const picks=rows.map(classify).filter(Boolean).sort((a,b)=>a.group-b.group || ai(a.r)-ai(b.r));
    const cards=find('.ax-pick-cards'), stats=find('.ax-pick-stats');
    cards.replaceChildren();
    stats.replaceChildren();
    const mode=data.mode==='jra'?'中央':'地方';
    find('.ax-pick-count').textContent = picks.length ?
      picks.length+'頭　'+mode+'・過去の3着内率' : 'ピックアップ馬なし';
    if(!picks.length) picking=false;
    pickOnly.disabled=!picks.length;
    pickOnly.setAttribute('aria-pressed',String(picking));
    pickOnly.textContent=picking?'全頭に戻る':'候補だけ比較';
    for (const [i,label] of labels.entries()) {
      const h=data.history[label];
      if(!h) continue;
      const box=node(stats,'div');
      node(box,'b',label+'　'+h.races+'R');
      node(box,'small','1着 '+pct(h.win,h.wn));
      node(box,'small','3着内 '+pct(h.hit,h.n));
      node(box,'small','AI'+[1,2,4][i]+'位から順に選ぶと '+pct(h.base,h.n));
    }
    if(!picks.length) node(cards,'small','条件がそろった馬はいません。未確認の項目は加算しません。');
    for (const {r,group,notes} of picks) {
      const card=node(cards,'div',null,'ax-pick ax-c'+group);
      const title=node(card,'div');
      node(title,'span',labels[group]+(group===3?'・参考':''));
      horseLabel(title,r);
      node(card,'small','AI '+ai(r)+'位　3層AI '+(layer(r)?layer(r)+'位':'未確認'));
      node(card,'div',notes.join(' ／ '),'ax-pick-notes');
      const caveats=[...r.pick.checks];
      if(!r.rest) caveats.push('間隔未確認');
      if(r.rest>=70 && !caveats.some(t=>t.startsWith('休み明け'))) caveats.push('休み明け '+r.rest+'日');
      if(!layer(r)) caveats.push('3層未確認');
      if(caveats.length) node(card,'small','確認点　'+caveats.join('・'),'ax-caution');
      const h=data.history[labels[group]];
      node(card,'small',h?'過去3着内 '+pct(h.hit,h.n):'末脚の履歴不足・精度未検証','ax-pick-rate');
    }
    return new Set(picks.map(x=>x.r.no));
  }
  pickOnly.onclick=()=>{picking=!picking;selected=-1;only.checked=false;draw();};
  function draw() {
    const picked=renderPicks();
    filters.replaceChildren();
    conditions.forEach(([label, hint, test],i) => {
      const hits = rows.filter(test);
      const missing = [!rows.some(r=>ai(r)) || !rows.some(r=>r.pure),
        data.mode!=='nar' || !rows.some(r=>r.pure),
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
      b.onclick = () => {picking=false; selected = selected===i ? -1:i; only.checked=false; draw();};
    });
    sort.querySelector('[value=layer]').disabled = !ranks && !data.layerKind;
    const pool=rows.filter(r=>ai(r)>=4);
    const unknown=pool.filter(r=>r.match==null).length;
    find('.ax-cover').textContent=pool.length ?
      '適性・展開　AI4位以下 '+pool.length+'頭中 '+unknown+'頭は判定保留'+
      (unknown ? '（同条件・末脚などが未取得。馬一覧の一括更新で補完）':'') : '適性・展開　AI4位以下の対象なし／順位未取得';
    const key = r => Number(({ai:ai(r),pure:r.pure,no:r.no,layer:layer(r)})[sort.value] ?? 999);
    const shown = rows.filter(r => picking ? picked.has(r.no) : selected>=0 ? conditions[selected][2](r) :
      !only.checked || conditions.some(c=>c[2](r))).sort((a,b)=>key(a)-key(b)||a.no-b.no);
    find('.ax-tools strong').textContent = (ranks ? ranks.kind+'・CSV順位　':data.layerKind==='replay'?'3層AI 再計算（参考）　':
      data.layerKind==='new_reference'?'3層AI 生成時保存　':'3層AI未取得　')+shown.length+'/'+rows.length+'頭';
    list.replaceChildren();
    const headers=['馬番・馬名','純能力','適性','状態','展開','注目理由'];
    const head=node(list,'div',null,'ax-grid ax-header');
    headers.forEach(h=>node(head,'b',h));
    const rank = n => n ? n+'位':'—';
    for(const r of shown){
      const entry=node(list,'details',null,'ax-entry');
      const grid=node(entry,'summary',null,'ax-grid');
      const id=node(grid,'div');
      horseLabel(id,r);
      node(id,'small','AI '+rank(ai(r))+'　3層AI '+rank(layer(r)));
      [r.power,r.fit,r.form,r.pace].forEach((lines,i)=>{
        const cell=node(grid,'div');
        node(cell,'span',headers[i+1],'ax-mobile');
        lines.forEach((s,j)=>node(cell,j?'small':'b',s));
      });
      const badges=node(grid,'div');
      conditions.forEach((c,i)=>{ if(c[2](r)) node(badges,'span',c[3](r),'ax-c'+i); });
      if (badges.childElementCount) {
        if (high(layer(r)) && !conditions[3][2](r)) node(badges,'span','3層AI '+layer(r)+'位','ax-c3');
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
  function reset(){picking=false;only.checked=false;selected=-1;draw();}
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
  only.onchange=()=>{picking=false;selected=-1;draw();};
  sort.onchange=draw;
  root.addEventListener('toggle',()=>{if(root.open && !list.children.length) draw();});
})();
