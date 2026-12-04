"""Read-only, pre-race direct matchup display. No scoring inputs or ranking changes."""
from collections.abc import Mapping
from datetime import date
import re
import unicodedata

from .race_explorer_common import plain, number_badge
from .race_explorer_columns import _past_class

# Official NAR venue + calendar day + race number map to the NAR provider ID.
# These are explicit official race coordinates, never inferred from finish.
_NAR_CODES = {"門別":"30","盛岡":"35","水沢":"36","浦和":"42","船橋":"43",
              "大井":"44","川崎":"45","金沢":"46","笠松":"47","名古屋":"48",
              "園田":"50","姫路":"51","高知":"54","佐賀":"55"}


def _day(v):
    try:
        return date.fromisoformat(str(v or "").replace("/", "-")[:10])
    except ValueError:
        return None


def _venue(v):
    return unicodedata.normalize("NFKC", str(v or "")).strip().removesuffix("競馬場")


def official_race_id(day, venue, race_no):
    when = _day(day)
    code = _NAR_CODES.get(_venue(venue))
    if when and code and re.fullmatch(r"[0-9]{1,2}", str(race_no or "")) and 1 <= int(race_no) <= 12:
        return f"{when.year:04d}{code}{when.month:02d}{when.day:02d}{int(race_no):02d}"
    return None


def _finish(v):
    m = re.fullmatch(r"([1-9][0-9]*)(?:\.0)?(?:着)?", unicodedata.normalize("NFKC", str(v or "")).strip())
    return int(m[1]) if m else None


def _distance(v):
    m = re.fullmatch(r"([0-9]{3,4})(?:\.0)?m?", unicodedata.normalize("NFKC", str(v or "")).strip())
    return int(m[1]) if m else None


def observed_time(v):
    raw = unicodedata.normalize("NFKC", str(v or "")).strip()
    return raw if re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]\.[0-9]{1,2}", raw) else None


def _map(v):
    return v if isinstance(v, Mapping) else {}


def _items(v):
    return v if isinstance(v, (tuple,list)) else []


def _history(horse):
    context = _map(horse.get("race_context"))
    cutoff = _day(context.get("race_date") or context.get("date") or context.get("開催日"))
    facts = _map(horse.get("explorer_facts"))
    # Supplemental official display history is preferred; the original
    # three slots can supply a missing explicit ID for the same date.
    seqs = (_items(facts.get("saved_class_history")), _items(facts.get("runs")))
    by_date = {}
    conflicts = set()
    for seq in seqs:
        for run in seq:
            if not isinstance(run, Mapping):
                continue
            when = _day(run.get("date"))
            if not cutoff or not when or when >= cutoff:
                continue
            if str(run.get("finish")) in ("取消","除外"):
                continue
            rid = str(run.get("race_id") or "")
            rid = rid if re.fullmatch(r"20[0-9]{10}",rid) else None
            venue = _venue(run.get("venue"))
            dist = _distance(run.get("distance"))
            finish = _finish(run.get("finish"))
            if rid and rid[:4] != str(when.year):
                rid = None
            if rid and rid[4:6] in _NAR_CODES.values() and official_race_id(when,venue,rid[-2:]) != rid:
                rid = None
            item = dict(id=rid,date=when.isoformat(),venue=venue,distance=dist,finish=finish,
                        label=_past_class(run,horse.get("mode")),name=run.get("race_name"),
                        time=observed_time(run.get("finish_time")),surface=run.get("surface"))
            old = by_date.get(when)
            if old:
                if any(old[k] and item[k] and old[k] != item[k] for k in ("id","venue","distance","finish")):
                    conflicts.add(when)
                    continue
                item = {k:old.get(k) or item.get(k) for k in item}
            by_date[when] = item
    recent = [by_date[d] for d in sorted(by_date,reverse=True)[:5] if d not in conflicts]
    verified = [r for r in recent if r["id"] and r["venue"] not in ("","未取得","不明","-") and r["finish"] and r["distance"]]
    # A duplicated ID is ambiguous even when the dates differ.
    ids = [r["id"] for r in verified]
    out = {r["id"]:r for r in verified if ids.count(r["id"]) == 1}
    return out, len(out) == 5 and not conflicts


def matchups(view):
    horses = sorted((h for h in view if re.fullmatch(r"[1-9][0-9]*",str(h.get("no","")))),
                    key=lambda h:int(h["no"]))
    history = {str(h["no"]):_history(h) for h in horses}
    pairs = {}
    for a in horses:
        na = str(a["no"])
        ar, ac = history[na]
        for b in horses:
            nb = str(b["no"])
            if na == nb:
                continue
            br, bc = history[nb]
            runs = []
            for rid in ar.keys() & br.keys():
                x,y = ar[rid],br[rid]
                if any(x[k]!=y[k] for k in ("date","venue","distance")):
                    continue
                runs.append(dict(date=x["date"],venue=x["venue"],distance=x["distance"],
                                 label=x["label"] or y["label"],name=x["name"] or y["name"],
                                 a=x["finish"],b=y["finish"]))
            runs.sort(key=lambda r:r["date"],reverse=True)
            w = sum(r["a"] < r["b"] for r in runs)
            l = sum(r["a"] > r["b"] for r in runs)
            pairs[na,nb] = dict(w=w,l=l,d=len(runs)-w-l,runs=runs,partial=not(ac and bc))
    return horses,pairs,history


def race_columns(view):
    """Unique historical races shared by at least two current entrants."""
    horses = sorted((h for h in view if re.fullmatch(r"[1-9][0-9]*", str(h.get("no","")))),
                    key=lambda h:int(h["no"]))
    history = {str(h["no"]):_history(h) for h in horses}
    groups = {}
    for no, (runs, complete) in history.items():
        for rid, run in runs.items():
            groups.setdefault(rid, {})[no] = run
    columns = []
    for rid, entries in groups.items():
        if len(entries) < 2:
            continue
        values = list(entries.values())
        first = values[0]
        if any(any(r[k] != first[k] for k in ("date","venue","distance")) for r in values):
            continue
        label = next((r["label"] for r in values if r["label"]), None)
        title = next((r["name"] for r in values if r["name"] and r["name"] not in ("未取得","不明","—","-")), None)
        surfaces = {r["surface"] for r in values if r["surface"] in ("芝","ダ","障","ダート")}
        surface = next(iter(surfaces)) if len(surfaces)==1 else ""
        columns.append(dict(id=rid,date=first["date"],venue=first["venue"],distance=first["distance"],
                            label=label,title=title,surface=surface,entries=entries))
    columns.sort(key=lambda c:(c["date"],c["id"]),reverse=True)
    return horses,columns,history


def matrix_html(view):
    horses,columns,history = race_columns(view)
    p = plain
    out = ['<section id="matchup-panel" class="matchup-panel" aria-label="対戦表" hidden>',
           '<p class="matchup-note">今回の出走馬が同じ過去レースで対戦した記録（近5走・新しい順）。自分の✓は全頭比較と共通です。加点なし。</p>',
           '<div class="matchup-scroll" tabindex="0" aria-label="対戦表・横スクロール"><table class="matchup-table" style="--matchup-width:'+str(146+len(columns)*104)+'px"><colgroup><col class="matchup-horse-col">'+('<col class="matchup-race-col">'*len(columns))+'</colgroup><thead><tr><th scope="col" class="matchup-identity">✓・馬番・馬名</th>']
    for race in columns:
        condition = f'{race["venue"]} {race["surface"]} {race["distance"]}m'.replace("  "," ")
        title = race["title"] or race["label"] or (str(int(race["id"][-2:]))+"R")
        out.append('<th scope="col" class="matchup-race-head" data-matchup-race="'+p(race["id"])+'"><span>'+p(race["date"].replace("-","/"))+'</span><small>'+p(condition)+'</small><strong>'+p(title)+'</strong></th>')
    out.append('</tr></thead><tbody>')
    for horse in horses:
        no = str(horse["no"])
        out.append('<tr><th scope="row" class="matchup-identity"><label class="matchup-check-target">'
                   '<input type="checkbox" class="user-horse-check matchup-horse-check" data-matchup-check="'+p(no)+'"'
                   ' aria-label="自分のチェック '+p(no)+' '+p(horse.get("name"))+'">'+number_badge(horse)
                   +'<span class="matchup-name">'+p(horse.get("name"))+'</span></label></th>')
        for race in columns:
            run = race["entries"].get(no)
            if not run:
                out.append('<td class="matchup-blank"></td>')
                continue
            finish = run["finish"]
            kind = "first" if finish==1 else "second" if finish==2 else "third" if finish==3 else "other"
            time = '<span class="matchup-time">'+p(run["time"])+'</span>' if run["time"] else '<span class="matchup-time matchup-time-missing">—</span>'
            out.append('<td class="matchup-result"><span class="matchup-finish matchup-'+kind+'">'+str(finish)+'</span>'+time+'</td>')
        out.append('</tr>')
    out.append('</tbody></table></div>')
    if not columns:
        out.append('<p class="matchup-note">照合できた共通の過去レースはありません。</p>')
    entries = [r for race in columns for r in race["entries"].values()]
    times = sum(bool(r["time"]) for r in entries)
    out.append('<p class="matchup-note">数字＝着順、右＝走破タイム（— 未取得）。空欄＝そのレースでの出走記録未確認。確認済み対戦レース '+str(len(columns))+'件。走破タイム '+str(times)+'/'+str(len(entries))+'件。未取得は一括更新で補完。</p></section>')
    return ''.join(out)
