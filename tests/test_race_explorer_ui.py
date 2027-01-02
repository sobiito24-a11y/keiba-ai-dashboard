from copy import deepcopy
import json

from bs4 import BeautifulSoup
import pytest

from core.final_candidate_selection import formal_score
from core.game_race_ui import build_view, document, frame_number
from core.prediction_table_ui import prediction_table_records
from core.race_explorer_common import index_html, number_badge, value
from core.race_explorer_columns import columns, records as comparison_records
from core.course_evidence_comparison import live_projection

def live_columns(view):
    return live_projection(view, columns(view), comparison_records(view, career=True))[0]
from core.race_explorer_ui import lineup_html


def field(mode='jra', count=9):
    info = dict(race_id='202610220101', race_date='2026-10-22',
                venue='東京', surface='ダート', distance=1600)
    rows = [dict(馬番=i, 馬名=f'保存馬{i}', 枠番=(i % 8) + 1,
                 jra_top5_score=100 - i + .25, jra_top5_rank=i,
                 nar_top5_order_score=100 - i + .25,
                 nar_final_rank=i if i <= 5 else None,
                 pure_ability_top5_group=i <= 5,
                 ver3_ability_core=85 - i, market_ability_rank=i,
                 netkeiba_corner4_rank=i, netkeiba_running_style='先',
                 netkeiba_pace='M', 距離指数=80 - i, コース指数=70 - i,
                 平均指数=60 - i, 最高指数=75 - i,
                 _past_runs=[dict(label=label, race_date=day, racecourse='東京',
                                  surface='ダート', distance=1600, position=finish,
                                  value=score, turn='左')
                             for label, day, finish, score in [
                                 ('前走', '2026-10-01', 2, 60 - i),
                                 ('2走前', '2026-09-01', 3, 65 - i),
                                 ('3走前', '2026-08-01', 4, 70 - i)]])
            for i in range(1, count + 1)]
    records = prediction_table_records(rows, rows, info, mode)
    return rows, records, info, build_view(rows, records, rows, mode, info)


@pytest.mark.parametrize('mode,count', [(mode, count) for mode in ('jra','nar') for count in (12,16,18)])
def test_normal_layout_full_field_manual_checks_and_source_nonmutation(mode, count):
    rows, records, info, view = field(mode, count)
    saved = deepcopy((rows, records, info, view))
    # Deliberately scramble input order; the main table starts in horse order.
    shown = list(reversed(view))
    doc = BeautifulSoup(document(shown, info['race_id']), 'html.parser')
    assert (rows, records, info, view) == saved
    section_order = [heading.text for heading in doc.select(
        '.overview-accordion > summary .overview-title, #lineup-workspace h2')]
    assert section_order == ['全頭比較 ― 項目別実績']
    assert not doc.select('#race-pickup,#race-development,#race-ability')
    lineup = doc.select_one('#lineup-workspace')
    runners = lineup.select('tbody tr[data-horse]')
    assert [row['data-horse'] for row in runners] == [str(i) for i in range(1, count + 1)]
    checks = lineup.select('input[type="checkbox"][data-user-check]')
    assert len(checks) == count
    assert all(not check.has_attr('checked') and check.has_attr('aria-label') for check in checks)
    assert [option['value'] for option in lineup.select('#lineup-filter option')] == ['all', 'selected']
    assert lineup.select_one('#clear-user-selection').text == '選択クリア'
    evaluation_toggle = lineup.select_one('#lineup-evaluation-visible')
    assert evaluation_toggle['type'] == 'checkbox' and not evaluation_toggle.has_attr('checked')
    for key in ('ability', 'evidence_ai_points', 'evidence_formal_rank', 'evidence_base_mix'):
        assert lineup.select_one(f'#lineup-sort option[value="{key}"]')
        assert lineup.select_one(f'th[data-column="{key}"]')
        assert all(row.select_one(f'td.col-{key}') for row in runners)
    assert '--evaluation-width:' in lineup.select_one('.explorer-table')['style']
    assert '--evaluation-mobile-width:' in lineup.select_one('.explorer-table')['style']
    assert not lineup.select_one('#lineup-sort option').has_attr('disabled')
    assert [option['value'] for option in lineup.select('#lineup-sort option')] == [
        'no', 'ability', 'ability_rank', 'evidence_formal_rank', 'evidence_ai_points', 'evidence_base_mix', 'corner', 'evidence_late_count', 'evidence_clock', 'running_front_count', 'jockey_place_rate', 'odds', 'compact_win', 'compact_top3', 'compact_recent_star_max', 'compact_recent_all_max', 'distance', 'course', 'star', 'average', 'rest_days']
    assert lineup.select_one('.explorer-table-scroll')['tabindex'] == '0'
    for row in runners:
        assert len(row.select('.col-user,.col-number,.col-name')) == 3
        assert row.select_one('.col-name button[data-horse-open]')['data-horse-open'] == row['data-horse']
    headers = [header.select_one('.column-label').text for header in lineup.select('.explorer-table th')]
    assert headers[headers.index('3走前'):headers.index('3走前')+5] == ['3走前', '2走前', '前走', '3走平均', '★最高指数']
    assert ('調教' in headers) == (mode == 'jra')
    if mode == 'jra':
        assert headers.index('調教') == headers.index('脚質・位置') + 1
    assert '同場同距離指数' in headers
    assert 'オッズ単複' in headers and '脚質・位置' in headers
    assert headers[-2:] == ['クラス', '前走クラス']
    assert '独立AI馬券内参考値' in headers and '正式評価順位' in headers
    assert not {'SABCD', '新統合AI点（試験）', '独立AI点（研究）'}.intersection(headers)
    assert doc.select_one('#course-research-best')
    assert '4角想定' not in headers and '序盤傾向' not in headers
    specs=live_columns(view)
    keys=[spec['key'] for spec in specs]
    table_keys=[spec['key'] for spec in specs if not spec.get('table_hidden') and spec['key'] not in ('record_venue','record_distance')]
    assert [header['data-column'] for header in lineup.select('.explorer-table th')]==table_keys
    assert not lineup.select('th.col-popularity, td.col-popularity')
    assert lineup.select('th.col-odds, td.col-odds')
    assert lineup.select_one('#lineup-sort option[value="evidence_late_count"]').text == '末脚（上がり3位内）'
    assert [button['data-column-sort'] for button in lineup.select('[data-column-sort]')]==table_keys
    assert [button['data-column-filter'] for button in lineup.select('[data-column-filter]')]==table_keys
    assert [option['value'] for option in lineup.select('#filter-column option')]==keys+['compact_recent_star_max','compact_recent_all_max','compact_win','compact_top3']
    assert {option['value'] for option in lineup.select('#lineup-sort option')}=={'no','ability','ability_rank','evidence_formal_rank','evidence_ai_points','evidence_base_mix','corner','evidence_late_count','evidence_clock','running_front_count','jockey_place_rate','odds','compact_win','compact_top3','compact_recent_star_max','compact_recent_all_max','distance','course','star','average','rest_days'}
    assert 'rank' not in table_keys
    assert 'rank' in keys
    assert not {'ability_rank','distance_rank','course_rank'}.intersection(table_keys)
    assert '純能力' in headers
    assert headers.index('純能力') + 1 == headers.index('独立AI馬券内参考値')
    assert lineup.select_one('#lineup-sort option[selected]')['value'] == 'no'
    assert lineup.select_one('#lineup-direction option[selected]')['value'] == 'asc'
    assert not lineup.select_one('#lineup-grade-visible')
    assert not lineup.select_one('#lineup-independent-visible')
    assert not lineup.select_one('#lineup-trial-visible')
    assert not lineup.select('.col-rank')
    assert 'rank' in keys
    assert 'age' not in table_keys and 'age' in keys
    assert {'ability_rank','distance_rank','course_rank'}.issubset(keys)
    assert not {'score','reference_score'}.intersection(keys)
    assert all(len(row.select('td'))==len(headers) for row in runners)
    assert lineup.select_one('#filter-min')['type']=='number'
    assert lineup.select_one('#filter-max')['type']=='number'
    assert lineup.select_one('#filter-text')['type']=='search'
    assert lineup.select_one('#clear-column-filters') and lineup.select_one('#active-column-filters')
    assert not lineup.select_one('#lineup-filters').has_attr('open')


@pytest.mark.parametrize('mode', ['jra', 'nar'])
def test_normal_workspace_hides_final_scores_and_shows_ten_independent_analyses(mode):
    _, _, info, view = field(mode)
    # Retaining saved B data must never make it the normal displayed model.
    for horse in view:
        horse['active_model'] = 'A'
        horse['model_b'] = {'score': 9999, 'rank': 1, 'version': 'saved-research'}
        horse['mark'] = '◎'
        horse['explorer_facts'].update(plus=['○ 保存済みの距離実績'], caution=['△ 保存済みの状態材料'])
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info['race_id']), 'html.parser')
    payload = json.loads(doc.select_one('#race-data').string)
    assert payload['active_model'] == 'A'
    assert payload['experience'] == 'race-comparison'
    assert [horse['sort']['score'] for horse in payload['horses']] == [formal_score(horse) for horse in view]
    assert payload['columns'][:-4]==live_columns(view)
    assert [x['key'] for x in payload['columns'][-4:]]==['compact_recent_star_max','compact_recent_all_max','compact_win','compact_top3']
    assert all(horse['values']['user'] is False for horse in payload['horses'])
    assert [horse['values']['score'] for horse in payload['horses']]==[formal_score(horse) for horse in view]
    table_rows = doc.select('#lineup-workspace tr[data-horse]')
    assert not doc.select('.col-score,.col-reference_score')
    assert not doc.select('#lineup-workspace .col-rank')
    assert '旧正式順位（比較用）' in doc.get_text()
    assert not doc.select('#lineup-sort option[value="score"],#filter-column option[value="reference_score"]')
    assert all('最終評価' not in row.get_text() for row in table_rows)
    analyses = doc.select_one('details#detail-analysis')
    assert not analyses.has_attr('open')
    assert len(analyses.select('[role="tab"]')) == 10
    assert [tab['data-tab'] for tab in analyses.select('[role="tab"]')] == [
        'corner', 'ability', 'course', 'distance', 'training',
        'star', 'away', 'average', 'materials', 'changes']
    assert len(payload['tabs']) == 10
    assert '最終候補' not in analyses.get_text() and '新AI総合' not in analyses.get_text()
    assert all(detail.find_parent(id='detail-analysis') is not None for detail in doc.select('.metric-comparison'))
    for section in (doc.select_one('#lineup-workspace'),):
        assert not section.select('.mark,.focus-badge,.medal-card,.candidate-group')
        for rank in section.select('.metric-rank'):
            rank.extract()  # Index ranks are distinct from hidden formal marks.
        assert not any(mark in section.select_one('.explorer-table').text for mark in ('◎', '○', '▲', '✔', '△'))
    # Material stays out of the main table and is available in the selected detail.
    assert '保存済みの距離実績' not in doc.select_one('#lineup-workspace').text
    assert any('保存済みの距離実績' in card for card in payload['cards'])
    assert not doc.select('input[name="research-model"], [data-model-switch]')
    assert view == before


def test_names_in_html_and_embedded_detail_json_remain_escaped():
    _, _, _, view = field(count=1)
    name = '</script><img src=x onerror="bad()">'
    view[0]['name'] = name
    view[0]['explorer_facts']['stable_comment_raw'] = '<script>bad()</script>\nコメント全文'
    doc = BeautifulSoup(document(view, 'race</script>key'), 'html.parser')
    assert not doc.select('img,[onerror],[onclick]')
    assert len(doc.select('script')) == 2
    payload = json.loads(doc.select_one('#race-data').string)
    assert payload['names'] == ['1 ' + name]
    detail = BeautifulSoup(payload['cards'][0], 'html.parser')
    assert not detail.select('script,img')
    assert name in detail.text
    assert detail.select_one('.detail-comment-original').text == '<script>bad()</script>\nコメント全文'
    assert 'horse-detail-1' == doc.select_one('#lineup-workspace [data-horse-open]')['aria-controls']


@pytest.mark.parametrize('raw', [float('inf'), -float('inf'), 'INF', '-Infinity', 'NaN'])
def test_common_values_never_display_nonfinite_indices(raw):
    assert value(raw) == '未取得'
    assert '未取得' in index_html({'value': raw, 'rank': 1})
    assert '位' not in index_html({'value': 50, 'rank': 1.5})
    assert '未取得' in index_html('invalid saved metric')


@pytest.mark.parametrize('aliases,expected', [
    ({'枠番': 3}, 3), ({'枠番': 3, 'frame_no': 3}, 3),
    ({'枠番': 3, 'frame_no': 4}, None),
    ({'枠番': 3, 'frame_no': 9}, None),
    ({'枠番': 3, 'frame_no': True}, None),
    ({'frame_no': 0}, None), ({'frame_no': 2.5}, None),
    ({'馬番': 8}, None), ({'枠番': None}, None),
])
def test_frame_aliases_are_explicit_consistent_and_in_range(aliases, expected):
    assert frame_number(aliases) == expected
    badge = BeautifulSoup(number_badge({'no': '18', 'frame': frame_number(aliases)}), 'html.parser').span
    assert badge.has_attr('style') == (expected is not None)


def test_verified_uploaded_frame_only_fills_missing_metadata_and_never_conflict():
    row = dict(馬番=1, 馬名='保存馬1')
    records = prediction_table_records([row], [row], {}, 'jra')
    frames = {'1': dict(frame=8, name='保存馬1')}
    assert build_view([row], records, [row], 'jra', frames=frames)[0]['frame'] == 8
    assert build_view([row], records, [row], 'jra', frames={'1': dict(frame=8, name='別馬')})[0]['frame'] is None
    for aliases in ({'枠番': 3, 'frame_no': 4}, {'枠番': 3, 'frame_no': 9}):
        conflicting = dict(row, **aliases)
        before = deepcopy((conflicting, frames))
        shown = build_view([conflicting], records, [conflicting], 'jra', frames=frames)
        assert shown[0]['frame'] is None
        assert (conflicting, frames) == before
    original, displayed = dict(row, 枠番=3), dict(row, 枠番=4)
    assert build_view([displayed], records, [original], 'jra', frames=frames)[0]['frame'] is None


def test_empty_main_table_has_controls_and_safe_header():
    doc = BeautifulSoup(lineup_html([]), 'html.parser')
    assert not doc.select('tr[data-horse], input[data-user-check]')
    assert doc.select_one('#lineup-filter')
    assert '全0頭' in doc.text


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_research_sabcd_does_not_change_real_view_formal_marks_and_scores(mode):
    from core.race_explorer_columns import records as projected_records
    rows, original, info, view = field(mode, 12)
    assert len(view)==12
    assigned=[h.get("research_sabcd",{}) for h in view]
    assert all("version" in tier for tier in assigned)
    assert all(t.get("grade")==t.get("raw_grade") and not t.get("demoted")
               for t in assigned if t.get("grade") is not None)
    assert all(t.get("score") is None or 0 <= t["score"] <= 1
               for t in assigned)
    assert all(t.get("retro") for t in assigned)  # 2026-10-22 was in fit period
    cells=projected_records(view)
    headers=[s["key"] for s in columns(view) if not s.get("table_hidden") and s["key"] not in ("record_venue","record_distance")]
    assert "ability" in headers
    assert headers[headers.index("name")+1] == "odds"
    assert headers.index("research_sabcd") + 1 == headers.index("ability")
    assert ("training" in headers) == (mode == "jra")
    if mode == "jra":
        assert headers.index("training") == headers.index("style") + 1
    assert headers[-5:] == ["ai_memo", "independent_ai_points", "unified_trial_points", "condition_attention", "class_attention"]
    assert headers[headers.index("research_sabcd"):headers.index("research_sabcd")+3] == ["research_sabcd","ability","record_venue_distance"]
    assert "research_sabcd_weight_class" not in headers
    assert "research_sabcd_old" not in headers
    assert "research_sabcd_sort" not in headers
    assert "research_sabcd_reason" not in headers
    for horse in view:
        item=cells[str(horse["no"])]
        assert item["research_sabcd"] in ("S", "A", "B", "C", "D", None)
        assert item["research_sabcd_weight_class"] in ("S", "A", "B", "C", "D", None)
        assert item["research_sabcd"] is None  # legacy grades are detail-only
        assert item["unified_sabcd_rank"] == horse["unified_sabcd"].get("rank")
        assert item["research_sabcd_old"] == horse["research_sabcd"].get("grade")
        if item["research_sabcd"]:
            assert "購入推奨" in item["research_sabcd_reason"]
    snapshot=deepcopy((rows,original))
    html=BeautifulSoup(document(view, info["race_id"]), "html.parser")
    # The research letter is display-only and not part of the official
    # prediction table or stored records.
    assert not html.select("#lineup-workspace .col-research_sabcd")
    assert html.select("#lineup-workspace td.col-evidence_ai_points")
    assert not html.select("#lineup-workspace td.col-research_sabcd_weight_class")
    assert html.select_one(".detail-basic") or html.select_one("#detail-analysis")
    assert (rows,original)==snapshot


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_research_grade_tints_only_its_cell_in_normal_and_postrace_tables(mode):
    from core.postrace_review_ui import review_html
    rows, saved, info, view = field(mode, 12)
    original = deepcopy((rows, saved))
    tiers = ("S", "A", "B", "C", "D", None)
    for i, (horse, tier) in enumerate(zip(view, tiers), 1):
        # Test the *visual layer*, not the model allocation or official marks.
        horse["unified_sabcd"] = {
            "grade": tier, "reason": "統合研究表示のみ", "retro": False,
            "strength": .45, "rank": i,
        }
        if tier:
            horse["independent_ai_sabcd"] = dict(grade=tier, rank=i, score={"S":.72,"A":.54,"B":.35,"C":.21,"D":.11}[tier],
                version="independent-ai-sabcd-shadow-20261120-v1", source_model_id="independent_ai_v3_20261012_beta1")
            horse["sabcd_fixed_candidate"] = dict(version="sabcd-fixed-candidate-20261203-v1",
                status="display_v1_uncalibrated", grade=tier,
                classification_value={"S":.80,"A":.54,"B":.35,"C":.21,"D":.09}[tier])
    normal = BeautifulSoup(lineup_html(view), "html.parser")
    review = BeautifulSoup(
        review_html(view, {"race_id": info["race_id"], "runners": [],
                           "payouts": [], "source": "検証用"}), "html.parser"
    )
    assert not normal.select(".col-research_sabcd, .research-tier-S, .research-tier-A, .research-tier-B, .research-tier-C, .research-tier-D")
    assert len(normal.select("td.col-evidence_ai_points")) == len(view)
    for document, parent in ((review, "#postrace-review"),):
        trs = document.select(parent + " .explorer-table tbody tr")
        trs = [tr for tr in trs if tr.select_one("td.col-research_sabcd")]
        for index, tier in enumerate(tiers):
            cell = trs[index].select_one("td.col-research_sabcd")
            assert cell is not None
            assert not any("research-tier-" in cls for cls in trs[index].get("class", []))
            if tier:
                if parent == "#postrace-review":
                    assert "research-tier-" + tier in cell.get("class", [])
                else:
                    assert not any(cls.startswith("research-tier-") for cls in cell.get("class", []))
                assert cell.select_one(".research-sabcd-" + tier).text == tier
                assert cell.select_one(".research-sabcd-label") is None
                # Do not mistake a single positive factor for a grade-level
                # explanation: D can have jockey fitness but remains D.
                assert "騎手適性" not in cell.text and "中位×4角前" not in cell.text
            else:
                assert not any("research-tier-" in cls for cls in cell.get("class", []))
                assert "未取得" in cell.text
            assert all(
                not any(cls.startswith("research-tier-") for cls in other.get("class", []))
                for other in trs[index].select("td:not(.col-research_sabcd)")
            )
    assert (rows, saved) == original


def test_research_grade_palette_covers_both_tables_without_changing_marks():
    from core.game_race_ui import ASSETS
    css = (ASSETS / "race_comparison.css").read_text(encoding="utf-8")
    for tier in "SABCD":
        normal = ".race-explorer .explorer-table tbody tr td.col-research_sabcd.research-tier-" + tier
        review = "#postrace-review .postrace-review-scroll .explorer-table tbody tr td.col-research_sabcd.research-tier-" + tier
        assert normal in css
        assert review in css
        assert ".research-sabcd-" + tier in css
    assert "background:#e6f4ec!important" in css  # S: subtle green
    assert "background:#e8f2fc!important" in css  # A: subtle blue
    assert "background:#fff3dd!important" in css  # B: subtle amber
    assert "background:#f0f3f6!important" in css  # C: grey
    assert "background:#f9eaea!important" in css  # D: light coral


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_retrospective_grade_label_is_explicit_and_explained(mode):
    rows, saved, info, view = field(mode, 9)
    for horse in view:
        horse["research_sabcd_weight_class"] = {
            "grade": "A", "reason": "斤量・クラスで評価。過去開催で再計算",
            "score": .55, "retro": True,
        }
        horse["unified_sabcd"] = {
            "grade": "A", "reason": "統合研究。過去開催で再計算",
            "strength": .55, "retro": True,
        }
    html = BeautifulSoup(lineup_html(view), "html.parser")
    # Provenance belongs in a single lineup note and in the grade tooltip,
    # never as repeated bait-like text beneath every S/A/B/C/D badge.
    assert not html.select("#lineup-workspace .col-research_sabcd")
    cell = html.select_one("#lineup-workspace td.col-evidence_ai_points")
    assert "未取得" in cell.text
    assert "後日算出が含まれます" in html.get_text()
    assert "当時の発走前予想ではありません" in html.get_text()


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_paper_running_style_four_boxes_and_saved_positions(mode):
    _, _, info, view = field(mode, count=3)
    for horse, style, start, corner in zip(
            view, ("逃げ", "差し", "—"), (2, 8, None), (4, 10, None)):
        horse["style"] = style
        horse["start_rank"] = start
        horse["corner"] = corner
        if isinstance(horse.get("final_metrics"), dict):
            horse["final_metrics"]["style"] = style
            horse["final_metrics"]["corner"] = corner
        facts = horse.get("explorer_facts") or {}
        if isinstance(facts.get("metrics"), dict):
            facts["metrics"]["style"] = style
            facts["metrics"]["corner"] = corner
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    heads = [cell.get("data-column") for cell in doc.select("#lineup-workspace th")]
    assert "ability" in heads
    assert "research_sabcd" not in heads
    assert heads.index("ability") + 1 == heads.index("evidence_ai_points")
    assert "star" in heads and "away" not in heads
    assert "place_odds" not in heads and "corner" not in heads
    for no, idx, position in ((1, 0, "序盤2 / 4角4"),
                              (2, 2, "序盤8 / 4角10"),
                              (3, None, "序盤— / 4角—")):
        row = doc.select_one(f'#lineup-workspace tr[data-horse="{no}"]')
        assert row is not None
        squares = row.select(".col-style .running-style-square")
        assert len(squares) == 4
        active = [i for i, span in enumerate(squares)
                  if "running-style-square-active" in span.get("class", [])]
        assert active == ([] if idx is None else [idx])
        assert position in row.select_one(".col-style .running-style-position").text
    assert view == before


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_one_compact_odds_column_retains_exact_win_and_place_values(mode):
    _, _, info, view = field(mode, count=2)
    for horse in view:
        horse["sort_values"]["place_odds_low"] = 1.2
        horse["sort_values"]["place_odds_high"] = 2.3
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info["race_id"]),"html.parser")
    headers=doc.select("#lineup-workspace th[data-column]")
    assert len([x for x in headers if x["data-column"]=="odds"])==1
    assert not doc.select("#lineup-workspace th.col-place_odds")
    first=doc.select_one('#lineup-workspace tr[data-horse="1"] .col-odds')
    assert first.select_one(".odds-both-cell .metric-number")
    assert "複 1.2〜2.3倍" in first.get_text(" ",strip=True)
    assert view==before


def test_formal_rank_never_inferred_from_sabcd_or_ability():
    from core.race_explorer_ui import _cell
    h = {"no": 8, "name": "保存馬8", "mode": "nar"}
    assert "判定不可" in _cell(h, {"rank": None, "research_sabcd": "S", "ability_rank": 1}, "rank")
    assert "formal-top5-rank" not in _cell(h, {"rank": None, "research_sabcd": "S", "ability_rank": 1}, "rank")
    assert "formal-top5-rank" in _cell(h, {"rank": 5, "research_sabcd": "D", "ability_rank": 12}, "rank")
    assert "formal-top5-rank" not in _cell(h, {"rank": 6, "research_sabcd": "S", "ability_rank": 1}, "rank")


def test_nar_bodyweight_is_two_lines_right_next_to_odds_after_update():
    _, _, info, view = field("nar", 3)
    source = deepcopy(view)
    update = view[0]["nar_body_weight_research"] = {
        "horse_no": 1, "name": "保存馬1", "current_kg": 423,
        "change_kg": -4, "paired_min_kg": 420, "paired_max_kg": 430,
        "band": "範囲内", "prestart_observed": True,
        "retrieved_at": "2026-11-25T11:05:00+09:00",
    }
    view[1]["nar_body_weight_research"] = {
        "horse_no": 2, "name": "保存馬2", "current_kg": 454,
        "change_kg": +10, "paired_min_kg": 447, "paired_max_kg": 449,
        "band": "範囲外", "prestart_observed": False,
        "retrieved_at": "2026-11-25T11:05:00+09:00",
    }
    frozen = deepcopy(view)
    html = lineup_html(view)
    parsed = BeautifulSoup(html, "html.parser")
    names = [x.text for x in parsed.select('th .column-label')]
    assert '人気' not in names
    assert names[names.index('オッズ単複') + 1] == '馬体重'
    weights = parsed.select('td.col-nar_body_weight')
    assert len(weights) == 3
    assert weights[0].select_one("strong").text == "423(-4)"
    assert weights[0].select_one("small").text == "連対時 420〜430"
    assert weights[1].select_one("strong").text == "454(+10)"
    assert weights[1].select_one("small").text == "連対時 447〜449"
    assert "発走前未確認" in weights[1]["title"]
    assert weights[2].select_one("strong").text == "未取得"
    assert weights[2].select_one("small").text == "連対時 未取得"
    specs = columns(view)
    column = next(x for x in specs if x['key'] == 'nar_body_weight')
    assert column['type'] == 'number'
    assert not column.get('table_hidden')
    assert frozen == view
    assert source[0].get("nar_body_weight_research") is None
    # The new weight column must not alter the original prediction.
    for a, b in zip(source, view):
        assert (a["mark"], a["rank"], a["score"], a["ability"]) == (
            b["mark"], b["rank"], b["score"], b["ability"])


def test_jra_does_not_gain_nar_bodyweight_column():
    _, _, info, view = field("jra", 3)
    for horse in view:
        horse["nar_body_weight_research"] = {
            "current_kg": 423, "change_kg": -4, "paired_min_kg": 420,
            "paired_max_kg": 430,
        }
    assert all(s['key'] != 'nar_body_weight' for s in columns(view))
    html = BeautifulSoup(lineup_html(view), "html.parser")
    assert not html.select('td.col-nar_body_weight')
    assert len(html.select("th.col-jra_body_weight")) == 1
    assert all(td.select_one("strong").text == "未取得" for td in html.select("td.col-jra_body_weight"))



@pytest.mark.parametrize("mode, raw_class, expected_class", [
    ("jra", "2勝クラス", "2勝"),
    ("nar", "C2九組", "C2九組"),
])
def test_three_historical_cells_show_finish_and_class_next_to_index(mode, raw_class, expected_class):
    _, _, _, view = field(mode, count=2)
    for horse in view:
        for run in horse["explorer_facts"]["runs"]:
            run.update(finish="3着", class_raw=raw_class,
                       venue="京都" if mode == "jra" else "浦和",
                       surface="芝" if mode == "jra" else "ダ")
    before = deepcopy(view)
    doc = BeautifulSoup(lineup_html(view), "html.parser")
    for row in doc.select("tbody tr[data-horse]"):
        for key in ("run_old", "run_middle", "run_latest"):
            td = row.select_one(".col-" + key)
            assert td is not None
            line = td.select_one(".run-finish-class")
            assert line is not None
            assert "着順 3着" in line.text
            assert "クラス " + expected_class in line.text
            assert td.select_one(".metric-number") is not None
            assert td.select_one(".run-condition") is not None
    assert view == before


def test_missing_finish_or_class_is_visible_without_invention():
    _, _, _, view = field("jra", count=1)
    for run in view[0]["explorer_facts"]["runs"]:
        run.update(finish="未取得", class_raw="レースの固有名", venue="東京", surface="芝")
    html = BeautifulSoup(lineup_html(view), "html.parser")
    for td in html.select("td.col-run_old,td.col-run_middle,td.col-run_latest"):
        line = td.select_one(".run-finish-class")
        assert line is None
        assert "着順 未取得" not in td.text
        assert "クラス 未取得" not in td.text


def test_saved_dated_same_course_index_restores_star_without_changing_prediction():
    from copy import deepcopy
    from core.race_condition_index_display import restore_display_indices, display_facts
    from core.race_explorer_columns import records
    horse = dict(no="2", mode="jra", name="test", star=dict(value=None, rank=None),
                 away=dict(value=None, rank=None), research_sabcd="B",
                 race_context=dict(race_date="2026-11-29", racecourse="東京", surface="ダ",
                                   distance="1600m", direction="左"),
                 explorer_facts=dict(metrics=dict(maximum=None), runs=[
                     dict(label="3走前", date="2026-04-25", venue="東京", surface="ダート", distance="1600m", turn="左", time_index=89),
                     dict(label="2走前", date="2026-10-11", venue="東京", surface="ダ", distance="1600m", turn="左", time_index=88),
                     dict(label="前走", date="2026-11-01", venue="東京", surface="ダ", distance="1600m", turn="左", time_index=103),
                 ]))
    other = deepcopy(horse)
    other["no"] = "3"
    other["explorer_facts"]["runs"][2].update(venue="中山", turn="右", time_index=110)
    original = deepcopy([horse, other])
    view = restore_display_indices([horse, other])
    cells = records(view)
    assert cells["2"]["maximum"] == cells["2"]["star"] == 103
    assert cells["2"]["star_rank"] == 1
    assert cells["2"]["run_latest_is_maximum"] is True
    assert cells["2"]["run_old_is_maximum"] is False
    assert cells["3"]["maximum"] == 89
    assert cells["3"]["away"] == 110
    assert cells["3"]["star_rank"] == 2
    assert display_facts(view[0])["runs"][2]["is_maximum"] is True
    assert [horse, other] == original
    assert view[0]["research_sabcd"] == "B"


def test_condition_index_display_does_not_invent_missing_surface_or_current_date():
    from copy import deepcopy
    from core.race_condition_index_display import restore_display_indices
    horse = dict(no="1", star=dict(value=None), away=dict(value=None),
                 race_context=dict(race_date="2026-11-29", racecourse="東京", surface="芝", distance=1600),
                 explorer_facts=dict(metrics=dict(maximum=None), runs=[
                     dict(label="前走", date="2026-11-01", venue="東京", surface="ダ", distance=1600, time_index=100),
                     dict(label="2走前", date="2026-11-29", venue="東京", surface="芝", distance=1600, time_index=99),
                     dict(label="3走前", date="2026-10-01", venue="東京", surface="未取得", distance=1600, time_index=98)]))
    result = restore_display_indices([horse])[0]["condition_index_display"]
    assert result["maximum"] is None
    assert result["star"]["value"] is None
    assert result["away"]["value"] is None
    saved = deepcopy(horse)
    saved["explorer_facts"]["metrics"]["maximum"] = 80
    assert restore_display_indices([saved])[0]["condition_index_display"]["maximum"] == 80


def test_final_display_recovers_star_from_saved_current_condition_aliases():
    from core.race_condition_index_display import restore_display_indices
    from core.race_explorer_columns import records
    horse = dict(no="2", mode="jra", name="test",
                 race_context=dict(race_date="2026-11-29", distance_label="ダ1600m"),
                 explorer_facts=dict(current_condition=dict(venue="東京競馬場", distance=1600, surface="ダ"),
                     metrics=dict(maximum=None), runs=[
                         dict(label="前走", date="2026-11-01", venue="東京", surface="ダ", distance="1600m", time_index=103)]))
    view = restore_display_indices([horse])
    row = records(view)["2"]
    assert row["maximum"] == row["star"] == 103
    assert row["run_latest_is_maximum"] is True
    assert view[0]["condition_index_display"]["status"] == "復元済み"
    assert horse["explorer_facts"]["metrics"]["maximum"] is None


def test_final_display_identifies_missing_current_metadata_without_guessing():
    from core.race_condition_index_display import restore_display_indices
    horse = dict(no="1", race_context=dict(race_date="2026-11-29", distance=1600),
                 explorer_facts=dict(metrics=dict(maximum=None), runs=[
                     dict(label="前走", date="2026-11-01", venue="東京", surface="ダ", distance=1600, time_index=103)]))
    overlay = restore_display_indices([horse])[0]["condition_index_display"]
    assert overlay["maximum"] is None
    assert "開催場" in overlay["status"]
    assert "芝ダート" in overlay["status"]


def test_wind_straight_label_is_not_course_rotation():
    from core.jra_notebook_logic import parse_course_text as jra
    from core.nar_notebook_logic import parse_course_text as nar
    for parse in (jra, nar):
        assert parse("14:50発走 / ダ1600m 左 / 予報 良 / 直線：弱横風")["direction"] == "左"
        assert parse("芝1800m 右 外 / 直線：左からの風")["direction"] == "右"
        assert parse("芝1000m 直線 / 直線：弱横風")["direction"] == "直"
        assert parse("障3000m 芝 ダート / 予報 良 / 直線：無風")["direction"] == ""


def test_actual_archive_wind_regression_restores_latest_star():
    from copy import deepcopy
    from core.race_condition_index_display import restore_display_indices
    from core.race_explorer_columns import records
    from core.race_explorer_ui import lineup_html
    from bs4 import BeautifulSoup
    horse = dict(no="2", name="サマーマッドネス", mode="jra",
                 race_context=dict(race_date="2026-11-30", racecourse="東京",
                    surface="ダ", distance=1600, direction="直", distance_label="ダ1600m",
                    raw="14:50発走 / ダ1600m 左 / 予報 良 / 直線：弱横風"),
                 explorer_facts=dict(metrics=dict(maximum=None), runs=[
                    dict(label="3走前", date="2026-04-25", venue="東京", surface="ダ", distance="1600m", turn="左", time_index=89),
                    dict(label="2走前", date="2026-10-11", venue="東京", surface="ダ", distance="1600m", turn="左", time_index=88),
                    dict(label="前走", date="2026-11-01", venue="東京", surface="ダ", distance="1600m", turn="左", time_index=103)]))
    before = deepcopy(horse)
    view = restore_display_indices([horse])
    assert view[0]["race_context"]["direction"] == "左"
    row = records(view)["2"]
    assert row["maximum"] == row["star"] == 103
    assert row["run_latest_is_maximum"]
    html = BeautifulSoup(lineup_html(view), "html.parser")
    assert "103" in html.select_one(".col-maximum[data-label]").text
    assert "★" in html.select_one(".col-run_latest[data-label]").text
    assert horse == before


def test_verified_new_grade_only_and_clickable():
    _, _, info, view = field("jra", 3)
    for i, horse in enumerate(view, 1):
        score = (.486, .423, .312)[i-1]
        horse["unified_sabcd"] = dict(grade="B", rank=i, retro=False)
        horse["independent_ai_sabcd"] = dict(grade="B", rank=i, score=score,
            source_model_id="independent_ai_v3_20261012_beta1",
            version="independent-ai-sabcd-shadow-20261120-v1")
        horse["sabcd_fixed_candidate"] = dict(version="sabcd-fixed-candidate-20261203-v1",
            status="display_v1_uncalibrated", grade="B", classification_value=.35)
    before = deepcopy(view)
    doc = BeautifulSoup(lineup_html(view), "html.parser")
    assert [x.text for x in doc.select(".independent-ai-points")] == ["48.6", "42.3", "31.2"]
    assert [x.text for x in doc.select(".independent-ai-position")] == ["(1位)", "(2位)", "(3位)"]
    assert not doc.select(".col-research_sabcd, .independent-ai-grade-row")
    assert not doc.select_one('#lineup-sort option[value="research_sabcd"]')
    assert len(doc.select("td.col-name button[data-horse-open]")) == 3
    assert view == before


def test_phone_header_uses_native_sticky_without_host_scroll_translation():
    from pathlib import Path
    assets = Path(__file__).resolve().parents[1] / "core" / "game_ui_assets"
    js = (assets / "race_comparison.js").read_text(encoding="utf-8")
    css = (assets / "race_comparison.css").read_text(encoding="utf-8")
    phone = js.split("if (window.matchMedia('(max-width:700px)').matches) {", 1)[1].split("let inset = 0;", 1)[0]
    assert "setProperty('--lineup-header-top', '0px')" in phone
    assert "hostWindow.innerHeight" in phone and "return;" in phone
    assert "getBoundingClientRect" not in phone and "visualViewport" not in phone
    assert "addEventListener('scroll', scheduleHostScroll" in js
    assert "if (!window.matchMedia('(max-width:700px)').matches) scheduleHeader();" in js
    assert ".explorer-table thead th{top:0!important}" in css
    assert "86svh" in css

@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_comparison_group_tabs_have_common_evidence_and_keep_optional_ai_fields(mode):
    _, _, info, view = field(mode, 4)
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    from core.race_explorer_ui import COMPARISON_UI_RELEASE
    assert not lineup.select(".runner-strengths")
    assert COMPARISON_UI_RELEASE in lineup.select_one(".comparison-release").text
    radios = lineup.select('input[name="lineup-view"]')
    assert [r["value"] for r in radios if not r["value"].startswith("compact-")] == ["all", "summary", "power", "fit", "course", "distance"] + (["training"] if mode == "jra" else []) + ["recent", "position", "matchup"]
    assert [r["value"] for r in radios if r.has_attr("checked")] == ["compact-basic"]
    for key in ("no", "name", "odds", "ability", "evidence_ai_points", "evidence_formal_rank"):
        assert lineup.select_one(f'th[data-column="{key}"]')["data-view-group"] == "common"
    for key, group in (("jockey","fit"), ("record_venue_distance","fit"),
                       ("run_old","recent"), ("run_latest","recent"), ("style","position"), ("evidence_clock","fit"), ("evidence_late_count","recent"), ("evidence_class","fit")):
        header = lineup.select_one(f'th[data-column="{key}"]')
        assert group in header["data-view-group"].split()
        assert all(group in cell["data-view-group"].split()
                   for cell in lineup.select(f'td.col-{key}'))
    assert len(lineup.select("tbody tr[data-horse]")) == len(view)
    assert view == before

def test_compact_lineup_preserves_all_columns_and_exact_widths():
    from core.race_explorer_ui import lineup_widths
    _, _, info, view = field("jra", 4)
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    widths, phone = lineup_widths()
    assert sum(widths[k] for k in ("user", "frame", "no", "name")) == 232
    assert sum(phone[k] for k in ("user", "frame", "no", "name")) == 164
    assert sum(phone[k] for k in ("user", "no", "name", "odds", "jra_body_weight", "research_sabcd")) == 342
    assert phone["jra_body_weight"] == phone["nar_body_weight"] == 78
    headers = lineup.select("thead th[data-column]")
    assert [h["data-column"] for h in headers] == [s["key"] for s in live_columns(view) if not s.get("table_hidden") and s["key"] not in ("record_venue","record_distance")]
    for h in headers:
        key = h["data-column"]
        expected = f"--cell-width:{widths.get(key,88)}px;--cell-phone-width:{phone.get(key,72)}px"
        assert h["style"] == expected
        assert all(cell["style"] == expected for cell in lineup.select(f"tbody td.col-{key}"))
    assert lineup.select_one(".lineup-control-panel .lineup-view-tabs")
    assert not lineup.select_one(".lineup-control-panel .lineup-evaluation-switches")
    assert lineup.select_one(".lineup-reading-guide")
    assert lineup.select(".jockey-evidence .jockey-stat")
    assert lineup.select(".jockey-evidence .jockey-transition")
    assert view == before

def test_compact_record_counts_and_latest_finish_preserve_source_and_missing():
    from core.race_explorer_ui import _lineup_cell
    cases = [
        ("東京：0-0-0-1（1走・近3走）", "0-0-0-1"),
        ("東京：0-1-2-0（3走・近3走）・未確認1走", "0-1-2-0※"),
        ("東京：近3走内の確認実績なし", "―"),
        ("東京：近3走内の確認実績なし・未確認1走", "未取得"),
        ("東京：今回条件未取得", "未取得"),
        (None, "未取得"),
    ]
    for raw, expected in cases:
        cells = {"record_venue": raw}
        before = deepcopy(cells)
        html = _lineup_cell({}, cells, "record_venue")
        assert BeautifulSoup(html, "html.parser").get_text(strip=True) == expected
        assert cells == before
    cells = {"class_attention": "3勝", "run_latest_finish": "3着"}
    soup = BeautifulSoup(_lineup_cell({}, cells, "class_attention"), "html.parser")
    assert soup.strong.text == "3着" and soup.small.text == "3勝"
    assert "着順未取得" in _lineup_cell({}, {"class_attention": "3勝"}, "class_attention")

@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_readable_groups_keep_jockey_change_filter_and_move_condition_counts_next_to_indices(mode):
    _, _, info, view = field(mode, 4)
    before = deepcopy(view)
    lineup = BeautifulSoup(document(view, info["race_id"]), "html.parser").select_one("#lineup-workspace")
    keys = [x["data-column"] for x in lineup.select(".explorer-table thead th")]
    assert "jockey_change" not in keys
    assert lineup.select_one('#filter-column option[value="jockey_change"]')
    assert lineup.select(".jockey-evidence .jockey-transition")
    assert keys[keys.index("distance"):keys.index("distance")+2] == ["distance", "course"]
    assert "research_sabcd" not in keys
    assert keys[keys.index("ability"):keys.index("ability")+5] == ["ability","evidence_ai_points","evidence_formal_rank","evidence_base_mix","record_venue_distance"]
    assert keys[-2:] == ["condition_attention","class_attention"]
    for key in ("record_venue","record_distance","record_venue_distance"):
        assert lineup.select_one(f'#filter-column option[value="{key}"]')
    assert len(lineup.select(".explorer-table .stacked-condition-line")) == len(view)*4
    assert lineup.select_one("th.col-distance.column-section-start")
    assert lineup.select_one("th.col-run_old.column-section-start")
    assert view == before


def test_compact_scope_and_interval_keep_data():
    from core.race_explorer_ui import _lineup_cell
    cells = {"nar_body_weight": None, "nar_body_weight_min": 472, "nar_body_weight_max": 472,
             "nar_body_weight_paired_scope": "近3走・保存実績", "nar_body_weight_paired_count": 1}
    html = BeautifulSoup(_lineup_cell({"mode":"nar"}, cells, "nar_body_weight"), "html.parser")
    assert html.select_one(".nar-bodyweight-paired").text == "連対時 472〜472"
    assert html.select_one(".weight-provenance").text == "近3走・1走"
    assert html.select_one(".weight-provenance")["title"] == "近3走・保存実績"
    assert BeautifulSoup(_lineup_cell({"mode":"nar"}, {"rest_days":13,"rest_label":"13日ぶり"}, "rest_days"), "html.parser").get_text(strip=True) == "13日ぶり"

def test_blank_past_run_display_preserves_zero_and_known_fields():
    from core.race_explorer_ui import _lineup_cell
    assert "run-blank" in _lineup_cell({}, {}, "run_latest")
    html = _lineup_cell({}, {"run_latest":0,"run_latest_finish":"2着"}, "run_latest")
    soup = BeautifulSoup(html,"html.parser")
    assert soup.select_one(".metric-number").text == "0"
    assert "2着" in soup.text and "未取得" not in soup.text

def test_rank_default_order_groups_then_independent_rank_and_missing_last():
    from core.race_explorer_ui import rank_default_order
    rows = [dict(no=1,research_sabcd="D",ability_rank=1),
            dict(no=2,research_sabcd="A",ability_rank=7),
            dict(no=3,research_sabcd="B",ability_rank=2),
            dict(no=4,research_sabcd="A",ability_rank=3),
            dict(no=5,research_sabcd=None,ability_rank=1),
            dict(no=6,research_sabcd="A",ability_rank=None),
            dict(no=7,research_sabcd="S",ability_rank=9)]
    for r in rows:
        r["independent_ai_rank"] = r["ability_rank"]
    rows[1]["independent_ai_rank"],rows[3]["independent_ai_rank"] = 2,7
    assert [r["no"] for r in sorted(rows,key=rank_default_order)] == [7,2,4,6,3,1,5]

def test_four_ability_overview_keeps_lineup_and_current_grades():
    rows,records_,info,view=field("nar",9)
    before=deepcopy(view)
    soup=BeautifulSoup(document(view,info["race_id"]),"html.parser")
    lineup=soup.select_one("#lineup-workspace")
    assert not lineup.select_one("#lineup-view-compact")
    assert lineup.select_one("#lineup-view-compact-basic").has_attr("checked")
    assert len(lineup.select("tr[data-horse]"))==9
    assert not lineup.select(".four-slot-cell,.four-original-cell,.four-slot-heading")
    assert len(lineup.select("input[data-user-check]"))==9
    assert {c["data-user-check"] for c in lineup.select("input[data-user-check]")} == {
        c["data-matchup-check"] for c in lineup.select("input[data-matchup-check]")}
    assert len(lineup.select("button[data-horse-open]"))==9
    assert view==before

def test_four_trial_rank_button_has_matching_explanation_and_preserves_grade():
    _, _, info, view = field("nar",9)
    before=deepcopy(view)
    soup=BeautifulSoup(document(view,info["race_id"]),"html.parser")
    payload=json.loads(soup.select_one("#race-data").string)
    buttons=soup.select("#lineup-workspace [data-four-rank-open]")
    assert not buttons and "four_trials" not in payload
    assert not soup.select_one("#lineup-view-four")
    assert soup.select_one("#lineup-view-compact-basic").has_attr("checked")
    from core.race_explorer_ui import horse_number_order
    by_no={str(h["no"]):h["values"] for h in payload["horses"]}
    assert [r["data-horse"] for r in soup.select("#lineup-workspace tr[data-horse]")] == sorted(
        by_no,key=lambda n:horse_number_order(by_no[n]))
    for card in payload["cards"]:
        assert "four-rank-explanation" not in card
        assert "four-ability-detail" in card
    assert view==before

def test_matchup_matrix_separate_tab_and_verified_oi_data():
    from core.race_matchup_display import matchups, matrix_html
    from core.nar_verified_class_history import ROWS, verified_histories
    names = {no:name for no,name,_,_ in ROWS}
    history = verified_histories("202644120212",names,"2026-12-02")
    view = [dict(no=no,name=name,mode="nar",race_context={"race_date":"2026-12-02"},
                 explorer_facts={"saved_class_history":history[no]}) for no,name in names.items()]
    before = deepcopy(view)
    horses,pairs,coverage = matchups(view)
    assert len(horses) == 13
    # 1 and 3 met on 11/16: 12th vs 13th.
    assert pairs["1","3"]["w"] == 1 and pairs["1","3"]["l"] == 0
    assert pairs["3","1"]["l"] == 1
    assert pairs["1","3"]["runs"][0]["date"] == "2026-11-16"
    assert pairs["10","9"]["runs"] == []
    soup = BeautifulSoup(matrix_html(view),"html.parser")
    assert soup.select_one("#matchup-panel").has_attr("hidden")
    assert len(soup.select(".matchup-table tbody tr")) == 13
    checks = soup.select(".matchup-identity input[data-matchup-check]")
    assert [c["data-matchup-check"] for c in checks] == [str(h["no"]) for h in horses]
    assert all(c["type"] == "checkbox" and c.has_attr("aria-label") and not c.has_attr("checked") for c in checks)
    assert not soup.select(".matchup-race-head input, .matchup-result input, .matchup-blank input")
    headers = soup.select(".matchup-race-head")
    assert headers[0]["data-matchup-race"] == "202644111710"
    assert headers[1]["data-matchup-race"] == "202644111612"
    assert "志村坂賞" in headers[1].text
    row = soup.select(".matchup-table tbody tr")[0]
    assert row.select("td")[1].select_one(".matchup-finish").text == "12"
    assert row.select("td")[1].select_one(".matchup-time").text == "1:15.8"
    assert row.select("td")[0].get_text(strip=True) == ""
    assert view == before


def test_matchup_excludes_current_conflicts_and_unidentified_runs():
    from core.race_matchup_display import matchups
    base = dict(date="2026-11-20",venue="大井",distance=1200,finish=1,race_id="202644112010")
    def horse(no, rows):
        return dict(no=no,mode="nar",race_context={"race_date":"2026-12-02"},
                    explorer_facts={"saved_class_history":rows})
    a = horse("1",[base,dict(base,date="2026-12-02",race_id="202644120212")])
    b = horse("2",[dict(base,finish=2),dict(base,date="2026-12-02",finish=2,race_id="202644120212")])
    _,pairs,_ = matchups([a,b])
    assert pairs["1","2"]["w"] == 1 and pairs["1","2"]["partial"]
    for row in (dict(base,finish=2,race_id=None),dict(base,finish=2,distance=1400)):
        _,pairs,_ = matchups([a,horse("2",[row])])
        assert not pairs["1","2"]["runs"] and pairs["1","2"]["partial"]


def test_earlier_condition_evidence_uses_dated_five_start_history_only():
    from copy import deepcopy
    from core.race_explorer_ui import _earlier_condition_html
    h=dict(mode="nar",race_context={"race_date":"2026-12-03"},
        explorer_facts={
            "current_condition":{"venue":"大井","surface":"ダ","distance":1200},
            "runs":[{"label":label,"date":date,"finish":finish}
                for label,date,finish in [("前走","2026-11-18",8),("2走前","2026-10-29",8),("3走前","2026-10-06",5)]],
            "saved_class_history":[
                dict(date="2026-11-18",venue="大井",surface="ダ",distance=1200,finish=8),
                dict(date="2026-10-29",venue="大井",surface="ダ",distance=1400,finish=8),
                dict(date="2026-10-06",venue="大井",surface="ダ",distance=1400,finish=5),
                dict(date="2026-09-16",venue="大井",surface="ダ",distance=1200,finish=3,
                     official_class_label="C2五 六 七",source="nar_official_horse_history"),
                dict(date="2026-09-02",venue="大井",surface="ダ",distance=1200,finish=7)]})
    before=deepcopy(h)
    html=_earlier_condition_html(h)
    assert "近3走外・同条件" in html and "9/16" in html and "3着" in html and "C2" in html
    assert "9/2 " not in html and h==before
    from core.race_explorer_ui import _stacked_condition_html
    from core.game_race_ui import recovery_rows
    counts=dict(record_venue="0-1-3-7（通算）",record_distance="0-1-3-5（通算）",
                record_venue_distance="0-1-3-5（通算）",condition_record_scope="通算")
    stacked=_stacked_condition_html(h,counts)
    assert "0-1-3-5" in stacked and "9/16" in stacked and "近3走外・同条件" in stacked
    incomplete=deepcopy(h)
    incomplete["explorer_facts"]["saved_class_history"].pop(1)
    assert not _earlier_condition_html(incomplete)
    for key,val in [("venue","船橋"),("surface","芝"),("distance",1400),("date","2026-12-03"),("finish",4)]:
        changed=deepcopy(h)
        changed["explorer_facts"]["saved_class_history"][3][key]=val
        assert not _earlier_condition_html(changed)
    changed=deepcopy(h)
    changed["explorer_facts"]["runs"][2]["date"]=None
    assert not _earlier_condition_html(changed)


def test_verified_career_counts_not_recent_three_in_live_payload():
    from core.career_condition_records import overlay, VERSION
    from core.race_explorer_columns import records
    import json
    _, _, info, view = field("nar", 4)
    h=view[0]
    date=h["race_context"].get("race_date") or h["race_context"].get("date")
    from core.candidate_profile import day
    current=h["explorer_facts"]["current_condition"]
    from core.game_ui_frames import normalize_name
    no=str(h["no"])
    data=dict(version=VERSION,cutoff=day(date).isoformat(),name=normalize_name(h["name"]),
              current=current,scope="通算",counts={"record_venue":[0,1,3,7],
              "record_distance":[0,1,3,6],"record_venue_distance":[0,1,3,5]})
    before=deepcopy(view)
    new=overlay(view,{no:data})
    assert records(new,career=True)[no]["record_venue_distance"]=="0-1-3-5（通算）"
    assert records(new,career=True)[str(view[1]["no"])]["record_venue_distance"] is None
    assert records(new)==records(view)
    doc=BeautifulSoup(document(new,info["race_id"]),"html.parser")
    assert doc.select_one("th.col-record_venue_distance .column-label").text=="適性実績（通算）"
    cell=doc.select_one(f'tr[data-row="{no}"] .col-record_venue_distance')
    assert "0-1-3-5" in cell.get_text()
    assert "近3走外" not in cell.get_text()
    payload=json.loads(doc.select_one("#race-data").string)
    assert next(x for x in payload["horses"] if str(x["no"])==no)["values"]["record_venue_distance"]=="0-1-3-5（通算）"
    assert view==before
    data["cutoff"]="1900-01-01"
    assert records(overlay(view,{no:data}),career=True)[no]["record_venue_distance"] is None


def test_nar_career_parser_requires_totals_and_excludes_future_and_cancelled():
    from datetime import date
    from core.career_condition_records import nar_card,nar_rows,summarize
    cutoff=date(2026,12,3)
    card='<h2>2026年12月3日 大井 第9競走</h2><table><tr><td>8</td><td><a href="/KeibaWeb/DataRoom/HorseMarkInfo?k_lineageLoginCode=30006404096">ジャスミン</a></td><td>全 0-1-1-2</td></tr></table>'
    assert nar_card(card,{"8":"ジャスミン"},cutoff,"大井",9)=={"8":("30006404096",(0,1,1,2))}
    rows=[("2026/12/03","大井",9,"1200","1"),
          ("2026/11/18","大井",7,"1200","8"),
          ("2026/10/29","大井",6,"1400","8"),
          ("2026/09/16","大井",5,"1200","3"),
          ("2026/05/20","大井",10,"1200","2"),
          ("2025/09/11","川崎",2,"1400","取止")]
    html='<h4>ジャスミン</h4><table><tr>'+''.join('<th>'+x+'</th>' for x in ("年月日","競馬場","R","距離","着順"))+'</tr>'+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
    past=nar_rows(html,"ジャスミン",cutoff,(0,1,1,2))
    assert len(past)==4
    assert summarize(past,dict(venue="大井",surface="ダ",distance=1200))=={
        "record_venue":[0,1,1,2],"record_distance":[0,1,1,1],"record_venue_distance":[0,1,1,1],"record_turn":[0,1,1,2]}
    assert nar_rows(html,"ジャスミン",cutoff,(0,1,1,3)) is None
    assert nar_rows(html,"別馬",cutoff,(0,1,1,2)) is None
    assert summarize(past+[dict(venue="京都",surface=None,distance=1200,finish=4)],dict(venue="大井",surface="ダ",distance=1200))=={
        "record_venue":[0,1,1,2],"record_venue_distance":[0,1,1,1]}


def test_career_refresh_failure_preserves_full_list_and_cached_results():
    from core.career_condition_records import safe_refresh, VERSION
    from core.candidate_profile import day
    from core.game_ui_frames import normalize_name
    _, _, info, view = field("nar",4)
    h=view[0]
    no=str(h["no"])
    ctx=h["race_context"]
    cutoff=day(ctx.get("race_date") or ctx.get("date"))
    cache={no:dict(version=VERSION,cutoff=cutoff.isoformat(),name=normalize_name(h["name"]),
        current=h["explorer_facts"]["current_condition"],scope="通算",
        counts={"record_venue_distance":[0,1,3,5]})}
    before=deepcopy(view)
    def broken(*args,**kwargs):
        raise RuntimeError("provider unavailable")
    shown,kept,status=safe_refresh(view,info["race_id"],info,"nar",cache,get=None,
        requested=True,fetcher=broken)
    assert status=="unavailable" and kept==cache
    assert view==before and len(shown)==len(view)
    doc=BeautifulSoup(document(shown,info["race_id"]),"html.parser")
    assert len(doc.select("#lineup-workspace tbody tr[data-row]"))==len(view)
    assert "0-1-3-5" in doc.select_one(f'tr[data-row="{no}"] .col-record_venue_distance').get_text()
    shown,_,status=safe_refresh(view,info["race_id"],info,"nar",{},get=None,
        requested=True,fetcher=lambda *a,**kw: None)
    assert status=="unavailable" and len(shown)==len(view)


def test_career_refresh_budget_does_not_wait_for_blocked_provider():
    from threading import Event
    from time import monotonic
    from core.career_condition_records import safe_refresh
    gate=Event()
    def blocked(*a,**kw):
        gate.wait(3)
        return {}
    _,_,info,view=field("nar",4)
    started=monotonic()
    try:
        shown,cache,status=safe_refresh(view,info["race_id"],info,"nar",{},get=None,
            requested=True,fetcher=blocked,budget=.05)
        assert monotonic()-started<1.5
        assert len(shown)==len(view) and not cache and status=="unavailable"
    finally:
        gate.set()


def test_native_lineup_recovery_has_every_horse_and_no_legacy_grade():
    from core.game_race_ui import recovery_rows
    from core.race_explorer_columns import records
    for mode in ("jra","nar"):
        _,_,info,view=field(mode,13)
        before=deepcopy(view)
        rows=recovery_rows(view)
        expected=records(view,career=True)
        assert len(rows)==13
        assert {str(r["馬番"]) for r in rows}==set(expected)
        for row in rows:
            saved=expected[str(row["馬番"])]
            assert "SABCD" not in row
            assert row["同場同距離"]==(saved["record_venue_distance"] or "未取得")
        assert view==before


def test_component_bridge_reports_height_even_without_application_script():
    from pathlib import Path
    import shutil, subprocess
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    path=Path(__file__).resolve().parents[1]/"core"/"game_ui_assets"/"index.html"
    script=BeautifulSoup(path.read_text(encoding="utf-8"),"html.parser").script.string
    harness="""
const assert=require('node:assert/strict');
const messages=[],listeners={};
const main={getBoundingClientRect:()=>({height:540}),scrollHeight:540};
const body={className:'',innerHTML:'',querySelector:()=>null};
global.document={body,querySelector:()=>main,head:{querySelectorAll:()=>[]},addEventListener:()=>{}};
global.window={parent:{postMessage:m=>messages.push(m)},addEventListener:(name,fn)=>listeners[name]=fn};
global.DOMParser=class {parseFromString(){return {body:{className:'race-explorer',innerHTML:'<main>13 horses</main>'},querySelectorAll:()=>[]}}};
global.ResizeObserver=class {observe(){} disconnect(){}};
global.requestAnimationFrame=fn=>fn();
global.setTimeout=fn=>fn();
"""+script+"""
const event={source:window.parent,data:{type:'streamlit:render',args:{html:'fixture',mount_token:'mount-1'}}};
listeners.message(event);
assert.ok(body.innerHTML.includes('13 horses'));
assert.ok(messages.some(m=>m.type==='streamlit:setFrameHeight'&&m.height>=540));
assert.equal(messages.filter(m=>m.type==='streamlit:setComponentValue'&&m.value.ready==='mount-1').length,1);
const count=messages.length;
listeners.message(event);
assert.equal(messages.length,count); // identical render must not trigger duplicate messages
assert.equal(messages.filter(m=>m.type==='streamlit:setComponentValue').length,1);
listeners.pageshow();
assert.equal(messages.filter(m=>m.type==='streamlit:setComponentValue').length,1);
main.scrollHeight=700;
listeners.pageshow();
assert.ok(messages.slice(count).some(m=>m.type==='streamlit:setFrameHeight'&&m.height>=700));
// A fast rerun can collapse the Streamlit viewport even for unchanged HTML.
// Recover height without triggering another component-value rerun.
window.innerHeight=0;
const collapsed=messages.length;
listeners.message(event);
assert.ok(messages.slice(collapsed).some(m=>m.type==='streamlit:setFrameHeight'&&m.height>=700));
assert.equal(messages.filter(m=>m.type==='streamlit:setComponentValue').length,1);
window.innerHeight=708;
const changed=messages.length;
listeners.message({source:window.parent,data:{type:'streamlit:render',args:{html:'new prices',mount_token:'mount-1'}}});
assert.ok(messages.slice(changed).some(m=>m.type==='streamlit:setFrameHeight'&&m.height>=700));
assert.equal(messages.filter(m=>m.type==='streamlit:setComponentValue').length,1);
"""
    result=subprocess.run([node,"-e",harness],capture_output=True,text=True)
    assert result.returncode==0,result.stderr


def test_lineup_mount_changes_only_on_explicit_refresh():
    from core.game_race_ui import lineup_mount, lineup_acknowledged
    session={}
    original=lineup_mount(session,"race")
    assert not lineup_acknowledged(None,original)
    assert lineup_acknowledged({"ready":original},original)
    assert lineup_mount(session,"race")==original
    updated=lineup_mount(session,"race",refresh=True)
    assert updated!=original
    assert not lineup_acknowledged({"ready":original},updated)
    assert lineup_mount(session,"race")==updated
    assert lineup_mount(session,"other")!=updated


def test_render_component_automatically_shows_native_rows_until_ack(monkeypatch):
    import streamlit as st
    import streamlit.components.v1 as components
    import core.research_portable as portable
    import core.game_race_ui as ui
    _,_,info,view=field("nar",14)
    tables=[]
    calls=[]
    reply={}
    def fake_component(**kwargs):
        calls.append(kwargs)
        return reply.get("value")
    monkeypatch.setattr(st,"session_state",{})
    monkeypatch.setattr(st,"checkbox",lambda *a,**k:False)
    monkeypatch.setattr(st,"caption",lambda *a,**k:None)
    monkeypatch.setattr(st,"dataframe",lambda rows,**k:tables.append(rows))
    monkeypatch.setattr(components,"declare_component",lambda *a,**k:fake_component)
    monkeypatch.setattr(portable,"upload",lambda *a,**k:None)
    ui.render_component(view,info["race_id"],refresh=True)
    assert len(tables)==1 and len(tables[0])==14
    token=calls[-1]["mount_token"]
    assert token==calls[-1]["key"]
    reply["value"]={"ready":token}
    ui.render_component(view,info["race_id"])
    assert len(tables)==1 and calls[-1]["key"]==token
    ui.render_component(view,info["race_id"],refresh=True)
    assert len(tables)==2 and len(tables[-1])==14 and calls[-1]["key"]!=token


def test_full_lineup_restored_without_overview_and_keeps_evidence():
    for mode in ("jra", "nar"):
        rows,_,info,view=field(mode,14)
        if mode == "nar":
            # NAR uses its own saved ability field, not the JRA ver3 field.
            # Keep one horse unscored to verify missing values stay missing.
            for row in rows[:-1]:
                row["nar_pure_ability_score"] = 85 - row["馬番"]
            records=prediction_table_records(rows,rows,info,mode)
            view=build_view(rows,records,rows,mode,info)
        before=deepcopy(view)
        doc=BeautifulSoup(document(view,info["race_id"]),"html.parser")
        lineup=doc.select_one("#lineup-workspace")
        assert lineup.select_one("#lineup-view-compact-basic").has_attr("checked")
        assert not lineup.select_one("#lineup-view-overview")
        assert len(lineup.select("tbody tr[data-horse]"))==14
        assert len(lineup.select(".explorer-table .stacked-condition-line"))==56
        assert lineup.select("td.col-condition_attention .raw-trend-label")
        assert len(lineup.select("td.col-ability .lineup-pure-value")) == (13 if mode == "nar" else 14)
        if mode == "nar":
            assert lineup.select_one('tr[data-horse="14"] td.col-ability .missing-cell').text == "未取得"
        headers=[h["data-column"] for h in lineup.select("thead th[data-column]")]
        assert headers[headers.index("name")+1]=="odds"
        assert "research_sabcd" not in headers
        assert headers[headers.index("ability")+1]=="evidence_ai_points"
        assert view==before


def test_lineup_class_relations_use_current_race_and_preserve_scores():
    _,_,info,view=field("nar",9)
    for horse in view:
        horse["race_context"].update(venue="笠松",race_name="C11")
        horse["explorer_facts"]["current_condition"]["venue"]="笠松"
        horse["explorer_facts"]["runs"]=[
            dict(label=label,date=when,venue="笠松",race_name=klass,finish=finish,time_index=score)
            for label,when,klass,finish,score in [
                ("前走","2026-10-19","C11",3,8),
                ("2走前","2026-10-12","C10",6,16),
                ("3走前","2026-10-07","C15",3,33)]]
        horse["explorer_facts"]["saved_class_history"]=[]
    before=deepcopy(view)
    soup=BeautifulSoup(document(view,info["race_id"]),"html.parser")
    lineup=soup.select_one("#lineup-workspace")
    assert "今回クラス：C11" in lineup.select_one(".comparison-release").text
    row=lineup.select_one("tbody tr[data-horse]")
    assert [row.select_one("td.col-"+key+" .run-class-relation").text for key in ("run_old","run_middle","run_latest")]==["下位","上位","同級"]
    assert row.select_one("td.col-condition_attention .raw-trend-label").text=="同級好走あり"
    assert row.select_one("td.col-condition_attention .raw-trend-note").text.endswith("着")
    assert view==before


def test_display_class_order_and_conservative_missing():
    from core.class_index_context import display_relation, parse_class
    def compare(venue,past,current):
        return display_relation(parse_class(venue,past),parse_class(venue,current))
    assert compare("笠松","C20","C11")=="下位"
    assert compare("笠松","C10","C11")=="上位"
    assert compare("笠松","C11","C11")=="同級"
    assert compare("笠松","C","C")==None
    assert compare("大井","C2九組","C2一組")=="下位"
    assert compare("大井","C2一 二","C2一")==None
    assert compare("大井","3歳三","C2三")==None
    assert compare("大井","3歳三","3歳一")=="下位"
    assert compare("大井","C2","C2")=="同級"
    assert display_relation(parse_class("東京","3歳以上2勝クラス"),parse_class("阪神","3歳以上1勝クラス"))=="上位"
    assert display_relation(parse_class("名古屋","C11"),parse_class("笠松","C11")) is None

def test_class_display_evidence_keeps_both_signals_and_date_cutoff():
    from core.class_index_context import class_display_evidence
    def run(d,klass,finish):
        return dict(date=d,venue="笠松",race_name=klass,finish=finish)
    h=dict(mode="nar",race_context=dict(race_date="2026-12-04",venue="笠松",race_name="C11"),
           explorer_facts=dict(current_condition=dict(venue="笠松"),runs=[
             run("2026-11-19","C11",3),run("2026-11-06","C10",6),
             run("2026-10-07","C15",3)],
             saved_class_history=[run("2026-11-02","C11",5),run("2026-12-04","C11",1)]))
    before=deepcopy(h)
    evidence=class_display_evidence(h)
    assert evidence["label"]=="同級好走あり"
    assert evidence["movement"]=="同級継続"
    assert [s["label"] for s in evidence["signals"]]==["同級好走あり","同級凡走あり","上位善戦あり","下位好走あり"]
    assert len(evidence["rows"])==4
    assert h==before
    h["race_context"]["race_name"]="スポンサー賞"
    assert class_display_evidence(h)["label"]=="未確認"


def test_annual_rules_reference_2026_and_shared_region():
    from datetime import date
    from core.annual_class_rules import VENUE_RULE, general_class, rule_for
    from core.class_index_context import display_relation, display_parse_class
    d=date(2026,12,4)
    assert len(VENUE_RULE)==25
    assert all(rule_for(v,d)["source"].startswith("https://") for v in VENUE_RULE)
    assert general_class("笠松",d,2500000,unit="番組賞金")=="B"
    assert general_class("名古屋",d,2499999,unit="番組賞金")=="C"
    assert general_class("名古屋",d,4500000,unit="番組賞金")=="A"
    assert general_class("名古屋",d,4500000,unit="総賞金") is None
    assert general_class("名古屋",date(2025,12,4),4500000,unit="番組賞金") is None
    assert general_class("帯広",d,2000000,unit="通算収得賞金",age=4)=="C2"
    assert general_class("帯広",d,2000000,unit="通算収得賞金",age=5)=="B4"
    assert general_class("高知",d,1900000,unit="番組賞金",cycle=9)=="C3下"
    assert general_class("高知",d,1900000,unit="番組賞金",cycle=10)=="C3上"
    assert general_class("高知",d,1900000,unit="番組賞金") is None
    assert general_class("大井",d,600,unit="格付ポイント",age=4)=="C1"
    assert general_class("園田",d,130,unit="格付ポイント")=="C2"
    assert general_class("園田",date(2027,1,1),130,unit="格付ポイント") is None
    def comp(v1,l1,v2,l2,when=d):
        return display_relation(display_parse_class(v1,l1),display_parse_class(v2,l2),past_date=when,current_date=d)
    assert comp("大井","B3","川崎","C1")=="上位"
    assert comp("大井","C1一","川崎","C1二") is None
    assert comp("笠松","C11","名古屋","C20") is None
    assert comp("笠松","B2","名古屋","C11")=="上位"
    assert comp("盛岡","B2","水沢","C1")=="上位"
    assert comp("園田","C1","姫路","C2")=="上位"
    assert comp("高知","C1","園田","C2") is None
    assert comp("大井","B3","川崎","C1",date(2025,12,4)) is None
    assert comp("園田","3歳A","園田","3歳C1")=="上位"
    assert comp("金沢","3歳A2組","金沢","3歳B1組")=="上位"
    assert comp("園田","3歳C1","園田","C1") is None


def test_official_current_class_kasamatsu_c8():
    from core.nar_current_class_official import parse_menu,overlay,verified
    from core.class_index_context import display_current_class,display_past_class,display_relation,class_display_evidence
    rid="202647120404"
    info=dict(race_date="2026-12-04",racecourse="笠松",race_name="夢見ルビィ配信一周年記念(C)")
    html='<h2>2026年12月4日（金） 笠松競馬</h2><a href="/KeibaWeb/TodayRaceInfo/DebaTable?k_babaCode=23&amp;k_raceDate=2026/12/04&amp;k_raceNo=4">夢見ルビィ配信一周年記念Ｃ８</a>'
    record=parse_menu(html,rid,info)
    assert record and record["label"]=="C8"
    assert verified(rid,info)==record
    assert parse_menu(html,rid,{**info,"race_date":"2026-12-03"}) is None
    assert parse_menu(html,rid,{**info,"racecourse":"名古屋"}) is None
    assert parse_menu(html.replace("k_raceNo=4","k_raceNo=5"),rid,info) is None
    h=dict(race_context=info,explorer_facts=dict(current_condition=dict(venue="笠松"),runs=[
       dict(label="前走",date="2026-11-20",venue="笠松",race_name="小町花特別",class_raw="C1-2",finish=10),
       dict(label="2走前",date="2026-11-02",venue="笠松",class_raw="C14",finish=1),
       dict(label="3走前",date="2026-10-23",venue="笠松",class_raw="C11",finish=6)]))
    before=deepcopy(h)
    shown=overlay([h],rid,info,record)[0]
    assert display_current_class(shown)["raw"]=="C8"
    assert [row["relation"] for row in class_display_evidence(shown)["rows"]]==["上位","下位","下位"]
    assert class_display_evidence(shown)["movement"]=="今回下位"
    assert h==before


def test_current_class_official_titles_all_regions():
    from core.nar_current_class_official import label_from_title,parse_menu
    from core.class_index_context import display_parse_class,display_relation
    cases=[
      ("園田","ハマル賞Ｃ３一３歳以上","C3一3歳以上"),
      ("園田","香美町ふるさと納税特別Ａ２Ｂ１ ３歳以上","A2B1 3歳以上"),
      ("大井","SDGs未来都市しながわ賞Ｃ２三 四 五","C2三 四 五"),
      ("大井","スマイルシティ・品川賞Ｂ３四選抜特別","B3四選抜特別"),
      ("帯広","輝・萌 結婚式記念Ｂ４－３","B4-3"),
      ("門別","賞Ｃ４－２","C4-2"),
      ("水沢","賞Ｃ２十組","C2十組"),
      ("金沢","賞Ｃ２十四","C2十四"),
      ("高知","賞Ｃ２－６","C2-6"),
      ("佐賀","賞Ｃ２－２０","C2-20"),
      ("名古屋","賞Ｃ２０組","C20組"),
      ("笠松","賞Ｃ８","C8"),
    ]
    for venue,title,expected in cases:
        assert label_from_title(venue,title)==expected,(venue,title)
    def compare(v,a,b):
        return display_relation(display_parse_class(v,a),display_parse_class(v,b))
    assert compare("園田","C3一3歳以上","C3二")=="上位"
    assert compare("大井","C2一 二","C2三 四 五")=="上位"
    assert compare("大井","C2二 三 四","C2三 四 五") is None
    assert compare("笠松","A5B2","A3")=="下位"
    assert compare("帯広","B4-4","B4-3")=="下位"
    assert compare("大井","B3四選抜特別","B3五") is None


def test_verified_oi_and_sonoda_menus_preserve_exact_class():
    from core.nar_current_class_official import verified
    from core.class_index_context import display_parse_class
    for rid,venue,label in [("202644120402","大井","C2三 四 五"),("202644120407","大井","2歳一選抜"),("202650120404","園田","C3一3歳以上"),("202650120411","園田","A2B1 3歳以上")]:
        result=verified(rid,dict(race_date="2026-12-04",racecourse=venue))
        assert result["label"]==label
        assert display_parse_class(venue,label)


def test_oi_joined_groups_and_explanations():
    from core.class_index_context import display_parse_class, display_relation, relation_description, display_past_class
    current=display_parse_class("大井","C2二")
    for raw,want in [("C2七八九","下位"),("C2四五六","下位"),("C2一","上位"),("C2二三四","同級〜下位"),("C2一二三","上位〜下位"),("C2二","同級"),("C2十一十二十三","下位")]:
        past=display_parse_class("大井",raw)
        assert past is not None,raw
        assert relation_description(past,current)==want,raw
    assert display_relation(display_parse_class("大井","C2二三四"),current) is None
    assert display_relation(display_parse_class("大井","C2七八九"),display_parse_class("大井","C2七 八 九"))=="同級"
    assert relation_description(display_parse_class("福島","3歳未勝利"),current)=="中央経験"
    assert relation_description(display_parse_class("門別","C4-2"),current)=="他地区経験"
    assert relation_description(display_parse_class("大井","3歳一二三"),current)=="年齢条件違い"
    assert relation_description(None,current)=="過去クラス未確認"
    assert display_parse_class("大井","C2七三") is None
    assert display_past_class(dict(venue="大井",race_name="C2",class_raw="C2七八九"))["groups"]==display_parse_class("大井","C2七八九")["groups"]


def test_jra_saved_condition_sentence_and_national_classes():
    from core.class_index_context import display_current_class,display_parse_class,display_past_class,display_relation
    def current(venue,name,data,klass):
        return display_current_class(dict(race_context=dict(racecourse=venue,race_name=name,race_data2=data,class_label=klass)))
    white=current("京都","白菊賞","5回 京都 8日目 サラ系２歳 １勝クラス (混) 牝(特指) 馬齢 8頭 本賞金:1140万円","C級")
    assert white["classes"]==("1勝",)
    jc=current("東京","ジャパンC","5回 東京 8日目 サラ系３歳以上 オープン (国際)(指) 定量 18頭 本賞金:50000万円","G1")
    assert jc["grade"]=="G1"
    c=current("東京","オリエンタル賞","5回 東京 8日目 サラ系３歳以上 ２勝クラス (混)[指] ハンデ 13頭","C級")
    assert display_relation(display_parse_class("中山","3歳1勝クラス"),c)=="下位"
    assert display_relation(display_parse_class("京都","4歳以上1000万円以下"),c)=="同級"
    assert display_relation(display_parse_class("阪神","G3"),c)=="上位"
    assert display_relation(display_parse_class("東京","2歳新馬"),display_parse_class("中山","2歳未勝利"))=="同級"
    assert display_relation(display_parse_class("東京","3歳以上障害未勝利"),c) is None
    assert display_past_class(dict(venue="京都",race_name="2歳未勝利",class_raw="未勝利"))["classes"]==("未勝利",)

def test_dec3_archive_current_class_reference():
    from core.nar_current_class_official import verified,overlay
    from core.class_index_context import display_current_class
    for rid,venue,saved,want in [("202647120302","笠松","浜口和重記念(C)","C3"),("202644120308","大井","プース・カフェ賞(C2七)","C2六 七 八"),("202650120301","園田","C3二","C3二3歳以上")]:
        info=dict(race_date="2026-12-03",racecourse=venue,race_name=saved)
        view=[dict(race_context=info)]
        before=deepcopy(view)
        shown=overlay(view,rid,info,verified(rid,info))
        assert display_current_class(shown[0])["raw"]==want
        assert view==before


def test_jra_hida_archive_suffix_classes_reach_lineup_and_summary():
    from core.class_index_context import display_current_class,display_past_class,display_relation,class_display_evidence
    from core.race_explorer_columns import records
    rows,_,info,_=field("jra",2)
    info.update(race_date="2026-12-05",race_id="202607040111",venue="中京",
        race_name="飛騨S",race_data2="4回 中京 1日目 サラ系３歳以上 ３勝クラス (混)(特指) 定量 12頭 本賞金:1870万円",
        class_label="A級",surface="芝")
    samples=[
      [("3走前","2025-10-19","東京","甲斐路ステークス 3勝",5,95),
       ("2走前","2025-12-28","中山","2025ファイナルS 3勝",2,91),
       ("前走","2026-01-18","中山","若潮ステークス 3勝",3,110)],
      [("3走前","2026-08-29","中京","3歳以上1勝クラス",1,106),
       ("2走前","2026-09-26","阪神","野分特別 2勝",1,91),
       ("前走","2026-11-08","京都","清水ステークス 3勝",4,68)]]
    for row,sample in zip(rows,samples):
        row["_past_runs"]=[dict(label=label,race_date=day,racecourse=venue,
            race_name=name,position=finish,value=score,surface="芝",distance=1600)
            for label,day,venue,name,finish,score in sample]
    before=deepcopy(rows)
    view=build_view(rows,prediction_table_records(rows,rows,info,"jra"),rows,"jra",info)
    rec=records(view,career=True)
    assert display_current_class(view[0])["classes"]==("3勝",)
    assert [rec["1"][k+"_relation"] for k in ("run_old","run_middle","run_latest")]==["同級","同級","同級"]
    assert [rec["2"][k+"_relation"] for k in ("run_old","run_middle","run_latest")]==["下位","下位","同級"]
    assert class_display_evidence(view[0])["label"]=="同級好走あり"
    assert class_display_evidence(view[1])["label"]=="同級凡走あり"
    assert display_relation(display_past_class(dict(venue="東京",race_name="NHKマイルC G1")),display_current_class(view[0]))=="上位"
    assert display_past_class(dict(venue="東京",race_name="名前のみステークス")) is None
    assert rows==before


@pytest.mark.parametrize("mode,scope",[("jra","中央通算"),("nar","通算")])
def test_exact_condition_positive_independent_of_class(mode,scope):
    from core.career_condition_records import overlay,VERSION
    from core.race_explorer_columns import records
    from core.game_ui_frames import normalize_name
    from core.candidate_profile import day
    from core.condition_evidence import exact_condition_positive
    _,_,info,view=field(mode,4)
    h=view[0]
    no=str(h["no"])
    cur=h["explorer_facts"]["current_condition"]
    cutoff=day(h["race_context"].get("race_date") or h["race_context"].get("date"))
    record=dict(version=VERSION,cutoff=cutoff.isoformat(),name=normalize_name(h["name"]),
                current=cur,scope=scope,counts={"record_venue_distance":[1,1,1,2]})
    before=deepcopy(view)
    original=records(view,career=True)[no]
    shown=overlay(view,{no:record})
    row=records(shown,career=True)[no]
    assert row["condition_attention"]==original["condition_attention"]
    assert row["research_sabcd"]==original["research_sabcd"]
    assert row["exact_condition_label"]=="同場同距離好走あり"
    assert row["exact_condition_note"]==scope+"・3着内3/5回"
    soup=BeautifulSoup(document(shown,info["race_id"]),"html.parser")
    cell=soup.select_one(f'tr[data-row="{no}"] td.col-condition_attention')
    assert cell.select_one(".raw-trend-label").text==original["condition_attention"]
    condition=soup.select_one(f'tr[data-row="{no}"] td.col-record_venue_distance .exact-condition-evidence')
    assert condition.strong.text=="好走実績あり"
    assert condition["title"]==scope+"・3着内3/5回"
    assert not cell.select_one(".exact-condition-evidence")
    assert row["exact_condition_status"]=="好走実績あり"
    assert not soup.select_one("th.col-exact_condition_status")
    assert soup.select_one('#filter-column option[value="exact_condition_status"]')
    assert not soup.select_one(f'tr[data-row="{no}"] .career-scope')
    assert view==before
    zero={**record,"counts":{"record_venue_distance":[0,0,0,5]}}
    assert exact_condition_positive(overlay(view,{no:zero})[0])==(None,None)
    assert records(overlay(view,{no:zero}),career=True)[no]["exact_condition_status"]=="好走実績なし"
    empty={**record,"counts":{"record_venue_distance":[0,0,0,0]}}
    assert records(overlay(view,{no:empty}),career=True)[no]["exact_condition_status"]=="未経験"
    # An invalid career record cannot replace actual prior-start evidence.
    invalid={**record,"cutoff":"1900-01-01"}
    assert exact_condition_positive(overlay(view,{no:invalid})[0])==exact_condition_positive(h)


def test_saved_clock_observation_restores_visible_past_run_without_changing_rank():
    from core.past_clock_evidence import restore_observations, coverage
    from core.race_explorer_columns import records as cells
    _, _, info, view = field()
    rid=info["race_id"]
    archive={"race_id":rid,"display_evidence_v1":{"race_id":rid,"observations":[{
        "race_id":rid,"mode":"jra","race_date":"2026-10-22","horse_no":"1","horse_name":"保存馬1",
        "past_runs":[dict(run_date="2026-10-01",race_id="202605040101",venue="東京",
            surface="ダ",distance=1600,finish=2,finish_time="1:35.2",
            past_late3f_seconds=36.5,past_pace="H",past_going="良",past_corner4=5)]
    }]}}
    old=deepcopy(view)
    restored=restore_observations(view,archive,rid,info["race_date"])
    assert view==old
    before,after=cells(view),cells(restored)
    assert before["1"]["run_latest"]==after["1"]["run_latest"]
    assert before["1"]["research_sabcd"]==after["1"]["research_sabcd"]
    assert after["1"]["run_latest_finish_time"]=="1:35.2"
    assert coverage(restored)[1]["finish_time"]==1
    doc=BeautifulSoup(lineup_html(restored),"html.parser")
    cell=doc.select_one('tr[data-horse="1"] td.col-run_latest')
    assert "1:35.2" in cell.text and "上36.5" in cell.text and "4角5" in cell.text
    archive["display_evidence_v1"]["observations"][0]["horse_name"]="別馬"
    assert restore_observations(view,archive,rid,info["race_date"])==view


def test_current_form_trial_missing_ties_and_review_prompt():
    from core.current_form_display import annotate
    data={"1":dict(corner=1,average=100,jockey_place_rate=40,ability_rank=8,
                   run_latest_finish="2着",jockey_sample_size=40),
          "2":dict(corner=4,average=80,jockey_place_rate=20,ability_rank=1),
          "3":dict(corner=1,average=100,jockey_place_rate=40,ability_rank=9),
          "4":dict(corner=None,average=100,jockey_place_rate=50,ability_rank=2)}
    annotate(data)
    assert [data[str(i)]["current_form_rank"] for i in range(1,5)]==[1,3,1,None]
    assert data["1"]["current_form_review"]=="近走再確認"
    assert data["3"]["current_form_review"] is None
    assert data["1"]["ability_rank"]==8


def test_same_condition_actual_time_margin_and_sectional():
    from core.race_matchup_display import matrix_html
    current=dict(venue="水沢",distance=1400,surface="ダ")
    run=dict(date="2026-11-22",venue="水沢",distance=1400,surface="ダ",
             finish=2,race_id="202636112212",finish_time="1:27.9",
             finish_margin="+1.0",past_going="重",past_late3f_seconds=38.3,
             past_late3f_rank=1,past_late3f_field=12,past_head_count=12)
    h=dict(no="1",name="馬一",mode="nar",race_context={"race_date":"2026-12-07"},
           explorer_facts={"current_condition":current,"saved_class_history":[run]})
    h2=dict(h,no="2",name="馬二",explorer_facts={"current_condition":current,"saved_class_history":[dict(run,surface="芝")]})
    html=matrix_html([h,h2])
    assert "同場同距離・実測比較" in html and "1:27.9" in html and "38.3 (1/12)" in html
    assert "+1.0" in html and "該当走未確認" in html


def test_archive_restores_margin_and_does_not_duplicate_timestamp_only():
    from core.display_evidence_snapshot import new_observations,KEY
    from core.past_clock_evidence import restore_observations
    run=dict(run_date="2026-11-22",race_id="202636112212",venue="水沢",surface="ダ",
             distance=1400,finish=2,finish_time="1:27.9",finish_margin="+1.0",
             past_late3f_seconds=38.3,past_late3f_rank=1,past_late3f_field=12,
             past_head_count=12,past_going="重",class_raw="C1",past_short_note="出遅れ")
    row=dict(race_id="202636120710",race_date="2026-12-07",horse_no="1",horse_name="馬一",
             mode="nar",observed_at="2026-12-07T12:00:00+00:00",past_runs=[run])
    archive=dict(race_id=row["race_id"],**{KEY:dict(race_id=row["race_id"],observations=[row])})
    assert new_observations([dict(row,observed_at="2026-12-07T13:00:00+00:00")],archive)==[]
    assert new_observations([dict(row,past_runs=[dict(run,finish_time="1:27.8")])],archive)
    h=dict(no="1",name="馬一",mode="nar",race_context={"race_date":row["race_date"]},
           explorer_facts={"runs":[dict(date=run["run_date"],race_id=run["race_id"],
               venue="水沢",surface="ダ",distance=1400,finish=2)]})
    shown=restore_observations([h],archive,row["race_id"],row["race_date"])
    restored=shown[0]["explorer_facts"]["runs"][0]
    assert restored["finish_margin"]=="+1.0" and restored["finish_time"]=="1:27.9"
    assert restored["class_raw"]=="C1" and restored["past_short_note"]=="出遅れ"
    assert "finish_time" not in h["explorer_facts"]["runs"][0]


def test_compact_horse_note_keeps_jra_stable_comment_and_grade():
    from core.race_explorer_ui import compact_horse_note
    horse=dict(no="1",name="馬一",mode="jra",stable="A",
               explorer_facts={"stable_comment_raw":"<原文>状態良好","stable_comment_source":"新聞"})
    html=compact_horse_note(horse,{})
    assert "厩舎評価" in html and ">A<" in html
    assert "厩舎コメント原文" in html and "&lt;原文&gt;" in html
    assert "detail-runs" not in html
    assert "厩舎コメント原文" not in compact_horse_note(dict(horse,mode="nar"),{})


def test_compact_document_never_generates_full_horse_cards(monkeypatch):
    import core.race_explorer_ui as ui
    _,_,info,view=field("jra",12)
    def fail(*a,**k):
        raise AssertionError("full horse card must not be generated")
    monkeypatch.setattr(ui,"detail_html",fail)
    html=ui.document(view,info["race_id"],compact=True)
    soup=BeautifulSoup(html,"html.parser")
    import json
    payload=json.loads(soup.select_one("#race-data").string)
    assert len(payload["cards"])==12
    assert all("厩舎評価" in card and "compact-stable-note" in card for card in payload["cards"])
    table=soup.select_one(".same-condition-table")
    assert table is not None and len(table.select("col"))==8
    assert "position:static!important" in html


def test_archive_download_cache_only_serializes_on_change(monkeypatch):
    import core.dashboard_application as dashboard
    monkeypatch.setattr(dashboard.st,"session_state",{})
    calls=[]
    monkeypatch.setattr(dashboard,"keiba_bytes",lambda event: calls.append(event) or b"archive")
    monkeypatch.setattr(dashboard,"keiba_file_name",lambda event:"test.keiba")
    event={"races":[]}
    assert dashboard.cached_archive_bytes(event)==(b"archive","test.keiba")
    assert dashboard.cached_archive_bytes(event)==(b"archive","test.keiba")
    assert len(calls)==1
    dashboard.cached_archive_bytes(dict(event))
    assert len(calls)==2


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_all_default_keeps_all_horses_and_detailed_data(mode):
    _, _, info, view = field(mode, 12)
    original = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    assert lineup.select_one("#lineup-view-compact-basic").has_attr("checked")
    assert not lineup.select_one("#lineup-view-basic")
    assert "--basic-width:" in lineup.select_one(".explorer-table")["style"]
    assert "--basic-mobile-width:" in lineup.select_one(".explorer-table")["style"]
    assert len(lineup.select("tr[data-horse]")) == 12
    assert len(lineup.select("td.col-ability")) == 12
    assert len(lineup.select("td.col-evidence_ai_points")) == 12
    assert lineup.select_one("th.col-run_latest")
    assert lineup.select_one("th.col-record_venue_distance")
    assert lineup.select_one("#lineup-sort option[value='evidence_base_mix']")
    assert doc.select_one("#additional-evidence") and not doc.select_one("#additional-evidence").has_attr("open")
    assert original == view


def test_ability_gauge_uses_one_score_source_for_entire_race():
    from core.race_explorer_ui import ability_gauges
    cells = {str(i): {"ability": 50+i, "evidence_base_mix": 10*i}
             for i in range(1,5)}
    before = deepcopy(cells)
    source, gauge = ability_gauges(cells)
    assert source == "基本複合（参考）"
    assert "width:25.00%" in gauge["1"] and "10.0" in gauge["1"]
    assert "width:100.00%" in gauge["4"] and "40.0" in gauge["4"]
    assert "位" not in gauge["1"] and "位" not in gauge["4"]
    assert cells == before
    cells["3"]["evidence_base_mix"] = None
    source, gauge = ability_gauges(cells)
    assert source == "純能力"
    assert all(str(50+i)+".0" in gauge[str(i)] for i in range(1,5))
    assert all("基本複合" not in h for h in gauge.values())


def test_ability_gauge_missing_ties_negative_and_withdrawal():
    from core.race_explorer_ui import ability_gauges
    cells = {"1":{"ability":-10}, "2":{"ability":10}, "3":{"ability":None},
             "4":{"ability":999,"withdrawn":True}, "5":{"ability":float("nan")}}
    source, gauge = ability_gauges(cells)
    assert source == "純能力"
    assert "width:0.00%" in gauge["1"] and "-10.0" in gauge["1"]
    assert "width:100.00%" in gauge["2"]
    assert "未取得" in gauge["3"] and "未取得" in gauge["5"]
    assert "取消・除外" in gauge["4"] and "999" not in gauge["4"]
    _, tied = ability_gauges({"1":{"ability":5}, "2":{"ability":5}})
    assert all("width:50.00%" in h for h in tied.values())
    _, single = ability_gauges({"1":{"ability":5}, "2":{"ability":None}})
    assert "5.0" in single["1"] and "horse-gauge-track" not in single["1"]


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_name_gauge_no_rank_keeps_manual_selection(mode):
    _, _, info, view = field(mode, 12)
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    assert lineup.select_one(".horse-gauge-legend")
    assert len(lineup.select("td.col-name .horse-gauge")) == 12
    assert len(lineup.select("td.col-name .horse-name-age + .horse-gauge")) == 12
    assert len(lineup.select("input[data-user-check]")) == 12
    for gauge in lineup.select("td.col-name .horse-gauge"):
        assert "位" not in gauge.get_text() and "%" not in gauge.get_text()
    assert view == before


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_unified_marks_in_actual_lineup_document(mode):
    from core.unified_marks_shadow import annotate_lineup
    _, _, info, view = field(mode, 4)
    first = view[0]
    packet = dict(status="shadow", axis_selected=False, rows=[
        dict(no=first["no"],name=first["name"],mark="○",reasons=["保存根拠"])])
    annotated = annotate_lineup(view, packet)
    doc = BeautifulSoup(document(annotated, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    mark = lineup.select_one(".unified-forecast-mark")
    assert mark.text == "○"
    assert mark.find_parent("tr")["data-horse"] == str(first["no"])
    assert not lineup.select(".horse-gauge")
    assert "◎なし" in lineup.select_one(".horse-gauge-legend").text
    assert len(lineup.select("tbody tr[data-horse]")) == len(view)


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_mark_display_and_horse_number_default_are_consistent(mode):
    from core.unified_marks_shadow import annotate_lineup
    from core.game_race_ui import recovery_rows
    _, _, info, view = field(mode, 8)
    packet = dict(status="shadow", axis_selected=False, rows=[
        dict(no=view[i]["no"],name=view[i]["name"],mark=mark,reasons=[])
        for i,mark in [(6,"○"),(3,"▲"),(5,"△"),(1,"△"),(4,"☆")]])
    annotated = annotate_lineup(view, packet)
    doc = BeautifulSoup(document(annotated, info["race_id"]), "html.parser")
    lineup = doc.select_one("#lineup-workspace")
    order = sorted((str(h["no"]) for h in view), key=int)
    assert [r["data-horse"] for r in lineup.select("tbody tr[data-horse]")] == order
    assert [str(r["馬番"]) for r in recovery_rows(annotated)] == order
    assert lineup.select_one("#lineup-sort option[selected]")["value"] == "no"
    assert lineup.select_one("#lineup-sort option[value='unified_mark_order']")
    assert "本命不在" in lineup.select_one(".unified-axis-notice").text
    assert "最初に見る並び順" not in doc.select_one("#course-research-best").text
    data = json.loads(doc.select_one("#race-data").string)
    assert any(s["key"] == "unified_mark_order" for s in data["columns"])
    assert "unified_mark_order" in data["horses"][0]["values"]
    packet["rows"][0]["mark"] = "◎"
    packet["axis_selected"] = True
    assert not BeautifulSoup(document(annotate_lineup(view,packet),info["race_id"]),"html.parser").select_one(".unified-axis-notice")
    missing = annotate_lineup(view,dict(status="unavailable",rows=[]))
    doc = BeautifulSoup(document(missing,info["race_id"]),"html.parser")
    assert "未算出" in doc.select_one(".unified-axis-notice").text
    assert doc.select_one("#lineup-sort option[selected]")["value"] == "no"


def test_emergency_lineup_survives_import_error(monkeypatch):
    from core import game_race_ui
    def broken(_):
        raise ImportError("simulated stale module")
    monkeypatch.setattr(game_race_ui, "recovery_rows", broken)
    view = [
        dict(no="1", name="無印馬", ability=10, unified_mark_display={"status":"ready","mark":""}),
        dict(no="8", name="本命馬", ability=20, unified_mark_display={"status":"ready","mark":"◎"}),
        dict(no="2", name="対抗馬", ability=15, unified_mark_display={"status":"ready","mark":"○"})]
    rows = game_race_ui.safe_recovery_rows(view)
    assert [r["馬番"] for r in rows] == ["1","2","8"]
    assert [r["印"] for r in rows] == ["","○","◎"]


@pytest.mark.parametrize("mode",["jra","nar"])
def test_single_score_display_keeps_score_and_defaults_to_horse_number(mode):
    from core.unified_ai_score import annotate_view
    from core.game_race_ui import safe_recovery_rows, emergency_recovery_rows
    _, _, info, view = field(mode, 7)
    scores=[31.1,55.2,55.2,9.0,80.0,12.5,100.0]
    p={"status":"ready","rows":[{"no":int(h["no"]),"name":h["name"],"score":scores[int(h["no"])-1]} for h in view]}
    shown=annotate_view(view,p)
    shown[-1]["odds"]="取消・除外"
    # Even a saved B projection must not take the old purchase view.
    for h in shown:
        h["active_model"]="B"
    before=deepcopy(shown)
    doc=BeautifulSoup(document(shown,info["race_id"]),"html.parser")
    lineup=doc.select_one("#lineup-workspace")
    assert lineup.select_one('#lineup-sort option[selected]')["value"]=="no"
    assert lineup.select_one('#lineup-sort option[value="unified_ai_display_rank"]').text == "AI評価順"
    assert not lineup.select_one('#lineup-sort option[value="unified_ai_score"]')
    assert not lineup.select_one('#filter-column option[value="unified_ai_score"]')
    assert lineup.select_one('#lineup-direction option[selected]')["value"]=="asc"
    order=["1","2","3","4","5","6","7"]
    assert [row["data-horse"] for row in lineup.select("tbody tr[data-horse]")]==order
    assert not lineup.select(".unified-forecast-mark")
    assert not doc.select_one("#course-research-best")
    assert not {"rank","evidence_formal_rank","evidence_ai_points","evidence_base_mix"} & {x["value"] for x in lineup.select("#lineup-sort option")}
    labels = ["AI 4番手","AI 2番手","AI 3番手","AI 6番手","AI 1番手","AI 5番手","取消・除外"]
    assert not lineup.select(".horse-ai-evaluation")
    assert [x.text for x in lineup.select(".horse-status")] == ["取消・除外"]
    assert not lineup.select(".horse-gauge-track,.horse-gauge-fill,.horse-gauge-value")
    assert "AI点 80.0" not in lineup.text
    payload=json.loads(doc.select_one("#race-data").string)
    assert len(payload["horses"])==7
    values = {str(h["no"]): h["values"] for h in payload["horses"]}
    assert [values[n]["unified_ai_display_rank"] for n in order] == [4,2,3,6,1,5,None]
    assert [values[n]["unified_ai_score"] for n in order] == scores[:-1]+[None]
    assert all("SABCD</small>" not in card and "独立AI順位" not in card for card in payload["cards"])
    for fallback in (safe_recovery_rows,emergency_recovery_rows):
        rows=fallback(shown)
        assert [str(x["馬番"]) for x in rows]==order
        assert all("AI評価" not in x for x in rows)
        assert all("AI点" not in x and "印" not in x for x in rows)
    assert shown==before


def test_unified_score_missing_does_not_fall_back_to_legacy_gauge():
    from core.unified_ai_score import annotate_view
    _,_,info,view=field("nar",6)
    doc=BeautifulSoup(document(annotate_view(view,{"status":"unavailable","rows":[]}),info["race_id"]),"html.parser")
    lineup=doc.select_one("#lineup-workspace")
    assert len(lineup.select("tbody tr[data-horse]"))==6
    assert not lineup.select(".horse-ai-evaluation")
    assert not lineup.select(".horse-gauge-track,.horse-gauge-value")
    from core.game_race_ui import safe_recovery_rows, emergency_recovery_rows
    shown=annotate_view(view,{"status":"unavailable","rows":[]})
    for fallback in (safe_recovery_rows,emergency_recovery_rows):
        assert all("AI評価" not in x for x in fallback(shown))
    assert not lineup.select(".unified-forecast-mark")


def test_number_default_migrates_old_sort_only_and_preserves_new_manual_sort():
    from pathlib import Path
    import shutil, subprocess
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    path=Path(__file__).resolve().parents[1]/"core"/"game_ui_assets"/"race_comparison.js"
    script="""
const assert=require('node:assert/strict');
const {initialLineupSort,compareHorses}=require(process.argv[1]);
const specs=new Map([['no',{}],['unified_ai_display_rank',{}]]);
const layout='2026.12.14-ai-score-1';
const migrated=initialLineupSort({layoutRevision:layout,sort:'unified_ai_score',direction:'desc'},specs,layout);
assert.equal(migrated.sort,'no'); assert.equal(migrated.direction,'asc');
const fresh=initialLineupSort({},specs,layout);
assert.equal(fresh.sort,'no'); assert.equal(fresh.direction,'asc');
const manual=initialLineupSort({layoutRevision:layout,sortRevision:fresh.sortRevision,sort:'unified_ai_display_rank',direction:'asc'},specs,layout);
assert.equal(manual.sort,'unified_ai_display_rank'); assert.equal(manual.direction,'asc');
const horses=[{no:12,values:{no:12,unified_ai_display_rank:1}},{no:2,values:{no:2,unified_ai_display_rank:2}},{no:1,values:{no:1,unified_ai_display_rank:null}}];
assert.deepEqual([...horses].sort((a,b)=>compareHorses(a,b,'no','number','asc')).map(h=>h.no),[1,2,12]);
assert.deepEqual([...horses].sort((a,b)=>compareHorses(a,b,'unified_ai_display_rank','rank','asc')).map(h=>h.no),[12,2,1]);
assert.deepEqual([...horses].sort((a,b)=>compareHorses(a,b,'unified_ai_display_rank','rank','desc')).map(h=>h.no),[2,12,1]);
"""
    result=subprocess.run([node,"-e",script,str(path)],capture_output=True,text=True)
    assert result.returncode==0,result.stderr


def test_ai_evaluation_ranks_numeric_ties_and_invalid_scores():
    from core.game_race_ui import ai_evaluation_ranks, ai_evaluation_label
    scores={"12":50.0,"2":50.0,"1":20.0,"3":None,"4":float("nan"),"5":101,"6":True,"7":0}
    assert ai_evaluation_ranks(scores)=={"2":1,"12":2,"1":3,"7":4}
    assert ai_evaluation_label(None)=="AI 未算出"
    assert ai_evaluation_label(1,True)=="取消・除外"


@pytest.mark.parametrize("mode,venue,win,place,rival_venue,rival", [
    ("nar", "園田", "C3二", "C2一", "園田", "C3三"),
    ("jra", "東京", "G2", "G1", "中山", "G3"),
])
def test_class_results_under_ability(mode, venue, win, place, rival_venue, rival):
    _, _, _, view = field(mode, 6)
    for horse in view:
        horse["explorer_facts"]["saved_class_history"] = []
        runs = horse["explorer_facts"]["runs"]
        for run in runs:
            run.update(venue=venue, finish="7着")
        if str(horse["no"]) == "6":
            runs[0].update(class_raw=place, finish="3着")
            runs[2].update(class_raw=win, finish="1着")
        else:
            runs[2].update(venue=rival_venue, class_raw=rival, finish="1着")
    before = deepcopy(view)
    doc = BeautifulSoup(lineup_html(view), "html.parser")
    badges = doc.select(".axis-class-lead")
    assert len(badges) == 1
    notes = badges[0].parent.text
    assert f"{venue} {win} 1着" in notes and f"{venue} {place} 3着" in notes
    assert f"{place} 1着" not in notes and view == before
    other = next(h for h in view if str(h["no"]) != "6")["explorer_facts"]["runs"][2]
    other.update(venue=venue, class_raw=win)
    assert "axis-class-lead" not in lineup_html(view)
    other.update(venue="門別", class_raw="C4")
    assert "axis-class-lead" not in lineup_html(view)
    other.update(venue=venue, class_raw="未取得")
    assert "axis-class-lead" not in lineup_html(view)
    other.update(venue="門別", class_raw="C4")
    other.update(date="2026-10-22")
    assert "門別 C4 1着" not in lineup_html(view)


@pytest.mark.parametrize("kg,delta,label,expected", [
    (56, -1, "−1kg", "斤量 56kg（前走比 −1kg）"),
    (55.5, 0.5, "+0.5kg", "斤量 55.5kg（前走比 +0.5kg）"),
    (57, 0, "±0kg", "斤量 57kg（前走比 ±0kg）"),
    (54, None, None, "斤量 54kg（前走比 未取得）"),
    (None, None, None, "斤量未取得"),
])
def test_jockey_weight_between_rate_and_change(kg, delta, label, expected):
    from core.race_explorer_ui import _cell
    cells = dict(jockey="今回", previous_jockey="前回", jockey_place_rate=23,
                 jockey_sample_size=100, weight=kg, weight_delta=delta, weight_delta_label=label)
    doc = BeautifulSoup(_cell({}, cells, "jockey"), "html.parser")
    assert doc.select_one(".jockey-stat + .jockey-weight").text == expected
    assert doc.select_one(".jockey-weight + .jockey-transition").text == "前回 → 今回"


def test_partial_left_turn_is_not_a_career_total():
    from core.career_condition_records import VERSION, display_cells, summarize
    from core.race_explorer_ui import _stacked_condition_html
    current = dict(venue="川崎", surface="ダ", distance=1500)
    runs = [dict(date=d, venue=v, finish=f, surface=s, distance=1500)
            for d,v,f,s in [("2026-12-17","川崎",1,"ダ"), ("2026-12-12","川崎",2,"ダ"),
                            ("2026-12-07","船橋",3,"ダ"), ("2026-12-06","園田",1,"ダ"),
                            ("2026-12-05","東京",1,"芝"), ("2026-12-04","浦和","取消","ダ")]]
    counts = dict(record_venue=[0,1,0,9], record_venue_distance=[0,1,0,1])
    h = dict(no="2", name="テスト", mode="nar", race_context=dict(date="2026-12-17"),
             explorer_facts=dict(current_condition=current, runs=runs, saved_class_history=[runs[2]]),
             career_condition_records=dict(current=current, scope="通算", version=VERSION,
                                           name="テスト", cutoff="2026-12-17", counts=counts))
    cells = display_cells(h)
    assert cells["record_turn"] is None
    partial_cell = BeautifulSoup(_stacked_condition_html(h,cells), "html.parser").select_one(".turn-partial")
    assert partial_cell.text == "0-1-1-9 ※"
    assert partial_cell.select_one("sup.record-incomplete").text == "※"
    assert "通算は未確定" in partial_cell["title"]
    partial = {}
    rows = [dict(venue="川崎",surface="ダ",distance=1500,finish=2),
            dict(venue="東京",surface=None,distance=1600,finish=1)]
    assert "record_turn" not in summarize(rows,current,partial=partial)
    assert partial == {"partial_turn":[0,1,0,0]}
    h["career_condition_records"].update(partial)
    assert "0-1-0-0 ※" in BeautifulSoup(_stacked_condition_html(h,display_cells(h)), "html.parser").text
    counts["record_turn"] = [1,2,3,9]
    html = _stacked_condition_html(h,display_cells(h))
    assert "1-2-3-9" in html and "※" not in html


def test_turn_partial_excludes_mixed_venues_and_straight_course():
    from core.career_condition_records import partial_turn
    cur = dict(venue="新潟", surface="芝", distance=1600)
    h = dict(mode="jra", race_context=dict(date="2026-12-17"),
             explorer_facts=dict(current_condition=cur, runs=[
                 dict(venue="新潟",surface="芝",distance=1000,date="2026-12-02",finish=1),
                 dict(venue="盛岡",surface="芝",distance=1600,date="2026-12-03",finish=2)]))
    assert partial_turn(h) is None


def test_axis_panel_is_independent_and_collapsed():
    _, _, _, view = field('nar', 6)
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, '202610220101', compact=True), 'html.parser')
    panel = doc.select_one('#axis-panel')
    launch = doc.select_one('#lineup-workspace .lineup-view-tabs #axis-launch')
    assert launch['aria-controls'] == panel['id'] and launch['aria-expanded'] == 'false'
    assert launch.find_previous_sibling('details').select_one('#lineup-view-all')['value'] == 'all'
    assert panel.find_previous_sibling().get('class') == ['lineup-control-panel']
    assert not panel.has_attr('open')
    assert panel.select_one('.ax-swap') is not None
    assert not panel.select('[data-user-check], [name=lineup-view]')
    assert len(json.loads(panel['data-source'])['rows']) == 6
    assert doc.select_one('#lineup-view-compact-basic').has_attr('checked')
    assert len(doc.select('#lineup-workspace [data-user-check]')) == 6
    assert view == before


def test_axis_legacy_jra_date_requires_agreement():
    from core.axis_panel import confirmed_jra_gap
    run = dict(label='前走', race_id='202604030305', race_date='2026-03-03',
               previous_date='08/29', racecourse='新潟', position=11)
    ctx = dict(race_date='2026-12-17')
    source = dict(_past_runs=[run], _days_since_last=110)
    assert confirmed_jra_gap(source, ctx) == ('2026-08-29', 110)
    assert confirmed_jra_gap(dict(source, _days_since_last=109), ctx) is None
    for bad in (dict(position='取消'), dict(racecourse='東京'), dict(previous_date='')):
        assert confirmed_jra_gap(dict(source, _past_runs=[dict(run, **bad)]), ctx) is None


def test_four_axis_condition_evidence_is_not_a_score():
    from core.axis_panel import evidence
    row = dict(record_venue_distance="0-1-1-0（通算）", corner=4,
               running_late_count=2, running_late_n=2)
    assert evidence(row, 0)['match'] is True
    assert evidence(dict(row, running_late_count=1),0)['match'] is True
    assert evidence(dict(row, running_late_count=None),0)['match'] is None
    assert evidence(dict(row, corner=None),0)['match'] is None
    assert evidence(dict(row, record_venue_distance="0-1-1-0（一部）"),0)['match'] is None
    assert evidence(dict(row, record_venue_distance="1-0-0-0（通算）"),0)['match'] is False
    assert evidence(dict(row, corner=5),0)['match'] is False
    assert evidence(dict(row, running_late_count=0),0)['match'] is False
    assert '★同条件2位' in evidence(dict(row,star=13,star_rank=2),4)['materials']


def test_layered_rank_rejects_wrong_roster_and_bad_checksum():
    from core.axis_model.display import attach, digest, for_display, identity, KEY
    race = dict(race_id='202650121701', date='2026-12-17', race_mode='nar')
    view = [dict(no='1',name='馬A'),dict(no='2',name='馬B')]
    packet = dict(**identity(race), kind='new_reference', rows=[['1','馬A',2],['2','馬B',1]])
    packet['sha256'] = digest(packet)
    race[KEY] = packet
    assert attach(view,for_display(race,{}))[0]['axis_layer'] == 2
    assert 'axis_layer' not in view[0]
    packet['rows'][1][1] = '馬C'
    assert for_display(race,{}) is None
    assert attach(view,packet) is view


def test_layered_lookup_only_after_history_cutoff():
    from core.axis_model.inputs import agari_lookup, ts
    with pytest.raises(ValueError):
        agari_lookup(ts("2026-11-25"),"2026-12-02")
    assert agari_lookup(ts("2026-12-16"),"2026-12-17").get(("0","未登録")) is None


def test_pickup_facts_thresholds_and_missing_data():
    from core.axis_panel import pickup_facts

    row = dict(star=0, star_rank=2, corner=4, run_latest_finish="3着",
               running_late_n=2, rest_days=69, nar_body_weight=514,
               nar_body_weight_min=470, nar_body_weight_max=500,
               nar_body_weight_paired_count=2)
    assert pickup_facts(row, 3)["star"] is None
    assert pickup_facts(row, 4) == dict(star=2, corner=4, last="3着", checks=["連対時の範囲から14kg外（上限比 +14kg）"])
    row.update(rest_days=70, nar_body_weight=515, run_latest_finish="13着")
    facts = pickup_facts(row, 4)
    assert facts["last"] is None
    assert facts["checks"] == ["休み明け 70日", "連対時の範囲から15kg外（上限比 +15kg）"]
    assert pickup_facts({}, 0)["corner"] is None
    assert pickup_facts({}, 0)["checks"] == []
    from core.axis_panel import evidence
    assert evidence({"corner": 2}, 0)["materials"] == []


@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_no_strength_badges_in_lineup(mode):
    _, _, info, view = field(mode, 6)
    before = deepcopy(view)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    rows = doc.select("#lineup-workspace .explorer-table tbody tr[data-horse]")
    assert len(rows) == len(view)
    assert not doc.select(".runner-strengths, .runner-strength-key, .runner-strengths-pair")
    assert view == before


def test_regional_lineup_without_central_module(monkeypatch):
    import sys
    _, _, info, view = field("nar", 11)
    monkeypatch.setitem(sys.modules, "core.runner_strengths", None)
    doc = BeautifulSoup(document(view, info["race_id"]), "html.parser")
    assert len(doc.select("#lineup-workspace .explorer-table tbody tr[data-horse]")) == 11
    assert not doc.select(".runner-strengths")

def test_regional_main_table_survives_secondary_panel_failure(monkeypatch):
    from core import game_race_ui as ui
    import core.race_explorer_ui as explorer
    _, _, info, view = field("nar", 11)
    view = [dict(h, unified_ai_score_display=dict(status="ready", score=50-i)) for i,h in enumerate(view)]
    def broken(*args, **kwargs):
        raise ValueError("unavailable secondary panel")
    monkeypatch.setattr(explorer, "board_html", broken)
    session = {}
    html = ui.cached_lineup_document(session, view, info["race_id"], None, None, None, None)
    doc = BeautifulSoup(html, "html.parser")
    assert len(doc.select("#lineup-workspace .explorer-table tbody tr[data-horse]")) == 11
    assert not doc.select(".horse-ai-evaluation")
    assert doc.select_one("#lineup-sort") and doc.select_one("#race-data")
    assert "_compact_lineup_document_195" not in session


@pytest.mark.parametrize("mode", ["jra","nar"])
@pytest.mark.parametrize("kg,lo,hi,count,warn", [
    (469,470,500,2,False), (460,470,500,2,False), (459,470,500,2,True), (470,470,500,2,False), (500,470,500,2,False),
    (501,470,500,2,False), (510,470,500,2,False), (511,470,500,2,True), (514,470,500,2,True), (515,470,500,2,True),
    (501,470,500,1,False), (501,470,500,0,False), (None,470,500,2,False),
    (501,None,500,2,False), (501,500,470,2,False),
    (511,470,500,None,True), (501,500,500,None,False), (511,500,500,2,True),
])
def test_ver11_weight_warning_same_in_all_horses_and_pickup(mode, kg, lo, hi, count, warn):
    from core.decision_evidence import body_range_warning
    from core.axis_panel import pickup_facts
    from core.lineup_four_axes import compare
    from core.race_display_highlights import highlight
    key = mode + "_body_weight"
    row = {key:kg, key+"_min":lo, key+"_max":hi, key+"_paired_count":count}
    warning = body_range_warning(row,key)
    assert bool(warning) is warn
    _, notes = compare({"1":row})
    assert ("axis-watch" in notes["1"]) is warn
    assert bool(pickup_facts(row,4)["checks"]) is warn
    assert (highlight({"mode":mode},row,key)[0]=="focus-risk") is warn
    if warn:
        assert warning in notes["1"]
        assert pickup_facts(row,4)["checks"] == [warning]
    assert not body_range_warning(dict(row,withdrawn=True),key)


@pytest.mark.parametrize("mode",["jra","nar"])
def test_ver11_tabs_and_weight_warning_html(mode):
    _,_,info,view=field(mode,6)
    from core.unified_ai_score import annotate_view
    shown=annotate_view(view,{"status":"ready","rows":[{"no":int(h["no"]),"name":h["name"],"score":70-int(h["no"])} for h in view]})
    shown[0][mode+"_body_weight_research"]={"current_kg":511,"change_kg":0,"paired_min_kg":470,"paired_max_kg":500,"paired_count":2}
    before=deepcopy(shown)
    doc=BeautifulSoup(document(shown,info["race_id"]),"html.parser")
    assert doc.select_one("#lineup-view-course") and doc.select_one("#lineup-view-distance")
    assert bool(doc.select_one("#lineup-view-training")) == (mode=="jra")
    assert not doc.select(".horse-ai-evaluation")
    cell=doc.select_one(f'tr[data-horse="1"] td.col-{mode}_body_weight')
    assert "focus-risk" in cell["class"]
    assert "11kg外" in cell["title"]
    assert "11kg外" in cell.select_one(".body-range-warning").text
    assert all(not e.has_attr("open") for e in doc.select(".lineup-explanation"))
    data=json.loads(doc.select_one("#axis-panel")["data-source"])
    assert "連対時の範囲から11kg外（上限比 +11kg）" in data["rows"][0]["pick"]["checks"]
    assert data["rows"][0]["ai"] == 1
    assert shown==before

def test_compact_tabs_display_existing_odds_and_probabilities_without_model_changes():
    from core.prestart_display import KEY, PLACE_KEY
    _,_,info,view=field('jra',5)
    view[0][KEY]=0.12345
    view[0][PLACE_KEY]=456
    view[0]['training_short']='B 態勢整う'
    view[0]['training_full']='B 態勢整う｜86.6(18.1)'
    view[0]['stable']='○'
    view[0]['explorer_facts']['stable_comment_raw']='調整良好'
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True),'html.parser')
    assert view==before
    panes=doc.select('#compact-lineup [data-compact-pane]')
    assert len(panes)==8
    first=panes[0]
    assert first['data-compact-pane']=='compact-basic' and not first.has_attr('hidden')
    assert [th.get_text(strip=True).removesuffix('↕').strip() for th in first.select('thead th')]==['枠','馬番','馬名','馬体重','騎手','単複オッズ','脚質','短評','純能力','1着率3着内率']
    for pane in panes:
        assert [r['data-compact-no'] for r in pane.select('tbody tr')]==['1','2','3','4','5']
        odds_index=5 if pane is first else 4
        assert '単複オッズ' in pane.select('thead th')[odds_index].text
        if pane is first:
            assert not pane.select('.compact-rest')
            assert pane.select_one('.compact-weight-rest')
            assert '想定4角' in pane.select_one('.compact-style-position').text
            assert pane.select_one('.compact-current-weight')
        else:
            assert '想定4角' in pane.select_one('.compact-rest').text
        assert '単 ' in pane.select_one(f'tbody tr td:nth-child({odds_index+1})').text
        assert pane.select_one('[data-compact-check]') and pane.select_one('[data-compact-open]')
        assert pane.select_one('tbody tr td:nth-child(1) .compact-frame').text=='2'
        assert pane.select_one('tbody tr td:nth-child(2)').text=='1'
        assert pane.select_one(f'tbody tr td:nth-child({odds_index}) .compact-jockey')
    assert doc.select_one('#matchup-panel .matchup-odds') is not None
    assert len(first.select('.compact-gauge'))>=2
    assert '12.3%' in first.text and '45.6%' in first.text
    training=doc.select_one('[data-compact-pane="compact-training"]')
    assert 'B 態勢整う' in training.text and '86.6' not in training.text
    assert '○' in training.text and '調整良好' in training.text
    payload=json.loads(doc.select_one('#race-data').string)
    assert '86.6' in payload['compact_cards'][0]
    assert '近走実績（最大5走・取得済み）' in payload['compact_cards'][0]
    assert payload['horses'][0]['values']['compact_win']==12.345
    assert payload['horses'][0]['values']['compact_top3']==45.6


def test_compact_condition_symbol_and_history_are_evidence_only():
    from core.race_compact_ui import condition_mark, history, probability_projection
    h={'no':'1','race_context':{'race_date':'2026-12-24','race_data':'ダ1400m 右'},
       'explorer_facts':{'current_condition':{'venue':'水沢','current_turn':'右','surface':'ダ','distance':1400}}}
    r={'venue':'水沢','surface':'ダ','distance':'1400m','turn':'右'}
    assert condition_mark(h,r)=='★'
    assert condition_mark(h,dict(r,venue='大井'))=='☆'
    assert condition_mark(h,dict(r,venue='盛岡',turn='左'))==''
    assert condition_mark(h,dict(r,surface='芝'))==''
    assert condition_mark(h,dict(r,distance='1300m'))==''
    all_runs=[dict(r,date=f'2026-12-{day:02}',finish='2着') for day in (1,2,3,4,5,6,24)]
    h['explorer_facts']['saved_class_history']=all_runs
    assert [r['date'] for r in history(h)]==['2026-12-06','2026-12-05','2026-12-04','2026-12-03','2026-12-02']
    source={'1':{'ability':10,'withdrawn':True}}
    schema,cells=probability_projection([dict(h,prestart_win_reference=.4,prestart_top3_tenths=800)],[],source)
    assert cells['1']['compact_win'] is None and cells['1']['compact_top3'] is None
    assert source=={'1':{'ability':10,'withdrawn':True}}


def test_compact_paper_colors_and_fit_rows_use_saved_rank_and_records():
    from core.race_compact_ui import gauge_color, fit_records, condition_detail, identity
    assert [gauge_color(x) for x in [1,3,4,6,7,9,10,None]]==[
        'gauge-red','gauge-red','gauge-orange','gauge-orange','gauge-blue','gauge-blue','gauge-gray','gauge-gray']
    _,_,_,view=field('nar',3)
    h=view[0]
    row={'frame':3,'no':1,'jockey':'保存騎手','record_venue':'3-5-6-36（通算）',
         'record_distance':'2-3-4-10（通算）','record_venue_distance':'2-3-4-10（通算）',
         'record_turn':'3-7-6-37（通算）','condition_turn':'右'}
    before=deepcopy((h,row))
    fit=BeautifulSoup(fit_records(h,row),'html.parser')
    lines=fit.select('.compact-fit-line')
    assert len(lines)==4
    assert '3-5-6-36' in lines[0].b.text and '2-3-4-10' in lines[1].b.text
    assert '3-7-6-37' in lines[-1].b.text
    assert fit.select_one('.compact-fit-note')
    detail=BeautifulSoup(condition_detail(h,row),'html.parser')
    assert '28%' in detail.select_one('.compact-condition-detail').text
    assert (h,row)==before

def test_ver14_recent_star_max_and_history_presentation():
    from core.race_compact_ui import probability_projection, _history_table
    h={'no':'1','race_context':{'race_date':'2026-12-24','race_data':'ダ1400m 右'},
       'explorer_facts':{'current_condition':{'venue':'水沢','surface':'ダ','distance':1400}}}
    base={'venue':'水沢','surface':'ダ','distance':'1400m','turn':'右','finish':'2着'}
    runs=[dict(base,date=f'2026-12-{d:02}',label=label) for d,label in [(21,'前走'),(15,'2走前'),(11,'3走前')]]
    runs[1]['venue']='大井'  # ☆, not eligible even if higher
    h['explorer_facts']['runs']=runs
    h['explorer_facts']['saved_class_history']=[dict(base,date='2026-12-05'),dict(base,date='2026-12-01')]
    before=deepcopy(h)
    _,cells=probability_projection([h],[],{'1':{'run_old':-3,'run_middle':99,'run_latest':-2}})
    assert cells['1']['compact_recent_star_max']==-2
    _,cells=probability_projection([h],[],{'1':{'run_middle':99}})
    assert cells['1']['compact_recent_star_max'] is None
    html=BeautifulSoup(_history_table(h),'html.parser')
    assert [r.td.text for r in html.select('tbody tr')]==['12-01','12-05','12-11','12-15','12-21']
    assert h==before


def test_v17_race_banner_uses_verified_facts_and_labels_forecast():
    from core.race_compact_ui import display_race_pace, race_banner
    context={'race_id':'202607040601','racecourse':'中京','race_name':'2歳未勝利','distance_label':'ダ1800m',
             'race_date':'2026-12-20','race_data':'09:40発走 / ダ1800m 左 / 予報 稍 / 直線：弱横風','going':''}
    h={'race_context':context,'compact_banner_pace':'H'}
    before=deepcopy(h)
    html=BeautifulSoup(race_banner([h]),'html.parser')
    assert '中京 1R 2歳未勝利' in html.strong.text
    assert html.select_one('.compact-banner-distance').text=='ダ1800m'
    facts={x.span.text:x.b.text for x in html.select('.compact-banner-meta small')}
    assert facts=={'開催日':'2026-12-20','発走':'09:40','馬場予報':'稍重','想定ペース':'H（ハイ）'}
    h2={'race_context':dict(context,going='良',post_time='13:05')}
    facts2={x.span.text:x.b.text for x in BeautifulSoup(race_banner([h2]),'html.parser').select('.compact-banner-meta small')}
    assert facts2['馬場状態']=='良' and facts2['発走']=='13:05' and facts2['想定ペース']=='未取得'
    h3={'race_context':dict(context,going='',race_data='15:15発走 / ダ1300m (右) / 馬場:−')}
    facts3={x.span.text:x.b.text for x in BeautifulSoup(race_banner([h3]),'html.parser').select('.compact-banner-meta small')}
    assert facts3['馬場状態']=='未取得' and facts3['発走']=='15:15'
    assert display_race_pace({}, {'pace_prediction':'M'}, [])=='M'
    assert display_race_pace({},None,[{'netkeiba_pace':'H'},{'netkeiba_pace':'S'}]) is None
    assert display_race_pace({'netkeiba_pace':'S'},None,[{'netkeiba_pace':'S'}])=='S'
    assert h==before

def test_compact_recent_margin_relation_use_existing_verified_cells():
    from core.race_compact_ui import recent_box
    h={'no':'1','race_context':{'race_date':'2026-12-24'},'explorer_facts':{'runs':[
        {'label':'3走前','date':'2026-12-01','finish':'1着','venue':'名古屋'},
        {'label':'2走前','date':'2026-12-08','finish':'2着','venue':'名古屋'},
        {'label':'前走','date':'2026-12-15','finish':'5着','venue':'名古屋'}]}}
    for key,label,finish,margin,klass,relation,kind in (
        ('run_old','3走前','1着','-0.1','C13','下位','lower'),
        ('run_middle','2走前','2着','+0.3','C12','同級','same'),
        ('run_latest','前走','5着','+1.2','C11','上位','higher')):
        row={key:30,key+'_finish':finish,key+'_margin':margin,key+'_class':klass,key+'_relation':relation}
        before=deepcopy((h,row))
        doc=BeautifulSoup(recent_box(h,row,key,label),'html.parser')
        assert doc.select_one('.compact-finish').get_text(strip=True)==finish+'('+margin+')'
        assert doc.select_one('.compact-class-relation.class-relation-'+kind).text==relation
        assert klass in doc.select_one('.compact-class').text
        assert (h,row)==before
    row={'run_latest':18,'run_latest_finish':'5着','run_latest_margin':'-0.3','run_latest_class':None,'run_latest_relation':'上位'}
    doc=BeautifulSoup(recent_box(h,row,'run_latest','前走'),'html.parser')
    assert not doc.select('.run-finish-margin,.compact-class-relation')

def test_running_style_boxes_shared_with_legacy():
    from core.race_explorer_ui import running_style_squares
    for style,key in [('逃げ','逃'),('先行','先'),('差し','差'),('追込','追'),(None,None)]:
        actual,html=running_style_squares(style)
        soup=BeautifulSoup(html,'html.parser')
        assert actual==key
        assert [x.text for x in soup.select('.running-style-square')]==list('逃先差追')
        assert [x.text for x in soup.select('.running-style-square-active')]==([key] if key else [])


@pytest.mark.parametrize('prefix',['nar_body_weight','jra_body_weight'])
def test_compact_body_color_independent_of_existing_red_warning_and_detail(prefix):
    from core.race_compact_ui import body_info
    from core.decision_evidence import body_range_label
    for current,delta,low,high,count,inside,large,warning in (
        (434,-1,429,436,2,True,False,False),
        (434,10,429,436,2,True,True,False),
        (434,-10,429,436,2,True,True,False),
        (439,9,429,436,2,False,False,False),
        (446,0,429,436,2,False,False,False),
        (447,-10,429,436,2,False,True,True),
        (428,10,428,428,1,False,True,False),
        (428,0,428,428,None,False,False,False),
        (434,12,None,None,0,False,True,False),
        (None,12,429,436,2,False,False,False)):
        row={prefix:current,prefix+'_change':delta,prefix+'_min':low,prefix+'_max':high,
             prefix+'_paired_count':count,prefix+'_paired_scope':'取得元の連対時実績',
             'body_range_status':body_range_label(current,low,high,count)}
        before=deepcopy(row)
        doc=BeautifulSoup(body_info(row,prefix,table=True),'html.parser')
        assert bool(doc.select('.compact-weight-good'))==inside
        assert bool(doc.select('.compact-weight-delta-large'))==large
        assert bool(doc.select('.compact-warning'))==warning
        assert '取得元' not in doc.text and '連対時範囲内' not in doc.text
        assert ('参考' in doc.text)==(low is not None and (count==1 or count is None and low==high))
        assert '取得元' in BeautifulSoup(body_info(row,prefix),'html.parser').text
        assert row==before


def test_compact_class_history_preserves_fields_and_aligns_runs():
    from core.race_compact_ui import compact_prior_class
    row={'prior_class_context':'中央から地方転入／前走 名古屋 C13 2着/12頭／2走前 名古屋 C11 7着／3走前 東京・中央 未勝利 3着/16頭'}
    before=deepcopy(row)
    html=BeautifulSoup(compact_prior_class(row),'html.parser')
    assert html.select_one('.compact-prior-note').text=='中央から地方転入'
    assert [x.span.text for x in html.select('.compact-prior-row')]==['前走','2走前','3走前']
    assert [x.b.text for x in html.select('.compact-prior-row')]==['名古屋 C13','名古屋 C11','東京・中央 未勝利']
    assert [x.text for x in html.select('.compact-prior-finish')]==['2着/12頭','7着','3着/16頭']
    assert [x.text for x in html.select('.compact-prior-top')]==['2着/12頭','3着/16頭']
    assert row==before


@pytest.mark.parametrize('rank,field,expected',[(1,12,'first'),(2,12,'second'),(3,12,'third'),(4,12,None),(None,12,None),(1,0,None),(3,2,None)])
def test_compact_recent_late_rank_highlights_only_valid_top3(rank,field,expected):
    from core.race_compact_ui import recent_box
    r={'label':'前走','date':'2026-12-15','venue':'名古屋','finish':'2着',
       'past_late3f_seconds':40.2,'past_late3f_rank':rank,'past_late3f_field':field}
    h={'race_context':{'race_date':'2026-12-24'},'explorer_facts':{'runs':[r]}}
    row={'run_latest':30,'run_latest_finish':'2着'}
    before=deepcopy((h,row))
    html=BeautifulSoup(recent_box(h,row,'run_latest','前走'),'html.parser')
    highlighted=html.select_one('.compact-late-rank')
    assert bool(highlighted)==bool(expected)
    if expected:
        assert 'compact-late-'+expected in highlighted['class']
        assert highlighted.text.strip()==f'({rank}/{field})'
    assert '上り 40.2' in html.text
    assert (h,row)==before


def test_compact_class_summary_excludes_explanatory_prose():
    _,_,info,view=field('nar',3)
    soup=BeautifulSoup(document(view,info['race_id']),'html.parser')
    cells=soup.select('[data-compact-pane="compact-class"] tbody tr td.compact-cell-5')
    assert len(cells)==3
    assert all('前走' in c.text and '同級確認' not in c.text and '判定不可' not in c.text for c in cells)

@pytest.mark.parametrize('mode',['nar','jra'])
def test_basic_name_weight_and_style_position_and_probability_pair(mode):
    from core.prestart_display import KEY,PLACE_KEY
    _,_,info,view=field(mode,3)
    view[0][mode+'_body_weight_research']={'current_kg':434,'change_kg':-10,'paired_min_kg':429,'paired_max_kg':436,'paired_count':2}
    view[0].setdefault('explorer_facts',{}).setdefault('metrics',{}).update(style='先',corner=1)
    view[0].setdefault('final_metrics',{}).update(style='先',corner=1)
    view[0][KEY]=.12345
    view[0][PLACE_KEY]=456
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True),'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    row=basic.select_one('tbody tr')
    assert row.select_one('.compact-cell-3 .compact-current-weight .compact-weight-good').text=='434kg'
    assert row.select_one('.compact-cell-3 .compact-current-weight .compact-weight-delta-large').text=='（-10）'
    assert not row.select('.compact-rest')
    assert row.select_one('.compact-weight-rest')
    assert row.select_one('.running-style-square-active').text=='先'
    assert row.select_one('.compact-style-position').text=='想定4角 1番手'
    assert [x['data-compact-sort'] for x in basic.select('.compact-prob-heading button')]==['compact_win','compact_top3']
    labels=[r.span.text for r in row.select('.compact-prob-row')]
    assert labels==['1着','3着内']
    assert [r.b.text for r in row.select('.compact-prob-row')]==['12.3%','45.6%']
    assert len(row.select(':scope > td'))==10
    assert not doc.select_one('[data-compact-pane="compact-recent"]').select('.compact-current-weight')
    assert view==before

def test_short_comments_prioritize_verified_class_and_condition_and_never_mutate():
    from core.race_compact_ui import short_comment_labels,short_comment
    h={'mode':'nar','race_context':{'race_date':'2026-12-24'}}
    row={'recent_class_results':[
         {'date':'2026-12-25','relation':'上位','finish':1,'class_label':'B1'},
         {'date':'2026-12-20','relation':'下位','finish':1,'class_label':'C3'},
         {'date':'2026-12-15','relation':'同級','finish':2,'class_label':'C2','venue':'名古屋'},
         {'date':'2026-12-10','relation':'上位','finish':3,'class_label':'C1','venue':'名古屋'},
         {'date':'2026-12-03','relation':'比較不能','finish':1,'class_label':'B1'}],
         'exact_condition_label':'同場同距離好走あり','exact_condition_note':'前走・同条件1着',
         'jockey':'保存騎手','jockey_place_rate':38,'jockey_sample_size':100}
    h['candidate_evidence']={'audit':{'jockey':{'absolute':True,'current_jockey_name':'保存騎手'}}}
    before=deepcopy((h,row))
    labels=short_comment_labels(h,row)
    assert [x[1].strip() for x in labels]==['同級2着','★同条件1着']
    assert len(BeautifulSoup(short_comment(h,row),'html.parser').select('.compact-comment'))==2
    assert short_comment_labels(h,dict(row,withdrawn=True))==[]
    assert (h,row)==before


def test_short_comments_career_counts_jockey_and_running_gate_missing():
    from core.race_compact_ui import short_comment_labels
    h={'mode':'jra','race_context':{'race_date':'2026-12-24'},'explorer_facts':{'runs':[
        {'label':'前走','date':'2026-12-20','finish':'4着','past_late3f_seconds':35.3,'past_late3f_rank':2,'past_late3f_field':12},
        {'label':'2走前','date':'2026-12-10','finish':'6着','past_late3f_seconds':35.4,'past_late3f_rank':3,'past_late3f_field':12},
        {'label':'3走前','date':'2026-11-28','finish':'5着','past_late3f_seconds':36.1,'past_late3f_rank':6,'past_late3f_field':12}]},
        'candidate_evidence':{'audit':{'jockey':{'absolute':True,'current_jockey_name':'保存騎手'}}}}
    row={'jockey':'保存騎手','jockey_place_rate':33,'jockey_sample_size':30}
    assert [x[1].strip() for x in short_comment_labels(h,row)]==['騎手複勝33%','末脚 2/3']
    assert [x[1].strip() for x in short_comment_labels(h,dict(row,jockey='別騎手'))]==['末脚 2/3']
    assert [x[1].strip() for x in short_comment_labels(h,dict(row,jockey_sample_size=19))]==['末脚 2/3']
    assert [x[1].strip() for x in short_comment_labels(h,dict(row,exact_condition_label='同場同距離好走あり',exact_condition_note='通算・3着内4/7回'))]==['★同条件3着以内57%','騎手複勝33%']
    h['explorer_facts']['runs'][1]['past_late3f_rank']=None
    assert short_comment_labels(h,{})==[]

@pytest.mark.parametrize('value,kind',[('1着','first'),('2','second'),('3着/12頭','third'),('4着',None),('取消',None),(None,None)])
def test_finish_rank_colors_only_first_three(value,kind):
    from core.race_compact_ui import finish_rank_html
    html=BeautifulSoup(finish_rank_html(value),'html.parser')
    tag=html.select_one('.compact-finish-rank')
    assert bool(tag)==bool(kind)
    if kind:
        assert 'compact-finish-'+kind in tag['class']
        assert tag.text==value

def test_compact_identity_age_has_own_nonwrapping_badge():
    from core.race_compact_ui import identity
    h={'no':'1','name':'クリノゴージャス','mode':'nar'}
    row={'age':'牝3','rest_label':'中1週','rest_days':14}
    doc=BeautifulSoup(identity(h,row,basic=True),'html.parser')
    assert doc.select_one('.compact-name-text').text=='クリノゴージャス'
    assert doc.select_one('.compact-name > .compact-age').text=='牝3'
    assert not doc.select('.compact-rest')
    other=BeautifulSoup(identity(h,row),'html.parser')
    assert '中1週（14日）' in other.select_one('.compact-rest').text


def test_streamlined_dashboard_tabs_and_pickup_keep_saved_evidence():
    _,_,info,view=field('jra',6)
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    workspace=doc.select_one('#lineup-workspace')
    assert workspace['data-streamlined']=='true'
    assert [x['value'] for x in workspace.select('input[name=lineup-view]')]==[
        'compact-basic','compact-fit','compact-recent','compact-class','compact-body',
        'compact-jockey','compact-matchup','compact-flow','compact-training']
    assert not workspace.select('.compact-legacy-tabs')
    assert workspace.select_one('#axis-launch').text=='注目馬ピックアップ ▾'
    panel=doc.select_one('#axis-panel')
    assert panel.select_one('.ax-research').has_attr('hidden')
    assert panel.select_one('.ax-pick-cards') and panel.select_one('.ax-swap')
    payload=json.loads(panel['data-source'])
    assert payload['streamlined'] is True and len(payload['rows'])==6
    assert all('compact' in r for r in payload['rows'])
    assert workspace.select_one('#lineup-filter option[value=pickup]')
    assert len(workspace.select('.flow-step'))==3
    assert len(workspace.select('.flow-stat'))==6
    assert view==before
    # Training is again accessible in the central dashboard and horse detail.
    assert doc.select_one('[data-compact-pane=compact-training]')


def test_average_and_maximum_gauges_rank_independently_for_active_field():
    from core.race_compact_ui import tables, probability_projection
    _,_,info,view=field('nar',11)
    _,cells=probability_projection(view,*live_projection(view,columns(view),comparison_records(view,career=True)))
    for i in range(1,12):
        cells[str(i)].update(average=100-i,maximum=i)
    cells['11']['withdrawn']=True
    cells['10']['average']=None
    cells['4']['average']=cells['3']['average']
    doc=BeautifulSoup(tables(view,cells),'html.parser')
    def colors(no):
        return [next(c for c in x['class'] if c.startswith('gauge-'))
                for x in doc.select(f'[data-compact-pane=compact-recent] tr[data-compact-no="{no}"] td:last-child .compact-track i')]
    assert colors(1)==['gauge-red','gauge-gray']
    assert colors(4)==['gauge-red','gauge-blue']
    assert colors(6)==['gauge-orange','gauge-orange']
    assert colors(10)==['gauge-red']
    assert colors(11)==[]


@pytest.mark.parametrize('mode', ['jra', 'nar'])
def test_dashboard_identity_shows_all_verified_training_grades_d_only_red(mode):
    _,_,info,view=field(mode,5)
    for h,grade in zip(view,['A','B','C','D',None]):
        h['training']=grade
        h['explorer_facts']['training']=grade
        h['candidate_evidence']={'minus':['調教'+grade] if grade in ('C','D') else [],'audit':{}}
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    pane=doc.select_one('[data-compact-pane="compact-basic"]')
    grades=pane.select('.compact-training-grade')
    assert bool(doc.select_one('#lineup-view-compact-training'))==(mode=='jra')
    assert bool(doc.select_one('[data-compact-pane="compact-training"]'))==(mode=='jra')
    if mode=='jra':
        training=doc.select_one('[data-compact-pane="compact-training"]')
        assert len(training.select('tbody tr'))==5
        assert [n.text for n in training.select('b.compact-training-grade.compact-warning')]==['D']
    if mode=='jra':
        assert [x.text for x in grades]==['調教A','調教B','調教C','調教D','調教 —']
        assert [x.text for x in pane.select('.compact-training-grade.compact-warning')]==['調教D']
        assert [x.text for x in pane.select('.compact-warning') if x.text.startswith('調教')]==['調教D']
        for name in ('compact-recent','compact-fit','compact-flow'):
            assert len(doc.select(f'[data-compact-pane="{name}"] .compact-training-grade'))==5
    else:
        assert not grades
    assert view==before


@pytest.mark.parametrize('mode',['jra','nar'])
@pytest.mark.parametrize('days,delta,kg,change,withdrawn,expected',[
    (70,2,451,10,False,(True,True,True,True)),
    (69,1.5,450,9,False,(False,False,False,False)),
    (78,3,429,-10,False,(True,True,False,True)),
    (78,3,411,-10,False,(True,True,True,True)),
    (78,3,451,10,True,(False,False,False,False)),
    (None,None,None,None,False,(False,False,False,False)),
])
def test_compact_warnings_follow_their_values(mode,days,delta,kg,change,withdrawn,expected):
    from core.race_compact_ui import identity, basic_weight, jockey_identity, body_info
    from core.decision_evidence import comparison_warnings
    h={'no':1,'name':'馬1','mode':mode}
    key=mode+'_body_weight'
    row={'training':'C' if mode=='jra' else None,'weight':55,'weight_delta':delta,
         'rest_days':days,'rest_label':'約2か月' if days else None,'jockey':'騎手',
         key:kg,key+'_min':422,key+'_max':440,key+'_paired_count':2,key+'_change':change,'withdrawn':withdrawn,
         'existing_negative_evidence':['展開：確認材料']}
    before=deepcopy(row)
    checks=comparison_warnings(row)
    name=BeautifulSoup(identity(h,row,basic=True),'html.parser')
    assert not name.select('.compact-warning') or all(w.text.startswith('展開：') for w in name.select('.compact-warning'))
    if mode=='jra':
        assert name.select_one('.compact-training-grade.compact-sub').text=='調教C'
    weight=BeautifulSoup(basic_weight(row,key),'html.parser')
    rider=BeautifulSoup(jockey_identity(h,row),'html.parser')
    rest_warning,load_warning,body_warning,large=expected
    assert bool(weight.select('.compact-weight-rest.compact-warning'))==rest_warning
    assert bool(rider.select('.compact-jockey-weight.compact-warning'))==load_warning
    assert bool(weight.select('.compact-weight-outside.compact-inline-warning'))==body_warning
    assert bool(weight.select('.compact-weight-delta-large'))==large
    other=BeautifulSoup(identity(h,row,basic=False),'html.parser')
    assert bool(other.select('.compact-rest .compact-inline-warning'))==rest_warning
    assert not other.select('.compact-warning') or all(w.text.startswith('展開：') for w in other.select('.compact-warning'))
    assert bool(BeautifulSoup(body_info(row,key,table=True),'html.parser').select('.compact-warning'))==body_warning
    assert checks==comparison_warnings(row) and row==before


@pytest.mark.parametrize('mode',['jra','nar'])
def test_auto_marks_display_only_complete_field_and_no_axis_when_disagreement(mode):
    from core.race_compact_ui import display_marks
    v=[{'no':i,'mode':mode,'axis_kind':'new_reference','axis_layer':i} for i in range(1,8)]
    probs=[31,25,15,12,9,5,3]
    c={str(i):{'unified_ai_display_rank':i,'ability':70-i,'compact_win':probs[i-1]} for i in range(1,8)}
    before=deepcopy((v,c))
    m=display_marks(v,c)
    assert [m[str(i)][0] for i in range(1,8)]==['◎','○','▲','△','△','','']
    assert [i for i in m if m[i][2]]==['6','7']
    assert (v,c)==before
    c['1']['compact_win'],c['2']['compact_win']=25,31
    m=display_marks(v,c)
    assert [m[str(i)][0] for i in range(1,8)]==['○','▲','△','△','△','','']
    c['1']['compact_win'],c['2']['compact_win']=31,25
    c['1']['ability']=0; v[0]['axis_layer'],v[6]['axis_layer']=7,1
    assert display_marks(v,c)['1'][0]=='○'
    v[0]['axis_layer'],v[6]['axis_layer']=1,7
    c['1']['ability']=None
    assert display_marks(v,c)['1'][0]=='◎'  # verified layer suffices
    c['2']['compact_win']=None
    assert display_marks(v,c)['1'][0]=='○'
    c['7']['unified_ai_display_rank']=None
    assert display_marks(v,c)=={}
    c['7']['unified_ai_display_rank']=7;c['7']['withdrawn']=True
    assert display_marks(v,c)=={}



@pytest.mark.parametrize('mode',['jra','nar'])
@pytest.mark.parametrize('days,expected',[(None,'◎'),(70,'◎'),(179,'◎'),(180,'○'),(245,'○')])
def test_auto_marks_long_layoff_caps_confidence_without_reordering(mode,days,expected):
    from core.race_compact_ui import display_marks
    v=[{'no':i,'mode':mode,'axis_kind':'new_reference','axis_layer':i} for i in range(1,8)]
    probs=[31,25,15,12,9,5,3]
    c={str(i):{'unified_ai_display_rank':i,'ability':70-i,'compact_win':probs[i-1]} for i in range(1,8)}
    c['1']['rest_days']=days
    c['2']['rest_days']=300
    before=deepcopy((v,c))
    m=display_marks(v,c)
    assert [m[str(i)][0] for i in range(1,8)]==(['◎','○','▲','△','△','',''] if expected=='◎' else ['○','▲','△','△','△','',''])
    if expected=='○':
        assert '長期休養' in m['1'][1] and str(days) in m['1'][1]
    assert [i for i in m if m[i][2]]==['6','7']
    assert (v,c)==before


def test_streamlined_mark_column_shared_between_tabs_and_matchup():
    from core.prestart_display import KEY
    _,_,info,view=field('jra',7)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True, dashboard_marks_note='印判定済み（参考）', unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    for pane in doc.select('[data-compact-pane]'):
        assert [x.get_text(strip=True) for x in pane.select('thead th')[:4]]==['枠','馬番','注目','馬名']
        assert [x.text for x in pane.select('.compact-auto-mark')]==['✓']*5+['—','—']
        assert pane.select_one('tbody tr td:nth-child(4).compact-name-cell')
    matchup=doc.select_one('#matchup-panel')
    assert [x.text for x in matchup.select('thead th')[:4]]==['枠','馬番','注目','馬名']
    assert [x.text for x in matchup.select('.compact-auto-mark')]==['✓']*5+['—','—']
    assert len(doc.select('[data-auto-star="true"]'))==2*(len(doc.select('[data-compact-pane]'))+1)
    assert not BeautifulSoup(document(view,info['race_id'],compact=True),'html.parser').select('.compact-auto-mark')
    assert view==before


def test_compact_weight_wraps_independent_badges_and_preserves_long_interval_reason():
    from core.race_compact_ui import basic_weight,identity
    row={'rest_label':'未取得（保存間隔と日付が不一致）','rest_days':None,
         'nar_body_weight':454,'nar_body_weight_change':10,
         'nar_body_weight_min':450,'nar_body_weight_max':460,'nar_body_weight_paired_count':2}
    old=deepcopy(row)
    doc=BeautifulSoup(basic_weight(row,'nar_body_weight'),'html.parser')
    assert doc.select_one('.compact-current-weight .compact-weight-kg.compact-weight-good').text=='454kg'
    assert doc.select_one('.compact-current-weight .compact-weight-delta.compact-weight-delta-large').text=='（+10）'
    label=doc.select_one('.compact-weight-rest')
    assert label.text=='間隔未取得'
    assert label['title']=='未取得（保存間隔と日付が不一致）'
    other=BeautifulSoup(identity({'no':'1','name':'馬1','mode':'nar'},row),'html.parser')
    assert other.select_one('.compact-rest-value').text=='間隔未取得'
    assert other.select_one('.compact-rest-value')['title']==label['title']
    assert old==row
    row.update(rest_days=245,rest_label='245日ぶり')
    label=BeautifulSoup(basic_weight(row,'nar_body_weight'),'html.parser').select_one('.compact-weight-rest')
    assert label.text=='245日ぶり' and 'compact-warning' in label['class']
    assert label['title']=='休み明け 245日'

@pytest.mark.parametrize('mode',['jra','nar'])
def test_streamlined_long_layoff_cap_is_shared_across_rendered_tabs(mode):
    from core.prestart_display import KEY
    rows,_,info,_=field(mode,7)
    for run,day in zip(rows[0]['_past_runs'],['2026-02-19','2026-01-19','2025-12-19']):
        run['race_date']=day
    records=prediction_table_records(rows,rows,info,mode)
    view=build_view(rows,records,rows,mode,info)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True, dashboard_marks_note='印判定済み（参考）', unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    for pane in [*doc.select('[data-compact-pane]'),doc.select_one('#matchup-panel')]:
        marks=pane.select('.compact-auto-mark')
        assert [m.text for m in marks]==['✓']*5+['—','—']
        if mode=='nar':
            assert [m['data-auto-mark-original'] for m in marks]==['○','▲','△','△','△','','']
        assert '245日' in marks[0]['title']
    assert ('180日以上の休養は注意材料' if mode=='jra' else '長期休養180日以上では最高○') in doc.text
    assert view==before


@pytest.mark.parametrize('count,expected',[(1,'1走・参考'),(None,'件数不明・参考'),(2,'2走')])
def test_body_tab_distinguishes_weight_sample_from_recent_finish_count(count,expected):
    from core.race_compact_ui import body_info
    from core.decision_evidence import body_range_label
    row=dict(nar_body_weight=453,nar_body_weight_change=11,nar_body_weight_min=427,
             nar_body_weight_max=427,nar_body_weight_paired_count=count,
             recent_paired_count=1,recent_finish_count=3,
             body_range_status=body_range_label(453,427,427,count))
    before=deepcopy(row)
    doc=BeautifulSoup(body_info(row,'nar_body_weight',table=True),'html.parser')
    assert '連対時 427〜427kg（'+expected+'）' in doc.text
    assert '近3走連対 1/3' in doc.text
    assert bool(doc.select('.compact-weight-outside'))==(count==2)
    assert doc.select_one('.compact-weight-delta-large').text=='（+11）'
    assert row==before
    row['recent_finish_count']=None
    assert '近3走連対 —' in BeautifulSoup(body_info(row,'nar_body_weight',table=True),'html.parser').text


def test_matchup_compact_race_columns_have_matching_keys_and_widths():
    from core.race_matchup_display import matrix_html
    from core.nar_verified_class_history import ROWS, verified_histories
    names={no:name for no,name,_,_ in ROWS}
    history=verified_histories("202644120212",names,"2026-12-02")
    view=[dict(no=no,name=name,mode="nar",race_context={"race_date":"2026-12-02"},
               explorer_facts={"saved_class_history":history[no]}) for no,name in names.items()]
    cells={str(no):dict(frame=1,jockey="塚本征吾",weight=55,weight_delta=3) for no in names}
    doc=BeautifulSoup(matrix_html(view,cells=cells,marks={}),"html.parser")
    table=doc.select_one('.matchup-table')
    ids=[th['data-matchup-race'] for th in table.select('th[data-matchup-race]')]
    assert ids==[c['data-matchup-col'] for c in table.select('col[data-matchup-col]')]
    assert all(ids==[td['data-matchup-col'] for td in tr.select('td[data-matchup-col]')] for tr in table.select('tbody tr'))
    assert table['data-matchup-base-width']=='575' and table['data-matchup-mobile-base']=='457'
    assert doc.select_one('#matchup-no-visible-race').has_attr('hidden')


@pytest.mark.parametrize('mode',['jra','nar'])
def test_streamlined_mark_guide_is_collapsed_and_preserves_mark_cells(mode):
    from core.prestart_display import KEY
    _,_,info,view=field(mode,7)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True, dashboard_marks_note='印判定済み（参考）', unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    guides=doc.select('#mark-reading-guide')
    assert len(guides)==1 and not guides[0].has_attr('open')
    guide=guides[0]
    if mode=='jra':
        assert guide.summary.text=='注目✓の見方・使い方'
        assert [x.text for x in guide.select('.mark-guide-symbol')]==['✓']
        for text in ('順位なしの✓','180日以上の休養','自分で付けるチェックとは別','未校正','一括更新'):
            assert text in guide.get_text()
        assert [x.text for x in doc.select('[data-compact-pane="compact-basic"] .compact-auto-mark')]==['✓']*5+['—','—']
    else:
        assert guide.summary.text=='注目✓・☆の見方・使い方'
        assert [x.text for x in guide.select('.mark-guide-symbol')]==['✓','☆']
        for text in ('長期休養180日以上では最高○','条件未達時は◎なし','上位5頭外','✓・☆は購入指示','既存のAI評価順','未校正'):
            assert text in guide.get_text()
        assert [x.text for x in doc.select('[data-compact-pane="compact-basic"] .compact-auto-mark')]==['✓']*5+['—','—']
    assert not guide.select('.compact-auto-mark')
    assert not BeautifulSoup(document(view,info['race_id'],compact=True),'html.parser').select('#mark-reading-guide')
    assert view==before


@pytest.mark.parametrize('mode,late,observed,pure,expected',[
    ('nar',2,2,55,'☆'), ('nar',2,3,55,'☆'), ('nar',3,3,55,'☆'),
    ('nar',2,2,30,''), ('nar',1,1,55,''), ('nar',1,3,55,''),
    ('nar',2,1,55,''), ('nar',2,4,55,''), ('nar',None,0,55,''),
    ('nar',2,2,None,''), ('nar',2.5,3,55,''), ('jra',2,2,55,''),
])
def test_nar_reference_star_requires_top_five_pure_and_confirmed_late(mode,late,observed,pure,expected):
    from core.race_compact_ui import display_marks,auto_mark_html
    v=[{'no':i,'mode':mode,'axis_kind':'new_reference','axis_layer':i} for i in range(1,8)]
    probs=[31,25,15,12,9,5,3]
    abilities=[70,65,60,55,50,pure,40]
    c={str(i):{'unified_ai_display_rank':i,'ability':abilities[i-1],'compact_win':probs[i-1]} for i in range(1,8)}
    c['6'].update(running_late_count=late,running_late_n=observed)
    c['3'].update(running_late_count=3,running_late_n=3)
    before=deepcopy((v,c))
    m=display_marks(v,c)
    assert [m[str(i)][0] for i in range(1,6)]==['◎','○','▲','△','△']
    assert m['6'][0]==expected
    assert m['7']==('', '既存の注目馬のみ☆表示', True)
    assert (v,c)==before
    el=BeautifulSoup(auto_mark_html(6,m),'html.parser').select_one('.compact-auto-mark')
    if expected:
        assert el.text=='☆' and 'mark-star' in el['class']
        assert el['data-auto-star']=='false' and '純能力4位' in el['title'] and f'{late}/{observed}' in el['title']
    else:
        assert el.text=='—' and el['data-auto-star']=='true'


def test_nar_reference_star_rendered_in_all_tabs_after_confirmed_late_overlay():
    from core.prestart_display import KEY
    _,_,info,view=field('nar',7)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True, dashboard_marks_note='印判定済み（参考）', unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
    # Complete, confirmed numeric pure ability values (AI6 tied with 4th).
    for i,h in enumerate(view):
        value=67 if i==5 else 70-i
        h['ability']=str(value)
        h['explorer_facts'].setdefault('metrics',{})['ability']=dict(value=value,rank=4 if i==5 else i+1)
    # Two dated, valid observed earlier-run ranks. Invalid/missing prior runs
    # remain unknown; supplementing observations changes no prediction values.
    view[5]['explorer_facts']['runs']=[
        {'label':'前走','date':'2026-10-01','finish':'4着',
         'past_late3f_seconds':38.3,'past_late3f_rank':2,'past_late3f_field':12},
        {'label':'2走前','date':'2026-09-23','finish':'6着',
         'past_late3f_seconds':39.1,'past_late3f_rank':3,'past_late3f_field':12},
    ]
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    for pane in [*doc.select('[data-compact-pane]'),doc.select_one('#matchup-panel')]:
        marks=pane.select('.compact-auto-mark')
        assert [m.text for m in marks]==['✓']*5+['☆','—']
        assert [m['data-auto-mark-original'] for m in marks]==['◎','○','▲','△','△','☆','']
        assert [m['data-auto-mark-glyph'] for m in marks]==['☆']*7
        assert marks[5]['data-auto-star']=='false' and '末脚 2/2' in marks[5]['title']
    assert '地方は純能力5位以内' in doc.select_one('#mark-reading-guide').get_text()
    assert view==before

@pytest.mark.parametrize("mode", ["jra", "nar"])
def test_dashboard_marks_wait_for_full_refresh_receipt_on_every_tab(mode):
    from core.dashboard_mark_refresh import KEY, receipt, status
    from core.prestart_display import KEY as WIN
    _, _, info, view = field(mode, 7)
    for i, h in enumerate(view):
        h.update(unified_ai_score_display=dict(status='ready', score=70-i),
                 axis_kind='new_reference', axis_layer=i+1)
        h[WIN] = [.31,.25,.15,.12,.09,.05,.03][i]
    rid, date = info["race_id"], info["race_date"]
    before = deepcopy(view)
    assert status(view, rid, date, {})[0] is False
    # Even a full request with all measurements missing holds marks.
    assert status(view, rid, date, {}, refreshed=True)[0] is False
    view[5]["explorer_facts"]["runs"] = [
        dict(label="前走", date="2026-10-01", finish=4, past_late3f_seconds=38.3,
             past_late3f_rank=2, past_late3f_field=12),
        dict(label="2走前", date="2026-09-01", finish=6, past_late3f_seconds=39.1,
             past_late3f_rank=3, past_late3f_field=12),
    ]
    assert status(view, rid, date, {})[0] is False  # ordinary/quick update
    ready, note = status(view, rid, date, {}, refreshed=True)
    assert ready and "2/" in note
    archive = {"display_evidence_v1": {KEY: receipt(view, rid, date)}}
    assert status(view, rid, date, archive) == (ready,note)
    assert not status(view, "202610220102", date, archive)[0]
    different = deepcopy(view)
    different[0]["name"] = "別馬"
    assert not status(different, rid, date, archive)[0]
    # Marks and browser-controlled stars are blocked until full update.
    for ready in (False, True):
        shown = [dict(h, dashboard_marks_ready=ready, dashboard_marks_note=note if ready else "印判定前") for h in view]
        doc = BeautifulSoup(document(shown, rid, compact=True, external_banner=True), "html.parser")
        for pane in [*doc.select('[data-compact-pane]'),doc.select_one('#matchup-panel')]:
            marks=pane.select(".compact-auto-mark")
            if ready:
                assert [m.text for m in marks[:5]] == ["✓"]*5
                if mode=='nar':
                    assert [m['data-auto-mark-original'] for m in marks[:5]]==['◎','○','▲','△','△']
            else:
                assert all(m.text=="—" and m["data-auto-star"]=="false" for m in marks)
        assert ("印判定済み" if ready else "印判定前") in doc.select_one(".dashboard-marks-status").text
    assert [h["unified_ai_score_display"] for h in view] == [h["unified_ai_score_display"] for h in before]


@pytest.mark.parametrize("grade,raw_grade,runs,pure,mode,surface,expected", [
    ("A","A 良好",[],55,"jra","芝","☆"),
    ("B","B",[],55,"jra","ダート","☆"),
    ("A","B",[],55,"jra","芝",""),
    ("B","",[],55,"jra","芝",""),
    ("A","A評価",[],55,"jra","芝",""),
    ("C","C",[("前走","2026-10-01","1着"),("2走前","2026-09-01","3着")],55,"jra","芝","☆"),
    ("D","D",[("前走","2026-10-01","2着"),("2走前","2026-09-01","3着")],55,"jra","芝","☆"),
    (None,"",[("前走","2026-10-01","2着"),("2走前","2026-09-01","中止")],55,"jra","芝",""),
    (None,"",[("前走","2026-10-01","2着"),("2走前","2026-10-01","3着")],55,"jra","芝",""),
    (None,"",[("前走","2026-10-01","2着"),("前走","2026-09-01","3着")],55,"jra","芝",""),
    (None,"",[("前走","2026-11-01","1着"),("2走前","2026-09-01","3着")],55,"jra","芝",""),
    (None,"",[("前走","2026-10-22","1着"),("2走前","2026-09-01","3着")],55,"jra","芝",""),
    ("A","A",[],35,"jra","芝",""),
    ("A","A",[],None,"jra","芝",""),
    ("A","A",[],55,"jra","障害",""),
    ("A","A",[],55,"nar","ダート",""),
])
def test_jra_reference_star_training_or_two_dated_top3(grade,raw_grade,runs,pure,mode,surface,expected):
    from core.race_compact_ui import display_marks, auto_mark_html
    v=[dict(no=i,mode=mode,axis_kind='new_reference',axis_layer=i,
            race_context=dict(race_date='2026-10-22',surface=surface)) for i in range(1,8)]
    v[5].update(training_short=raw_grade,explorer_facts=dict(runs=[
        dict(label=label,date=date,finish=finish) for label,date,finish in runs]))
    abilities=[70,65,60,55,50,pure,40]
    probs=[31,25,15,12,9,5,3]
    c={str(i):dict(unified_ai_display_rank=i,ability=abilities[i-1],compact_win=probs[i-1]) for i in range(1,8)}
    c['6']['training']=grade
    before=deepcopy((v,c))
    m=display_marks(v,c)
    assert (v,c)==before
    assert [m[str(i)][0] for i in range(1,6)]==['◎','○','▲','△','△']
    assert m['6'][0]==expected
    assert m['7']==('', '既存の注目馬のみ☆表示', True)
    el=BeautifulSoup(auto_mark_html(6,m),'html.parser').select_one('.compact-auto-mark')
    assert el['data-auto-star']==('false' if expected else 'true')
    if expected:
        assert '純能力4位' in el['title'] and '参考・加点なし' in el['title']
        assert '調教' in el['title'] or '近3走3着以内 2/2走確認' in el['title']


def test_jra_reference_star_shared_after_full_refresh_gate():
    from core.prestart_display import KEY
    _,_,info,view=field('jra',7)
    for i,h in enumerate(view):
        h.update(unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
        ability=67 if i==5 else 70-i
        h['ability']=str(ability)
        h['explorer_facts'].setdefault('metrics',{})['ability']=dict(value=ability,rank=4 if i==5 else i+1)
    view[5]['explorer_facts']['runs']=[
        dict(label='前走',date='2026-10-01',finish='2着'),
        dict(label='2走前',date='2026-09-01',finish='3着')]
    before=deepcopy(view)
    for ready in (False,True):
        shown=[dict(h,dashboard_marks_ready=ready,dashboard_marks_note='判定済み' if ready else '判定前') for h in view]
        doc=BeautifulSoup(document(shown,info['race_id'],compact=True,external_banner=True),'html.parser')
        for pane in [*doc.select('[data-compact-pane]'),doc.select_one('#matchup-panel')]:
            marks=pane.select('.compact-auto-mark')
            assert [m.text for m in marks]==(['✓']*6+['—'] if ready else ['—']*7)
            assert marks[5]['data-auto-star']=='false'
        assert '中央平地は純能力5位以内' in doc.select_one('#mark-reading-guide').get_text()
    assert view==before


@pytest.mark.parametrize('mode',['jra','nar'])
def test_dashboard_basic_summary_layout_and_detail_probabilities_are_unchanged(mode):
    from core.prestart_display import KEY,PLACE_KEY
    _,_,info,view=field(mode,7)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True,unified_ai_score_display=dict(status='ready',score=70-i))
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
        h[PLACE_KEY]=[500,420,380,350,300,250,200][i]
        h['ability']=str(85-i)
        h['explorer_facts'].setdefault('metrics',{})['ability']=dict(value=85-i,rank=i+1)
    before=deepcopy(view)
    doc=BeautifulSoup(document(view,info['race_id'],compact=True,external_banner=True),'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    assert [t.get_text(strip=True) for t in basic.select('thead th')]==[
        '枠','馬番','注目','馬名','馬体重','騎手','単複オッズ',
        '脚質','適性・能力指数','近3走 指数／着順・着差','総合評価']
    assert not basic.select('.compact-short-comments,.compact-prob-pair')
    if mode=='jra':assert '中央E方式の評価順は従来通り。注目✓は序列を示しません。' in doc.text
    assert len(basic.select('.compact-game-comment'))==7
    assert len(basic.select('.compact-mini-runs'))==7
    assert len(basic.select('.compact-mini-run'))==21
    assert basic.select_one('.compact-game-comment b').get_text(strip=True)=='地力・近走堅実'
    assert basic.select_one('.compact-game-arrow').get_text(strip=True)=='↑'
    if mode=='nar':assert basic.select_one('.compact-game-comment').get_text(strip=True)=='地力・近走堅実↑'
    payload=json.loads(doc.select_one('#race-data').string)
    assert '推定勝率 31.0%' in payload['compact_cards'][0] and '推定3着内率 50.0%' in payload['compact_cards'][0]
    assert '総合評価・確認根拠' in payload['compact_cards'][0]
    assert view==before


def test_star_class_uses_same_dated_highest_run_and_latest_tie():
    from core.race_compact_ui import recent_star_record,recent_star_with_class,recent_finish_strip
    h=dict(mode='nar',race_context={'race_date':'2026-12-24'},
           explorer_facts={'current_condition':dict(venue='大井',surface='ダート',distance=1200),
                           'runs':[dict(label=l,date=d,venue=v,surface='ダート',distance=1200,finish=f)
                                   for l,d,v,f in [('前走','2026-12-10','大井','2着'),('2走前','2026-11-26','大井','1着'),('3走前','2026-11-01','浦和','3着')]]})
    row=dict(run_latest=68,run_middle=68,run_old=99,run_latest_class='C2九組',run_middle_class='C3',
             run_old_class='C1',run_latest_finish='2着',run_middle_finish='1着',run_old_finish='3着')
    before=deepcopy((h,row))
    assert recent_star_record(h,row)[1]=='run_latest'
    doc=BeautifulSoup(recent_star_with_class(h,row),'html.parser')
    assert doc.get_text(strip=True)=='68(C2九組)'
    assert '2026-12-10' in doc.div['title']
    strip=BeautifulSoup(recent_finish_strip(h,row),'html.parser')
    assert [a.get_text() for a in strip.select('.compact-mini-result b')]==['3着','1着','2着']
    assert [a.get_text() for a in strip.select('.compact-mini-index')]==['99','★68','★68']
    assert [a.get_text() for a in strip.select('.compact-mini-index-max')]==['99']
    assert [a.get_text() for a in strip.select('.compact-mini-venue-class')]==['浦和 C1','大井 C3','大井 C2九組']
    assert [a.get_text() for a in strip.select('.compact-mini-distance')]==['ダ1200']*3
    assert len(strip.select('.compact-distance-match'))==3
    # The distance highlight is intentionally independent of venue/surface.
    changed=deepcopy(h);changed['explorer_facts']['runs'][0]['surface']='芝'
    assert BeautifulSoup(recent_finish_strip(changed,row),'html.parser').select('.compact-distance-match')[-1].text=='芝1200'
    assert len(strip.select('.compact-mini-trigger .compact-finish-rank'))==3
    assert (h,row)==before
    h['explorer_facts']['runs'][0]['date']='2026-12-25'
    assert recent_star_record(h,row)[1]=='run_middle'
    h['explorer_facts']['runs'].append(dict(h['explorer_facts']['runs'][1]))
    assert recent_star_record(h,row) is None


def test_summary_rules_do_not_promote_unknowns_or_change_inputs():
    from core.race_compact_ui import summary_evaluation,probability_projection,display_marks
    h=dict(no='1',mode='jra',training_short='D',race_context=dict(race_date='2026-12-24'),
           explorer_facts=dict(runs=[dict(label='前走',date='2026-12-12',finish=2),dict(label='2走前',date='2026-12-01',finish=3)]))
    row=dict(compact_summary_pure_rank=2,training='D')
    before=deepcopy((h,row))
    from core.race_compact_ui import summary_display_context
    assert summary_evaluation(h,row)[:2]==('地力・近走堅実','strong')
    assert summary_display_context(h,row)[3][:2]==('調教D','caution')
    assert summary_evaluation(h,dict(row,training='B'))[:2]==('地力・近走堅実','strong')
    both=dict(row,rest_days=180)
    assert summary_evaluation(h,both)[:2]==('地力・近走堅実','strong')
    assert summary_display_context(h,both)[3][:2]==('180日ぶり／調教D','caution')
    assert summary_display_context(h,dict(both,training='B'))[3][:2]==('180日ぶり','caution')
    assert (h,row)==before
    _,p=probability_projection([h,dict(h,no='2')],[],{'1':dict(ability=11),'2':dict(ability=None)})
    assert p['1']['compact_summary_pure_rank'] is None
    assert summary_evaluation(h,p['1'])[0]=='近走堅実'
    h['explorer_facts']['runs'][0]['date']='2026-12-25'
    assert summary_evaluation(h,p['1'])[0]=='材料不足'
    assert summary_evaluation(h,dict(p['1'],withdrawn=True))[0]=='取消・除外'


def test_regional_reference_comment_prefers_dated_same_condition_and_verified_late():
    from core.race_compact_ui import summary_evaluation
    r=dict(venue='大井',surface='ダート',distance=1200,finish='2着')
    h=dict(mode='nar',race_context=dict(race_date='2026-12-24'),
           explorer_facts=dict(current_condition=dict(venue='大井',surface='ダート',distance=1200),
             runs=[dict(r,label='前走',date='2026-12-10'),dict(r,label='2走前',date='2026-11-26')]))
    row=dict(compact_summary_pure_rank=4,running_late_count=2,running_late_n=2)
    assert summary_evaluation(h,row)[:2]==('同条件に実績','normal')
    h['explorer_facts']['runs'][1]['venue']='浦和'
    assert summary_evaluation(h,row)[:2]==('末脚安定','normal')
    assert summary_evaluation(h,dict(row,running_late_n=1))[0]=='近走堅実'
    h['race_context']['surface']='障害'
    h['mode']='jra'
    assert summary_evaluation(h,dict(row,compact_summary_pure_rank=1))[0]=='障害戦'


def test_grey_summary_uses_verified_facts_without_upgrading_category():
    from core.race_compact_ui import summary_evaluation
    h=dict(mode='nar',race_context=dict(race_date='2026-12-24'),
           explorer_facts=dict(current_condition=dict(venue='大井',surface='ダート',distance=1200),
             runs=[dict(label='前走',date='2026-12-10',venue='川崎',surface='ダート',distance=1400,finish='3着')]))
    row=dict(compact_summary_pure_rank=7,recent_class_results=[
             dict(date='2026-12-10',venue='川崎',relation='同級',class_label='C2',finish=3)])
    before=deepcopy((h,row))
    assert summary_evaluation(h,row)[:2]==('同級3着','neutral')
    assert summary_evaluation(h,dict(row,recent_class_results=[]))[:2]==('前走3着','neutral')
    assert summary_evaluation(h,dict(row,exact_condition_label='同場同距離好走あり',exact_condition_note='確認済み同条件2着',recent_class_results=[]))[:2]==('同条件好走','neutral')
    assert (h,row)==before
    h['explorer_facts']['runs'][0]['finish']='7着'
    row['recent_class_results'][0]['date']='2026-12-25'
    assert summary_evaluation(h,row)[:2]==('距離短縮','neutral')
    h['explorer_facts']['runs'][0]['date']='2026-12-25'
    assert summary_evaluation(h,row)[:2]==('材料不足','neutral')


def test_basic_jockey_change_shows_only_confirmed_previous_rider_no_prediction_change():
    from core.race_compact_ui import jockey_identity
    h={'mode':'nar','explorer_facts':{'jockey_status':'乗替','current_jockey':'青柳正義','previous_jockey':'吉田晃浩'}}
    row={'jockey':'青柳正義','previous_jockey':'吉田晃浩','weight':57,'weight_delta':0,
         'jockey_place_rate':42,'jockey_sample_size':778,'jockey_stat_condition':'金沢ダ1500m'}
    before=deepcopy((h,row))
    soup=BeautifulSoup(jockey_identity(h,row,show_change=True),'html.parser')
    change=soup.select_one('.compact-jockey-change')
    assert change.text=='替 吉田晃浩 複勝42%'
    assert '778走' in change['title']
    assert soup.select_one('.compact-jockey-weight').text=='57.0 (±0)'
    assert not BeautifulSoup(jockey_identity(h,row),'html.parser').select('.compact-jockey-change')
    assert (h,row)==before
    for status,r in [('継続',row),('乗替',dict(row,jockey='別人')),('乗替',dict(row,previous_jockey='別人')),('乗替',dict(row,withdrawn=True))]:
        horse=dict(h,explorer_facts=dict(h['explorer_facts'],jockey_status=status))
        assert not BeautifulSoup(jockey_identity(horse,r,show_change=True),'html.parser').select('.compact-jockey-change')
    missing=dict(h,explorer_facts=dict(h['explorer_facts'],previous_jockey=''))
    assert '替 前走未取得' in BeautifulSoup(jockey_identity(missing,dict(row,previous_jockey=None),show_change=True),'html.parser').text
    assert '複勝42%' not in BeautifulSoup(jockey_identity(h,dict(row,jockey_sample_size=5),show_change=True),'html.parser').text


def test_nar_extra_star_for_legacy_formal_and_verified_rider_without_scoring_changes():
    from core.race_compact_ui import display_marks
    v=[dict(no=str(i),mode='nar',formal_member=i in (1,2,3,4,6),
            candidate_group='正式Top5' if i in (1,2,3,4,6) else '無印') for i in range(1,10)]
    c={str(i):dict(unified_ai_display_rank=i,ability=100-i,compact_win=100/9) for i in range(1,10)}
    h=v[7]
    h['explorer_facts']=dict(jockey_status='乗替',current_jockey='青柳正義',previous_jockey='吉田晃浩')
    h['candidate_evidence']={'audit':{'jockey':dict(jockey_change_status='乗替',absolute=True,current_jockey_name='青柳正義',
        previous_jockey_name='吉田晃浩',jockey_stat_condition='金沢ダ1500m',current_jockey_place_rate=42,current_jockey_sample_size=778)}}
    c['8'].update(jockey='青柳正義',previous_jockey='吉田晃浩',jockey_stat_condition='金沢ダ1500m',jockey_place_rate=42,jockey_sample_size=778)
    before=deepcopy((v,c))
    marks=display_marks(v,c)
    assert marks['6'][0]=='☆' and '旧正式Top5' in marks['6'][1] and marks['6'][2] is False
    assert marks['8'][0]=='☆' and '複勝率42%' in marks['8'][1] and marks['8'][2] is False
    assert marks['7'][0]==marks['9'][0]==''
    assert (v,c)==before
    for invalid in (dict(jockey_sample_size=19),dict(jockey_place_rate=34),dict(previous_jockey='別人'),dict(jockey_stat_condition='別条件')):
        changed=deepcopy(c);changed['8'].update(invalid)
        assert display_marks(v,changed)['8'][0]==''
    changed=deepcopy(v);changed[0]['formal_member']=False
    assert display_marks(changed,c)['6'][0]==''
    changed=[dict(a,mode='jra') for a in v]
    assert display_marks(changed,c)['6'][0]==display_marks(changed,c)['8'][0]==''


def test_summary_rider_upgrade_is_separate_and_never_hides_caution():
    from core.race_compact_ui import summary_evaluation_html, summary_jockey_material
    h=dict(mode='nar',explorer_facts=dict(jockey_status='乗替',current_jockey='青柳正義',previous_jockey='吉田晃浩'),
           candidate_evidence={'audit':{'jockey':dict(jockey_change_status='乗替',absolute=True,upgrade=True,current_jockey_name='青柳正義',
               previous_jockey_name='吉田晃浩',jockey_stat_condition='金沢ダ1500m',current_jockey_place_rate=42,current_jockey_sample_size=778,
               previous_jockey_place_rate=25,previous_jockey_sample_size=99)}})
    row=dict(jockey='青柳正義',previous_jockey='吉田晃浩',jockey_stat_condition='金沢ダ1500m',jockey_place_rate=42,jockey_sample_size=778,rest_days=180)
    before=deepcopy((h,row))
    soup=BeautifulSoup(summary_evaluation_html(h,row),'html.parser')
    assert soup.select_one('.game-caution b').text=='長期休養明け'
    assert soup.select_one('.compact-summary-jockey').text=='騎手強化 +17pt'
    assert '25% → 青柳正義 42%' in soup.select_one('.compact-summary-jockey')['title']
    assert (h,row)==before
    h['candidate_evidence']['audit']['jockey']['previous_jockey_place_rate']=None
    assert summary_jockey_material(h,row)[0]=='乗替・騎手実績'
    assert summary_jockey_material(h,dict(row,previous_jockey='別人')) is None
    assert summary_jockey_material(h,dict(row,withdrawn=True)) is None
    h['candidate_evidence']['audit']['jockey']['previous_jockey_place_rate']=30
    assert summary_jockey_material(h,row)[0]=='乗替・騎手実績'
    h['mode']='jra'
    assert summary_jockey_material(h,row)[0]=='乗替・騎手実績'


def test_dated_recent_runs_have_independent_click_details_with_no_guessed_finish():
    from core.race_compact_ui import recent_finish_strip
    h=dict(no=1,name='例馬',mode='nar',race_context={'race_date':'2026-12-25'},
           explorer_facts={'runs':[dict(label='前走',date='2026-12-15',venue='金沢',surface='ダ',distance=1500,finish=4,finish_time='1:36.6',past_late3f_seconds=38.8,past_late3f_rank=6,past_late3f_field=10,past_head_count=10,past_initial_position=1,past_corner4=3),
                                    dict(label='2走前',date='2026-12-01',venue='金沢',surface='ダ',distance=1400,finish=2)]})
    row=dict(run_latest=36,run_latest_finish='4着',run_latest_class='C5',run_latest_margin=.6,
             run_middle=42,run_middle_finish='2着',run_middle_class='C7')
    before=deepcopy((h,row))
    soup=BeautifulSoup(recent_finish_strip(h,row),'html.parser')
    buttons=soup.select('button[data-compact-past-run]')
    assert [b['data-compact-past-run'] for b in buttons]==['run_middle','run_latest']
    assert '2026-12-01' in buttons[0]['data-compact-past-title']
    assert '2026-12-15' in buttons[1]['data-compact-past-title']
    assert buttons[0].select_one('.compact-mini-result').get_text(strip=True)=='2着(—)'
    assert buttons[1].select_one('.compact-mini-result').get_text(strip=True)=='4着(+0.6)'
    assert buttons[1].select_one('.compact-mini-venue-class').text=='金沢 C5'
    templates=[BeautifulSoup(t.decode_contents(),'html.parser') for t in soup.select('template.compact-past-template')]
    assert templates[0].select_one('.compact-number').text=='42'
    assert templates[1].select_one('.compact-number').text=='36'
    assert '4着' in templates[1].select_one('.compact-finish').text
    assert '上り 38.8' in templates[1].get_text() and '(6/10)' in templates[1].get_text() and '1:36.6' in templates[1].get_text() and '序/4角' not in templates[1].get_text()
    assert templates[1].select_one('.compact-past-position').text=='1-3'
    assert (h,row)==before
    row['run_latest_finish']='1着'
    changed=BeautifulSoup(recent_finish_strip(h,row),'html.parser')
    assert '1着' not in BeautifulSoup(changed.select('template')[-1].decode_contents(),'html.parser').select_one('.compact-finish').text
    assert changed.select('.compact-mini-result')[-1].get_text(strip=True)=='—'
    h['explorer_facts']['runs'][0]['date']='2026-12-25'
    assert len(BeautifulSoup(recent_finish_strip(h,row),'html.parser').select('button[data-compact-past-run]'))==1


def test_summary_ai_context_uses_verified_full_field_and_never_erases_recent_caution():
    from core.race_compact_ui import probability_projection,summary_evaluation,summary_evaluation_html,_summary_evaluation_base
    h=dict(no=1,mode='nar',dashboard_marks_ready=True,race_context={'race_date':'2026-12-25'},
           explorer_facts={'runs':[dict(label='前走',date='2026-12-15',finish=10),
                                    dict(label='2走前',date='2026-12-01',finish=12),
                                    dict(label='3走前',date='2026-11-10',finish=6)]})
    v=[dict(h,no=i) for i in range(1,7)]
    cells={str(i):dict(unified_ai_display_rank=i,ability=100-i) for i in range(1,7)}
    before=deepcopy((v,cells))
    _,r=probability_projection(v,[],cells)
    assert _summary_evaluation_base(h,r['1'])[:2]==('近走ひと息','caution')
    assert summary_evaluation(h,r['1'])[:2]==('AI上位・地力','strong')
    d=BeautifulSoup(summary_evaluation_html(h,r['1']),'html.parser')
    assert d.select_one('.compact-game-comment.game-strong .compact-game-arrow').text=='↑'
    assert d.select_one('.compact-summary-context.context-caution').text=='近走ひと息 ↓'
    assert '10着以下2走以上' in d.select_one('.compact-summary-context')['title']
    assert summary_evaluation(v[3],r['4'])[:2]==('AI上位','normal')
    assert summary_evaluation(v[5],r['6'])[:2]==('近走ひと息','caution')
    assert summary_evaluation(h,dict(r['1'],rest_days=180))[:2]==('長期休養明け','caution')
    central=dict(h,mode='jra',training_short='D')
    from core.race_compact_ui import summary_display_context
    assert summary_evaluation(central,dict(r['1'],training='D'))[:2]==('AI上位・地力','strong')
    assert summary_display_context(central,dict(r['1'],training='D'))[3][:2]==('調教D／近走ひと息','caution')
    assert summary_evaluation(dict(h,dashboard_marks_ready=False),r['1'])[:2]==('近走ひと息','caution')
    for bad_view,bad_cells in [(v,dict(cells,**{'6':dict(cells['6'],unified_ai_display_rank=1)})),
                              (v,{k:dict(x,withdrawn=(k=='6')) for k,x in cells.items()}),
                              ([dict(x,dashboard_marks_ready=False) for x in v],cells)]:
        _,out=probability_projection(bad_view,[],bad_cells)
        assert out['1']['compact_summary_ai_rank'] is None
    assert (v,cells)==before


@pytest.mark.parametrize('mode',['jra','nar'])
def test_basic_fitness_and_all_recent_max_use_existing_values(mode):
    from core.race_compact_ui import tables, probability_projection, recent_all_max, recent_star_max
    _,_,info,view=field(mode,7)
    for h in view:
        h.update(dashboard_marks_ready=True)
    # A higher value in a different venue must be represented in all-condition
    # maximum, not in the old ★ restricted maximum. Missing data stays missing.
    h=view[0]
    runs=h['explorer_facts']['runs']
    old=next(r for r in runs if r['label']=='3走前')
    old.update(venue='中山',condition='中山・ダ1600m・右',time_index=99)
    before=deepcopy(view)
    _,cells=probability_projection(view,*live_projection(view,columns(view),comparison_records(view,career=True)))
    assert cells['1']['compact_recent_all_max']==99
    assert cells['1']['compact_recent_star_max']!=99
    cells['1'].update(distance=58,course=58,star=-3,average=11.3)
    cells['2'].update(distance=None,course=0,star=None,average=-4)
    cells['3']['withdrawn']=True
    doc=BeautifulSoup(tables(view,cells,marks={}), 'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    def lines(n):
        lines=[]
        for x in basic.select(f'tr[data-compact-no="{n}"] .compact-index-line'):
            for badge in x.select('.compact-index-rank'): badge.decompose()
            lines.append(x.get_text(' ',strip=True))
        return lines
    assert lines(1)==['距離 58.0','コース 58.0','平均 11.3']
    assert lines(2)==['距離 —','コース 0.0','平均 -4.0']
    assert lines(3)==['距離 —','コース —','平均 —']
    assert view==before
    assert recent_all_max(h,dict(run_old=-7,run_middle=-1,run_latest=-3))==-1
    assert recent_all_max(h,dict(run_old=None,run_middle=None,run_latest=None)) is None
    same=deepcopy(h)
    next(r for r in same['explorer_facts']['runs'] if r['label']=='3走前')['date']='2026-10-22'
    assert recent_all_max(same,dict(run_old=100,run_middle=2,run_latest=1))==2



def test_basic_certified_condition_rate_and_missing_or_zero_scope():
    from core.race_compact_ui import basic_condition_note
    h=dict(mode='nar',explorer_facts=dict(current_condition=dict(venue='金沢',surface='ダ',distance=1500)))
    row=dict(record_venue_distance='1-1-1-5（通算）',condition_record_scope='通算')
    before=deepcopy((h,row))
    assert BeautifulSoup(basic_condition_note(h,row),'html.parser').text=='同条件3着内38%（8走）'
    assert BeautifulSoup(basic_condition_note(h,dict(row,record_venue_distance='0-0-0-8（通算）')),'html.parser').text=='同条件3着内0%（8走）'
    assert BeautifulSoup(basic_condition_note(h,dict(row,record_venue_distance='0-0-0-0（通算）')),'html.parser').text=='同条件未経験'
    for bad in [dict(row,withdrawn=True),dict(row,condition_record_scope=None),dict(row,record_venue_distance=None),
                dict(row,record_venue_distance='1-1-1-5（近3走）'),dict(row,record_venue_distance='1-1-1--5（通算）')]:
        assert basic_condition_note(h,bad)==''
    assert basic_condition_note(dict(h,mode='jra'),row)==''
    assert BeautifulSoup(basic_condition_note(dict(h,mode='jra'),dict(row,condition_record_scope='中央通算',record_venue_distance='1-1-1-5（中央通算）')),'html.parser').text=='同条件3着内38%（8走）'
    assert basic_condition_note(dict(h,explorer_facts={'current_condition':dict(venue='金沢',surface='ダ')}),row)==''
    assert (h,row)==before


def test_basic_class_change_requires_strict_latest_distinct_tier():
    from core.race_compact_ui import basic_class_note
    h=dict(mode='nar',race_context=dict(race_date='2026-12-25',race_name='C1五'),
           explorer_facts=dict(current_condition=dict(venue='金沢',surface='ダ',distance=1500),
               runs=[dict(label='前走',date='2026-12-15',venue='金沢',finish='2着',race_name='C2三')]))
    row={'run_latest_relation':'下位'}
    assert BeautifulSoup(basic_class_note(h,row),'html.parser').text=='昇級相当'
    copy=deepcopy(h); copy['explorer_facts']['runs'][0]['race_name']='B2三'
    assert BeautifulSoup(basic_class_note(copy,dict(row,run_latest_relation='上位')),'html.parser').text=='降級相当'
    assert basic_class_note(copy,row)==''
    copy=deepcopy(h); copy['explorer_facts']['runs'][0]['race_name']='C1六'
    assert basic_class_note(copy,row)==''
    copy=deepcopy(h); copy['explorer_facts']['runs'][0]['date']='2026-12-25'
    assert basic_class_note(copy,row)==''
    copy=deepcopy(h); copy['explorer_facts']['runs'][0]['venue']='大井'
    assert basic_class_note(copy,row)==''
    assert basic_class_note(h,dict(row,withdrawn=True))==''
    jra=dict(mode='jra',race_context=dict(race_date='2026-12-25',race_name='2勝クラス'),
             explorer_facts=dict(current_condition=dict(venue='中山',surface='芝',distance=1600),
                 runs=[dict(label='前走',date='2026-12-15',venue='東京',finish=1,race_name='1勝クラス')]))
    assert BeautifulSoup(basic_class_note(jra,row),'html.parser').text=='昇級相当'


def test_basic_indices_badges_only_for_existing_top_three_distance_and_course():
    from core.race_compact_ui import tables,probability_projection
    _,_,info,view=field('nar',7)
    _,cells=probability_projection(view,*live_projection(view,columns(view),comparison_records(view,career=True)))
    for i,(key,r) in enumerate(cells.items(),1):
        r.update(distance=60-i,course=70-i,average=50-i,distance_rank=i,course_rank=8-i,average_rank=i)
    cells['2']['distance']=None
    cells['6']['withdrawn']=True
    doc=BeautifulSoup(tables(view,cells,marks={}), 'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    def badges(i):
        return [b.get_text(strip=True) for b in basic.select(f'tr[data-compact-no="{i}"] .compact-index-rank')]
    assert badges(1)==['1位']
    assert badges(2)==[]
    assert badges(3)==['3位']
    assert badges(4)==[]
    assert badges(5)==['3位']
    assert badges(6)==[]
    assert badges(7)==['1位']


def test_recent_mini_gauges_share_dated_full_field_scale_and_keep_sign():
    from core.race_compact_ui import recent_mini_scale,recent_mini_gauge,recent_finish_strip
    h=dict(no=1,mode='nar',race_context=dict(race_date='2026-12-25'),
           explorer_facts=dict(runs=[dict(label=l,date=d,finish=4) for l,d in
               [('3走前','2026-11-15'),('2走前','2026-12-01'),('前走','2026-12-15')]]))
    view=[h,dict(h,no=2),dict(h,no=3)]
    cells={'1':dict(run_old=-20,run_middle=0,run_latest=20),
           '2':dict(run_old=10,run_middle=None,run_latest=40),
           '3':dict(run_old=-100,run_middle=999,run_latest=50,withdrawn=True)}
    before=deepcopy((view,cells))
    scale=recent_mini_scale(view,cells)
    assert scale==(-20,40)
    def gauge(v):
        return BeautifulSoup(recent_mini_gauge(v,scale),'html.parser')
    neg,zero,pos,large=gauge(-20),gauge(0),gauge(20),gauge(40)
    assert neg.select_one('.mini-gauge-fill.negative')['style']=='left:0.000%;width:33.333%'
    assert pos.select_one('.mini-gauge-fill.positive')['style']=='left:33.333%;width:33.333%'
    assert large.select_one('.mini-gauge-fill')['style']=='left:33.333%;width:66.667%'
    assert zero.select_one('.mini-gauge-fill')['style']=='left:33.333%;width:0.000%'
    assert all(x.select_one('.mini-gauge-zero')['style']=='left:33.333%' for x in [neg,zero,pos,large])
    assert not gauge(None).select('.mini-gauge-fill,.mini-gauge-zero')
    doc=BeautifulSoup(recent_finish_strip(view[0],cells['1'],index_scale=scale),'html.parser')
    assert len(doc.select('.compact-mini-gauge'))==3
    assert [e.b.text for e in doc.select('.compact-mini-index')]==['-20','0','20']
    assert all(e.select_one('.mini-gauge-zero')['style']=='left:33.333%' for e in doc.select('.compact-mini-gauge'))
    doc2=BeautifulSoup(recent_finish_strip(view[1],cells['2'],index_scale=scale),'html.parser')
    assert len(doc2.select('.compact-mini-gauge-missing'))==1
    assert (view,cells)==before
    # Future/duplicate dates and withdrawn values cannot expand the scale.
    future=deepcopy(view[1]);future['explorer_facts']['runs'][-1]['date']='2026-12-30'
    assert recent_mini_scale([h,future,view[2]],cells)==(-20,20)
    assert recent_mini_scale([h],{'1':dict(run_old=None,run_middle=0,run_latest=None)})==(-1,1)
    assert recent_mini_scale([], {})==(-1,1)
    assert recent_mini_scale([h],{'1':dict(run_old=20,run_middle=40)})==(0,40)
    assert recent_mini_scale([h],{'1':dict(run_old=-20,run_middle=-40)})==(-40,0)


@pytest.mark.parametrize('mode',['nar','jra'])
def test_basic_two_run_reference_is_only_a_display_fallback(mode):
    from core.race_compact_ui import reference_two_run_average,tables,probability_projection,display_marks
    _,_,info,view=field(mode,7)
    h=view[0]
    h['explorer_facts']['runs']=[dict(label='前走',date='2026-12-10',finish='1着',time_index=64),
                                  dict(label='2走前',date='2026-11-20',finish='1着',time_index=56)]
    h['race_context']['race_date']='2026-12-25'
    _,cells=probability_projection(view,*live_projection(view,columns(view),comparison_records(view,career=True)))
    r=cells['1'];r.update(run_latest=64,run_middle=56,run_old=None,average=None)
    for i,x in enumerate(cells.values()):
        if i:x['average']=40+i
    before=deepcopy((view,cells))
    marks=display_marks(view,cells)
    assert reference_two_run_average(h,r)==60
    doc=BeautifulSoup(tables(view,cells,marks=marks),'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    row=basic.select_one('tr[data-compact-no="1"]')
    assert row.select_one('.compact-two-run-tag').text=='2走'
    assert row.select_one('.compact-two-run-value .compact-gauge b').text=='60.0'
    assert row.select_one('.compact-two-run-value .gauge-gray')
    assert len(basic.select('.compact-index-line'))==21
    assert (view,cells)==before and display_marks(view,cells)==marks
    assert reference_two_run_average(h,dict(r,average=0)) is None
    assert reference_two_run_average(h,dict(r,average=55.5)) is None
    assert reference_two_run_average(h,dict(r,withdrawn=True)) is None
    assert reference_two_run_average(h,dict(r,run_latest=None)) is None
    assert reference_two_run_average(h,dict(r,run_latest=-10,run_middle=0))==-5
    assert reference_two_run_average(h,dict(r,run_latest=-10,run_middle=10))==0
    same=deepcopy(h)
    same['explorer_facts']['runs'].append(dict(label='3走前',date='2026-11-01',finish=3,time_index=30))
    assert reference_two_run_average(same,dict(r,run_old=30)) is None
    same=deepcopy(h);same['explorer_facts']['runs'][1]['date']='2026-12-10'
    assert reference_two_run_average(same,r) is None
    same=deepcopy(h);same['explorer_facts']['runs'][1]['date']='2026-12-25'
    assert reference_two_run_average(same,r) is None
    same=deepcopy(h);same['explorer_facts']['runs'][1]['finish']='取消'
    assert reference_two_run_average(same,r) is None

def test_jra_summary_aptitude_requires_existing_consistent_rank_and_five_known_values():
    from core.race_compact_ui import probability_projection,summary_display_context,summary_evaluation_html,display_marks
    v=[dict(no=i,mode='jra',race_context={'race_date':'2026-12-20','surface':'芝'},
            training_short='C',dashboard_marks_ready=True) for i in range(1,7)]
    c={str(i):dict(distance=109-i,distance_rank=i,course=109-i,course_rank=i,
                  ability=100-i,unified_ai_display_rank=i,rest_days=203 if i==1 else 40,
                  training='C') for i in range(1,7)}
    before=deepcopy((v,c))
    _,rows=probability_projection(v,[],c)
    assert rows['1']['compact_summary_aptitude']==[('距離',1),('コース',1)]
    label,kind,reason,secondary=summary_display_context(v[0],rows['1'])
    assert (label,kind)==('適性上位','normal')
    assert secondary[:2]==('203日ぶり','caution')
    assert '距離1位・コース1位' in reason and '203日' in reason
    html=BeautifulSoup(summary_evaluation_html(v[0],rows['1']),'html.parser')
    assert html.select_one('.compact-game-arrow').text=='↗'
    assert html.select_one('.compact-summary-context.context-caution').text=='203日ぶり ↓'
    for key in ('distance','course'):
        sparse=deepcopy(c)
        for j in ('3','4','5','6'):
            sparse[j][key]=None
        _,rr=probability_projection(v,[],sparse)
        assert ('距離' if key=='distance' else 'コース') not in [x[0] for x in rr['1']['compact_summary_aptitude']]
    bad=deepcopy(c);bad['1']['distance_rank']=3
    _,rr=probability_projection(v,[],bad)
    assert rr['1']['compact_summary_aptitude']==[('コース',1)]
    for badv,badc in [(v[:-1],c), (v,dict(c,**{'6':dict(c['6'],withdrawn=True)})),
                      ([dict(h,mode='nar') for h in v],c)]:
        # The existing projection iterates its passed field; no partial-field aptitude.
        _,r_bad=probability_projection(badv,[],badc)
        assert not r_bad['1'].get('compact_summary_aptitude')
    assert (v,c)==before

def test_jra_summary_class_training_and_caution_only_and_jump():
    from core.race_compact_ui import summary_display_context,summary_evaluation
    h=dict(mode='jra',race_context={'race_date':'2026-12-20','surface':'芝'},training_short='B')
    row=dict(training='B',rest_days=203,recent_class_results=[
            dict(date='2026-12-01',venue='東京',relation='上位',class_label='OP',finish=3)])
    assert summary_display_context(h,row)[:2]==('同級以上好走','normal')
    assert summary_display_context(h,row)[3][:2]==('203日ぶり','caution')
    future=dict(row,recent_class_results=[dict(row['recent_class_results'][0],date='2026-12-20')])
    assert summary_evaluation(h,future)[:2]==('調教評価B','normal')
    assert summary_evaluation(h,dict(future,training='C'))[:2]==('長期休養明け','caution')
    d=dict(h,training_short='D')
    result=summary_display_context(d,dict(future,training='D'))
    assert result[:2]==('長期休養明け','caution') and result[3][:2]==('調教D','caution')
    jump=dict(h,race_context=dict(h['race_context'],surface='障害'))
    assert summary_evaluation(jump,dict(row,rest_days=40))[:2]==('障害戦','neutral')
    assert summary_evaluation(h,dict(row,withdrawn=True))[:2]==('取消・除外','neutral')


def test_nar_mark_materials_are_facts_only_and_keep_existing_summary():
    from core.race_compact_ui import (probability_projection, display_marks,
        nar_mark_material, summary_evaluation_html, summary_display_context)
    cur=dict(venue='金沢',distance=1500,surface='ダ')
    runs=[dict(label='前走',date='2026-12-15',finish=2,**cur),
          dict(label='2走前',date='2026-12-01',finish=3,**cur),
          dict(label='3走前',date='2026-11-10',finish=5,**cur)]
    v=[dict(no=i,mode='nar',dashboard_marks_ready=True,
            race_context={'race_date':'2026-12-25'},
            explorer_facts={'runs':runs,'current_condition':cur}) for i in range(1,8)]
    c={str(i):dict(distance=100-i if i<=5 else 101,course=100-i if i<=5 else 101,
                  average=100-i if i<=5 else 101, ability=20-i,
                  unified_ai_display_rank=i, jockey_place_rate=42,
                  jockey_sample_size=20,jockey_stat_condition='金沢ダ1500') for i in range(1,8)}
    before=deepcopy((v,c))
    _,rows=probability_projection(v,[],c)
    h,r=v[0],rows['1']
    assert r['compact_nar_material_ranks']=={'distance':3,'course':3,'average':3}
    expected={'◎':'適性＋騎手実績','○':'同条件3着内','▲':'適性＋近走堅実',
              '△':'強い根拠あり','☆':'近3走平均上位','':'近3走堅実'}
    for mark,label in expected.items():
        assert nar_mark_material(h,r,mark)[0]==label
        html=BeautifulSoup(summary_evaluation_html(h,r,marks={'1':(mark,'',False)}),'html.parser')
        assert html.select_one('.compact-summary-material').text==label
        base=BeautifulSoup(summary_evaluation_html(h,r),'html.parser')
        html.select_one('.compact-summary-material').decompose()
        assert str(html)==str(base)
    assert display_marks(v,rows)==display_marks(v,{k:{n:x for n,x in r.items() if n!='compact_nar_material_ranks'} for k,r in rows.items()})
    assert (v,c)==before
    # Neither an insufficient jockey sample nor an unknown condition qualifies.
    for invalid in [dict(jockey_place_rate=34),dict(jockey_sample_size=19),
                    dict(jockey_stat_condition=None),dict(jockey_sample_size=20.5)]:
        assert nar_mark_material(h,dict(r,**invalid),'◎') is None
    assert nar_mark_material(h,dict(r,withdrawn=True),'◎') is None
    assert nar_mark_material(dict(h,dashboard_marks_ready=False),r,'◎') is None
    assert nar_mark_material(dict(h,mode='jra'),r,'◎') is None
    assert nar_mark_material(h,dict(r,compact_summary_ai_rank=None),'◎') is None
    stale=dict(h,race_context={'race_date':'2026-12-01'})
    assert nar_mark_material(stale,r,'○') is None
    assert nar_mark_material(stale,r,'') is None
    caution=BeautifulSoup(summary_evaluation_html(h,dict(r,rest_days=180),marks={'1':('○','',False)}),'html.parser')
    assert caution.select_one('.compact-game-arrow').text=='↓'
    assert caution.select_one('.compact-game-copy>b').text=='長期休養明け'
    assert caution.select_one('.compact-summary-material').text=='同条件3着内'
    _,sparse=probability_projection(v,[],{k:dict(x,average=None if int(k)>3 else x['average']) for k,x in c.items()})
    assert nar_mark_material(h,sparse['1'],'☆') is None
    _,partial=probability_projection(v[:-1],[],c)
    assert not partial['1'].get('compact_nar_material_ranks')
    # Dynamic star and unmarked factual annotations are mutually exclusive.
    html=BeautifulSoup(summary_evaluation_html(v[5],rows['6'],marks={'6':('','',True)}),'html.parser')
    none=html.select_one('[data-nar-material-variant=none]')
    star=html.select_one('[data-nar-material-variant=star]')
    assert none.text=='近3走堅実' and not none.has_attr('hidden')
    assert star.text=='近3走平均上位' and star.has_attr('hidden')
    assert none['data-nar-material-no']==star['data-nar-material-no']=='6'


def test_market_agreement_reference_is_full_field_read_only_and_not_a_new_grade():
    from core.race_compact_ui import (probability_projection, market_summary_material,
        summary_evaluation_html, summary_display_context, display_marks)
    v=[dict(no=i,mode='nar',dashboard_marks_ready=True,
            race_context={'race_date':'2026-12-25'}) for i in range(1,7)]
    c={str(i):dict(unified_ai_display_rank=i, ability=100-i, odds=float(i+1),
                  distance=80-i,course=90-i,average=70-i,odds_source='saved_prediction',
                  odds_time='時刻不明',odds_label='保存オッズ（時刻不明）') for i in range(1,7)}
    before=deepcopy((v,c))
    _,rows=probability_projection(v,[],c)
    h,r=v[0],rows['1']
    assert market_summary_material(h,r)[0]=='人気一致＋適性平均（時刻不明）'
    assert '単独最小2倍' in market_summary_material(h,r)[1]
    assert all(market_summary_material(x,rows[str(x['no'])]) is None for x in v[1:])
    assert (v,c)==before
    assert display_marks(v,rows)==display_marks(v,{no:{k:x for k,x in row.items() if k!='compact_market_reference_rank'} for no,row in rows.items()})
    html=BeautifulSoup(summary_evaluation_html(h,r),'html.parser')
    assert html.select_one('.compact-summary-market').text=='人気一致＋適性平均（時刻不明）'
    html.select_one('.compact-summary-market').decompose()
    assert str(html)==str(BeautifulSoup(summary_evaluation_html(h,dict(r,compact_market_reference_rank=None)),'html.parser'))
    # No stronger mark, no warning erasure, and no reference when any quote
    # is missing, invalid, tied for market first, withdrawn, or inconsistent.
    for fields in [dict(odds=None),dict(odds=0),dict(odds=0.9),dict(odds=2.0),
                   dict(withdrawn=True),dict(odds_source='different'),
                   dict(odds_time='2026/12/25 10:00:00 JST')]:
        bad=deepcopy(c);bad['6'].update(fields)
        _,rr=probability_projection(v,[],bad)
        assert rr['1']['compact_market_reference_rank'] is None
    _,partial=probability_projection(v[:-1],[],c)
    assert partial['1']['compact_market_reference_rank'] is None
    _,not_ready=probability_projection([dict(x,dashboard_marks_ready=False) for x in v],[],c)
    assert not_ready['1']['compact_market_reference_rank'] is None
    different=deepcopy(c);different['6']['odds']=1.5
    _,rr=probability_projection(v,[],different)
    assert market_summary_material(h,rr['1'])[0]=='AI・人気不一致（時刻不明）'
    assert summary_display_context(h,rr['1'])==summary_display_context(h,r)
    assert market_summary_material(h,dict(r,compact_nar_material_ranks={'distance':1}))[0]=='AI・人気一致（時刻不明）'
    caution=BeautifulSoup(summary_evaluation_html(h,dict(r,rest_days=180)),'html.parser')
    assert caution.select_one('.compact-game-arrow').text=='↓'
    assert caution.select_one('.compact-summary-market') is not None


def test_central_market_agreement_only_combines_confirmed_pure_and_recent_material():
    from core.race_compact_ui import probability_projection,market_summary_material
    v=[dict(no=i,mode='jra',dashboard_marks_ready=True,
            race_context={'race_date':'2026-12-25','surface':'芝'},
            explorer_facts={'runs':[dict(label='前走',date='2026-12-15',finish=2),
                                     dict(label='2走前',date='2026-12-01',finish=3)]}) for i in range(1,7)]
    c={str(i):dict(unified_ai_display_rank=i,ability=90-i,odds=i+1,
                  odds_time='2026/12/25 10:00:00 JST') for i in range(1,7)}
    _,r=probability_projection(v,[],c)
    assert market_summary_material(v[0],r['1'])[0]=='人気一致＋地力近走（参考）'
    assert market_summary_material(dict(v[0],explorer_facts={}),r['1'])[0]=='AI・人気一致（参考）'
    assert market_summary_material(dict(v[0],race_context={'race_date':'2026-12-25','surface':'障'}),r['1']) is None


def test_layer_agreement_reference_uses_existing_complete_orders_only():
    from core.race_compact_ui import (probability_projection, layer_summary_material,
        summary_evaluation_html, summary_display_context, display_marks)
    for mode in ('nar', 'jra'):
        v = [dict(no=i, mode=mode, dashboard_marks_ready=True,
                  axis_kind='new_reference', axis_layer=i,
                  race_context={'surface':'芝' if mode=='jra' else 'ダート'})
             for i in range(1,7)]
        c = {str(i):dict(unified_ai_display_rank=i, ability=100-i, rest_days=1,
                         odds=float(i+1)) for i in range(1,7)}
        before=deepcopy((v,c))
        _,rows=probability_projection(v,[],c)
        h,r=v[0],rows['1']
        assert layer_summary_material(h,r)[0]=='3層AIも1位'
        assert '生成時の保存順位' in layer_summary_material(h,r)[1]
        assert all(layer_summary_material(x,rows[str(x['no'])]) is None for x in v[1:])
        assert (v,c)==before
        baseline={no:{k:x for k,x in row.items() if k!='compact_layer_reference'}
                  for no,row in rows.items()}
        assert display_marks(v,rows)==display_marks(v,baseline)
        assert summary_display_context(h,r)==summary_display_context(h,baseline['1'])
        soup=BeautifulSoup(summary_evaluation_html(h,r),'html.parser')
        assert soup.select_one('.compact-summary-layer').text=='3層AIも1位'
        soup.select_one('.compact-summary-layer').decompose()
        assert str(soup)==str(BeautifulSoup(summary_evaluation_html(h,baseline['1']),'html.parser'))
        # Different 3-layer leader: identify the other horse, not a promotion
        # or a new confidence grade. A replay is explicitly labelled.
        other=deepcopy(v)
        other[0]['axis_layer'],other[3]['axis_layer']=4,1
        _,rr=probability_projection(other,[],c)
        assert layer_summary_material(other[0],rr['1'])[0]=='3層AI1位：4番'
        assert summary_display_context(h,rr['1'])==summary_display_context(h,r)
        caution=BeautifulSoup(summary_evaluation_html(
            other[0],dict(rr['1'],rest_days=180)),'html.parser')
        assert caution.select_one('.compact-summary-layer').text=='3層AI1位：4番'
        assert '長期休養' in caution.get_text() or '180日ぶり' in caution.get_text()
        caution.select_one('.compact-summary-layer').decompose()
        assert str(caution)==str(BeautifulSoup(summary_evaluation_html(
            other[0],dict(rr['1'],rest_days=180,compact_layer_reference=None)),'html.parser'))
        replay=[dict(x,axis_kind='replay') for x in other]
        _,rr=probability_projection(replay,[],c)
        assert layer_summary_material(replay[0],rr['1'])[0]=='3層AI1位：4番（再計算）'
        # A partial or mixed ranking, invalid/tied ranks, cancellation, or
        # a field before the existing marks-ready receipt cannot qualify.
        for mutation in [dict(axis_layer=None),dict(axis_layer=1),dict(axis_layer=True),
                         dict(axis_kind='replay'),dict(axis_kind='unknown'),
                         dict(dashboard_marks_ready=False)]:
            bad=deepcopy(v);bad[-1].update(mutation)
            _,rr=probability_projection(bad,[],c)
            assert all(x['compact_layer_reference'] is None for x in rr.values())
        for fields in [dict(withdrawn=True),dict(unified_ai_display_rank=1),
                       dict(unified_ai_display_rank=None)]:
            bad=deepcopy(c);bad['6'].update(fields)
            _,rr=probability_projection(v,[],bad)
            assert all(x['compact_layer_reference'] is None for x in rr.values())
        _,rr=probability_projection(v[:-1],[],c)
        assert rr['1']['compact_layer_reference'] is None
        if mode=='jra':
            obstacle=[dict(x,race_context={'surface':'障'}) for x in v]
            _,rr=probability_projection(obstacle,[],c)
            assert all(x['compact_layer_reference'] is None for x in rr.values())


@pytest.mark.parametrize('mode',['jra','nar'])
@pytest.mark.parametrize('external_banner',[False,True])
def test_basic_reading_note_is_only_in_existing_collapsed_guide(mode,external_banner):
    from core.prestart_display import KEY
    from core.race_compact_ui import basic_reading_note
    _,_,info,view=field(mode,5)
    if external_banner:
        for i,h in enumerate(view):
            h.update(dashboard_marks_ready=True,
                     dashboard_marks_note='印判定済み（参考）',
                     unified_ai_score_display=dict(status='ready',score=70-i),
                     axis_kind='new_reference',axis_layer=i+1)
            h[KEY]=[.31,.25,.19,.15,.10][i]
    before=deepcopy(view)
    from core.race_explorer_ui import document as comparison_document
    doc=BeautifulSoup(comparison_document(view,info['race_id'],compact=True,table_only=True,
                              external_banner=external_banner),'html.parser')
    basic=doc.select_one('[data-compact-pane="compact-basic"]')
    assert basic and not basic.has_attr('hidden')
    assert not basic.select('.compact-note,.compact-basic-reading-note')
    assert basic.select_one('.compact-swipe-cue').text=='← 横にスワイプ →'
    assert [r['data-compact-no'] for r in basic.select('tbody tr')]==['1','2','3','4','5']
    # Other tabs keep their compact explanatory text.
    assert '着差は秒差' in doc.select_one('[data-compact-pane="compact-recent"] .compact-note').text
    guides=doc.select('.lineup-reading-guide')
    assert len(guides)==1 and not guides[0].has_attr('open')
    assert guides[0].summary.text=='表示の見方・データの注意事項'
    note=doc.select('.compact-basic-reading-note')
    assert len(note)==1 and note[0].parent==guides[0]
    assert note[0].text==basic_reading_note(mode=='jra',marked=external_banner)
    research=doc.select('.compact-material-reading-note')
    if external_banner:
        assert len(research)==1 and research[0].parent==guides[0]
        assert '地方53R・582頭' in research[0].text and '13/19頭' in research[0].text
        assert all(len(row.select('.compact-summary-recent-material'))<=1 for row in basic.select('tbody tr'))
    else:
        assert not research
    assert '指数ゲージ色' not in basic.get_text()
    assert view==before


def test_nar_checks_are_presentation_only_with_original_symbols_in_details():
    from core.race_compact_ui import auto_mark_html, display_marks, probability_projection
    from core.prestart_display import KEY
    from core.race_explorer_columns import columns,records
    from core.race_explorer_ui import document as comparison_document
    _,_,info,view=field('nar',7)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True,unified_ai_score_display=dict(status='ready',score=70-i),
                 axis_kind='new_reference',axis_layer=i+1)
        h[KEY]=[.31,.25,.15,.12,.09,.05,.03][i]
    before=deepcopy(view)
    _,cells=probability_projection(view,*live_projection(view,columns(view),records(view,career=True)))
    original=display_marks(view,cells)
    assert [original[str(i)][0] for i in range(1,8)]==['◎','○','▲','△','△','','']
    for table_only in (False,True):
        doc=BeautifulSoup(comparison_document(view,info['race_id'],compact=True,table_only=table_only,external_banner=True),'html.parser')
        panes=doc.select('[data-compact-pane]')
        if not table_only:panes.append(doc.select_one('#matchup-panel'))
        for pane in panes:
            assert [th.text for th in pane.select('thead th')[:4]]==['枠','馬番','注目','馬名']
            rendered=pane.select('.compact-auto-mark')
            assert [x.text for x in rendered]==['✓']*5+['—','—']
            assert [x['data-auto-mark-original'] for x in rendered]==['◎','○','▲','△','△','','']
            assert [x['data-auto-star'] for x in rendered]==['false']*5+['true','true']
            assert all(x['data-auto-mark-glyph']=='☆' for x in rendered)
        payload=json.loads(doc.select_one('#race-data').string)
        for i,card in enumerate(payload['compact_cards']):
            old=BeautifulSoup(card,'html.parser').select('.compact-original-mark')
            if i<5:
                assert len(old)==1 and original[str(i+1)][0] in old[0].text
                assert '表示のみ✓' in old[0].text
            else:assert not old
        # The original ranking and probability fields in the detail payload
        # are still numeric/unmodified; this is not a stored score.
        assert [h['values']['unified_ai_display_rank'] for h in payload['horses']]==list(range(1,8))
        assert [h['values']['compact_win'] for h in payload['horses']]==pytest.approx([31,25,15,12,9,5,3])
    assert display_marks(view,cells)==original and view==before
    # The central check presentation (including its dynamic star glyph) is
    # unchanged; a NAR static ☆ is never converted to a check.
    marks={'1':('◎','元印の根拠',False),'2':('☆','確認済み末脚',False),'3':('','既存注目馬のみ',True)}
    nar=BeautifulSoup(''.join(auto_mark_html(n,marks,nar_check=True) for n in marks),'html.parser')
    jra=BeautifulSoup(''.join(auto_mark_html(n,marks,check=True) for n in marks),'html.parser')
    assert [x.text for x in nar.select('.compact-auto-mark')]==['✓','☆','—']
    assert [x.text for x in jra.select('.compact-auto-mark')]==['✓','✓','—']
    assert nar.select('.compact-auto-mark')[2]['data-auto-mark-glyph']=='☆'
    assert jra.select('.compact-auto-mark')[2]['data-auto-mark-glyph']=='✓'

def test_point_free_nar_material_guide_stays_collapsed_and_mark_order_unchanged():
    from core.nar_material_display import KEY
    from core.race_explorer_ui import document
    from core.race_compact_ui import display_marks
    from core.race_explorer_ui import records
    _,_,info,view=field('nar',5)
    for i,h in enumerate(view):
        h.update(dashboard_marks_ready=True,dashboard_marks_note='印判定済み（参考）',
                 unified_ai_score_display=dict(status='ready',score=70-i))
    before=deepcopy(view)
    augmented=[dict(h,**{KEY:{'label':'有力','good':['勝・僅差2走'],'caution':[],'unknown':['上がり順位未確認']}}) for h in view]
    assert display_marks(augmented,records(augmented))==display_marks(view,records(view))
    doc=BeautifulSoup(document(augmented,info['race_id'],compact=True,table_only=True,external_banner=True),'html.parser')
    pane=doc.select_one('[data-compact-pane="compact-basic"]')
    assert len(pane.select('.compact-qual-material'))==5
    assert all(x.text=='確認分：有力' for x in pane.select('.compact-qual-material'))
    assert not pane.select('.compact-qual-reading-note')
    note=doc.select_one('.compact-qual-reading-note')
    assert note.parent.name=='details' and not note.parent.has_attr('open')
    assert '馬の能力不足ではありません' in note.text
    assert view==before
