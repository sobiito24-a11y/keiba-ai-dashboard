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


def test_oi_20261201_verified_missing_classes():
    for rid, day, venue, expected, baba in [
        ("202644091511", "2026-09-15", "大井", "A2以下", "20"),
        ("202645101211", "2026-10-12", "川崎", "A2 B1一", "21"),
        ("202644111711", "2026-11-17", "大井", "3歳以上OP", "20"),
        ("202643110611", "2026-11-06", "船橋", "A2 B1一", "19"),
    ]:
        run = dict(race_id=rid, date=day, venue=venue, race_name="スポンサー名")
        before = deepcopy(run)
        label, source = display_class(run)
        assert label == expected and f"k_babaCode={baba}" in source
        assert official_class(dict(run, date="2026-01-01")) == (None, None)
        assert official_class(dict(run, venue="東京")) == (None, None)
        assert run == before


def test_explicit_op_marker_without_sponsor_inference():
    assert saved_class(dict(venue="大井", class_raw="OP")) == "OP"
    assert saved_class(dict(venue="大井", race_name="トパーズ賞競走(OP)")) == "OP"
    assert saved_class(dict(venue="大井", race_name="SHOP賞")) is None

def test_newspaper_parenthesized_and_spaced_class_names():
    for title, expected in [("黄葉特別競走(C1五)", "C1五"), ("錦秋特別競走(C1三)", "C1三"),
        ("トゥインク(C1八)", "C1八"), ("居木賞競走(B3)", "B3"), ("奔逸絶塵賞(B2B3)", "B2B3"), ("B 3 五", "B3 五")]:
        assert saved_class(dict(venue="大井", race_name=title)) == expected
