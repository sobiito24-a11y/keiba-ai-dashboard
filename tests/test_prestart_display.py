from copy import deepcopy
from core.prestart_display import attach, review_candidate, win_line, KEY

def packet():
    v=[dict(no=str(i),name=f"馬{i}",mode="nar",ability=10 if i==6 else i,
            unified_ai_score_display={"status":"ready","score":9-i},
            independent_ai_sabcd={"rank":i}) for i in range(1,7)]
    rows=[dict(horse_no=i,name=f"馬{i}",win=i/21) for i in range(1,7)]
    p=dict(status="reference",origin="new_prediction",mode="nar",race_id="race",
        model_id="independent_ai_v3_20261012_beta1",generated_at="2026-12-19T09:00:00+09:00",
        input=dict(mode="nar",race_id="race",post_time="2026-12-19T10:00:00+09:00",horses=deepcopy(rows)),
        horses=rows)
    return v,p

def test_complete_win_reference_and_no_mutation():
    v,p=packet();old=deepcopy(v)
    o=attach(v,p,race_id="race")
    assert v==old and abs(sum(h[KEY] for h in o)-1)<1e-8
    assert "28.6%" in win_line(o[-1])
    assert review_candidate(o,basis="unified")["no"]=="6"
    assert review_candidate(o,basis="independent")["no"]=="6"

def test_reject_wrong_late_or_partial_and_scratched():
    v,p=packet()
    for change in ("late","name","sum","scratch","partial","origin"):
        vv,pp=deepcopy(v),deepcopy(p)
        if change=="late":pp["generated_at"]=pp["input"]["post_time"]
        elif change=="name":pp["horses"][0]["name"]="別馬"
        elif change=="sum":pp["horses"][0]["win"]=0.2
        elif change=="scratch":vv[0]["withdrawn"]=True
        elif change=="partial":pp["horses"].pop()
        else:pp["origin"]="current_reference"
        assert all(h[KEY] is None for h in attach(vv,pp,race_id="race"))
