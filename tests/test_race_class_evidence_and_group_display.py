"""Race class evidence and past-run display regressions."""
import pytest
from bs4 import BeautifulSoup
from core.jra_notebook_logic import race_class_info as jra_class, race_class_info_from_soup as jra_header, _jra_newspaper_past_runs
from core.nar_notebook_logic import race_class_info as nar_class, race_class_info_from_soup as nar_header
from core.class_display import local_class_display
from core.recent_races import recent_races_detail_text

@pytest.mark.parametrize("letter", ["A", "B", "C"])
def test_course_letter_is_not_class(letter):
    assert jra_class("芝1600m 外 " + letter) == (None, "")
    assert nar_class("ダ1400m " + letter) == (None, "")

def test_shiragiku_uses_explicit_class_not_rail_or_past_icon():
    soup = BeautifulSoup('<div class="RaceName">白菊賞</div>'
                         '<div class="RaceData01">芝1600m 外 C</div>'
                         '<div class="RaceData02">サラ系2歳 1勝クラス</div>'
                         '<div class="PastRace"><div class="RaceName"><span class="Icon_GradeType1"></span>別競走</div></div>', "html.parser")
    assert jra_header(soup) == (30, "1勝")

def test_shiragiku_past_slot_reads_class_badge():
    soup = BeautifulSoup('<dl><ul class="Past_Wrapper"><li class="Past">'
                         '<div class="Data03">白菊賞 C</div><span class="Icon_GradeType" title="1勝クラス"></span>'
                         '<div class="RaceName">白菊賞</div></li></ul></dl>', "html.parser")
    assert _jra_newspaper_past_runs(soup, None)[0]["class_label"] == "1勝"

def test_nar_age_race_does_not_read_past_class():
    soup = BeautifulSoup('<div class="RaceName">2歳ー7組</div><div class="RaceData02">サラ系2歳</div>'
                         '<div class="PastRace"><div class="RaceName">C2-15</div></div>', "html.parser")
    assert nar_header(soup) == (None, "2歳")

@pytest.mark.parametrize("name,label,expected", [
    ("C2-15", "C2", "C2-15"), ("Ｃ２－１５", "C2", "C2-15"),
    ("C2十五組", "C2", "C2-十五"), ("C29", "C2", "C29"),
    ("一般C2", "C2", "C2"), ("白菊賞", "1勝", "1勝"),
])
def test_group_display(name,label,expected):
    assert local_class_display({"race_name": name, "class_label": label}) == expected

def test_group_display_does_not_change_base_score():
    assert nar_class("C2-15")[0] == nar_class("C2")[0]
    assert "C2-15" in recent_races_detail_text({"_past_runs":[{"label":"前走","race_name":"C2-15","class_label":"C2","position":2}]})
