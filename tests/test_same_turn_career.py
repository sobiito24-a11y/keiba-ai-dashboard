from datetime import date

from core.career_condition_records import course_turn, summarize


def test_course_turn_special_cases():
    assert course_turn("中京", "ダ", 1800) == "左"
    assert course_turn("阪神", "ダ", 1800) == "右"
    assert course_turn("新潟", "芝", 1000) == "直線"
    assert course_turn("新潟", "芝", 1600) == "左"
    assert course_turn("大井", "ダ", 1650) == "左"
    assert course_turn("大井", "ダ", 1600) == "右"
    assert course_turn("大井", "ダ", None) is None
    assert course_turn("海外", "ダ", 1800) is None
    assert course_turn("東京", "障", 3000) is None


def row(venue, ground, distance, finish):
    return dict(date=date(2026, 11, 1), venue=venue, surface=ground, distance=distance, finish=finish)


def test_same_turn_same_surface_other_venue_and_distance():
    rows = [row("東京","ダ",1600,1), row("中京","ダ",1800,2),
            row("新潟","ダ",1200,3), row("阪神","ダ",1800,4),
            row("東京","芝",1800,1)]
    current = dict(venue="中京",surface="ダ",distance=1800)
    result = summarize(rows,current)
    assert result["record_turn"] == [1,1,1,0]
    assert result["record_venue_distance"] == [0,1,0,0]


def test_unknown_does_not_become_no_experience():
    current = dict(venue="中京",surface="ダ",distance=1800)
    assert summarize([row("阪神","ダ",1800,1)],current)["record_turn"] == [0,0,0,0]
    assert "record_turn" not in summarize([row("海外","ダ",1800,1)],current)
    assert "record_turn" not in summarize([row("新潟","芝",1600,1)],
                                         dict(venue="新潟",surface="芝",distance=1000))
