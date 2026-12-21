from core.runner_strengths import badges, extract, LABELS, TAGS
from copy import deepcopy
import unittest
def sample():
    view=[]
    for i in range(1,11):
        runs=[]
        for j in range(3):
            runs.append(dict(label=LABELS[j],date=f'2026-0{8-j}-15',time_index=90-i*2+j,venue='中山' if i%2 else '東京',surface='芝',distance=1600,past_head_count=12,past_corner4=i,passing_order=f'{i}-{i}',finish=1 if i in [2,7] else (3 if i==1 and not j else 5+i%6),past_late3f_rank=11-i))
        view.append(dict(no=i,mode='jra',race_context=dict(date='2026-12-12'),explorer_facts=dict(current_condition=dict(surface='芝',venue='中山',distance=1600),runs=runs)))
    return view
def check_badges():
    v=sample();snap=deepcopy(v);b=badges(v,{})
    assert v==snap and len(b)==10 and '★' in b['2'] and '★' in b['10']
    assert badges([dict(h,mode='nar') for h in v],{})==b
    assert badges([dict(h,win=1,odds=2,popularity=1,rank=1) for h in v],{})==b
    assert '2' not in badges(v,{'2':{'withdrawn':True}})
    assert extract(v[1])['先']>extract(v[0])['先']
    assert all('－' in x for x in badges(v[:4],{}).values())
    v[1]['explorer_facts']['runs'][0]['date']='2026-12-12'
    assert extract(v[1])['先'] is None
    assert all(extract({})[k] is None for k in TAGS)


def check_sparse():
    for mode in ('nar', 'jra'):
        view = sample()
        for h in view:
            h['mode'] = mode
            for r in h['explorer_facts']['runs']:
                r.pop('past_head_count')
                r['surface'] = 'ダート'
            h['explorer_facts']['current_condition']['surface'] = 'ダ'
        row = badges(view, {})['1']
        assert '展' not in row and row.count('<b ') == 4
        assert row.count('>－</b>') == 2
        assert '適' in row and '能' in row
        assert '先' in row and '末' in row
        assert extract(view[0])['適'] is not None


class TestStrengths(unittest.TestCase):
    def test_badges(self):
        check_badges()

    def test_sparse(self):
        check_sparse()
