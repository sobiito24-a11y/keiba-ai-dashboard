from datetime import date
from core.nar_past_date_input import id_date, detail_date, resolve_run, validate_order, last_days

TODAY=date(2026,12,19)

def test_jra_id_does_not_encode_date():
    assert id_date("202609050108") is None
    assert detail_date("202609050108", "2026年12月5日 5回阪神1日目")== (date(2026,12,5),"race_detail")
    assert id_date("202655121901")==TODAY

def test_five_confirmed_transfer_dates():
    for rid,course,label,expected in [
        ("202609050108","阪神","12/05",14),
        ("202610020307","小倉","07/04",168),
        ("202609030403","阪神","06/14",188),
        ("202602010902","函館","07/11",161),
        ("202603030602","福島","11/23",26)]:
        raw=dict(race_id=rid,racecourse=course,previous_date=label,label="前走")
        fixed=resolve_run(raw,TODAY)
        assert fixed["date_verified"]
        assert last_days([fixed],TODAY)==expected
        assert "race_date" not in raw

def test_missing_conflict_and_time_order():
    r=dict(race_id="202609050108",racecourse="阪神",label="前走")
    assert resolve_run(r,TODAY)["race_date"] is None
    assert resolve_run(dict(r,race_date=date(2026,12,5),race_date_source="race_detail",
        previous_date="12/04"),TODAY)["date_conflict"]
    assert resolve_run(dict(r,previous_date="12/20"),TODAY)["date_conflict"]
    assert resolve_run(dict(r,previous_date="12/05",previous_track="京都"),TODAY)["date_conflict"]
    a=resolve_run(dict(r,previous_date="12/05"),TODAY)
    b=resolve_run(dict(r,label="2走前",previous_date="12/06"),TODAY)
    assert all(x["date_conflict"] for x in validate_order([a,b],TODAY))
    assert last_days([dict(b,label="2走前")],TODAY) is None
