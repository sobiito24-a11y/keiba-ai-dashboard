"""Extract rotation only from the course field, never wind descriptions."""
import re
import unicodedata
from collections.abc import Mapping


def course_turn_from_header(value):
    raw = unicodedata.normalize("NFKC", str(value or ""))
    # The header contains e.g. ダ1600m 左 / 予報 良 / 直線：弱横風.
    # Only the segment containing the distance is course evidence.
    match = re.search(r"\d{3,4}\s*m(?![A-Za-z])([^/／\n]*)", raw, re.I)
    if not match:
        return ""
    part = re.split(r"(?:直線|向正面|バックストレッチ)\s*[:：]|風向|風速|予報|天候|馬場\s*[:：]", match[1], maxsplit=1)[0]
    # Actual straight races use 直 or 直線 without a weather colon.
    turn = re.search(r"左|右|直(?:線)?", part)
    return turn[0][0] if turn else ""


def corrected_display_context(info):
    """Repair legacy weather-contaminated direction from saved raw evidence.
    Never edit the saved prediction or infer a turn from past runs.
    """
    result = dict(info) if isinstance(info, Mapping) else {}
    for key in ("race_data", "raw"):
        raw = str(result.get(key) or "")
        if not raw:
            continue
        turn = course_turn_from_header(raw)
        if turn:
            result["direction"] = turn
            if result.get("turn") in ("左", "右", "直"):
                result["turn"] = turn
            if result.get("distance_label"):
                result["label"] = str(result["distance_label"]) + turn + str(result.get("side") or "")
            break
        # A legacy straight indication from the wind field alone isn't evidence.
        if re.search(r"直線\s*[:：]", raw) and result.get("direction") == "直":
            result["direction"] = ""
    return result
