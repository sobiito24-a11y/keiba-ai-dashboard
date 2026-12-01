from copy import deepcopy
from core.race_explorer_visuals import ai_score_html

def test_continuous_saved_ai_score_view():
    view=[dict(no=6,name="6番",ability=60.9),dict(no=8,name="8番",ability=62.6),dict(no=2,name="未取得馬",ability=99)]
    cells={"6":dict(independent_ai_sabcd_score=.288,independent_ai_rank=6,research_sabcd="C"),
           "8":dict(independent_ai_sabcd_score=.318,independent_ai_rank=5,research_sabcd="B"),"2":{}}
    original=deepcopy((view,cells))
    html=ai_score_html(view,cells)
    assert 'width:28.800000%' in html and 'width:31.800000%' in html
    assert 'C / 6位' in html and 'B / 5位' in html
    assert html.index('data-horse-no="8"') < html.index('data-horse-no="6"') < html.index('data-horse-no="2"')
    assert '99.0' not in html and '新統合AIではなく' in html
    assert (view,cells)==original

def test_invalid_scores_not_replaced_by_ability():
    view=[dict(no=1,name="<馬>",ability=88)]
    html=ai_score_html(view,{"1":dict(independent_ai_sabcd_score=1.2,independent_ai_rank=1,research_sabcd="A")})
    assert '未取得' in html and 'width:120' not in html and '&lt;馬&gt;' in html
