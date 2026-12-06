"""Read saved .keiba results without modifying them.

Usage: python -m tools.review_display_evidence path/to/day.keiba --out report.json
The input must contain the separately verified race_results_v1 overlay to
calculate outcomes. Missing result overlays only contribute to coverage.
"""
import argparse
import json
from pathlib import Path
from core.prediction_snapshot import load_keiba
from core.display_evidence_review import review
from core.class_index_reference_research import report as class_index_report
from core.youth_evaluation_trial import review as youth_review
from core.past_clock_reference import report as clock_report
from core.venue_clock_research import report as venue_clock_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--youth-legacy-reference", action="store_true", help="Separate retrospective youth results with unverified source acquisition")
    args = parser.parse_args()
    races = []
    for path in args.archives:
        races.extend(load_keiba(path.read_bytes())["races"])
    report = review(races)
    report['class_index_reference'] = class_index_report(races)
    report['past_clock_reference'] = clock_report(races)
    report['venue_clock_research'] = venue_clock_report(races)
    report['youth_trial'] = youth_review(races, allow_legacy=args.youth_legacy_reference)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
