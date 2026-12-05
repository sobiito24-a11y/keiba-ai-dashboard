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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    races = []
    for path in args.archives:
        races.extend(load_keiba(path.read_bytes())["races"])
    report = review(races)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
