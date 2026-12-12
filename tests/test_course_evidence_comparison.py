from core.course_evidence_comparison import (
    best_course, course_html, evidence, evidence_cell, evidence_tabs, live_projection,
)

def runner(venue="園田", distance=1400, mode="nar"):
    return {
        "no": 1, "name": "試験馬", "mode": mode,
        "race_context": {"race_date": "2026-12-11"},
        "explorer_facts": {
            "current_condition": {"venue": venue, "surface": "ダ", "distance": distance},
            "runs": [
                {"label": "前走", "date": "2026-12-01", "finish": "2着",
                 "venue": venue, "surface": "ダ", "distance": distance,
                 "finish_time": "1:30.4", "past_going": "良",
                 "past_late3f_rank": 2, "past_late3f_field": 10,
                 "past_head_count": 10, "past_late3f_seconds": 37.2},
                {"label": "2走前", "date": "2026-11-20", "finish": "4着",
                 "venue": venue, "surface": "ダ", "distance": distance,
                 "finish_time": "1:28.0", "past_going": "重",
                 "past_late3f_rank": 4, "past_late3f_field": 10,
                 "past_late3f_seconds": 38.2},
                {"label": "3走前", "date": "2026-12-11", "finish": "1着",
                 "venue": venue, "surface": "ダ", "distance": distance,
                 "finish_time": "1:25.0", "past_going": "良",
                 "past_late3f_rank": 1, "past_late3f_field": 10,
                 "past_late3f_seconds": 36.0},
            ],
        },
    }

def test_course_only_single_observed_best():
    h=runner()
    b=best_course(h)
    assert (b["method"],b["hits"],b["races"]) == ("4角想定",70,104)
    html=course_html([h])
    assert "67.3%" in html and "純能力" not in html and "基本複合" not in html
    assert "配点・並び順・選択馬は変更しません" in html

def test_course_tie_uses_simpler_and_insufficient_stays_unknown():
    assert best_course(runner("船橋",1200))["method"] == "純能力"
    assert best_course(runner("園田",820))["provisional"] is True
    assert best_course(runner("東京",1600,"jra"))["provisional"] is True
    assert "参考値・比較30R未満" in course_html([runner("園田",820)])
    assert best_course(runner("札幌",1700,"jra")) is None
    assert "共通比較 0R" in course_html([runner("札幌",1700,"jra")])
    h=runner()
    h["race_context"]["race_date"]="2026-12-10"
    assert "当時の発走前情報ではありません" in course_html([h])

def test_dated_clock_late_and_no_grade_mutation():
    h=runner()
    row={"rank": 2, "condition_attention": "同級好走", "research_sabcd": "A",
         "independent_ai_sabcd_score": .523}
    e=evidence(h,row)
    assert e["evidence_clock"] == 90.4
    assert (e["evidence_late_count"],e["evidence_late_n"]) == (1,2)
    assert e["evidence_ai_points"] == 52.300000000000004 or round(e["evidence_ai_points"],1)==52.3
    schema=[{"key":"research_sabcd","label":"SABCD","type":"grade"},
            {"key":"ability","label":"純能力","type":"number","table_hidden":True}]
    original={"1":row}
    cols,cells=live_projection([h],schema,original)
    assert "research_sabcd" not in [s["key"] for s in cols]
    assert not next(s for s in cols if s["key"]=="ability")["table_hidden"]
    assert original["1"] == row and "evidence_clock" not in row
    assert "1:30.4" in evidence_cell(cells["1"],"evidence_clock")
    assert "実績比較" in evidence_tabs([h],cells)

def test_missing_and_invalid_observations_are_not_zero():
    h=runner()
    h["explorer_facts"]["runs"]=[]
    e=evidence(h,{"condition_attention":"未確認","independent_ai_sabcd_score":1.5})
    assert e["evidence_clock"] is None and e["evidence_late_count"] is None
    assert e["evidence_ai_points"] is None
    assert "未取得" in evidence_cell(e,"evidence_clock")


def test_all_courses_and_exact_sort_label():
    from core.course_research_data import COURSES
    from core.course_evidence_comparison import SORT_KEYS, METHODS
    assert len(COURSES) == 150
    assert sum(row[1] > 0 for row in COURSES.values()) == 113
    assert sum(row[1] >= 30 for row in COURSES.values()) == 19
    for (mode,venue,surface,distance), row in COURSES.items():
        h=runner(venue,distance,mode)
        h["explorer_facts"]["current_condition"]["surface"]=surface
        best=best_course(h)
        if not row[1]:
            assert best is None
        else:
            assert best["method"] == METHODS[SORT_KEYS.index(best["sort_key"])]
            assert best["hits"] == max(row[2:])
    h=runner("名古屋",1500)
    b=best_course(h)
    assert (b["method"],b["sort_key"],b["hits"],b["races"]) == ("独立AI馬券内参考値","evidence_ai_points",60,109)
    assert "55.0%" in course_html([h])

def test_frozen_reference_sort_and_no_future_leak():
    from copy import deepcopy
    from core.course_basic_reference import reference_scores, percentile
    assert percentile([1,2,2,None]) == [1/3,2.5/3,2.5/3,None]
    assert percentile([1,2,2,None],False) == [1,1.5/3,1.5/3,None]
    view=[dict(runner(),no=i) for i in range(1,5)]
    rows={str(i):dict(ability=100-i,corner=i,distance=100-i) for i in range(1,5)}
    old=deepcopy((view,rows))
    scores=reference_scores(view,rows)
    assert all(v is not None and 0<v<100 for v in scores.values())
    assert list(scores.values()) == sorted(scores.values(),reverse=True)
    assert (view,rows)==old
    for h in view:h["race_context"]["race_date"]="2026-12-10"
    assert all(v is None for v in reference_scores(view,rows).values())
    for h in view:h["race_context"]["race_date"]="2026-12-11"
    rows["1"]["corner"]=None
    assert all(v is None for v in reference_scores(view,rows).values())


def test_jra_sort_reference_uses_common_sample_surface_not_tiny_course():
    from core.course_evidence_comparison import jra_sort_reference
    h=runner("中京",1800,"jra")
    ref=jra_sort_reference([h])
    assert (ref["sort_key"],ref["direction"],ref["scope"],ref["hits"],ref["races"]) == (
        "evidence_ai_points","降順","中央ダート",49,123)
    html=course_html([h])
    assert "最初に見る並び順：独立AI馬券内参考値（降順）" in html
    assert "39.8%" in html and "49/123R" in html and "共通比較 0R" in html
    h["explorer_facts"]["current_condition"]["surface"]="芝"
    ref=jra_sort_reference([h])
    assert (ref["sort_key"],ref["scope"],ref["hits"],ref["races"]) == ("evidence_base_mix","中央芝",56,128)
    assert "43.8%" in course_html([h])
    assert "現行固定再学習値そのものの実績ではありません" in course_html([h])
    h["explorer_facts"]["current_condition"]={}
    ref=jra_sort_reference([h])
    assert (ref["scope"],ref["hits"],ref["races"]) == ("中央全体",103,251)


def test_jra_sort_reference_fallback_only_complete_current_values():
    from core.course_evidence_comparison import jra_sort_reference
    from copy import deepcopy
    view=[dict(runner("中京",1800,"jra"),no=i) for i in range(1,5)]
    cells={str(i):dict(ability=100-i,corner=i,evidence_ai_points=None,evidence_base_mix=50-i) for i in range(1,5)}
    before=deepcopy((view,cells))
    ref=jra_sort_reference(view,cells)
    assert (ref["sort_key"],ref["hits"],ref["races"],ref["fallback"]) == ("evidence_base_mix",47,123,True)
    assert "利用可能な次点" in course_html(view,cells)
    assert (view,cells)==before
    for row in cells.values():row["evidence_base_mix"]=None
    ref=jra_sort_reference(view,cells)
    assert (ref["sort_key"],ref["direction"],ref["hits"]) == ("corner","昇順",41)
    cells["1"]["corner"]=None
    assert jra_sort_reference(view,cells)["sort_key"] == "ability"
    cells["1"]["ability"]=None
    assert jra_sort_reference(view,cells) is None
    assert "判定保留" in course_html(view,cells)


def test_jra_sort_reference_course_threshold_and_nar_unchanged(monkeypatch):
    from core import course_evidence_comparison as c
    monkeypatch.setitem(c.COURSES,("jra","中京","ダ",1800),(50,30,11,19,15,12))
    ref=c.jra_sort_reference([runner("中京",1800,"jra")])
    assert (ref["scope"],ref["sort_key"],ref["hits"]) == ("同コース","corner",19)
    assert c.jra_sort_reference([runner()]) is None
