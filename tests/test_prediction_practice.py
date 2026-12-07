import pytest

from core.prediction_practice import KEY, attach, confirm, attach_review
from core.practice_result_fetch import parse_review
from core.race_result_review import KEY as RESULT_KEY

RID = "202606010101"
URL = "https://race.netkeiba.com/race/result.html?race_id=" + RID


def race():
    return {"race_id": RID, "race_mode": "jra",
            "horses": [{"horse_no": str(i), "horse_name": "馬"+str(i)} for i in range(1,7)],
            "prediction_result": {"frozen": True}}


def message(horses=None, axis=None, skip=False):
    return {"race_id": RID, "horses": horses or [], "axis": axis, "skip": skip}


def test_frozen_practice_record():
    original = {"races": [race()]}
    record = confirm(original["races"][0], message(["4", "1"], "1"), prior_result_known=True)
    updated = attach(original, RID, record)
    assert updated["races"][0][KEY]["horses"] == ["1", "4"]
    assert updated["races"][0][KEY]["axis"] == "1"
    assert updated["races"][0][KEY]["prior_result_known"] is True
    assert KEY not in original["races"][0]
    assert updated["races"][0]["prediction_result"] == original["races"][0]["prediction_result"]
    with pytest.raises(ValueError):
        confirm(updated["races"][0], message(["2"]))


@pytest.mark.parametrize("submission", [
    message(["1","2","3","4","5","6"]), message(["1","1"]),
    message(["9"]), message(["1"],"2"), message(), message(["1"],skip=True),
])
def test_reject_invalid_selection(submission):
    with pytest.raises(ValueError):
        confirm(race(), submission)


def test_skip():
    assert confirm(race(), message(skip=True))["skipped"] is True


def page():
    rows = "".join(f"<tr><td>{i}</td><td>{i}</td><td>馬{i}</td><td>{i+1}.0</td><td>{i}</td></tr>" for i in range(1,7))
    return (f'<link rel="canonical" href="{URL}">'
            '<table id="All_Result_Table"><tr><th>着順</th><th>馬番</th><th>馬名</th><th>単勝</th><th>人気</th></tr>'
            + rows + '</table><table class="Payout_Detail_Table">'
            '<tr><th>単勝</th><td class="Result"><span>1</span></td><td class="Payout">200円</td></tr>'
            '<tr><th>ワイド</th><td class="Result"><span>1</span><span>2</span></td><td class="Payout">300円</td></tr>'
            '</table>')


def test_result_overlay_preserves_prediction_and_selection():
    raw = {"races": [race()]}
    overlay = parse_review(raw["races"][0], page(), URL)
    assert len(overlay["runners"]) == 6
    assert len(overlay["payouts"]) == 2
    with pytest.raises(ValueError):
        attach_review(raw, RID, overlay)
    locked = attach(raw, RID, confirm(raw["races"][0], message(["1"])))
    updated = attach_review(locked, RID, overlay)
    assert updated["races"][0][RESULT_KEY] == overlay
    assert updated["races"][0][KEY] == locked["races"][0][KEY]
    assert updated["races"][0]["prediction_result"] == raw["races"][0]["prediction_result"]


def test_reject_mismatched_race_and_missing_horse():
    with pytest.raises(ValueError):
        parse_review(race(), page(), URL.replace(RID, "202606010102"))
    with pytest.raises(ValueError):
        parse_review(race(), page().replace("馬6", "別の馬"), URL)
