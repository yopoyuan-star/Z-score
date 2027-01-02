"""③ 買回條件三:落底組合第 1~7 名任一成立(2027 年起的 6/6 轉出適用;之前的轉出照舊用止跌燈 ≥3 盞)
2027/01 回測 2007~2026(只換這 1/3 的條件):年化 19.4% → 19.6%,最大回撤都是 −17.7%;8 次已完成的轉出 6 次相同,2018、2022 較好
名次和組合與 build.py 的 _RK 前 7 名相同"""
import json, os
import pvdiv

import pandas as pd

START = pd.Timestamp("2027-01-01")       # 這天(含)以後的 6/6 轉出才用組合
RK7 = ("止跌燈+廣度回升+外資", "止跌燈+共振+廣度回升+外資", "廣度回升+外資", "共振+廣度回升+外資", "共振+廣度回升", "止跌燈+外資", "止跌燈+共振+廣度回升")


def first(ix, hist, on, ex):
    """轉出日 ex 之後,第 1~7 名第一次「開始成立」的 (日期, 名次);沒有回傳 (None, None)。
    ix = 交易日;hist = 四個燈到上次更新為止亮的區間(data/tri3.json);on = 今天四個燈的狀態"""
    ix = [x for x in ix if x >= pd.Timestamp("2021-12-01")]
    iv = {k: [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in v] for k, v in hist.items()}
    lit = {k: [any(a <= x <= b for a, b in iv.get(k, [])) for x in ix[:-1]] + [bool(on[k])] for k in on}
    z = [[all(lit[p][i] for p in r.split("+")) for i in range(len(ix))] for r in RK7]
    for i in range(1, len(ix)):
        if ex is None or ix[i] <= ex: continue
        r = [k + 1 for k, q in enumerate(z) if q[i] and not q[i - 1]]
        if r: return ix[i], min(r)
    return None, None


def now(on):
    """今天成立的最好名次;都沒有 = None"""
    return next((k + 1 for k, r in enumerate(RK7) if all(on[p] for p in r.split("+"))), None)


def hist():
    p = "data/tri3.json"
    return (json.load(open(p, encoding="utf-8")).get("hist") or {}) if os.path.exists(p) else {}


E20 = {"2008-07-25": [11], "2008-12-12": [11], "2008-12-17": [6, 9, 10], "2009-03-19": [8], "2009-03-27": [5, 7, 9], "2011-09-16": [11], "2011-10-13": [6, 9, 10], "2012-02-02": [8], "2015-08-31": [6], "2015-09-11": [9, 10, 11], "2015-10-01": [5, 7, 8], "2016-01-20": [11], "2016-02-18": [6], "2016-02-19": [9, 10], "2018-11-13": [5], "2019-01-04": [11], "2020-04-07": [6], "2020-04-08": [1, 3, 8], "2020-04-24": [2, 4, 5, 7, 9, 10, 11]}

H20 = {"止跌燈": [["2008-12-17", "2009-01-14"], ["2009-03-18", "2009-06-11"], ["2011-10-13", "2011-10-14"], ["2011-10-28", "2011-11-28"], ["2012-02-02", "2012-02-24"], ["2015-08-31", "2015-10-22"], ["2016-02-18", "2016-03-08"], ["2020-04-07", "2020-05-11"]], "共振": [["2008-02-15", "2008-03-14"], ["2008-07-25", "2008-08-22"], ["2008-12-12", "2009-01-10"], ["2009-01-16", "2009-02-20"], ["2009-03-27", "2009-04-23"], ["2011-09-16", "2011-10-14"], ["2011-10-28", "2011-11-24"], ["2014-10-24", "2014-11-20"], ["2015-09-11", "2015-10-13"], ["2015-12-25", "2016-01-22"], ["2016-02-19", "2016-03-18"], ["2018-11-02", "2018-11-29"], ["2019-01-04", "2019-02-11"], ["2020-04-24", "2020-05-22"]], "廣度回升": [["2007-12-27", "2008-01-24"], ["2009-03-19", "2009-04-15"], ["2012-01-31", "2012-02-24"], ["2015-10-01", "2015-10-29"], ["2018-11-13", "2018-12-10"], ["2020-04-08", "2020-05-06"]], "外資": [["2006-08-02", "2006-09-01"], ["2008-07-15", "2009-02-05"], ["2011-08-09", "2011-11-24"], ["2012-06-08", "2012-08-31"], ["2015-08-21", "2015-09-24"], ["2016-01-20", "2016-03-09"], ["2018-05-04", "2018-06-06"], ["2018-12-25", "2019-01-23"], ["2020-03-11", "2020-07-03"]]}
ALL = RK7 + ("止跌燈+廣度回升", "止跌燈+共振", "止跌燈+共振+外資", "共振+外資")      # 11 種,順序 = 名次(同 build.py 的 _RK)
NM = ("止跌燈", "共振", "廣度回升", "外資")


def events():
    """{日期: (亮的燈, 當天成立的名次)},只留最佳名次 ≤7 的。日期 = 有新組合成立那天(和落底組合走勢圖同一份):2021/11 以前 = 回測重算;之後 = data/tri3.json 每天累加。K 線大圖標記用
    2 個燈 = 1 種、3 個燈 = 4 種、4 個燈 = 11 種組合同時成立"""
    p = "data/tri3.json"; e = list(E20); q = {}
    if os.path.exists(p): q = json.load(open(p, encoding="utf-8")); e += list(q.get("ev5") or {})
    v = q.get("hist") or {}; iv = {k: [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in H20.get(k, []) + v.get(k, [])] for k in NM}; o = {}; lp = None
    for d in sorted(set(map(pd.Timestamp, e))):
        on = [k for k in NM if any(a <= d <= b for a, b in iv[k])]; rk = [n + 1 for n, c in enumerate(ALL) if all(x in on for x in c.split("+"))]
        if not rk or rk[0] > 7: continue
        if lp and (d - lp[0]).days <= 30 and set(rk) <= lp[1]: continue      # 剛成立過、燈變少而已 → 不重複標
        lp = (d, set(rk)); o[d] = (on, rk)
    return o


def recent(ix, i, n=60):
    """第 i 天往前 n 個交易日內,落底組合第 1~7 名有沒有亮過(和回測同一種算法:亮著就算)→ 最近一次成立日;沒有 = None"""
    v = hist(); iv = {k: [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in H20.get(k, []) + v.get(k, [])] for k in NM}
    for d in ix[max(0, i - n):i + 1]:
        on = {k for k in NM if any(a <= d <= b for a, b in iv[k])}
        if any(set(r.split("+")) <= on for r in RK7): return max((x for x in events() if x <= ix[i]), default=d)
    return None


def after(c, i):
    """第 i 天之後加權的漲跌文字、半年內最多再跌 %"""
    p = float(c.iloc[i])
    q = [(t, (float(c.iloc[i + n]) / p - 1) * 100) for t, n in (("3 個月", 63), ("6 個月", 126), ("1 年", 252)) if i + n < len(c)]
    af = "・".join(f"{t} <b style='color:{'#c0392b' if x >= 0 else '#1e7d45'}'>{x:+.1f}%</b>" for t, x in q) or "還沒滿 3 個月"
    return af, (float(c.iloc[i:i + 127].min()) / p - 1) * 100


def hi_detail(d, h, c):
    """點「高檔確認」標籤出現的細項。h = (6/6 出場日, 當天站上年線 %, 近 120 日最高 %, 出場後先跌破年線日或 None);c = 加權收盤"""
    i = int(c.index.searchsorted(d)); af, lo = after(c, i); ex, p, q, br = h
    return (f"<div class=kcr><b>{d:%Y/%m/%d}</b> 加權 <b>{float(c.iloc[i]):,.0f}</b>・<b style='color:#00873a'>高檔確認</b>,三個條件都成立<br>① 6/6 已出場({ex:%Y/%m/%d})"
            f"<br>② 出場後第一次背離:收盤創 60 日新高,站上年線的股票 {p:.1f}%,比 120 日最高 {q:.1f}% 少 {q - p:.1f} 點(要 ≥15)<br>③ 還沒出現 ▲廣度回升<br>{pvdiv.txt(d, '💡 ')}{'<br>' if pvdiv.gap(d) is not None else ''}"
            + (f"→ 這輪 {br:%Y/%m/%d} 先跌破年線,那時就買反1 了" if br is not None else "→ 隔天買反1")
            + f"<br>之後 {af}・{'半年內' if i + 126 < len(c) else '到目前'}最多再跌 <b>{abs(lo):.1f}%</b></div>")


def detail(d, on, rk, c):
    """點圓圈出現的細項(和落底組合走勢圖同樣算法)。c = 加權收盤"""
    i = int(c.index.searchsorted(d)); p = float(c.iloc[i]); col = "#d62828" if rk[0] <= 4 else "#e07b00"
    af, lo = after(c, i)
    st = "★★ " if len(rk) == 11 else "★ " if len(rk) >= 4 else ""
    rt = "1~11" if len(rk) == 11 else "、".join(map(str, rk))
    return (f"<div class=kcr><b>{d:%Y/%m/%d}</b> 加權 <b>{p:,.0f}</b>・{'、'.join(on)}<br><b style='color:{col}'><span style='color:#d99a00'>{st}</span>第 {rt} 名成立(共 {len(rk)} 種)</b>"
            f"<br>之後 {af}・{'半年內' if i + 126 < len(c) else '到目前'}最多再跌 <b>{abs(lo):.1f}%</b></div>")
