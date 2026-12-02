from copy import deepcopy
from core.unified_input_audit import class_input_rows, unified_input_audit_html

def test_class_input_audit_readonly_and_no_trial_score():
    view=[dict(no=1,name="<馬>",race_context={"race_date":"2026-12-02"},explorer_facts={"runs":[
        dict(label="前走",date="2026-11-17",venue="大井",race_name="C2九",time_index=35),
        dict(label="2走前",date="2026-11-01",venue="大井",race_name="名称のみ",time_index=10),
        dict(label="3走前",date="2026-12-02",venue="大井",race_name="C2九",time_index=99)]})]
    before=deepcopy(view)
    r=class_input_rows(view)[0]
    assert (r["dated"],r["indexed"],r["classified"])==(2,2,1)
    html=unified_input_audit_html(view)
    assert '旧クラス補正モデルの点数は表示しません' in html and 'C2九' in html and 'クラス未確認' in html
    assert '&lt;馬&gt;' in html and '指数 99' not in html and '試験スコア' not in html
    assert before==view

def test_empty_audit_does_not_invent_inputs():
    html=unified_input_audit_html([])
    assert '全0頭' in html and '旧クラス補正モデルの点数は表示しません' in html
