"""Import complete, externally sourced historical result CSVs for clock research.

The importer validates structure, identity and exact class; it does NOT certify
that a supplied URL was visited or that data was available at a historical
forecast. Imported rows therefore remain retrospective references only.
"""
import csv
import re
from collections import defaultdict
from datetime import date
from urllib.parse import urlparse
from .class_index_context import display_parse_class
from .venue_clock_research import observation, venue_table, summarize, feature
from .youth_past_evidence import positive_integer

FIELDS = ("race_id","race_date","venue","surface","distance","layout","going","pace",
          "class_label","horse_no","horse_name","finish","starters","finish_time",
          "late3f","corner4","source_url")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader=csv.DictReader(f)
        if not set(FIELDS).issubset(reader.fieldnames or ()):
            raise ValueError("確定結果CSVの必須列が不足しています")
        return list(reader)


def valid_source(value):
    u=urlparse(value or "")
    return u.scheme=="https" and bool(u.hostname) and (
        u.hostname in ("race.netkeiba.com","nar.netkeiba.com","db.netkeiba.com",
                       "jra.go.jp","www.jra.go.jp","jra.jp","www.jra.jp",
                       "keiba.go.jp","www.keiba.go.jp")
        or u.hostname.endswith(".keiba.go.jp"))


def import_rows(raw_rows):
    """Reject the entire incomplete/conflicting race, not just a bad horse."""
    groups=defaultdict(list)
    for raw in raw_rows:
        groups[str(raw.get("race_id") or "")].append(raw)
    rows=[]; rejected=[]
    for rid,group in sorted(groups.items()):
        converted=[]; nos=set(); reason=None
        for raw in group:
            try:
                d=date.fromisoformat(raw["race_date"])
                starters=positive_integer(raw["starters"])
                no=positive_integer(raw["horse_no"])
                if not no or no>99 or no in nos or not starters or not valid_source(raw["source_url"]):
                    raise ValueError("馬番・頭数・確認元が不正")
                nos.add(no)
                parsed=display_parse_class(raw["venue"],raw["class_label"])
                run=dict(date=d.isoformat(),race_id=rid,venue=raw["venue"],
                         surface=raw["surface"],distance=raw["distance"],past_turn=raw["layout"],
                         past_going=raw["going"],past_pace=raw["pace"],class_context=parsed,
                         finish=raw["finish"],past_head_count=starters,
                         finish_time=raw["finish_time"],past_late3f_seconds=raw["late3f"],
                         past_corner4=raw.get("corner4"))
                # No historical acquisition timestamp is invented.
                row=observation(run,raw["horse_name"],date.max,observed_at=None)
                if not row or not row["exact"]:
                    raise ValueError("クラス・年齢/組・コース・実測タイムが未確認")
                row["source_url"]=raw["source_url"]
                converted.append(row)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                reason=str(exc);break
        if reason is None:
            h=converted[0]["heads"]
            if (len(converted)!=h or len({r["name"] for r in converted})!=h
                    or sorted(r["finish"] for r in converted)!=list(range(1,h+1))
                    or len({(r["day"],r["exact"],r["heads"],r["source_url"]) for r in converted})!=1):
                reason="全出走馬の確定着順・同一条件・確認元が不一致（同着/中止等は別途対応）"
        if reason:
            rejected.append(dict(race_id=rid,reason=reason))
        else:
            rows.extend(converted)
    return rows,rejected


def report(raw_rows, cutoff):
    """Explicit as-of date, no current/future target race in reference."""
    rows,rejected=import_rows(raw_rows)
    earlier=[r for r in rows if r["day"]<cutoff]
    tables=venue_table(earlier,cutoff)
    # Date-only retrospective walk-forward; not acquisition-certified.
    cache={}
    comparisons=[]
    for row in earlier:
        d=row["day"]
        if d not in cache:cache[d]=summarize(earlier,d)
        base=cache[d].get(row["exact"])
        f=feature(row,base)
        if f:
            comparisons.append(dict(race_id=row["race_id"],name=row["name"],
                                    race_date=d.isoformat(),condition=row["exact"],
                                    reference_races=base["races"],**f))
    return dict(scope="declared_source_full_results_retrospective_only",
                cutoff=cutoff.isoformat(),accepted_races=len({r["race_id"] for r in earlier}),
                accepted_horses=len(earlier),rejected=rejected,
                venue_references=tables,walk_forward=comparisons,
                production_ready=False)
