import copy
import json
from core.unified_race_decision import KEY, MARK_VERSION, freeze_race, display_decision, render
from core.unified_marks_archive import KEY as MARK_KEY, display_packet
from core.unified_marks_shadow import annotate_lineup


def fixture(n=8, mode="jra", grade="A"):
    # Uniform place scores force the cap; descending win scores fix horse 1.
    horses = [dict(horse_no=str(i), horse_name=f"H{i}", mark={1:"◎",2:"○"}.get(i,""),
                   odds_at_prediction=i+1, **{mode+"_win_probability":(n+1-i)/(n*(n+1)/2)})
              for i in range(1,n+1)]
    return dict(race_id="test", race_mode=mode, date="2026-12-15",
                venue="中山", distance=1600, surface="芝", prediction_created_at="2026-12-14T10:00:00+09:00",
                horses=horses, mobile_snapshot={
                    "horses":[dict(horse_no=h["horse_no"],horse_name=h["horse_name"],recent_races=[]) for h in horses],
                    "independent_ai_v3":{"horses":[dict(horse_no=i,name=f"H{i}",win=(n+1-i)/(n*(n+1)/2),place=.3)
                                                   for i in range(1,n+1)]},
                    "axis_confidence_v2":{"horses":[dict(horse_no=1,axis_confidence=grade)]}})


def test_single_decision_preserves_primary_and_limits_partners():
    from core.unified_marks_partner import research_partner_marks
    from core.unified_marks_shadow import research_marks
    for mode in ("jra","nar"):
        for n,cap in ((7,3),(8,3),(10,4),(12,5),(16,6)):
            r = fixture(n,mode)
            original=copy.deepcopy(r)
            expected = research_partner_marks(r) if mode=="jra" else research_marks(r)
            out=freeze_race(r, origin="new_prediction")
            p=out[MARK_KEY]
            d=display_decision(out)
            assert r==original and p["version"]==MARK_VERSION
            assert d["status"]=="ready" and d["classification"]=="勝負"
            assert d["axis"]["no"]==1 and d["origin"]=="new_prediction"
            assert len(d["partners"])<=cap and d["points"]==len(d["tickets"])<=8
            assert [x for x in p["rows"] if x["mark"] in ("◎","○","▲")]==[x for x in expected["rows"] if x["mark"] in ("◎","○","▲")]
            assert [x["no"] for x in p["rows"]]==d["selected"]
            assert all(1 in t["horses"] for t in d["tickets"])
            assert len({tuple([t["kind"]]+t["horses"]) for t in d["tickets"]})==d["points"]
            assert display_packet(out)==p
            view=[dict(no=h["horse_no"],name=h["horse_name"]) for h in r["horses"]]
            assert all(h["unified_mark_display"]["status"]=="ready" for h in annotate_lineup(view,p))
            assert not {"unified_marks_v3_research_v1","primary_mark_review_v1"} & out.keys()
            assert freeze_race(out) is out


def test_legacy_marks_are_never_rewritten_and_record_is_immutable():
    from core.unified_marks_archive import freeze_race as legacy_freeze
    old=legacy_freeze(fixture(7),origin="new_prediction")
    before=copy.deepcopy(old)
    out=freeze_race(old, origin="new_prediction")
    assert old==before
    assert all(out[k]==v for k,v in old.items())
    assert len(out[MARK_KEY]["rows"])==5
    d=display_decision(out)
    assert d["origin"]=="legacy_recomputed" and len(d["partners"])<=3
    restored=json.loads(json.dumps(out,ensure_ascii=False))
    assert display_decision(restored)==d
    restored[KEY]["points"]=999
    assert display_decision(restored)["status"]=="unavailable"
    assert freeze_race(out) is out


def test_axis_none_and_missing_probabilities_do_not_generate_tickets():
    for grade,verdict in (("C","見送り"),("B","通常")):
        out=freeze_race(fixture(10,grade=grade),origin="new_prediction")
        d=display_decision(out)
        assert d["classification"]==verdict
        if grade=="C":
            assert d["axis"] is None and d["points"]==0 and d["axis_group"]=="none"
    r=fixture()
    r["mobile_snapshot"]["independent_ai_v3"]["horses"][0].pop("place")
    out=freeze_race(r,origin="new_prediction")
    assert display_decision(out)["status"]=="unavailable"
    assert out[KEY]["points"]==0


def test_gap_cutoff_and_saved_odds_warning():
    r=fixture(16)
    for row in r["mobile_snapshot"]["independent_ai_v3"]["horses"]:
        row["place"]=.30 if row["horse_no"]<=3 else .01
    for horse in r["horses"]:
        horse["odds_at_prediction"]=0
    out=freeze_race(r,origin="new_prediction")
    d=display_decision(out)
    assert len(d["selected"])==3
    assert d["saved_market_rank"] is None and d["warnings"]
    # Results cannot alter a frozen decision.
    restored=dict(out,race_results_v1={"runners":[{"horse_no":16,"finish":1}]})
    assert freeze_race(restored) is restored and display_decision(restored)==d


def test_withdrawal_suspends_no_new_axis():
    class UI:
        def __init__(self): self.lines=[]
        def __getattr__(self,key): return lambda x:self.lines.append(str(x))
    d=display_decision(freeze_race(fixture(),origin="new_prediction"))
    before=copy.deepcopy(d)
    ui=UI()
    render(ui,d,[dict(no="1",odds="取消・除外")])
    assert any("見送り（取消・除外）" in x for x in ui.lines)
    assert any("0点" in x for x in ui.lines)
    assert d==before


def test_keiba_roundtrip_keeps_decision():
    from core.prediction_snapshot import build_event_snapshot, keiba_bytes, load_keiba
    r=fixture()
    r.update(race_id="202609050611",race_number="11",prediction_result={"race_mode":"jra"})
    frozen=freeze_race(r,origin="new_prediction")
    loaded=load_keiba(keiba_bytes(build_event_snapshot([frozen])))["races"][0]
    assert display_decision(loaded)==frozen[KEY]
