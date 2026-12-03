"""Frozen v1 SABCD display classification; model and official marks unchanged.

Acceptance: 69 retrospective races; JRA S unobserved and D rate did not
improve, NAR S only eight horses. Prospective monitoring remains necessary.
Only a verified pre-start packet may produce a grade.
"""
from collections.abc import Mapping
from html import escape
import math

VERSION = "sabcd-fixed-candidate-20261203-v1"
CUTS = {"jra": (.65, .45, .30, .10), "nar": (.75, .50, .30, .10)}


def valid_score(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 <= x <= 1


def grade(value, mode):
    if mode not in CUTS or not valid_score(value):
        raise ValueError("invalid mode or score")
    return next(g for g, cut in zip("SABCD", (*CUTS[mode], 0.0)) if value >= cut)


def coherent_scores(scores):
    # Abstain on fields of three or fewer: sum=3 is degenerate there.
    if len(scores) <= 3 or not all(valid_score(x) for x in scores):
        raise ValueError("invalid race scores")
    q = [min(1 - 1e-6, max(1e-6, x)) for x in scores]
    z = [math.log(x / (1 - x)) for x in q]
    def sigmoid(a):
        return 1 / (1 + math.exp(-a))
    lo, hi = -30., 30.
    for _ in range(40):
        mid = (lo + hi) / 2
        if sum(sigmoid(x + mid) for x in z) > 3:
            hi = mid
        else:
            lo = mid
    result = [sigmoid(x + (lo + hi) / 2) for x in z]
    if abs(sum(result) - 3) > 1e-8:
        raise ValueError("coherence failed")
    return result


def evidence(row):
    # Do not infer actual history count from an imputed recent average.
    if not isinstance(row, Mapping):
        return "unverified", ("評価根拠未確認",)
    notes = []
    n = row.get("valid_history_n")
    known = isinstance(n, int) and not isinstance(n, bool) and n >= 0
    if not known:
        notes.append("過去走指数件数未確認")
    elif n <= 1:
        notes.append("有効過去走指数1件以下")
    transfer = row.get("recent_transfer")
    if transfer is True:
        notes.append("転入後の適性確認が必要")
    elif transfer is not False:
        notes.append("転入情報未確認")
    if row.get("age") == 2:
        notes.append("2歳・成長途上")
    if row.get("class_reference_available") is not True:
        notes.append("クラス基準未確認（補正なし）")
    limited = not known or n <= 1 or transfer is not False
    return ("limited" if limited else "history_available"), tuple(notes)


def from_verified_prediction(prediction, inputs, source, audit):
    """Caller authenticates race, model/input hashes, names and prestart time."""
    if not audit or set(audit) != set(inputs) or set(inputs) != set(source):
        return {}
    mode = prediction.get("mode")
    if mode not in CUTS:
        return {}
    try:
        keys = sorted(source, key=int)
        values = [source[k][1] for k in keys]
        adjusted = coherent_scores(values)
        rows = {}
        for k, value in zip(keys, adjusted):
            g = grade(value, mode)
            status, notes = evidence(inputs[k])
            rows[k] = dict(version=VERSION, grade=g, classification_value=value,
                           status="display_v1_uncalibrated", evidence_status=status,
                           evidence_notes=notes, low_grade_provisional=(g == "D" and status != "history_available"))
        return rows
    except (KeyError, ValueError, TypeError, ArithmeticError):
        return {}


def display_grade(horse):
    """Read only the validated v1 projection, never a legacy grade."""
    r = horse.get("sabcd_fixed_candidate")
    if not isinstance(r, Mapping) or r.get("version") != VERSION:
        return None
    if r.get("status") != "display_v1_uncalibrated":
        return None
    try:
        expected = grade(r.get("classification_value"), horse.get("mode"))
    except (ValueError, TypeError, ArithmeticError):
        return None
    return expected if r.get("grade") == expected else None


def detail_html(horse):
    r = horse.get("sabcd_fixed_candidate")
    if not isinstance(r, Mapping) or r.get("version") != VERSION:
        return ""
    g = display_grade(horse)
    if g is None:
        return ""
    notes = r.get("evidence_notes", ())
    body = ['<details class="detail-input-quality" data-experimental="sabcd-fixed-v1">',
            '<summary>SABCDの判定根拠・評価材料</summary>',
            '<p>中央・地方別境界による発走前の分類です。未校正のため実測確率ではありません。</p>']
    if r.get("low_grade_provisional") is True:
        body.append('<p>Dは暫定分類です。能力不足と確定しません。</p>')
    for note in notes:
        body.append('<p>' + escape(str(note)) + '</p>')
    body.append('<p>クラス補正・順位・正式印・保存予測は変更しません。</p></details>')
    return "".join(body)
