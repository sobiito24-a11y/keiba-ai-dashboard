"""Dated previous-start characteristics, independent of scores and outcomes.
No inference from unavailable facts. Observations are reference-only.
"""
from collections.abc import Mapping
from math import isfinite
import re
import unicodedata

VERSION = "running-evidence-v3"
LABELS = ("前走", "2走前", "3走前")


def _map(v):
    return v if isinstance(v, Mapping) else {}


def _number(v):
    if isinstance(v, bool):
        return None
    try:
        n = float(v)
        return n if isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _turn(v):
    # Only an explicit course direction. Never infer from a venue or wind.
    s = unicodedata.normalize("NFKC", str(v or "")).strip()
    m = re.fullmatch(r"(?:芝|ダート|ダ|障害)?\s*([左右直])(?:回り|回|線)?(?:\s*(?:内|外|内回り|外回り|A|B|C|D|コース))*", s)
    return m[1] if m else None


def _consistent_turn(*values):
    known = {_turn(v) for v in values} - {None}
    return next(iter(known)) if len(known) == 1 else None


def _age(h):
    m = re.fullmatch(r"(?:牡|牝|セ|セン)([1-9][0-9]?)", str(h.get("age") or "").strip())
    return int(m[1]) if m else None


def _finish(v):
    m = re.fullmatch(r"([1-9]\d*)(?:\.0)?(?:着)?", str(v or "").strip())
    return int(m[1]) if m else None


def _runs(h):
    from .candidate_profile import day
    ctx = _map(h.get("race_context"))
    target = day(ctx.get("race_date") or ctx.get("date") or ctx.get("開催日"))
    if not target:
        return []
    slots = {}
    for r in _map(h.get("explorer_facts")).get("runs") or []:
        if not isinstance(r, Mapping) or r.get("label") not in LABELS:
            continue
        label = r["label"]
        if label in slots:
            return []
        slots[label] = r
    dated = [(day(slots[label].get("date")), slots[label]) for label in LABELS if label in slots]
    dated = [(d,r) for d,r in dated if d and d < target]
    if len({d for d,_ in dated}) != len(dated) or any(a[0] <= b[0] for a,b in zip(dated,dated[1:])):
        return []
    return [r for _,r in dated]


def _upgrade(h):
    from .jockey_positive import identity
    p = _map(h.get("explorer_facts"))
    j = _map(_map(_map(h.get("candidate_evidence")).get("audit")).get("jockey"))
    now, prev = identity(p.get("current_jockey")), identity(p.get("previous_jockey"))
    if not (now and prev and now != prev and j.get("upgrade") is True
            and j.get("jockey_change_status") == "乗替" and p.get("jockey_status") == "乗替"
            and now == identity(j.get("current_jockey_name"))
            and prev == identity(j.get("previous_jockey_name"))):
        return None
    rate, old = _number(j.get("current_jockey_place_rate")), _number(j.get("previous_jockey_place_rate"))
    n, pn = _number(j.get("current_jockey_sample_size")), _number(j.get("previous_jockey_sample_size"))
    if None in (rate,old,n,pn) or not (0<=rate<=100 and 0<=old<=100 and n>=20 and pn>=20 and n.is_integer() and pn.is_integer()):
        return None
    return rate-old if rate-old>=15 else None


def strong_running(mode, late_count, front3):
    """Exploratory mode-specific rule; no extra vote for nested front1.
    JRA requires repeated performance; NAR retains one successful front run.
    Missing observations never become positive counts.
    """
    if mode == "jra":
        return late_count >= 2 or front3 >= 2
    if mode == "nar":
        return late_count >= 2 or front3 >= 1
    return False


def summarize(h):
    from .past_clock_evidence import facts
    from .condition_evidence import condition_key
    p,ctx = _map(h.get("explorer_facts")), _map(h.get("race_context"))
    current = condition_key(_map(p.get("current_condition")))
    turn = _consistent_turn(ctx.get("turn"),ctx.get("course_turn"),ctx.get("回り"),ctx.get("course"),ctx.get("コース"))
    ranks, pos_known, front1, front3 = [], 0, 0, 0
    late_labels, front_labels, condition_labels = [], [], []
    for run in _runs(h):
        observed = facts(run)
        rank = observed["past_late3f_rank"]
        if rank is not None:
            ranks.append(rank)
            if rank <= 3:
                late_labels.append(run["label"]+str(rank)+"位")
                other = condition_key(run)
                same_surface = bool(current[2] and current[2]==other[2])
                same_venue = bool(current[0] and current[0]==other[0])
                same_dist = bool(current[1] and current[1]==other[1])
                old_turn = _consistent_turn(run.get("past_turn"),run.get("turn"))
                same_turn = bool(turn and turn==old_turn)
                if same_surface:
                    names = (["同場同距離"] if same_venue and same_dist else
                             (["同会場"] if same_venue else [])+(["同距離"] if same_dist else []))
                    if same_turn:
                        names.append("同回り")
                    if names:
                        condition_labels.append(run["label"]+"・"+"/".join(names)+"上がり"+str(rank)+"位")
        a,b = observed["past_initial_position"],observed["past_last_position"]
        finish = _finish(run.get("finish"))
        if a is not None and b is not None and finish is not None:
            pos_known += 1
            if a<=3 and b<=3 and finish<=3:
                front3 += 1
                front1 += int(a==b==1)
                front_labels.append(f"{run['label']} {a}→{b}→{finish}着")
    count = sum(r<=3 for r in ranks)
    late = f"上がり3位内 {count}/{len(ranks)}走確認" if ranks else "上がり順位未取得"
    front = f"先行粘り {front3}/{pos_known}走確認" if pos_known else "先行粘り未確認"
    lead = f"先頭粘り {front1}/{pos_known}走確認（先行粘りの内数）" if pos_known else "先頭粘り未確認"
    delta, upgrade = _number(p.get("weight_delta")), _upgrade(h)
    notes = []
    if delta is not None and delta != 0:
        notes.append(f"斤量{delta:+g}kg")
        if abs(delta)>=2:
            notes.append("大幅斤量変化・研究中")
    if upgrade is not None:
        notes.append(f"同条件の乗替騎手複勝率+{upgrade:g}pt（研究中）")
    age = _age(h)
    if age==2 and delta is not None and delta<0:
        notes.append("2歳・斤量減（効果未確定）")
    if age==3 and h.get("age3_mixed") is True:
        notes.append("3歳・古馬混合（参考）")
    if h.get("mode")=="jra" and p.get("training")=="C":
        notes.append("調教C（単独除外なし）")
    return dict(late_count=count,late_n=len(ranks),late1=ranks.count(1),late2=ranks.count(2),late3=ranks.count(3),
                front1=front1,front3=front3,pos_n=pos_known,late_text=late,front_text=front,lead_text=lead,
                late_labels=late_labels,front_labels=front_labels,condition_labels=condition_labels,
                strong_running=strong_running(h.get("mode"),count,front3),notes=notes)


def display_counts(r):
    """Distinguish unknown from a genuine zero, on both lineup paths."""
    return (f"{r['late_count']}/{r['late_n']}" if r["late_n"] else "未取得",
            f"{r['front3']}/{r['pos_n']}" if r["pos_n"] else "未取得")


def name_lines(h):
    r = summarize(h)
    late, front = display_counts(r)
    lines=[f"末脚 {late}",f"先行粘り {front}"]
    return "・".join(lines), "／".join(["分母は確認できた走数。未確認は凡走扱いしない",r["late_text"],r["front_text"],*r["condition_labels"],*r["front_labels"],*r["notes"]])
