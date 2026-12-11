from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

from bs4 import BeautifulSoup

from core.class_margin_comparison import comparison_rows, highlight, panel_html, signed_margin, late_rank
from core.class_margin_newspaper import capture, overlay, VERSION


def horse():
    ctx=dict(race_id="202650121105",race_date="2026-12-11",venue="園田",surface="ダ",distance=1400,race_name="C2一")
    run=dict(date="2026-12-01",label="前走",race_id="202650120105",venue="園田",surface="ダ",distance=1400,
             finish="1着",race_name="C3一",finish_margin="-0.8",finish_time="1:30.4",
             past_going="良",past_late3f_rank=1,past_late3f_field=10,past_head_count=10,
             past_late3f_seconds=37.0,past_corner4=2)
    return dict(no=11,name="比較馬",mode="nar",race_context=ctx,
                explorer_facts=dict(current_condition=ctx.copy(),runs=[run]))


def test_signed_margin_and_highlight():
    assert signed_margin("(-0.8)",1)==Decimal("-0.8")
    assert signed_margin("(+0.9)",7)==Decimal("0.9")
    for raw,finish in [("ハナ",1),("3/4",2),("0.8",1),("-0.8",3),("",3)]:
        assert signed_margin(raw,finish) is None
    assert highlight(dict(cls="下位",finish=1,margin=Decimal("-0.3")))
    assert not highlight(dict(cls="下位",finish=1,margin=Decimal("-0.2")), Decimal("1.2"))
    assert highlight(dict(cls="上位",finish=7,margin=Decimal("0.9")))
    assert not highlight(dict(cls="同級",finish=5,margin=Decimal("0.91")))
    assert not highlight(dict(cls=None,finish=1,margin=Decimal("-1.0")))


def test_comparison_projection_keeps_original_and_rejects_unmatched_conditions():
    h=horse()
    current=h["explorer_facts"]["runs"][0]
    h["explorer_facts"]["runs"] += [
        dict(current,date="2026-11-20",label="2走前",race_name="C2一",finish="5着",finish_margin="0.7"),
        dict(current,date="2026-11-10",label="3走前",venue="姫路"),
        dict(current,date="2026-12-11",finish_margin="-4.0")]
    cells={"11":dict(ability_rank=6,corner=2,evidence_clock=90.4)}
    original=deepcopy((h,cells))
    rows=comparison_rows([h],cells)
    assert [r["cls"] for r in rows]==["下位","同級",None]
    assert [r["margin"] for r in rows]==[Decimal("-0.8"),Decimal("0.7"),Decimal("-0.8")]
    assert rows[0]["late"]==1 and rows[0]["actual"]==2
    doc=BeautifulSoup(panel_html([h],cells),"html.parser")
    assert doc.select_one("#class-margin-limit option[selected]").text=="0.9"
    assert [r["data-class"] for r in doc.select("[data-class-margin-row]")]==["下位","同級","unknown"]
    assert doc.select_one("[data-class-margin-value]").text=="-0.8"
    assert "評価点・選択馬は変更しません" in doc.text
    assert (h,cells)==original


def test_missing_is_not_zero_and_conflicting_rank_rejected():
    h=horse()
    run=h["explorer_facts"]["runs"][0]
    run.pop("finish_margin")
    run["past_late3f_field"]=9
    row=comparison_rows([h],{"11":{}})[0]
    assert row["margin"] is None and row["late"] is None
    assert not highlight(row)
    assert "未取得" in panel_html([h],{"11":{}})


NEWSPAPER="""<html><head><link rel="canonical" href="https://nar.netkeiba.com/race/newspaper.html?race_id=202650121105"></head>
<body><dl class="HorseList"><dt class="Waku_Horse">11</dt><dt class="HorseName"><a>比較馬</a></dt>
<dd class="Past_Wrapper"><ul><li class="Past">
<span class="Data01">12/01　園田 5R</span><span class="Data04">1</span><span class="Data05">10頭</span>
<a href="https://db.netkeiba.com/race/202650120105/">レース</a>
<span class="RaceName">C3一</span><span class="Data09">ダ1400</span>
<span class="Data11">良</span><span class="Data12">1:30.4</span>
<span class="Data21 RankData_1"><span>後</span>37.0</span><span class="Data23">(-0.8)</span>
<span class="Corner">2</span><span class="Corner">2</span>
</li></ul></dd></dl></body></html>"""


def test_newspaper_capture_and_identity_guard():
    packet=capture(NEWSPAPER,"202650121105","2026-12-11","nar")
    run=packet["horses"]["11"]["runs"][0]
    assert run["date"]=="2026-12-01" and run["venue"]=="園田"
    assert run["finish_margin"]=="-0.8"
    assert run["past_late3f_rank"]==1 and run["past_corner4"]==2
    assert run["finish_time"]=="1:30.4"
    assert capture(NEWSPAPER,"202650121106","2026-12-11","nar")=={}
    assert capture(NEWSPAPER,"202650121105","2026-12-01","nar")["horses"]["11"]["runs"]==[]
    h=horse()
    before=deepcopy(h)
    res=SimpleNamespace(debug_info={"class_margin_observations":packet})
    out=overlay([h],res,"202650121105")
    assert out[0]["class_margin_runs"][0]["finish_margin"]=="-0.8"
    assert h==before
    assert "class_margin_runs" not in overlay([dict(h,name="別馬")],res,"202650121105")[0]
    assert "class_margin_runs" not in overlay([h],res,"202650121106")[0]
