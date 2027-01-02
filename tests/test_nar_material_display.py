from copy import deepcopy
from datetime import date
from core.nar_material_display import attach, join_run, KEY, badge
from core.nar_material_rules import evaluate_horse

def fixture():
    runs=[]; structured=[]
    for label,when,rid,margin,idx in (("前走","2026-12-20","202647122010",0.2,42),("2走前","2026-12-10","202647121010",0.4,40),("3走前","2026-12-01","202647120110",1.4,38)):
        v=dict(date=when,venue="笠松",distance=1400,finish=2,head_count=10,surface="ダ",race_id=rid)
        structured.append(dict(values=v,audit={},class_context={"comparable_class_group_v2":"adult","class_level_v2":2}))
        runs.append(dict(v,source="saved_newspaper_past_block",label=label,margin=margin,time_index=idx,passing_order="2 2 2 2"))
    raw=dict(horse_no=1,horse_name="一",recent_runs=runs,structured_recent_runs=structured,class_context={"comparable_class_group_v2":"adult","class_level_v2":2})
    shown=dict(no=1,name="一",mode="nar",score=100,mark="✓",explorer_facts={"current_condition":{"venue":"笠松","distance":1400,"surface":"ダ"}})
    return raw,shown

def test_immutable_and_no_ai_input():
    raw,shown=fixture()
    debug={"nar_newspaper_v2_input_enriched_shadow":{"horses":[raw]}}
    sources=[{"馬番":1,"馬名":"一"}]
    v=[shown]; before=deepcopy((v,debug,sources))
    result=attach(v,debug,sources,"202647010301",{"race_date":"2027-01-03"})
    assert result[0][KEY]["label"]=="有力"
    assert (v,debug,sources)==before
    assert {k:v for k,v in result[0].items() if k!=KEY}==shown
    other=[dict(shown,score=-99,mark="",odds=1,rank=10)]
    assert attach(other,debug,sources,"202647010301",{"race_date":"2027-01-03"})[0][KEY]==result[0][KEY]
    assert "確認分：有力" in badge(result[0],{})
    assert badge(result[0],{"withdrawn":True})==""

def test_unknown_and_jra():
    raw,shown=fixture()
    v=[shown]; dt={"race_date":"2027-01-03"}
    assert attach(v,{},[],"202647010301",dt)[0][KEY]["label"]=="資料不足"
    jra=[dict(shown,mode="jra")]
    assert attach(jra,{},[],"202647010301",dt)==jra
    assert badge(jra[0],{})==""

def test_strict_joins():
    raw,shown=fixture()
    x=raw["recent_runs"][0]
    assert join_run(x,raw,shown,date(2027,1,3))["four"]==2
    assert join_run(dict(x,finish=3),raw,shown,date(2027,1,3)) is None
    assert join_run(x,raw,shown,date(2026,12,20)) is None
    raw["structured_recent_runs"][0]["audit"]={"field_conflicts":["x"]}
    assert join_run(x,raw,shown,date(2027,1,3)) is None

def test_fixed_missing_not_failure():
    h=dict(no=1,name="一",runs=[],weighted_index=None)
    p=evaluate_horse(h,{"venue":"笠松","distance":1400},{"pace":"不明","decisive":{}},None)
    assert p["label"]=="資料不足"
    assert not p["caution"]
