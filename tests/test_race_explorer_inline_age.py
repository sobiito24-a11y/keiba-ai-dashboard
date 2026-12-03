"""The fixed identity cell keeps sex/age beside the full horse name."""
from copy import deepcopy

from bs4 import BeautifulSoup
import pytest

from core.race_explorer_columns import columns, records
from core.race_explorer_ui import lineup_html
from tests.test_compact_index_ranks import horse


@pytest.mark.parametrize("mode", ["jra", "nar"])
@pytest.mark.parametrize("name,age,display_age", [
    ("レフレール", "牡3", "牡3"),
    ("ゴールドパートナー", "牡4", "牡4"),
    ("長い馬名を省略せず性齢と並べる比較馬", "牝3", "牝3"),
    ("性齢未取得馬", None, "―"),
])
def test_inline_age_replaces_the_column_without_changing_saved_comparison_values(mode, name, age, display_age):
    h = horse(mode=mode)
    h.update(name=name, age=age)
    before = deepcopy(h)
    original_cells = records([h])
    doc = BeautifulSoup(lineup_html([h]), "html.parser")
    row = doc.select_one("tr[data-horse]")
    identity = row.select_one("td.col-name .horse-select")
    assert identity.strong.text == name
    assert identity.select_one(".horse-age").text == display_age
    assert identity.select_one(".horse-name-age > strong + .horse-age") is not None
    assert identity["data-horse-open"] == h["no"]
    assert identity["aria-controls"] == "horse-detail-" + h["no"]
    assert not doc.select("th.col-age,td.col-age")
    assert doc.select_one("th.col-name .column-label").text == "馬名・性齢"
    assert [td["class"][0] for td in row.select("td")][:5] == [
        "col-user", "col-frame", "col-no", "col-name", "col-odds"]
    assert doc.select_one('#lineup-sort option[value="age"]') is None
    assert doc.select_one('#filter-column option[value="age"]').text == "性齢"
    assert next(spec for spec in columns([h]) if spec["key"] == "age")["table_hidden"]
    assert row.select_one(".col-ability") is not None
    assert not next(spec for spec in columns([h]) if spec["key"] == "ability").get("table_hidden")
    for key in ("distance", "course"):
        paired = row.select_one(".col-" + key + " .comparison-metric")
        assert paired is not None
        assert float(paired["data-value"]) == original_cells[h["no"]][key]
        rank_key = key + "_rank"
        assert int(paired["data-rank"]) == original_cells[h["no"]][rank_key]
    for key in ("star", "away"):
        assert row.select_one(".col-" + key) is None
        assert key in original_cells[h["no"]]
    assert records([h]) == original_cells and h == before


def test_inline_age_and_full_name_are_escaped_in_the_shared_fixed_cell():
    h = horse()
    h.update(name='<img src=x onerror="bad()">長い馬名', age='<svg onload="bad()">牡3')
    doc = BeautifulSoup(lineup_html([h]), "html.parser")
    assert not doc.select("img,[onerror],[onload]")
    assert all(svg.find_parent(class_="raw-trend") is not None for svg in doc.select("svg"))
    assert doc.select_one("td.col-name strong").text == h["name"]
    assert doc.select_one("td.col-name .horse-age").text == h["age"]


@pytest.mark.parametrize("age,klass",[("牡2","horse-age-2"),("牝6","horse-age-6"),("セ9","horse-age-9"),("牡12","horse-age-10")])
def test_age_colors_preserve_actual_age(age,klass):
    h=horse()
    h["age"]=age
    doc=BeautifulSoup(lineup_html([h]),"html.parser")
    node=doc.select_one("td.col-name .horse-age")
    assert node.text==age and klass in node["class"]


def test_transfer_only_verified_or_neutral_previous_venue():
    from core.race_display_highlights import transfer_evidence, transfer_display
    assert transfer_evidence({"transfer_status":"中央→地方 初戦"})=="中央→地方 初戦"
    assert not transfer_evidence({"transfer_status":"転入かもしれない"})
    h=dict(mode="nar",explorer_facts={"runs":[dict(label="前走",date="2026-11-20",venue="東京")]})
    assert transfer_display(h)=="前走中央"
    h["explorer_facts"]["runs"][0]["venue"]="川崎"
    assert not transfer_display(h)


def test_visual_highlights_and_memo_do_not_mutate_records():
    from core.race_display_highlights import highlight,memo_html
    h=dict(mode="nar",explorer_facts={"changes":["距離変更 1400→1200m"]})
    row=dict(ability=60,ability_rank=1,distance=70,distance_rank=3,course=60,course_rank=4,
             jockey_place_rate=36,jockey_sample_size=20,run_latest_finish="2着",weight_delta=2,
             ai_memo="純能力1位\n同場近似距離1勝／近走下降注意")
    before=deepcopy((h,row))
    assert highlight(h,row,"ability")[0]=="focus-positive"
    assert highlight(h,row,"course")[0]==""
    assert highlight(h,row,"jockey")[0]=="focus-positive"
    assert highlight(h,row,"weight_delta")[0]=="focus-caution"
    doc=BeautifulSoup(memo_html(h,row),"html.parser")
    assert doc.select_one(".memo-positive") and doc.select_one(".memo-caution") and doc.select_one(".memo-info")
    assert (h,row)==before


def test_all_three_podium_finishes_get_highlights_and_css_overrides_striping():
    from pathlib import Path
    from core.race_display_highlights import highlight
    h = dict(mode="nar")
    row = dict(run_old_finish="2着",run_middle_finish="1着",run_latest_finish="3着")
    for key in ("run_old","run_middle","run_latest","class_attention"):
        assert highlight(h,row,key)[0]=="focus-positive"
    css = (Path(__file__).resolve().parents[1]/"core/game_ui_assets/race_comparison.css").read_text()
    for kind in ("positive","caution","info"):
        assert f"tr[data-horse]:nth-child(n)>td[data-view-group].focus-{kind}" in css
    # Selection and hover must never overwrite the comparison row colors.
    for line in css.splitlines():
        if "#lineup-workspace .explorer-table" in line and ":not(#lineup-workspace .explorer-table)" not in line:
            assert not ("tr[data-horse]" in line and any(s in line for s in (".user-selected", ".selected", ":hover")) and "td" in line)
