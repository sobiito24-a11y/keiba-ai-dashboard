"""Display-only lookup of published times in *previous* race result tables."""
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

from .game_ui_frames import normalize_name
from .race_matchup_display import race_columns, observed_time, _NAR_CODES, _day


def coverage(view):
    _, columns, _ = race_columns(view)
    runs = [run for race in columns for run in race["entries"].values()]
    return sum(bool(run["time"]) for run in runs), len(runs)


def result_clock_facts(html, race_id):
    from .youth_past_evidence import parse_late3f
    """Accept only the requested result page; read its named time column."""
    soup = BeautifulSoup(html or "", "html.parser")
    ids = set()
    for node in soup.select('link[rel="canonical"], meta[property="og:url"]'):
        url = urlparse(node.get("href") or node.get("content") or "")
        if url.hostname not in ("race.netkeiba.com", "nar.netkeiba.com") or not url.path.endswith("/result.html"):
            continue
        ids.update(parse_qs(url.query).get("race_id", []))
    if ids != {race_id}:
        return {}
    found, duplicates = {}, set()
    for table in soup.select("table"):
        indices = None
        for tr in table.select("tr"):
            heads = tr.find_all("th", recursive=False)
            if heads:
                keys = [normalize_name(h.get_text(" ", strip=True)) for h in heads]
                if all(k in keys for k in ("着順","馬名","タイム")):
                    indices = {k:keys.index(k) for k in ("着順","馬名","タイム")}
                    for label in ("上り","上がり","上り3F","上がり3F","後3F","後３Ｆ"):
                        if label in keys:
                            indices["late3f"]=keys.index(label)
                            break
                continue
            cells = tr.find_all("td", recursive=False)
            if not indices or len(cells) <= max(indices.values()):
                continue
            name_cell = cells[indices["馬名"]]
            link = name_cell.select_one('a[href*="/horse/"]')
            if not link:
                continue
            name = normalize_name(link.get_text(" ",strip=True))
            finish = normalize_name(cells[indices["着順"]].get_text(" ",strip=True))
            time = observed_time(cells[indices["タイム"]].get_text(" ",strip=True))
            if not name or not re.fullmatch(r"[1-9][0-9]*", finish) or not time:
                continue
            if name in found:
                duplicates.add(name)
            late = parse_late3f(cells[indices["late3f"]].get_text(" ",strip=True)) if "late3f" in indices else None
            found[name] = dict(finish=int(finish),finish_time=time,past_late3f_seconds=late)
    return {k:v for k,v in found.items() if k not in duplicates}


def result_times(html, race_id):
    """Compatibility view for callers needing only elapsed time."""
    return {n:(r["finish"],r["finish_time"]) for n,r in result_clock_facts(html,race_id).items()}


def fetch_missing_times(view, current_rid, target_date, *, headers=None, timeout=12):
    """One public result lookup per shared past race with a missing time."""
    cutoff = _day(target_date)
    horses, columns, _ = race_columns(view)
    names = {str(h["no"]):normalize_name(h.get("name")) for h in horses}
    from .past_clock_evidence import facts
    late_known=set()
    for h in view:
        for run in list((h.get("explorer_facts") or {}).get("runs") or [])+list((h.get("explorer_facts") or {}).get("saved_class_history") or []):
            if isinstance(run,dict) and facts(run)["past_late3f_seconds"] is not None:
                late_known.add((str(h.get("no")),str(run.get("race_id"))))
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
        missing = {no:r for no,r in race["entries"].items() if (not r["time"] or (no,rid) not in late_known) and names.get(no)}
        if missing:
            jobs.append((rid,host,missing))
    def get(job):
        rid,host,missing = job
        url = f"https://{host}/race/result.html?race_id={rid}"
        try:
            response = requests.get(url,headers=headers,timeout=min(timeout,10))
            response.raise_for_status()
            raw = getattr(response,"content",None)
            if raw:
                html = raw
            else:
                html = response.text
            times = result_clock_facts(html,rid)
        except requests.RequestException:
            return []
        out = []
        for no,run in missing.items():
            published = times.get(names[no])
            if not published or published["finish"] != run["finish"]:
                continue
            out.append((no,dict(date=run["date"],race_id=rid,venue=run["venue"],
                distance=run["distance"],finish=run["finish"],finish_time=published["finish_time"],past_late3f_seconds=published["past_late3f_seconds"],
                finish_time_source_url=url,source="verified_past_result")))
        return out
    histories = {}
    # Bound the number of concurrent public requests; no background worker.
    if jobs:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch in pool.map(get,jobs):
                for no,run in batch:
                    histories.setdefault(no,[]).append(run)
    return histories, len(jobs)
