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


def partner_fixture(axis=True):
    r = race()
    r.update(date="2026-12-13", venue="阪神", distance=1600, surface="芝",
             prediction_created_at="2026-12-12T18:00:00+09:00")
    mobile = r["mobile_snapshot"]
    mobile["axis_confidence_v2"]["horses"][0]["axis_confidence"] = "A" if axis else "C"
    for h in mobile["independent_ai_v3"]["horses"]:
        n = h["horse_no"]
        h["win"], h["place"] = (7-n)/21, (7-n)/10
    mobile["horses"] = [dict(horse_no=h["horse_no"],horse_name=h["horse_name"],
                              recent_races=[]) for h in r["horses"]]
    mobile["horses"][-1]["recent_races"] = [
        dict(date="2026-12-01",venue="阪神",distance="1600m",surface="芝",finish="2着")]
    return r


def test_partner_roles_preserve_primary_and_use_verified_history():
    from core.unified_marks_partner import research_partner_marks
    for axis in (True, False):
        r = partner_fixture(axis)
        original = copy.deepcopy(r)
        base = research_marks(r)
        p = research_partner_marks(r)
        assert p["status"] == "shadow"
        assert p["axis_selected"] == axis
        fixed = [row for row in base["rows"] if row["mark"] in ("◎","○")]
        assert [row for row in p["rows"] if row["mark"] in ("◎","○")] == fixed
        assert [row["no"] for row in p["rows"]] == [1,2,3,4,6]
        assert p["rows"][-1]["mark"] == "☆"
        assert r == original
        r["race_results_v1"] = {"runners":[{"horse_no":6,"finish":1}]}
        r["race_odds_v1"] = {"saved":[{"prices":[{"low":999}]}]}
        assert research_partner_marks(r) == p
        r["mobile_snapshot"]["horses"][-1]["recent_races"][0]["date"] = "2026-12-13"
        out = research_partner_marks(r)
        assert [row["no"] for row in out["rows"]] == [1,2,3,4,5]
        assert all(row["mark"] != "☆" for row in out["rows"])


def test_partner_model_archive_adoption_is_new_jra_only():
    from core.unified_marks_archive import KEY, PARTNER_KEY, BASELINE_KEY, freeze_race, display_packet
    from core.unified_marks_partner import VERSION
    r = partner_fixture()
    old = freeze_race(r)
    new = freeze_race(r, origin="new_prediction")
    assert old[KEY]["version"] == "unified_marks_no_market_v2"
    assert old[PARTNER_KEY]["origin"] == "legacy_recomputed"
    assert new[KEY]["version"] == VERSION
    assert new[KEY] == new[PARTNER_KEY]
    assert new[BASELINE_KEY]["version"] == "unified_marks_no_market_v2"
    assert display_packet(new) == new[KEY]
    assert freeze_race(old, origin="new_prediction") is old
    assert freeze_race(new) is new
    legacy = dict(old)
    legacy.pop(PARTNER_KEY)
    migrated = freeze_race(legacy, origin="new_prediction")
    assert migrated[KEY] == old[KEY]
    assert migrated[PARTNER_KEY]["origin"] == "legacy_recomputed"
    nar = freeze_race(race("nar"), origin="new_prediction")
    assert nar[KEY]["version"] == "unified_marks_no_market_v2"
    assert PARTNER_KEY not in nar
    broken = partner_fixture()
    broken["mobile_snapshot"]["horses"][0]["horse_name"] = "別馬"
    fallback = freeze_race(broken, origin="new_prediction")
    assert fallback[PARTNER_KEY]["status"] == "unavailable"
    assert fallback[KEY]["version"] == "unified_marks_no_market_v2"


def test_quality_detects_saga_placeholder_pattern_and_accepts_normal_one():
    from core.prediction_quality import audit_prices
    rows = [dict(horse_no=str(n), odds_at_prediction=v)
            for n,v in enumerate(["0倍"]*10+["1.0倍","8.2倍"],1)]
    quality = audit_prices(rows)
    assert quality["status"] == "suspect"
    assert quality["expected"] == 12 and quality["valid_count"] == 2
    assert len(quality["missing_horse_numbers"]) == 10
    assert quality["one_odds_horse_numbers"] == ["11"]
    assert not quality["market_rank_eligible"] and not quality["ev_research_eligible"]
    normal = audit_prices([dict(horse_no="1", odds_at_prediction="1.0倍"),
                           dict(horse_no="2", odds_at_prediction=12.5)])
    assert normal["status"] == "complete" and normal["market_rank_eligible"]
    partial = audit_prices([dict(horse_no="1", odds_at_prediction=0),
                            dict(horse_no="2", odds_at_prediction=12.5)])
    assert partial["status"] == "partial" and not partial["ev_research_eligible"]


def test_quality_metadata_roundtrip_does_not_modify_marks_or_original_odds():
    from core.prediction_quality import KEY as QUALITY
    from core.unified_marks_archive import KEY, freeze_race, display_packet
    r = partner_fixture()
    for h in r["horses"]:
        h["odds_at_prediction"] = 0
    before = copy.deepcopy(r)
    frozen = freeze_race(r, origin="new_prediction")
    assert r == before
    assert frozen["horses"] == before["horses"]
    q = frozen[QUALITY]
    assert q["odds"]["status"] == "unavailable"
    assert q["axis_group"] == "A"
    assert q["model_b"]["status"] == "missing"
    assert q["forecast_version"] == frozen[KEY]["version"]
    assert display_packet(frozen) == frozen[KEY]
    assert freeze_race(frozen) is frozen
    legacy = dict(frozen)
    legacy.pop(QUALITY)
    enriched = freeze_race(legacy)
    assert enriched[KEY] == frozen[KEY]
    assert enriched[QUALITY] == q


def test_quality_records_axis_none_and_model_b_reason():
    from core.prediction_quality import KEY as QUALITY
    from core.unified_marks_archive import freeze_race
    r = partner_fixture(axis=False)
    r["model_b_prediction"] = {"status":"incomplete","fallback_reason":"補助材料未取得"}
    out = freeze_race(r)
    assert out[QUALITY]["axis_group"] == "none"
    assert out[QUALITY]["model_b"] == {"status":"incomplete","reason":"補助材料未取得"}


def test_primary_review_keeps_official_and_distinguishes_no_axis():
    from core.primary_mark_review import KEY as REVIEW, display_review
    from core.unified_marks_archive import KEY, freeze_race
    for axis in (True, False):
        r = partner_fixture(axis)
        before = copy.deepcopy(r)
        frozen = freeze_race(r, origin="new_prediction")
        assert r == before
        p = frozen[REVIEW]
        assert p["status"] == "ready"
        assert p["axis_group"] == ("A" if axis else "none")
        assert len(p["primary"]) == (3 if axis else 2)
        assert len(p["top_three"]) == 3
        assert p["coverage_base"] == [x["no"] for x in frozen[KEY]["rows"]]
        assert p["coverage_extra"] == []
        assert display_review(frozen) == p
        assert freeze_race(frozen) is frozen
        restored = copy.deepcopy(frozen)
        restored[REVIEW]["primary"][0]["name"] = "別馬"
        assert display_review(restored)["status"] == "unavailable"


def test_primary_review_coverage_ignores_market_and_results():
    from core.primary_mark_review import KEY as REVIEW, build
    from core.unified_marks_archive import KEY, freeze_race
    r = partner_fixture()
    for n in range(7, 13):
        r["horses"].append(dict(horse_no=str(n), horse_name=f"H{n}", mark="",
                                jra_win_probability=0.01))
        r["mobile_snapshot"]["independent_ai_v3"]["horses"].append(
            dict(horse_no=n,name=f"H{n}",win=0.01,place=0.01))
        r["mobile_snapshot"]["horses"].append(
            dict(horse_no=str(n),horse_name=f"H{n}",recent_races=[]))
    frozen = freeze_race(r, origin="new_prediction")
    p = frozen[REVIEW]
    assert p["status"] == "ready" and p["coverage_target"] == 9
    assert len(p["coverage_extra"]) == 4
    assert not set(p["coverage_base"]) & {x["no"] for x in p["coverage_extra"]}
    original = copy.deepcopy(frozen[KEY])
    frozen["race_results_v1"] = {"runners":[{"horse_no":12,"finish":1}]}
    for h in frozen["horses"]:
        h["odds_at_prediction"] = 999
    assert all(p[k] == v for k,v in build(frozen).items()) and frozen[KEY] == original


def test_primary_review_migration_and_missing_inputs():
    from core.primary_mark_review import KEY as REVIEW
    from core.unified_marks_archive import KEY, freeze_race
    from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
    r = partner_fixture()
    r.update(race_id="202609050611", race_number="11",
             prediction_result={"race_mode":"jra"})
    original = freeze_race(r, origin="new_prediction")
    legacy = dict(original)
    legacy.pop(REVIEW)
    migrated = freeze_race(legacy)
    assert migrated[KEY] == original[KEY]
    assert migrated[REVIEW]["review_origin"] == "legacy_recomputed"
    assert original[REVIEW]["review_origin"] == "new_prediction"
    assert migrated[REVIEW]["primary"] == original[REVIEW]["primary"]
    assert load_keiba(keiba_bytes(build_event_snapshot([migrated])))["races"][0][REVIEW] == migrated[REVIEW]
    incomplete = freeze_race(race())
    assert incomplete[REVIEW]["status"] == "unavailable"


import copy
import json
from core.unified_race_decision import KEY, MARK_VERSION, freeze_race, display_decision, render
from core.unified_marks_archive import KEY as MARK_KEY, display_packet
from core.unified_marks_shadow import annotate_lineup


def single_decision_fixture(n=8, mode="jra", grade="A"):
    # Uniform place scores force the cap; descending win scores fix horse 1.
    horses = [dict(horse_no=str(i), horse_name=f"H{i}", mark={1:"◎",2:"○"}.get(i,""),
                   odds_at_prediction=i+1, **{mode+"_win_probability":(n+1-i)/(n*(n+1)/2)})
              for i in range(1,n+1)]
    return dict(race_id="test", race_mode=mode, date="2026-12-15",
                venue="中山", distance=1600, surface="芝", prediction_created_at="2026-12-14T10:00:00+09:00",
                horses=horses, mobile_snapshot={
                    "horses":[dict(horse_no=h["horse_no"],horse_name=h["horse_name"],recent_races=[]) for h in horses],
                    "independent_ai_v3":{"horses":[dict(horse_no=i,name=f"H{i}",win=(n+1-i)/(n*(n+1)/2),place=.3)
                                                   for i in range(1,n+1)]},
                    "axis_confidence_v2":{"horses":[dict(horse_no=1,axis_confidence=grade)]}})


def test_single_decision_preserves_primary_and_limits_partners():
    from core.unified_marks_partner import research_partner_marks
    from core.unified_marks_shadow import research_marks
    for mode in ("jra","nar"):
        for n,cap in ((7,3),(8,3),(10,4),(12,5),(16,6)):
            r = single_decision_fixture(n,mode)
            original=copy.deepcopy(r)
            expected = research_partner_marks(r) if mode=="jra" else research_marks(r)
            out=freeze_race(r, origin="new_prediction")
            p=out[MARK_KEY]
            d=display_decision(out)
            assert r==original and p["version"]==MARK_VERSION
            assert d["status"]=="ready" and d["classification"]=="候補あり"
            assert d["axis"]["no"]==1 and d["origin"]=="new_prediction"
            assert len(d["partners"])<=cap and d["points"]==len(d["tickets"])<=8
            assert [x for x in p["rows"] if x["mark"] in ("◎","○","▲")]==[x for x in expected["rows"] if x["mark"] in ("◎","○","▲")]
            assert [x["no"] for x in p["rows"]]==d["selected"]
            assert all(1 in t["horses"] for t in d["tickets"])
            assert len({tuple([t["kind"]]+t["horses"]) for t in d["tickets"]})==d["points"]
            assert display_packet(out)==p
            view=[dict(no=h["horse_no"],name=h["horse_name"]) for h in r["horses"]]
            assert all(h["unified_mark_display"]["status"]=="ready" for h in annotate_lineup(view,p))
            assert not {"unified_marks_v3_research_v1","primary_mark_review_v1"} & out.keys()
            assert freeze_race(out) is out


def test_legacy_marks_are_never_rewritten_and_record_is_immutable():
    from core.unified_marks_archive import freeze_race as legacy_freeze
    old=legacy_freeze(single_decision_fixture(7),origin="new_prediction")
    before=copy.deepcopy(old)
    out=freeze_race(old, origin="new_prediction")
    assert old==before
    assert all(out[k]==v for k,v in old.items())
    assert len(out[MARK_KEY]["rows"])==5
    d=display_decision(out)
    assert d["origin"]=="legacy_recomputed" and len(d["partners"])<=3
    restored=json.loads(json.dumps(out,ensure_ascii=False))
    assert display_decision(restored)==d
    restored[KEY]["points"]=999
    assert display_decision(restored)["status"]=="unavailable"
    assert freeze_race(out) is out


def test_axis_none_and_missing_probabilities_do_not_generate_tickets():
    for grade,verdict in (("C","見送り"),("B","候補あり")):
        out=freeze_race(single_decision_fixture(10,grade=grade),origin="new_prediction")
        d=display_decision(out)
        assert d["classification"]==verdict
        if grade=="C":
            assert d["axis"] is None and d["points"]==0 and d["axis_group"]=="none"
    r=single_decision_fixture()
    r["mobile_snapshot"]["independent_ai_v3"]["horses"][0].pop("place")
    out=freeze_race(r,origin="new_prediction")
    assert display_decision(out)["status"]=="unavailable"
    assert out[KEY]["points"]==0


def test_gap_cutoff_and_saved_odds_warning():
    r=single_decision_fixture(16)
    for row in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        row["place"]=.30 if row["horse_no"]<=3 else .01
    for horse in r["horses"]:
        horse["odds_at_prediction"]=0
    out=freeze_race(r,origin="new_prediction")
    d=display_decision(out)
    assert len(d["selected"])==3
    assert d["saved_market_rank"] is None and d["warnings"]
    # Results cannot alter a frozen decision.
    restored=dict(out,race_results_v1={"runners":[{"horse_no":16,"finish":1}]})
    assert freeze_race(restored) is restored and display_decision(restored)==d


def test_withdrawal_suspends_no_new_axis():
    class UI:
        def __init__(self): self.lines=[]
        def __getattr__(self,key): return lambda x:self.lines.append(str(x))
    d=display_decision(freeze_race(single_decision_fixture(),origin="new_prediction"))
    before=copy.deepcopy(d)
    ui=UI()
    render(ui,d,[dict(no="1",odds="取消・除外")])
    assert any("見送り（取消・除外）" in x for x in ui.lines)
    assert any("0点" in x for x in ui.lines)
    assert d==before


def test_keiba_roundtrip_keeps_decision():
    from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
    r=single_decision_fixture()
    r.update(race_id="202609050611",race_number="11",prediction_result={"race_mode":"jra"})
    frozen=freeze_race(r,origin="new_prediction")
    loaded=load_keiba(keiba_bytes(build_event_snapshot([frozen])))["races"][0]
    assert display_decision(loaded)==frozen[KEY]


def test_legacy_victory_normal_labels_are_not_shown():
    from core.unified_race_decision import render, display_decision, freeze_race
    class UI:
        def __init__(self): self.lines=[]
        def __getattr__(self,key): return lambda x:self.lines.append(str(x))
    d=display_decision(freeze_race(single_decision_fixture(),origin="new_prediction"))
    for label in ("勝負","通常","候補あり"):
        record=dict(d, classification=label)
        ui=UI()
        render(ui,record,[])
        assert ui.lines[0]=="買い目検証：候補あり"
        assert record["classification"]==label
    assert d["axis_group"]=="A" and d["tickets"]


def test_unified_ai_score_freezes_all_runners_without_generating_old_marks():
    import json
    from core import unified_ai_score as m
    from core import unified_race_decision as old
    from core.unified_marks_archive import KEY as marks_key
    for mode in ("jra","nar"):
        r=single_decision_fixture(9,mode)
        for n,h in enumerate(r["horses"],1):
            h["current_evaluation_rank"]=n
        assert not m.build(r, origin="new_prediction")["prospective_candidate"]
        r["date"]="2026-12-16"
        r["prediction_created_at"]="2026-12-16T10:00:00+09:00"
        before=copy.deepcopy(r)
        out=m.freeze_race(r,origin="new_prediction")
        p=m.display_packet(out)
        assert r==before and p["status"]=="ready" and len(p["rows"])==9
        assert p["prospective_candidate"] and p["trained_through"]=="2026-11-18"
        assert p["version"]=="place_focus_20261215_v2"
        assert marks_key not in out and old.KEY not in out
        assert all(0<=h["score"]<=100 for h in p["rows"])
        assert p["rows"]==sorted(p["rows"],key=lambda h:(-h["score"],h["no"]))
        assert m.freeze_race(out) is out
        assert m.display_packet(json.loads(json.dumps(out)))==p
        # Results and odds never alter the score.
        r["race_results_v1"]={"runners":[{"horse_no":9,"finish":1}]}
        for h in r["horses"]:
            h["odds_at_prediction"]=999
            h.pop(mode+"_win_probability")
        for h in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
            h.pop("win")
        assert m.build(r)["rows"]==p["rows"]
        assert m.build(r)["inputs_hash"]==p["inputs_hash"]
        # Full .keiba roundtrip, including score provenance.
        from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
        out["race_number"]="1";out["prediction_result"]={"race_mode":mode}
        archived=load_keiba(keiba_bytes(build_event_snapshot([out])))["races"][0]
        assert m.display_packet(archived)==p


def test_unified_ai_score_preserves_legacy_and_fails_closed():
    from core import unified_ai_score as m
    from core.unified_marks_archive import KEY as marks_key
    r=single_decision_fixture()
    for n,h in enumerate(r["horses"],1):
        h["current_evaluation_rank"]=n
    r[marks_key]={"legacy":"unchanged"}
    r["unified_race_decision_v1"]={"old":"unchanged"}
    out=m.freeze_race(r)
    assert all(out[k]==v for k,v in r.items())
    assert not out[m.KEY]["prospective_candidate"]
    view=[dict(no=h["horse_no"],name=h["horse_name"],unified_mark_display={"mark":"◎"}) for h in r["horses"]]
    display=m.annotate_view(view,m.display_packet(out))
    assert all("unified_mark_display" not in h for h in display)
    assert all(m.displayed_score(h) is not None for h in display)
    bad=copy.deepcopy(out)
    bad[m.KEY]["rows"][0]["score"]=100
    assert m.display_packet(bad)["status"]=="unavailable"
    r["mobile_snapshot"]["independent_ai_v3"]["horses"][0].pop("place")
    incomplete=m.freeze_race(r)
    assert m.display_packet(incomplete)["status"]=="unavailable"
    assert all(m.displayed_score(h) is None for h in m.annotate_view(view,m.display_packet(incomplete)))


def test_current_display_recalculates_legacy_without_mutating_archive():
    from core import unified_ai_score as m
    for mode in ("jra","nar"):
        r=single_decision_fixture(9,mode)
        for n,h in enumerate(r["horses"],1):
            h["current_evaluation_rank"]=n
        for n,h in enumerate(r["mobile_snapshot"]["independent_ai_v3"]["horses"],1):
            h["place"]=(10-n)/10
        expected=m.build(r)["rows"]
        legacy=m.build(r)
        legacy["version"]=m.LEGACY_VERSION
        legacy["trained_through"]="2026-12-13"
        for row in legacy["input_records"]:
            row.update(formal_win=.1, independent_win=.1)
        legacy["inputs_hash"]=m._digest(legacy["input_records"])
        legacy["rows"]=[dict(no=n,name=f"H{n}",score=90-n) for n in range(1,10)]
        legacy.pop("record_hash")
        legacy["record_hash"]=m._digest(legacy)
        r[m.KEY]=legacy
        before=copy.deepcopy(r)
        # A later update to live inputs cannot affect the archived comparison.
        r["mobile_snapshot"]["independent_ai_v3"]["horses"][0]["place"]=.01
        before=copy.deepcopy(r)
        shown=m.current_display_packet(r)
        assert shown["rows"]==expected and shown["version"]==m.VERSION
        assert shown["display_only"] and not shown["prospective_candidate"]
        assert m.display_packet(r)==legacy and r==before
        assert m.freeze_race(r) is r
        r[m.KEY]["rows"][0]["score"]=0
        assert m.current_display_packet(r)["status"]=="unavailable"


def test_current_display_keeps_new_packet():
    from core import unified_ai_score as m
    r=single_decision_fixture()
    for n,h in enumerate(r["horses"],1):
        h["current_evaluation_rank"]=n
    frozen=m.freeze_race(r)
    assert m.current_display_packet(frozen)==m.display_packet(frozen)
