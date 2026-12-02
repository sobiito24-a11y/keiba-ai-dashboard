from copy import deepcopy
from core.unified_no_class_trial import compute, from_verified_prediction, trial_html

def test_complete_race_and_no_mutation():
    rows=[dict(no=i,p=p,pure=a) for i,(p,a) in enumerate(zip([.61,.39,.32,.29,.12],[65,59,64,60,52]),1)]
    before=deepcopy(rows)
    result=compute("nar",rows)
    assert len(result)==5 and abs(sum(r["score"] for r in result.values())-3)<1e-12
    assert rows==before and sorted(r["rank"] for r in result.values())==list(range(1,6))
    assert not compute("nar",rows[:3])
    assert not compute("nar",rows+[rows[0]])
    assert not compute("nar",[dict(r,p=None) for r in rows])
    view=[dict(no=str(i),name="<馬>",unified_no_class_trial=result[str(i)]) for i in range(1,6)]
    html=trial_html(view)
    assert '&lt;馬&gt;' in html and '新統合AI（クラス補正なし・試験版）' in html
    assert '試験値未取得' not in html
    assert '試験値未取得' in trial_html(view[:-1])

def test_requires_verified_packet_and_post_training_date():
    inputs={str(i):dict(pure=50+i) for i in range(1,6)}
    source={str(i):(str(i),.3) for i in range(1,6)}
    audit={str(i):{} for i in range(1,6)}
    p=dict(mode="nar",input=dict(post_time="2026-12-02T12:00:00+09:00"))
    assert len(from_verified_prediction(p,inputs,source,audit))==5
    assert not from_verified_prediction(p,inputs,source,{})
    p["input"]["post_time"]="2026-11-25T12:00:00+09:00"
    assert not from_verified_prediction(p,inputs,source,audit)
