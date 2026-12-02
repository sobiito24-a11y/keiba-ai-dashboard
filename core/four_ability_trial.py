"""Experimental descriptive four-axis comparison, NOT a calibrated prediction.

Use dated four_ability_facts only. The equal-weight rule and thresholds
are hypotheses, not trained coefficients. Do not overwrite any saved rank.
"""
from math import isfinite

AXES = ("base", "condition", "class", "stability")
LABELS = dict(base="基礎能力", condition="条件別能力", **{"class":"クラス別能力"}, stability="能力の安定性")
VERSION = "four-axis-relative-v0"

def _num(x):
    if isinstance(x,bool):
        return None
    try:
        x=float(x)
        return x if isfinite(x) else None
    except (TypeError,ValueError,OverflowError):
        return None

def _axis_inputs(x):
    same=x["same"]; cl=x["same_class"]; r=x["recent"]
    med=_num(r["median"]); sd=_num(r["sd"])
    return dict(base=_num(x["base"]),
                condition=_num(same["median"]) if same["n"]>=2 else None,
                **{"class":_num(cl["mean"]) if cl["n"]>=2 else None},
                stability=med-0.5*sd if r["n"]>=2 and med is not None and sd is not None else None)

def evaluate(facts_by_no):
    """Relative peer percentiles. Missing axes are neutral, explicitly unknown.
    Require three known axes and at least three peers for each observed axis.
    A partial grade is always provisional; no official grade is modified.
    """
    raw={no:_axis_inputs(x) for no,x in facts_by_no.items()}
    peers={key:[v[key] for v in raw.values() if v[key] is not None] for key in AXES}
    result={}
    for no,x in raw.items():
        axes={}
        for key in AXES:
            v=x[key]; pool=peers[key]
            pct=None
            if v is not None and len(pool)>=3:
                pct=100*(sum(p<v for p in pool)+(sum(p==v for p in pool)-1)/2)/(len(pool)-1)
            axes[key]=dict(raw=v,percentile=pct,peers=len(pool),
                           contribution=pct/4 if pct is not None else 12.5)
        coverage=sum(r["percentile"] is not None for r in axes.values())
        score=sum(r["contribution"] for r in axes.values()) if coverage>=3 else None
        grade=None if score is None else "S" if score>=80 else "A" if score>=65 else "B" if score>=45 else "C" if score>=25 else "D"
        result[no]=dict(version=VERSION,grade=grade,score=score,coverage=coverage,axes=axes,
                        status="complete" if coverage==4 else "provisional" if coverage==3 else "insufficient")
    return result
