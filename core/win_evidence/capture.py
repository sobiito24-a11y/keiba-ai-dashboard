"""Pre-start research only. Never update official scores, marks or probabilities."""
from datetime import datetime, timezone, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
import math
import os
import re
import tempfile

from . import algorithm

KEY = "win_evidence_shadow_v1"
DISPLAY_KEY = "win_evidence_display_v1"
VERSION = "win_evidence_20261220_dashboard_mobile_adapter_v1"
METHODS = ("original", *algorithm.METHODS)
JST = timezone(timedelta(hours=9))
P = Path(__file__).parent
FIXED = {
    "algorithm.py": "0520e8da705f3f9b44369381735fb2b5d1ae21acc8a29fd00fdea8e071662bd9",
    "coefficients.csv": "a83aeba3377860dec1f7b4eee2c3652275557c176d414f2d296eed20807f1667",
    "validation.py": "9f3ce5390fedc17f7c59fef174e5ca6e4ff6da615d76c991e1ef76ff3136f082",
}
FROZEN_RESEARCH = {
    "shadow_predict.py": "1621ac6cd95606037d6dbbd9d13259d623a0f18c1d93e9bdda8195510d1b0fd4",
    "prestart_display.py": FIXED["validation.py"],
    "coefficients.csv": FIXED["coefficients.csv"],
}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def sealed(record):
    return dict(record, record_sha256=digest(record))


@lru_cache(maxsize=1)
def coefficients():
    if any(sha256((P / name).read_bytes()).hexdigest() != expected for name, expected in FIXED.items()):
        raise ValueError("fixed_hash_mismatch")
    return algorithm.load_coef(P / "coefficients.csv")


def aware(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("missing timezone")
    return parsed


def _result_present(race):
    result = (race.get("mobile_snapshot") or {}).get("result_file") or {}
    return bool(result.get("results") or any((result.get("payoffs") or {}).values())
                or race.get("race_result_review") or race.get("result_review"))


def _packet_timing(race, now):
    mobile = race["mobile_snapshot"]
    p = mobile["independent_ai_v3"]
    d = mobile["race_development_display"]
    generated, development, post = (aware(p["generated_at"]), aware(d["generated_at"]),
                                    aware(p["input"]["post_time"]))
    if (not max(generated, development) <= now < post or
        post.astimezone(JST).date().isoformat() != str(race["date"])[:10] or
        not p.get("input_hash") or _result_present(race) or
        not 4 <= len(race["horses"])):
        raise ValueError("prestart_or_roster_unverified")
    return p, d, post


def capture(race):
    start = datetime.now(timezone.utc)
    base = dict(version=VERSION, kind="adapter_prestart_shadow", status="unavailable",
                race_id=str(race.get("race_id") or ""), mode=race.get("race_mode"),
                race_date=str(race.get("date") or ""), generated_at=start.isoformat())
    try:
        p, d, post = _packet_timing(race, start)
        rows, extracted_post, _, _ = algorithm.extract(race, start.isoformat())
        if post != extracted_post:
            raise ValueError("start_time_mismatch")
        probability = algorithm.predict(rows, race["race_mode"], coefficients())
        finish = datetime.now(timezone.utc)
        if not start <= finish < post:
            raise ValueError("finished_after_start")
        base.update(status="ready", generated_at=finish.isoformat(), captured_at=start.isoformat(),
                    base_generated_at=p["generated_at"], development_generated_at=d["generated_at"],
                    post_time=post.isoformat(), same_day=finish.astimezone(JST).date() == post.astimezone(JST).date(),
                    model_id=p["model_id"], model_hash=p.get("model_hash"),
                    base_input_sha256=p["input_hash"], development_sha256=digest(d),
                    fixed_hashes=FIXED, original_research_hashes=FROZEN_RESEARCH,
                    adapter_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                    rows=rows, probabilities=probability)
        packet = sealed(base)
        if not validated(packet):
            raise ValueError("generated_record_invalid")
        return packet
    except Exception as exc:
        # Research failure must never affect production predictions.
        return sealed(dict(version=VERSION, kind="adapter_prestart_shadow", status="unavailable",
                           race_id=base["race_id"], mode=base["mode"], race_date=base["race_date"],
                           generated_at=start.isoformat(), reason=str(exc)[:180] or type(exc).__name__))


def freeze(race):
    return race if KEY in race else dict(race, **{KEY: capture(race)})


def validated(packet):
    try:
        raw = dict(packet)
        checksum = raw.pop("record_sha256")
        if (digest(raw) != checksum or raw.get("status") != "ready"
                or raw.get("version") != VERSION or raw.get("kind") != "adapter_prestart_shadow"
                or raw.get("fixed_hashes") != FIXED or not re.fullmatch(r"\d{12}", raw["race_id"])
                or raw["mode"] not in ("jra", "nar")):
            return False
        post, generated, start, base, dev = (aware(raw[k]) for k in
            ("post_time", "generated_at", "captured_at", "base_generated_at", "development_generated_at"))
        if not max(base, dev) <= start <= generated < post:
            return False
        if raw["same_day"] != (generated.astimezone(JST).date() == post.astimezone(JST).date()):
            return False
        n = len(raw["rows"])
        if n < 4 or len({r["no"] for r in raw["rows"]}) != n or not all(r["name"] for r in raw["rows"]):
            return False
        for target, total in (("win", 1), ("place", 3)):
            block = raw["probabilities"][target]
            if set(block) != set(METHODS):
                return False
            for method, values in block.items():
                if len(values) != n or not all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1 for v in values):
                    return False
                # Original place marginal sum is not forced to 3.
                if (target == "win" or method != "original") and not math.isclose(math.fsum(values), total, abs_tol=1e-6):
                    return False
            if block["original"] != [r[target+"_p"] for r in raw["rows"]]:
                return False
        return True
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False


def persist(packet, directory):
    """First valid record for each race and day cohort; atomic, no overwrite."""
    if not validated(packet):
        return "unavailable"
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (packet["race_id"] + ("" if packet["same_day"] else "_previous_day") + ".json")
    fd, temp = tempfile.mkstemp(prefix=".win-evidence-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(packet, f, ensure_ascii=False, sort_keys=True, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temp, target)
        except FileExistsError:
            old = json.loads(target.read_text(encoding="utf-8"))
            if not validated(old) or old["race_id"] != packet["race_id"] or old["same_day"] != packet["same_day"]:
                raise ValueError("existing_trial_invalid")
            return "already_saved"
        return "saved"
    finally:
        Path(temp).unlink(missing_ok=True)


def display_observation(view, prediction, race_id, *, surface):
    """Actual UI projection, separate from the historical fitted feature definitions.

    This records the candidate selector and the corner comparison cards, not
    user clicks, purchases or a claim that the corresponding tab was opened.
    """
    from .validation import attach, KEY as win_key
    from ..final_candidate_selection import select_indices
    from ..game_ui_comparison import comparisons
    now = datetime.now(timezone.utc)
    try:
        if surface not in ("dashboard", "mobile") or not prediction.get("input_hash"):
            return None
        if not aware(prediction["generated_at"]) <= now < aware(prediction["input"]["post_time"]):
            return None
        if any(h.get("active_model") == "B" for h in view):
            return None
        if len(view) < 4 or any(h[win_key] is None for h in attach(view, prediction, race_id=race_id)):
            return None
        by_no = {int(h["no"]): h for h in view}
        if len(by_no) != len(view):
            return None
        inputs = {int(h["horse_no"]): h for h in prediction["input"]["horses"]}
        picks = {int(view[i]["no"]) for i in select_indices(view, "no")}
        corner_group = next(g for g in comparisons(view, prediction["mode"]) if g["key"] == "corner")
        corner_picks = {int(view[c["index"]]["no"]) for c in corner_group["cards"]}
        rows = []
        for no, h in sorted(by_no.items()):
            w = algorithm.num(h.get("weight_delta"))
            v = algorithm.num(h.get("corner"))
            iv = algorithm.num(inputs[no].get("load_change"))
            rows.append(dict(no=no, name=h["name"], pickup=no in picks,
                             formal_member=h.get("formal_member") is True,
                             corner_comparison_pick=no in corner_picks,
                             displayed_weight_delta=w if math.isfinite(w) else None,
                             model_weight_delta=iv if math.isfinite(iv) else None,
                             displayed_corner=v if math.isfinite(v) else None))
        end = datetime.now(timezone.utc)
        if not now <= end < aware(prediction["input"]["post_time"]):
            return None
        return sealed(dict(version=DISPLAY_KEY, kind="prestart_ui_projection", surface=surface,
                           race_id=str(race_id), mode=prediction["mode"], observed_at=end.isoformat(),
                           prediction_generated_at=prediction["generated_at"],
                           post_time=prediction["input"]["post_time"], base_input_sha256=prediction["input_hash"],
                           rows=rows))
    except Exception:
        return None


def matches_observation(record, prediction, race_id):
    try:
        raw = dict(record)
        checksum = raw.pop("record_sha256")
        return (digest(raw) == checksum and raw["version"] == DISPLAY_KEY
                and raw["kind"] == "prestart_ui_projection"
                and str(raw["race_id"]) == str(race_id) == str(prediction["race_id"])
                and raw["mode"] == prediction["mode"] and raw["base_input_sha256"] == prediction["input_hash"]
                and raw["prediction_generated_at"] == prediction["generated_at"]
                and raw["post_time"] == prediction["input"]["post_time"]
                and aware(raw["prediction_generated_at"]) <= aware(raw["observed_at"]) < aware(raw["post_time"])
                and {int(r["no"]): algorithm.norm(r["name"]) for r in raw["rows"]} ==
                    {int(r["horse_no"]): algorithm.norm(r["name"]) for r in prediction["input"]["horses"]})
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return False
