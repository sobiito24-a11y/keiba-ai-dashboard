"""Single Dashboard conclusion, frozen with its forecast. Paper evaluation only.

Legacy research functions and archived records are retained, never invoked here
except the two production mark generators used to obtain the existing primary marks.
"""
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json

from .unified_marks_shadow import _index, _prob, _order, research_marks
from .unified_marks_archive import KEY as MARK_KEY, display_packet

KEY = "unified_race_decision_v1"
MARK_VERSION = "unified_marks_single_v1"
COVERAGE = 0.70
GAP_RATIO = 0.65


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _cap(n, has_axis):
    # Partner cap, plus the sole axis when available.
    return min(n, (3 if n <= 8 else 4 if n <= 11 else 5 if n <= 14 else 6) + int(has_axis))


def _inputs(race):
    h = _index(race.get("horses") or [])
    ind = _index(((race.get("mobile_snapshot") or {}).get("independent_ai_v3") or {}).get("horses") or [])
    if not h or set(h) != set(ind) or any(not h[n].get("horse_name") or h[n]["horse_name"] != ind[n].get("name") for n in h):
        raise ValueError("独立AIの全頭照合不一致")
    p = {n: _prob(ind[n].get("place")) for n in h}
    w = {n: _prob(ind[n].get("win")) for n in h}
    if sum(p.values()) <= 0 or sum(w.values()) <= 0:
        raise ValueError("独立AI参考値不足")
    return h, p, w


def _choose(rows, p, allowed):
    """Keep ◎○▲, then add only close place-score candidates to a total cap."""
    primary = [deepcopy(x) for x in rows if x["mark"] in ("◎", "○", "▲")]
    if not primary:
        raise ValueError("主要印なし")
    used = {x["no"] for x in primary}
    if len(used) != len(primary) or not used <= set(p):
        raise ValueError("主要印の照合不一致")
    cap = max(len(primary), _cap(len(p), any(x['mark'] == '◎' for x in primary)))
    total = sum(p.values())
    share = sum(p[n] for n in used) / total
    reference = min(p[n] for n in used)
    selected = [x["no"] for x in primary]
    stop = "上限"
    for n in _order(p):
        if n in used or n not in allowed:
            continue
        if len(selected) >= cap:
            break
        if share >= COVERAGE:
            stop = "参考値の累積基準"
            break
        if p[n] <= 0 or (reference > 0 and p[n] < GAP_RATIO * reference):
            stop = "参考値の差"
            break
        selected.append(n)
        share += p[n] / total
        reference = p[n]
    else:
        stop = "候補終了"
    return primary, selected, cap, share, stop


def _new_marks(race, base):
    """Current primary marks remain unchanged; only secondary marks are revised."""
    h, p, _ = _inputs(race)
    primary, selected, _, _, _ = _choose(base["rows"], p, set(h))
    axis_rows = _index(((race.get("mobile_snapshot") or {}).get("axis_confidence_v2") or {}).get("horses") or [])
    rows = primary + [dict(no=n, name=h[n]["horse_name"], mark="△",
                          reasons=["独立AI馬券内参考値・頭数上限・差を確認"],
                          axis=axis_rows.get(n, {}).get("axis_confidence") or "未確認")
                      for n in selected[len(primary):]]
    return dict(base, version=MARK_VERSION, rows=rows)


def build(race, origin="legacy_recomputed"):
    from .prediction_quality import audit_prices, win_price
    packet = display_packet(race)
    record = dict(version=KEY, race_id=str(race.get("race_id") or ""), mode=race.get("race_mode"),
                  prediction_created_at=race.get("prediction_created_at"),
                  forecast_version=packet.get("version"), forecast_origin=packet.get("origin"),
                  forecast_recorded_at=packet.get("recorded_at"), forecast_hash=_digest(packet),
                  origin=origin, recorded_at=_stamp(), classification="見送り",
                  status="unavailable", axis=None, axis_group="unknown", partners=[],
                  tickets=[], points=0, reasons=[], warnings=[], scope="paper_research",
                  rule=dict(coverage=COVERAGE, gap_ratio=GAP_RATIO, cap_is_total=False))
    try:
        if packet.get("status") != "shadow":
            raise ValueError("統一印未算出")
        h, p, w = _inputs(race)
        rows = packet["rows"]
        by_no = {row["no"]: row for row in rows}
        _, selected, cap, share, stop = _choose(rows, p, set(by_no))
        if packet.get("version") == MARK_VERSION:
            # Already selected by this policy. No second, conflicting shortlist.
            selected = [row["no"] for row in rows]
            share = sum(p[n] for n in selected) / sum(p.values())
        axis = next((x for x in rows if x["mark"] == "◎"), None)
        group = axis.get("axis") if axis else "none"
        if group not in ("A", "B", "none"):
            group = "unknown"
        partners = [dict(no=n, name=h[n]["horse_name"], mark=by_no[n]["mark"])
                    for n in selected if not axis or n != axis["no"]]
        warnings = []
        rank = None
        market_rank = None
        if axis:
            rank = _order(w).index(axis["no"]) + 1
            if rank >= 4:
                warnings.append("独立AI勝率4位以下（除外条件として未検証）")
            quality = audit_prices(list(h.values()))
            if quality["market_rank_eligible"]:
                price = win_price(h[axis["no"]].get("odds_at_prediction"))
                market_rank = 1 + sum(win_price(x.get("odds_at_prediction")) < price for x in h.values())
                if market_rank >= 7:
                    warnings.append("保存単勝7位以下（取得時刻・危険条件は未検証）")
            else:
                warnings.append("保存単勝の欠損・不整合：市場順位未判定")
        if not axis:
            reasons = ["統一◎不在"]
        elif group not in ("A", "B"):
            reasons = ["軸信頼度未確認"]
        elif not partners:
            reasons = ["相手候補なし"]
        else:
            reasons = ["統一◎のみを軸に使用", "軸信頼度" + group, "相手：" + stop]
        classification = "候補あり" if axis and partners and group in ("A","B") else "見送り"
        tickets = []
        if classification != "見送り":
            # Fixed paper template, not price/EV or stake advice.
            tickets = [dict(kind="quinella", horses=sorted([axis["no"], x["no"]])) for x in partners]
            tickets += [dict(kind="wide", horses=sorted([axis["no"], x["no"]]))
                        for x in partners if x["mark"] in ("○", "▲")]
        record.update(status="ready", classification=classification, axis=deepcopy(axis),
                      axis_group=group, partners=partners, selected=selected, field=len(h),
                      cap=cap, place_score_share=share, cutoff=stop, independent_win_rank=rank,
                      saved_market_rank=market_rank, tickets=tickets, points=len(tickets),
                      reasons=reasons[:3], warnings=warnings[:3])
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        record["warnings"] = [str(exc)]
    record["record_hash"] = _digest(record)
    return record


def freeze_race(race, origin="legacy_recomputed"):
    """Normal Dashboard path. Do not regenerate retired parallel research."""
    from .prediction_quality import attach as attach_quality
    current = race
    source = "legacy_recomputed" if MARK_KEY in race else origin
    if MARK_KEY not in race:
        base = research_marks(race)
        if origin == "new_prediction" and base.get("status") == "shadow":
            if race.get("race_mode") == "jra":
                from .unified_marks_partner import research_partner_marks
                partner = research_partner_marks(race, base)
                if partner.get("status") == "shadow":
                    base = partner
            try:
                base = _new_marks(race, base)
            except (ValueError, TypeError, AttributeError, KeyError, IndexError):
                # An incomplete secondary model is not grounds to rewrite primary marks.
                pass
        base = dict(base, mode=race.get("race_mode"), race_id=str(race.get("race_id") or ""),
                    prediction_created_at=race.get("prediction_created_at"), origin=origin, recorded_at=_stamp())
        current = dict(race, **{MARK_KEY: base})
    current = attach_quality(current)
    if KEY not in current:
        current = dict(current, **{KEY: build(current, source)})
    return current


def freeze_event(event, origin="legacy_recomputed", race_id=None):
    races = [freeze_race(r, origin) if race_id is None or str(r.get("race_id")) == str(race_id) else r
             for r in event["races"]]
    return dict(event, races=races) if any(a is not b for a,b in zip(races,event["races"])) else event


def display_decision(race):
    """Do not silently replace a corrupt or mismatched frozen record."""
    try:
        record = deepcopy(race[KEY])
        checksum = record.pop("record_hash")
        if (checksum != _digest(record) or record["version"] != KEY
                or record["forecast_hash"] != _digest(display_packet(race))
                or record["race_id"] != str(race.get("race_id") or "")
                or record["mode"] != race.get("race_mode")
                or record["prediction_created_at"] != race.get("prediction_created_at")):
            raise ValueError("保存判定の照合不一致")
        return dict(record, record_hash=checksum)
    except (KeyError, ValueError, TypeError, AttributeError):
        return dict(status="unavailable", classification="見送り", axis=None,
                    axis_group="unknown", partners=[], tickets=[], points=0,
                    warnings=["保存判定の照合不一致・未保存"])


def render(st, record, view):
    """Single visible conclusion. Withdrawals suspend, never select a new axis."""
    if not isinstance(record, Mapping):
        return
    withdrawn = {str(x.get("no")) for x in view
                 if x.get("odds") == "取消・除外" or x.get("withdrawn") is True}
    axis = record.get("axis")
    selected = set(str(n) for n in record.get("selected", []))
    suspended = bool(selected & withdrawn)
    saved_verdict = record.get("classification", "見送り")
    # Older labels are archival only; neither A nor B implies a stake recommendation.
    verdict = "見送り（取消・除外）" if suspended else ("候補あり" if saved_verdict in ("勝負", "通常", "候補あり") else "見送り")
    st.subheader("買い目検証：" + verdict)
    group = {"A":"A", "B":"B", "none":"◎不在"}.get(record.get("axis_group"), "未確認")
    st.write("軸信頼度：" + group)
    if axis:
        st.write(f'◎ {axis["no"]} {axis["name"]}')
    else:
        st.caption("軸なし。別の軸候補は出しません。")
    partners = record.get("partners") or []
    if partners:
        st.write("相手：" + " ／ ".join(f'{x["mark"]}{x["no"]} {x["name"]}' for x in partners))
    if suspended or verdict == "見送り" or record.get("status") != "ready":
        st.info("検証上の買い目：なし（0点）")
        if suspended:
            st.caption("当初の保存判定は変更せず、現在の表示のみ停止。")
    else:
        for kind, label in (("quinella", "馬連"), ("wide", "ワイド")):
            tickets = [t for t in record["tickets"] if t["kind"] == kind]
            if tickets:
                st.write(label+"："+ "、".join("－".join(map(str,t["horses"])) for t in tickets)+f"（{len(tickets)}点）")
        st.caption(f'仮想検証 合計{record["points"]}点。購入指示・利益保証ではありません。')
    if record.get("reasons"):
        st.caption("根拠："+"／".join(record["reasons"][:3]))
    for warning in record.get("warnings", [])[:3]:
        st.warning(warning)
    st.caption("軸信頼度は参考記録です。勝負・通常の区分は使用しません。"+(
        "新規予想時の固定記録。" if record.get("origin") == "new_prediction"
        else "旧保存入力からの再計算、または未保存。発走前の判断とは区別します。"))
