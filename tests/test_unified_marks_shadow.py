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


def test_unified_archive_write_once_and_roundtrip(monkeypatch):
    import json
    from core import unified_marks_shadow as model
    from core.unified_marks_archive import KEY, freeze_event, display_packet
    r = race()
    original = copy.deepcopy(r)
    event = {"races":[r]}
    frozen = freeze_event(event)
    assert r == original and KEY not in r
    saved = frozen["races"][0]
    assert saved["horses"] == original["horses"]
    assert saved[KEY]["origin"] == "legacy_recomputed"
    assert saved[KEY]["recorded_at"]
    assert freeze_event(frozen) is frozen
    packet = copy.deepcopy(saved[KEY])
    def forbidden(*args, **kwargs):
        raise AssertionError("saved packet must not be recalculated")
    monkeypatch.setattr(model, "research_marks", forbidden)
    restored = json.loads(json.dumps(saved, ensure_ascii=False))
    assert display_packet(restored) == packet
    restored[KEY]["rows"][0]["name"] = "別馬"
    assert display_packet(restored)["status"] == "unavailable"


def test_unified_archive_freezes_all_races_and_preserves_old_marks():
    from core.unified_marks_archive import KEY, freeze_event
    a, b = race(), race("nar")
    a["race_id"], b["race_id"] = "a", "b"
    a["prediction_created_at"] = b["prediction_created_at"] = "2026-12-12T10:00:00+09:00"
    event = dict(races=[a,b])
    partial = freeze_event(event, race_id="a")
    assert KEY in partial["races"][0] and KEY not in partial["races"][1]
    full = freeze_event(partial)
    assert full["races"][0] is partial["races"][0]
    assert all(r[KEY]["status"] == "shadow" for r in full["races"])
    assert [r["horses"] for r in full["races"]] == [a["horses"], b["horses"]]


def test_actual_keiba_archive_keeps_exact_unified_forecast():
    from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
    from core.unified_marks_archive import KEY, freeze_event, display_packet
    r = race()
    r.update(race_id="202609050611", date="2026-12-13", venue="阪神",
             race_number="11", prediction_result={"race_mode":"jra"},
             prediction_created_at="2026-12-12T18:00:00+09:00")
    event = freeze_event(build_event_snapshot([r]), origin="new_prediction")
    archived = load_keiba(keiba_bytes(event))["races"][0]
    assert archived[KEY] == event["races"][0][KEY]
    assert display_packet(archived) == archived[KEY]
    assert archived["horses"] == r["horses"]
    assert archived["prediction_result"] == r["prediction_result"]


def test_final_release_v3_is_research_only_and_fixed_on_export(monkeypatch):
    from core.unified_marks_archive import KEY, TRIAL_KEY, freeze_event, display_packet
    from core import unified_marks_trial as trial
    from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
    r = race()
    r.update(race_id="202609050611", date="2026-12-13", venue="阪神",
             race_number="11", prediction_result={"race_mode":"jra"},
             prediction_created_at="2026-12-12T18:00:00+09:00")
    for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        h["place"] = h["horse_no"] / 10
    official = research_marks(r)
    before = copy.deepcopy(r)
    event = freeze_event(build_event_snapshot([r]), origin="new_prediction")
    frozen = event["races"][0]
    assert r == before
    assert all(frozen[KEY][k] == v for k,v in official.items())
    assert frozen[TRIAL_KEY]["version"] == trial.TRIAL_VERSION
    assert frozen[TRIAL_KEY]["origin"] == "new_prediction"
    assert [h["no"] for h in frozen[TRIAL_KEY]["rows"]] == [6,5,4,1,2]
    assert [h["priority"] for h in frozen[TRIAL_KEY]["rows"]] == [1,2,3,4,5]
    assert display_packet(frozen) == frozen[KEY]
    def forbidden(*args, **kwargs):
        raise AssertionError("do not recalculate saved trial")
    monkeypatch.setattr(trial, "research_marks", forbidden)
    archived = load_keiba(keiba_bytes(event))
    assert archived["races"][0][TRIAL_KEY] == frozen[TRIAL_KEY]
    assert display_packet(archived["races"][0]) == frozen[KEY]
    assert freeze_event(archived) is archived


def test_final_release_legacy_and_missing_inputs_are_not_prospective():
    from core.unified_marks_archive import KEY, TRIAL_KEY, freeze_race, display_packet
    r = race("nar")
    old = freeze_race(r)
    p = old.pop(TRIAL_KEY)
    assert p["status"] == "unavailable"
    prior = copy.deepcopy(old[KEY])
    for h in old["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        h["place"] = h["horse_no"] / 10
    upgraded = freeze_race(old, origin="new_prediction")
    assert upgraded[TRIAL_KEY]["origin"] == "legacy_recomputed"
    assert upgraded[TRIAL_KEY]["status"] == "shadow"
    assert display_packet(upgraded) == prior
    assert {h["no"] for h in upgraded[TRIAL_KEY]["rows"]} == {h["no"] for h in prior["rows"]}
    assert TRIAL_KEY not in old


def test_final_release_trial_ignores_market_and_outcome():
    from core.unified_marks_trial import research_marks as trial_marks
    for mode in ("jra","nar"):
        r = race(mode)
        for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
            h["place"] = h["horse_no"] / 10
        a = trial_marks(r)
        assert a["status"] == "shadow"
        r["race_results_v1"] = {"runners":[{"horse_no":6,"finish":1}]}
        for h in r["horses"]:
            h["odds_at_prediction"] = 999
        assert trial_marks(r) == a
