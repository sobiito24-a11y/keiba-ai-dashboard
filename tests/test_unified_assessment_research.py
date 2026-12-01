from core.unified_assessment_research import exact_course_history, score_proximity

def test_same_course_requires_all_conditions_and_verified_date():
    current=dict(venue="大井",surface="ダ",distance=1800)
    a=dict(current,date="2026-11-16",race_id="a",date_verified=True,finish="2着")
    b=dict(a,race_id="b",distance=1600)
    c=dict(a,race_id="c",date_verified=False)
    assert exact_course_history(current,[a,b,c],race_date="2026-12-01")==dict(starts=1,top3=1,unknown=1)

def test_unknown_is_not_a_failed_run():
    current=dict(venue="大井",surface="ダ",distance=1800)
    assert exact_course_history(current,[],race_date="2026-12-01")==dict(starts=0,top3=0,unknown=3)

def test_future_and_duplicate_are_not_evidence():
    current=dict(venue="大井",surface="ダ",distance=1800)
    a=dict(current,date="2026-11-16",race_id="a",date_verified=True,finish="2着")
    assert exact_course_history(current,[a,a,dict(a,race_id="b",date="2026-12-01")],race_date="2026-12-01")==dict(starts=1,top3=1,unknown=2)

def test_proximity_keeps_score_and_rank():
    result=score_proximity({8:31.8,6:28.8,1:61.5},display_width=3.1)
    assert [r["horse_no"] for r in result]==[1,8,6]
    assert result[2]["near_previous"] and result[2]["score"]==28.8
