from copy import deepcopy
from bs4 import BeautifulSoup
from core.past_run_content_reference import evaluation, comment
from core.race_compact_ui import recent_finish_strip
from core.game_ui_frames import newspaper_class_history, merge_class_history


def facts(**kw):
    r=dict(label="前走", date="2026-11-01", venue="東京", race_id="202605040811",
        surface="芝", distance=2000, finish=2, past_head_count=12,
        past_initial_position=1, past_corner4=1, past_late3f_seconds=34.5,
        past_late3f_rank=3, past_late3f_field=12, past_newspaper_comment="先行抜出")
    return dict(r, **kw)


def test_per_run_marks_do_not_force_negative_on_missing():
    current=dict(surface="芝",distance=2000)
    good=facts()
    assert evaluation(good,'2着',.5,'同級',current)[0]=='○'
    assert evaluation(good,'2着',1.1,'同級',current)[0]=='△'
    assert evaluation(good,'2着',None,'同級',current)[0]=='△'
    weak=facts(finish=8,past_initial_position=8,past_corner4=9,past_late3f_rank=11)
    assert evaluation(weak,'8着',1.2,'同級',current)[0]=='×'
    for relation in ['上位',None]:
        assert evaluation(weak,'8着',1.2,relation,current)[0]=='－'
    assert evaluation(weak,'8着',1.2,'同級',dict(surface="芝",distance=2400))[0]=='－'
    assert evaluation(dict(weak,past_late3f_rank=None),'8着',1.2,'同級',current)[0]=='－'
    assert evaluation(weak,'2着',.2,'同級',current)[0] is None


def test_exact_newspaper_text_separate_from_incident_and_identity_matched():
    html='''<link rel="canonical" href="https://race.netkeiba.com/race/newspaper.html?race_id=202606050811"><dl class="HorseList"><dt class="Waku_Horse">2</dt><dt class="HorseName"><a>確認馬</a></dt><dd class="Past_Wrapper"><ul><li class="Past"><span class="Data01">11/01 東京11R</span><a href="/race/202605040811/">過去レース</a><span class="Data04"><span class="Num">2</span></span><span class="Data05">12頭</span><span class="Data09">芝2000</span><span class="Data23">(0.3)</span><span class="Data24">先行抜出</span><span class="Data20">1 1 1 1</span></li></ul></dd></dl>'''
    rows,_=newspaper_class_history(html,"202606050811",{2:"確認馬"},"2026-12-27")
    assert rows["2"][0]["past_newspaper_comment"]=="先行抜出"
    saved=facts(past_newspaper_comment=None)
    merged=merge_class_history([saved],rows["2"],"2026-12-27")
    assert merged[0]["past_newspaper_comment"]=="先行抜出"
    other=merge_class_history([facts(past_newspaper_comment="大外一気")],rows["2"],"2026-12-27")
    assert other[0]["past_newspaper_comment_conflict"] is True
    assert comment(other[0])==(None,None)
    assert not newspaper_class_history(html,"202606050811",{2:"別馬"},"2026-12-27")[0]
    assert not newspaper_class_history(html,"202606050812",{2:"確認馬"},"2026-12-27")[0]


def test_basic_clickable_three_run_presentation_escapes_exact_comment_and_preserves_facts():
    h=dict(name="確認馬", mode="jra", no=2, race_context=dict(date="2026-12-27"),
           explorer_facts=dict(current_condition=dict(surface="芝",distance=2000),runs=[facts(past_newspaper_comment="大外伸も <表示>")]))
    row=dict(run_latest=100,run_latest_finish="2着",run_latest_class="GⅠ",run_latest_margin=.3,
             run_latest_relation="同級")
    before=deepcopy((h,row))
    html=recent_finish_strip(h,row);s=BeautifulSoup(html,'html.parser')
    b=s.select_one('button[data-compact-past-run]')
    assert b.select_one('.compact-past-comment').text=="大外伸も <表示>"
    assert not b.select_one('.compact-run-content-grade')
    assert b.select_one('.compact-mini-late').get_text(' ',strip=True)=='上 34.5 3位'
    assert b.select_one('.compact-past-position').text=="1-1" and '<表示>' not in html
    assert s.select_one('template') and (h,row)==before
    h['explorer_facts']['runs'][0]['date']="2026-12-28"
    assert not BeautifulSoup(recent_finish_strip(h,row),'html.parser').select_one('.compact-past-comment')


def test_actual_jra_saved_newspaper_literal_comments_are_captured():
    from pathlib import Path
    from core.jra_newspaper_horse_history import parse_newspaper_horse_history
    html=(Path(__file__).parent/"fixtures/tanabata_20260712/keiba_data-61.html").read_text(encoding="utf-8")
    r="202603020611"
    parsed=parse_newspaper_horse_history(html,expected_race_id=r)
    names={k:v["name"] for k,v in parsed.items() if v.get("status")=="captured"}
    history,audit=newspaper_class_history(html,r,names,"2026-07-12")
    assert len(history)==len(names)==16 and not audit
    assert sum(bool(x.get("past_newspaper_comment")) for runs in history.values() for x in runs)==70


def test_four_corners_keep_null_slots_and_reject_ambiguous_sequences():
    from core.past_corner_slots import parse, observed
    assert parse("3 3 3 3",12)==[3,3,3,3]
    assert parse("- 14 16 16",18)==[None,14,16,16]
    assert parse("3 3",12) is None and parse("3 3 3",12) is None
    assert parse("3 3 3 13",12) is None
    r=facts(past_corner_slots=[None,2,2,1],past_initial_position=2)
    assert observed(r)==[None,2,2,1]
    assert observed(dict(r,past_corner4=3)) is None
    h=dict(name="確認馬",mode="jra",no=2,race_context=dict(date="2026-12-27"),
          explorer_facts=dict(current_condition=dict(surface="芝",distance=2000),runs=[r]))
    row=dict(run_latest_finish="2着",run_latest_margin=.3,run_latest=100,run_latest_class="GⅠ")
    soup=BeautifulSoup(recent_finish_strip(h,row),'html.parser')
    slots=soup.select('button .compact-past-corner')
    assert [x.text for x in slots]==['－','2','2','1']
    assert not soup.select('button .compact-past-position')
    assert soup.select_one('button .compact-past-comment').text=='先行抜出'


def test_old_shadow_four_slots_join_only_same_horse_and_exact_run_identity():
    from core.past_corner_slots import overlay_saved_shadow
    r=facts(past_corner_slots=None)
    h=dict(name="確認馬",mode="jra",no=2,race_context=dict(date="2026-12-27"),
          explorer_facts=dict(runs=[r]))
    base=[h]
    raw=dict(horse_no="2",horse_name="確認馬",
             recent_runs=[dict(label="前走",date="11/01",venue="東京",surface="芝",distance=2000,finish=2,head_count=12,passing_order="1 1 1 1",source="saved_newspaper_past_block")],
             structured_recent_runs=[dict(values=dict(race_id=r["race_id"],date=r["date"],venue="東京",surface="芝",distance=2000,finish=2,head_count=12),audit={})])
    debug={"jra_newspaper_v2_input_enriched_shadow":{"horses":[raw]}}
    b=deepcopy((base,debug))
    out=overlay_saved_shadow(base,debug,"2026-12-27")
    assert out[0]["explorer_facts"]["runs"][0]["past_corner_slots"]==[1,1,1,1] and (base,debug)==b
    raw["structured_recent_runs"][0]["values"]["race_id"]="202605040812"
    assert overlay_saved_shadow(base,debug,"2026-12-27")==base


def test_nar_descriptive_comments_and_source_precedence():
    from core.past_run_content_reference import generated_comment
    r=facts(venue="高知",race_id="202654110101",surface="ダ",distance=1400,
            past_newspaper_comment=None,past_initial_position=2,past_corner4=1,
            past_corner_slots=[2,2,2,1],finish=4)
    assert generated_comment(r,'4着',.5)=='先行粘る'
    assert generated_comment(r,'4着',1.6)=='先行後退'
    assert generated_comment(dict(r,finish=2),2,2.5)=='前目追走'
    assert generated_comment(dict(r,finish=1,past_initial_position=1),1,-.2)=='逃げ切り'
    assert generated_comment(dict(r,past_initial_position=10,past_corner4=9),4,1.2)=='後方伸びる'
    assert generated_comment(dict(r,past_initial_position=10,past_corner4=9,past_late3f_rank=None),4,1.2)=='後方から浮上'
    assert generated_comment(dict(r,past_corner4=None,past_corner_slots=None),4,.3) is None
    assert generated_comment(dict(r,past_initial_position=None,past_corner4=None),4,.5)=='先行粘る'
    assert generated_comment(dict(r,past_initial_position=None,past_corner4=None,past_corner_slots=[None,None,1,None]),4,.5) is None
    assert generated_comment(dict(r,past_corner_slots_conflict=True),4,.3) is None
    assert generated_comment(r,2,.3) is None
    h=dict(name="確認馬",mode="nar",no=2,race_context=dict(date="2026-12-27"),
           explorer_facts=dict(runs=[r]))
    row=dict(run_latest=100,run_latest_finish="4着",run_latest_class="C3",run_latest_margin=.5)
    soup=BeautifulSoup(recent_finish_strip(h,row),'html.parser')
    b=soup.select_one('button')
    assert b.select_one('.compact-mini-late').get_text(' ',strip=True)=='上 34.5 3位'
    assert b.select_one('.compact-past-comment').text=='先行粘る'
    assert not b.select('.generated-comment-label')
    assert '自動生成' in b.select_one('.compact-past-comment')['title']
    detail=BeautifulSoup(soup.select_one('template').decode_contents(),'html.parser')
    assert '序/4角' not in detail.get_text()
    assert detail.select_one('.generated-comment-label').text=='（自動短評）'
    assert len(detail.select('.compact-past-corner'))==4
    r['past_newspaper_comment']='先行抜出'
    assert BeautifulSoup(recent_finish_strip(h,row),'html.parser').select_one('button .compact-past-comment').text=='先行抜出'
    r['past_newspaper_comment']=None
    r['past_late3f_rank']=None
    assert BeautifulSoup(recent_finish_strip(h,row),'html.parser').select_one('button .compact-mini-late').text=='上 34.5'


def _recent_material_fixture(mode='nar', no=1, *, first4=True):
    records=[]
    for i,(label,date,rid) in enumerate([
        ("前走","2026-12-20","202654122001"),
        ("2走前","2026-12-01","202654120101"),
        ("3走前","2026-11-15","202654111501"),
    ]):
        records.append(facts(label=label,date=date,race_id=rid,
                             finish=2,finish_margin="+0.3",time_index=100-no,
                             past_initial_position=1 if first4 else 2,
                             past_corner_slots=[1 if first4 else None,2,2,1],
                             past_late3f_rank=3 if i<2 else 5))
    h=dict(name="確認馬",mode=mode,no=no,race_context=dict(date="2026-12-30"),
           explorer_facts=dict(runs=records))
    row={}
    for key,r in zip(("run_latest","run_middle","run_old"),records):
        row.update({key:r["time_index"],key+"_finish":"2着",
                    key+"_margin":"+0.3",key+"_date":r["date"]})
    return h,row


def test_recent_materials_are_distinct_same_race_facts_not_evaluation():
    from core.recent_material_display import material, raw_mean_ranks
    from core.race_compact_ui import summary_evaluation_html, summary_display_context, probability_projection
    h,row=_recent_material_fixture(first4=False)
    saved=deepcopy((h,row))
    assert material(h,row)[0]=="4角前・末脚2走"
    result=summary_display_context(h,row)
    soup=BeautifulSoup(summary_evaluation_html(h,row),'html.parser')
    badges=soup.select(".compact-summary-recent-material")
    assert len(badges)==1 and badges[0].text=="4角前・末脚2走"
    assert soup.select_one(".compact-game-copy>b").text==result[0]
    assert soup.select_one(".compact-game-arrow").text=={'strong':'↑','normal':'↗','neutral':'→','caution':'↓'}[result[1]]
    assert (h,row)==saved
    # Missing exact 1角 does not silently stand for that corner.
    h["explorer_facts"]["runs"][1]["past_late3f_rank"]=None
    assert material(h,row)[0]=="4角前・末脚"
    h["explorer_facts"]["runs"][0].update(past_corner_slots=[1,2,2,1],past_initial_position=1)
    assert material(h,row)[0]=="1・4角前・末脚"
    # Rear-half requires observed head count and actual 4角, not today's
    # projected style or an anonymous last position.
    r=h["explorer_facts"]["runs"][0]
    r.update(past_corner_slots=[8,8,8,9],past_initial_position=8,past_corner4=9)
    assert material(h,row)[0]=="後方僅差・末脚"
    r.pop("past_head_count")
    assert material(h,row)[0]=="勝・僅差3走"
    # A complete raw 3-run mean can strengthen confirmed close-run evidence;
    # this is not the displayed/adjusted average or a new score.
    fixtures=[_recent_material_fixture(no=i) for i in range(1,6)]
    view=[h for h,_ in fixtures]; cells={str(h["no"]):r for h,r in fixtures}
    before=deepcopy((view,cells))
    ranks=raw_mean_ranks(view,cells)
    assert ranks=={str(i):i for i in range(1,6)}
    _,out=probability_projection(view,[],cells)
    assert out["1"]["compact_recent_raw_mean_rank"]==1
    assert material(h,dict(row,compact_recent_raw_mean_rank=1))[0]=="僅差等3走・平均上位"
    assert (view,cells)==before
    cells["5"]["run_old"]=None
    assert raw_mean_ranks(view,cells)=={}
    assert raw_mean_ranks(view,cells={"1":row})=={}


def test_recent_material_missing_conflict_mismatched_identity_are_not_positive():
    from core.recent_material_display import material
    h,row=_recent_material_fixture()
    for r in h["explorer_facts"]["runs"]:
        r.update(finish_margin=None,past_late3f_rank=None)
    for key in ("run_latest","run_middle","run_old"):
        row[key+"_margin"]=None
    assert material(h,row) is None
    h,row=_recent_material_fixture()
    row.update(run_latest_date="2026-12-30",run_middle_finish="5着")
    assert material(h,row) is None
    h,row=_recent_material_fixture()
    for r in h["explorer_facts"]["runs"]:
        r.update(past_corner_slots_conflict=True,past_late3f_rank=3)
    assert material(h,row)[0]=="勝・僅差3走"
    h,row=_recent_material_fixture()
    h["explorer_facts"]["runs"][1]["race_id"]=h["explorer_facts"]["runs"][0]["race_id"]
    assert material(h,row) is None
    h,row=_recent_material_fixture()
    for r in h["explorer_facts"]["runs"]:
        r.update(finish=1,finish_margin=None,past_late3f_rank=None)
    for key in ("run_latest","run_middle","run_old"):
        row.update({key+"_margin":None,key+"_finish":"1着"})
    assert material(h,row)[0]=="勝・僅差3走"
    assert material(h,dict(row,withdrawn=True)) is None
    h,row=_recent_material_fixture(mode="jra")
    assert material(h,row)[0]=="4角前・末脚2走" and "研究" not in material(h,row)[1]
    h["race_context"]["surface"]="障害"
    assert material(h,row) is None
