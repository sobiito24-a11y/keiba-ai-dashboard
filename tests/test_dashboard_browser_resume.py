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
