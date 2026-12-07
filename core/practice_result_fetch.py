"""Explicit post-confirmation result lookup; never modify pre-race inputs."""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

from .race_result_review import ALIASES, LENGTHS, identity, validate


def _clean(value):
    return "".join(unicodedata.normalize("NFKC", str(value or "")).split())


def _matches_url(url, rid, mode):
    u = urlparse(url or "")
    host = "race.netkeiba.com" if mode == "jra" else "nar.netkeiba.com"
    return (u.scheme == "https" and u.hostname == host
            and u.path == "/race/result.html"
            and parse_qs(u.query).get("race_id") == [rid])


def _payouts(soup):
    """Only accept complete, explicitly labelled rows; no inferred dividends."""
    by_kind, bad = {}, set()
    for row in soup.select("table.Payout_Detail_Table tr, table.pay_table_01 tr"):
        label = row.find("th")
        kind = ALIASES.get(_clean(label.get_text(" ", strip=True))) if label else None
        if not kind:
            continue
        result = row.select_one("td.Result, td.result")
        payout = row.select_one("td.Payout, td.payout")
        if result is None or payout is None:
            bad.add(kind)
            continue
        nums = re.findall(r"\d+", unicodedata.normalize("NFKC", result.get_text(" ", strip=True)))
        yen = re.findall(r"(\d[\d,]*)\s*円", unicodedata.normalize("NFKC", payout.get_text(" ", strip=True)))
        width = LENGTHS[kind]
        if not yen or len(nums) != len(yen)*width:
            bad.add(kind)
            continue
        parsed = [dict(bet_type=kind, selection="-".join(nums[i*width:(i+1)*width]),
                       payout_yen=int(value.replace(",", "")), stake_yen=100)
                  for i, value in enumerate(yen)]
        by_kind.setdefault(kind, []).extend(parsed)
    return [p for kind, rows in by_kind.items() if kind not in bad for p in rows]


def parse_review(race, html, response_url):
    rid, mode, horses = identity(race)
    if not _matches_url(response_url, rid, mode):
        raise ValueError("結果ページのURLが一致しません")
    soup = BeautifulSoup(html, "html.parser")
    canonical = [node.get("href") or node.get("content") or ""
                 for node in soup.select('link[rel="canonical"], meta[property="og:url"]')]
    if canonical and any(not _matches_url(url, rid, mode) for url in canonical):
        raise ValueError("結果ページの識別情報が一致しません")
    if not canonical and not (mode == "jra" and soup.select_one("table#All_Result_Table") and soup.select_one(".RaceData02")):
        raise ValueError("結果ページのレースIDを確認できません")
    tables = []
    for table in soup.select("table"):
        runners, indices = [], None
        for tr in table.select("tr"):
            headers = tr.find_all("th", recursive=False)
            if headers:
                keys = [_clean(th.get_text(" ", strip=True)) for th in headers]
                if all(k in keys for k in ("着順", "馬番", "馬名")):
                    indices = {k: keys.index(k) for k in ("着順", "馬番", "馬名")}
                    for dest, labels in (
                        ("odds", ("単勝オッズ", "オッズ", "単勝")),
                        ("pop", ("人気", "単勝人気")),
                    ):
                        for label in labels:
                            if label in keys:
                                indices[dest] = keys.index(label)
                                break
                continue
            cells = tr.find_all("td", recursive=False)
            if not indices or not cells:
                continue
            if len(cells) <= max(indices.values()):
                raise ValueError("着順表の列構成が不正です")
            def field(key):
                return _clean(cells[indices[key]].get_text(" ", strip=True)) if key in indices else None
            name_cell = cells[indices["馬名"]]
            link = name_cell.select_one('a[href*="/horse/"]')
            name = _clean((link or name_cell).get_text(" ", strip=True))
            no = field("馬番")
            finish = field("着順")
            if finish in ("取", "消"):
                finish = "取消"
            if finish in ("除",):
                finish = "除外"
            if finish in ("中",):
                finish = "中止"
            if finish in ("失",):
                finish = "失格"
            odds, pop = field("odds"), field("pop")
            if odds in ("-", "--", "---", "－", "―", ""):
                odds = None
            if pop in ("-", "--", "---", "－", "―", ""):
                pop = None
            runners.append(dict(horse_no=no, horse_name=name, finish=finish,
                                final_win_odds=odds, final_popularity=pop))
        if indices is not None:
            tables.append(runners)
    if len(tables) != 1 or len(tables[0]) != len(horses):
        raise ValueError("全頭の確定着順を照合できません")
    raw = dict(schema_version=1, race_id=rid, mode=mode, source=response_url,
               runners=tables[0], payouts=[])
    overlay = validate(race, raw)
    finishes = [h["finish"] for h in overlay["runners"]]
    ranked = [n for n in finishes if isinstance(n, int)]
    if (None in finishes or not ranked or min(ranked) != 1
            or any(n != 1 + sum(m < n for m in ranked) for n in ranked)):
        raise ValueError("確定着順の整合性を確認できません")
    # A published payout is accepted only if its full group passes archive validation.
    # Missing or unsupported types remain absent, not zero.
    grouped = {}
    for payment in _payouts(soup):
        grouped.setdefault(payment["bet_type"], []).append(payment)
    for payments in grouped.values():
        candidate = dict(raw, payouts=overlay["payouts"] + payments)
        try:
            overlay = validate(race, candidate)
        except (ValueError, TypeError, KeyError):
            continue
    return overlay


def fetch_review(race, *, get=requests.get, timeout=10):
    rid, mode, _ = identity(race)
    host = "race.netkeiba.com" if mode == "jra" else "nar.netkeiba.com"
    url = f"https://{host}/race/result.html?race_id={rid}"
    response = get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    return parse_review(race, response.content, response.url)
