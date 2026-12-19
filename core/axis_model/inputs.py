"""Extract only the saved pre-race fields; no race results or odds consumed."""
from pathlib import Path
import pandas as pd,numpy as np,re,unicodedata
P=Path(__file__).parent
def norm(s):return ''.join(unicodedata.normalize('NFKC',str(s)).split())
def val(s):
 if isinstance(s,(int,float)) and not isinstance(s,bool):return float(s) if np.isfinite(s) else np.nan
 m=re.match(r'^\s*([+-]?\d+(?:\.\d+)?)\s*(?:/|倍|$)',str(s).replace('−','-').replace('＋','+'))
 return float(m[1]) if m else np.nan
def finite(x):return np.isfinite(x)
def ts(s):
 try:
  p=pd.Timestamp(s);return p.tz_convert('Asia/Tokyo').tz_localize(None) if p.tzinfo else p
 except:return pd.NaT
def head(roster):
 return {(int(x['horse_no']),norm(x['horse_name'])) for x in roster}
def goodtime(r,s):
 day=str(r.get('date',''))[:10];created=ts(r.get('prediction_created_at') or s.get('prediction_created_at'));saved=ts(s.get('saved_at'));p=ts((r.get('model_b_prediction') or {}).get('scheduled_start_at'))
 if pd.isna(p):
  m=re.search(r'(\d{1,2}:\d{2})発走',str((r.get('prediction_result') or {}).get('raw_output','')))
  if m:p=ts(day+'T'+m[1])
 if pd.isna(created) or pd.isna(saved) or created>saved:return False,created,saved,p
 if str(saved.date())<day:return True,created,saved,p
 return bool(pd.notna(p) and saved<p),created,saved,p
def num(v):
 try:
  f=float(v);return f if np.isfinite(f) else np.nan
 except:return np.nan
def avg(l):return float(np.mean(l)) if len(l) else np.nan
def z(s):return str(s or '')
def date(s):return pd.to_datetime(s,errors='coerce')
def key(v):return str(v)
def records(r):return {int(x['馬番']):x for x in r.get('prediction_result',{}).get('overall_table',{}).get('records',[]) if str(x.get('馬番','')).isdigit()}
def sameclass(mode,q,run,venue,surface):
 # NAR grades comparable only same venue; JRA only central flat and same surface. Raw class rank ordering.
 if z(run.get('surface')).replace('ダート','ダ')!=surface:return False
 rv=z(run.get('racecourse') or run.get('venue'));pid=str(run.get('race_id',''))
 if mode=='nar' and rv!=venue:return False
 if mode=='jra' and rv not in ['札幌','函館','福島','新潟','東京','中山','中京','京都','阪神','小倉']:return False
 return True
def pastslots(q):
 return [x for x in q.get('_past_runs',[]) if isinstance(x,dict)]
# Read-only dashboard adapter. Use the final fixed historical lookup only
# after its last observation. Do not include names or newspaper source rows.
from functools import lru_cache
from collections import namedtuple
import hashlib,json,gzip

Closing=namedtuple("Closing","past_date finish past_surface past_distance agari_value agari_kind late3f")

class Lookup:
    def __init__(self):
        raw = gzip.decompress((P/"closing.json.gz").read_bytes())
        if hashlib.sha256(raw).hexdigest() != "68d19d658563b13ee086abd8e3fd824ffebcefad3177645a583deb5aaa4e63a2":
            raise ValueError("closing reference mismatch")
        self.index = json.loads(raw)

    def get(self, pair):
        key = hashlib.sha256("|".join(pair).encode()).hexdigest()[:24]
        row = self.index.get(key)
        return Closing(*row) if row else None

@lru_cache(maxsize=1)
def _lookup():
    return Lookup()

def agari_lookup(cut, day):
    if cut < pd.Timestamp("2026-12-01") or day < "2026-12-01":
        raise ValueError("outside reference window")
    return _lookup()

def index_features(r,s,source):
 rid=str(r['race_id']);day=str(r.get('date',''))[:10];mode=r.get('race_mode');venue=r.get('venue');horses=r.get('horses') or [];mh=(r.get('mobile_snapshot') or {}).get('horses') or []
 if len(horses)<4 or mode not in ['jra','nar'] or 'ばんえい' in str(r.get('surface')) or venue=='帯広' or str(r.get('surface')) in ['障','障害']:raise ValueError('unsupported_race')
 ok,created,saved,post=goodtime(r,s)
 if not ok or pd.isna(post):raise ValueError('timing_invalid_or_post_unknown')
 keys=head(horses);mhkeys=head(mh)
 if len(keys)!=len(horses) or len(mhkeys)!=len(mh) or keys!=mhkeys:raise ValueError('roster_mismatch')
 # The archived JRA star display is missing on several whole days. Recover only exact venue/surface/distance/turn,
 # from the pre-start recent-run strings; no ability score or result is used.
 target_surface=norm(r.get('surface',''));target_dist=str(r.get('distance',''));target_venue=norm(venue)
 rawout=str((r.get('prediction_result') or {}).get('raw_output',''));ri=(r.get('mobile_snapshot') or {}).get('race_info') or {}
 turn=norm(ri.get('turn',''));tm=re.search(r'(?:芝|ダ|ダート)\s*\d+m\s*[（(]?\s*(右|左|直線|直)',rawout)
 if turn not in ['右','左','直','直線']:turn=tm[1] if tm else ''
 turn=turn.replace('直線','直')
 m={int(h['horse_no']):h for h in mh};h0={int(h['horse_no']):h for h in horses};rows=[]
 for no,nm in keys:
  h=m[no];b=h0[no];idx=h.get('indices') or {};v=[val(idx.get('race'+str(i))) for i in [1,2,3]];valid=[z for z in v if finite(z)];mean=np.mean(valid) if valid else np.nan;recent=val(idx.get('recent3_average'));recent=mean if not finite(recent) else recent
  sv=val(idx.get('star_max_index'));marked=[v[i-1] for i in [1,2,3] if '★' in str(idx.get('race'+str(i))) and finite(v[i-1])]
  star_source='missing';star=np.nan
  if marked:
   star=max(marked);star_source='marked_recent3'
   if finite(sv) and abs(sv-star)>0.001:star=np.nan;star_source='inconsistent_star'
  elif finite(sv):
   # Explicitly saved definition. Requires same course+distance and surface in condition string.
   cond=norm(idx.get('star_max_condition',''));dist=r.get('distance');surf=r.get('surface');vn=norm(venue)
   if vn in cond and str(dist) in cond and norm(surf) in cond:star=sv;star_source='explicit_saved'
  saved_star=star
  exact=[]
  for i in [1,2,3]:
   z=norm(idx.get('race'+str(i),'')).replace('ダート','ダ')
   suffix=z.split('/',1)[-1].replace('★','')
   pat=re.fullmatch(re.escape(target_venue)+re.escape(target_surface.replace('ダート','ダ'))+re.escape(target_dist)+r'm(右|左|直線|直)',suffix)
   if pat and turn and pat[1].replace('直線','直')==turn and finite(v[i-1]):exact.append(v[i-1])
  if exact and star_source!='inconsistent_star':
   if not finite(star):star=max(exact);star_source='recovered_exact_same_condition'
   elif max(exact)!=star:star=np.nan;star_source='inconsistent_star'
  rows.append(dict(race_id=rid,date=day,mode=mode,venue=venue,no=no,name=b['horse_name'],name_norm=nm,n=len(keys),source=source,created=str(created),saved=str(saved),post=str(post),recent=recent,last=v[0],second=v[1],third=v[2],recent_weighted=np.average([z for z in v if finite(z)],weights=[w for z,w in zip(v,[.5,.3,.2]) if finite(z)]) if valid else np.nan,max3=max(valid) if valid else np.nan,distance=val(idx.get('distance_index')),course=val(idx.get('course_index')),star=star,star_saved=saved_star,star_source=star_source,target_surface=target_surface,target_distance=target_dist,target_turn=turn,raw_recent1=idx.get('race1',''),raw_recent2=idx.get('race2',''),raw_recent3=idx.get('race3',''),year_max=val(idx.get('year_max_index')),near_n=len(valid),pure=val(b.get('ability_value')),formal_rank=val(b.get('current_evaluation_rank'))))
 return pd.DataFrame(rows)
def expanded_features(r,g):
 rid=str(r['race_id'])
 qmap=records(r);bs={int(h['horse_no']):h for h in r['horses']};ms={int(h['horse_no']):h for h in (r.get('mobile_snapshot') or {}).get('horses',[])}
 if set(qmap)!=set(g.no) or any(norm(qmap[x.no]['馬名'])!=x.name_norm for x in g.itertuples()):raise ValueError('table_roster_mismatch')
 if any(norm(bs[x.no]['horse_name'])!=x.name_norm for x in g.itertuples()):raise ValueError('raw_roster_mismatch')
 day=g.date.iloc[0];cut=pd.Timestamp(g.saved.iloc[0]);mode=g['mode'].iloc[0];venue=g.venue.iloc[0];surface=g.target_surface.iloc[0]
 shadow=r.get('prediction_result',{}).get('debug_info',{}).get(mode+'_newspaper_v2_input_enriched_shadow',{}).get('horses',[])
 sm={int(x['horse_no']):x for x in shadow if str(x.get('horse_no','')).isdigit()}
 # direct saved past newspaper running positions, aligned by slot/finish, never a current race result.
 out=[];lookup=agari_lookup(cut,day)
 for x in g.itertuples():
  no=int(x.no);q=qmap[no];b=bs[no];m=ms[no];sh=sm.get(no,{})
  current_rank=num(q.get('_current_class_rank'));current_class=q.get('_current_class_label','')
  days=num(q.get('_days_since_last'));past=[];recent_runs=sh.get('recent_runs',[]) if norm(sh.get('horse_name',x.name))==x.name_norm else []
  npast=0;place=[];finish_quality=[];cq=[];class_delta=np.nan;last_comparable=False;weights=[];hist_front=[];hist_corner=[];late_gain=[];ag=[];agkind=[];ag_times=[]
  for p in pastslots(q):
   pdte=date(p.get('race_date'));pid=str(p.get('race_id',''))
   if pd.isna(pdte) or pdte>=pd.Timestamp(day) or pid==rid:continue
   pos=num(p.get('position'));label=p.get('label');npast+=1
   if pos>=1:place.append(float(pos<=3))
   pr=num(p.get('class_rank'))
   comp=sameclass(mode,q,p,venue,surface) and np.isfinite(pr) and np.isfinite(current_rank) and bool(current_class) and bool(p.get('class_label'))
   if comp:
    if label=='前走':class_delta=np.clip((pr-current_rank)/10,-2,2);last_comparable=True
    if pr>=current_rank and pos>=1:cq.append(float(pos<=3))
   past.append((p,pdte,pos,label))
   # previous date/speed/finish matching in actual newspaper evidence; as-of capture filter.
   a=lookup.get((pid,x.name_norm))
   if a is not None and pd.Timestamp(a.past_date)==pdte and (not np.isfinite(pos) or int(pos)==int(a.finish)) and str(a.past_surface)==str(p.get('surface')) and (not np.isfinite(num(p.get('distance'))) or int(p['distance'])==int(a.past_distance)):
    if a.past_surface==surface and np.isfinite(a.agari_value):
     ag.append(float(a.agari_value));agkind.append(a.agari_kind);ag_times.append(a.late3f)
  # newspaper order history with exact valid date of corresponding slot, finish and runner count.
  for pp in recent_runs:
   lab=pp.get('label');match=[v for v in past if v[3]==lab]
   if len(match)!=1:continue
   p,pdte,pos,_=match[0]
   pn=num(pp.get('head_count'));fin=num(pp.get('finish'));d=pp.get('date','')
   if not (pn>=2 and fin>=1 and fin<=pn and np.isfinite(pos) and fin==pos):continue
   if d and str(d)!=pdte.strftime('%m/%d') and str(d)!=pdte.strftime('%Y-%m-%d'):continue
   finish_quality.append(1-(fin-1)/(pn-1))
   # passing order may contain a supplementary number before '出'; use last 4 legitimate corner slots.
   cs=[int(u) for u in re.findall(r'(?<!\d)\d+(?!\d)',str(pp.get('passing_order','')))]
   if len(cs)>4:cs=cs[-4:]
   if len(cs)>=2 and all(1<=i<=pn for i in cs):
    hist_front.append(1-(cs[0]-1)/(pn-1));hist_corner.append(1-(cs[-1]-1)/(pn-1))
    late_gain.append((cs[-1]-fin)/(pn-1))
  if any('date_verified' in p for p in pastslots(q)):
   # New date-provenance input: if the actual previous run date is unknown,
   # do not misread the second/third previous run as the latest start.
   last=[(p,pdte) for p,pdte,_,label in past if label=='前走'
         and (p.get('date_verified') is True or p.get('race_date_source')=='newspaper_calendar_inferred')]
   days=(pd.Timestamp(day)-last[0][1]).days if len(last)==1 else np.nan
  elif past:
   computed=(pd.Timestamp(day)-max(a[1] for a in past)).days
   if not np.isfinite(days) or abs(days-computed)>1:days=computed
  if not 1<=days<=1000:days=np.nan
  st=str(q.get('脚質','')).strip();style={'逃':1,'先':.67,'差':.33,'追':0,'逃げ':1,'先行':.67,'差し':.33,'追込':0,'追い込み':0}.get(st,np.nan)
  corner=num(q.get('netkeiba_corner4_rank'));start=num(q.get('netkeiba_start_rank'))
  if not 1<=corner<=len(g):corner=np.nan
  if not 1<=start<=len(g):start=np.nan
  pace=str(q.get('netkeiba_pace') or q.get('_netkeiba_pace') or '')
  if pace not in ['H','M','S']:pace=''
  jockey=num(q.get('_jockey_course_place_rate'));sample=num(q.get('_jockey_course_starts'))
  if not 0<=jockey<=100:jockey=np.nan
  if not sample>=1:sample=np.nan
  rate=(jockey*sample+25*20)/(sample+20) if np.isfinite(jockey) and np.isfinite(sample) else np.nan
  jc=q.get('_jockey_changed')
  change=float(jc) if isinstance(jc,bool) else (1. if b.get('jockey_change')=='乗替' else 0. if b.get('jockey_change')=='継続' else np.nan)
  # use only saved morning course rate; sample-size correction, change indicator.
  tr=str(b.get('training_short',''));tg=re.match(r'^([ABCD])(?:\s|$)',tr)
  training=float('DCBA'.index(tg[1])) if tg else np.nan
  weight=num(q.get('_current_load_weight'));wd=num(q.get('_load_weight_change'))
  if not 40<=weight<=75:weight=np.nan
  if not -15<=wd<=15:wd=np.nan
  out.append(dict(race_id=rid,no=no,name_norm=x.name_norm,jockey_rate=jockey,jockey_n=sample,jockey_shrunk=rate,jockey_change=change,style=style,style_raw=st,pace=pace,corner4=corner,start_rank=start,history_front=avg(hist_front),history_corner=avg(hist_corner),late_gain=avg(late_gain),late_gain_n=len(late_gain),class_current=current_class,class_current_rank=current_rank,class_delta=class_delta,class_good=(sum(cq)+.66)/(len(cq)+2) if cq else np.nan,class_n=len(cq),recent_place=(sum(place)+.66)/(len(place)+2) if place else np.nan,finish_quality=avg(finish_quality),days=days,training=training,weight=weight,weight_change=wd,age=num(m.get('age')),agari=avg(ag),agari_n=len(ag),agari_past_race_n=agkind.count('past_race_3plus'),agari_condition_n=agkind.count('condition_20plus'),agari_seconds=avg(ag_times),past_n=npast))
 return g.merge(pd.DataFrame(out),on=['race_id','no','name_norm'],validate='one_to_one')
