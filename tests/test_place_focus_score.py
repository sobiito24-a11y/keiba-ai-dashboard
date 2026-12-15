import unittest
from core import unified_ai_score as score

class PlaceFocusTests(unittest.TestCase):
    def race(self):
        return dict(race_mode="nar", date="2026-12-16", race_id="123",
                    prediction_created_at="2026-12-16T00:00:00Z",
                    horses=[dict(horse_no=i, horse_name=str(i), current_evaluation_rank=i,
                                  nar_win_probability=0.1) for i in range(1, 6)],
                    mobile_snapshot={"independent_ai_v3":{"horses":[
                        dict(horse_no=i, name=str(i), win=0.1, place=p)
                        for i,p in enumerate([.6,.5,.4,.3,.2],1)]}})
    def test_no_direct_win_dependency(self):
        race=self.race()
        a=score.build(race)
        self.assertEqual(a["status"],"ready",a.get("reason"))
        for h in race["horses"]:
            h["nar_win_probability"]=None
            h["odds"]=100
        for h in race["mobile_snapshot"]["independent_ai_v3"]["horses"]:
            h.pop("win")
        b=score.build(race)
        self.assertEqual(a["rows"],b["rows"])
        self.assertEqual(a["inputs_hash"],b["inputs_hash"])
        self.assertEqual(a["version"],score.VERSION)
    def test_archive(self):
        race=self.race()
        p=score.build(race)
        self.assertEqual(p["status"],"ready")
        p["version"]=score.LEGACY_VERSION
        p.pop("record_hash")
        p["record_hash"]=score._digest(p)
        race[score.KEY]=p
        self.assertIs(score.freeze_race(race),race)
        self.assertEqual(score.display_packet(race)["rows"],p["rows"])

if __name__ == "__main__":
    unittest.main()
