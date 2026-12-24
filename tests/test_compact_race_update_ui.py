"""The normal Dashboard asks for only two odds actions and one weight action.

Research parsers and provenance checks remain intact; this tests only the
compact controls and that the exact fetched observation reaches the lineup.
"""
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace
import sys

import pytest

from core import race_odds, race_odds_ui_live, nar_body_weight, nar_body_weight_ui


class OnlyButtons:
    """Allow status text, but reject extra interactive widgets in compact mode."""
    def __init__(self, active=None):
        self.session_state = {}
        self.secrets = {}
        self.pressed = active
        self.buttons = []
        self.notices = []

    def columns(self, count):
        assert count == 2
        return (self, self)

    def button(self, label, **kwargs):
        self.buttons.append((label, kwargs))
        return label == self.pressed and not kwargs.get("disabled", False)

    def spinner(self, *args, **kwargs):
        return nullcontext()

    def success(self, msg):
        self.notices.append(("success", msg))

    def warning(self, msg):
        self.notices.append(("warning", msg))

    def caption(self, msg):
        self.notices.append(("caption", msg))

    def error(self, msg):
        self.notices.append(("error", msg))

    def __getattr__(self, name):
        raise AssertionError("Unexpected extra widget in compact view: " + name)


@pytest.mark.parametrize("clicked", [None, "当日リアルオッズ取得", "auto", "auto-past"])
def test_nar_compact_odds_has_exactly_two_buttons_and_no_other_widgets(monkeypatch, clicked):
    from core import independent_ai_odds, nar_official_odds

    st = OnlyButtons(active=clicked)
    monkeypatch.setitem(sys.modules, "streamlit", st)
    monkeypatch.setattr(independent_ai_odds, "provider",
                        lambda *a, **k: SimpleNamespace(available=False))
    identity = dict(race_id="202646112510", mode="nar",
                    horses=[dict(horse_no=1, name="保存馬")])
    monkeypatch.setattr(race_odds, "identity_from_result", lambda result: deepcopy(identity))
    monkeypatch.setattr(race_odds, "state_for", lambda result:
                        dict(schema_version=1, saved=[], history=[]))
    monkeypatch.setattr(race_odds, "merge", lambda hist, newer, identity: list(hist)+list(newer))
    seen = []
    monkeypatch.setattr(race_odds, "overlay", lambda view, quote, label:
                        seen.append((deepcopy(quote), label)) or deepcopy(view))
    monkeypatch.setattr(nar_official_odds, "locator", lambda *a, **kw:
                        ("金沢", "20261125", 10))
    quote = dict(
        observation_id="fresh-odds-nar-001", horse_count=1,
        expected_horses=1, source="NAR公式テスト",
        coverage={"win": {"count": 1}, "place": {"count": 1}},
        prices=[], received_at="2026-11-25T12:00:00+09:00")
    fetched=[]
    def fetch_daily():
        fetched.append(1)
        return "official_daily.zip", b"zip"
    monkeypatch.setattr(nar_official_odds, "fetch_daily", fetch_daily)
    monkeypatch.setattr(nar_official_odds, "parse_daily_zip",
                        lambda *args, **kwargs: deepcopy(quote))
    class Fixed:
        @staticmethod
        def now(tz):
            return datetime(2026, 11, 26 if clicked=="auto-past" else 25, 12, 0, tzinfo=tz)
    monkeypatch.setattr(race_odds_ui_live, "datetime", Fixed)
    result = SimpleNamespace(race_info={"race_date": "2026-11-25"})
    view = [dict(no="1", name="保存馬", score=123, mark="◎", rank=1)]
    before = deepcopy(view)

    if clicked in ("auto","auto-past"):
        shown=race_odds_ui_live.render(result, view, compact=True,live_requested=True,live_only=True)
        assert not st.buttons and shown==view==before
        assert fetched==([1] if clicked=="auto" else [])
        assert (seen[-1][0] or {}).get("observation_id") == (quote["observation_id"] if clicked=="auto" else None)
        return
    shown = race_odds_ui_live.render(result, view, compact=True)
    assert [label for label, _ in st.buttons] == ["過去オッズ取得", "当日リアルオッズ取得"]
    assert st.buttons[0][1]["disabled"]
    assert not st.buttons[1][1]["disabled"]
    assert shown == view == before
    if clicked:
        assert seen[-1][0]["observation_id"] == quote["observation_id"]
        assert any("オッズ更新結果" in msg for _,msg in st.notices)
        assert any("保存・取得オッズ" in msg for _,msg in st.notices)
        st.pressed = None
        st.buttons.clear()
        race_odds_ui_live.render(result, view, compact=True)
        assert seen[-1][0]["observation_id"] == quote["observation_id"]
        assert len(st.buttons) == 2
    else:
        assert seen[-1][0] is None


def test_nar_compact_weight_has_one_button_and_overlays_exact_horse(monkeypatch):
    st = OnlyButtons(active="当日馬体重を更新")
    monkeypatch.setitem(sys.modules, "streamlit", st)
    day = datetime.now(race_odds.JST).strftime("%Y%m%d")
    rid = day[:4] + "46" + day[4:] + "10"
    identity = dict(race_id=rid, mode="nar",
                    horses=[dict(horse_no=1, name="保存馬")])
    monkeypatch.setattr(race_odds, "identity_from_result", lambda r: identity)
    monkeypatch.setattr(nar_body_weight, "racecard_url", lambda *a:
                        "https://keiba.rakuten.co.jp/race_card/list/RACEID/202611252200000010")
    monkeypatch.setattr(nar_body_weight, "result_url", lambda *a:
                        "https://keiba.rakuten.co.jp/race_performance/list/RACEID/202611252200000010")
    monkeypatch.setattr(nar_body_weight, "_prestart", lambda *a: (None, False))
    monkeypatch.setattr(nar_body_weight, "fetch_page", lambda url: "<html>public</html>")
    row = dict(horse_no=1, name="保存馬", current_kg=423, change_kg=-4,
               paired_min_kg=420, paired_max_kg=430, band="範囲内")
    quote = dict(retrieved_at=datetime.now(race_odds.JST).isoformat(),
                 prestart_observed=False, rows=[row], source_url="https://keiba.rakuten.co.jp")
    monkeypatch.setattr(nar_body_weight, "make_observation", lambda *args, **kw: deepcopy(quote))
    monkeypatch.setattr(nar_body_weight, "add_observation", lambda book, q: {
        "races": {rid: {"observations": [q]}}})
    result = SimpleNamespace(race_mode="nar", race_info={})
    view = [dict(no="1", name="保存馬", mode="nar", mark="◎",
                 rank=1, score=100, independent_ai_sabcd={"grade": "A"})]
    before = deepcopy(view)

    shown = nar_body_weight_ui.render(result, view, compact=True)
    assert [label for label, _ in st.buttons] == ["当日馬体重を更新"]
    assert st.buttons[0][1]["disabled"] is False
    assert shown[0]["nar_body_weight_research"]["current_kg"] == 423
    assert shown[0]["nar_body_weight_research"]["paired_min_kg"] == 420
    assert (shown[0]["mark"], shown[0]["rank"], shown[0]["score"]) == (
        before[0]["mark"], before[0]["rank"], before[0]["score"])
    assert view == before
    assert any(kind == "success" for kind,_ in st.notices)
    assert any("対象開催日の記録" in msg for _,msg in st.notices)


def test_class_history_compact_button_updates_all_matching_horses(monkeypatch):
    from core import race_class_history_ui as ui
    st = OnlyButtons(active="過去走クラスを更新")
    monkeypatch.setitem(sys.modules, "streamlit", st)
    result = SimpleNamespace(race_mode="nar", race_info={"race_id":"202644120210", "race_date":"2026-12-02"})
    saved = dict(date="2026-11-20", venue="大井", distance="1200m", surface="ダ",
                 finish="1着", time_index=60, class_raw="未取得")
    view = [dict(no=str(i), name="保存馬"+str(i), mode="nar", score=100+i,
                 explorer_facts=dict(runs=[dict(saved, label="前走")], saved_class_history=[dict(saved)]))
            for i in (1,2)]
    before = deepcopy(view)
    response = SimpleNamespace(text="paper", apparent_encoding=None, raise_for_status=lambda: None)
    monkeypatch.setattr(ui.requests, "get", lambda *a, **kw: response)
    paper = dict(date="2026-11-20", venue="大井", distance=1200, surface="ダ", finish=1,
                 race_id="202644112010", race_name="黄葉特別競走(C1五)")
    monkeypatch.setattr(ui, "newspaper_class_history", lambda *a: ({"1":[paper], "2":[paper]}, []))
    shown = ui.render(result, view)
    assert [label for label,_ in st.buttons] == ["過去走クラスを更新"]
    for h in shown:
        for run in (h["explorer_facts"]["runs"][0], h["explorer_facts"]["saved_class_history"][0]):
            assert ui._past_class(run, "nar") == "C1五"
            assert run["time_index"] == 60 and run["finish"] == "1着"
    assert view == before
    assert any(kind == "success" for kind, _ in st.notices)
    st.pressed = None
    assert ui.render(result, view) == shown
    changed = deepcopy(view)
    changed[0]["name"] = "別馬"
    assert ui.render(result, changed) == changed


def test_nar_official_class_fallback_uses_exact_name_and_past_date(monkeypatch):
    from core import race_class_history_ui as ui
    from core import nar_class_history_official as official
    from datetime import date
    card = '<h2>大井競馬場 2026年12月2日（水）</h2><p>12R</p><table><tr><td>7</td><td>10</td><td><a href="/KeibaWebSP/DataRoom/S_RaceHorseInfo?k_lineageLoginCode=30083405886">ライペニング<br>牡5</a></td></tr></table>'
    assert official.horse_links(card, {"10":"ライペニング"}, date(2026,12,2),"大井",12) == {"10":"30083405886"}
    assert not official.horse_links(card, {"10":"別馬"}, date(2026,12,2),"大井",12)
    html = '<h4>ライペニング</h4><table><tr><th>年月日</th><th>競馬場</th><th>R</th><th>競走名</th><th>格組</th><th>距離</th><th>着順</th></tr>'
    html += '<tr><td>2026/12/02</td><td>大井</td><td>12</td><td>当日</td><td>B3五</td><td>1200</td><td>1</td></tr>'
    html += '<tr><td>2026/11/20</td><td>大井</td><td>10</td><td>黄葉特別</td><td>Ｃ１四五六</td><td>1200</td><td>1</td></tr></table>'
    runs = official.parse_history(html, "ライペニング", date(2026,12,2))
    assert len(runs) == 1 and runs[0]["official_class_label"] == "C1四五六"
    assert not official.parse_history(html, "別馬", date(2026,12,2))
    st = OnlyButtons(active="過去走クラスを更新")
    monkeypatch.setitem(sys.modules, "streamlit", st)
    result = SimpleNamespace(race_mode="nar", race_info={"race_id":"202644120212","race_date":"2026-12-02"})
    saved = dict(date="2026-11-20", venue="大井", distance="1200m", surface="ダ", finish="1着", time_index=60)
    view = [dict(no="10",name="ライペニング",mode="nar",score=100,explorer_facts=dict(runs=[dict(saved,label="前走")],saved_class_history=[saved]))]
    before = deepcopy(view)
    monkeypatch.setattr(ui.requests,"get",lambda *a,**kw: SimpleNamespace(text="",apparent_encoding=None,raise_for_status=lambda:None))
    monkeypatch.setattr(ui,"newspaper_class_history",lambda *a: ({},["照合済みの過去走なし"]))
    monkeypatch.setattr(official,"fetch_histories",lambda *a,**kw: ({"10":runs},[]))
    shown = ui.render(result,view)
    for run in (shown[0]["explorer_facts"]["runs"][0],shown[0]["explorer_facts"]["saved_class_history"][0]):
        assert ui._past_class(run,"nar") == "C1四五六"
        assert run["time_index"] == 60
    assert view == before and any(kind == "success" for kind, _ in st.notices)


def test_official_history_with_colspan_and_real_host():
    from core import nar_class_history_official as official
    from datetime import date
    assert official.BASE == "https://sp.keiba.go.jp"
    html = '<h4>ライペニング</h4><table><tr><th>年月日</th><th>競馬場</th><th>R</th><th>競走名</th><th>格組</th><th>距離</th><th colspan="3">天候・馬場</th><th>頭数</th><th>枠</th><th>馬番</th><th>人気</th><th>着順</th></tr>'
    html += '<tr><td>2026/11/20</td><td>大井</td><td>10</td><td>黄葉特別</td><td>Ｃ１四五六</td><td>1200</td><td>晴</td><td>稍重</td><td>ナ</td><td>13</td><td>7</td><td>10</td><td>1</td><td>1</td></tr></table>'
    runs = official.parse_history(html,"ライペニング",date(2026,12,2))
    assert len(runs) == 1 and runs[0]["finish"] == 1 and runs[0]["official_class_label"] == "C1四五六"


def test_combined_refresh_has_no_separate_class_button(monkeypatch):
    from core import race_class_history_ui as ui
    st = OnlyButtons()
    monkeypatch.setitem(sys.modules, "streamlit", st)
    result = SimpleNamespace(race_mode="nar", race_info={"race_id":"202644120211","race_date":"2026-12-02"})
    view = [dict(no="10",name="ライペニング",mode="nar",explorer_facts=dict(runs=[],saved_class_history=[]))]
    assert ui.render(result,view,update_requested=False) == view
    assert not st.buttons


def test_verified_oi_field_13_horses_fills_actual_previous_slots_without_network(monkeypatch):
    from core import race_class_history_ui as ui
    from core.nar_verified_class_history import ROWS, verified_histories
    st = OnlyButtons()
    monkeypatch.setitem(sys.modules, "streamlit", st)
    monkeypatch.setattr(ui.requests, "get", lambda *a, **kw: pytest.fail("network not allowed"))
    result = SimpleNamespace(race_mode="nar", race_info={"race_id":"202644120212","race_date":"2026-12-02"})
    view = []
    expected = {"1":"B3五","2":"B3四","3":"B3五","4":"B3五","5":"B3六","6":"B3三","7":"B3三","8":"B3五","9":"B3","10":"C1四五六","11":"B3五","12":"B3四","13":"B3五"}
    for no,name,code,rows in ROWS:
        d,v,r,cl,dist,fin = rows[0]
        saved=dict(date=d,venue=v,distance=str(dist)+"m",finish=str(fin)+"着",time_index=60,class_raw="未取得",label="前走")
        view.append(dict(no=no,name=name,mode="nar",score=100,explorer_facts=dict(runs=[saved],saved_class_history=[saved])))
    before=deepcopy(view)
    shown=ui.render(result,view,update_requested=False)
    assert len(shown)==13
    for horse in shown:
        facts=horse["explorer_facts"]
        assert len(facts["saved_class_history"])==5
        assert ui._past_class(facts["runs"][0],"nar")==expected[horse["no"]]
        assert facts["runs"][0]["time_index"]==60
    from core.race_explorer_columns import records
    projected=records(shown)
    assert all(projected[no]["class_attention"]==cl for no,cl in expected.items())
    assert view==before
    assert not verified_histories("202644120211",{"10":"ライペニング"},"2026-12-02")
    assert not verified_histories("202644120212",{"10":"別馬"},"2026-12-02")


def test_matchup_times_refresh_even_when_all_classes_already_known(monkeypatch):
    from core import race_class_history_ui as ui
    from core import race_matchup_time_refresh as times
    from core import nar_class_history_official as official
    st = OnlyButtons()
    monkeypatch.setitem(sys.modules,"streamlit",st)
    for mode, current, past, venue in (("nar","202644120211","202644111612","大井"),
                                       ("jra","202605050811","202605050611","東京")):
        date = "2026-12-02"
        result = SimpleNamespace(race_mode=mode,race_info={"race_id":current,"race_date":date})
        saved = dict(date="2026-11-16",venue=venue,distance=1200,finish=1,race_id=past,
                     class_raw="B3五" if mode=="nar" else "1勝クラス",time_index=60,label="前走")
        view = [dict(no=str(i),name="馬"+str(i),mode=mode,race_context={"race_date":date},
                     explorer_facts=dict(runs=[dict(saved,finish=i)],saved_class_history=[dict(saved,finish=i)]))
                for i in (1,2)]
        before = deepcopy(view)
        fresh = {h["no"]:h["explorer_facts"]["saved_class_history"] for h in view}
        monkeypatch.setattr(ui,"newspaper_class_history",lambda *a:(fresh,[]))
        monkeypatch.setattr(official,"fetch_histories",lambda *a,**kw:({},[]))
        host = "nar.netkeiba.com" if mode=="nar" else "race.netkeiba.com"
        url = f"https://{host}/race/result.html?race_id={past}"
        html = f'<link rel="canonical" href="{url}"><table><tr><th>着<br>順</th><th>馬名</th><th>タイム</th></tr><tr><td>1</td><td><a href="/horse/123/">馬1</a></td><td>1:13.5</td></tr><tr><td>2</td><td><a href="/horse/456/">馬2</a></td><td>1:13.9</td></tr></table>'
        calls = []
        def get(url_requested, **kwargs):
            calls.append(url_requested)
            return SimpleNamespace(text=html if url_requested==url else "", content=(html if url_requested==url else "").encode(), status_code=200, apparent_encoding=None,raise_for_status=lambda:None)
        monkeypatch.setattr(ui.requests,"get",get)
        shown = ui.render(result,view,update_requested=True)
        assert calls.count(url)==1
        assert times.coverage(shown)==(2,2)
        assert view==before
        assert all(h["explorer_facts"]["runs"][0]["time_index"]==60 for h in shown)
        assert times.coverage(ui.render(result,view,update_requested=False))==(2,2)
        assert not times.result_times(html,current)


def test_jra_sports_history_extracts_published_seconds_from_profile():
    from datetime import date
    from core.jra_past_history_refresh import profile_runs
    url="https://sports.yahoo.co.jp/keiba/directory/horse/2022106394"
    html="""<h2>クラスペディア</h2><table><thead><tr><th>日付</th><th>レース</th><th>着順</th><th>タイム<p>差</p></th></tr></thead><tbody>
    <tr><td>2026/11/29</td><td><a href="/keiba/race/index/2608050812">京阪杯</a><span class="hr-label">GIII</span><p>京都 芝1200m 18頭</p></td><td>5</td><td>1:08.5<p>(+0.3)</p></td></tr>
    </tbody></table>"""
    rows=profile_runs(html,url,"2022106394","クラスペディア",date(2026,12,2))
    assert len(rows)==1 and rows[0]["finish_time"]=="1:08.5"
    assert rows[0]["finish_margin"]=="+0.3" and rows[0]["race_id"]=="202608050812"
    assert not profile_runs(html,url,"2022106394","別馬",date(2026,12,2))
    assert not profile_runs(html,url,"2022106394","クラスペディア",date(2026,11,29))


def test_jra_single_button_sports_fallback_fills_nonshared_past_run(monkeypatch):
    from core import race_class_history_ui as ui
    from core import jra_past_history_refresh as sports
    st=OnlyButtons()
    monkeypatch.setitem(sys.modules,"streamlit",st)
    result=SimpleNamespace(race_mode="jra",race_info={"race_id":"202605050811","race_date":"2026-12-02"})
    saved=dict(date="2026-11-29",venue="京都",distance=1200,surface="芝",finish=5,
               race_id="202608050812",label="前走",time_index=60)
    view=[dict(no="1",name="クラスペディア",mode="jra",score=80,race_context={"race_date":"2026-12-02"},
               explorer_facts=dict(runs=[saved],saved_class_history=[saved]))]
    before=deepcopy(view)
    monkeypatch.setattr(ui,"newspaper_class_history",lambda *a:({},["新聞なし"]))
    monkeypatch.setattr(ui.requests,"get",lambda *a,**kw:SimpleNamespace(text="",content=b"",status_code=200,apparent_encoding=None,raise_for_status=lambda:None))
    monkeypatch.setattr(sports,"_response",lambda *a,**kw:b"card")
    monkeypatch.setattr(sports,"parse_racecard_ids",lambda *a:{1:("クラスペディア","2022106394")})
    monkeypatch.setattr(sports,"profile_runs",lambda *a:[dict(saved,finish_time="1:08.5",finish_margin="+0.3")])
    shown=ui.render(result,view,update_requested=True)
    run=shown[0]["explorer_facts"]["runs"][0]
    assert run["finish_margin"]=="+0.3" and run["finish_time"]=="1:08.5"
    assert run["time_index"]==60 and view==before
    assert not st.buttons


@pytest.mark.parametrize("past", [False, True])
def test_jra_auto_current_odds_uses_same_price_overlay_without_past_request(monkeypatch,past):
    from core import independent_ai_odds,jra_historical_odds_links,jra_sportsnavi_odds
    st=OnlyButtons()
    monkeypatch.setitem(sys.modules,"streamlit",st)
    monkeypatch.setattr(independent_ai_odds,"provider",lambda *a,**k:SimpleNamespace(available=False))
    monkeypatch.setattr(jra_historical_odds_links,"archived_odds_urls",lambda *a,**k:[])
    identity={"race_id":"202606050601","mode":"jra","horses":[{"horse_no":1,"name":"保存馬"}]}
    monkeypatch.setattr(race_odds,"identity_from_result",lambda r:deepcopy(identity))
    monkeypatch.setattr(race_odds,"state_for",lambda r:dict(schema_version=1,saved=[],history=[]))
    monkeypatch.setattr(race_odds,"merge",lambda hist,newer,identity:list(hist)+list(newer))
    seen=[]
    monkeypatch.setattr(race_odds,"overlay",lambda v,q,l:seen.append(deepcopy(q)) or deepcopy(v))
    quote=dict(observation_id="auto-current",horse_count=1,expected_horses=1,
               source="テスト中間オッズ",coverage={"win":{"count":1},"place":{"count":1}},
               prices=[],received_at="2026-12-24T12:00:00+09:00")
    fetched=[]
    def fetch(*a,**k):
        fetched.append(1);return deepcopy(quote)
    monkeypatch.setattr(jra_sportsnavi_odds,"fetch_live_once",fetch)
    class Fixed:
        @staticmethod
        def now(tz):return datetime(2026,12,24,12,0,tzinfo=tz)
    monkeypatch.setattr(race_odds_ui_live,"datetime",Fixed)
    result=SimpleNamespace(race_info={"race_date":"2026-12-23" if past else "2026-12-24"})
    view=[dict(no="1",name="保存馬",score=123,mark="◎",rank=1)]
    before=deepcopy(view)
    shown=race_odds_ui_live.render(result,view,compact=True,live_requested=True,live_only=True)
    assert not st.buttons and shown==before==view
    assert fetched==([] if past else [1])
    assert (seen[-1] or {}).get("observation_id")== (None if past else "auto-current")
