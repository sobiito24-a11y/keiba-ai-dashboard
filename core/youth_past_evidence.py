"""Read-only observed past-race features, no fabricated finish/sectional ranks."""
import math
import re
import unicodedata


def _text(value):
    return unicodedata.normalize("NFKC", str(value if value is not None else "")).strip()


def positive_integer(value):
    if isinstance(value, bool):
        return None
    m = re.fullmatch(r"([1-9]\d*)(?:\.0)?(?:頭|着)?", _text(value))
    return int(m[1]) if m else None


def parse_head_count(value, finish):
    n, f = positive_integer(value), positive_integer(finish)
    return n if n and f and 1 < n <= 40 and f <= n else None


def parse_late3f(value):
    """Netkeiba Data21 contains time; RankData CSS is not a numeric rank."""
    if isinstance(value, bool):
        return None
    raw = re.sub(r"\s+", "", _text(value)).removeprefix("後")
    if not re.fullmatch(r"\d{2}\.\d{1,2}", raw):
        return None
    v = float(raw)
    return v if math.isfinite(v) and 25 <= v <= 60 else None


def finish_quality(finish, heads):
    n = parse_head_count(heads, finish)
    f = positive_integer(finish)
    return (n-f)/(n-1) if n else None
