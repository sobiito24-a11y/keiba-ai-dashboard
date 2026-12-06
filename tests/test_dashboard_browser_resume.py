from core.dashboard_browser_resume import encode_archive, decode_archive, race_navigation_state, MAX_BYTES

def test_browser_archive_roundtrip_and_limits():
    original=b"PK test archive"
    entry=encode_archive("20261205_all.keiba",original,"signature")
    assert decode_archive(dict(entry,kind="restore"))==("20261205_all.keiba",original)
    assert decode_archive(dict(entry,kind="saved")) is None
    assert decode_archive(dict(entry,kind="restore",name="bad.html")) is None
    assert decode_archive(dict(entry,kind="restore",data="%%%")) is None
    assert decode_archive(dict(entry,kind="restore",data="")) is None
    assert encode_archive("large.keiba",b"x"*(MAX_BYTES+1),"sig") is None

def test_browser_race_resume_requires_exact_archive_match():
    races=[dict(race_id="202606050111",date="2026-12-05",race_mode="jra",venue="中山")]
    assert race_navigation_state(races,"other")=={}
    assert race_navigation_state(races,"")=={}
    assert race_navigation_state(races,"202606050111")=={
        "dashboard_date":"2026-12-05","dashboard_race_mode_2026-12-05":"jra",
        "dashboard_venue_2026-12-05_jra":"中山","dashboard_selected_race_id":"202606050111"}

def test_updated_archive_encodes_latest_event(monkeypatch):
    from core import prediction_snapshot
    from core.dashboard_browser_resume import updated_archive
    event = {"races":[{"race_id":"202606050111","display_evidence_v1":{"observations":[{"finish_time":"1:23.4"}]}}]}
    monkeypatch.setattr(prediction_snapshot,"keiba_bytes",lambda e: repr(e).encode())
    monkeypatch.setattr(prediction_snapshot,"keiba_file_name",lambda e:"updated.keiba")
    entry=updated_archive(event)
    assert decode_archive(dict(entry,kind="restore"))==("updated.keiba",repr(event).encode())
    assert updated_archive(event)["signature"]==entry["signature"]


def test_updated_resume_does_not_overwrite_research_or_cleared_storage(monkeypatch):
    from core import dashboard_application as app
    from core import dashboard_browser_resume as resume
    state={"dashboard_loaded_signature":"original","research_loaded":{"reports":{"race":{}}}}
    monkeypatch.setattr(app.st,"session_state",state)
    monkeypatch.setattr(resume,"updated_archive",lambda e: {"signature":"updated","data":"x","name":"updated.keiba"})
    assert not app._queue_updated_resume({})
    assert "dashboard_resume_pending" not in state
    state["research_loaded"]={"reports":{}}
    state["dashboard_resume_disabled"]=True
    assert not app._queue_updated_resume({})
    state.pop("dashboard_resume_disabled")
    assert app._queue_updated_resume({})
    assert state["dashboard_resume_pending"]["signature"]=="updated"
