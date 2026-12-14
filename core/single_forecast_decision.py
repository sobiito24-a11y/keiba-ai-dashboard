"""One frozen Dashboard conclusion, derived only from the displayed unified marks.
Ticket examples are fixed paper-test rules, not purchase recommendations.
"""
from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
from .unified_marks_shadow import _index, _order, _prob

KEY = "single_forecast_decision_v1"


def build(race):
    from .unified_marks_archive import display_packet
    packet = display_packet(race)
    out = dict(version=KEY, race_id=str(race.get("race_id") or ""),
               mode=race.get("race_mode"), forecast_version=packet.get("version"),
               forecast_recorded_at=packet.get("recorded_at"),
               prediction_created_at=race.get("prediction_created_at"),
               status="unavailable", verdict="見送り", axis=None, axis_grade="未確認",
               partners=[], tickets=[], point_count=0, warnings=[], reasons=[],
               scope="paper_test_only")
    if packet.get("status") != "shadow":
        out["warnings"] = ["統一印未算出"]
        return out
    rows = packet["rows"]
    axes = [x for x in rows if x["mark"] == "◎"]
    if not axes:
        out.update(status="ready", axis_grade="なし", reasons=["統一◎不在"])
        return out
    if len(axes) != 1:
        out["warnings"] = ["統一◎の照合不一致"]
        return out
    a = axes[0]
    out.update(axis={k:a[k] for k in ("no","name","mark")},
               axis_grade=a.get("axis") or "未確認", reasons=a.get("reasons", [])[:3])
    try:
        h = _index(race.get("horses") or [])
        ind = _index(((race.get("mobile_snapshot") or {}).get("independent_ai_v3") or {}).get("horses") or [])
        if set(h) != set(ind) or any(h[n].get("horse_name") != ind[n].get("name") for n in h):
            raise ValueError("独立AI全頭照合不一致")
        scores = {n:_prob(x.get("win")) for n,x in ind.items()}
        if sum(scores.values()) <= 0:
            raise ValueError("独立AI勝率不足")
        rank = _order(scores).index(a["no"]) + 1
        out["independent_win_rank"] = rank
        out["status"] = "ready"
        if rank >= 4:
            out["warnings"].append("独立AI勝率4位以下（暫定見送り条件）")
        # Historical price completeness is not evidence of pre-start timing.
        # Do not use market rank as a hard gate.
        from .prediction_quality import audit_prices, win_price
        q = audit_prices(list(h.values()))
        if q["status"] == "complete":
            market = {n:win_price(x.get("odds_at_prediction")) for n,x in h.items()}
            mr = 1 + sum(v < market[a["no"]] for v in market.values())
            out["saved_market_rank"] = mr
            if mr >= 7:
                out["warnings"].append("保存単勝7位以下（取得時刻未確認・参考）")
        if rank >= 4 or out["axis_grade"] not in ("A","B"):
            return out
        partners = [{k:x[k] for k in ("no","name","mark")}
                    for x in rows if x["mark"] in ("○","▲")]
        if len(partners) != 2 or len({x["mark"] for x in partners}) != 2:
            out["warnings"].append("○▲不足・重複")
            return out
        out["verdict"] = "勝負候補" if out["axis_grade"] == "A" else "通常"
        out["partners"] = partners
        out["tickets"] = [dict(kind=kind,horses=sorted([a["no"],x["no"]]),stake=100)
                          for kind in ("馬連","ワイド") for x in partners]
        out["point_count"] = len(out["tickets"])
        return out
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        out.update(status="unavailable", warnings=[str(exc)])
        return out


def attach(race, origin="legacy_recomputed"):
    if KEY in race:
        return race
    return dict(race, **{KEY:dict(build(race), origin=origin,
                                  recorded_at=datetime.now(timezone.utc).isoformat())})


def display(race):
    """Verify a stored decision against the exact saved forecast and inputs.
    Do not silently replace malformed or legacy decisions with a new one.
    """
    p = race.get(KEY)
    if not isinstance(p, Mapping):
        return None
    if p.get("origin") not in ("new_prediction","legacy_recomputed") or not p.get("recorded_at"):
        return None
    expected = build(race)
    if any(p.get(k) != v for k,v in expected.items()):
        return None
    return deepcopy(p)


def render(st, decision, withdrawn=()):
    if not decision:
        st.warning("統一判断未確認 — 見送り（研究）")
        return
    axis = decision.get("axis")
    affected = {x["no"] for x in decision.get("partners", [])}
    if axis:
        affected.add(axis["no"])
    invalid = bool(affected & set(withdrawn))
    verdict = "見送り" if invalid else decision["verdict"]
    st.subheader("レース判定："+verdict+"（研究）")
    st.caption("軸信頼度："+decision["axis_grade"]+"｜"+("新規予想時に固定" if decision["origin"]=="new_prediction" else "旧保存入力から再計算"))
    if axis:
        st.markdown(f'**唯一の軸：◎ {axis["no"]} {axis["name"]}**')
    else:
        st.caption("統一◎なし・代替軸なし")
    if invalid:
        st.warning("軸・相手に取消／除外あり。保存判断は無効（変更せず記録として保持）。")
    elif decision["point_count"]:
        labels = "・".join(f'{x["mark"]}{x["no"]}' for x in decision["partners"])
        st.caption("仮想検証：馬連 ◎－"+labels+" 2点／ワイド ◎－"+labels+" 2点")
        st.caption("合計4点・400円の固定試算。購入推奨ではなく、回収率は未検証。")
    else:
        st.caption("買い目なし（仮想検証0点）")
    for reason in decision["reasons"]:
        st.caption("根拠："+reason)
    for warning in decision["warnings"]:
        st.warning(warning)
