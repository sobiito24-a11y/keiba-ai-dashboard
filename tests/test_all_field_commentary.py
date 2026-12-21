from core.all_field_commentary import select, position_context, classify

def row(no, **kwargs):
    return dict(no=str(no), name="馬"+str(no), **kwargs)

def test_low_ability_is_not_excluded_and_no_score_sort():
    field=[row(1,ability_strong=True),row(2,ability_strong=True,index_fit=True,form=True),
           row(9,grade="D",exact=True,level=True,pure_rank=12)]
    assert [(h["no"],h["mark"]) for h in select(field)]==[("2","◎"),("9","✔︎")]
    assert select(field)==select(list(reversed(field)))

def test_no_forced_selection_and_multiple_paths():
    assert select([row(1,ability_strong=True),row(3,position_fit=True)])==[]
    assert classify(row(3,index_fit=True,position_fit=True))[0]=="✔︎"
    assert classify(row(4,ability_strong=True,form=True))[0]=="▲"
    assert classify(row(5,ability_strong=True,index_fit=True,form=True,severe=True))[0]=="✔︎"
    assert classify(row(6,ability_strong=True,index_fit=True,state_support=True))[0]=="○"

def test_pace_context_m_and_nar_h():
    assert position_context("jra","M",3,"先",16,3)[0]
    assert position_context("jra","H",10,"差",16,3)[0]
    assert not position_context("nar","H",10,"差",16,3)[0]
    assert not position_context("jra","S",None,"先",16,3)[0]

def test_duplicate_horse_numbers_abstain():
    assert select([row(1,exact=True,level=True),row(1,exact=True,level=True)])==[]

def test_visible_panel_has_coverage_even_without_candidates(monkeypatch):
    from core import all_field_commentary as mod
    monkeypatch.setattr(mod,"collect",lambda v,p:[row(1)])
    html=mod.render([{}],"M")
    assert "全1頭を確認" in html
    assert "該当馬なし" in html
    assert "予測ペース：M" in html

def test_more_than_five_never_hides_all_candidates(monkeypatch):
    from core import all_field_commentary as mod
    facts=[row(i,exact=True,level=True,reasons=["同条件"],caution=[]) for i in range(1,8)]
    monkeypatch.setattr(mod,"collect",lambda v,p:facts)
    html=mod.render(facts,"M")
    assert "該当 7頭" in html
    assert "ほかの該当馬 2頭" in html
    assert "7番 馬7" in html

def test_new_commentary_is_before_lineup_and_legacy_is_separate():
    import app, inspect
    source=inspect.getsource(app.render_game_prediction)
    assert "render_full_field_commentary(result, view)" not in source
    assert "comparison_view = view" in source
    assert "render_component(comparison_view, rid" in source
    outer=inspect.getsource(app.render_colab_style_result)
    assert "従来の展開・レース考察" not in outer
    assert "render_game_commentary(result)" not in outer

def test_collect_real_projection_shape_without_condition_history(monkeypatch):
    from core import all_field_commentary as mod
    from core import condition_evidence, class_index_context
    monkeypatch.setattr(condition_evidence,"exact_condition_positive",lambda h:(None,None))
    monkeypatch.setattr(class_index_context,"class_display_evidence",lambda h:{"signals":[]})
    view=[]
    for i in range(1,9):
        view.append(dict(no=str(i),name="馬"+str(i),mode="jra",ability_rank=i,
                         corner=i,style="先" if i<4 else "差",
                         distance={"rank":1,"value":80} if i==1 else {},
                         race_context={"race_date":"2026-12-06"},
                         explorer_facts={"runs":[],"training":"未取得"}))
    got=mod.collect(view,"M")
    assert len(got)==8
    assert got[0]["index_fit"] and not got[0]["position_fit"]
    assert not got[0]["exact"] and not got[0]["form"]
    assert mod.select(got)==[]
    assert "該当馬なし" in mod.render(view,"M")
