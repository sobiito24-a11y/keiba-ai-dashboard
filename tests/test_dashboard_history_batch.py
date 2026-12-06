from copy import deepcopy
import pytest
from core.dashboard_history_batch import KEY, refresh_event


def test_event_preserves_frozen_prediction_and_checkpoints_all_races():
    event = {"races": [{"race_id": str(i), "prediction_result": {"frozen": i},
                        "race_mode": "jra" if i == 1 else "nar"} for i in range(1, 4)]}
    original = deepcopy(event)
    seen, checkpoints = [], []
    def acquire(race):
        seen.append(race["race_id"])
        race["prediction_result"]["frozen"] = "not saved"
        if race["race_id"] == "2":
            raise OSError("unavailable")
        return {"race_id": race["race_id"], "observations": [{"verified": True}]}, {"new_fields": 1}
    saved, report = refresh_event(event, acquire, checkpoint=lambda e, r: checkpoints.append((e, r)))
    assert seen == ["1", "2", "3"]
    assert event == original
    assert [r["prediction_result"] for r in saved["races"]] == [r["prediction_result"] for r in original["races"]]
    assert KEY not in saved["races"][1]
    assert KEY in saved["races"][0] and KEY in saved["races"][2]
    assert [r["status"] for r in report] == ["確認済", "未取得", "確認済"]
    assert len(checkpoints) == 3
    assert KEY not in checkpoints[0][0]["races"][2]


def test_wrong_race_identity_never_saved():
    event = {"races": [{"race_id": "1"}]}
    saved, report = refresh_event(event, lambda r: ({"race_id": "2"}, {}))
    assert saved == event
    assert report[0]["status"] == "未取得"


def test_duplicate_races_rejected_before_fetching():
    event = {"races": [{"race_id": "1"}, {"race_id": "1"}]}
    with pytest.raises(ValueError):
        refresh_event(event, lambda r: pytest.fail("unexpected acquisition"))
