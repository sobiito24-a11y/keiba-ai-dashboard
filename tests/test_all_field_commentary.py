from core.all_field_commentary import select

def row(no, grade, exact=False, level=False, position_fit=False, recent_top3=False, pure_rank=1):
    return dict(no=str(no), name="馬"+str(no), grade=grade, exact=exact, level=level,
                position_fit=position_fit, recent_top3=recent_top3, pure_rank=pure_rank)

def test_low_ability_with_two_conditions_is_not_excluded():
    field = [row(1,"A"),row(2,"A",True,True),row(9,"D",True,True,pure_rank=12)]
    assert [(h["no"],h["mark"]) for h in select(field)] == [("2","◎"),("9","✔︎")]
    assert select(field)==select(list(reversed(field)))

def test_no_forced_selection_or_ability_order():
    assert select([row(1,"S"),row(2,"A"),row(3,"D",position_fit=True)]) == []
    assert select([row(3,"C",True,False,True,True)])[0]["mark"]=="✔︎"

def test_duplicate_horse_numbers_abstain():
    assert select([row(1,"A",True,True),row(1,"D",True,True)]) == []

def test_visible_panel_has_coverage_even_without_candidates(monkeypatch):
    from core import all_field_commentary as mod
    monkeypatch.setattr(mod,"collect",lambda v,p:[dict(row(1,"A"), reasons=[], caution=[])])
    html=mod.render([{}],"M")
    assert "全1頭を確認" in html
    assert "該当馬なし" in html
    assert "予測ペース：M" in html

def test_new_commentary_is_before_lineup_and_legacy_is_separate():
    import app, inspect
    source=inspect.getsource(app.render_game_prediction)
    assert source.index("render_full_field_commentary(result, view)") < source.index("render_component(view, rid")
    outer=inspect.getsource(app.render_colab_style_result)
    assert "従来の展開・レース考察" in outer
    assert "render_game_commentary(result)" in outer
