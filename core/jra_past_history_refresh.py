"""Independent public JRA history supplement; no prediction or result leakage."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from .jra_body_weight_sports_history import parse_racecard_ids, HOST
from .jra_body_weight_alternates import sources, _norm
from .jra_body_weight_history import _response
from .jra_body_weight import race_facts, VENUES
from .race_matchup_display import observed_time
from .past_finish_margin import finish_margin
from .game_ui_frames import _same_start
from .candidate_profile import day


def profile_runs(html, url, horse_id, name, cutoff):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname != HOST or parts.query
            or parts.path.rstrip("/") != "/keiba/directory/horse/"+horse_id):
        return []
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h2 ruby") or soup.find("h2")
    if not title or _norm(title.get_text(" ",strip=True)) != _norm(name):
        return []
    rows = []
    for table in soup.select("table"):
        heads = [_norm(h.get_text(" ",strip=True)) for h in table.select("thead th")]
        required = ("日付","レース","着順","タイム差")
        if not all(k in heads for k in required):
            continue
        ix = {k:heads.index(k) for k in required}
        for tr in table.select("tbody tr"):
            cells = tr.find_all("td",recursive=False)
            if len(cells)<=max(ix.values()):
                continue
            def text(k):
                return _norm(cells[ix[k]].get_text(" ",strip=True))
            dt = day(text("日付").replace("/","-"))
            finish = text("着順")
            if not dt or dt >= cutoff or not re.fullmatch(r"[1-9]\d*",finish):
                continue
            rc = cells[ix["レース"]]
            link = rc.select_one('a[href*="/keiba/race/index/"]')
            cond = rc.find("p")
            if not link or not cond:
                continue
            href = urlsplit(link.get("href",""))
            m = re.fullmatch(r"/keiba/race/index/(\d{10})/?",href.path)
            if not m or href.hostname not in (None,HOST):
                continue
            rid = "20"+m[1]
            if rid[:4]!=str(dt.year) or rid[4:6] not in VENUES:
                continue
            cond_text = cond.get_text(" ",strip=True)
            match = re.search(r"(\S+)\s+(芝|ダ|障)\s*(\d{3,4})m",cond_text)
            if not match or match[1] != VENUES[rid[4:6]]:
                continue
            time_cell = cells[ix["タイム差"]]
            gap = time_cell.find("p")
            direct = "".join(str(s) for s in time_cell.contents if isinstance(s,str)).strip()
            time = observed_time(direct)
            margin = finish_margin(gap.get_text(strip=True),finish) if gap else None
            if not time and margin is None:
                continue
            label = rc.select_one(".hr-label")
            rows.append(dict(date=dt.isoformat(),race_id=rid,venue=match[1],
                surface=match[2],distance=int(match[3]),finish=int(finish),
                finish_time=time,finish_margin=margin,
                race_name=link.get_text(strip=True),
                class_raw=label.get_text(strip=True) if label else None,
                source="sportsnavi_past_history",finish_time_source_url=url))
        break
    return rows


def fetch_histories(view, rid, info, *, get, timeout=7):
    identity = dict(mode="jra",race_id=rid,horses=[
        dict(horse_no=int(h["no"]),name=h["name"]) for h in view])
    try:
        _, _, race_day, *_ = race_facts(identity,info)
        cutoff = date(int(race_day[:4]),int(race_day[4:6]),int(race_day[6:]))
        url = dict(sources(identity,info))["sportsnavi"]
        card = _response(get,url,timeout=min(timeout,7))
        mapping = parse_racecard_ids(card,url,identity,info)
    except (ValueError,TypeError,KeyError,OSError):
        return {}, ["スポーツナビ：出馬表を照合できません"]
    by_no={str(h["no"]):h for h in view}
    jobs=[]
    for no,(name,hid) in mapping.items():
        facts=by_no[str(no)].get("explorer_facts") or {}
        saved = list(facts.get("runs") or [])
        known_dates = {day(r.get("date")) for r in saved if isinstance(r,dict)}
        saved.extend(r for r in facts.get("saved_class_history") or []
                     if isinstance(r,dict) and day(r.get("date")) not in known_dates)
        missing=[r for r in saved if isinstance(r,dict) and day(r.get("date"))
                 and day(r["date"])<cutoff and (not observed_time(r.get("finish_time"))
                     or finish_margin(r.get("finish_margin"),r.get("finish")) is None
                     or not re.fullmatch(r"20\d{10}",str(r.get("race_id") or "")))]
        if missing:
            jobs.append((str(no),name,hid,missing))
    def task(job):
        no,name,hid,missing=job
        url=f"https://{HOST}/keiba/directory/horse/{hid}"
        try:
            raw=_response(get,url,timeout=min(timeout,7))
            actual=profile_runs(raw,url,hid,name,cutoff)
        except (ValueError,TypeError,KeyError,OSError):
            return no,[]
        out=[]
        for saved in missing:
            matches=[r for r in actual if day(r["date"])==day(saved["date"]) and _same_start(saved,r)]
            if len(matches)==1:
                out.append(matches[0])
        return no,out
    with ThreadPoolExecutor(max_workers=4) as pool:
        result={no:rows for no,rows in pool.map(task,jobs) if rows}
    return result,[f"スポーツナビ：過去走照合 {len(result)}/{len(jobs)}頭"]
