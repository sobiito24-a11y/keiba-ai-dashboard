from types import SimpleNamespace
from copy import deepcopy
from core import race_odds as odds
from core.race_reference_archive import KEY,update_event,restore,valid_weight

def test_persist_and_restore_without_changing_prediction(monkeypatch):
    ident=dict(race_id="202606050101",mode="jra",horses=[dict(horse_no=1,name="サンプル")])
    monkeypatch.setattr(odds,"identity_from_result",lambda result:ident)
    q=odds.validate(dict(race_id=ident["race_id"],mode="jra",identities={"1":"サンプル"},
        source="fixture",received_at="2026-12-06T10:00:00+09:00",prices=[dict(kind="win",horses=[1],low=2.1,high=2.1)]),ident)
    weight=dict(race_id=ident["race_id"],mode="jra",source_url="https://example.com",prestart_observed=False,
        retrieved_at="2026-12-06T10:00:00+09:00",rows=[dict(horse_no=1,name="サンプル",current_kg=480,change_kg=0)])
    original={"races":[dict(race_id=ident["race_id"],prediction_result={"frozen":True})]}
    copy=deepcopy(original)
    res=SimpleNamespace(_reference_odds_update=dict(state=dict(saved=[],history=[q]),active=q["observation_id"]),_reference_weight_update=weight)
    event,changed=update_event(original,ident["race_id"],res)
    assert changed and original==copy
    race=event["races"][0]
    assert race["prediction_result"]==copy["races"][0]["prediction_result"]
    reopened=SimpleNamespace(_race_odds=race[odds.KEY])
    restore(reopened,race)
    assert reopened._reference_odds_active==q["observation_id"]
    assert reopened._reference_weight==weight
    assert update_event(event,ident["race_id"],res)==(event,False)
    bad=dict(weight,rows=[dict(horse_no=1,name="別馬",current_kg=480)])
    assert not valid_weight(bad,ident)
    empty=dict(weight,rows=[dict(horse_no=1,name="サンプル",current_kg=None)])
    assert update_event(event,ident["race_id"],SimpleNamespace(_reference_weight_update=empty))==(event,False)

def test_restore_career_counts_with_matching_cutoff():
    from core.career_condition_records import restore_record
    h=dict(no="1",name="馬",mode="jra",race_context={"race_date":"2026-12-06"},
        explorer_facts={"current_condition":{"venue":"中山","surface":"ダ","distance":1200}})
    ob=dict(race_date="2026-12-06",condition={"venue":"中山","surface":"ダ","distance":"1200"},
        career={"scope":"中央通算","counts":{"record_venue_distance":[1,0,1,2]}})
    assert restore_record(h,ob)["counts"]["record_venue_distance"]==[1,0,1,2]
    assert restore_record(h,dict(ob,race_date="2026-12-07")) is None
