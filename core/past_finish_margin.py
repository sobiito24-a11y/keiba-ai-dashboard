"""Display-only published time differences, in seconds."""
import re
import unicodedata
from decimal import Decimal


def finish_margin(raw, finish, *, unsigned=False):
    """Winner vs runner-up is negative; other finishers vs winner positive."""
    rank = re.fullmatch(r"([1-9]\d*)(?:\.0)?(?:着)?", unicodedata.normalize("NFKC", str(finish or "")).strip())
    raw = unicodedata.normalize("NFKC", str(raw if raw is not None else "")).strip().replace("−","-")
    if raw.startswith("(") and raw.endswith(")"):
        raw = raw[1:-1].strip()
    if not rank or not re.fullmatch(r"[+-]?\d{1,2}\.\d{1,2}", raw):
        return None
    n = Decimal(raw)
    if not unsigned and ((int(rank[1]) == 1 and n > 0) or (int(rank[1]) > 1 and n < 0)):
        return None
    n = -abs(n) if int(rank[1]) == 1 else abs(n)
    return format(n, "+.1f") if n else "0.0"


def margin_html(raw, finish):
    value = finish_margin(raw, finish)
    if value is None:
        return ""
    return '<span class="run-finish-margin" title="秒差：1着は2着馬との差、それ以外は1着馬との差"> ('+value+')</span>'


def short_note(raw):
    text = str(raw or "").strip()
    return text if text and len(text) <= 140 and "ダミー" not in text and text not in ("未取得","—","―","-","None","nan") else None
