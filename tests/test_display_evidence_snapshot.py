from types import SimpleNamespace
from core.display_evidence_snapshot import KEY, freeze, append
from core.class_index_context import display_current_class


def current(venue, title, header, legacy):
    return display_current_class(dict(
        race_context=dict(race_name=title, race_data2=header, class_label=legacy,
                          racecourse=venue, race_date="2026-12-05"),
        explorer_facts={"current_condition": {"venue": venue}}))


def test_jra_explicit_condition_not_legacy_a():
    p = current("中京", "こうやまき賞",
                "4回 中京 1日目 サラ系２歳 １勝クラス (混) 馬齢 8頭 本賞金:1140万円", "A級")
    assert p["classes"] == ("1勝",)
    assert p["age"] == "2歳限定"


def test_nar_title_group_and_header():
    p = current("高知", "Bー2", "11回 高知 3日目 サラ系一般 B 10頭 本賞金:140万円", "重賞")
    assert p["classes"] == ("B",)
    assert p["groups"] == (("B", ((2, ""),)),)


def test_nar_mixed_and_youth():
    p = current("高知", "AB混合", "11回 高知 3日目 サラ系一般 AB 8頭 本賞金:180万円", "B級")
    assert p["classes"] == ("A", "B")
    p = current("佐賀", "アルデバラン特別(2歳)",
                "15回 佐賀 1日目 サラ系２歳 2歳 9頭 本賞金:100万円", "C2")
    assert p["kind"] == "age_limited"
    assert p["age"] == "2歳限定"


def test_freeze_missing_grade_does_not_use_legacy():
    race = dict(race_id="202607040501", race_mode="jra", venue="中京",
                horses=[dict(horse_no="1", horse_name="テスト", grade="D")])
    result = SimpleNamespace(debug_info={}, race_info={"racecourse": "中京"})
    frozen = freeze(race, result)
    assert frozen["horses"][0]["sabcd"] is None
    assert frozen["observations"] == []
    race[KEY] = frozen
    valid = dict(race_id=race["race_id"], mode="jra", horse_no="1", horse_name="テスト",
                 observation_phase="poststart", sabcd="A")
    invalid = dict(valid, horse_name="別馬")
    updated = append(race, result, [valid, invalid, valid])
    assert updated["horses"] == frozen["horses"]
    assert updated["observations"] == [valid]
    assert not frozen["observations"]


def test_adjacent_mixed_tiers_and_unrelated_titles():
    from core.class_index_context import display_parse_class, compare_admin
    for venue, raw, expected in (("高知", "AB", ("A", "B")),
                                  ("佐賀", "A2B混合", ("A2", "B")),
                                  ("園田", "A2B1 3歳以上", ("A2", "B1"))):
        p = display_parse_class(venue, raw)
        assert p["classes"] == expected
        assert compare_admin(p, p) is None
    assert display_parse_class("高知", "ABC賞") is None
    assert display_parse_class("佐賀", "アルデバラン特別") is None
