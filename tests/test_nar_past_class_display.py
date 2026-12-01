from core.nar_past_class_display import display_class, saved_class, official_class
from copy import deepcopy


def test_official_class_from_exact_race_identity():
    run = dict(race_id="202635110810", date="2026-11-08", venue="盛岡",
               race_name="ブリーダーズスタリオ")
    before = deepcopy(run)
    grade, source = display_class(run)
    assert grade == "C1五組"
    assert "k_babaCode=10" in source and "k_raceNo=10" in source
    assert run == before
    assert official_class(dict(run, date="2026-11-09")) == (None, None)
    assert official_class(dict(run, venue="大井")) == (None, None)
    assert official_class(dict(run, race_id="202635110811")) == (None, None)


def test_saved_class_only_and_full_groups():
    for raw, expected in [
        ("3歳三 四", "3歳三 四"), ("２歳五 六", "2歳五 六"),
        ("3歳11 12", "3歳11 12"), ("C29", "C29"),
        ("Ｃ２九組", "C2九組"), ("C2-9組", "C2-9組"),
        ("C2 9組", "C2 9組"), ("名前付き賞Ｃ２十四 十五 十六", "C2十四 十五 十六"),
        ("賞Ｂ１二Ｂ２二選抜特別", "B1二B2二"),
        ("2歳 選抜牝馬", "2歳 選抜牝馬"),
        ("スポンサー名", None)]:
        assert saved_class(dict(venue="大井", race_name=raw)) == expected


def test_oi_verified_class_does_not_show_sponsor_title():
    label, source = display_class(dict(race_id="202644102704", date="2026-10-27",
        venue="大井", race_name="ひと、つながる。墨田"))
    assert label == "3歳三 四" and source
