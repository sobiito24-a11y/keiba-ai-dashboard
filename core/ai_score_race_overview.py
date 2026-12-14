"""Descriptive race overview from the same frozen AI scores, never a new ranking."""
from .unified_ai_score import displayed_score
from .race_display_highlights import transfer_display


def summarize(view):
    rows = []
    observations = []
    for h in view:
        withdrawn = h.get("withdrawn") is True or h.get("odds") == "取消・除外"
        if withdrawn:
            continue
        value = displayed_score(h)
        if value is None:
            return None
        no = str(h.get("no", ""))
        if not no.isdecimal():
            return None
        rows.append((value, int(no)))
        label = transfer_display(h)
        if label:
            observations.append((int(no), label))
    if len(rows) < 3 or len({n for _, n in rows}) != len(rows):
        return None
    rows.sort(key=lambda x: (-x[0], x[1]))
    return dict(rows=rows, gap=round(rows[0][0]-rows[1][0], 1),
                observations=sorted(observations))


def render_overview(st, view):
    data = summarize(view)
    if data is None:
        st.caption("AIレース考察：全頭の有効なAI点を確認できません。")
        return
    rows = data["rows"]
    st.markdown("**AIレース考察**")
    st.write("最高AI点：" + f"{rows[0][0]:.1f}" +
             "　｜　首位と次点の差：" + f"{data['gap']:.1f}点")
    st.write("上位のAI点：" + " ／ ".join(f"{n}番 {v:.1f}" for v, n in rows[:3]))
    if data["observations"]:
        st.caption("所属・前走会場の確認：" + " ／ ".join(
            f"{n}番 {label}" for n, label in data["observations"]) +
            "（前走会場だけでは所属変更と断定しません。追加補正なし）")
    st.caption("点数帯・点差と3着内率の関係は未校正です。順位は画面のAI点と同じです。")
