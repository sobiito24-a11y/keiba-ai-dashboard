from copy import deepcopy
from datetime import datetime, timezone
import json
from core.condition_evidence import attention
from core.condition_evidence_capture import capture, merge, export
from core.condition_evidence_store import append, owner_export
from core.career_condition_records import VERSION


def horse():
    runs=[
        dict(date="2026-11-18",label="前走",venue="大井",surface="ダ",distance=1200,finish=8,time_index=36),
        dict(date="2026-10-29",label="2走前",venue="大井",surface="ダ",distance=1400,finish=8,time_index=39),
        dict(date="2026-10-06",label="3走前",venue="大井",surface="ダ",distance=1400,finish=5,time_index=45),
        dict(date="2026-09-16",venue="大井",surface="ダ",distance=1200,finish=3,
             race_name="C2五六七",source="nar_official_horse_history"),
        dict(date="2026-09-02",venue="大井",surface="ダ",distance=1200,finish=7)]
    current=dict(venue="大井",surface="ダ",distance=1200)
    return dict(no="8",name="ジャスミン",mode="nar",ability=41.8,race_context={"race_date":"2026-12-03"},
        explorer_facts=dict(current_condition=current,runs=deepcopy(runs[:3]),saved_class_history=runs),
        career_condition_records=dict(version=VERSION,name="ジャスミン",cutoff="2026-12-03",
            current=current,scope="通算",counts={"record_venue_distance":[0,1,3,5]},
            source="https://www.keiba.go.jp/",acquired_at="2026-12-03T06:00:00+00:00"))


def test_priority_and_missingness():
    h=horse()
    before=deepcopy(h)
    assert attention(h)==("過去に好走","4走前・同条件3着")
    assert h==before
    h["explorer_facts"]["runs"][0]["finish"]=2
    h["explorer_facts"]["saved_class_history"][0]["finish"]=2
    assert attention(h)==("近走好走","前走・同条件2着")
    h=horse()
    h["explorer_facts"]["saved_class_history"][3]["finish"]=4
    assert attention(h)==("同条件実績あり","3着内4/9回（44.4%）")
    h["career_condition_records"]["counts"]["record_venue_distance"]=[0,0,0,7]
    assert attention(h)[0]=="好走実績なし"
    h["career_condition_records"]["counts"]["record_venue_distance"]=[0,0,0,0]
    assert attention(h)[0]=="同条件未経験"
    h["career_condition_records"]["cutoff"]="2026-12-04"
    assert attention(h)[0]=="評価材料不足"


def test_capture_dates_phase_dedup_and_durable_store(tmp_path):
    h=horse()
    h["explorer_facts"]["saved_class_history"].append(dict(date="2026-12-03",venue="大井",surface="ダ",distance=1200,finish=1))
    rid="202644120309"
    pred=dict(race_id=rid,generated_at="2026-12-03T04:00:00+00:00",
              input=dict(race_id=rid,post_time="2026-12-03T07:00:00+00:00"))
    before=deepcopy(h)
    early=datetime(2026,12,3,6,30,tzinfo=timezone.utc)
    late=datetime(2026,12,3,8,tzinfo=timezone.utc)
    a=capture([h],rid,"2026-12-03",pred,now=early)
    b=capture([h],rid,"2026-12-03",pred,now=late)
    assert len(a)==len(b)==1
    assert a[0]["observation_phase"]=="prestart" and b[0]["observation_phase"]=="poststart"
    assert b[0]["career"]["phase"]=="prestart"
    assert len(a[0]["past_runs"])==5
    assert all(x["run_date"]<"2026-12-03" for x in a[0]["past_runs"])
    assert h==before and a[0]["sabcd"] is None
    journal=merge(merge({},a),a+b)
    assert len(journal)==2 and len(json.loads(export(journal))["observations"])==2
    env={"KEIBA_CLASS_ARCHIVE_OWNER_MODE":"1","KEIBA_CLASS_ARCHIVE_SQLITE":str(tmp_path/"journal.sqlite")}
    assert append(journal,env)==2
    assert append(journal,env)==0
    assert len(json.loads(owner_export(env))["observations"])==2
    assert append(journal,{}) is None
