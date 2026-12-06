from core.game_ui_frames import newspaper_frames


def page(entries, rid="202608040511"):
    return f'<link rel="canonical" href="https://race.netkeiba.com/race/newspaper.html?race_id={rid}">' + entries


def horse(no, frame, name="テスト"):
    return f'<dl class="HorseList"><dt class="Waku{frame}">{frame}</dt><dt class="Waku_Horse">{no}</dt><dt class="HorseName Waku{frame}"><a>{name}</a></dt></dl>'


def test_explicit_frames_not_inferred_from_field_size():
    frames, audit = newspaper_frames(page(horse(16, 8)+horse(18, 8)), "202608040511", {16:"テスト",18:"テスト"})
    assert [v["frame"] for v in frames.values()] == [8,8]
    assert not audit


def test_race_and_name_must_match():
    assert not newspaper_frames(page(horse(1,1)),"202608040512",{1:"テスト"})[0]
    assert not newspaper_frames(page(horse(1,1)),"202608040511",{1:"別馬"})[0]


def test_missing_frame_not_inferred_from_horse_name_colour():
    markup=horse(1,1).replace('<dt class="Waku1">1</dt>','')
    assert not newspaper_frames(page(markup),"202608040511",{1:"テスト"})[0]


def test_conflicting_frame_and_duplicate_numbers_rejected():
    markup=horse(1,1).replace('<dt class="Waku1">1</dt>','<dt class="Waku1">2</dt>')
    assert not newspaper_frames(page(markup),"202608040511",{1:"テスト"})[0]
    assert not newspaper_frames(page(horse(1,1)+horse(1,2)),"202608040511",{1:"テスト"})[0]


def test_history_is_not_used_and_inputs_unchanged():
    names={1:"テスト"}
    html=page(horse(1,1))+'<table><tr><td class="Waku8">8</td></tr></table>'
    frames,_=newspaper_frames(html,"202608040511",names)
    assert frames["1"]["frame"] == 1
    assert names == {1:"テスト"}


def test_uploaded_zip_uses_html_race_id_not_filename():
    from io import BytesIO
    from zipfile import ZipFile
    from core.game_ui_uploads import uploaded_frames
    b=BytesIO()
    with ZipFile(b,'w') as z:z.writestr('競馬新聞.html',page(horse(1,1)))
    b.name='新聞.zip'
    frames,audit=uploaded_frames({'dashboard_batch_uploads':[b]},'202608040511',{1:'テスト'})
    assert frames['1']['frame']==1 and not audit


def test_bad_zip_does_not_break_prediction_display():
    from io import BytesIO
    from core.game_ui_uploads import uploaded_frames
    b=BytesIO(b'not a zip');b.name='broken.zip'
    frames,audit=uploaded_frames({'dashboard_batch_uploads':[b]},'202608040511',{1:'テスト'})
    assert frames=={} and audit

def test_five_run_history_is_separate_and_dated(monkeypatch):
    from core.game_ui_frames import newspaper_class_history, merge_class_history
    from core import newspaper_v2_enrichment as enrichment
    runs = [dict(date=f"2026-07-{d:02}",race_id=f"2026080405{d:02}",
                 venue="大井",surface="ダ",distance=1200,race_data2="C3二",finish=2)
            for d in [25,20,15,10,5]]
    def parser(html, limit=3):
        return {"1":runs[:limit]}
    monkeypatch.setattr(enrichment,"newspaper_runs",parser)
    html=page(horse(1,1))
    history,_=newspaper_class_history(html,"202608040511",{1:"テスト"},"2026-08-04")
    assert len(history["1"]) == 5
    assert not newspaper_class_history(html,"202608040512",{1:"テスト"},"2026-08-04")[0]
    assert not newspaper_class_history(html,"202608040511",{1:"別馬"},"2026-08-04")[0]
    assert len(newspaper_class_history(html,"202608040511",{1:"テスト"},"2026-07-20")[0]["1"])==3
    saved=[dict(date="2026-07-25",finish=2,time_index=0)]
    merged=merge_class_history(saved,history["1"],"2026-08-04")
    assert len(merged)==5 and merged[0]["time_index"]==0 and saved[0]["time_index"]==0

def test_five_run_actual_html_parser_keeps_three_run_default():
    from core.game_ui_frames import newspaper_class_history
    from core.newspaper_v2_enrichment import newspaper_runs
    blocks = []
    for d in (25,20,15,10,5):
        blocks.append(f'<li class="Past"><div class="Data01">07/{d:02} 大井 4R</div>'
                      f'<a href="https://db.netkeiba.com/race/20264407{d:02}04/">結果</a>'
                      '<div class="Data03">C3二</div><div class="Data04"><span class="Num">2</span></div>'
                      '<div class="Data09">ダ1400</div></li>')
    entry = horse(1,1).replace('</dl>','<dd><ul class="Past_Wrapper">'+''.join(blocks)+'</ul></dd></dl>')
    html = page(entry)
    assert len(newspaper_runs(html)["1"]) == 3
    hist, _ = newspaper_class_history(html,"202608040511",{1:"テスト"},"2026-08-04")
    assert len(hist["1"]) == 5
    assert hist["1"][-1]["date"] == "2026-07-05"
    assert hist["1"][-1]["class_raw"] == "C3二"
    assert hist["1"][-1]["finish"] == 2 and hist["1"][-1]["time_index"] is None

def test_missing_class_is_filled_without_overwriting_saved_index_or_finish():
    from core.game_ui_frames import merge_class_history, supplement_class_facts
    from core.race_explorer_columns import _past_class
    saved = dict(date="2026-11-20", venue="大井", distance="1200m", surface="ダ",
                 finish="1着", time_index=60, race_name="黄葉特別競走", class_raw="未取得")
    paper = dict(date="2026-11-20", venue="大井", distance=1200, surface="ダ",
                 finish=1, race_id="202644112010", race_name="黄葉特別競走(C1五)",
                 time_index=None, source="newspaper_past_block")
    facts = dict(runs=[dict(saved, label="前走")], saved_class_history=[saved])
    supplement_class_facts(facts, [paper], "2026-12-02")
    for row in (facts["runs"][0], facts["saved_class_history"][0]):
        assert _past_class(row, "nar") == "C1五"
        assert row["finish"] == "1着" and row["time_index"] == 60
    assert saved["class_raw"] == "未取得"
    for conflict in (dict(paper, finish=2), dict(paper, distance=1400), dict(paper, venue="川崎")):
        assert _past_class(merge_class_history([saved], [conflict], "2026-12-02")[0], "nar") is None


def test_newspaper_title_link_fallback():
    from core.game_ui_frames import newspaper_class_history
    from core.race_explorer_columns import _past_class
    entry = horse(1,1).replace('</dl>', '<dd><ul class="Past_Wrapper"><li class="Past">'
        '<div class="Data01">07/25 大井 4R</div><a href="https://db.netkeiba.com/race/202644072504/">黄葉特別競走(C1五)</a>'
        '<div class="Data04"><span class="Num">1</span></div><div class="Data09">ダ1200</div>'
        '</li></ul></dd></dl>')
    history, _ = newspaper_class_history(page(entry), "202608040511", {1:"テスト"}, "2026-08-04")
    assert _past_class(history["1"][0], "nar") == "C1五"


def test_past_margin_heads_and_late3f_from_matching_html():
    from core.game_ui_frames import newspaper_class_history, merge_class_history
    entry=horse(1,1).replace("</dl>",'<dd><ul class="Past_Wrapper"><li class="Past">'
        '<span class="Data01">07/25 大井 4R</span><a href="https://db.netkeiba.com/race/202644072504/">2歳</a>'
        '<span class="Data04"><span class="Num">5</span></span><span class="Data05">16頭</span>'
        '<span class="Data09">ダ1400</span><span class="Data23">(0.2)</span>'
        '<span class="Data11">稍</span><span class="Data12">1:28.6</span><span class="Data13">H</span>'
        '<span class="Data19">前35.1</span><span class="Data20">- - 6 5</span>'
        '<span class="Data21 RankData_7"><span>後</span>38.6</span></li></ul></dd></dl>')
    history,_=newspaper_class_history(page(entry),"202608040511",{1:"テスト"},"2026-08-04")
    row=history["1"][0]
    assert row["past_head_count"]==16 and row["finish_margin"]=="+0.2"
    assert row["past_late3f_seconds"]==38.6 and "late3f_rank" not in row
    assert row["finish_time"]=="1:28.6" and row["past_pace"]=="H"
    assert row["past_going"]=="稍重" and row["past_corner4"]==5 and row["past_early3f_seconds"]==35.1
    assert merge_class_history([dict(row,time_index=65,past_head_count=None)], [row],"2026-08-04")[0]["past_head_count"]==16
