import copy
from core.unified_marks_shadow import research_marks


def race(mode="jra"):
    return dict(race_mode=mode, race_id="test", horses=[
        dict(horse_no=str(n), horse_name=f"H{n}", mark={1:"◎",2:"○"}.get(n,""),
             current_evaluation_rank=n, **{mode+"_win_probability": (7-n)/21})
        for n in range(1,7)], mobile_snapshot={
        "independent_ai_v3":{"horses":[dict(horse_no=n,name=f"H{n}",win=n/21) for n in range(1,7)]},
        "axis_confidence_v2":{"horses":[dict(horse_no=1,axis_confidence="C")]}})


def test_preserves_old_marks_and_independent_candidates():
    r = race()
    before = copy.deepcopy(r)
    out = research_marks(r)
    assert r == before
    assert out["status"] == "shadow"
    assert len(out["rows"]) == 5
    assert {1,2,5,6} <= {row["no"] for row in out["rows"]}
    assert not out["axis_selected"]
    assert all(row["mark"] != "◎" for row in out["rows"])


def test_no_market_or_result_dependency():
    r = race("nar")
    before = research_marks(r)
    r["race_results_v1"] = {"runners":[{"horse_no":1,"finish":1}]}
    r["race_odds_v1"] = {"saved":[{"prices":[{"low":100}]}]}
    for h in r["horses"]:
        h["odds_at_prediction"] = 999
    assert research_marks(r) == before


def test_missing_or_mismatched_models_fail_closed():
    r = race()
    r["mobile_snapshot"]["independent_ai_v3"]["horses"].pop()
    assert research_marks(r)["status"] == "unavailable"
    r = race()
    r["mobile_snapshot"]["independent_ai_v3"]["horses"][0]["name"] = "wrong"
    assert research_marks(r)["status"] == "unavailable"


def test_axis_gate_and_unique_marks():
    r = race("nar")
    r["mobile_snapshot"]["axis_confidence_v2"]["horses"][0]["axis_confidence"] = "A"
    out = research_marks(r)
    assert out["axis_selected"]
    assert sum(row["mark"]=="◎" for row in out["rows"]) == 1
    assert len({row["no"] for row in out["rows"]}) == len(out["rows"])
    r["race_mode"] = "jra"
    for h in r["horses"]:
        h["jra_win_probability"] = h.pop("nar_win_probability")
    assert not research_marks(r)["axis_selected"]
