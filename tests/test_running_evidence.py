from copy import deepcopy
from core.running_evidence import summarize, name_lines
from core.all_field_commentary import classify

def horse():
    def run(label,date,rank,a,b,finish,venue="中山",turn="右"):
        return dict(label=label,date=date,venue=venue,surface="ダ",distance=1200,turn=turn,finish=finish,
                    past_late3f_seconds=36.1,past_late3f_rank=rank,past_late3f_field=12,
                    past_initial_position=a,past_last_position=b,past_head_count=12)
    return dict(no="7",name="馬A",mode="jra",age="牡3",age3_mixed=True,
                race_context={"race_date":"2026-12-06","turn":"右"},
                explorer_facts={"current_condition":{"venue":"中山","surface":"ダ","distance":1200},
                "training":"C","weight_delta":-1,
                "runs":[run("前走","2026-11-28",1,1,1,2),run("2走前","2026-11-10",3,5,4,4),
                        run("3走前","2026-10-26",2,2,3,3,"東京","左")]})

def test_all_three_and_read_only():
    h=horse(); original=deepcopy(h)
    r=summarize(h)
    assert r["late_count"]==3 and r["late_n"]==3
    assert [r["late1"],r["late2"],r["late3"]]==[1,1,1]
    assert r["front1"]==1 and r["front3"]==2 and r["pos_n"]==3
    assert "同場同距離/同回り" in r["condition_labels"][0]
    assert "同回り" not in r["condition_labels"][2]
    assert "調教C（単独除外なし）" in r["notes"]
    assert "3歳・古馬混合（参考）" in r["notes"]
    assert "末脚 3/3・先行粘り 2/3"==name_lines(h)[0]
    assert "内数" in r["lead_text"]
    assert h==original

def test_missing_rank_and_current_result_never_counted():
    h=horse()
    runs=h["explorer_facts"]["runs"]
    runs[0]["date"]="2026-12-06"
    runs[1].pop("past_late3f_field")
    r=summarize(h)
    assert r["late_n"]==1 and r["late_count"]==1
    assert r["pos_n"]==2 and r["front1"]==0
    h["race_context"]={}
    assert summarize(h)["late_n"]==0

def test_duplicate_or_conflicting_dates_are_not_counted():
    h=horse()
    h["explorer_facts"]["runs"][1]["date"]=h["explorer_facts"]["runs"][0]["date"]
    assert summarize(h)["pos_n"]==0

def test_lower_pure_rank_and_training_c_do_not_block_verified_fact():
    assert classify({"grade":"D","pure_rank":14,"verified_running":True,"severe":True})[0]=="✔︎"
    assert classify({"grade":"A","pure_rank":1})==(None,None)

def test_jockey_upgrade_requires_matching_audit_and_twenty_starts():
    h=horse();p=h["explorer_facts"]
    p.update(current_jockey="騎手A",previous_jockey="騎手B",jockey_status="乗替",weight_delta=1)
    j=dict(upgrade=True,jockey_change_status="乗替",current_jockey_name="騎手A",previous_jockey_name="騎手B",
           current_jockey_place_rate=40,previous_jockey_place_rate=20,current_jockey_sample_size=30,previous_jockey_sample_size=20)
    h["candidate_evidence"]={"audit":{"jockey":j}}
    assert any("+20pt" in s for s in summarize(h)["notes"])
    j["previous_jockey_sample_size"]=19
    assert not any("複勝率" in s for s in summarize(h)["notes"])

def test_turn_does_not_infer_from_wind_or_venue():
    h=horse();h["race_context"]["turn"]="向かい風（直線）"
    assert not any("同回り" in s for s in summarize(h)["condition_labels"])

def test_mode_specific_recurrence_and_no_double_count():
    from core.running_evidence import strong_running
    assert not strong_running("jra",1,1)
    assert strong_running("jra",2,0)
    assert strong_running("jra",0,2)
    assert strong_running("nar",0,1)
    assert not strong_running("nar",1,0)
    assert not strong_running("unknown",3,3)
    h=horse()
    h["explorer_facts"]["runs"] = [h["explorer_facts"]["runs"][0]]
    r=summarize(h)
    assert r["front1"]==r["front3"]==1
    assert not r["strong_running"]
    h["mode"]="nar"
    assert summarize(h)["strong_running"]

def test_leading_count_internal_only():
    h=horse()
    assert summarize(h)["front1"]==1
    assert "先頭" not in name_lines(h)[0]
    assert "先頭粘り" not in name_lines(h)[1]


def test_jra_and_nar_missing_fields_visible_and_not_zero():
    from core.running_evidence import display_counts
    from core.race_explorer_ui import _cell
    for mode in ("jra","nar"):
        h=horse()
        h["mode"]=mode
        for r in h["explorer_facts"]["runs"]:
            for k in list(r):
                if k.startswith("past_"):
                    r.pop(k)
        assert display_counts(summarize(h)) == ("未取得","未取得")
        assert name_lines(h)[0] == "末脚 未取得・先行粘り 未取得"
        html=_cell(h,{"name":h["name"],"age":"牡3"},"name")
        assert "末脚 未取得" in html and "先行粘り 未取得" in html
        h["explorer_facts"]["runs"][0].update(past_late3f_seconds=36.1,past_late3f_rank=7,past_late3f_field=12)
        assert name_lines(h)[0] == "末脚 0/1・先行粘り 未取得"


def test_legacy_japanese_race_date_key():
    h=horse()
    h["race_context"]={"開催日":"2026-12-06"}
    assert summarize(h)["late_n"]==3
    h["race_context"]={}
    assert name_lines(h)[0]=="末脚 未取得・先行粘り 未取得"


def test_recovery_rows_includes_running_evidence():
    from core.game_race_ui import recovery_rows
    from tests.test_race_explorer_ui import field
    for mode in ("jra","nar"):
        _,_,_,view=field(mode,9)
        for h in view:
            h["explorer_facts"]["runs"]=[]
        rows=recovery_rows(view)
        assert len(rows)==len(view)
        assert all(r["末脚"]=="未取得" and r["先行粘り"]=="未取得" for r in rows)
