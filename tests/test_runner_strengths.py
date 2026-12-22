from core.runner_strengths import apply_e, e_scores, KEY, LABELS, notice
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
class TestStrengths(unittest.TestCase):
    def setUp(self):
        self.v = [dict(h, name=str(h["no"]), **{KEY:dict(status="ready",score=50)}) for h in sample()]

    def test_rank(self):
        before = deepcopy(self.v)
        out = apply_e(self.v)
        self.assertEqual(self.v, before)
        self.assertEqual(sorted(h["e_rank"] for h in out), list(range(1,11)))
        self.assertIn("本命候補", notice(out))
        self.assertIs(apply_e(out), out)
        self.assertEqual([h["e_rank"] for h in out],
                         [h["e_rank"] for h in apply_e([dict(h, odds=9, finish=3, win=.7) for h in self.v])])

    def test_neutral(self):
        self.assertFalse(e_scores([50]*5, [dict(能=1)]*4+[{}]))
        f = [dict(能=1, 末=i) for i in range(5)]
        s = e_scores([50]*5, f)
        self.assertTrue(s[0] < s[2] < s[4])
        self.assertEqual(s[2], e_scores([50]*5, [dict(能=1)]*5)[0])

    def test_guard(self):
        for changes in [dict(mode="nar"), dict(withdrawn=True), dict(no=2), {KEY: {}}]:
            v = [dict(self.v[0], **changes)] + self.v[1:]
            self.assertIs(apply_e(v), v)
        for h in self.v:
            h["explorer_facts"]["runs"][0]["date"] = h["race_context"]["date"]
        self.assertIs(apply_e(self.v), self.v)
        self.assertEqual(notice([dict(mode="nar")]), "")
