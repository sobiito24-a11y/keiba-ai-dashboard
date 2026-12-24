"""Navigation-triggered current-odds request; no polling or model changes."""
from datetime import datetime, date, timezone, timedelta
import re
from collections.abc import Mapping

JST=timezone(timedelta(hours=9))
KEY="dashboard_auto_odds_attempts_v1"

def due(session, *, race_id, mode, race_info, opened, enabled=True,
        practice=False, manual=False, now=None):
    """One request on opening today's selected race, subject to throttles.

    A failed attempt is also cooled down; existing provider throttles/ZIP
    cache remain authoritative, and manual controls are never consumed.
    """
    if not opened or not enabled or practice or manual or mode not in ("jra","nar"):
        return False
    if not re.fullmatch(r"\d{12}",str(race_id or "")) or not isinstance(race_info,Mapping):
        return False
    now=now or datetime.now(JST)
    if not isinstance(now,datetime) or now.tzinfo is None:
        return False
    now=now.astimezone(JST)
    try:
        race_day=date.fromisoformat(str(race_info.get("race_date") or race_info.get("date") or "").replace("/","-"))
    except ValueError:
        return False
    if race_day!=now.date():
        return False
    # Match the current JRA uploader's existing transport guard.
    last_global=session.get("_jra_free_odds_global_request")
    if mode=="jra" and isinstance(last_global,datetime) and last_global.tzinfo is not None and (now-last_global).total_seconds()<30:
        return False
    book=session.get(KEY)
    if not isinstance(book,dict):book={}
    old=book.get(str(race_id))
    gap=180 if mode=="jra" else 120
    if isinstance(old,datetime) and old.tzinfo is not None and (now-old).total_seconds()<gap:
        return False
    # Prune yesterday's records; no timers, no background requests.
    session[KEY]={k:v for k,v in book.items() if isinstance(v,datetime) and v.tzinfo is not None and v.astimezone(JST).date()==now.date()}
    session[KEY][str(race_id)]=now
    return True
