"""Display-only experimental current-form ordering and review prompts.

No prediction scores, ranks, marks, odds or current-race outcomes are changed.
Equal-weight percentile ranks of three independently published comparison
fields, evaluated only on the full field. Missing inputs remain unranked.
"""
import math
import re


def number(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x if math.isfinite(x) else None


def annotate(cells):
    rows=list(cells.values())
    fields=(("corner",False),("average",True),("jockey_place_rate",True))
    eligible=[r for r in rows if not r.get("withdrawn")]
    pools={}
    for key,descending in fields:
        pools[key]=[v for row in eligible if (v:=number(row.get(key))) is not None]
    scored=[]
    for row in rows:
        row["current_form_rank"]=None
        row["current_form_review"]=None
        row["current_form_review_reason"]=None
        values=[number(row.get(key)) for key,_ in fields]
        if not row.get("withdrawn") and all(v is not None for v in values) and all(len(pools[k])>=2 for k,_ in fields):
            # Same tied rank for identical input; average fractional ranks.
            fractions=[]
            for (key,desc),v in zip(fields,values):
                pool=pools[key]
                better=sum(x>v if desc else x<v for x in pool)
                tied=sum(x==v for x in pool)
                fractions.append((better+(tied-1)/2)/(len(pool)-1))
            scored.append((sum(fractions)/len(fractions),row))
        pure=number(row.get("ability_rank"))
        prior=str(row.get("run_latest_finish") or "")
        corner=number(row.get("corner"))
        rate=number(row.get("jockey_place_rate"))
        n=number(row.get("jockey_sample_size"))
        good=bool(re.fullmatch(r"[123]着",prior))
        reasons=[]
        if good:
            reasons.append("前走"+prior)
        if corner is not None and corner<=5:
            reasons.append("4角想定"+str(int(corner))+"位")
        if rate is not None and n is not None and n>=20 and rate>=35:
            reasons.append("騎手複勝率35%以上（20走以上）")
        if row.get("exact_condition_status")=="好走実績あり":
            reasons.append("同場同距離好走")
        if (not row.get("withdrawn") and pure is not None and pure>=6
                and good and len(reasons)>=2):
            row["current_form_review"]="近走再確認"
            row["current_form_review_reason"]="純能力"+str(int(pure))+"位／"+"・".join(reasons)+"（参考・加点なし）"
    for score,row in scored:
        row["current_form_rank"]=1+sum(s<score-1e-10 for s,_ in scored)
    return cells
