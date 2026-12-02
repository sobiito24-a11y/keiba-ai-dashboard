"""Read-only reproduction; never mutates production models or source archives."""
from pathlib import Path
import sys, json, hashlib, zipfile, subprocess, shutil, importlib.util, argparse
import pandas as pd
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--repo',type=Path,default=ROOT/'work/keiba-ai-dashboard')
parser.add_argument('--output',type=Path,default=ROOT/'outputs/research-reproduction')
parser.add_argument('--inputs',type=Path,default=Path('C:/Users/28011/Downloads'))
parser.add_argument('--archives',type=Path,default=Path('Z:/Profile/Documents/Codex/Keiba_AI_Data/morning'))
parser.add_argument('--original-code',type=Path)
args=parser.parse_args();REPO=args.repo;OUT=args.output
OUT.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(REPO))
from core.independent_ai import artifact,digest,features,probabilities
from core.independent_ai_sabcd import _source_is_prestart

def main():
    source=args.inputs
    names=['unified_ai_verified_research_rows.csv','walk_forward_rows.csv','walk_forward_metrics.csv','unified_ai_holdout_rows.csv','unified_ai_research_metrics.csv','20261107_08_all_horse_features_vs_results.csv','20261118_結果照合一覧.csv']
    inputs=OUT/'inputs';inputs.mkdir(exist_ok=True)
    manifest=[]
    for name in names:
        raw=(source/name).read_bytes();(inputs/name).write_bytes(raw)
        manifest.append(dict(file=name,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))
    (OUT/'input-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    frame=pd.read_csv(inputs/names[0],dtype={'race_id':str})
    assert manifest[0]['sha256']=='cd7b51090cae8c49fbc9030a0790b229994f1669968b12ae1fafd27e8c3f1610'
    assert len(frame)==4742 and frame.race_id.nunique()==401
    assert not frame.duplicated(['race_id','no']).any()
    raw=args.original_code.read_bytes() if args.original_code else subprocess.check_output(['git','-C',str(REPO),'show','origin/research/unified-assessment-20261201:scripts/unified_residual_research.py'])
    code=OUT/'original_unified_residual_research.py';code.write_bytes(raw)
    spec=importlib.util.spec_from_file_location('original',code);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    result=module.walk_forward(frame)
    result.to_csv(OUT/'reproduced_walk_forward_rows.csv',index=False)
    old=pd.read_csv(inputs/'walk_forward_rows.csv',dtype={'race_id':str})
    joined=result.merge(old,on=['race_id','no'],suffixes=('_new','_old'),validate='one_to_one')
    diffs={c:float((joined[c+'_new']-joined[c+'_old']).abs().max()) for c in ['baseline','baseline_coherent','unified_offset','unified_coherent']}
    print('walk_forward',len(result),result.race_id.nunique(),diffs,flush=True)
    (OUT/'reproduction-differences.json').write_text(json.dumps(diffs,indent=2),encoding='utf-8')
    audits=[];restored=[];packets=[]
    base=args.archives
    bundle=artifact()
    for day,fg in frame.groupby('date'):
        date=str(day).replace('-','');file=base/date/(date+'_all.keiba')
        with zipfile.ZipFile(file) as z:snapshot=json.loads(z.read('snapshot.json'))
        preserved=OUT/'archives'/date/file.name;preserved.parent.mkdir(parents=True,exist_ok=True)
        if file.resolve()!=preserved.resolve():shutil.copyfile(file,preserved)
        races={str(r['race_id']):r for r in snapshot['races']}
        file_hash=hashlib.sha256(file.read_bytes()).hexdigest()
        for rid,g in fg.groupby('race_id'):
            issues=[];r=races.get(rid);p=(r or {}).get('mobile_snapshot',{}).get('independent_ai_v3',{})
            packet=p.get('input',{});hs=sorted(packet.get('horses',[]),key=lambda h:int(h['horse_no']))
            if not p:issues.append('missing_packet')
            if not _source_is_prestart(p,g.iloc[0]['mode'],rid):issues.append('not_verified_prestart')
            if p.get('model_hash')!=digest(bundle):issues.append('model_hash')
            if p.get('input_hash')!=digest(packet):issues.append('input_hash')
            if set(g.no.astype(int))!={int(h['horse_no']) for h in hs}:issues.append('field_mismatch')
            if len({h['horse_no'] for h in hs})!=len(hs):issues.append('duplicate_horse')
            if hs:
                f=features([dict(h,mode=g.iloc[0]['mode']) for h in hs]);probs=probabilities(f,bundle['models'][g.iloc[0]['mode']]['place'])
                for h,feat,prob in zip(hs,f,probs):
                    match=g[g.no==int(h['horse_no'])]
                    if len(match)!=1:continue
                    row=match.iloc[0]
                    if str(row['name'])!=str(h.get('name')):issues.append('name_mismatch')
                    if abs(row.p-prob)>1e-8:issues.append('probability_mismatch')
                    if not (pd.isna(row.pure) and h.get('pure') is None) and (h.get('pure') is None or abs(row.pure-h['pure'])>1e-8):issues.append('pure_mismatch')
                    restored.append(dict(race_id=rid,date=day,mode=row['mode'],venue=row.venue,no=int(row.no),name=row['name'],y=row.y,p=row.p,distance=(r or {}).get('distance'),field_size=len(hs),**{k:v for k,v in h.items() if k not in ['mode','name']},**{'feature_'+k:v for k,v in feat.items()}))
            audits.append(dict(race_id=rid,source=str(file),source_sha256=file_hash,input_hash=p.get('input_hash'),generated_at=p.get('generated_at'),post_time=packet.get('post_time'),issues=';'.join(sorted(set(issues)))))
            packets.append(dict(race_id=rid,prediction=p))
    audit=pd.DataFrame(audits);audit.to_csv(OUT/'race-input-audit.csv',index=False)
    pd.DataFrame(restored).to_csv(OUT/'restored-inputs.csv',index=False)
    (OUT/'saved-packets.json').write_text(json.dumps(packets,ensure_ascii=False),encoding='utf-8')
    print('audits',audit.issues.value_counts().to_dict(),flush=True)
    print('restored',len(restored),flush=True)

if __name__=='__main__':main()
