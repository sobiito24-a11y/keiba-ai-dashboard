from copy import deepcopy
from core.research_input_quality import inspect_packet,html

def row():
    return dict(pure=90,distance_index=100,course_index=None,recent3_mean=84,
        corner4=14,jockey_place_rate=30,jockey_sample_size=136,training="B",
        rest_days=70,load_change=0)

def test_input_quality_is_not_prediction_quality():
    r=row()
    before=deepcopy(r)
    a={x["item"]:x for x in inspect_packet(r,"jra",15)}
    assert a["4角想定"]["status"]=="入力確認"
    assert a["騎手成績"]["status"]=="入力確認"
    assert a["コース指数"]["status"]=="要確認"
    assert a["調教"]["status"]=="入力確認"
    assert r==before

def test_invalid_small_sample_and_nar_training():
    a={x["item"]:x for x in inspect_packet(dict(row(),corner4=16,jockey_sample_size=19,load_change=99),"nar",15)}
    assert "調教" not in a
    assert all(a[k]["status"]=="要確認" for k in ("4角想定","騎手成績","斤量増減"))
    assert inspect_packet(None,"jra",15)==[]

def test_missing_model_cannot_claim_verified_inputs():
    horse={"mode":"jra","research_input_evidence":inspect_packet(row(),"jra",15)}
    s=html(horse,{})
    assert "判定保留" in s and "保存入力確認 8/9" not in s
    horse["experimental_place_audit"]={"observed":["x"]}
    assert "保存入力確認 8/9" in html(horse,{})
