from datetime import date, datetime, timezone
from core.venue_clock_research import (observation,deduplicate,venue_table,corner_report,
    summarize,day_offset,feature,compare,day_adjustments)
from core.past_clock_reference import course_layout
from core.class_index_context import display_parse_class
import pytest

def raw(i=1, **kw):
    r=dict(date="2026-10-17",race_id="202605041001",venue="東京",
        surface="芝",distance=1600,past_turn="左A",past_pace="M",past_going="良",
        finish=i,past_head_count=12,finish_time="1:34.5",
        past_late3f_seconds=34.5,past_corner4=i,
        class_context=display_parse_class("東京","2歳未勝利"))
    r.update(kw)
    return r

def obs(i,**kw):
    return observation(raw(i,**kw),"馬"+str(i),date(2026,12,6),
        datetime(2026,11,1,tzinfo=timezone.utc))

def test_layout_and_mode_and_missing_class():
    assert course_layout("右 外B")=="右外B"
    assert course_layout("右A")!="右B"
    assert obs(1)["mode"]=="jra"
    assert obs(1)["exact"] is not None
    assert obs(1,class_context=None)["exact"] is None
    assert obs(1,past_turn=None) is None
    assert obs(13) is None

def test_podium_reference_and_acquisition_guard():
    rows=[obs(i) for i in (1,2,3)]
    assert not summarize(rows,date(2026,10,17),min_races=1)
    ref=summarize(rows,date(2026,11,1),min_races=1)
    assert len(ref)==1 and list(ref.values())[0]["time_median"]==94.5
    assert not summarize(rows,date(2026,11,2),min_races=1,
        observed_before=datetime(2026,11,1,tzinfo=timezone.utc))
    assert not summarize(rows[:2],date(2026,11,2),min_races=1)
    assert list(summarize(rows,date(2026,11,2)).values())[0]["time_median"] is None
    assert not any(x["qualified"] for x in venue_table(rows,date(2026,11,2)))

def test_conflicting_repeats_exclude_whole_race():
    rows=[obs(i) for i in (1,2,3)]
    assert len(deduplicate(rows+rows)[0])==3
    assert deduplicate(rows+[obs(1,finish_time="1:35.5")])==([],1)

def test_daily_offset_excludes_target_and_abstains():
    row=obs(1)
    k=(row["day"],"東京","芝","左A","良")
    offsets={k:[(row["race_id"],9.),("r2",.2),("r3",.3),("r4",.4)]}
    assert day_offset(row,offsets)==pytest.approx(.48)
    assert day_offset(row,{k:offsets[k][:3]}) is None
    base=dict(time_median=95.,late_median=35.,time_scale=1.,late_scale=.5)
    result=feature(row,base,.48)
    assert result["time_delta"]==.5 and result["late_delta"]==.5
    assert result["day_delta"]==pytest.approx(.98)
    assert feature(row,base)["day_delta"] is None

def test_corner_is_within_race_and_no_outcomes_no_claim():
    rows=[obs(1,past_corner4=1,past_late3f_seconds=35.),obs(3,past_corner4=12,past_late3f_seconds=34.)]
    assert corner_report(rows)[0]["back_minus_front_late"]==-1.
    assert compare([],rows)["comparisons"]==[]
