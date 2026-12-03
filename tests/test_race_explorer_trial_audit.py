from copy import deepcopy
from core.race_explorer_trial_audit import horse_html, race_html, verified_place_audit, _history

def test_history_uses_only_dated_prior_runs_and_no_bridge():
    h = dict(mode='jra', race_context={'race_date':'2026-11-30'}, ability_rank=1,
             explorer_facts={'runs':[
                 {'label':'3走前','date':'2026-10-01','time_index':80},
                 {'label':'2走前','date':'2026-11-30','time_index':99},
                 {'label':'前走','date':'2026-11-10','time_index':92}]})
    before = deepcopy(h)
    assert _history(h) == [80,None,92]
    html = horse_html(h)
    assert '<line ' not in html and '80.0' in html and '92.0' in html
    assert '判定保留' in html and h == before

def test_star_restore_is_not_claimed_as_saved_calculation():
    h = dict(mode='nar', condition_index_display={'star':{'value':86},
             'maximum_source':'dated_saved_same_course_runs'})
    assert '表示用に復元' in horse_html(h)
    assert '再計算はしていません' in horse_html(h)

def test_race_dispersion_and_mode_separation():
    v = [dict(mode='jra', ability=x) for x in [95,94,93,92,90]]
    before = deepcopy(v)
    s = race_html(v, {'pace':'S'})
    assert '1位－2位：1.0点' in s and '1位－5位：5.0点' in s and v == before
    v[0]['ability'] = None
    assert '判定は保留' in race_html(v,{})
    v[0]['mode'] = 'nar'
    assert '競走区分を確認できない' in race_html(v,{})

def test_place_audit_requires_hashes_and_exact_saved_scores():
    from core.independent_ai import predict, digest, artifact
    packet = dict(mode='nar', race_id='test', horses=[
        dict(horse_no=i,name=str(i),pure=80+i,corner4=i) for i in range(1,5)])
    p = predict(packet)
    p['input'] = packet
    inputs = {str(r['horse_no']):r for r in packet['horses']}
    source = {str(r['horse_no']):(r['name'],r['place']) for r in p['horses']}
    out = verified_place_audit(p,inputs,source)
    assert len(out) == 4
    assert len(out['1']['observed'])+len(out['1']['missing']) == 7
    assert '調教評価' not in out['1']['missing']
    assert verified_place_audit(dict(p, input_hash='bad'),inputs,source) == {}
    broken = dict(source); broken['1'] = ('1', .9999)
    assert verified_place_audit(p,inputs,broken) == {}


def test_nar_audit_preserves_provider_label_without_pace_inference():
    v = [dict(mode="nar", ability=80, nar_form_ref_pace="H", netkeiba_pace="H")]
    html = race_html(v, {"netkeiba_pace":"H"})
    assert "netkeiba保存値：H" in html and "信頼性未検証" in html
    assert "前方の消耗" not in html

def test_headline_reasons_only_use_verified_place_contributions():
    from core.race_explorer_trial_audit import independent_reason_html
    h = dict(mode='nar', experimental_place_audit=dict(
        contributions=[('今回の4角想定',-.8,False),('休養間隔',.2,False),('欠損項目',1.,True)],
        missing=['欠損項目'], input_labels={'今回の4角想定':'11番手','休養間隔':'15日'}))
    cells = dict(research_sabcd='D',independent_ai_sabcd_score=.145,independent_ai_rank=9)
    before=deepcopy(h)
    html=independent_reason_html(h,cells)
    assert '14.5 (9位)' not in html and '今回の4角想定：11番手' in html and '休養間隔：15日' in html
    assert '欠損項目 <small>' not in html and h==before
    assert '判定保留' in independent_reason_html(h,{})

def test_age_group_beats_unrelated_grade_and_has_no_general_rank():
    from bs4 import BeautifulSoup
    from core.nar_notebook_logic import race_class_info, race_class_info_from_soup
    for label in ('2歳六 七','3歳三 四','３歳五 六'):
        expected = label.translate(str.maketrans('３','3'))
        soup=BeautifulSoup('<div class="RaceName">'+label+'</div><div class="RaceName">B2</div>', 'html.parser')
        assert race_class_info_from_soup(soup)==(None,expected)
        assert race_class_info(label)==(None,expected)
    assert race_class_info('3歳以上 C2')[1]=='C2'
