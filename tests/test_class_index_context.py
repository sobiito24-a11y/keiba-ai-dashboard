from copy import deepcopy
import pytest
from core.class_index_context import NAR_CLASSES, JRA_VENUES, parse_class, compare_admin, past_class_index_rows

def test_general_vocabulary_all_venues():
    assert len(NAR_CLASSES)==15 and len(JRA_VENUES)==10
    for venue, tiers in NAR_CLASSES.items():
        for tier in tiers:
            obj=parse_class(venue,tier)
            assert obj and obj["classes"]==(tier,), (venue,tier,obj)

def test_tokai_and_nankan_group_are_not_same_class():
    a=parse_class("名古屋","C29")
    b=parse_class("大井","C2九組")
    assert a["classes"]==("C",) and a["groups"]==(("C",((29,""),)),)
    assert b["classes"]==("C2",) and b["groups"]==(("C2",((9,""),)),)
    assert compare_admin(a,b) is None
    assert compare_admin(parse_class("大井","C2一"),parse_class("大井","C2三"))=="上位組"
    assert compare_admin(parse_class("大井","C2一 二 三"),parse_class("大井","C2三"))=="同級・組比較不能"
    assert parse_class("大井","C21112") is None

@pytest.mark.parametrize("venue,label,kind",[
    ("帯広","BG2","grade"),("門別","HIII","grade"),("盛岡","M1","grade"),
    ("大井","SⅡ","grade"),("名古屋","SPⅠ","grade"),("園田","重賞Ⅱ","grade"),
    ("高知","JpnIII","grade"),("東京","GI","grade"),
    ("東京","3歳以上2勝クラス","jra_flat"),("東京","障害未勝利","jump"),
    ("東京","J・GⅠ","jump_grade"),("大井","3歳三 四","age_limited"),
    ("大井","B2三 B3一","nar_general"),("門別","A4-2～B3","nar_general"),
])
def test_explicit_classes(venue,label,kind):
    assert parse_class(venue,label)["kind"]==kind

def test_no_unjustified_order_and_no_future_data():
    assert parse_class("大井","グラスホッパー賞") is None
    assert compare_admin(parse_class("大井","3歳一"),parse_class("大井","C2一")) is None
    assert compare_admin(parse_class("大井","A2以下"),parse_class("大井","B1")) is None
    h=dict(race_context={"race_date":"2026-12-01"},explorer_facts={"runs":[
        dict(label="前走",date="2026-11-16",venue="名古屋",race_name="C29",class_raw="C2",time_index=40),
        dict(label="2走前",date="2026-12-01",venue="大井",race_name="C2三",time_index=65),
        dict(label="3走前",date="2026-11-01",venue="大井",race_name="スポンサー賞",class_raw="B2",time_index=50)]})
    before=deepcopy(h)
    rows=past_class_index_rows(h)
    assert len(rows)==2 and rows[0]["class_context"]["classes"]==("C",)
    assert rows[0]["index"]==40 and rows[1]["class_context"] is None
    assert h==before


def test_age_and_local_group_variants():
    assert parse_class("佐賀","C2ー5組")["groups"] == (("C2",((5,""),)),)
    assert parse_class("高知","C1ー3")["groups"] == (("C1",((3,""),)),)
    assert parse_class("門別","3歳以上C4ー2")["flags"] == ()
    assert parse_class("名古屋","3歳1-2")["kind"] == "age_limited"
    assert parse_class("園田","2歳未勝利一")["kind"] == "age_limited"
    assert parse_class("帯広","3・4歳")["age"] == "3・4歳限定"
    assert compare_admin(parse_class("東京","3歳以上2勝クラス"),parse_class("東京","3歳以上1勝クラス")) == "上位級"
