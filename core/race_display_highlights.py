"""Visual-only facts and attention cues; never used as scoring inputs."""
import re
import unicodedata
from collections.abc import Mapping
from .race_explorer_common import plain, value
from .rest_interval_attention import attention
from .decision_evidence import body_range_warning

_JRA = frozenset("札幌 函館 福島 新潟 東京 中山 中京 京都 阪神 小倉".split())
_NAR = frozenset("帯広 門別 盛岡 水沢 浦和 船橋 大井 川崎 金沢 笠松 名古屋 園田 姫路 高知 佐賀".split())


def _norm(v):
    return unicodedata.normalize("NFKC", str(v or "")).strip()


def age_class(v):
    m = re.fullmatch(r"(?:牡|牝|セ|セン)?\s*(\d{1,2})(?:歳)?", _norm(v))
    if not m or not 2 <= int(m[1]) <= 30:
        return ""
    return " horse-age-" + str(min(int(m[1]),10))


def transfer_evidence(source):
    """Explicit source labels only; a change of race venue isn't a transfer."""
    labels = []
    for key in ("transfer_status","transfer_label","転入情報","転入区分","転入状況","所属変更"):
        s = _norm(source.get(key))
        if re.fullmatch(r"(?:中央(?:から|→地方)(?:転入)?|地方(?:から|→中央)(?:転入)?|他地区転入|転入)(?:[ ・:：／/]*(?:初戦|[123]戦目))?", s):
            labels.append(s)
    return labels[0] if len(set(labels)) == 1 else ""


def transfer_display(horse):
    facts = horse.get("explorer_facts") or {}
    explicit = facts.get("transfer_evidence")
    if explicit:
        return explicit
    # Previous-race venue is evidence of participation, not affiliation.
    runs = facts.get("runs") or []
    previous = next((r for r in runs if isinstance(r,Mapping) and r.get("label")=="前走"), {})
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(previous.get("date") or "")):
        return ""
    venue = _norm(previous.get("venue")).removesuffix("競馬場").removeprefix("J")
    mode = horse.get("mode")
    if mode == "nar" and venue in _JRA:
        return "前走中央"
    if mode == "jra" and venue in _NAR:
        return "前走地方"
    return ""


def _num(v):
    return v if type(v) in (int,float) else None


def _top3(v):
    n = _num(v)
    return n is not None and 1 <= n <= 3


def _podium(v):
    return bool(re.fullmatch(r"[123]着", _norm(v)))


def _record_podium(v):
    m = re.search(r"(?<!\d)(\d+)-(\d+)-(\d+)-(\d+)(?!\d)", str(v or ""))
    return bool(m and sum(int(x) for x in m.groups()[:3]))


def highlight(horse,row,key):
    """Return a CSS class suffix and factual title, not a value or grade."""
    if row.get("withdrawn"):
        return "", ""
    if key in ("ability","distance","course") and _num(row.get(key)) is not None and _top3(row.get(key+"_rank")):
        return "focus-positive", "保存順位3位以内"
    if key == "distance" and any(isinstance(x,str) and x.startswith("距離変更") for x in (horse.get("explorer_facts") or {}).get("changes",[]) or []):
        return "focus-info","前走から距離変更（優劣判定なし）"
    if key == "jockey":
        rate,n = _num(row.get("jockey_place_rate")),_num(row.get("jockey_sample_size"))
        if rate is not None and n is not None and n >= 20 and rate >= (35 if horse.get("mode")=="nar" else 30):
            return "focus-positive","保存騎手複勝率・20走以上の参考条件"
        if (horse.get("explorer_facts") or {}).get("jockey_status")=="乗替":
            return "focus-info","騎手乗り替わり（優劣判定なし）"
    if key == "record_venue_distance" and _record_podium(row.get(key)):
        return "focus-positive","保存近3走・同場同距離3着内あり"
    if key in ("run_old","run_middle","run_latest","class_attention"):
        finish = row.get(("run_latest" if key=="class_attention" else key)+"_finish")
        if _podium(finish):
            return "focus-positive","保存着順3着以内"
    if key == "class_attention" and (horse.get("profile") or {}).get("class_shift") in ("昇級","降級","クラス昇級","クラス降級"):
        return "focus-info","保存クラス比較："+str(horse["profile"]["class_shift"])
    if key in ("nar_body_weight","jra_body_weight"):
        warning = body_range_warning(row, key)
        if warning:
            return "focus-risk", warning
        n,lo,hi = (_num(row.get(k)) for k in (key,key+"_min",key+"_max"))
        if n is not None and lo is not None and hi is not None and lo <= n <= hi:
            return "focus-positive","確認済み連対時体重範囲内（好走保証なし）"
    if key == "style":
        warning = next((x for x in (row.get("existing_negative_evidence") or []) if x.startswith("展開：")), None)
        if warning:
            return "focus-risk", warning
    if key == "training" and any(x.startswith("調教") for x in (row.get("existing_negative_evidence") or [])):
        return "focus-caution", "保存済み調教C/Dの確認材料"
    if key == "rest_days":
        note = attention(row.get(key),horse.get("mode"),row.get("training"))
        if note:
            return ("focus-caution" if note[1]=="caution" else "focus-info"),note[2]
    if key == "weight_delta" and _num(row.get(key)) is not None and row[key]>=2:
        return "focus-caution","斤量前走比+2kg以上"
    if key == "training" and horse.get("mode")=="jra" and row.get(key)=="A":
        return "focus-positive","保存調教A"
    return "", ""


def memo_html(horse,row):
    """Retain original memo, separate fact categories without changing records."""
    original = str(row.get("ai_memo") or "特記材料なし")
    groups = {"positive":[],"caution":[],"info":[]}
    def add(kind,s):
        if s and s not in groups[kind]:
            groups[kind].append(s)
    for part in re.split(r"[\n／]+",original):
        part=part.strip()
        if not part or part=="特記材料なし":
            continue
        if re.search(r"注意|下降|近2走\d+着・\d+着",part):
            add("caution",part)
        elif re.search(r"降級|番手想定",part):
            add("info",part)
        else:
            add("positive",part)
    facts=horse.get("explorer_facts") or {}
    for change in facts.get("changes") or []:
        if isinstance(change,str) and change.startswith(("距離変更","馬場変更","乗替","休養明け","長期休養明け")):
            add("info",change)
    shift=(horse.get("profile") or {}).get("class_shift")
    if shift in ("昇級","降級","クラス昇級","クラス降級"):
        add("info",shift)
    add("info",transfer_display(horse))
    if _podium(row.get("run_latest_finish")):
        add("positive","前走"+row["run_latest_finish"])
    for key in ("rest_days","weight_delta"):
        cls, reason = highlight(horse,row,key)
        if cls=="focus-caution":
            note=attention(row.get(key),horse.get("mode"),row.get("training")) if key=="rest_days" else None
            add("caution",note[0] if note else "斤量+2kg以上")
    full = "／".join(s for values in groups.values() for s in values)
    if not full:
        return '<span class="ai-evaluation-memo">特記材料なし</span>'
    labels={"positive":"＋","caution":"注意","info":"確認"}
    # Keep the mobile row compact: one line per category, full facts in title.
    return '<span class="ai-evaluation-memo visual-memo" title="'+plain(full)+'">'+''.join(
        '<small class="memo-'+k+'"><b>'+labels[k]+'</b> '+plain("／".join(v[:2]))+'</small>'
        for k,v in groups.items() if v)+'</span>'
