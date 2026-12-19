"""Resolve fetched and saved NAR past-run dates without decoding JRA meeting/day."""
from datetime import date, datetime
import re

from .past_race_date import VENUES

_NAR_CODES = {"30","31","35","36","42","43","44","45","46","47","48","50","51","54","55","65","83"}
_NAR_VENUES = {"門別","盛岡","水沢","浦和","船橋","大井","川崎","金沢","笠松","名古屋","園田","姫路","高知","佐賀","帯広"}


def id_date(race_id):
    race_id = str(race_id or "")
    if not re.fullmatch(r"20\d{10}", race_id) or race_id[4:6] not in _NAR_CODES:
        return None
    try:
        return date(int(race_id[:4]), int(race_id[6:8]), int(race_id[8:10]))
    except ValueError:
        return None


def as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except (ValueError, TypeError):
        return None


def detail_date(race_id, *texts):
    """Require agreement between explicit full dates and ID (NAR only)."""
    dates = []
    for text in texts:
        for m in re.finditer(r"(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日", str(text or "")):
            try:
                dates.append(date(*map(int, m.groups())))
            except ValueError:
                return None, "conflict"
    if len(set(dates)) > 1:
        return None, "conflict"
    explicit = dates[0] if dates else None
    encoded = id_date(race_id)
    if explicit and (str(race_id or "")[:4] != str(explicit.year) or
                     (encoded and explicit != encoded)):
        return None, "conflict"
    if explicit:
        return explicit, "race_detail"
    return (encoded, "nar_race_id") if encoded else (None, "unverified")


def _label_date(value, year):
    text = str(value or "").strip()
    m = re.fullmatch(r"(?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})", text)
    if not m:
        return None
    try:
        return date(int(m[1]) if m[1] else year, int(m[2]), int(m[3]))
    except ValueError:
        return None


def resolve_run(run, current_date):
    """Return a new record carrying date provenance; do not mutate inputs."""
    row = dict(run)
    current = as_date(current_date)
    rid = str(row.get("race_id") or "")
    year = int(rid[:4]) if re.fullmatch(r"20\d{10}", rid) else None
    jra_venue = VENUES.get(rid[4:6]) if year else None
    old = as_date(row.get("race_date"))
    source = row.get("race_date_source") or ""
    labels = [row.get(k) for k in ("previous_date", "前走日付") if row.get(k)]
    resolved = None
    conflict = source == "conflict" or bool(row.get("date_conflict"))
    if jra_venue:
        # With no independent evidence, the old value could be the invalid
        # meeting/day-decoded legacy date; accept no inferred date.
        expected = jra_venue
        for k in ("racecourse", "previous_track", "前走競馬場", "venue", "track"):
            v = str(row.get(k) or "").strip()
            if v and v != expected:
                conflict = True
        observed = [_label_date(v, year) for v in labels]
        if any(d is None or d.year != year for d in observed) or len(set(observed)) > 1:
            conflict = True
        explicit = old if source == "race_detail" else None
        if explicit and (explicit.year != year or (observed and explicit != observed[0])):
            conflict = True
        if not conflict:
            resolved = explicit or (observed[0] if observed else None)
            source = "race_detail" if explicit else "newspaper_race_id_year" if resolved else "unverified"
            row["racecourse"] = expected
    elif id_date(rid):
        encoded = id_date(rid)
        observed = [_label_date(v, encoded.year) for v in labels]
        if any(d != encoded for d in observed) or (old and old != encoded):
            conflict = True
        if not conflict:
            resolved, source = encoded, "nar_race_id"
    else:
        # Newspaper-only records have no race ID. Preserve a fully stated
        # date, but not a guessed year from month/day alone.
        stated = [_label_date(v, current.year if current else 2000) for v in labels
                  if re.fullmatch(r"20\d{2}[./-]\d{1,2}[./-]\d{1,2}", str(v))]
        if stated and (None in stated or len(set(stated)) > 1):
            conflict = True
        if not conflict:
            resolved = old if source == "race_detail" else (stated[0] if stated else None)
            source = "race_detail" if source == "race_detail" else "newspaper_full_date" if resolved else "unverified"
            # Preserve the existing local-newspaper fallback for ordinary NAR
            # races. It is explicitly inferred, not a verified date.
            venue = str(row.get("racecourse") or row.get("previous_track") or row.get("前走競馬場") or "")
            if not resolved and not rid and venue in _NAR_VENUES and current and labels:
                candidates = [_label_date(v, current.year) for v in labels]
                if candidates and None not in candidates and len(set(candidates)) == 1:
                    d = candidates[0]
                    if d >= current:
                        d = _label_date(labels[0], current.year - 1)
                    if d and d < current and (not old or old == d):
                        resolved, source = d, "newspaper_calendar_inferred"
    if resolved and (current is None or resolved >= current):
        conflict = True
    if conflict:
        resolved, source = None, "conflict"
    if old and old != resolved:
        row["race_date_original"] = old.isoformat()
    row.update(race_date=resolved, race_date_source=source, date_verified=resolved is not None and source != "newspaper_calendar_inferred",
               date_conflict=conflict)
    return row


def validate_order(runs, current_date):
    """Chronology is newest to oldest among verified positions; no fallback to 2-back."""
    out = [resolve_run(r, current_date) for r in runs]
    roles = {"前走": 0, "2走前": 1, "3走前": 2}
    ordered = sorted((r for r in out if r.get("label") in roles and r["race_date"]),
                     key=lambda r: roles[r["label"]])
    if any(a["race_date"] <= b["race_date"] for a, b in zip(ordered, ordered[1:])):
        for r in ordered:
            r["race_date_original"] = r["race_date"].isoformat()
            r.update(race_date=None, race_date_source="conflict", date_verified=False, date_conflict=True)
    return out


def last_days(runs, current):
    when = as_date(current)
    previous = [r for r in runs if r.get("label") == "前走" and (r.get("date_verified") or r.get("race_date_source") == "newspaper_calendar_inferred")]
    if when and len(previous) == 1:
        return (when - previous[0]["race_date"]).days
    return None
