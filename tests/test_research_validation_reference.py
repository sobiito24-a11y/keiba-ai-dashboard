from core.research_validation_reference import validation_reference_html

def test_research_evidence_is_mode_specific_and_not_a_new_score():
    jra = validation_reference_html('jra')
    nar = validation_reference_html('nar')
    assert '61レース・877頭、2日' in jra
    assert '184レース・2005頭、6日' in nar
    assert '中央の実4角位置との照合は未検証' in jra
    assert '340頭' not in jra and '340頭' in nar
    assert '採点項目・係数は変更していません' in jra
    assert validation_reference_html('unknown') == ''
