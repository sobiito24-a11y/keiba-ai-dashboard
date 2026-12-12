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


def test_display_class_order_and_conservative_missing():
    from core.class_index_context import display_relation
    def compare(venue,past,current):
        return display_relation(parse_class(venue,past),parse_class(venue,current))
    assert compare("笠松","C20","C11")=="下位"
    assert compare("笠松","C10","C11")=="上位"
    assert compare("笠松","C11","C11")=="同級"
    assert compare("笠松","C","C")==None
    assert compare("大井","C2九組","C2一組")=="下位"
    assert compare("大井","C2一 二","C2一")==None
    assert compare("大井","3歳三","C2三")==None
    assert compare("大井","3歳三","3歳一")=="下位"
    assert compare("大井","C2","C2")=="同級"
    assert display_relation(parse_class("東京","3歳以上2勝クラス"),parse_class("阪神","3歳以上1勝クラス"))=="上位"
    assert display_relation(parse_class("名古屋","C11"),parse_class("笠松","C11")) is None

def test_class_display_evidence_keeps_both_signals_and_date_cutoff():
    from core.class_index_context import class_display_evidence
    def run(d,klass,finish):
        return dict(date=d,venue="笠松",race_name=klass,finish=finish)
    h=dict(mode="nar",race_context=dict(race_date="2026-12-04",venue="笠松",race_name="C11"),
           explorer_facts=dict(current_condition=dict(venue="笠松"),runs=[
             run("2026-11-19","C11",3),run("2026-11-06","C10",6),
             run("2026-10-07","C15",3)],
             saved_class_history=[run("2026-11-02","C11",5),run("2026-12-04","C11",1)]))
    before=deepcopy(h)
    evidence=class_display_evidence(h)
    assert evidence["label"]=="同級好走あり"
    assert evidence["movement"]=="同級継続"
    assert [s["label"] for s in evidence["signals"]]==["同級好走あり","同級凡走あり","上位善戦あり","下位好走あり"]
    assert len(evidence["rows"])==4
    assert h==before
    h["race_context"]["race_name"]="スポンサー賞"
    assert class_display_evidence(h)["label"]=="未確認"


@pytest.mark.parametrize("venue,title,group,legacy",[
    ("佐賀","2歳ー8組",8,"B2"), ("佐賀","2歳ー6組",6,"未勝利"),
    ("高知","2歳ー3",3,"新馬"), ("高知","2歳ー2",2,"未勝利")])
def test_dec12_age_group_title_does_not_inherit_legacy_adult_class(venue,title,group,legacy,monkeypatch):
    from core.class_index_context import current_class_context, display_current_class, class_display_evidence
    from core import nar_past_class_display
    monkeypatch.setattr(nar_past_class_display,"official_class",lambda _: (None,None))
    h=dict(mode="nar",race_context=dict(race_date="2026-12-12",racecourse=venue,
        race_name=title,race_data2="サラ系２歳 2歳 10頭",class_label="B2",class_rank=50),
        profile=dict(current_class=legacy),
        explorer_facts=dict(current_condition=dict(venue=venue),runs=[]))
    before=deepcopy(h)
    for parser in (current_class_context,display_current_class):
        parsed=parser(h)
        assert parsed["kind"]=="age_limited" and parsed["age"]=="2歳限定"
        assert parsed["groups"]==((group,""),)
    assert class_display_evidence(h)["label"]=="未確認"
    assert h==before
