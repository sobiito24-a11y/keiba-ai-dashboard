"""Current-race class evidence for the near-three font only.

Reuse the already acquired official NAR card/menu or saved observation.
No network, prediction, class comparison signal or mark changes.
"""
from collections.abc import Mapping
from urllib.parse import urlparse, parse_qs
from .nar_current_class_official import identity, label_from_title
from .class_index_context import display_parse_class
from .game_ui_frames import normalize_name

KEY = "class_font_current_source"


def from_card_title(soup, rid, info, url):
    """Caller has already matched full official card identity and roster."""
    loc = identity(rid, info)
    if not loc:
        return None
    _, venue, date, rr = loc
    labels = {label for node in soup.select("section.raceTitle h3, .raceTitle h3")
              if (label := label_from_title(venue, node.get_text(" ", strip=True)))}
    if len(labels) != 1:
        return None
    return dict(race_id=str(rid), venue=venue, date=date.isoformat(),
                race_no=rr, label=next(iter(labels)), source=url)


def valid(record, rid, info):
    loc = identity(rid, info)
    if not loc or not isinstance(record, Mapping):
        return False
    baba, venue, date, rr = loc
    if any(record.get(k) != v for k, v in dict(race_id=str(rid), venue=venue,
            date=date.isoformat(), race_no=rr).items()):
        return False
    u = urlparse(str(record.get("source") or ""))
    q = parse_qs(u.query)
    if (u.scheme != "https" or u.hostname != "www.keiba.go.jp"
            or u.path not in ("/KeibaWeb/TodayRaceInfo/RaceList", "/KeibaWeb/TodayRaceInfo/DebaTable")
            or q.get("k_babaCode") not in ([baba], [str(int(baba))])
            or q.get("k_raceDate") not in ([date.strftime("%Y/%m/%d")], [date.isoformat()])
            or q.get("k_raceNo") not in ([str(rr)], [f"{rr:02d}"])):
        return False
    return display_parse_class(venue, record.get("label")) is not None


def attach(view, rid, info, archive=None, card=None):
    """Build an optional separate class-color context; leave the model view intact."""
    if not identity(rid, info):
        return view
    from .candidate_profile import day
    target=identity(rid,info)[2]
    names = {str(h.get("no")): normalize_name(h.get("name")) for h in view}
    candidates = []
    if isinstance(card, Mapping):
        candidates.append(card.get(KEY))
    for h in view:
        candidates.append(h.get("official_current_class_display"))
    if isinstance(archive, Mapping) and str(archive.get("race_id")) == str(rid):
        packet = archive.get("display_evidence_v1") or {}
        if isinstance(packet, Mapping) and str(packet.get("race_id")) == str(rid):
            for ob in packet.get("observations") or []:
                if (not isinstance(ob, Mapping) or str(ob.get("race_id")) != str(rid)
                        or ob.get("mode") != "nar" or day(ob.get("race_date"))!=target
                        or str(ob.get("horse_no")) not in names
                        or normalize_name(ob.get("horse_name")) != names[str(ob.get("horse_no"))]):
                    continue
                candidates.append(ob.get(KEY))
                cc = ob.get("class_comparison")
                if isinstance(cc, Mapping):
                    candidates.append(cc.get("current_source"))
    # Match exact parsed condition, not the spelling of the verified title.
    unique = {}
    for item in candidates:
        if not valid(item, rid, info):
            continue
        p = display_parse_class(item["venue"], item["label"])
        sig = tuple(p[k] for k in ("venue", "kind", "classes", "groups", "age", "flags", "grade")) + (p.get("subdivision"),)
        unique[sig] = dict(item)
    if not unique:
        return view
    # A precise official label can refine the same broad tier/group, but
    # incompatible groups or explicit conflicting branch numbers abstain.
    bases={sig[:3]+sig[4:7] for sig in unique}
    groups={sig[3] for sig in unique if any(g for _,g in sig[3])} if all(sig[1]=="nar_general" for sig in unique) else set()
    if len(bases)!=1 or len(groups)>1:
        return [dict(h, class_font_current_conflict=True) for h in view]
    best={sig:item for sig,item in unique.items() if not groups or sig[3] in groups}
    subdivisions={sig[-1] for sig in best if sig[-1]}
    if len(subdivisions)>1 or (not all(sig[1]=="nar_general" for sig in best) and len(best)>1):
        return [dict(h, class_font_current_conflict=True) for h in view]
    if subdivisions:
        best={sig:item for sig,item in best.items() if sig[-1] in subdivisions}
    if len(best)!=1:
        return [dict(h, class_font_current_conflict=True) for h in view]
    return [dict(h, **{KEY: next(iter(best.values()))}) for h in view]
