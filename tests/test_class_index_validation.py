from core.class_index_validation import compare_scores


def fixtures():
    predictions = [dict(race_id='r1', date='2026-12-01', mode='nar', horse_no=i,
                        baseline=a, shadow=b, grade='C')
                   for i,(a,b) in enumerate(zip([.8,.7,.6,.3],[.3,.8,.7,.6]),1)]
    results = [dict(race_id='r1',horse_no=i,finish=f,source='official_fixture')
               for i,f in enumerate([4,1,2,3],1)]
    return predictions,results


def test_paired_comparison():
    p,r=fixtures()
    out=compare_scores(p,r,trained_through='2026-11-30')['modes']['nar']
    assert out['races']==1 and out['horses']==4
    assert out['metrics']['baseline']['top1']['top3_rate']==0
    assert out['metrics']['shadow']['top3']['top3_rate']==1
    assert sum(v['n'] for v in out['changes'])==4


def test_incomplete_excluded():
    p,r=fixtures()
    out=compare_scores(p,r[:-1],trained_through='2026-11-30')
    assert not out['modes'] and out['excluded']['incomplete_results']==1
    p[0]['shadow']=None
    assert compare_scores(p,r,trained_through='2026-11-30')['excluded']['incomplete_scores']==1


def test_time_split():
    p,r=fixtures()
    assert compare_scores(p,r,trained_through='2026-12-01')['excluded']['not_holdout']==1


def test_missing_source():
    p,r=fixtures();r[0]['source']=''
    assert compare_scores(p,r,trained_through='2026-11-30')['excluded']['incomplete_results']==1
