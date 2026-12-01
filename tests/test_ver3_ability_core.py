from __future__ import annotations

import inspect
import unittest

from core.ver3_ability import VER3_ABILITY_WEIGHTS, calculate_ver3_ability_core


class Ver3AbilityCoreTest(unittest.TestCase):
    def test_formula_uses_only_six_historical_time_indexes(self) -> None:
        self.assertEqual(
            VER3_ABILITY_WEIGHTS,
            {
                "recent_average": 0.15,
                "star_index": 0.30,
                "recent_best": 0.20,
                "latest_index": 0.15,
                "distance_index": 0.10,
                "course_index": 0.10,
            },
        )
        self.assertAlmostEqual(sum(VER3_ABILITY_WEIGHTS.values()), 1.0)
        self.assertEqual(
            set(inspect.signature(calculate_ver3_ability_core).parameters),
            {
                "recent_average",
                "star_index",
                "recent_best",
                "latest_index",
                "distance_index",
                "course_index",
            },
        )
        score = calculate_ver3_ability_core(
            recent_average=80,
            star_index=100,
            recent_best=90,
            latest_index=88,
            distance_index=84,
            course_index=82,
        )
        self.assertAlmostEqual(score, 89.8)


class StarFallbackPolicyTest(unittest.TestCase):
    def test_jra_individual_fallback_preserves_observed_star(self):
        from core.ver3_ability import jra_star_component
        self.assertEqual(jra_star_component(100, 80, 70), 100)
        self.assertEqual(jra_star_component(None, 80, 70), 80)
        self.assertEqual(jra_star_component(float("nan"), None, 70), 70)
        self.assertEqual(jra_star_component(0, 80, 70), 0)

    def test_nar_local_history_required(self):
        from core.ver3_ability import nar_star_component
        local = [{"race_id":"1", "racecourse":"大井", "value":-5},
                 {"race_id":"2", "racecourse":"大井", "value":0}]
        def evaluate(runs, venue="大井"):
            return nar_star_component(None, -2.5, 12, current_venue=venue, past_runs=runs)
        self.assertEqual(evaluate(local), -2.5)
        self.assertEqual(evaluate(local[:1]), 12)
        self.assertEqual(evaluate([local[0], local[0]]), 12)
        self.assertEqual(evaluate(local + [{"race_id":"3","racecourse":"船橋","value":8}]), 12)
        self.assertEqual(evaluate(local + [{"race_id":"3","value":8}]), 12)
        self.assertEqual(evaluate(local, None), 12)
        self.assertEqual(evaluate(local + [{"racecourse":"船橋","value":None}]), -2.5)
        self.assertEqual(nar_star_component(-10, -2.5, 12, current_venue="大井", past_runs=local), -10)
        self.assertEqual(nar_star_component(None, None, 12, current_venue="大井", past_runs=local), 12)

    def test_individual_substitute_changes_only_star_component(self):
        from core.ver3_ability import jra_star_component
        base = dict(recent_average=80, recent_best=90, latest_index=88,
                    distance_index=84, course_index=82)
        before = calculate_ver3_ability_core(star_index=70, **base)
        after = calculate_ver3_ability_core(star_index=jra_star_component(None,80,70), **base)
        self.assertAlmostEqual(after - before, 3.0)


if __name__ == "__main__":
    unittest.main()
