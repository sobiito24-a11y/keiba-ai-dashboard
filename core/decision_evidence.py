"""Display-only evidence. Never alters models or marks, and never assumes missing data."""
from collections.abc import Mapping
from datetime import date
import re
from math import isfinite

from .past_race_date import history_date

LABELS = ("前走", "2走前", "3走前")
HISTORY_LABELS = LABELS + tuple(f"{n}走前" for n in range(4, 13))
JRA = frozenset("札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉".split())
SOUTH_KANTO = frozenset("大井 川崎 船橋 浦和".split())


def _present(value):
    if value is None or isinstance(value, bool):
        return ""
    s = str(value).strip()
    return "" if s.lower() in ("", "未取得", "不明", "対象外", "nan", "none", "<na>", "nat", "-", "—", "―") else s


def _date(value):
    try:
        return date.fromisoformat(str(value).split("T")[0].replace("/", "-"))
    except (TypeError, ValueError):
        return None


def _finish(value):
    s = _present(value)
    match = re.fullmatch(r"([1-9]\d*)(?:\.0)?(?:着)?", s)
    return int(match[1]) if match else None


def _body_kg(value):
    match = re.fullmatch(r"(\d{3})(?:\.0)?(?:\s*kg)?(?:\s*[（(][+−±-]?\d{1,2}[）)])?", _present(value))
    return int(match[1]) if match and 250 <= int(match[1]) <= 750 else None


def body_range_departure(current, low, high, count):
    """Signed kg outside a verified top-two interval; None if not comparable.

    A publisher's actual nonzero-width interval implies at least two distinct
    observations even if the publisher omits the count. A one-point interval
    needs an explicit count of at least two. No single-start warning.
    """
    kg = (current, low, high)
    if not all(type(x) in (int, float) and isfinite(x) and 250 <= x <= 750 for x in kg):
        return None
    if low > high or (count is not None and
                      (type(count) not in (int, float) or not isfinite(count) or count < 2)):
        return None
    if count is None and low == high:
        return None
    return current - low if current < low else current - high if current > high else 0


def body_range_warning(row, prefix):
    """Same display-only warning for the main table and pickup evidence."""
    if row.get("withdrawn"):
        return ""
    d = body_range_departure(*(row.get(prefix + suffix)
                               for suffix in ("", "_min", "_max", "_paired_count")))
    if d is None or abs(d) <= 10:
        return ""
    return f"連対時の範囲から{abs(d):g}kg外（{'上限' if d > 0 else '下限'}比 {d:+g}kg）"


def existing_negative_evidence(horse):
    """Only already-adjudicated model-independent warning evidence.

    Development must come from the existing provider/course audit, not
    inferred from the number of leaders or missing pace/position values.
    """
    evidence = horse.get("candidate_evidence") or {}
    if not isinstance(evidence, Mapping):
        return []
    minus = evidence.get("minus")
    audit = evidence.get("audit")
    if not isinstance(minus, (list, tuple)) or not isinstance(audit, Mapping):
        return []
    dev = audit.get("development")
    development_verified = (isinstance(dev, Mapping) and dev.get("source") == "course_development_mark/reason"
                            and bool(dev.get("reason")) and bool(dev.get("facts")) and bool(dev.get("bias")))
    return list(dict.fromkeys(x for x in minus if isinstance(x, str) and
                             ((development_verified and x.startswith("展開："))
                              or (horse.get("mode") == "jra" and horse.get("training") in ("C", "D")
                                  and x == "調教" + horse["training"]))))


def comparison_warnings(row):
    """Shared visible warnings; the underlying forecasts are unchanged."""
    if row.get("withdrawn"):
        return []
    warnings = []
    rest = row.get("rest_days")
    if type(rest) in (int, float) and isfinite(rest) and rest >= 70:
        warnings.append(f"休み明け {rest:g}日")
    for key in ("nar_body_weight", "jra_body_weight"):
        warning = body_range_warning(row, key)
        if warning:
            warnings.append(warning)
            break
    delta = row.get("weight_delta")
    if type(delta) in (int, float) and isfinite(delta) and delta >= 2:
        warnings.append(f"斤量前走比 +{delta:g}kg")
    extra = row.get("existing_negative_evidence")
    if isinstance(extra, (list, tuple)):
        # C remains saved evidence, but it is no longer a red display warning.
        # Render the current verified D grade even without a candidate packet.
        warnings.extend(x for x in extra if isinstance(x, str) and x and x not in ("調教C", "調教D"))
    if row.get("training") == "D":
        warnings.append("調教D")
    return list(dict.fromkeys(warnings))


def body_range_label(current, low, high, count):
    """A published interval is usable even when its sample count is not supplied."""
    if current is None:
        return "当日馬体重未取得"
    if low is None or high is None or low > high or count == 0:
        return "連対時体重未取得"
    if count == 1:
        return "連対実績1走・参考"
    if count is None and low == high:
        return "連対時の参考値"
    if current < low:
        return f"下限より{low-current}kg軽い"
    if current > high:
        return f"上限より{current-high}kg重い"
    return "連対時範囲内"


def project(source, runs, current_date):
    """Use only adjacent, explicitly numbered, dated runs from the saved horse."""
    source = source if isinstance(source, Mapping) else {}
    current = _date(current_date)
    raw_history = source.get("_past_runs")
    if not isinstance(raw_history, (list, tuple)):
        raw_history = source.get("past_runs")
    raw_history = raw_history if isinstance(raw_history, (list, tuple)) else ()
    raw = {}
    for r in raw_history:
        if isinstance(r, Mapping) and r.get("label") in HISTORY_LABELS:
            raw.setdefault(r["label"], []).append(r)
    slots = {}
    for r in runs or ():
        if not isinstance(r, Mapping) or r.get("label") not in LABELS:
            continue
        d = _date(r.get("date"))
        finish = _finish(r.get("finish"))
        if not current or not d or d >= current or finish is None:
            continue
        matches = raw.get(r["label"], [])
        raw_run = matches[0] if len(matches) == 1 else {}
        # If original month/day conflicts with a resolved date, do not
        # calculate a layoff from that questionable anchor.
        md = re.fullmatch(r"(\d{1,2})/(\d{1,2})", _present(raw_run.get("previous_date")))
        if md and (int(md[1]), int(md[2])) != (d.month, d.day):
            continue
        slots[r["label"]] = (d, finish, r, raw_run)
    # Older starts are eligible only if explicitly numbered in the same raw
    # history, not inferred by sorting an incomplete set of career races.
    for label in HISTORY_LABELS[3:]:
        matches = raw.get(label, [])
        if len(matches) != 1:
            continue
        r = matches[0]
        d = _date(history_date(r))
        f = _finish(r.get("position")) or _finish(r.get("finish"))
        if current and d and d < current and f is not None:
            slots[label] = (d, f, r, r)
    duplicates = {entry[0] for entry in slots.values() if sum(v[0] == entry[0] for v in slots.values()) > 1}
    slots = {k: v for k, v in slots.items() if v[0] not in duplicates}
    scope = "保存過去走" if any(k not in LABELS for k in slots) else "近3走"
    counts = [0, 0, 0, 0]
    known = 0
    for newer, older in zip(HISTORY_LABELS, HISTORY_LABELS[1:]):
        if newer not in slots or older not in slots:
            continue
        a, b = slots[newer], slots[older]
        if a[0] <= b[0]:
            continue
        known += 1
        if (a[0] - b[0]).days >= 70:
            counts[min(a[1], 4)-1] += 1
    n = sum(counts)
    layoff = (f"{'-'.join(map(str, counts))}（{n}走／間隔判明{known}走・{scope}）"
              if n else f"70日以上の確認なし（間隔判明{known}走・{scope}）"
              if known else "休み明け実績未取得（間隔不明）")
    # The count of confirmed finishes is separate from the weight-range sample.
    recent_starts = [v for label, v in slots.items() if label in LABELS]
    recent_paired = sum(v[1] in (1, 2) for v in recent_starts)
    # Only same dated/finished raw records can contribute a weight.
    paired = []
    for label, (d, f, _, r) in slots.items():
        if label not in LABELS:
            continue
        if f not in (1, 2) or _date(history_date(r)) != d or _finish(r.get("position")) != f:
            continue
        kg = _body_kg(r.get("previous_body_weight"))
        if kg is not None:
            paired.append(kg)
    weights = dict(low=min(paired) if paired else None, high=max(paired) if paired else None,
                   count=len(paired), scope="近3走・保存実績")
    candidates = [_body_kg(source.get(k)) for k in ("_body_weight", "馬体重")]
    known_weights = {v for v in candidates if v is not None}
    body = next(iter(known_weights)) if len(known_weights) == 1 else None
    # This is saved race-card data, not proof of pre-start observation.
    body_label = None
    if body is not None or paired:
        span = f"{weights['low']}〜{weights['high']}kg（{len(paired)}走）" if paired else "未取得"
        delta_raw = _present(source.get("_body_weight_change"))
        delta_match = re.fullmatch(r"([+-]?\d{1,2})(?:\.0)?", delta_raw)
        delta = f"({int(delta_match[1]):+d})" if delta_match else ""
        body_label = (f"保存時 {body}kg{delta}（時刻未確認）" if body is not None else "当日未取得")
        body_label += "／連対時 " + span + "／" + body_range_label(body, weights["low"], weights["high"], weights["count"])
    history = []
    for label in LABELS:
        if label not in slots:
            continue
        d, f, r, _ = slots[label]
        venue = _present(r.get("venue"))
        group = "中央" if venue in JRA else "南関東" if venue in SOUTH_KANTO else ""
        place = (venue + ("・" + group if group else "")) if venue else "会場未取得"
        klass = _present(r.get("official_class_label")) or _present(r.get("class_raw"))
        field = _finish(r.get("past_head_count"))
        history.append(f"{label} {place} {klass or 'クラス未取得'} {f}着"+(f"/{field}頭" if field and field >= f else ""))
    explicit = [_present(source.get(k)) for k in ("transfer_status", "transfer_label", "転入情報", "転入区分", "転入状況", "所属変更")]
    explicit = {s for s in explicit if re.fullmatch(r"(?:中央(?:から|→地方)(?:転入)?|地方(?:から|→中央)(?:転入)?|他地区転入|転入)(?:[ ・:：／/]*(?:初戦|[123]戦目))?", s)}
    if len(explicit) == 1:
        history.insert(0, next(iter(explicit)))
    return dict(layoff_history=layoff, layoff_counts=counts, layoff_known=known,
                saved_body_weight_label=body_label, saved_paired_weights=weights,
                recent_paired_count=recent_paired, recent_finish_count=len(recent_starts),
                prior_class_context="／".join(history) or None)


def saved_horses_hash(horses):
    """Hash the serialized horse records; this is not an input or model hash."""
    import hashlib
    import json
    return hashlib.sha256(json.dumps(horses, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()
