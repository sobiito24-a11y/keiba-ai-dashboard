"""Read-only comparison of actual prior runs; no score or selection changes."""
from collections.abc import Mapping
from decimal import Decimal
from html import escape
import math
import re
import unicodedata

from .course_evidence_comparison import day, current_condition, condition, integer, seconds
from . import class_index_context as classes

def text(v):
    return unicodedata.normalize("NFKC", str(v if v is not None else "")).strip()

def signed_margin(value, finish):
    """Published seconds, not lengths. First vs second negative, others positive."""
    raw = text(value).replace("−", "-")
    if raw.startswith("(") and raw.endswith(")"):
        raw = raw[1:-1].strip()
    if not finish or not re.fullmatch(r"[+-]?\d{1,2}\.\d{1,2}", raw):
        return None
    n = Decimal(raw)
    if (finish == 1 and n > 0) or (finish > 1 and n < 0):
        return None
    return n

def late_rank(run):
    rank, field = integer(run.get("past_late3f_rank")), integer(run.get("past_late3f_field"))
    heads = integer(run.get("past_head_count"))
    if not rank or not field or not 1 < field <= 40 or rank > field or (heads and heads != field):
        return None
    try:
        late = float(run.get("past_late3f_seconds"))
    except (TypeError, ValueError, OverflowError):
        return None
    t = seconds(run.get("finish_time"))
    return rank if math.isfinite(late) and 20 <= late <= 70 and (t is None or late < t) else None

def _unique_class(venue, labels):
    """Mobile's explicit class parser only; contradictory labels fail closed."""
    parsed = [p for label in labels if (p := classes.parse_class(venue, label))]
    if not parsed:
        return None
    first = parsed[0]
    signature = lambda p: tuple(p.get(k) for k in ("kind", "classes", "groups", "age", "flags", "grade"))
    return first if all(signature(p) == signature(first) for p in parsed) else None

def relation(horse, run, current, cutoff):
    past = condition(run)
    if not current or not past or current[1] != past[1]:
        return None
    # This study compares NAR only within a venue. Never equate transferred tiers.
    if horse.get("mode") == "nar" and current[0] != past[0]:
        return None
    if hasattr(classes, "display_current_class"):
        now = classes.display_current_class(horse)
        old = classes.display_past_class(run)
        value = classes.display_relation(old, now, past_date=day(run.get("date")), current_date=cutoff)
        return value if value in ("上位", "同級", "下位") else None
    ctx = horse.get("race_context") or {}
    now = _unique_class(current[0], (ctx.get("raw_class_text"),ctx.get("race_data2"),ctx.get("race_name")))
    if horse.get("mode") == "nar":
        from .nar_past_class_display import official_class
        official, _ = official_class(run)
        old = classes.parse_class(past[0], official) if official else classes.parse_class(past[0], run.get("race_name"))
    else:
        old = _unique_class(past[0], (run.get("race_name"),run.get("class_raw"),run.get("class_grade_raw")))
    if not old or not now or old.get("flags") or now.get("flags"):
        return None
    if horse.get("mode") == "jra" and old["venue"] in classes.JRA_VENUES and now["venue"] in classes.JRA_VENUES:
        def tier(p):
            if p["kind"] == "grade":
                return p["grade"]
            if p["kind"] == "jra_flat" and len(p["classes"]) == 1:
                return p["classes"][0]
            return None
        x,y = tier(old),tier(now)
        if x in classes.JRA_CLASSES and y in classes.JRA_CLASSES:
            i,j = (classes.JRA_CLASSES.index("未勝利" if k == "新馬" else k) for k in (x,y))
            return "上位" if i < j else "下位" if i > j else "同級"
        return None
    result = classes.compare_admin(old,now)
    if result == "同級・組比較不能" and current[0] not in ("名古屋","笠松"):
        groups = [p["groups"][0][1] if p["groups"] else () for p in (old,now)]
        if not any(groups):
            return "同級"
    return {"上位級":"上位","上位組":"上位","同一組":"同級","同級":"同級","下位級":"下位","下位組":"下位"}.get(result)

def prior_runs(horse):
    ctx = horse.get("race_context") or {}
    cutoff = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
    if not cutoff:
        return []
    all_runs = horse.get("class_margin_runs") or (horse.get("explorer_facts") or {}).get("runs") or ()
    dated = {}
    duplicates = set()
    for run in all_runs:
        if not isinstance(run, Mapping):
            continue
        when = day(run.get("date"))
        if not when or when >= cutoff:
            continue
        if when in dated:
            duplicates.add(when)
        dated[when] = run
    return [dated[d] for d in sorted(dated, reverse=True)[:3] if d not in duplicates and integer(dated[d].get("finish"))]

def actual_corner(run):
    heads = integer(run.get("past_head_count"))
    rank = integer(run.get("past_corner4"))
    return rank if rank and rank <= 40 and (not heads or rank <= heads) else None

def comparison_rows(view, cells):
    rows = []
    for horse in sorted(view, key=lambda h: integer(h.get("no")) or 999):
        row = cells[str(horse["no"])]
        ctx = horse.get("race_context") or {}
        cutoff = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
        current = current_condition(horse)
        basic = dict(no=horse.get("no"), name=horse.get("name"), ability=row.get("ability_rank"),
                     corner=row.get("corner"), clock=row.get("evidence_clock"))
        runs = prior_runs(horse)
        if horse.get("class_margin_runs"):
            clocks=[seconds(run.get("finish_time")) for run in runs if current and condition(run)==current and text(run.get("past_going"))=="良"]
            clocks=[t for t in clocks if t is not None]
            basic["clock"]=min(clocks) if clocks else None
        if not runs:
            rows.append(dict(basic, cls=None, finish=None, margin=None, late=None, actual=None, label="過去走未取得"))
        for run in runs:
            finish = integer(run.get("finish"))
            rows.append(dict(basic, cls=relation(horse,run,current,cutoff), finish=finish,
                             margin=signed_margin(run.get("finish_margin"),finish), late=late_rank(run),
                             actual=actual_corner(run), label=run.get("label") or "", date=run.get("date"),
                             venue=run.get("venue"), distance=run.get("distance")))
    return rows

def highlight(row, limit=Decimal("0.9")):
    cls, margin, finish = row.get("cls"), row.get("margin"), row.get("finish")
    if margin is None:
        return False
    if cls in ("同級","上位"):
        return margin <= limit
    return cls == "下位" and finish == 1 and margin <= Decimal("-0.3")

def fmt(v, suffix=""):
    return escape(str(v))+suffix if v is not None and v != "" else "—"

def clock_text(v):
    if not isinstance(v,(float,int)) or not math.isfinite(v):
        return "—"
    m,s = divmod(round(v*10),600)
    return f"{m}:{s/10:04.1f}"

def panel_html(view, cells):
    if not view:
        return ""
    parts = ['<details id="class-margin-panel" class="class-margin-panel" style="margin:8px 0;padding:12px;border:1px solid #b6c5d4;border-radius:8px">'
             '<summary><strong>クラス・着差比較</strong></summary>'
             '<div style="display:flex;flex-wrap:wrap;gap:10px;margin:10px 0">'
             '<label>クラス <select id="class-margin-class"><option value="all">全頭</option>'
             '<option value="上位">上位</option><option value="同級">同級</option><option value="下位">下位</option><option value="unknown">比較不能</option></select></label>'
             '<label>着差基準（秒） <select id="class-margin-limit"><option>0.3</option><option>0.6</option><option selected>0.9</option><option>1.2</option></select></label></div>'
             '<p class="help">近3走を個別表示。1着は2着馬との差（負）、敗戦は勝ち馬との差（正）。'
             '上位・同級は指定着差以内、下位は0.3秒以上差をつけた勝利を緑で表示。上がり1〜3位も別に強調。'
             '評価点・選択馬は変更しません。</p>'
             '<div style="overflow-x:auto"><table style="width:100%;min-width:650px;border-collapse:collapse;font-size:13px">'
             '<thead><tr>'+''.join('<th scope="col" style="padding:5px">'+h+'</th>' for h in
             ("馬番・馬名","純能力順位","過去走","級","着順","着差（秒）","上がり","実4角","今回4角","持ち時計（良）"))+'</tr></thead><tbody>']
    for r in comparison_rows(view,cells):
        cls = r["cls"] or "unknown"
        m = r["margin"]
        margin = "未取得" if m is None else format(m,"+f") if m else "0.0"
        color = 'color:#16834c;font-weight:bold' if highlight(r) else ''
        late_style = 'color:#16834c;font-weight:bold' if r["late"] and r["late"] <= 3 else ''
        past = fmt(r["label"]) + (("<br><small>"+fmt(r.get("date"))+" "+fmt(r.get("venue"))+" "+fmt(r.get("distance"))+"</small>") if r.get("date") else "")
        values = [fmt(r["no"])+" "+fmt(r["name"]),fmt(r["ability"],"位"),past,fmt(r["cls"] or "比較不能"),
                  fmt(r["finish"],"着"),'<span data-class-margin-value style="'+color+'">'+margin+'</span>',
                  '<span style="'+late_style+'">'+fmt(r["late"],"位")+'</span>',fmt(r["actual"]),fmt(r["corner"]),clock_text(r["clock"])]
        parts.append('<tr data-class-margin-row data-class="'+escape(cls)+'" data-finish="'+fmt(r["finish"])+'" data-margin="'+(str(m) if m is not None else '')+'">'+
                     ''.join('<td style="padding:6px;border-top:1px solid #b6c5d4">'+v+'</td>' for v in values)+'</tr>')
    parts.append('</tbody></table></div><p id="class-margin-empty" hidden>該当する過去走がありません。</p>'
                 '<p class="help">持ち時計は確認済み近3走の同場・同距離・良馬場の最速時計（未補正）。'
                 '地方の他場・異なる芝ダート・曖昧なクラスは比較不能。未取得の情報は推定しません。</p></details>')
    return ''.join(parts)
