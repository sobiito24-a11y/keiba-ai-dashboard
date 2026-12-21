from core.pedigree_reference import capture, valid, field_names

RID = "202644072112"
CARD = f"""<link rel="canonical" href="https://nar.netkeiba.com/race/newspaper.html?race_id={RID}">
<dl class="HorseList"><dt class="Waku_Horse">1</dt><dt class="HorseName"><a>テスト</a></dt>
<dt class="Horse_Info"><dl><dt class="Horse01 fc">父馬</dt>
<dt class="Horse02"><a>テスト</a></dt><dt class="Horse03">母馬</dt>
<dt class="Horse04">(Seattle Fitz)</dt></dl></dt></dl>"""


def test_newspaper_strict_identity():
    roster = {"1": "テスト"}
    data = capture(CARD, RID, "nar", roster)
    assert valid(data, RID, "nar", roster)
    assert data["horses"]["1"]["damsire"] == "Seattle Fitz"
    assert not capture(CARD, RID, "jra", roster)
    assert not capture(CARD, RID, "nar", {"1":"別馬"})
    assert not capture(CARD, RID, "nar", dict(roster, other="追加"))
    assert not capture(CARD + CARD, RID, "nar", roster)
    assert not capture(CARD, RID[:-1]+"3", "nar", roster)
    assert not capture(CARD.replace("Horse04","Other"), RID, "nar", roster)
    assert not field_names([(1,"A"),(1,"B")])


def test_sports_card():
    rid = "202609050611"
    raw = """<table><tr><td>1</td><td>2</td><td><a>テスト</a>牡2</td><td></td>
    <td></td><td>父：<a>種牡馬</a><br>母：母馬<br>(母父：English Name)</td></tr></table>"""
    names = {"2":"テスト"}
    data = capture(raw, rid, "jra", names, sports=True)
    assert data["horses"]["2"]["damsire"] == "English Name"
    assert not capture(raw, rid, "nar", names, sports=True)
    assert not capture(raw.replace("母父","母母"), rid, "jra", names, sports=True)
    assert not capture(raw, rid, "jra", {"3":"テスト"}, sports=True)


def test_pedigree_missing_and_practice():
    from contextlib import nullcontext
    from types import SimpleNamespace
    from core.pedigree_reference import display_view, comparison_panel
    st = SimpleNamespace(session_state={}, expander=lambda *a, **kw: nullcontext(),
                         caption=lambda *a: None, button=lambda *a, **kw: False,
                         file_uploader=lambda *a, **kw: None)
    result = SimpleNamespace(race_mode="nar", debug_info={})
    view = [dict(mode="nar", no="1", name="テスト")]
    assert "未取得" in comparison_panel(display_view(st, result, view, RID))
    assert "照合不可" in comparison_panel(display_view(st, result, view, ""))
    assert not comparison_panel(view)
    result._prediction_practice_context = {"practice": True}
    assert display_view(st, result, view, RID) is view
    assert not comparison_panel(display_view(st, result, view, RID))


def test_uploaded_newspaper_pedigree():
    from types import SimpleNamespace
    from core.game_ui_uploads import uploaded_frames
    from core.pedigree_reference import comparison_panel
    raw = ('<meta charset="utf-8">' + CARD).encode()
    source = SimpleNamespace(name="race.html", getvalue=lambda: raw)
    packet = {}
    state = {"dashboard_batch_uploads": [source]}
    uploaded_frames(state, RID, {"1":"別馬"}, pedigree=packet)
    assert not packet
    uploaded_frames(state, RID, {"1":"テスト"}, pedigree=packet)
    assert valid(packet, RID, "nar", {"1":"テスト"})
    markup = comparison_panel([dict(mode="nar", _nar_pedigree_display=("照合済み", ["<script>父</script>"]))])
    assert "&lt;script&gt;" in markup and "<script>" not in markup


def test_local_official_and_five_run_fallback():
    from types import SimpleNamespace
    from core.pedigree_reference import fetch_local
    rid = "202655122101"
    roster = {"1": "テスト"}
    official = """<meta charset="utf-8"><h4>2026年12月21日（月）　佐　賀　第1競走　14:45発走</h4>
    <table><tr><td class="horseNum">1</td><td><a class="horseName">テスト</a></td></tr>
    <tr><td>牡2</td></tr><tr><td>父馬</td></tr><tr><td>母馬</td></tr>
    <tr><td>（母の父）</td></tr></table><table><tr><td class="horseNum">馬番</td></tr></table>"""
    past = f"""<meta charset="utf-8"><link rel="canonical" href="https://nar.netkeiba.com/race/shutuba_past.html?race_id={rid}">
    <table><tr class="HorseList"><td class="Waku1">1</td><td class="Waku">1</td>
    <td class="Horse_Info"><dl><dt class="Horse01 fc">父馬</dt><dt class="Horse02"><a>テスト</a></dt>
    <dt class="Horse03">母馬</dt><dt class="Horse04">(母の父)</dt></dl></td></tr></table>"""

    def get(url, **kw):
        assert kw["allow_redirects"] is False
        if "keiba.go.jp" in url:
            assert "2026%2F12%2F21" in url and "k_babaCode=32" in url and "k_raceNo=1" in url
            body = official
        else:
            body = past
        return SimpleNamespace(status_code=200, content=body.encode())

    packet, error = fetch_local(rid, "佐賀", roster, get)
    assert not error and "keiba.go.jp" in packet["source"]
    assert packet["horses"]["1"]["damsire"] == "母の父"
    official = official.replace("第1競走", "第11競走")
    second, error = fetch_local(rid, "佐賀", roster, get)
    assert not error and "shutuba_past" in second["source"]
    assert second["horses"] == packet["horses"]
    assert not fetch_local(rid, "佐賀", {"1":"別馬"}, get)[0]
    assert not capture(past.replace(rid, rid[:-1]+"2"), rid, "nar", roster)
    assert not capture(past, rid, "nar", {"1":"テスト","2":"追加馬"})
    assert not capture(official, rid, "nar", roster, official_venue="佐賀")
