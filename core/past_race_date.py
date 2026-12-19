"""Read-only repair of legacy JRA history dates from explicit saved evidence."""
from datetime import date
import re
from collections.abc import Mapping

VENUES = dict(zip(("01","02","03","04","05","06","07","08","09","10"),
                  ("札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉")))


def _iso(value):
    try:
        return date.fromisoformat(str(value).split("T")[0].replace("/", "-"))
    except (ValueError, TypeError):
        return None


def history_date(run):
    """Do not infer a JRA day from the meeting/day fields of a race ID.

    For a matched JRA venue/code, use race ID year plus explicit newspaper
    month/day. If an unrelated full date conflicts, abstain. For non-JRA
    records retain the existing date handling. Never mutate the source.
    """
    if not isinstance(run, Mapping):
        return None
    if run.get("date_conflict") or run.get("race_date_source") == "conflict":
        return None
    keys = ("race_date", "date", "previous_date", "日付")
    raw = next((run[k] for k in keys if run.get(k) is not None and str(run[k]).strip() not in ("","nan","None","未取得","—","-")), None)
    rid = str(run.get("race_id") or "")
    venue = str(run.get("racecourse") or run.get("venue") or run.get("track") or run.get("previous_track") or "")
    if not re.fullmatch(r"20\d{10}", rid) or rid[4:6] not in VENUES:
        return raw
    if VENUES[rid[4:6]] != venue:
        return None
    year = int(rid[:4])
    observed = []
    for key in ("previous_date", "前走日付", "日付", "date", "race_date"):
        value = run.get(key)
        m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})", str(value or "").strip())
        if m:
            try:
                observed.append(date(year, int(m[1]), int(m[2])))
            except ValueError:
                return None
        elif key in ("previous_date", "前走日付", "日付"):
            d = _iso(value)
            if d:
                observed.append(d)
    if len(set(observed)) > 1 or any(d.year != year for d in observed):
        return None
    legacy = _iso(f"{year}-{rid[6:8]}-{rid[8:10]}")
    full = [_iso(run.get(k)) for k in ("race_date", "date")]
    full = [d for d in full if d is not None]
    if observed:
        actual = observed[0]
        if any(d not in (actual, legacy) for d in full):
            return None
        return actual.isoformat()
    # A date identical to the erroneous ID decoding is not independent evidence.
    if not full or len(set(full)) != 1 or (full[0] == legacy and not (run.get("date_verified") is True and run.get("race_date_source") == "race_detail")) or full[0].year != year:
        return None
    return full[0].isoformat()
