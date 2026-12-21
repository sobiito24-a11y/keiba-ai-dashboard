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
    for h in out:
        h.pop(PLACE_KEY, None)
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
        result = [dict(h, **{KEY: probs[_no(h["no"])]}) for h in out]
        try:
            weights = {k: _num(v[1]["place"]) for k, v in predicted.items()}
            units = top3_units(probs, weights)
            for h in result:
                h[PLACE_KEY] = units[_no(h["no"])]
        except (KeyError, ValueError, TypeError, OverflowError):
            pass  # Incomplete place estimates must not hide a valid win forecast.
        return result
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return out


def win_line(horse, withdrawn=False):
    if KEY not in horse:
        return ""
    p = horse[KEY]
    label = "—" if withdrawn or p is None else f"{p * 100:.1f}%"
    return ('<small class="horse-win-reference" style="display:block;font-size:11px;'
            'font-weight:700;white-space:normal" title="発走前の独立AI勝利モデルの参考推定。'
            '未校正・AI評価順とは別。回収率改善未検証。">推定勝率 ' + label + '</small>' + _place_line(horse, withdrawn))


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
            if any(KEY in h for h in view) else "") + _field_note(view)

# Tenths of a percentage point. This projection never enters model features.
PLACE_KEY = "prestart_top3_tenths"


def top3_units(wins, weights):
    """Rescale the original positive estimates, respecting win <= top3 <= 1."""
    if (len(wins) < 3 or wins.keys() != weights.keys()
            or any(not 0 < p <= 1 for p in weights.values())
            or any(not 0 <= p <= 1 for p in wins.values())
            or not math.isclose(math.fsum(wins.values()), 1, abs_tol=1e-6)):
        raise ValueError("incomplete field")
    if len(wins) == 3:
        return dict.fromkeys(wins, 1000)
    # Find c such that sum(clip(c * place_i, win_i, 1)) == 3.
    def project(scale):
        return {k: min(1., max(wins[k], scale * p)) for k, p in weights.items()}

    lo, hi = 0., 1.
    for _ in range(60):
        if math.fsum(project(hi).values()) >= 3:
            break
        hi *= 2
    else:
        raise ValueError("unstable scale")
    for _ in range(52):
        mid = (lo + hi) / 2
        if math.fsum(project(mid).values()) < 3:
            lo = mid
        else:
            hi = mid
    exact = {k: p * 1000 for k, p in project(hi).items()}
    floors = {k: round(round(w * 100, 1) * 10) for k, w in wins.items()}
    units = {k: max(int(v), floors[k]) for k, v in exact.items()}
    # Allocate rounding residual by largest deficit, breaking ties by number.
    while sum(units.values()) < 3000:
        k = max((k for k in units if units[k] < 1000),
                key=lambda k: (exact[k] - units[k], -int(k)))
        units[k] += 1
    while sum(units.values()) > 3000:
        k = max((k for k in units if units[k] > floors[k]),
                key=lambda k: (units[k] - exact[k], -int(k)))
        units[k] -= 1
    return units


def _place_line(h, withdrawn):
    if withdrawn or h.get(KEY) is None or PLACE_KEY not in h:
        return ""
    return ('<small style="display:block;font-size:11px;color:#0f766e;font-weight:700">'
            f'推定3着内 {h[PLACE_KEY]/10:.1f}%</small>')


def _field_note(view):
    if not view or any(h.get(KEY) is None or PLACE_KEY not in h for h in view):
        return ""
    peak = max(h[PLACE_KEY] for h in view)
    leaders = [h for h in view if h[PLACE_KEY] == peak]
    note = f"推定3着内の最高値 {peak/10:.1f}%"
    if view[0]["mode"] == "jra" and peak <= 320:
        note += " ｜ 混戦の目安（中央・最高32%以下）"
    if (len(leaders) == 1 and all(h.get("axis_kind") == "new_reference" for h in view)
            and {h.get("axis_layer") for h in view} == set(range(1, len(view)+1))):
        leader = leaders[0]
        layer = next(h for h in view if h["axis_layer"] == 1)
        if leader is layer:
            note += f' ｜ 軸候補参考：独立AIの3着内・3層AIともに{leader["no"]}番が1位'
        else:
            note += f' ｜ 独立AIの3着内1位 {leader["no"]}番・3層AI1位 {layer["no"]}番'
    return ('<p><b>' + escape(note) + '</b></p>'
            '<p class="help">推定3着内は独立AIの参考値を全頭合計300%に調整。'
            '未校正・検証中。勝率、AI評価順、印への加点はありません。</p>')
