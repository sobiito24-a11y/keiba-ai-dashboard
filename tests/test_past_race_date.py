from copy import deepcopy
from core.past_race_date import history_date
from core.recent_races import build_recent_races

def test_three_jra_runs_from_oi_transfer():
    runs = [
        dict(label="前走", race_id="202609040910", racecourse="阪神", race_date="2026-04-09", previous_date="09/27", value=84),
        dict(label="2走前", race_id="202609020612", racecourse="阪神", race_date="2026-02-06", previous_date="04/12", value=95),
        dict(label="3走前", race_id="202608020610", racecourse="京都", race_date="2026-02-06", previous_date="02/15", value=77),
    ]
    before=deepcopy(runs)
    assert [history_date(r) for r in runs] == ["2026-09-27","2026-04-12","2026-02-15"]
    assert [r["date"] for r in build_recent_races({"_past_runs":runs})] == ["2026-09-27","2026-04-12","2026-02-15"]
    assert runs==before

def test_missing_or_conflicting_evidence():
    r=dict(race_id="202609040910",racecourse="阪神",race_date="2026-04-09")
    assert history_date(r) is None
    assert history_date(dict(r,previous_date="09/27",date="2026-08-01")) is None
    assert history_date(dict(r,previous_date="09/27",racecourse="京都")) is None
    assert history_date(dict(r,previous_date="02/30")) is None
    assert history_date(dict(r,previous_date="09/27",前走日付="09/28")) is None
    assert history_date(dict(r,race_date="2026-09-27")) == "2026-09-27"

def test_nar_unchanged():
    r=dict(race_id="202644111711",racecourse="大井",race_date="2026-11-17",previous_date="11/17")
    assert history_date(r) == "2026-11-17"
