"""NAR display-only projection for fixed point-free research rules.

Uses strictly matched saved newspaper runs plus the ordinary dashboard's
already verified past observations. The separate historical official CSV
research corpus is not available in the app: do not invent its facts.
"""
from collections import Counter
from datetime import date
import re
import unicodedata

from .nar_material_rules import classify_race
from .prediction_table_ui import number
from .candidate_profile import day
from .game_ui_frames import _same_start
from .running_evidence import _runs
from .past_clock_evidence import facts
from .past_corner_slots import parse, observed
from .race_explorer_common import plain

KEY = "nar_material_display_v1"
VERSION = "材料別判定v1（無得点）"
LABELS = {"有力":"strong","相手候補":"partner","材料不足":"weak","資料不足":"unknown"}

def norm(v):
    return "".join(unicodedata.normalize("NFKC",str(v or "")).split())

def integer(v):
    n=number(v)
    return int(n) if n is not None and n.is_integer() else None

def surface(v):
    return {"ダ":"ダ","ダート":"ダ","芝":"芝"}.get(norm(v))

def relation(h,s):
    # Same as the frozen study's saved structured class path; its external
    # official age-restriction fallback is deliberately not approximated.
    a=h.get("class_context") or {}; b=s.get("class_context") or {}
    x=number(a.get("class_level_v2")); y=number(b.get("class_level_v2"))
    g=a.get("comparable_class_group_v2")
    if g and g==b.get("comparable_class_group_v2") and x is not None and y is not None:
        return "同級" if x==y else "前走上級" if y>x else "前走下級"
    return None

def join_run(x,h,shown,target):
    if x.get("source")!="saved_newspaper_past_block" or x.get("label") not in ("前走","2走前","3走前"):
        return None
    matches=[]
    for s in h.get("structured_recent_runs") or []:
        v=s.get("values") or {}; audit=s.get("audit") or {}; d=day(v.get("date"))
        if audit.get("identity_conflicts") or audit.get("field_conflicts") or not d or d>=target:
            continue
        if str(x.get("date")) not in (d.isoformat(),d.strftime("%m/%d")):
            continue
        if any(x.get(k) is None or x.get(k)!=v.get(k) for k in ("venue","distance","finish","head_count","surface")):
            continue
        if not re.fullmatch(r"20\d{10}",str(v.get("race_id") or "")):
            continue
        matches.append((s,v,d))
    if len(matches)!=1:
        return None
    s,v,d=matches[0]
    rid=v["race_id"]; head=integer(v.get("head_count")); finish=integer(v.get("finish")); dist=integer(v.get("distance"))
    if not head or not finish or not 1<=finish<=head or not dist:
        return None
    # Frozen study accepts only an actual prior identity, no inferred slots.
    # Earlier JRA race IDs have a different date encoding; don't decode them.
    m=number(x.get("margin"))
    if m is not None and m<0 and finish!=1:m=None
    pp=parse(x.get("passing_order"),head)
    first=pp[0] if pp else None; four=pp[-1] if pp else None; rank=None
    prior=[r for r in _runs(shown) if r.get("label")==x["label"] and str(r.get("race_id"))==rid
           and day(r.get("date"))==d and _same_start(r,v)]
    if len(prior)==1:
        run=prior[0]; c=facts(run); slots=observed(run)
        if run.get("past_corner_slots_conflict") or (slots is not None and pp is not None and slots!=pp):
            first=four=None
        else:
            if slots:
                if first is None:first=slots[0]
                if four is None:four=slots[-1]
            if c.get("past_corner4") is not None:
                if four is not None and four!=c["past_corner4"]:first=four=None
                elif four is None and c["past_corner4"]<=head:four=c["past_corner4"]
        # The normal official/newspaper overlay validates the ranked time,
        # field and same prior race. Require full matched field here too.
        if c.get("past_late3f_field")==head:rank=c.get("past_late3f_rank")
    return dict(label=x["label"],date=d.isoformat(),venue=v["venue"],distance=dist,surface=surface(v["surface"]),
                finish=finish,head_count=head,margin=m,index=number(x.get("time_index")),first=first,four=four,
                late_rank=rank,class_relation=relation(h,s),prior_race_id=rid)

def unknown(h,reason):
    return dict(no=str(h.get("no")),name=h.get("name"),label="資料不足",good=[],caution=[],unknown=[reason],pace="不明")

def attach(view,debug_info,source_rows,race_id,race_info):
    """Do not modify source views, scores or archives; only called at final UI."""
    if not view or not all(h.get("mode")=="nar" for h in view):return view
    try:
        tgt=day(race_info.get("race_date") or race_info.get("date"))
        condition=(view[0].get("explorer_facts") or {}).get("current_condition") or {}
        venue=condition.get("venue") or race_info.get("racecourse") or race_info.get("venue")
        dist=integer(str(condition.get("distance") or race_info.get("distance") or "").removesuffix("m"))
        # Research same condition means dirt; not valid for Banei.
        if not tgt or not venue or not dist or surface(condition.get("surface") or race_info.get("surface"))!="ダ" or venue=="帯広":
            raise ValueError("開催条件を照合できません")
        packet=(debug_info or {}).get("nar_newspaper_v2_input_enriched_shadow") or {}
        shadow=packet.get("horses") or []
        by={str(integer(s.get("horse_no"))):s for s in shadow}
        src={str(integer(r.get("馬番"))):r for r in source_rows}
        names={str(h["no"]):norm(h["name"]) for h in view}
        if len(names)!=len(view) or len(by)!=len(shadow) or len(src)!=len(source_rows) or set(by)!=set(names) or set(src)!=set(names):
            raise ValueError("保存新聞の全頭照合不足")
        if any(names[n]!=norm(by[n].get("horse_name")) or names[n]!=norm(src[n].get("馬名")) for n in names):
            raise ValueError("保存新聞の馬名照合不一致")
        entrants=[]
        weights={"前走":3,"2走前":2,"3走前":1}
        for h in view:
            no=str(h["no"]); raw=by[no]; t=src[no]
            hist=[r for x in (raw.get("recent_runs") or [])[:3] if (r:=join_run(x,raw,h,tgt))]
            if len({r["label"] for r in hist})!=len(hist) or len({r["date"] for r in hist})!=len(hist):
                hist=[]
            indexes=[(r["index"],weights[r["label"]]) for r in hist if r["index"] is not None]
            idx=sum(v*w for v,w in indexes)/sum(w for _,w in indexes) if indexes else None
            jr=number(t.get("_jockey_course_place_rate")); js=integer(t.get("_jockey_course_starts"))
            if not (js is not None and js>=20 and jr is not None and 0<=jr<=100 and norm(t.get("_jockey_course_condition"))==norm(f"{venue}ダ{dist}m")):
                jr=None
            days=(tgt-max(date.fromisoformat(r["date"]) for r in hist)).days if hist else None
            entrants.append(dict(no=int(no),name=h["name"],runs=hist,weighted_index=idx,days_since=days,
                                  load_change=number(t.get("_load_weight_change")),jockey_rate=jr,
                                  jockey_change=bool(t.get("_current_jockey") and t.get("_previous_jockey") and norm(t["_current_jockey"])!=norm(t["_previous_jockey"]))))
        styles={h["no"]:[r["first"] for r in h["runs"] if r["first"] is not None] for h in entrants}
        known=sum(len(v)>=2 for v in styles.values()); pressure=[n for n,v in styles.items() if len(v)>=2 and sum(z<=3 for z in v)>=2]
        pace="不明" if known<.6*len(entrants) else "先行競合" if len(pressure)>=3 else "前少なめ" if len(pressure)<=1 else "先行2頭候補"
        race_no=integer(str(race_id)[-2:])
        race=dict(race_id=str(race_id),date=tgt.isoformat(),venue=venue,distance=dist,race_no=race_no,ranked=entrants)
        # The study's official birthdate-linked five-start direct matchup
        # archive is not available here; this is an explicit unknown.
        rows=classify_race(race,{"pace":pace,"decisive":{}})["rows"]
        results={str(r["no"]):r for r in rows}
        for r in results.values():
            r["pace"]=pace
            r["unknown"].append("公式過去CSV専用の対戦・クラス補完は未確認")
            if pace=="不明":r["unknown"].append("先行競合の判定資料不足")
        return [dict(h,**{KEY:results[str(h["no"])]}) for h in view]
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError,ZeroDivisionError):
        return [dict(h,**{KEY:unknown(h,"確認済み保存新聞・開催条件の照合不足")}) for h in view]

def badge(h,row):
    item=h.get(KEY)
    if not isinstance(item,dict) or row.get("withdrawn") or h.get("mode")!="nar" or item.get("label") not in LABELS:return ""
    return '<small class="compact-qual-material qual-'+LABELS[item["label"]]+'" title="保存・照合済み材料だけの無得点判定（馬名の詳細で根拠確認、材料不足は能力不足ではありません、AI・印・予測確率は変更なし）">確認分：'+plain(item["label"])+'</small>'

def detail(h,row):
    item=h.get(KEY)
    if not isinstance(item,dict) or row.get("withdrawn") or h.get("mode")!="nar":return ""
    out=['<details class="compact-qual-detail"><summary>材料別判定の根拠（無得点）</summary><p>'+plain(item["label"])+' ｜ 先行状況：'+plain(item.get("pace") or "不明")+'</p>']
    for key,title in (("good","好材料"),("caution","注意材料"),("unknown","未確認")):
        out.append('<strong>'+title+'</strong><ul>'+''.join('<li>'+plain(x)+'</li>' for x in item.get(key,[]))+'</ul>' if item.get(key) else '<p>'+title+'：確認できる項目なし</p>')
    out.append('<p>材料不足＝現在確認できる情報では固定条件を満たす材料が不足。能力が低いという意味ではありません。未取得・未確認は別記。表示時に確認できた材料のみ。別保管の公式過去CSVを用いた研究とは資料範囲が異なる場合があります。印・AI順・指数・確率の変更はありません。</p></details>')
    return ''.join(out)

def guide():
    return "地方の材料別判定：勝・僅差（勝利または0.5秒以内）、同級以上または同場同距離、4角前目・上がり・近3走生指数（前走3・2走前2・3走前1の加重平均）の上位等を固定の無得点条件で判断。有力／相手候補／材料不足／資料不足を表示。材料不足は現在確認できる情報では固定条件を満たす材料が不足するという意味で、馬の能力不足ではありません。欠損は不利・凡走とはみなしません。根拠・未確認項目は馬名詳細。研究用の公式過去CSVにある直接対戦とクラス補完は未確認の場合があります。AI評価順・印・指数・確率には反映しません。"
