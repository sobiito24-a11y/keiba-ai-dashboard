import unittest

from core.ai_score_race_overview import summarize
from core.race_explorer_common import comparison_index_html
from core.race_display_highlights import transfer_display


def horse(no, score, **extra):
    return dict(no=no, unified_ai_score_display=dict(status="ready", score=score), **extra)


class TestScoreOverview(unittest.TestCase):
    def test_order_tie_gap_and_withdrawal(self):
        data = summarize([horse(3, 40), horse(1, 40), horse(2, 31.2),
                          horse(4, 99, withdrawn=True)])
        self.assertEqual(data["rows"], [(40, 1), (40, 3), (31.2, 2)])
        self.assertEqual(data["gap"], 0)
    def test_missing_fails_closed(self):
        self.assertIsNone(summarize([horse(1, 50), horse(2, None), horse(3, 10)]))
    def test_neutral_indices(self):
        self.assertNotIn("◎", comparison_index_html(40, 1, glyphs=False))
        self.assertIn("1位", comparison_index_html(40, 1, glyphs=False))
        self.assertIn("◎", comparison_index_html(40, 1))
    def test_monbetsu_is_venue_not_transfer(self):
        h = horse(1, 20, mode="nar", explorer_facts={"runs":[
            {"label":"前走","date":"2026-11-01","venue":"門別"}]})
        self.assertEqual(transfer_display(h), "前走門別")
        self.assertEqual(summarize([h, horse(2,30), horse(3,40)])["observations"], [(1,"前走門別")])
