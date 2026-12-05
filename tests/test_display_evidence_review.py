import pytest
from core.display_evidence_review import review, group, outcome_stats


def race():
    return dict(race_id="202607040101", race_mode="jra",
                horses=[dict(horse_no=str(n), horse_name="馬"+str(n)) for n in range(1,5)])


def test_unknown_is_not_negative():
    assert group({"same_class_good": True}) == "未確認"
    assert group({"same_class_good": False,"exact_condition_good": False}) == "両方なし"
    assert group({"same_class_good": True,"exact_condition_good": True}) == "両方あり"
    assert group({"same_class_good": True,"exact_condition_good": False}) == "同級のみ"
    assert group({"same_class_good": False,"exact_condition_good": True}) == "同場同距離のみ"


def test_missing_outcomes_are_not_losses():
    report = review([race()])
    assert report["grade"] == []
    assert report["model_comparison"] == []
    assert {"mode":"jra","item":"missing_result","n":1} in report["coverage"]


def test_duplicate_races_rejected():
    with pytest.raises(ValueError, match="Duplicate race"):
        review([race(),race()])


def test_outcome_stats():
    assert outcome_stats([{"finish":1},{"finish":3},{"finish":4}]) == dict(n=3,win=1,top2=1,top3=2)
