from datetime import date
import pytest
from core.past_clock_evidence import clock, pace, going, corner4, early3f, facts, compact_html
from core.past_clock_reference import references, complete_podiums, key
from core.class_index_context import display_parse_class

def test_parsers_do_not_guess():
    assert clock("1:34.5")=="1:34.5"
    assert clock("1:60.5") is None
    assert pace(" H ")=="H" and pace("ハイ") is None
    assert going("稍")=="稍重"
    assert corner4("- - 6 5",16)==5
    assert corner4("6 5",16) is None
    assert corner4("1 2 3 9",8) is None
    assert early3f("前 35.2")==35.2 and early3f("前----") is None
    assert facts({"finish_time":"0:35.0","past_late3f_seconds":38.0})["past_late3f_seconds"] is None

def test_compact_missing_and_present():
    assert compact_html({},"run_latest")==""
    html=compact_html({"run_latest_finish_time":"1:34.5","run_latest_past_late3f_seconds":34.1,
                       "run_latest_past_pace":"H","run_latest_past_going":"稍","run_latest_past_corner4":5},"run_latest")
    assert "1:34.5 / 上34.1" in html
    assert "稍重" in html and "4角5" in html and "past-pace-H" in html

def sample(n,d,k):
    return [dict(race_id=str(n),horse_name=str(i),day=d,key=k,finish=i,finish_time=90.+i,late3f=35.+i,early_section=55.) for i in (1,2,3)]

def test_reference_podium_complete_and_earlier_only():
    k=("東京","芝",1600,"S")
    d=date(2026,11,1)
    rows=sample(1,d,k)+sample(2,date(2026,11,2),k)[:2]+sample(3,date(2026,11,3),k)
    assert len(complete_podiums(rows))==6
    ref=references(rows,date(2026,11,3),min_races=2)[0]
    assert ref["races"]==1 and ref["finish_median"] is None
    ref=references(rows,date(2026,11,4),min_races=2)[0]
    assert ref["races"]==2 and ref["finish_median"]==92.
    assert ref["late3f_median"]==37.

def test_reference_exact_condition():
    run=dict(venue="東京",surface="芝",distance=1600,
             class_context=display_parse_class("東京","2歳未勝利"),past_turn="左",
             past_going="良",past_pace="S")
    assert key(run)
    assert key(run)!=key(dict(run,past_pace="H"))
    assert key(run)!=key(dict(run,past_going="重"))
    assert key(dict(run,past_pace=None)) is None
    assert key(dict(run,past_turn=None)) is None
