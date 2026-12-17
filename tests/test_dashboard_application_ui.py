from __future__ import annotations

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


class DashboardApplicationUiTest(unittest.TestCase):
    def test_initial_screen_has_new_and_saved_prediction_flows(self) -> None:
        app = AppTest.from_file(ROOT / "app.py", default_timeout=15).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "Keiba AI Dashboard")
        from core.dashboard_application import RESUME_RELEASE
        import ast
        tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
        display_release = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DASHBOARD_DISPLAY_RELEASE" for t in n.targets))
        self.assertEqual(RESUME_RELEASE, display_release)
        from core.race_explorer_ui import COMPARISON_UI_RELEASE
        self.assertEqual(COMPARISON_UI_RELEASE, display_release)
        self.assertTrue(any(c.value.startswith("画面更新版 "+display_release+" ｜") for c in app.caption))
        self.assertIn("新規一括予想", app.radio[0].options)
        self.assertIn("保存した予想を開く", app.radio[0].options)
        self.assertTrue(any(button.label == "一括予想データ作成" for button in app.button))


if __name__ == "__main__":
    unittest.main()
