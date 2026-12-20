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


def test_top3_projection_and_axis():
    from core.prestart_display import PLACE_KEY, win_legend
    view, prediction = packet()
    for i, row in enumerate(prediction["horses"]):
        row["place"] = (i + 1) / 20
        view[i].update(axis_kind="new_reference", axis_layer=6-i)
    before = deepcopy((view, prediction))
    out = attach(view, prediction, race_id="race")
    assert (view, prediction) == before
    assert sum(h[PLACE_KEY] for h in out) == 3000
    assert "ともに6番" in win_legend(out)
    assert "推定3着内" in win_line(out[0])
    assert "推定3着内" not in win_line(out[0], True)
    out[0]["axis_kind"] = "legacy"
    assert "3層AI" not in win_legend(out)
    prediction["horses"][0]["place"] = float("nan")
    missing = attach(out, prediction, race_id="race")
    assert all(PLACE_KEY not in h and h[KEY] is not None for h in missing)
    out[0]["withdrawn"] = True
    assert all(PLACE_KEY not in h for h in attach(out, prediction, race_id="race"))


def test_projection_caps_and_order():
    from core.prestart_display import top3_units
    wins = dict(enumerate([.02, .7, .1, .1, .08]))
    weights = dict(enumerate([.9, .01, .1, .1, .1]))
    q = top3_units(wins, weights)
    assert sum(q.values()) == 3000 and q[0] == 1000 and q[1] >= 700
    assert q == top3_units(wins, dict(reversed(list(weights.items()))))


def test_mixed_field_jra_only():
    from core.prestart_display import win_legend, PLACE_KEY
    view = [dict(no=i, mode="jra", **{KEY: .1, PLACE_KEY: 300}) for i in range(10)]
    assert "混戦" in win_legend(view)
    assert "混戦" not in win_legend([dict(h, mode="nar") for h in view])
    view[0][KEY] = None
    assert "混戦" not in win_legend(view)
