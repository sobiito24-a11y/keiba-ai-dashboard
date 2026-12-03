"""Candidate v1 must stay research-only until prospective acceptance."""
from copy import deepcopy
import pytest
from core.sabcd_fixed_candidate import grade, coherent_scores, from_verified_prediction, detail_html
from core.independent_ai_sabcd import annotate_view, MODEL_ID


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
    html=detail_html({"sabcd_fixed_candidate":result["6"]})
    assert "能力不足と確定しません" in html
    assert "現行ランク不変" in html
    assert detail_html({})==""


def test_annotation_keeps_headline_and_clears_stale_candidate(monkeypatch):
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
    baseline=deepcopy([h["unified_sabcd"] for h in view])
    assert not any("sabcd_fixed_candidate" in h for h in view)
    monkeypatch.setattr(audit_module,"verified_place_audit",lambda p,i,s:{k:{"observed":[]} for k in s})
    annotate_view(view,pred,race_id="r")
    assert [h["unified_sabcd"] for h in view]==baseline
    assert all("sabcd_fixed_candidate" in h and h["mark"]=="unchanged" for h in view)
    assert pred==saved
    pred["generated_at"]="2026-12-02T10:01:00+09:00"
    annotate_view(view,pred,race_id="r")
    assert not any("sabcd_fixed_candidate" in h for h in view)
