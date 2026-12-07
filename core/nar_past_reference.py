"""Historical final public NAR odds and measured weights, no inferred prices."""
from datetime import datetime
import re
from urllib.parse import urlencode
from bs4 import BeautifulSoup
from .race_odds import JST, validate
from .nar_official_odds import locator, _text, _positive_number
from .nar_class_history_official import VENUES
from .game_ui_frames import normalize_name


def location(identity, info):
    venue, day, rr = locator(identity, info)
    baba, name = {**VENUES, "65":("3","帯広")}.get(identity["race_id"][4:6],(None,None))
    if not baba or _text(venue).removesuffix("ば") != _text(name):
        raise ValueError("地方公式の開催場が確認できません")
    return baba,day,rr,name


def url_for(identity, info):
    baba,day,rr,_ = location(identity,info)
    return "https://www.keiba.go.jp/KeibaWeb/TodayRaceInfo/OddsTanFuku?"+urlencode(
        dict(k_babaCode=baba,k_raceDate=f"{day[:4]}/{day[4:6]}/{day[6:]}",k_raceNo=rr,odds_flg=4))


def _expanded(rows):
    pending={}
    for tr in rows:
        cells=tr.find_all(["td","th"],recursive=False)
        row={}
        for i,(v,n) in list(pending.items()):
            row[i]=v
            if n<=1:
                del pending[i]
            else:
                pending[i]=(v,n-1)
        pos=0
        for cell in cells:
            while pos in row:
                pos+=1
            try:
                colspan,rowspan=int(cell.get("colspan",1)),int(cell.get("rowspan",1))
            except (ValueError,TypeError):
                raise ValueError("不正な表構造")
            if not 1<=colspan<=24 or not 1<=rowspan<=30:
                raise ValueError("不正な表構造")
            value=_text(cell.get_text(" ",strip=True))
            for i in range(pos,pos+colspan):
                if i in row:
                    raise ValueError("重複した表構造")
                row[i]=value
                if rowspan>1:
                    pending[i]=(value,rowspan-1)
            pos+=colspan
        yield [row.get(i,"") for i in range(max(row,default=-1)+1)]


def parse(html,identity,info,*,now=None):
    now=now or datetime.now(JST)
    baba,day,rr,venue=location(identity,info)
    if day>=now.strftime("%Y%m%d"):
        raise ValueError("終了済みの過去開催のみ対応")
    soup=BeautifulSoup(html,"html.parser")
    body=_text(soup.get_text(" ",strip=True))
    date=f"{int(day[:4])}年{int(day[4:6])}月{int(day[6:])}日"
    # Date, venue, race number and explicit final label must share the page.
    if not re.search(re.escape(date)+r".{0,12}"+re.escape(venue)+r"(?:ば)?.{0,4}第"+str(rr)+r"競走",body):
        raise ValueError("地方公式ページの日付・会場・レースが一致しません")
    if not re.search(r"単勝[・･]複勝オッズ\(最終\)",body):
        raise ValueError("最終オッズ表が確認できません")
    expected={str(h["horse_no"]):normalize_name(h["name"]) for h in identity["horses"]}
    names={}
    prices=[]
    weights={}
    withdrawn=[]
    for table in soup.find_all("table"):
        rows=list(_expanded([tr for tr in table.find_all("tr") if tr.find_parent("table") is table]))
        header=next((i for i,r in enumerate(rows) if "馬番" in r and "馬名" in r and any(x.startswith("単勝") for x in r) and any(x.startswith("複勝") for x in r)),None)
        if header is None:
            continue
        head=rows[header]
        no_i,name_i=head.index("馬番"),head.index("馬名")
        win_i=next(i for i,v in enumerate(head) if v.startswith("単勝"))
        place_i=[i for i,v in enumerate(head) if v.startswith("複勝")]
        kg_i=next((i for i,v in enumerate(head) if v.startswith("馬体重")),None)
        for row in rows[header+1:]:
            if max(no_i,name_i,win_i,*place_i)>=len(row):
                continue
            no=row[no_i]
            if not no.isdigit():
                continue
            no=str(int(no))
            if no not in expected or normalize_name(row[name_i])!=expected[no] or no in names:
                raise ValueError("地方公式の馬番・馬名が一致しません")
            names[no]=row[name_i]
            if any(x in "".join(row) for x in ("取消","除外")):
                withdrawn.append(int(no))
                continue
            win=_positive_number(row[win_i])
            if win is not None:
                prices.append(dict(kind="win",horses=[int(no)],low=win,high=win))
            raw="".join(row[i] for i in place_i)
            m=re.fullmatch(r"(\d+(?:\.\d+)?)[~〜～\-−–](\d+(?:\.\d+)?)",raw)
            if m:
                lo,hi=map(_positive_number,m.groups())
                if lo is not None and hi is not None and lo<=hi:
                    prices.append(dict(kind="place",horses=[int(no)],low=lo,high=hi))
            elif _positive_number(raw) is not None:
                val=_positive_number(raw)
                prices.append(dict(kind="place",horses=[int(no)],low=val,high=val))
            if kg_i is not None and kg_i<len(row):
                w=re.fullmatch(r"(\d{3})\(([+\-−]?\d{1,2}|±0)\)",row[kg_i])
                if w and 250<=int(w[1])<=750:
                    weights[no]=(int(w[1]),int(w[2].replace("±","").replace("−","-")))
        break
    if set(names)!=set(expected) or not prices:
        raise ValueError("地方公式の全出走馬または最終価格が確認できません")
    quote=validate(dict(race_id=identity["race_id"],mode="nar",identities=names,prices=prices,
                        withdrawn=withdrawn,source="NAR公式 最終単複オッズ掲載値",source_url=url_for(identity,info),
                        received_at=now.isoformat(),observed_at=None,price_status="final_historical_odds",
                        acquisition_method="nar_official_final_html"),identity)
    return quote,weights


def fetch_once(identity,info,*,now=None,get=None):
    import requests
    now=now or datetime.now(JST)
    url=url_for(identity,info)
    response=(get or requests.get)(url,headers={"User-Agent":"Mozilla/5.0"},timeout=8,allow_redirects=False)
    if response.status_code!=200 or not 0<len(response.content)<=4_000_000:
        raise ValueError("地方公式の最終オッズページを取得できません")
    return parse(response.content,identity,info,now=now)
