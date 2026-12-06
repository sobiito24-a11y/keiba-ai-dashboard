from core.clock_reference_display import sample,reference,label,delta_label
from core.past_clock_evidence import compact_html

def test_bundled_sample_and_literal_class_date_guard():
    rows=sample()
    assert len(rows)==175 and all(len(r[10])==len(r[11])==3 for r in rows)
    run=dict(date="2026-12-01",race_id="202655120101",venue="佐賀",surface="ダ",
        distance=1400,past_turn="右",past_going="良",past_pace="M",class_raw="C2",finish_time="1:32.5")
    ref=reference(run,"2026-12-06")
    assert ref["races"]==3 and ref["time"]==92.0
    assert delta_label(ref)=="参考比 -0.5秒"
    assert reference(dict(run,date="2026-12-06"),"2026-12-06") is None
    assert reference(dict(run,class_raw="C1"),"2026-12-06")!=ref
    assert reference(dict(run,past_pace=None),"2026-12-06") is None
    assert reference(run,"2026-11-01") is None
    html=compact_html({"run_latest_finish_time":"1:32.5","run_latest_clock_reference":ref},"run_latest")
    assert "参考中央値 1:32.0（3R）" in html
    assert "参考比 -0.5秒" in html

def test_small_samples_show_median_not_delta():
    row=sample()[0]
    run=dict(date="2026-12-01",race_id="202601010999",venue="札幌",surface="芝",
             distance=1800,past_turn="右A",past_going="良",past_pace="S",class_raw="新馬",finish_time="1:48.5")
    ref=reference(run,"2026-12-06",rows=[row])
    assert ref["races"]==1 and ref["delta"] is None
    assert "1R" in label(ref)
    assert delta_label(ref) is None


def test_missing_reference_does_not_fill_cell_with_repeated_warning():
    cells={"run_latest_finish_time":"1:32.5","run_latest_clock_reference":{"races":0}}
    html=compact_html(cells,"run_latest")
    assert "1:32.5" in html and "基準不足" not in html and "参考中央値" not in html
