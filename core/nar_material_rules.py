"""Fixed point-free classification from research material_rules.py (2026-12-30).
No model, odds, mark, or current result is an input.
The user interface adapter supplies only validated observations.
"""
def close(r):
 if r.get('finish')==1:return True
 m=r.get('margin')
 return None if m is None else 0<=m<=.5
def fast(r):return r.get('late_rank') is not None and r['late_rank']<=3
def front(r):return r.get('four') is not None and r['four']<=3
def rear(r):return r.get('four') is not None and r['four']>=4 and r['four']>r['head_count']/2
def suitable(r,race):
 return (r.get('venue')==race['venue'] and r.get('distance')==race['distance'] and r.get('surface')=='ダ') or r.get('class_relation') in ('同級','前走上級')

def evaluate_horse(h,race,ctx,index_top):
 runs=h['runs'];c=[r for r in runs if close(r) is True];known=sum(close(r) is not None for r in runs)
 comparable=[r for r in c if r.get('class_relation') in ('同級','前走上級')]
 same=[r for r in c if r.get('venue')==race['venue'] and r.get('distance')==race['distance'] and r.get('surface')=='ダ']
 suitable_close=[r for r in c if suitable(r,race)]
 ff=[r for r in c if front(r) and fast(r)]
 fc=[r for r in c if front(r)];bc=[r for r in c if rear(r) and fast(r)]
 lc=[r for r in c if fast(r)]
 all_lower=bool(c) and all(r.get('class_relation')=='前走下級' for r in c)
 strong_support=bool(ff or len(fc)>=2 or len(lc)>=2 or index_top is True or bc)
 context=bool(suitable_close)
 # A crowded pace does not make a front-only prior record a sufficient strong cue.
 front_only=bool(len(fc)>=2 and not(ff or len(lc)>=2 or index_top is True or bc))
 if ctx['pace']=='先行競合' and front_only:strong_support=False
 # Positive information does not vanish when another material is unknown.
 if len(c)>=2 and context and strong_support and not all_lower:
  label='有力'
 elif len(c)>=2 or (len(c)>=1 and context and strong_support):
  label='相手候補'
 elif known<2:
  label='資料不足'
 else:
  label='材料不足'
 good=[];caution=[];unknown=[]
 if c:good.append(f'勝・僅差{len(c)}走')
 if comparable:good.append(f'同級以上で僅差{len(comparable)}走')
 if same:good.append(f'同場同距離で僅差{len(same)}走')
 if ff:good.append(f'4角前3＋上がり3位内＋僅差{len(ff)}走')
 elif len(fc)>=2:good.append(f'4角前3＋僅差{len(fc)}走')
 if bc:good.append(f'後方＋上がり3位内＋僅差{len(bc)}走')
 if len(lc)>=2:good.append(f'上がり3位内＋僅差{len(lc)}走')
 if index_top is True:good.append('近走指数上位3頭（同値含む）')
 if h.get('days_since') is not None and h['days_since']>=90:caution.append('休養90日以上')
 if h.get('load_change') is not None and h['load_change']>=2:caution.append('斤量+2kg以上')
 if all_lower:caution.append('僅差実績は確認済み下級のみ')
 if ctx['pace']=='先行競合' and front_only:caution.append('先行競合・末脚等の補強材料なし')
 direct=ctx['decisive'].get(str(h['no']),{'wins':[],'losses':[]})
 if direct['wins']:good.append('同条件過去対戦先着:'+','.join(map(str,direct['wins'])))
 if direct['losses']:caution.append('同条件過去対戦で後着:'+','.join(map(str,direct['losses'])))
 if h.get('jockey_change'):caution.append('乗替あり（強弱未判定）')
 if h.get('jockey_rate') is not None and h['jockey_rate']>=35:good.append('同条件騎手複勝率35%以上（20走以上）')
 if known<2:unknown.append('僅差の確認2走未満')
 if not any(r.get('class_relation') in ('同級','前走上級','前走下級') for r in runs):unknown.append('比較可能なクラス資料なし')
 if not any(r.get('four') is not None for r in runs):unknown.append('4角未確認')
 if not any(r.get('late_rank') is not None for r in runs):unknown.append('上がり順位未確認')
 if index_top is None:unknown.append('近走指数比較不能')
 if h.get('jockey_rate') is None:unknown.append('同条件騎手率未確認')
 if h.get('days_since') is None:unknown.append('休養間隔未確認')
 return {'no':int(h['no']),'name':h['name'],'label':label,'good':good,'caution':caution,'unknown':unknown,'close_count':len(c),'close_known':known,'context_close':context,'index_top3':index_top,'front_close_fast_count':len(ff),'behind_close_fast_count':len(bc),'direct_wins':direct['wins'],'direct_losses':direct['losses']}

def classify_race(r,ctx):
 rows=sorted(r['ranked'],key=lambda h:h['no'])
 raw=[h['weighted_index'] for h in rows if h['weighted_index'] is not None];scores=sorted(raw,reverse=True)
 # Use existing measured time indices only as a factual relative rank, not a composite ability score.
 cutoff=scores[min(len(scores),3)-1] if len(scores)>=3 else None
 marks=[]
 for h in rows:
  idx=h['weighted_index'];top=None if cutoff is None or idx is None else idx>=cutoff
  marks.append(evaluate_horse(h,r,ctx,top))
 return {'race_id':r['race_id'],'date':r['date'],'venue':r['venue'],'race_no':r['race_no'],'distance':r['distance'],'head_count':len(rows),'pace':ctx['pace'],'rows':marks}
