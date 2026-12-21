"""Regression tests for the safe pre-race independent-AI display override."""
from copy import deepcopy

import pytest

from core.independent_ai_sabcd import MODEL_ID, annotate_view


def sample():
    view = [
        dict(no=str(i), name=f"競走馬{i}", mode="nar", odds="3.0",
             rank=i, mark="◎" if i == 1 else "—",
             race_context={"race_date": "2026-11-19"},
             unified_sabcd={"grade": "D", "rank": i, "strength": .1,
                            "status": "integrated"})
        for i in range(1, 6)
    ]
    source = dict(
        status="reference", origin="new_prediction", model_id=MODEL_ID,
        mode="nar", race_id="race-123",
        generated_at="2026-11-19T09:00:00+09:00",
        input={"race_id": "race-123", "post_time": "2026-11-19T10:00:00+09:00"},
        horses=[
            dict(horse_no=i, name=f"競走馬{i}", place=p)
            for i, p in enumerate((.71, .52, .31, .16, .09), 1)
        ],
    )
    return view, source


def test_display_grades_are_uncapped_and_original_is_retained():
    view, source = sample()
    saved = deepcopy(source)
    before = deepcopy(view)
    assert annotate_view(view, source, race_id="race-123") is view
    assert [h["unified_sabcd"]["grade"] for h in view] == list("SABCD")
    assert [h["unified_sabcd"]["rank"] for h in view] == list(range(1, 6))
    assert all(h["unified_sabcd_previous"]["grade"] == "D" for h in view)
    assert all(h["unified_sabcd"]["strength"] is None for h in view)
    assert all("未校正" in h["unified_sabcd"]["reason"] for h in view)
    assert source == saved
    for old, new in zip(before, view):
        assert all(old[key] == new[key] for key in old if key != "unified_sabcd")
    # A second call with the same source is not allowed to rewrite official data.
    annotate_view(view, source, race_id="race-123")
    assert all(h["mark"] == ("◎" if i == 1 else "—") for i, h in enumerate(view, 1))


@pytest.mark.parametrize("change", [
    {"origin": "current_reference"},
    {"status": "insufficient"},
    {"model_id": "different_model"},
    {"mode": "jra"},
    {"race_id": "wrong_race"},
    {"generated_at": "2026-11-19T10:01:00+09:00"},
    {"generated_at": "invalid"},
])
def test_non_prestart_or_different_model_never_changes_original_rank(change):
    view, source = sample()
    source.update(change)
    before = deepcopy(view)
    assert annotate_view(view, source, race_id="race-123") == before


def test_invalid_or_partial_horse_identity_abstains_for_whole_race():
    for change in ("name", "partial", "duplicate", "nan"):
        view, source = sample()
        if change == "name":
            source["horses"][1]["name"] = "違う馬"
        elif change == "partial":
            source["horses"].pop()
        elif change == "duplicate":
            source["horses"][2]["horse_no"] = 1
        else:
            source["horses"][2]["place"] = float("nan")
        before = deepcopy(view)
        assert annotate_view(view, source, race_id="race-123") == before


def test_outcome_and_market_data_have_no_effect_on_display_grade():
    view, source = sample()
    annotate_view(view, source, race_id="race-123")
    values = deepcopy([h["unified_sabcd"] for h in view])
    for h in view:
        h["postrace_finish"] = 1
        h["race_results_v1"] = {"finish": 1}
        h["odds"] = "1500.0"
    annotate_view(view, source, race_id="race-123")
    assert [h["unified_sabcd"] for h in view] == values


def test_weak_source_never_invents_missing_scores():
    view, source = sample()
    for p in (None, -1, 1.1, float("inf")):
        test_source = deepcopy(source)
        test_source["horses"][0]["place"] = p
        before = deepcopy(view)
        assert annotate_view(view, test_source, race_id="race-123") == before


def test_zero_or_tied_scores_are_deterministic_and_unlimited():
    view, source = sample()
    for p in source["horses"]:
        p["place"] = .09
    annotate_view(view, source, race_id="race-123")
    assert [h["unified_sabcd"]["grade"] for h in view] == ["D"] * 5
    assert [h["unified_sabcd"]["rank"] for h in view] == [1, 2, 3, 4, 5]


def test_prestart_grade_does_not_inherit_retrospective_legacy_warning():
    from core.race_explorer_columns import records
    from core.race_explorer_ui import lineup_html

    view, source = sample()
    for h in view:
        h["explorer_facts"] = {"metrics": {}}
        h["research_sabcd_weight_class"] = {"grade": "D", "score": .11, "retro": True}
    # The old research model is retrospectively evaluated, whereas the new
    # displayed score is a genuine saved pre-start prediction.
    assert records(view)["1"]["research_sabcd_retro"] is True
    annotate_view(view, source, race_id="race-123")
    cells = records(view)
    assert all(not item["research_sabcd_retro"] for item in cells.values())
    html = lineup_html(view)
    assert "この開催の研究SABCDには後日算出が含まれます" not in html
    assert "当時の発走前予想ではありません" not in html

# Frozen v1 research-only regression cases (included in the existing CI suite).
from core.sabcd_fixed_candidate import grade, coherent_scores, from_verified_prediction, detail_html


@pytest.mark.parametrize("mode,cuts", [("jra",(.65,.45,.30,.10)),("nar",(.75,.50,.30,.10))])
def test_thresholds(mode,cuts):
    for letter, cutoff in zip("SABC",cuts):
        assert grade(cutoff,mode)==letter
    assert grade(0,mode)=="D"


def test_sum_and_raw_order():
    raw=[.91,.12,.4,.6,.1,.2]
    values=coherent_scores(raw)
    assert sum(values)==pytest.approx(3,abs=1e-8)
    assert sorted(range(len(raw)),key=raw.__getitem__)==sorted(range(len(raw)),key=values.__getitem__)


@pytest.mark.parametrize("scores", [[.4]*3,[.2,.3,.4,None],[.2,.3,.4,float("nan")],[.2,.3,.4,True],[.2,.3,.4,1.1]])
def test_invalid_or_degenerate_field(scores):
    with pytest.raises(ValueError):
        coherent_scores(scores)


def test_full_audit_required_and_missing_history_is_not_low_ability():
    source={str(i):(str(i),p) for i,p in enumerate([.95,.8,.6,.5,.1,.001],1)}
    inputs={k:{} for k in source}
    audit={k:{"observed":[]} for k in source}
    prediction={"mode":"nar"}
    assert from_verified_prediction(prediction,inputs,source,{})=={}
    assert from_verified_prediction(prediction,inputs,source,{"1":{}})=={}
    result=from_verified_prediction(prediction,inputs,source,audit)
    assert set(result)==set(source)
    assert result["6"]["grade"]=="D"
    assert result["6"]["low_grade_provisional"]
    html=detail_html({"mode":"nar","sabcd_fixed_candidate":result["6"]})
    assert "能力不足と確定しません" in html
    assert "SABCDの判定根拠" in html
    assert detail_html({})==""


def test_new_display_grade_only_and_clears_stale_candidate(monkeypatch):
    from core import race_explorer_trial_audit as audit_module
    from core import unified_no_class_trial
    view=[dict(no=str(i),name=f"H{i}",mode="nar",mark="unchanged",
               unified_sabcd={"grade":"D","rank":i}) for i in range(1,6)]
    inputs=[dict(horse_no=i,name=f"H{i}") for i in range(1,6)]
    pred=dict(status="reference",origin="new_prediction",model_id=MODEL_ID,
              mode="nar",race_id="r",generated_at="2026-12-02T09:00:00+09:00",
              input=dict(race_id="r",post_time="2026-12-02T10:00:00+09:00",horses=inputs),
              horses=[dict(horse_no=i,name=f"H{i}",place=p)
                      for i,p in enumerate([.71,.52,.31,.16,.09],1)])
    saved=deepcopy(pred)
    monkeypatch.setattr(audit_module,"verified_place_audit",lambda *args:{})
    monkeypatch.setattr(unified_no_class_trial,"from_verified_prediction",lambda *args:{})
    annotate_view(view,pred,race_id="r")
    from core.race_explorer_columns import records
    baseline=deepcopy([h["unified_sabcd"] for h in view])
    assert not any("sabcd_fixed_candidate" in h for h in view)
    assert all(r["research_sabcd"] is None for r in records(view).values())
    monkeypatch.setattr(audit_module,"verified_place_audit",lambda p,i,s:{k:{"observed":[]} for k in s})
    annotate_view(view,pred,race_id="r")
    assert [h["unified_sabcd"] for h in view]==baseline
    assert all("sabcd_fixed_candidate" in h and h["mark"]=="unchanged" for h in view)
    cells=records(view)
    assert [cells[h["no"]]["research_sabcd"] for h in view] == [h["sabcd_fixed_candidate"]["grade"] for h in view]
    assert [cells[h["no"]]["independent_ai_rank"] for h in view] == list(range(1,6))
    assert cells["1"]["research_sabcd"] != baseline[0]["grade"] or cells["5"]["research_sabcd"] != baseline[4]["grade"]
    assert pred==saved
    pred["generated_at"]="2026-12-02T10:01:00+09:00"
    annotate_view(view,pred,race_id="r")
    assert not any("sabcd_fixed_candidate" in h for h in view)
    assert all(r["research_sabcd"] is None for r in records(view).values())


def test_batch_class_refresh_before_frozen_marks_without_retired_rank():
    from pathlib import Path
    text=(Path(__file__).resolve().parents[1]/"app.py").read_text(encoding="utf-8")
    start=text.index("def render_game_prediction(")
    end=text.index("\ndef ",start+1)
    body=text[start:end]
    # Keep the evidence updates, but do not recalculate any alternate forecast.
    for source in ("view = render_prices(", "update_requested=update_all", "view = race_class_history_ui.render("):
        assert body.index(source) < body.index("view = annotate_view(view, score_packet)")
    assert body.index("view = annotate_view(view, score_packet)") < body.index("comparison_view = view") < body.index("render_component(comparison_view,")
    for retired in ("annotate_independent_sabcd(", "with_nar_hybrid_evaluation(", "annotate_current_eval_c(", "with_frozen_reviews(", "current_decision(result,", "render_single_decision(", "annotate_lineup("):
        assert retired not in body


def test_class_pair_comparison_updates_reference_only():
    from core.class_index_context import class_index_coverage, class_index_html, current_class_context
    from core.game_ui_frames import supplement_class_facts
    h=dict(no="1",mode="nar",race_context={"race_date":"2026-12-03","raw_class_text":"C2三"},
           explorer_facts={"current_condition":{"venue":"大井"},
              "runs":[dict(label="前走",date="2026-11-20",venue="大井",distance=1600,finish=2,time_index=40)],
              "saved_class_history":[dict(date="2026-11-20",venue="大井",distance=1600,finish=2,time_index=40)]},
           sabcd_fixed_candidate={"grade":"B"})
    assert current_class_context(h)["raw"]=="C2三"
    assert class_index_coverage([h])==dict(runs=1,classes=0,paired=0)
    before=deepcopy(h["sabcd_fixed_candidate"])
    supplement_class_facts(h["explorer_facts"],
        [dict(date="2026-11-20",venue="大井",distance=1600,finish=2,race_name="C2一",
              time_index=99,finish_time="1:40.0")],"2026-12-03")
    assert class_index_coverage([h])==dict(runs=1,classes=1,paired=1)
    assert h["explorer_facts"]["runs"][0]["time_index"]==40
    html=class_index_html(h)
    assert "指数 40" in html and "上位組" in html and "補正なし" in html
    assert h["sabcd_fixed_candidate"]==before
    h["race_context"]["race_grade"]="G1"
    assert current_class_context(h) is None
