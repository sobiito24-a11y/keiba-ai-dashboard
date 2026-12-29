"""Read explicit current-entry frame numbers without changing predictions."""
import re
import unicodedata
from urllib.parse import urlparse, parse_qs
from bs4 import BeautifulSoup


def normalize_name(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or "")))


def newspaper_frames(html, expected_race_id, expected_horses):
    """Return verified display metadata and audit messages; no guessed frames.

    expected_horses maps horse numbers to names from the current prediction.
    Only the current entry list is read, never historical race tables.
    """
    soup = BeautifulSoup(html, "html.parser")
    ids = set()
    for tag in soup.select('link[rel="canonical"], meta[property="og:url"]'):
        url = urlparse(tag.get("href") or tag.get("content") or "")
        if url.hostname in {"race.netkeiba.com", "nar.netkeiba.com"}:
            ids.update(parse_qs(url.query).get("race_id", []))
    if ids != {str(expected_race_id)}:
        return {}, ["新聞のレースIDが未取得、競合、または対象レースと不一致"]
    expected = {str(k): normalize_name(v) for k, v in expected_horses.items()}
    result, audit, seen = {}, [], set()
    for entry in soup.select("dl.HorseList"):
        number = entry.select_one("dt.Waku_Horse")
        name = entry.select_one("dt.HorseName a")
        if number is None or name is None:
            audit.append("出馬表の馬番または馬名が未取得")
            continue
        no = normalize_name(number.get_text())
        if not re.fullmatch(r"[1-9]\d*", no):
            audit.append("出馬表の馬番が不正")
            continue
        if no in seen:
            result.pop(no, None)
            audit.append(f"{no}番：出馬表内で馬番重複")
            continue
        seen.add(no)
        horse_name = name.get_text(strip=True)
        if no not in expected or normalize_name(horse_name) != expected[no]:
            audit.append(f"{no}番：予想と馬名または馬番が不一致")
            continue
        frames = set()
        invalid = False
        for cell in entry.find_all("dt", recursive=False):
            classes = cell.get("class", [])
            # HorseName repeats the frame colour class but is not a frame cell.
            if "HorseName" in classes or "Waku_Horse" in classes:
                continue
            for css in classes:
                match = re.fullmatch(r"Waku([1-8])", css)
                if match:
                    frame = int(match[1])
                    if normalize_name(cell.get_text()) != str(frame):
                        invalid = True
                    frames.add(frame)
        if invalid or len(frames) != 1:
            audit.append(f"{no}番：明示枠番が未取得または競合")
            continue
        result[no] = {"frame": frames.pop(), "name": horse_name,
                      "race_id": str(expected_race_id), "source": "newspaper_html"}
    return result, audit


def newspaper_class_history(html, expected_race_id, expected_horses, target_date, *, display_rank=False):
    """Extract at most five actual prior starts, after race and horse identity checks."""
    from .candidate_profile import day
    from .newspaper_v2_enrichment import newspaper_runs
    target = day(target_date)
    if not target or not html:
        return {}, ["開催日または新聞HTML未取得"]
    soup = BeautifulSoup(html, "html.parser")
    ids = set()
    for tag in soup.select('link[rel="canonical"], meta[property="og:url"]'):
        url = urlparse(tag.get("href") or tag.get("content") or "")
        if url.hostname in {"race.netkeiba.com", "nar.netkeiba.com"}:
            ids.update(parse_qs(url.query).get("race_id", []))
    if ids != {str(expected_race_id)}:
        return {}, ["新聞のレースIDが対象レースと不一致・未確認"]
    expected = {str(k): normalize_name(v) for k,v in expected_horses.items()}
    seen, valid = set(), set()
    titles = {}
    past_fields = {}
    literal_comments = {}
    late_ranks = {}
    for entry in soup.select("dl.HorseList"):
        number = entry.select_one("dt.Waku_Horse")
        name = entry.select_one("dt.HorseName a")
        if number is None or name is None:
            continue
        no = normalize_name(number.get_text())
        if no in seen:
            valid.discard(no)
            continue
        seen.add(no)
        if no in expected and normalize_name(name.get_text()) == expected[no]:
            valid.add(no)
            # Some cards put the title on the race link instead of .RaceName.
            for past in entry.select(".Past_Wrapper li.Past")[:5]:
                ids = {m[1] for a in past.select("a[href]") if (m := re.search(r"(?:/race/|race_id=)(20\d{10})", a.get("href", "")))}
                if len(ids) == 1:
                    key = (no, next(iter(ids)))
                    fields = tuple(past.select_one(sel).get_text(" ", strip=True) if past.select_one(sel) else None for sel in (".Data23", ".Data24", ".Data12", ".Data21", ".Data11", ".Data13", ".Data19", ".Data20"))
                    # Preserve the original Data24 separately from incident annotations.
                    if display_rank:
                        late_node=past.select_one(".Data21")
                        ranks=[int(m[1]) for c in (late_node.get("class",[]) if late_node else []) if (m:=re.fullmatch(r"RankData_(\d+)",c))]
                        rank=ranks[0] if len(ranks)==1 else None
                        late_ranks[key]=rank if key not in late_ranks or late_ranks[key]==rank else None
                    literal = fields[1]
                    if key in literal_comments and literal_comments[key] != literal:
                        literal_comments[key] = None
                    else:
                        literal_comments[key] = literal
                    # Capture explicit incident labels before stripping nested position notes.
                    from .newspaper_incidents import incident_labels
                    notes = incident_labels(past)
                    if notes:
                        remarks = [fields[1]] if fields[1] else []
                        remarks += [n for n in notes.split("／") if not any(n in v for v in remarks)]
                        fields = (fields[0], "／".join(remarks), *fields[2:])
                    # Notes and bias labels are not position tokens.
                    corners=past.select(".Data20 .Corner")
                    if corners:
                        vals=["".join(str(x) for x in c.find_all(string=True,recursive=False)).strip() for c in corners]
                        fields=fields[:-1]+(" ".join(vals),)
                    if key in past_fields and past_fields[key] != fields:
                        past_fields[key] = (None,) * 8
                    else:
                        past_fields[key] = fields
                for link in past.select("a[href]"):
                    match = re.search(r"(?:/race/|race_id=)(20\d{10})", link.get("href", ""))
                    title = link.get_text(" ", strip=True)
                    if match and title and title not in ("結果", "映像を見る", "レース映像", "動画"):
                        titles.setdefault((no, match[1]), set()).add(title)
    try:
        # Reuse the already decoded DOM (browser-saved HTML may be Shift_JIS).
        # Header-only HorseList blocks are not actual horse rows.
        for block in soup.select("dl.HorseList"):
            if not block.select_one("dt.Waku_Horse"):
                block.decompose()
        parsed = newspaper_runs(str(soup), limit=5)
    except (ValueError, TypeError):
        return {}, ["新聞の馬番・過去走構造を確認できません"]
    result = {}
    for no in valid:
        by_date = {}
        for run in parsed.get(no, []):
            when = day(run.get("date"))
            finish = run.get("finish")
            if (not when or when >= target or run.get("identity_conflict")
                    or not re.fullmatch(r"20\d{10}",str(run.get("race_id") or ""))
                    or type(finish) is not int or finish <= 0):
                continue
            if when in by_date:
                continue
            title = run.get("race_name")
            candidates = titles.get((no, run["race_id"]), set())
            if (not title or title in ("結果", "映像を見る", "レース映像", "動画")) and len(candidates) == 1:
                title = next(iter(candidates))
            from .race_matchup_display import observed_time
            raw_time = re.search(r"(?<![0-9])\d{1,2}:[0-5]\d\.\d{1,2}(?![0-9])", str((run.get("raw") or {}).get("Data09") or ""))
            from .past_finish_margin import finish_margin, short_note
            gap, note, published_time, late3f, going_raw, pace_raw, early_raw, passing_raw = past_fields.get((no,run["race_id"]), (None,) * 8)
            from .past_clock_evidence import clock, pace, going, corner4, early3f, initial_position, last_position
            from .youth_past_evidence import parse_late3f, parse_head_count
            from .past_corner_slots import parse as corner_slots
            slots = corner_slots(passing_raw, run.get("head_count"))
            by_date[when] = dict(date=when.isoformat(), race_id=run["race_id"],
                finish_time=clock(published_time) or (clock(raw_time[0]) if raw_time else None),
                past_pace=pace(pace_raw), past_going=going(going_raw),
                past_corner4=corner4(passing_raw, run.get("head_count")),
                **({"past_corner_slots": slots} if slots is not None else {}),
                past_initial_position=initial_position(passing_raw,run.get("head_count")),
                past_last_position=last_position(passing_raw,run.get("head_count")),
                past_early3f_seconds=early3f(early_raw),
                past_turn=run.get("turn") or None,
                finish_margin=finish_margin(gap,finish),
                past_head_count=parse_head_count(run.get("head_count"), finish),
                past_late3f_seconds=parse_late3f(late3f),
                **({"past_late3f_rank":late_ranks[(no,run["race_id"])],"past_late3f_field":parse_head_count(run.get("head_count"),finish)}
                   if display_rank and late_ranks.get((no,run["race_id"])) is not None else {}),
                past_short_note=short_note(note),
                past_newspaper_comment=short_note(literal_comments.get((no,run["race_id"]))),
                venue=run.get("venue"), surface=run.get("surface"), distance=run.get("distance"),
                race_name=title, class_raw=run.get("race_data2"),
                class_grade_raw=run.get("race_grade"), finish=finish,
                time_index=None, source="newspaper_past_block")
        if by_date:
            result[no] = [by_date[d] for d in sorted(by_date, reverse=True)[:5]]
    return result, [] if result else ["照合済みの過去走なし"]


def _known(value):
    return value is not None and str(value).strip() not in ("", "未取得", "不明", "—", "―", "-", "nan", "None")


def _identity_value(run, key):
    v = run.get(key)
    if not _known(v):
        return None
    s = unicodedata.normalize("NFKC", str(v)).strip()
    if key in ("finish", "distance"):
        match = re.fullmatch(r"(\d+)(?:\.0)?(?:着|m)?", s)
        return int(match[1]) if match else s
    if key == "surface":
        return "ダ" if s in ("ダ", "ダート") else s
    if key == "venue":
        return s.removesuffix("競馬場")
    return s


def _same_start(a, b):
    # Date equality is checked by the caller. A conflicting ID, venue,
    # distance, surface or finish must never enrich the archived start.
    pairs = {k: (_identity_value(a, k), _identity_value(b, k))
             for k in ("race_id", "venue", "distance", "surface", "finish")}
    if any(x is not None and y is not None and x != y for x, y in pairs.values()):
        return False
    x, y = pairs["race_id"]
    if x and y and x == y and re.fullmatch(r"20\d{10}", str(x)):
        return True
    return all(pairs[k][0] is not None and pairs[k][0] == pairs[k][1]
               for k in ("venue", "distance", "finish"))


def historical_venue(race_id, run_date):
    """Recover missing NAR venue only from a canonical dated race identifier."""
    from .candidate_profile import day
    from .race_matchup_display import _NAR_CODES, official_race_id
    rid=str(race_id or "")
    when=day(run_date)
    if not when or not re.fullmatch(r"20\d{10}",rid):
        return None
    venue=next((v for v,c in _NAR_CODES.items() if c==rid[4:6]),None)
    return venue if venue and official_race_id(when,venue,rid[-2:])==rid else None


def _fill_class_fields(saved, extra):
    from .nar_past_class_display import saved_class
    out = dict(saved)
    if not _same_start(saved, extra):
        return out
    # Keep scores, dates, conditions and finishes exactly as saved.
    if extra.get("official_class_label") and (extra.get("source") == "nar_official_horse_history" or extra.get("official_class_source") == "nar_official_horse_history"):
        out["official_class_label"] = extra["official_class_label"]
        out["official_class_source"] = "nar_official_horse_history"
        if extra.get("source_url"):
            out["source_url"] = extra["source_url"]
    for key in ("race_id", "class_raw", "class_grade_raw", "race_name", "surface", "venue"):
        if not _known(out.get(key)) and _known(extra.get(key)):
            out[key] = extra[key]
    if not _known(out.get("venue")):
        venue=historical_venue(out.get("race_id"),out.get("date"))
        if venue:out["venue"]=venue
    if _known(out.get("venue")) and not _known(saved.get("venue")):
        from .race_explorer_facts import _condition
        out["condition"]=_condition(out)
    from .race_matchup_display import observed_time
    if not observed_time(out.get("finish_time")) and observed_time(extra.get("finish_time")):
        out["finish_time"] = extra["finish_time"]
        if extra.get("finish_time_source_url"):
            out["finish_time_source_url"] = extra["finish_time_source_url"]
    from .past_finish_margin import finish_margin, short_note
    if finish_margin(out.get("finish_margin"),out.get("finish")) is None:
        gap = finish_margin(extra.get("finish_margin"),extra.get("finish"))
        if gap is not None:
            out["finish_margin"] = gap
    from .youth_past_evidence import parse_late3f, parse_head_count
    for key, value in (("past_head_count", parse_head_count(extra.get("past_head_count"), out.get("finish"))),
                       ("past_late3f_seconds", parse_late3f(extra.get("past_late3f_seconds")))):
        if not _known(out.get(key)) and value is not None:
            out[key] = value
    from .past_clock_evidence import facts as clock_facts
    extra_clock=clock_facts(extra)
    for key, value in extra_clock.items():
        if key in ("past_late3f_rank","past_late3f_field","past_early3f_rank","past_early3f_field"):
            continue
        if not _known(out.get(key)) and value is not None:
            out[key] = value
    # A rank belongs to the exact same sectional time and race.
    saved_clock=clock_facts(out)
    if (extra_clock["past_late3f_rank"] is not None and saved_clock["past_late3f_rank"] is None
            and saved_clock["past_late3f_seconds"]==extra_clock["past_late3f_seconds"]):
        out["past_late3f_rank"]=extra_clock["past_late3f_rank"]
        out["past_late3f_field"]=extra_clock["past_late3f_field"]
    if (extra_clock["past_early3f_rank"] is not None and saved_clock["past_early3f_rank"] is None
            and saved_clock["past_early3f_seconds"]==extra_clock["past_early3f_seconds"]):
        out["past_early3f_rank"]=extra_clock["past_early3f_rank"]
        out["past_early3f_field"]=extra_clock["past_early3f_field"]
    if not _known(out.get("past_turn")) and _known(extra.get("past_turn")):
        out["past_turn"] = extra["past_turn"]
    from .past_corner_slots import observed as observed_slots
    old_slots, new_slots = observed_slots(out), observed_slots(extra)
    if out.get("past_corner_slots_conflict") or extra.get("past_corner_slots_conflict") or (old_slots and new_slots and old_slots != new_slots):
        out.pop("past_corner_slots", None)
        out["past_corner_slots_conflict"] = True
    elif new_slots and not old_slots:
        out["past_corner_slots"] = list(new_slots)
    # Exact Data24 remains distinct from combined comments. Conflicts abstain.
    literal_old = short_note(out.get("past_newspaper_comment"))
    literal_new = short_note(extra.get("past_newspaper_comment"))
    if out.get("past_newspaper_comment_conflict") or extra.get("past_newspaper_comment_conflict") or (literal_old and literal_new and literal_old != literal_new):
        out.pop("past_newspaper_comment", None)
        out["past_newspaper_comment_conflict"] = True
    elif literal_new and not literal_old:
        out["past_newspaper_comment"] = literal_new
    old_note, new_note = short_note(out.get("past_short_note")), short_note(extra.get("past_short_note"))
    if new_note:
        if not old_note:
            out["past_short_note"] = new_note
        elif new_note not in old_note:
            merged_note = "／".join([old_note]+[n for n in new_note.split("／") if n not in old_note])
            if short_note(merged_note):
                out["past_short_note"] = merged_note
    # A saved sponsor title is not class evidence. Keep it intact and use
    # a separate verified literal class label if the newspaper has one.
    label = saved_class(extra)
    existing = saved_class(saved)
    if label and (not existing or
                  (re.fullmatch(r"[ABC][1-9]?", existing) and label.startswith(existing)
                   and label != existing)):
        out["display_class_label"] = label
        out["display_class_source"] = extra.get("source") or "saved_past_block"
    return out


def merge_class_history(saved, extra, target_date):
    """Display-only union; fill missing class evidence, never saved indices."""
    from .candidate_profile import day
    target = day(target_date)
    by_date = {}
    if not target:
        return []
    for seq in (saved, extra):
        if not isinstance(seq, (tuple,list)):
            continue
        for run in seq:
            if not isinstance(run,dict):
                continue
            when = day(run.get("date"))
            if when and when < target:
                if when not in by_date:
                    by_date[when] = dict(run)
                else:
                    by_date[when] = _fill_class_fields(by_date[when], run)
    return [by_date[d] for d in sorted(by_date, reverse=True)[:5]]


def supplement_class_facts(facts, extra, target_date):
    """Keep the same three run slots; also update the five-start detail."""
    from .candidate_profile import day
    merged = merge_class_history(facts.get("saved_class_history"), extra, target_date)
    by_date = {day(r.get("date")): r for r in merged}
    facts["saved_class_history"] = merged
    facts["runs"] = [_fill_class_fields(r, by_date[day(r.get("date"))])
                     if isinstance(r, dict) and day(r.get("date")) in by_date else r
                     for r in facts.get("runs", [])]
    return facts


def saved_class_evidence(source):
    """Read original class/title aliases, including legacy NAR newspaper keys."""
    from .recent_races import _nested_runs, _normalize_nested_run
    result = []
    for raw in _nested_runs(source):
        if not isinstance(raw, dict):
            continue
        run = _normalize_nested_run(raw)
        from .race_matchup_display import observed_time
        from .past_finish_margin import finish_margin, short_note
        run.update(race_id=raw.get("race_id"),
                   finish_margin=next((v for k in ("finish_margin","time_diff_seconds","Data23") if (v := finish_margin(raw.get(k),run.get("finish"))) is not None), None),
                   past_short_note=short_note(raw.get("Data24") or raw.get("past_short_note")),
                   past_newspaper_comment=short_note(raw.get("past_newspaper_comment") or raw.get("Data24")) if not raw.get("past_newspaper_comment_conflict") else None,
                   past_newspaper_comment_conflict=raw.get("past_newspaper_comment_conflict") is True,
                   finish_time=next((observed_time(raw.get(k)) for k in ("finish_time","race_time","time","走破タイム","タイム") if observed_time(raw.get(k))), None),
                   class_raw=raw.get("race_data2") or raw.get("class_raw_text") or raw.get("class_raw") or raw.get("class_text"),
                   class_grade_raw=raw.get("race_grade") or raw.get("class_badge_raw"),
                   source="saved_past_block")
        if not _known(run.get("venue")):
            venue=historical_venue(run.get("race_id"),run.get("date"))
            if venue:run["venue"]=venue
        # Preserve explicit historical facts from older archives instead of
        # discarding them during normalization.
        from .past_clock_evidence import facts as clock_facts
        from .youth_past_evidence import parse_head_count, parse_late3f
        from .past_clock_evidence import pace, going, corner4
        saved=dict(raw)
        # Both the flat legacy archive and the newspaper raw payload are
        # observed sources. Prefer the explicit normalized value if valid.
        nested=raw.get("raw") if isinstance(raw.get("raw"),dict) else {}
        from .past_clock_evidence import clock, early3f, initial_position, last_position
        def observed_field(key):
            return raw.get(key) or nested.get(key)
        saved["finish_time"]=run.get("finish_time") or clock(observed_field("Data12"))
        saved["past_late3f_seconds"]=parse_late3f(raw.get("past_late3f_seconds") or observed_field("Data21"))
        saved["past_pace"]=pace(raw.get("past_pace") or observed_field("Data13"))
        saved["past_going"]=going(raw.get("past_going") or observed_field("Data11"))
        saved["past_head_count"]=parse_head_count(raw.get("past_head_count") or raw.get("head_count") or observed_field("Data05"),run.get("finish"))
        if not saved.get("past_initial_position"):saved["past_initial_position"]=initial_position(observed_field("Data20") or raw.get("passing_order"),saved["past_head_count"])
        if not saved.get("past_last_position"):saved["past_last_position"]=last_position(observed_field("Data20") or raw.get("passing_order"),saved["past_head_count"])
        if not saved.get("past_corner4"):saved["past_corner4"]=corner4(observed_field("Data20") or raw.get("passing_order"),saved["past_head_count"])
        if saved.get("past_early3f_seconds") is None:
            saved["past_early3f_seconds"]=early3f(observed_field("Data19"))
        run.update({k:v for k,v in clock_facts(saved).items() if v is not None})
        from .past_corner_slots import parse as corner_slots
        slots = corner_slots(raw.get("past_corner_slots") or observed_field("Data20") or raw.get("passing_order"),saved["past_head_count"])
        if raw.get("past_corner_slots_conflict"):
            run["past_corner_slots_conflict"] = True
        elif slots is not None:
            run["past_corner_slots"] = slots
        if saved["past_head_count"]:run["past_head_count"]=saved["past_head_count"]
        if raw.get("past_turn") or run.get("turn"):run["past_turn"]=raw.get("past_turn") or run.get("turn")
        result.append(run)
    return result


def attach_saved_frames(result, html_files):
    """Attach newspaper facts only AFTER every prediction engine has finished.

    Existing dataframe serialization carries this optional factual column. No
    scores, marks, candidate fields or existing frame values are overwritten.
    """
    from copy import copy
    from .prediction_table_ui import horse_key, pick
    from .newspaper_v2_inputs import race_id
    html=html_files.get('newspaper') or html_files.get('newspaper_context')
    table=getattr(result,'overall_table',None)
    if not html or table is None or table.empty:return result
    rows=table.to_dict('records')
    names={horse_key(h):pick(h,'馬名','name') for h in rows}
    from .pedigree_reference import KEY, capture, field_names, valid
    rid = race_id(result)
    mode = getattr(result, "race_mode", None)
    roster = field_names((horse_key(h), pick(h, "馬名", "name")) for h in rows)
    debug = getattr(result, "debug_info", None) or {}
    if not valid(debug.get(KEY), rid, mode, roster):
        pedigree = capture(html, rid, mode, roster)
        if pedigree:
            result = copy(result)
            result.debug_info = {**debug, KEY: pedigree}
    frames,audit=newspaper_frames(html,race_id(result),names)
    if audit:
        import logging
        logging.getLogger(__name__).info('Frame metadata audit for %s: %s', race_id(result), '; '.join(audit))
    info = result.race_info or {}
    date = pick(info, "race_date", "date", "開催日")
    histories, _ = newspaper_class_history(html, race_id(result), names, date)
    if mode=="nar":
        from .mixed_newspaper_display import capture_history
        ranked=capture_history(html,rid,names,date)
        if ranked:
            result=copy(result)
            result.debug_info={**(result.debug_info or {}),"mixed_newspaper_display_history": {"race_id":rid,"date":str(date),"horses":ranked,"names":names}}
    if not frames and not histories:return result
    view=copy(result);view.overall_table=table.copy(deep=True)
    if frames:
        from .game_race_ui import frame_number
        view.overall_table['frame_number']=[frame_number(h) or frames.get(horse_key(h),{}).get('frame') for h in rows]
    if histories:
        view.overall_table['_display_class_history']=[histories.get(horse_key(h),[]) for h in rows]
    return view
