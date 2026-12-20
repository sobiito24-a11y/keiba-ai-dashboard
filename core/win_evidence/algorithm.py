"""Independent read-only prospective trial; does not alter Dashboard/Mobile predictions."""
from __future__ import annotations
import argparse, csv, hashlib, json, math, re, sys, unicodedata, zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .validation import attach,KEY

VERSION='win_evidence_20261220_shadow1'
METHODS={
 'calibration':[],
 'pickup':['formal','check'],
 'development':['dev_plus','dev_caution'],
 'weight':['weight_decr','weight_2','weight_unknown','drop_front'],
 'growth_near':['growth','growth_known','near_good','near_seen','jockey_same'],
 'combined':['formal','check','dev_plus','dev_caution','weight_decr','weight_2','weight_unknown','drop_front','growth','growth_known','near_good','near_seen','jockey_same']}
def norm(s):return ''.join(unicodedata.normalize('NFKC',str(s)).split())
def dt(s):
 x=datetime.fromisoformat(str(s).replace('Z','+00:00'))
 return x if x.tzinfo else x.replace(tzinfo=timezone(timedelta(hours=9)))
def num(x):
 try:
  f=float(x);return f if math.isfinite(f) else float('nan')
 except (TypeError,ValueError):return float('nan')
def sha(b):return hashlib.sha256(b).hexdigest()
def extract(r,saved_at):
 rid=str(r['race_id']);mode=r['race_mode'];hs=r['horses'];m=r['mobile_snapshot'];p=m['independent_ai_v3'];d=m['race_development_display']
 if mode not in ('jra','nar') or not re.fullmatch(r'\d{12}',rid):raise ValueError('identity')
 post=dt(p['input']['post_time'])
 if not (dt(saved_at)<post and dt(d['generated_at'])<post):raise ValueError('source not saved before start')
 if not (dt(d['generated_at'])<=dt(saved_at)+timedelta(seconds=5) and dt(p['generated_at'])<=dt(saved_at)+timedelta(seconds=5)):raise ValueError('source later than save')
 if str(d['race_id'])!=rid or d['race_mode']!=mode:raise ValueError('development identity')
 aview=[dict(no=str(h['horse_no']),name=h['horse_name'],mode=mode,odds=h.get('odds_at_prediction')) for h in hs]
 winv=attach(aview,p,race_id=rid)
 if any(h[KEY] is None for h in winv):raise ValueError('win packet invalid')
 roster={int(h['no']):norm(h['name']) for h in winv}
 dev={int(h['horse_no']):h for h in d['horses']};mh={int(h['horse_no']):h for h in m['horses']}
 if len(dev)!=len(d['horses']) or len(mh)!=len(m['horses']) or set(dev)!=set(mh) or set(dev)!=set(roster) or any(norm(dev[k]['horse_name'])!=roster[k] or norm(mh[k]['horse_name'])!=roster[k] for k in roster):raise ValueError('development roster')
 if any(type(v.get('formal_candidate')) is not bool or type(v.get('selected_check')) is not bool for v in dev.values()):raise ValueError('pickup fields unavailable')
 formals={k for k,v in dev.items() if v['formal_candidate']};refs={k for k,v in dev.items() if v['selected_check'] and k not in formals}
 if len(formals)>min(5,len(roster)):raise ValueError('formal ambiguous')
 plus={int(h['horse_no']) for h in d['development_plus_horses']};caution={int(h['horse_no']) for h in d['development_caution_horses']}
 if not (plus|caution)<=set(roster) or any(norm(h['horse_name'])!=roster[int(h['horse_no'])] for h in d['development_plus_horses']+d['development_caution_horses']):raise ValueError('development pick identity')
 preds={int(h['horse_no']):h for h in p['horses']};inputs={int(h['horse_no']):h for h in p['input']['horses']}
 rows=[]
 for h in winv:
  no=int(h['no']);val=preds[no];iv=inputs[no];mm=mh[no]
  runs=mm.get('recent_races',[])[:3];last=[num(x.get('time_index')) for x in runs]
  known=len(last)>=3 and all(math.isfinite(x) for x in last)
  up=known and last[0]>last[1]>last[2]
  near=[x for x in runs if str(x.get('surface'))==str(r.get('surface')) and (match:=re.search(r'[0-9]+',str(x.get('distance')))) and 0<abs(int(match[0])-int(r['distance']))<=200]
  near_good=any(str(x.get('finish')) in ('1着','2着','3着','1','2','3') for x in near)
  w=num(iv.get('load_change'));corner=num(iv.get('corner4'));front=math.isfinite(corner) and corner<=4
  pp=num(val['place'])
  if not 0<pp<1:raise ValueError('place probability invalid')
  feature=dict(formal=int(no in formals),check=int(no in refs),dev_plus=int(no in plus),dev_caution=int(no in caution),weight_decr=int(math.isfinite(w) and w<0),weight_2=int(math.isfinite(w) and w<=-2),weight_unknown=int(not math.isfinite(w)),drop_front=int(front and math.isfinite(w) and w<0),growth=int(up),growth_known=int(known),near_good=int(near_good),near_seen=int(bool(near)),jockey_same=int(mm.get('jockey_change') is False))
  rows.append(dict(no=no,name=h['name'],win_p=h[KEY],place_p=pp,features=feature,weight_delta=w if math.isfinite(w) else None,corner=corner if math.isfinite(corner) else None,extra_mark=mm.get('resolved_mark',{}).get('group')=='追加候補'))
 return rows,post,p,d
def load_coef(path):
 rows=list(csv.DictReader(path.open(encoding='utf-8-sig')));sets={}
 for row in rows:
  k=(row['mode'],row['target'],row['method']);feature=row['feature'];c=float(row['coefficient'])
  if not math.isfinite(c) or feature in sets.setdefault(k,{}):raise ValueError('invalid coefficient')
  sets[k][feature]=c
 for mode in ('jra','nar'):
  for target in ('win','place'):
   for method,features in METHODS.items():
    expected=set(features)|{'log_baseline_delta'}|({'intercept'} if target=='place' else set())
    if set(sets[(mode,target,method)])!=expected:raise ValueError('coefficient shape')
 return sets
def sig(x):return 1/(1+math.exp(-max(-700,min(700,x))))
def predict(rows,mode,sets):
 result={}
 for target in ('win','place'):
  base=[r[target+'_p'] for r in rows]
  result[target]={'original':base}
  for method,features in METHODS.items():
   coef=sets[(mode,target,method)]; logits=[]
   for r,p in zip(rows,base):
    p=max(1e-9,min(1-1e-9,p))
    l=math.log(p) if target=='win' else math.log(p/(1-p))
    logits.append(l*(1+coef['log_baseline_delta'])+sum(coef[f]*r['features'][f] for f in features)+coef.get('intercept',0))
   if target=='win':
    v=[math.exp(z-max(logits)) for z in logits];prob=[a/sum(v) for a in v]
   else:
    lo,hi=-40.,40.
    for _ in range(45):
     mid=(lo+hi)/2
     if sum(sig(z+mid) for z in logits)<3:lo=mid
     else:hi=mid
    prob=[sig(z+(lo+hi)/2) for z in logits]
   result[target][method]=prob
 return result
