"""Non-scoring, evidence-limited display of independently estimated win probability."""
from collections.abc import Mapping
from datetime import datetime
from html import escape
from hashlib import sha256
import json
import math
import unicodedata

KEY = "prestart_win_reference"
MODEL = "independent_ai_v3_20261012_beta1"


def _name(x):
    return "".join(unicodedata.normalize("NFKC", str(x or "")).split())


def _no(x):
    if isinstance(x, bool):
        raise ValueError("horse number")
    s = str(x)
    if not s.isdigit() or int(s) <= 0:
        raise ValueError("horse number")
    return str(int(s))


def _time(x):
    t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone")
    return t


def _num(x):
    if isinstance(x, bool):
        raise ValueError("number")
    f = float(x)
    if not math.isfinite(f):
        raise ValueError("number")
    return f


def _by_no(rows, no_key, name_key):
    out = {}
    for row in rows:
        k, name = _no(row[no_key]), _name(row[name_key])
        if not name or k in out:
            raise ValueError("roster")
        out[k] = (name, row)
    return out


def attach(view, prediction, *, race_id):
    """Use existing saved win-model probabilities only; never convert AI scores."""
    out = [dict(h, **{KEY: None}) for h in view]
    try:
        if not isinstance(prediction, Mapping) or len(out) < 3:
            return out
        mode = out[0].get("mode")
        if (not race_id or mode not in ("jra", "nar") or
            any(h.get("mode") != mode for h in out) or
            prediction.get("status") != "reference" or
            prediction.get("origin") != "new_prediction" or
            prediction.get("model_id") != MODEL or
            str(prediction.get("race_id")) != str(race_id) or
            prediction.get("mode") != mode):
            return out
        packet = prediction["input"]
        if prediction.get("input_hash") and sha256(json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest() != prediction["input_hash"]:
            return out
        if str(packet.get("race_id")) != str(race_id) or packet.get("mode") != mode:
            return out
        generated, post = _time(prediction["generated_at"]), _time(packet["post_time"])
        if not generated < post:
            return out
        # With a scratch/withdrawal or partial roster, the original probability
        # distribution is no longer the current field; never renormalize it.
        if any(h.get("withdrawn") or h.get("odds") == "取消・除外" for h in out):
            return out
        shown = _by_no(out, "no", "name")
        predicted = _by_no(prediction["horses"], "horse_no", "name")
        inputs = _by_no(packet["horses"], "horse_no", "name")
        if (set(shown) != set(predicted) or set(shown) != set(inputs) or
            any(shown[k][0] != predicted[k][0] or shown[k][0] != inputs[k][0] or
                inputs[k][1].get("known_withdrawn") for k in shown)):
            return out
        probs = {k: _num(v[1]["win"]) for k, v in predicted.items()}
        if any(not 0 <= p <= 1 for p in probs.values()) or not math.isclose(math.fsum(probs.values()), 1, abs_tol=1e-6):
            return out
        return [dict(h, **{KEY: probs[_no(h["no"])]}) for h in out]
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return out


def win_line(horse, withdrawn=False):
    if KEY not in horse:
        return ""
    p = horse[KEY]
    label = "—" if withdrawn or p is None else f"{p * 100:.1f}%"
    return ('<small class="horse-win-reference" style="display:block;font-size:11px;'
            'font-weight:700;white-space:normal" title="発走前の独立AI勝利モデルの参考推定。'
            '未校正・AI評価順とは別。回収率改善未検証。">推定勝率 ' + label + '</small>')


def _rank_value(v):
    n = _num(v)
    if not n.is_integer() or n < 1:
        raise ValueError("rank")
    return int(n)


def review_candidate(view, *, basis):
    """At most one optional review; never change marks, selection or sort."""
    try:
        if len(view) < 6 or any(h.get("withdrawn") or h.get("odds") == "取消・除外" for h in view):
            return None
        if len({_no(h["no"]) for h in view}) != len(view):
            return None
        if basis == "unified":
            if any((h.get("unified_ai_score_display") or {}).get("status") != "ready" for h in view):
                return None
            ordered = sorted(view, key=lambda h: (-_num(h["unified_ai_score_display"]["score"]), int(_no(h["no"]))))
        elif basis == "independent":
            ranks = [_rank_value(h["independent_ai_sabcd"]["rank"]) for h in view]
            if sorted(ranks) != list(range(1, len(view) + 1)):
                return None
            ordered = sorted(view, key=lambda h: _rank_value(h["independent_ai_sabcd"]["rank"]))
        else:
            return None
        # Re-rank displayed pure ability values only when complete.
        pure = { _no(h["no"]): _num(h["ability"]) for h in view }
        if len(pure) != len(view):
            return None
        ranks = {k: 1 + sum(v > x for v in pure.values()) for k, x in pure.items()}
        pool = [(ranks[_no(h["no"])], i, h) for i, h in enumerate(ordered, 1)
                if i > 5 and ranks[_no(h["no"])] <= 5]
        if not pool:
            return None
        ability_rank, ai_rank, h = min(pool, key=lambda t: (t[0], t[1], int(_no(t[2]["no"]))))
        return dict(no=_no(h["no"]), name=h["name"], ai_rank=ai_rank, pure_rank=ability_rank)
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return None


def review_html(view, *, basis):
    row = review_candidate(view, basis=basis)
    if not row:
        return ""
    source = "AI評価順" if basis == "unified" else "独立AI評価順"
    return ('<details class="detail-input-quality"><summary>再確認候補（参考・1頭）</summary>'
            '<p><b>' + escape(row["no"]) + '番 ' + escape(str(row["name"])) + '</b>｜'
            + source + str(row["ai_rank"]) + '位・純能力' + str(row["pure_rank"]) + '位</p>'
            '<p class="help">上位5頭から漏れた純能力上位馬。既存順位・✓・印・購入判断は変更しません。'
            '候補追加の有効性は前向き検証中。</p></details>')


def win_legend(view):
    return ('<p class="help">推定勝率：保存された発走前の独立AI勝利モデル（参考・未校正）。'
            'AI評価順とは別物です。全頭照合できない場合・取消等は「—」。的中・回収を保証しません。</p>'
            if any(KEY in h for h in view) else "")
