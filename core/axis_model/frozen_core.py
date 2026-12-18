import pandas as pd,numpy as np
from scipy.special import expit,ndtr
BASE=['recent','max3']
COND=['distance','course','star','distance_residual','course_residual','star_residual','class_good','class_delta']
RACE=['jockey_shrunk','jockey_change','style','corner_front','start_front','history_front','history_corner','late_gain','agari','style_pressure','corner_pressure','late_pressure','agari_pressure','log_rest','rest_short','rest_long','rest_verylong','rest_training','training','weight','weight_change','age']
SCEN=np.array([-1.,0.,1.])
def scale(v,method='rank'):
 v=pd.Series(v,dtype=float);m=v.notna();a=pd.Series(.5,index=v.index)
 if m.sum()>1 and v[m].nunique()>1:
  a.loc[m]=(v[m].rank(method='average')-1)/(m.sum()-1) if method=='rank' else ndtr(((v[m]-v[m].mean())/max(v[m].std(ddof=0),1e-8)).clip(-3,3))
 return a.to_numpy()
def center(v,k=1):
 v=pd.Series(v,dtype=float);m=v.notna()
 return ((v-v[m].mean())*k).fillna(0).clip(-1,1).to_numpy() if m.any() else np.zeros(len(v))
def pressure(g):
 s=g['style'].dropna();n=len(g)
 share=float(s.ge(.67).mean()) if len(s) else .35
 escape=int(s.ge(.99).sum())
 # field pressure is a continuous heuristic, not an observed actual pace.
 f=np.clip((share-.35)*2+.14*(escape-1),-1,1)
 # NAR provider pace almost invariant; no use of that field for NAR.
 pp=g.pace.dropna().mode();p={'S':-1.,'M':0.,'H':1.}.get(pp.iloc[0],np.nan) if len(pp) else np.nan
 h=.65*f+.35*p if g['mode'].iloc[0]=='jra' and np.isfinite(p) else f
 w=np.exp(-.5*((SCEN-h)/.65)**2);w/=w.sum()
 return float(h),w,share,escape
def vectors(g,method):
 a=np.stack([scale(g[c],method)-.5 for c in BASE],axis=1)
 a0=.7*a[:,0]+.3*a[:,1]
 # missing condition no gain or penalty, never interpret missing as failed experience.
 ca=[]
 for k in ['distance','course','star']:ca.append(scale(g[k],method)-.5)
 for k,z in zip(['distance','course','star'],ca.copy()):
  ca.append(np.where(g[k].notna(),z-a0,0))
 ca += [scale(g.class_good,method)-.5,center(g.class_delta,.5)]
 C=np.stack(ca,axis=1)
 n=len(g);f,w,share,escape=pressure(g)
 x={}
 x['jockey_shrunk']=scale(g.jockey_shrunk,method)-.5;x['jockey_change']=center(g.jockey_change)
 x['style']=center(g['style']);x['corner_front']=center(1-(g.corner4-1)/(n-1));x['start_front']=center(1-(g.start_rank-1)/(n-1))
 x['history_front']=scale(g.history_front,method)-.5;x['history_corner']=scale(g.history_corner,method)-.5
 x['late_gain']=scale(g.late_gain,method)-.5;x['agari']=scale(g.agari,method)-.5
 x['log_rest']=scale(np.log1p(g.days),method)-.5
 for k,mask in [('rest_short',g.days.le(9)),('rest_long',g.days.ge(70)),('rest_verylong',g.days.ge(120))]:x[k]=center(mask.astype(float).where(g.days.notna()))
 x['rest_training']=center((g.training-1.5)/3*g.days.ge(70).astype(float).where(g.days.notna()))
 x['training']=center(g.training,1/3);x['weight']=scale(g.weight,method)-.5;x['weight_change']=center(g.weight_change,.25);x['age']=scale(g.age,method)-.5
 def rx(p):
  z=x.copy()
  for out,in_ in [('style_pressure','style'),('corner_pressure','corner_front'),('late_pressure','late_gain'),('agari_pressure','agari')]:z[out]=x[in_]*p
  return np.stack([z[k] for k in RACE],axis=1)
 return a,C,rx(f),np.stack([rx(p) for p in SCEN],axis=1),np.repeat(w[None,:],n,axis=0),f,share,escape

na,nc,nr=len(BASE),len(COND),len(RACE)
def predict(p,w,family):
 a=p['A']@w[:na];c=p['C']@w[na:na+nc];r=p['R']@w[na+nc:]
 if family=='linear':
  A=100*expit(a);C=100*expit(c);R=100*expit(r);s=a+c+r;point=100*expit(s/2)
  slow=med=fast=np.zeros(len(s))+np.nan
 else:
  A=100*(.15+.85*expit(a));C=100*expit(c);sr=p['RS']@w[na+nc:];pr=expit(sr)
  slow,med,fast=(100*pr[:,j] for j in range(3))
  R=100*(p['W']*pr).sum(axis=1) if family=='scenario' else 100*expit(r)
  q=(A/100)*(C/50)*(R/50)
  # neutral/reference 0.575 maps to 50. Not probability.
  point=100*q/(q+.575);s=3*np.log(np.maximum(q,1e-15))
 return s,point,A,C,R,slow,med,fast
