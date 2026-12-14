"""Offline research only. Run from repository root:
python -m research.ai_score_validation --archives /path/*.keiba --results results.csv --out output_dir

results.csv: date, mode, race_id, no, horse_name, top3 (0/1).
Optional pre-race evidence columns: last_venue, venue, class_delta,
last_margin, age_years, transfer_stage. Never derive those fields from
the current race result. No production score or archive is modified.
"""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from core.unified_ai_score import display_packet, VERSION, TRAINED_THROUGH

KEYS = ["date", "mode", "race_id", "no", "horse_name"]
JRA = set("札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉".split())
BANDS = [-0.001, 20, 40, 60, 80, 100]
GAPS = [-0.001, 3, 8, 15, 100]


def archives(paths):
    records = []
    for path in paths:
        with ZipFile(path) as z:
            event = json.loads(z.read("snapshot.json"))
        for race in event["races"]:
            packet = display_packet(race)
            if (packet.get("status") != "ready" or packet.get("version") != VERSION
                    or packet.get("origin") != "new_prediction"
                    or not packet.get("prospective_candidate")):
                continue
            date = str(packet["date"])[:10]
            if date <= TRAINED_THROUGH:
                continue
            for row in packet["rows"]:
                records.append(dict(date=date, mode=packet["mode"],
                                    race_id=str(packet["race_id"]), no=row["no"],
                                    horse_name=row["name"], score=row["score"],
                                    packet_hash=packet["record_hash"]))
    if not records:
        raise ValueError("No prospective frozen scores of current version")
    d = pd.DataFrame(records).drop_duplicates()
    if d.duplicated(KEYS).any():
        raise ValueError("Multiple distinct predictions: choose one pre-race snapshot")
    return d


def match(scores, result):
    result = result.copy()
    result["race_id"] = result["race_id"].astype(str)
    result["date"] = result["date"].astype(str).str[:10]
    result["no"] = pd.to_numeric(result["no"], errors="raise").astype(int)
    if result.duplicated(KEYS).any():
        raise ValueError("Duplicate result identity")
    groups = KEYS[:3]
    # Exact all-runner join. Reject partial results, changed fields, cancellations,
    # and podium anomalies rather than treating unmatched horses as losers.
    merged = scores.merge(result, on=KEYS, how="left", validate="one_to_one")
    merged["top3"] = pd.to_numeric(merged["top3"], errors="coerce")
    result_sizes = result.groupby(groups).size().to_dict()
    clean = []
    for key, g in merged.groupby(groups):
        if (len(g) >= 3 and result_sizes.get(key) == len(g)
                and g.top3.isin([0, 1]).all() and g.top3.sum() == 3):
            clean.append(g)
    if not clean:
        raise ValueError("No complete race result matches")
    return pd.concat(clean, ignore_index=True)


def prepare(d):
    d = d.copy()
    p = np.clip(d.score.to_numpy()/100, 1e-5, 1-1e-5)
    d["logit"] = np.log(p/(1-p))
    if {"last_venue", "venue"} <= set(d.columns):
        def norm(s):
            return s.fillna("").astype(str).str.strip().str.removesuffix("競馬場").str.removeprefix("J")
        last, here = norm(d.last_venue), norm(d.venue)
        d["origin_group"] = np.select(
            [last.eq("") | here.eq(""), last.isin(JRA), last.eq("門別") & last.ne(here),
             last.eq(here)], ["unknown", "jra", "monbetsu", "same"], default="other")
    else:
        d["origin_group"] = "unknown"
    for key in ["jra", "monbetsu", "other", "unknown"]:
        d["from_"+key] = d.origin_group.eq(key).astype(float)
    features = []
    # Missing is distinct from zero, and every value is capped for stability.
    for key, limit in [("class_delta", 10), ("last_margin", 10),
                       ("age_years", 30), ("transfer_stage", 10)]:
        if key in d:
            v = pd.to_numeric(d[key], errors="coerce")
            d[key+"_missing"] = v.isna().astype(float)
            d[key] = v.fillna(0).clip(-limit, limit)
            features.extend([key, key+"_missing"])
    return d, features


def walk_forward(d, extra, min_races=50):
    output = []
    for mode, group in d.groupby("mode"):
        for day in sorted(group.date.unique()):
            train, test = group[group.date < day], group[group.date == day].copy()
            if train.race_id.nunique() < min_races or train.top3.nunique() < 2:
                continue
            variants = {"calibrated": ["logit"]}
            if mode == "nar" and train.origin_group.ne("unknown").any():
                variants["venue_adjusted"] = ["logit", "from_jra", "from_monbetsu",
                                             "from_other", "from_unknown"]
                if extra:
                    variants["venue_class_adjusted"] = variants["venue_adjusted"] + extra
            test["raw"] = test.score/100
            for label, columns in variants.items():
                model = LogisticRegression(C=0.5, max_iter=1000)
                model.fit(train[columns], train.top3)
                # Preserve monotonicity of calibration-only model.
                if label == "calibrated" and model.coef_[0, 0] <= 0:
                    continue
                test[label] = model.predict_proba(test[columns])[:, 1]
            output.append(test)
    if not output:
        return pd.DataFrame()
    return pd.concat(output, ignore_index=True)


def metrics(pred):
    rows, bands, gaps, cuts = [], [], [], []
    for mode, group in pred.groupby("mode"):
        for method in ["raw", "calibrated", "venue_adjusted", "venue_class_adjusted"]:
            if method not in group:
                continue
            # Compare only complete predictions for a method; base metrics on
            # a common race set when making a head-to-head claim.
            g = group[group[method].notna()].copy()
            if g.empty:
                continue
            g = g.sort_values(["race_id", method, "no"], ascending=[True, False, True])
            top = g.groupby("race_id").head(3).groupby("race_id").top3.sum()
            rows.append(dict(mode=mode, method=method, races=len(top), horses=len(g),
                             two_plus=int((top>=2).sum()), top3_hits=int(top.sum()),
                             brier=brier_score_loss(g.top3, g[method]),
                             logloss=log_loss(g.top3, g[method], labels=[0,1])))
            for band, sub in g.groupby(pd.cut(g[method]*100,BANDS), observed=True):
                bands.append(dict(mode=mode, method=method, band=str(band), horses=len(sub),
                                  observed=sub.top3.mean(), predicted=sub[method].mean()))
            for rid, field in g.groupby("race_id"):
                values = field[method].to_numpy()*100
                gaps.append(dict(mode=mode, method=method, race_id=rid,
                                 gap=values[0]-values[1], top1_hit=field.top3.iloc[0]))
                # Experimental gap-cut between positions 2..5; descriptive
                # only, no purchasing recommendation or tuned threshold.
                max_pos=min(5,len(field)-1)
                if max_pos>=2:
                    positions=list(range(2,max_pos+1))
                    k=max(positions,key=lambda pos:(values[pos-1]-values[pos],-pos))
                    cuts.append(dict(mode=mode,method=method,race_id=rid,
                                     cutoff=k, hits=int(field.head(k).top3.sum())))
    gap_df=pd.DataFrame(gaps)
    if not gap_df.empty:
        gap_df["band"]=pd.cut(gap_df.gap,GAPS)
        gap_df=gap_df.groupby(["mode","method","band"],observed=True).top1_hit.agg(
            races="size", hits="sum", rate="mean").reset_index()
    return pd.DataFrame(rows),pd.DataFrame(bands),gap_df,pd.DataFrame(cuts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", nargs="+", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--min-races", type=int, default=50)
    args = parser.parse_args()
    if args.min_races < 30:
        parser.error("min-races must be >= 30")
    scores = archives(args.archives)
    matched, extra = prepare(match(scores, pd.read_csv(args.results, dtype={"race_id":str})))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    matched.groupby(["mode","origin_group"]).top3.agg(
        horses="size", hits="sum", rate="mean").to_csv(out/"origin_summary.csv")
    matched.groupby(["mode",pd.cut(matched.score,BANDS)],observed=True).top3.agg(
        horses="size", hits="sum", rate="mean").to_csv(out/"raw_score_bands.csv")
    pred = walk_forward(matched,extra,args.min_races)
    if pred.empty:
        print("Insufficient earlier prospective races for walk-forward calibration.")
        return
    for frame,name in zip(metrics(pred),["metrics","bands","gaps","gap_cuts"]):
        frame.to_csv(out/(name+".csv"),index=False)
    pred.to_csv(out/"walk_forward_predictions.csv",index=False)
    print("Research only: compare identical race sets and inspect sample sizes; no production update.")


if __name__ == "__main__":
    main()
