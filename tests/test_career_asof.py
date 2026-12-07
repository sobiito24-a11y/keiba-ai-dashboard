from datetime import date
from core.career_condition_records import certified_prefix, summarize, jra_rows, nar_rows

def test_next_day_summary_may_lag_result_history():
    cutoff=date(2026,12,6)
    rows=[dict(date=date(2026,9,5),venue="中山",surface="ダ",distance=1200,finish=4),
          dict(date=date(2026,9,22),venue="中山",surface="ダ",distance=1200,finish=2),
          dict(date=cutoff,venue="中山",surface="ダ",distance=1200,finish=4)]
    for expected in [(0,1,0,1),(0,1,0,2)]:
        before=certified_prefix(rows,cutoff,expected)
        assert len(before)==2
        assert summarize(before,dict(venue="中山",surface="ダ",distance=1200))=={
            "record_venue":[0,1,0,1],"record_distance":[0,1,0,1],"record_venue_distance":[0,1,0,1],"record_turn":[0,1,0,1]}
    assert certified_prefix(rows,cutoff,(0,0,0,1)) is None

def test_jra_profile_lag_integration(monkeypatch):
    from core import jra_past_history_refresh
    cutoff=date(2026,12,6)
    runs=[dict(date="2026-09-05",venue="中山",surface="ダ",distance=1200,finish=5),
          dict(date="2026-09-22",venue="中山",surface="ダ",distance=1200,finish=2),
          dict(date="2026-12-06",venue="中山",surface="ダ",distance=1200,finish=16)]
    monkeypatch.setattr(jra_past_history_refresh,"profile_runs",lambda *a:runs)
    html="<table><thead><tr><th>種別</th><th>1着</th><th>2着</th><th>3着</th><th>4着～</th><th>出走</th></tr></thead><tbody><tr><td>合計</td><td>0</td><td>1</td><td>0</td><td>1</td><td>2</td></tr></tbody></table>"
    before=jra_rows(html,"https://sports.yahoo.co.jp/keiba/directory/horse/2024100454","2024100454","ギムナシオン",cutoff)
    assert before is not None and len(before)==2

def test_nar_after_race_summary_does_not_add_current_finish():
    cutoff=date(2026,12,6)
    html="<h2>馬A</h2><table><tr><th>年月日</th><th>競馬場</th><th>R</th><th>距離</th><th>着順</th></tr><tr><td>2026/12/06</td><td>大井</td><td>1</td><td>ダ1200</td><td>1</td></tr><tr><td>2026/11/22</td><td>大井</td><td>2</td><td>ダ1200</td><td>2</td></tr></table>"
    for expected in ((1,1,0,0),(0,1,0,0)):
        result=nar_rows(html,"馬A",cutoff,expected)
        assert len(result)==1 and result[0]["finish"]==2

# Include new display/identity checks in the existing targeted CI workflow.
from tests.test_same_turn_career import (test_course_turn_special_cases,
    test_same_turn_same_surface_other_venue_and_distance,
    test_unknown_does_not_become_no_experience)
from tests.test_newspaper_incidents import (test_equipment_identity_and_unknown,
    test_incidents_only_from_published_position_annotation,
    test_blinker_display_does_not_infer_first)

from tests.test_newspaper_incidents import (test_public_yuma_racecard_actual_initial_blinker_structure,
    test_official_jra_racecard_blinker_icon_in_number_column, test_incident_in_note_and_tooltip)
