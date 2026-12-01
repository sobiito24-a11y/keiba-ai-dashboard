"""Retrospective research only: one 3-place score, no live prediction hookup.
Input columns must be independently audited pre-race rows (see research notes).
"""
import numpy as np
import pandas as pd
from scipy.special import expit, logit
from scipy.optimize import minimize

FEATURES = ('ability_z','course_top','course_start','history_known','class_delta','group_delta','class_rel_index','class_level_index')
SCALES = np.array([2., 3., 3., 3., 3., 15., 30., 50.])
RIDGE = 40.0

def arrays(frame):
    raw = frame[list(FEATURES)].to_numpy(dtype=float)
    known = np.isfinite(raw)
    x = np.clip(np.where(known,raw,0)/SCALES,-2,2)
    return np.column_stack((x,~known)),logit(np.clip(frame.p.to_numpy(float),1e-6,1-1e-6))

def fit(frame, ridge=RIDGE):
    x, offset = arrays(frame)
    y = frame.y.to_numpy(float)
    def objective(beta):
        z = offset+x@beta
        return (np.sum(np.logaddexp(0,z)-y*z)+ridge/2*(beta@beta), x.T@(expit(z)-y)+ridge*beta)
    result = minimize(objective,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B')
    if not result.success: raise RuntimeError(result.message)
    return result.x

def predict(frame, beta):
    x, offset=arrays(frame)
    return expit(offset+x@beta)

def coherent(frame, scores):
    """Force expected total top-3 count to 3, by a common race logit shift.
    Complete races only; this preserves order and is not proof of calibration.
    """
    f=frame.reset_index(drop=True)
    result=np.empty(len(f))
    for _,g in f.groupby('race_id',sort=False):
        idx=g.index.to_numpy()
        if len(idx)<=3: raise ValueError('race must contain more than three runners')
        z=logit(np.clip(np.asarray(scores)[idx],1e-6,1-1e-6))
        lo,hi=-40.,40.
        for _ in range(55):
            mid=(lo+hi)/2
            if expit(z+mid).sum()>3: hi=mid
            else: lo=mid
        result[idx]=expit(z+(lo+hi)/2)
    return result

def metrics(frame, scores):
    f=frame.assign(score=np.asarray(scores));y=f.y.to_numpy(float);p=np.clip(f.score.to_numpy(float),1e-9,1-1e-9)
    ordered=f.sort_values(['race_id','score','no'],ascending=[True,False,True]);races=f.race_id.nunique()
    return dict(races=races,n=len(f),brier=np.mean((p-y)**2),logloss=-np.mean(y*np.log(p)+(1-y)*np.log(1-p)),top1=ordered.groupby('race_id').head(1).y.mean(),top3=ordered.groupby('race_id').head(3).y.sum()/(3*races),top5=ordered.groupby('race_id').head(5).y.sum()/(3*races))

def walk_forward(frame):
    required=['race_id','date','mode','no','y','p']+list(FEATURES)
    if not set(required)<=set(frame): raise ValueError('missing input columns')
    if frame.duplicated(['race_id','no']).any() or not frame.y.isin([0,1]).all() or not frame.p.between(0,1).all(): raise ValueError('invalid/duplicate rows')
    groups=frame.groupby('race_id');stats=groups.agg(y=('y','sum'),n=('y','size'),dates=('date','nunique'),modes=('mode','nunique'))
    if not ((stats.y==3)&(stats.n>3)&(stats.dates==1)&(stats.modes==1)).all(): raise ValueError('incomplete or conflicting race')
    out=[]
    for mode, d in frame.groupby('mode'):
        dates=sorted(d.date.unique());warmup=2 if mode=='jra' else 3
        for day in dates[warmup:]:
            train=d[d.date<day];test=d[d.date==day].copy();beta=fit(train)
            test['baseline']=test.p;test['baseline_coherent']=coherent(test,test.p)
            test['unified_offset']=predict(test,beta);test['unified_coherent']=coherent(test,test.unified_offset)
            test['train_races']=train.race_id.nunique();out.append(test)
    return pd.concat(out,ignore_index=True)

if __name__=='__main__':
    import sys
    df=pd.read_csv(sys.argv[1],dtype={'race_id':str});out=walk_forward(df)
    rows=[]
    for mode,d in out.groupby('mode'):
        for model in ('baseline','baseline_coherent','unified_offset','unified_coherent'):
            rows.append(dict(mode=mode,model=model,**metrics(d,d[model])))
    report=pd.DataFrame(rows);print(report.to_string(index=False));report.to_csv(sys.argv[2],index=False)
    out.to_csv(sys.argv[3],index=False)
