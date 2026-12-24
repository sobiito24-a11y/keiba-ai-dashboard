"""Display-only lookup of published times in *previous* race result tables."""
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

from .game_ui_frames import normalize_name
from .race_matchup_display import race_columns, observed_time, _NAR_CODES, _day, _history


def coverage(view):
    _, columns, _ = race_columns(view)
    runs = [run for race in columns for run in race["entries"].values()]
    return sum(bool(run["time"]) for run in runs), len(runs)


def result_clock_facts(html, race_id, *, expected_heads=None, response_url=None):
    """Accept only the requested result page; use explicit published fields."""
    from .youth_past_evidence import parse_late3f, positive_integer
    from .past_clock_evidence import going, pace, initial_position, last_position, published_corner_labels, result_corner4
    soup = BeautifulSoup(html or "", "html.parser")
    ids = set()
    for node in soup.select('link[rel="canonical"], meta[property="og:url"]'):
        url = urlparse(node.get("href") or node.get("content") or "")
        if url.hostname in ("race.netkeiba.com", "nar.netkeiba.com") and url.path.endswith("/result.html"):
            ids.update(parse_qs(url.query).get("race_id", []))
        elif url.hostname in ("db.netkeiba.com","dbv1.netkeiba.com"):
            match=re.fullmatch(r"/race/(20\d{10})/?",url.path)
            if match:ids.add(match[1])
    if ids != {race_id}:
        # A JRA result may omit page-head metadata in the mobile response.
        # Only accept a missing (never conflicting) canonical ID when the
        # final HTTPS URL and the explicit complete result-table ID agree.
        u=urlparse(response_url or "")
        if (ids or race_id[4:6] not in {f"{i:02d}" for i in range(1,11)}
            or u.scheme!="https" or u.hostname!="race.netkeiba.com"
            or u.path!="/race/result.html" or parse_qs(u.query).get("race_id")!=[race_id]
            or not soup.select_one("table#All_Result_Table") or not soup.select_one(".RaceData02")):
            return {}
    # Never infer a pace from the finish time, or reuse a forecast.
    race_text=" ".join(node.get_text(" ",strip=True) for node in soup.select(".RaceData01"))
    match=re.search(r"馬場\s*[:：]\s*(稍重|不良|良|稍|重|不)(?![一-龥])",race_text)
    track=going(match[1]) if match else None
    pace_text=" ".join(node.get_text(" ",strip=True) for node in soup.select(".Race_HaronTime, .Race_HaronTime_Title, .RaceData01, .Pace"))
    pace_values={pace(v) for v in re.findall(r"ペース\s*[:：]\s*([SMH])\b",pace_text)}
    actual_pace=next(iter(pace_values)) if len(pace_values)==1 else None
    recorded_corners=published_corner_labels(soup)
    found, duplicates = {}, set()
    # Only a complete field with an explicit published field size may be ranked.
    sizes={int(n) for node in soup.select(".RaceData02")
           for n in re.findall(r"(?<!\d)([1-9]\d?)頭", normalize_name(node.get_text(" ",strip=True)))}
    if expected_heads and 1<expected_heads<=40: sizes.add(expected_heads)
    expected=next(iter(sizes)) if len(sizes)==1 else None
    result_tables=0
    invalid_rows=False
    for table in soup.select("table"):
        indices = None
        for tr in table.select("tr"):
            heads = tr.find_all("th", recursive=False)
            if heads:
                keys = [normalize_name(h.get_text(" ", strip=True)) for h in heads]
                if all(k in keys for k in ("着順","馬名","タイム")):
                    result_tables+=1
                    indices = {k:keys.index(k) for k in ("着順","馬名","タイム")}
                    for label in ("備考","不利","短評"):
                        if label in keys:
                            indices["incident_note"]=keys.index(label)
                            break
                    for label in ("上り","上がり","上り3F","上がり3F","後3F","後３Ｆ"):
                        if label in keys:
                            indices["late3f"]=keys.index(label)
                            break
                    for label in ("前3F","前半3F","前半3Fタイム","前半3ハロン"):
                        if label in keys:
                            indices["early3f"]=keys.index(label)
                            break
                    for label in ("4角","第4コーナー","4コーナー"):
                        if label in keys:
                            indices["corner4"]=keys.index(label)
                            break
                    for label in ("コーナー通過順","通過順","通過"):
                        if label in keys:
                            indices["passing"]=keys.index(label)
                            break
                continue
            cells = tr.find_all("td", recursive=False)
            if not indices or len(cells) <= max(indices.values()):
                continue
            name_cell = cells[indices["馬名"]]
            link = name_cell.select_one('a[href*="/horse/"]')
            if not link:
                invalid_rows=True
                continue
            name = normalize_name(link.get_text(" ",strip=True))
            finish = normalize_name(cells[indices["着順"]].get_text(" ",strip=True))
            time = observed_time(cells[indices["タイム"]].get_text(" ",strip=True))
            if not name or not re.fullmatch(r"[1-9][0-9]*", finish) or not time:
                invalid_rows=True
                continue
            if name in found:
                duplicates.add(name)
            late = parse_late3f(cells[indices["late3f"]].get_text(" ",strip=True)) if "late3f" in indices else None
            c=positive_integer(cells[indices["corner4"]].get_text(" ",strip=True)) if "corner4" in indices else None
            initial,last=None,None
            if "passing" in indices:
                initial=initial_position(cells[indices["passing"]].get_text(" ",strip=True),expected)
                last=last_position(cells[indices["passing"]].get_text(" ",strip=True),expected)
            if c is None and "passing" in indices:
                raw=cells[indices["passing"]].get_text(" ",strip=True)
                c=result_corner4(raw,recorded_corners,expected)
            row=dict(finish=int(finish),finish_time=time,past_late3f_seconds=late)
            if "incident_note" in indices:
                from .past_finish_margin import short_note
                remark=short_note(cells[indices["incident_note"]].get_text(" ",strip=True))
                if remark and not any(x in remark for x in ("プレミアム","ログイン","登録","続きを見る")):
                    row["past_short_note"]=remark
            if initial is not None:row["past_initial_position"]=initial
            if last is not None:row["past_last_position"]=last
            if "early3f" in indices and race_id[4:6] in {f"{i:02d}" for i in range(1,11)}:
                early=parse_late3f(cells[indices["early3f"]].get_text(" ",strip=True).removeprefix("前"))
                if early is not None:row["past_early3f_seconds"]=early
            if c is not None and c<=40:row["past_corner4"]=c
            if track is not None:row["past_going"]=track
            if actual_pace is not None:row["past_pace"]=actual_pace
            found[name]=row
    if (result_tables==1 and not invalid_rows and not duplicates and expected and 1<expected<=40
            and len(found)==expected and all(r["past_late3f_seconds"] is not None for r in found.values())
            and min(r["finish"] for r in found.values())==1
            and all(r["finish"]==1+sum(q["finish"]<r["finish"] for q in found.values()) for r in found.values())):
        if all(r.get("past_early3f_seconds") is not None for r in found.values()):
            for row in found.values():
                row["past_early3f_rank"]=1+sum(q["past_early3f_seconds"]<row["past_early3f_seconds"] for q in found.values())
                row["past_early3f_field"]=expected
        for row in found.values():
            row["past_late3f_rank"]=1+sum(q["past_late3f_seconds"]<row["past_late3f_seconds"] for q in found.values())
            row["past_late3f_field"]=expected
    return {k:v for k,v in found.items() if k not in duplicates}


def result_times(html, race_id):
    """Compatibility view for callers needing only elapsed time."""
    return {n:(r["finish"],r["finish_time"]) for n,r in result_clock_facts(html,race_id).items()}


def complete_running_observation(row, known=(), *, require_corner4=True):
    # A known last recorded position is not necessarily the physical 4角.
    available=set(known) | {k for k,v in row.items() if v is not None}
    required={"past_late3f_rank","past_initial_position","past_last_position"}
    if require_corner4:required.add("past_corner4")
    return required.issubset(available)


def fetch_missing_times(view, current_rid, target_date, *, headers=None, timeout=12, audit=None):
    """One public result lookup per shared past race with a missing time."""
    cutoff = _day(target_date)
    horses, shared, _ = race_columns(view)
    # Keep shared matchups and include every individual recent start (up to three).
    grouped={r["id"]:dict(r,entries=dict(r["entries"])) for r in shared}
    for h in horses:
        history,_=_history(h)
        for rid,run in sorted(history.items(),key=lambda x:x[1]["date"],reverse=True)[:3]:
            g=grouped.setdefault(rid,dict(id=rid,date=run["date"],entries={}))
            if g["date"]==run["date"]:
                g["entries"][str(h["no"])]=run
    columns=list(grouped.values())
    names = {str(h["no"]):normalize_name(h.get("name")) for h in horses}
    from .past_clock_evidence import facts
    known_fields={}
    known_heads={}
    known_turns={}
    from .running_evidence import _consistent_turn
    from .youth_past_evidence import parse_head_count
    required=("finish_time","past_late3f_seconds","past_late3f_rank","past_pace","past_going","past_last_position","past_initial_position")
    for h in view:
        for run in list((h.get("explorer_facts") or {}).get("runs") or [])+list((h.get("explorer_facts") or {}).get("saved_class_history") or []):
            if isinstance(run,dict):
                k=(str(h.get("no")),str(run.get("race_id")))
                known_fields.setdefault(k,set()).update(k for k,v in facts(run).items() if v is not None)
                turn=_consistent_turn(run.get("past_turn"),run.get("turn"))
                if turn:known_turns.setdefault(k,set()).add(turn)
                count=parse_head_count(run.get("past_head_count"),run.get("finish"))
                if count:known_heads.setdefault(k[1],set()).add(count)
    def needs_corner4(no,rid):
        # A verified straight course has no physical fourth corner.
        return known_turns.get((str(no),rid))!={"直"}
    def incomplete(no,rid):
        fields=set(required)
        if needs_corner4(no,rid):fields.add("past_corner4")
        return not fields.issubset(known_fields.get((str(no),rid),set()))
    jobs = []
    for race in columns:
        rid = race["id"]
        day = _day(race["date"])
        if not cutoff or not day or day >= cutoff or rid == current_rid:
            continue
        code = rid[4:6]
        if code in _NAR_CODES.values():
            host = "nar.netkeiba.com"
        elif code in {f"{i:02d}" for i in range(1,11)}:
            host = "race.netkeiba.com"
        else:
            continue
        missing = {no:r for no,r in race["entries"].items() if (not r["time"] or incomplete(no,rid)) and names.get(no)}
        if missing:
            jobs.append((rid,host,missing))
    def get(job):
        rid,host,missing = job
        heads=known_heads.get(rid,set())
        expected=next(iter(heads)) if len(heads)==1 else None
        out={}
        diagnostics=[]
        from .historical_result_alternates import alternate_url,parse_result
        coordinate=next(iter(missing.values()))
        alt=alternate_url(rid,coordinate)
        primary=(f"https://{host}/race/result.html?race_id={rid}",f"https://db.netkeiba.com/race/{rid}/")
        # Sportsnavi has a different, explicit sectional column layout. For
        # JRA historical races try it first, regardless of the current mode.
        sports=bool(alt and host=="race.netkeiba.com")
        # NAR official results are the primary dated source as well.
        urls=((alt,)+primary if alt else primary)
        for url in urls:
            provider=urlparse(url).hostname
            status=dict(provider=provider,race_id=rid,rows=0,sectional_rows=0,matched=0,matched_sectional=0,matched_rank=0,matched_positions=0,matched_corner4=0)
            diagnostics.append(status)
            try:
                request_headers=headers
                if sports and url==alt:
                    # Request the ordinary desktop result table, not a mobile
                    # variant selected by the app's netkeiba iPhone headers.
                    request_headers=dict(headers or {})
                    request_headers.update({"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                                            "Accept":"text/html,application/xhtml+xml","Accept-Language":"ja"})
                response=requests.get(url,headers=request_headers,timeout=min(timeout,6))
                response.raise_for_status()
                raw=getattr(response,"content",None)
                if sports and url==alt and isinstance(raw,bytes):
                    try:raw=raw.decode("utf-8-sig")
                    except UnicodeDecodeError:pass
                times=(parse_result(raw or response.text,getattr(response,"url",""),rid,coordinate,expected)
                       if url==alt else result_clock_facts(raw or response.text,rid,expected_heads=expected,response_url=getattr(response,"url",None)))
            except requests.RequestException as exc:
                status["error"]=type(exc).__name__
                continue
            status["rows"]=len(times)
            status["sectional_rows"]=sum(r.get("past_late3f_seconds") is not None for r in times.values())
            for no,run in missing.items():
                published=times.get(names[no])
                if not published or published["finish"]!=run["finish"]:continue
                status["matched"]+=1
                status["matched_sectional"]+=published.get("past_late3f_seconds") is not None
                status["matched_rank"]+=published.get("past_late3f_rank") is not None
                status["matched_positions"]+=all(published.get(k) is not None for k in ("past_initial_position","past_last_position"))
                status["matched_corner4"]+=published.get("past_corner4") is not None
                previous=out.get(no)
                if previous and any(previous.get(k) is not None and published.get(k) is not None and previous[k]!=published[k]
                                    for k in ("finish_time","past_late3f_seconds","past_late3f_rank")):
                    continue
                row=dict(date=run["date"],race_id=rid,venue=run["venue"],distance=run["distance"],
                         surface=run.get("surface"),finish=run["finish"],finish_time_source_url=url,source="verified_past_result")
                row.update({k:v for k,v in published.items() if k!="finish" and v is not None})
                if previous:row={**row,**previous,**{k:v for k,v in row.items() if previous.get(k) is None}}
                out[no]=row
            if all(no in out and complete_running_observation(out[no],known_fields.get((str(no),rid),set()),require_corner4=needs_corner4(no,rid)) for no in missing):break
        return list(out.items()),diagnostics
    histories = {}
    # Bound the number of concurrent public requests; no background worker.
    if jobs:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch,diagnostics in pool.map(get,jobs):
                if audit is not None:audit.extend(diagnostics)
                for no,run in batch:
                    histories.setdefault(no,[]).append(run)
    return histories, len(jobs)
