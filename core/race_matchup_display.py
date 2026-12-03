"""Read-only, pre-race direct matchup display. No scoring inputs or ranking changes."""
from collections.abc import Mapping
from datetime import date
import re
import unicodedata

from .race_explorer_common import plain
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
                        label=_past_class(run,horse.get("mode")),name=run.get("race_name"))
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


def matrix_html(view):
    horses,pairs,history = matchups(view)
    p = plain
    out = ['<section id="matchup-panel" class="matchup-panel" aria-label="対戦表" hidden>',
           '<p class="matchup-note">行の馬から見た勝－敗（同着は末尾）。近5走の確認範囲・馬番順。加点なし。</p>',
           '<div class="matchup-scroll" tabindex="0" aria-label="対戦表・横スクロール"><table class="matchup-table"><thead><tr><th scope="col">馬番</th>']
    for h in horses:
        out.append('<th scope="col" title="'+p(h.get("name"))+'">'+p(h["no"])+'</th>')
    out.append('</tr></thead><tbody>')
    details = []
    for a in horses:
        na = str(a["no"])
        out.append('<tr><th scope="row">'+p(na)+'<small>'+p(a.get("name"))+'</small></th>')
        for b in horses:
            nb = str(b["no"])
            if na == nb:
                out.append('<td class="matchup-self">—</td>')
                continue
            pair = pairs[na,nb]
            w,l,d = pair["w"],pair["l"],pair["d"]
            if not pair["runs"]:
                out.append('<td class="matchup-none">'+("※" if pair["partial"] else "—")+'</td>')
                continue
            text = f"{w}-{l}"+(f"-{d}" if d else "")
            kind = "win" if w>l else "loss" if l>w else "even"
            ident = "matchup-"+na+"-"+nb
            aria = f'{na}番対{nb}番 {w}勝{l}敗{d}同着'
            out.append('<td class="matchup-'+kind+'"><button type="button" data-matchup-target="'+ident+'" aria-label="'+p(aria)+'" aria-expanded="false">'+text+('<sup>※</sup>' if pair["partial"] else '')+'</button></td>')
            rows = []
            for r in pair["runs"]:
                condition = f'{r["venue"]} {r["distance"]}m'
                rows.append('<tr><td>'+p(r["date"])+'</td><td>'+p(condition)+'<small>'+p(r["label"] or "クラス未取得")+'</small></td><td>'+str(r["a"])+'着</td><td>'+str(r["b"])+'着</td></tr>')
            details.append('<section id="'+ident+'" class="matchup-detail" hidden><h4>'+p(na+' '+str(a.get("name",""))+' 対 '+nb+' '+str(b.get("name","")))+'</h4><p>'+p(aria)+('（履歴に未確認あり）' if pair["partial"] else '')+'</p><table><thead><tr><th>開催日</th><th>条件・クラス</th><th>'+na+'番</th><th>'+nb+'番</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></section>')
        out.append('</tr>')
    out.append('</tbody></table></div><p class="matchup-note"><span class="matchup-win">勝ち越し</span> <span class="matchup-loss">負け越し</span> <span class="matchup-even">互角</span>　— 確認範囲で対戦なし　※ 履歴不足・照合未完了</p><p class="matchup-note">確認済みレースID：'+str(sum(len(h[0]) for h in history.values()))+'件（馬別延べ）。数字をタップすると対戦詳細を表示。</p><div id="matchup-details" aria-live="polite">'+''.join(details)+'</div></section>')
    return ''.join(out)
