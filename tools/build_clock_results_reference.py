"""Build a retrospective reference from complete result CSVs.
Usage: python -m tools.build_clock_results_reference results.csv --cutoff 2026-12-06 --out clock.json
"""
import argparse
import json
from datetime import date
from pathlib import Path
from core.complete_clock_results import read_csv, report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files",nargs="+",type=Path)
    parser.add_argument("--cutoff",required=True,type=date.fromisoformat)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    rows=[row for path in args.files for row in read_csv(path)]
    args.out.write_text(json.dumps(report(rows,args.cutoff),ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")

if __name__=="__main__":
    main()
