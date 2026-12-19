"""Read-only 3-layer ranking. Not a prospective trial registration."""
from datetime import datetime
from hashlib import sha256
import io
import json
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

KEY = "axis_layer_reference_v1"
SPEC = json.loads(Path(__file__).with_name("frozen_spec.json").read_text(encoding="utf-8"))
VERSION = SPEC['version']


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def identity(race):
    return dict(race_id=str(race["race_id"]), date=race["date"], mode=race["race_mode"],
                created=race.get("prediction_created_at"), version=VERSION)


def compute(race, event, *, new=False):
    import numpy as np
    import pandas as pd
    from .inputs import index_features, expanded_features, ts
    from .frozen_core import vectors, predict

    field = index_features(race, event, "dashboard")
    post = ts(field.post.iloc[0])
    saved = ts(field.saved.iloc[0])
    created = ts(field.created.iloc[0])
    if not created <= saved < post or str(post.date()) != str(race["date"])[:10]:
        raise ValueError("timing")
    result = (race.get("mobile_snapshot") or {}).get("result_file") or {}
    if result.get("results") or any((result.get("payoffs") or {}).values()):
        raise ValueError("result present")
    if field.no.duplicated().any() or field.name_norm.duplicated().any():
        raise ValueError("duplicate runner")
    features = expanded_features(race, field)
    csv = features.to_csv(index=False)
    g = pd.read_csv(io.StringIO(csv), dtype={"race_id": str}, low_memory=False).sort_values("no")
    spec = SPEC["models"][race["race_mode"]]
    a, c, r, rs, w, *_ = vectors(g, spec["method"])
    scores = predict(dict(A=a,C=c,R=r,RS=rs,W=w), np.array(spec["weights"]), spec["family"])[0]
    if len(g) != len(field) or not np.isfinite(scores).all():
        raise ValueError("missing score")
    order = np.lexsort((g.no.to_numpy(), -scores))
    rows = [[str(row.no), row.name, rank] for rank, row in
            enumerate(g.iloc[order].itertuples(), 1)]
    now = datetime.now(ZoneInfo("Asia/Tokyo"))
    if new and not saved <= ts(now) < post:
        raise ValueError("not before start")
    packet = dict(**identity(race), rows=rows, generated_at=now.isoformat(),
                  scheduled=str(post), input_sha256=sha256(csv.encode()).hexdigest(),
                  kind="new_reference" if new else "replay")
    return dict(packet, sha256=digest(packet))


def freeze_new(event):
    races = []
    for race in event["races"]:
        if KEY not in race:
            try:
                from .five_way import KEY as trial_key, validated
                trial = race.get(trial_key)
                if validated(trial):
                    # Avoid repeating feature extraction/scoring. The layered
                    # ranking is already in the immutable five-way packet.
                    packet = dict(**identity(race), rows=[
                        [str(h["no"]), h["name"], h["layered_rank"]]
                        for h in sorted(trial["rows"], key=lambda h:h["layered_rank"])],
                        generated_at=trial["generated_at"], scheduled=trial["scheduled"],
                        input_sha256=trial["input_sha256"], kind="new_reference")
                    race = dict(race, **{KEY:dict(packet, sha256=digest(packet))})
                else:
                    race = dict(race, **{KEY:compute(race,event,new=True)})
            except Exception:
                logging.getLogger(__name__).info("Layer unavailable for %s", race.get("race_id"), exc_info=True)
        races.append(race)
    return dict(event, races=races)


def for_display(race, event):
    try:
        if KEY not in race:
            return compute(race,event)
        packet = dict(race[KEY])
        checksum = packet.pop("sha256")
        if checksum != digest(packet) or packet.get("kind") != "new_reference":
            return None
        if any(packet.get(k) != v for k,v in identity(race).items()):
            return None
        return packet
    except Exception:
        logging.getLogger(__name__).info("3-layer comparison unavailable", exc_info=True)
        return None


def attach(view, packet):
    if not packet or not view:
        return view
    try:
        ranks = {(no,name):rank for no,name,rank in packet["rows"]}
        if (len(ranks) != len(view) or len(packet["rows"]) != len(view)
                or sorted(ranks.values()) != list(range(1,len(view)+1))
                or set(ranks) != {(str(h['no']),h['name']) for h in view}):
            return view
        return [dict(h,axis_layer=ranks[str(h['no']),h['name']],axis_kind=packet["kind"])
                for h in view]
    except (TypeError, KeyError, ValueError):
        return view
