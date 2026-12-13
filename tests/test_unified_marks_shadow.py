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
    for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        h["win"] = (7-h["horse_no"])/21
    out = research_marks(r)
    assert out["axis_selected"]
    assert sum(row["mark"]=="◎" for row in out["rows"]) == 1
    assert len({row["no"] for row in out["rows"]}) == len(out["rows"])
    r["race_mode"] = "jra"
    for h in r["horses"]:
        h["jra_win_probability"] = h.pop("nar_win_probability")
    r["mobile_snapshot"]["axis_confidence_v2"]["horses"][0]["axis_confidence"] = "C"
    assert not research_marks(r)["axis_selected"]


def test_protected_horses_not_automatically_first():
    r = race()
    for h in r["horses"]:
        h["jra_win_probability"] = h["horse_no"] != "6" and 0.05 or 0.75
    out = research_marks(r)
    assert out["status"] == "shadow"
    assert out["rows"][0]["no"] == 6
    assert {1, 2} <= {row["no"] for row in out["rows"]}
    assert not out["axis_selected"]


def test_duplicate_primary_marks_and_invalid_probability():
    r = race()
    r["horses"][1]["mark"] = "◎"
    assert research_marks(r)["status"] == "unavailable"
    r = race()
    r["horses"][0]["jra_win_probability"] = 2.0
    assert research_marks(r)["status"] == "unavailable"


def test_lineup_display_marks_and_no_gauge():
    from core.unified_marks_shadow import annotate_lineup
    from core.race_explorer_ui import _cell
    r = race()
    forecast = research_marks(r)
    view = [dict(no=h["horse_no"], name=h["horse_name"], mark=h["mark"]) for h in r["horses"]]
    before = copy.deepcopy(view)
    annotated = annotate_lineup(view, forecast)
    assert view == before
    actual = {str(row["no"]): row["mark"] for row in forecast["rows"]}
    for horse in annotated:
        html = _cell(horse, {"name": horse["name"], "age": "牡3"}, "name")
        mark = actual.get(horse["no"])
        if mark:
            assert 'aria-label="予想印 '+mark+'"' in html
        else:
            assert 'unified-forecast-mark' not in html
    assert len(actual) == 5
    bad = copy.deepcopy(view)
    bad[0]["name"] = "different"
    assert all(h["unified_mark_display"]["status"] == "unavailable" for h in annotate_lineup(bad, forecast))


def test_v3_trial_preserves_protected_marks_and_default_output():
    from core.unified_marks_shadow import VERSION, TRIAL_VERSION
    r = race()
    before = research_marks(r)
    for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        h["place"] = h["horse_no"] / 10
    assert research_marks(r) == before
    out = research_marks(r, trial=True)
    assert before["version"] == VERSION and out["version"] == TRIAL_VERSION
    assert out["status"] == "shadow"
    assert [h["no"] for h in out["rows"]] == [6,5,4,1,2]
    assert [h["priority"] for h in out["rows"]] == [1,2,3,4,5]
    assert not out["axis_selected"]
    assert len({h["no"] for h in out["rows"]}) == 5
    r["race_results_v1"] = {"runners": [{"horse_no": 6, "finish": 1}]}
    for h in r["horses"]:
        h["odds_at_prediction"] = 999
    assert research_marks(r, trial=True) == out


def test_v3_missing_place_does_not_change_current_model():
    r = race()
    assert research_marks(r, trial=True)["status"] == "unavailable"
    assert research_marks(r)["status"] == "shadow"


def test_v3_nar_reorders_but_does_not_replace_candidates():
    r = race("nar")
    for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        h["place"] = h["horse_no"] / 10
    a = research_marks(r)
    b = research_marks(r, trial=True)
    assert b["status"] == "shadow"
    assert {h["no"] for h in a["rows"]} == {h["no"] for h in b["rows"]}
