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
            from .past_clock_evidence import facts as clock_facts
            from .past_finish_margin import finish_margin
            observed = clock_facts(run)
            item = dict(id=rid,date=when.isoformat(),venue=venue,distance=dist,finish=finish,
                        label=_past_class(run,horse.get("mode")),name=run.get("race_name"),
                        time=observed_time(run.get("finish_time")),surface=run.get("surface"),
                        going=observed["past_going"],late=observed["past_late3f_seconds"],
                        late_rank=observed["past_late3f_rank"],late_field=observed["past_late3f_field"],
                        margin=finish_margin(run.get("finish_margin"),run.get("finish")))
            old = by_date.get(when)
            if old:
                if any(old[k] and item[k] and old[k] != item[k] for k in ("id","venue","distance","finish")):
                    conflicts.add(when)
                    continue
                new = item
                item = {k:old.get(k) if old.get(k) not in (None,"") else item.get(k) for k in item}
                if old.get("late") is not None and new.get("late") != old["late"] and old.get("late_rank") is None:
                    item["late_rank"] = item["late_field"] = None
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


def _surface(value):
    return {"ダート":"ダ","ダ":"ダ","芝":"芝","障":"障"}.get(value)


def same_condition_rows(view, history):
    """Most recent verified same track/surface/distance start for every horse."""
    rows=[]
    for h in view:
        no=str(h.get("no"))
        condition=_map(_map(h.get("explorer_facts")).get("current_condition"))
        venue=_venue(condition.get("venue"))
        dist=_distance(condition.get("distance"))
        surface=_surface(condition.get("surface"))
        runs,_=history.get(no,({},False))
        eligible=[r for r in runs.values() if venue and dist and surface and
                  (r["venue"],r["distance"],_surface(r["surface"]))==(venue,dist,surface)]
        run=max(eligible,key=lambda r:r["date"]) if eligible else None
        rows.append((h,run))
    from .past_clock_evidence import seconds
    return sorted(rows,key=lambda pair:(
        seconds(pair[1]["time"]) if pair[1] and pair[1]["time"] else float("inf"),
        int(pair[0]["no"])))


def _winner_gap(run):
    # Source finish_margin is signed: for a winner, it measures the runner-up.
    return "0.0" if run["finish"]==1 else run.get("margin")


def _late_text(run):
    late=run.get("late")
    rank=run.get("late_rank")
    field=run.get("late_field")
    return (str(late) if late is not None else "—")+(
        " ("+str(rank)+"/"+str(field)+")" if rank is not None and field is not None else "")


def same_condition_html(horses,history):
    p=plain
    out=['<h3>同場同距離・実測比較</h3><p class="matchup-note">同じ会場・馬場種別・距離の近5走から直近の1走（タイム順）。馬場状態・クラス未補正。勝馬差は1着0.0秒、上がりは秒数（順位/頭数）。—は未取得、未確認は未経験とは限りません。</p>',
         '<div class="matchup-scroll" tabindex="0" aria-label="同条件実測比較"><table class="same-condition-table"><colgroup><col class="sc-horse"><col class="sc-date"><col class="sc-class"><col class="sc-going"><col class="sc-finish"><col class="sc-time"><col class="sc-gap"><col class="sc-late"></colgroup><thead><tr>',
         '<th>馬番・馬名</th><th>日付</th><th>クラス</th><th>馬場状態</th><th>着順</th><th>走破</th><th>勝馬差</th><th>上がり</th></tr></thead><tbody>']
    for horse,run in same_condition_rows(horses,history):
        out.append('<tr><th scope="row">'+p(horse["no"])+' '+p(horse.get("name"))+'</th>')
        if run:
            values=(run["date"],run["label"],run["going"],str(run["finish"])+"着",run["time"],_winner_gap(run),_late_text(run))
            out.extend('<td>'+p(v if v is not None else "—")+'</td>' for v in values)
        else:
            out.append('<td colspan="7">該当走未確認</td>')
        out.append('</tr>')
    out.append('</tbody></table></div>')
    return ''.join(out)


def matrix_html(view, *, cells=None, marks=None):
    horses,columns,history = race_columns(view)
    p = plain
    from .race_compact_ui import odds, frame_badge, jockey_identity, auto_mark_html
    common_odds = cells is not None
    mark_col='<col class="matchup-mark-col">' if marks is not None else ''
    check_marks=bool(view and all(h.get('mode')=='jra' for h in view))
    nar_check=bool(view and all(h.get('mode')=='nar' for h in view))
    mark_head=('<th>注目</th>' if check_marks or nar_check else '<th>印</th>') if marks is not None else ''
    identity_cols=('<col class="matchup-frame-col"><col class="matchup-number-col">'+mark_col+'<col class="matchup-compact-name-col"><col class="matchup-jockey-col"><col class="matchup-odds-col">'
                   if common_odds else '<col class="matchup-horse-col">')
    identity_head=('<th>枠</th><th>馬番</th>'+mark_head+'<th>馬名</th><th>騎手</th><th class="matchup-odds">単複オッズ</th>'
                   if common_odds else '<th scope="col" class="matchup-identity">✓・馬番・馬名</th>')
    base_width=43+49+(43 if marks is not None else 0)+210+122+108 if common_odds else 146
    mobile_base=32+40+(35 if marks is not None else 0)+160+100+90 if common_odds else 146
    race_width=122 if common_odds else 104
    mobile_race_width=112 if common_odds else 104
    out = ['<section id="matchup-panel" class="matchup-panel" aria-label="対戦表" hidden>',
           '<p class="matchup-note">今回の出走馬が同じ過去レースで対戦した記録（近5走・新しい順）。自分の✓は全頭比較と共通です。加点なし。横にスワイプで過去レースを比較。</p>',
           '<div class="matchup-scroll" tabindex="0" aria-label="対戦表・横スクロール"><table class="matchup-table'+(' matchup-compact-columns' if common_odds else '')+'" style="--matchup-width:'+str(base_width+len(columns)*race_width)+'px;--matchup-mobile-width:'+str(mobile_base+len(columns)*mobile_race_width)+'px" data-matchup-base-width="'+str(base_width)+'" data-matchup-mobile-base="'+str(mobile_base)+'" data-matchup-race-width="'+str(race_width)+'" data-matchup-mobile-race-width="'+str(mobile_race_width)+'"><colgroup>'+identity_cols+''.join('<col class="matchup-race-col" data-matchup-col="'+p(r['id'])+'">' for r in columns)+'</colgroup><thead><tr>'+identity_head]
    for race in columns:
        condition = f'{race["venue"]} {race["surface"]} {race["distance"]}m'.replace("  "," ")
        title = race["title"] or race["label"] or (str(int(race["id"][-2:]))+"R")
        out.append('<th scope="col" class="matchup-race-head" data-matchup-race="'+p(race["id"])+'"><span>'+p(race["date"].replace("-","/"))+'</span><small>'+p(condition)+'</small><strong>'+p(title)+'</strong></th>')
    out.append('</tr></thead><tbody>')
    for horse in horses:
        no = str(horse["no"])
        row=cells.get(no,{}) if common_odds else {}
        check=('<label class="matchup-check-target"><input type="checkbox" class="user-horse-check matchup-horse-check" data-matchup-check="'+p(no)+'"'
               ' aria-label="自分のチェック '+p(no)+' '+p(horse.get("name"))+'">')
        if common_odds:
            out.append('<tr data-matchup-horse="'+p(no)+'"><td>'+frame_badge(horse,row)+'</td><td><b>'+p(no)+'</b></td>'
                       +('<td class="matchup-mark-cell">'+auto_mark_html(no,marks,check=check_marks,nar_check=nar_check)+'</td>' if marks is not None else '')+
                       '<th scope="row" class="matchup-compact-name">'+check+'<span class="matchup-name">'+p(horse.get("name"))+'</span></label></th>'
                       '<td>'+jockey_identity(horse,row)+'</td><td class="matchup-odds">'+odds(row)+'</td>')
        else:
            out.append('<tr data-matchup-horse="'+p(no)+'"><th scope="row" class="matchup-identity">'+check+number_badge(horse)
                       +'<span class="matchup-name">'+p(horse.get("name"))+'</span></label></th>')
        for race in columns:
            run = race["entries"].get(no)
            if not run:
                out.append('<td class="matchup-blank" data-matchup-col="'+p(race['id'])+'"></td>')
                continue
            finish = run["finish"]
            kind = "first" if finish==1 else "second" if finish==2 else "third" if finish==3 else "other"
            time = '<span class="matchup-time">'+p(run["time"])+'</span>' if run["time"] else '<span class="matchup-time matchup-time-missing">—</span>'
            details = '<small style="display:block" title="馬場状態・勝馬差・上がり（順位/頭数）">'+p(run.get('going') or '—')+' / '+p(_winner_gap(run) or '—')+'秒<br>'+p(_late_text(run))+'</small>'
            out.append('<td class="matchup-result" data-matchup-col="'+p(race['id'])+'"><span class="matchup-finish matchup-'+kind+'">'+str(finish)+'</span>'+time+details+'</td>')
        out.append('</tr>')
    out.append('</tbody></table></div>')
    if common_odds and columns:
        out.append('<p id="matchup-no-visible-race" class="matchup-note" hidden>表示中の馬に照合済みの過去対戦記録はありません。</p>')
    if not columns:
        out.append('<p class="matchup-note">照合できた共通の過去レースはありません。</p>')
    entries = [r for race in columns for r in race["entries"].values()]
    times = sum(bool(r["time"]) for r in entries)
    out.append('<p class="matchup-note">数字＝着順、右＝走破タイム（— 未取得）。空欄＝そのレースでの出走記録未確認。確認済み対戦レース '+str(len(columns))+'件。走破タイム '+str(times)+'/'+str(len(entries))+'件。未取得は一括更新で補完。下段は馬場状態・勝馬差・上がり（順位/頭数）。</p>')
    out.append(same_condition_html(horses,history))
    out.append('</section>')
    return ''.join(out)
