"""2026 official class-rule reference; not a horse ability conversion.
Amounts are yen unless unit=points. Thresholds apply to already adjusted
official program amounts ONLY, never to lifetime earnings or raw purses.
Race-group numbering is not a fixed money threshold.
"""
from datetime import date

VERSION = "annual-class-rules-2026-v1"
START = date(2026,4,1)
END = date(2027,3,31)
RULES = {
    "jra": dict(venues=("札幌","函館","福島","新潟","東京","中山","中京","京都","阪神","小倉"),
        source="https://www.jra.go.jp/keiba/rules/class.html", unit="収得賞金", basis="勝利・重賞2着等の所定算入額",
        note="新馬・未勝利・年齢限定・障害・格上挑戦は別判定", bands=((16000001,"OP"),(10000001,"3勝"),(5000001,"2勝"),(1,"1勝"))),
    "banei": dict(venues=("帯広",),source="https://www.banei-keiba.or.jp/data/fd/000000/00/0000000003/data_KdrQ9c5h1743730712.pdf",
        unit="通算収得賞金",basis="2023年度以降の調整済み収得賞金",
        note="3・4歳340万円未満のみC1/C2。5歳以上はB4以上。牝馬競走等の控除あり。別競技のため他場比較不可"),
    "hokkaido": dict(venues=("門別",),source="https://www.pref.hokkaido.lg.jp/fs/1/3/2/3/7/6/2/7/_/2026henseiyouryou.pdf",
        unit="番組賞金",basis="当初調整額＋当年度の所定賞金",
        note="年齢・前年出走等で当初賞金調整。3歳条件は第4開催後に全馬一般格",
        bands=((8000001,"A1"),(6000001,"A2"),(5000001,"A3"),(4000001,"A4"),(3500001,"B1"),(3000001,"B2"),(2500001,"B3"),(2000001,"B4"),(1600001,"C1"),(1200001,"C2"),(800001,"C3"),(0,"C4"))),
    "iwate": dict(venues=("盛岡","水沢"),source="https://www.iwatekeiba.or.jp/dir/wp-content/uploads/2026/03/2026_iwate_hensei_yoryo.pdf",
        unit="格付賞金",basis="在籍馬は基準日前15走／後半12走と以後の本賞金。転入は20走基準",
        note="原則2開催ごと再格付。第14開催から一般3歳以上。JRA80%控除、南関70%控除等。順位による格付のため固定額は設定しない"),
    "nankan": dict(venues=("浦和","船橋","大井","川崎"),source="https://www.nankankeiba.com/info/qanda/program.html",
        secondary="https://tck.sp.netkeiba.com/?pid=info_class",unit="格付ポイント",basis="原則1～5着の着内ポイント、前々開催まで",
        note="2024年全面導入。年齢・上半期／下半期で基準が異なる。転入・未格付条件は別"),
    "kanazawa": dict(venues=("金沢",),source="https://www.kanazawakeiba.com/wp-content/uploads/2026/04/R8_bangumi_hensei_houshou.pdf",
        unit="番組賞金",basis="当初は2024年1月1日以降1～5着本賞金を換算",
        note="転入JRA等80%減額、南関70%減額、7歳以上30%減額等。3歳A/B、A1/A2のa/bは距離選択で序列ではない。2027年3月原則次年度要綱"),
    "nagoya": dict(venues=("名古屋",),region="tokai",source="https://www.nagoyakeiba.com/info/program/file/cb9f549e8a8adb8b2a9f4fd2c033a617431aebc8.pdf",
        unit="番組賞金",basis="所定換算した番組賞金",bands=((4500000,"A"),(2500000,"B"),(0,"C")),
        note="第7・13・19・26開催後調整。3歳一般編入は第13開催後。中央所属出走歴70万円加算。転入JRA賞金換算2～4歳35%、5～6歳25%、7歳以上20%"),
    "kasamatsu": dict(venues=("笠松",),region="tokai",source="https://www.kasamatsu-keiba.com/resources/pdfs/news/2026/1774670513_37e97f66111794f4064f.pdf",
        unit="番組賞金",basis="東海統一の一般階級基準",bands=((4500000,"A"),(2500000,"B"),(0,"C")),
        note="6・9・12・3月末開催後に調整。3歳10月一般編入。組番号は各開催の編成であり場間で同一視しない"),
    "hyogo": dict(venues=("園田","姫路"),source="https://www.sonoda-himeji.jp/resources/pdfs/outline/2026/1777357602_55f7128522fb9f5bbcbf.pdf",
        unit="格付ポイント",basis="一般7クラス、3歳単独4クラス",bands=((760,"A1"),(630,"A2"),(500,"B1"),(350,"B2"),(230,"C1"),(100,"C2"),(0,"C3")),
        note="7月4日以降3歳以上一般。3歳単独A/B/C1/C2。JRA未勝利から1年以内の一般転入はC2・130pt等"),
    "kochi": dict(venues=("高知",),source="https://www.keiba.or.jp/?p=128037", unit="番組賞金",
        basis="4月・9月に対象期間起算日変更、地区別換算",
        note="2026年8月29日改定。C3下の上限第9サイクルまで200万円、第10以降180万円。昇降級はサイクル毎。3歳9月28日一般編入",
        bands=((11000001,"A"),(7000001,"B"),(4600001,"C1"),(3000001,"C2"))),
    "saga": dict(venues=("佐賀",),source="https://www.sagakeiba.net/wp-content/uploads/2026/04/2026bangumi_hensei.pdf",
        unit="番組賞金",basis="初出走以降1～5着本賞金を年齢・転入等で調整",
        bands=((10000000,"A1"),(6000000,"A2"),(3000000,"B"),(1500000,"C1"),(0,"C2")),
        note="3歳原則7月末まで、一般編入50%減額。4・5歳8月各50万円減額、6～8歳は対象馬齢時賞金控除")
}
VENUE_RULE = {v:key for key,rule in RULES.items() for v in rule["venues"]}

def rule_for(venue, when):
    if not isinstance(when,date) or not START <= when <= END:
        return None
    return RULES.get(VENUE_RULE.get(venue))

def shared_region(venue):
    key=VENUE_RULE.get(venue)
    return RULES[key].get("region",key) if key else None

def general_class(venue, when, amount, *, unit, cycle=None, age=None):
    """Reference classification from an explicit adjusted general-class amount.
    Unknown inputs, annual validity or missing cycle -> no inference.
    This function does not establish actual eligibility or a published race class.
    """
    rule=rule_for(venue,when)
    if not rule or unit!=rule["unit"] or type(amount) is not int or amount<0:
        return None
    key=VENUE_RULE[venue]
    # Hyogo document warns the January 2027 thresholds may change.
    if key=="hyogo" and when>=date(2027,1,1):
        return None
    if key=="banei":
        if type(age) is not int or not 3<=age<=10:
            return None
        if age in (3,4) and amount<3400000:
            return "C1" if amount>=2200000 else "C2"
        return next(klass for minimum,klass in ((13000000,"OP"),(10000000,"A1"),(8500000,"A2"),
            (6700000,"B1"),(5500000,"B2"),(4300000,"B3"),(0,"B4")) if amount>=minimum)
    if key=="nankan":
        if type(age) is not int or age<3:
            return None
        # Official Q&A table, Jan–Jun / Jul–Dec. Do not infer
        # a 3-year-old's ungraded eligibility from the point total.
        col=min(age,8)-3
        upper=((2800,3400,4300,5000,5500,5900),(2000,2200,2500,3200,3700,4100),
               (1500,1700,1900,2200,2700,3000),(1100,1200,1400,1700,2000,2200),
               (700,800,1000,1300,1600,1800),(None,500,700,1000,1300,1500),
               (None,200,400,700,1000,1200),(None,20,80,160,240,240))
        lower=((3000,3600,4400,5200,5700,5900),(2200,2300,2600,3400,3900,4100),
               (1700,1800,2000,2500,2900,3000),(1200,1300,1500,1800,2100,2200),
               (800,900,1100,1400,1700,1800),(500,600,800,1100,1400,1500),
               (200,300,500,800,1100,1200),(None,20,80,160,240,240))
        table=upper if when.month<=6 else lower
        return next((klass for klass,limits in zip(("A1","A2","B1","B2","B3","C1","C2","C3"),table)
                     if limits[col] is not None and amount>=limits[col]),None)
    for minimum,klass in rule.get("bands",()):
        if amount>=minimum:
            return klass
    if key=="kochi" and type(cycle) is int and 1<=cycle<=29:
        return "C3下" if amount <= (2000000 if cycle<=9 else 1800000) else "C3上"
    return None

def evidence_for(venue,when):
    rule=rule_for(venue,when)
    if not rule:
        return None
    return dict(version=VERSION,region=shared_region(venue),unit=rule["unit"],basis=rule["basis"],
                note=rule["note"],source=rule["source"])
