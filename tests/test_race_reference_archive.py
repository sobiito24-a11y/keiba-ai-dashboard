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


def test_nar_final_page_matches_date_and_names():
    from core.nar_past_reference import parse
    from datetime import datetime
    ident={"mode":"nar","race_id":"202644120601","horses":[{"horse_no":1,"name":"馬A"},{"horse_no":2,"name":"馬B"}]}
    info={"venue":"大井","race_date":"2026-12-06"}
    html="""<h4>2026年12月6日（日） 大 井 第1競走 10:00発走</h4>
    <h4>単勝・複勝 オッズ （最終）</h4><table>
    <tr><th>枠</th><th>馬番</th><th>馬名</th><th>単勝オッズ</th><th colspan="2">複勝オッズ</th><th>性齢</th><th>馬体重(増減)</th></tr>
    <tr><td rowspan="2">1</td><td>1</td><td>馬A</td><td>2.5</td><td>1.2-</td><td>1.7</td><td>牡3</td><td>480 (+2)</td></tr>
    <tr><td>2</td><td>馬B</td><td>6.5</td><td>1.8-</td><td>2.7</td><td>牡3</td><td>462 (-1)</td></tr></table>"""
    now=datetime.fromisoformat("2026-12-07T10:00:00+09:00")
    q,weights=parse(html,ident,info,now=now)
    assert q["coverage"]["place"]["count"]==2
    assert weights=={"1":(480,2),"2":(462,-1)}
    import pytest
    with pytest.raises(ValueError):
        parse(html.replace("馬A","別馬"),ident,info,now=now)
    with pytest.raises(ValueError):
        parse(html.replace("（最終）","（中間）"),ident,info,now=now)
