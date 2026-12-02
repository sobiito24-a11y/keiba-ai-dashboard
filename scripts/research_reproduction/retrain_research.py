"""Exploratory chronological retraining, frozen ridge=40; no production mutation.
Jockey fractions constrain both its value and missingness coefficients to the
same-fold full-model coefficients, refitting every other coefficient.
All preprocessing is fitted on training dates only. No odds/class inputs.
"""
from pathlib import Path
import json,sys,importlib.util,argparse
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=ROOT/'outputs/research-reproduction');OUT=parser.parse_args().output
spec=importlib.util.spec_from_file_location('original',OUT/'original_unified_residual_research.py');original=importlib.util.module_from_spec(spec);spec.loader.exec_module(original)
FIELDS=['ability','fit_residual','form_residual','corner','jockey','training','rest','load_change']
RIDGE=40.;SEED=20261202

def fit_predict(train,test,fields,fixed=None):
    a=train[['feature_'+x for x in fields]].to_numpy(float);b=test[['feature_'+x for x in fields]].to_numpy(float)
    median=np.array([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0 for c in a.T])
    filled=np.where(np.isfinite(a),a,median)
    scale=np.std(filled,axis=0);scale=np.where(scale>1e-8,scale,1)
    def matrix(x):return np.column_stack([np.clip((np.where(np.isfinite(x),x,median)-median)/scale,-4,4),~np.isfinite(x),np.ones(len(x))])
    x=matrix(a);xt=matrix(b);y=train.y.to_numpy(float);n=len(fields);beta=np.zeros(x.shape[1]);free=np.ones(len(beta),bool)
    if fixed is not None:
        for idx,v in fixed.items():beta[idx]=v;free[idx]=False
    penalty=np.ones(len(beta))*RIDGE;penalty[-1]=0
    def obj(w):
        zbeta=beta.copy();zbeta[free]=w;z=x@zbeta
        return np.logaddexp(0,z).sum()-y@z+.5*np.sum(penalty*zbeta*zbeta),(x.T@(expit(z)-y)+penalty*zbeta)[free]
    opt=minimize(obj,beta[free],jac=True,method='L-BFGS-B',options={'ftol':1e-12,'gtol':1e-8,'maxiter':3000})
    if not opt.success:raise RuntimeError(opt.message)
    beta[free]=opt.x
    return expit(xt@beta),dict(fields=fields,median=median.tolist(),scale=scale.tolist(),beta=beta.tolist(),ridge=RIDGE,iterations=int(opt.nit))

def main():
    audit=pd.read_csv(OUT/'race-input-audit.csv',keep_default_na=False);assert (audit.issues=='').all()
    df=pd.read_csv(OUT/'restored-inputs.csv',dtype={'race_id':str})
    df['feature_training_rest']=df.feature_training*df.feature_rest
    configs={'full':[], 'no_fit_form':['fit_residual','form_residual'],'no_corner':['corner'],'no_training':['training'],'no_rest':['rest'],'no_load':['load_change'],'no_rest_load':['rest','load_change'],'simple':['fit_residual','form_residual','rest','load_change'],'ability_only':[x for x in FIELDS if x!='ability']}
    predictions=[];models=[]
    for mode,d in df.groupby('mode'):
        fields=[f for f in FIELDS if mode=='jra' or f!='training']
        dates=sorted(d.date.unique());warmup=2 if mode=='jra' else 3
        for date in dates[warmup:]:
            tr=d[d.date<date];te=d[d.date==date].copy()
            fullp,full=fit_predict(tr,te,fields)
            variants={key:([f for f in fields if f not in exclude],None) for key,exclude in configs.items() if key!='no_training' or mode=='jra'}
            j=fields.index('jockey')
            for ratio in [.75,.5,.25,0]:variants['jockey_'+str(int(ratio*100))]=(fields,{j:full['beta'][j]*ratio,j+len(fields):full['beta'][j+len(fields)]*ratio})
            simple_fields=[f for f in fields if f not in configs['simple']]
            for ratio in [.75,.5,.25,0]:
                sj=simple_fields.index('jockey')
                variants['simple_jockey_'+str(int(ratio*100))]=(simple_fields,{sj:full['beta'][j]*ratio,sj+len(simple_fields):full['beta'][j+len(fields)]*ratio})
            if mode=='jra':variants['training_rest_interaction']=(fields+['training_rest'],None)
            for label,(fs,fixed) in variants.items():
                p,model=(fullp,full) if label=='full' else fit_predict(tr,te,fs,fixed)
                out=te[['race_id','date','mode','no','y','p']].copy();out['model']=label;out['score']=original.coherent(te,p)
                predictions.append(out);models.append(dict(mode=mode,test_date=date,train_dates=sorted(tr.date.unique()),train_races=tr.race_id.nunique(),model=label,**model))
            # Refit the CURRENT class-free residual on earlier dates only.
            # Never use the final frozen coefficients for their own training period.
            def residual_x(f):
                z=f.groupby('race_id').pure.transform(lambda v:(v-v.mean())/max(v.std(ddof=0),1))
                return np.column_stack([np.clip(z.fillna(0)/2,-2,2),z.isna().astype(float)])
            xr=residual_x(tr);xt=residual_x(te);offset=np.log(np.clip(tr.p,1e-6,1-1e-6)/(1-np.clip(tr.p,1e-6,1-1e-6)))
            def residual_obj(beta):
                z=offset+xr@beta
                return np.sum(np.logaddexp(0,z)-tr.y*z)+RIDGE/2*(beta@beta),xr.T@(expit(z)-tr.y)+RIDGE*beta
            opt=minimize(residual_obj,np.zeros(2),jac=True,method='L-BFGS-B')
            if not opt.success:raise RuntimeError(opt.message)
            tp=np.clip(te.p,1e-6,1-1e-6);current=original.coherent(te,expit(np.log(tp/(1-tp))+xt@opt.x))
            models.append(dict(mode=mode,test_date=date,model='current_no_class_walkforward',beta=opt.x.tolist(),train_dates=sorted(tr.date.unique()),ridge=RIDGE))
            for label,p in [('saved_baseline',te.p),('saved_coherent',original.coherent(te,te.p)),('current_no_class_walkforward',current)]:
                out=te[['race_id','date','mode','no','y','p']].copy();out['model']=label;out['score']=p;predictions.append(out)
    pred=pd.concat(predictions,ignore_index=True);pred.to_csv(OUT/'retrained_predictions.csv',index=False)
    (OUT/'fold_models.json').write_text(json.dumps(models,ensure_ascii=False,indent=2),encoding='utf-8')
    metrics=[];rng=np.random.default_rng(SEED)
    for mode,d in pred.groupby('mode'):
        ref=d[d.model=='full'][['race_id','no','score']].rename(columns={'score':'reference'})
        for label,g in d.groupby('model'):
            m=dict(mode=mode,model=label,**original.metrics(g,g.score))
            jg=g.merge(ref,on=['race_id','no'],validate='one_to_one');jg['diff']=(jg.score-jg.y)**2-(jg.reference-jg.y)**2
            for cluster in ['race_id','date']:
                sums=jg.groupby(cluster)['diff'].agg(['sum','count']).to_numpy();indices=rng.integers(0,len(sums),size=(5000,len(sums)))
                sample=sums[indices];means=sample[:,:,0].sum(axis=1)/sample[:,:,1].sum(axis=1)
                m[cluster+'_ci_low'],m[cluster+'_ci_high']=np.quantile(means,[.025,.975])
            m['delta_brier_vs_full']=jg['diff'].mean();metrics.append(m)
    summary=pd.DataFrame(metrics);summary.to_csv(OUT/'retrained_metrics.csv',index=False)
    final_models=[]
    for mode,d in df.groupby('mode'):
        fields=[f for f in FIELDS if mode=='jra' or f!='training']
        for label in ['full','simple']:
            fs=[f for f in fields if f not in configs[label]]
            _,m=fit_predict(d,d,fs)
            final_models.append(dict(mode=mode,model=label,status='research_only_not_deployed',trained_through=d.date.max(),**m))
    (OUT/'final_research_models.json').write_text(json.dumps(final_models,indent=2),encoding='utf-8')
    print(summary[['mode','model','brier','delta_brier_vs_full','date_ci_low','date_ci_high']].to_string(index=False),flush=True)
    for mode,d in df.groupby('mode'):
        d[['feature_'+f for f in FIELDS]].corr().to_csv(OUT/(mode+'_feature_correlations.csv'))
    results=pd.read_csv(OUT/'inputs/20261118_結果照合一覧.csv',dtype={'レースID':str}).rename(columns={'レースID':'race_id','馬番':'no','馬名':'result_name','実4角位置':'actual_corner','実着順':'finish'})
    joined=df[df.date=='2026-11-18'].merge(results[['race_id','no','result_name','actual_corner','finish']],on=['race_id','no'],how='left',validate='one_to_one')
    assert (joined.name==joined.result_name).all()
    assert ((pd.to_numeric(joined.finish,errors='coerce')<=3).astype(int)==joined.y).all()
    joined['error']=(joined.corner4-joined.actual_corner).abs();joined['normalized_error']=joined.error/(joined.field_size-1)
    joined['field_band']=pd.cut(joined.field_size,[0,8,10,12,100],labels=['<=8','9-10','11-12','13+'])
    joined.to_csv(OUT/'corner4_matches.csv',index=False)
    stats=[]
    for group in ['all','venue','distance','field_band']:
        groups=[('all',joined)] if group=='all' else joined.groupby(group,observed=True)
        for key,g in groups:
            known=g.dropna(subset=['error']);stats.append(dict(group=group,value=str(key),races=g.race_id.nunique(),n=len(g),matched=len(known),missing=len(g)-len(known),mae=known.error.mean(),normalized_mae=known.normalized_error.mean(),exact=(known.error==0).mean(),within2=(known.error<=2).mean()))
    pd.DataFrame(stats).to_csv(OUT/'corner4_metrics.csv',index=False);print(pd.DataFrame(stats).to_string(index=False),flush=True)

if __name__=='__main__':main()
