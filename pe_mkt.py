"""台股上市大盤本益比、股價淨值比(自算,月底):Σ市值 ÷ Σ(市值 ÷ 個股本益比或淨值比),只用大於 0 的公司
來源:證交所 BWIBBU_d(個股本益比,2005/9 起)、MI_QFIIS(發行股數);收盤價用 data/stk
輸出 data/mkt_pe.csv:date,pe,n(納入家數),cap(兆元),pb(股價淨值比)
用法:python pe_mkt.py          補齊所有月底(第一次約 40 分鐘)
      python pe_mkt.py --daily  網站每天跑:只補最新月底與最新一天
"""
import csv, gzip, json, os, re, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0"}
PATH = "data/mkt_pe.csv"
FROM = date(2005, 9, 1)


# 2005/9~2026/12 月底股價淨值比(證交所 BWIBBU_d、MI_QFIIS,2026-12-28 逐月抓回來算,同一批算出的本益比和 mkt_pe.csv 一致)
PB_SEED = "050930:1.723,051031:1.61,051130:1.672,051230:1.777,060125:1.772,060227:1.785,060331:1.786,060428:1.895,060530:1.702,060630:1.665,060731:1.597,060831:1.682,060929:1.777,061031:1.771,061130:1.902,061229:1.97,070131:1.935,070227:1.989,070330:1.974,070430:1.835,070531:1.89,070629:2.064,070731:2.173,070831:2.128,071031:2.182,071130:1.947,071231:1.959,080131:1.714,080229:1.914,080331:1.937,080430:1.95,080530:1.85,080630:1.637,080731:1.522,080829:1.642,080930:1.363,081031:1.145,081128:1.055,081231:1.086,090121:1.003,090227:1.074,090331:1.226,090430:1.421,090527:1.632,090630:1.52,090731:1.665,090831:1.651,090930:1.822,091030:1.717,091130:1.753,091231:1.899,100129:1.8,100226:1.725,100331:1.848,100430:1.74,100531:1.61,100630:1.584,100730:1.679,100831:1.713,100930:1.859,101029:1.808,101130:1.805,101231:1.946,110128:1.982,110225:1.877,110331:1.877,110429:1.89,110531:1.865,110630:1.796,110729:1.8,110831:1.704,110930:1.577,111031:1.638,111130:1.503,111230:1.54,120131:1.642,120229:1.775,120330:1.691,120430:1.579,120531:1.519,120629:1.52,120731:1.516,120831:1.612,120928:1.689,121031:1.543,121130:1.609,121228:1.638,130131:1.676,130227:1.685,130329:1.675,130430:1.702,130531:1.694,130628:1.656,130731:1.655,130830:1.652,130930:1.69,131031:1.743,131129:1.722,131231:1.763,140127:1.739,140227:1.767,140331:1.765,140430:1.737,140530:1.715,140630:1.774,140731:1.759,140829:1.781,140930:1.694,141031:1.694,141128:1.713,141231:1.738,150130:1.747,150226:1.78,150331:1.699,150430:1.738,150529:1.68,150630:1.616,150731:1.503,150831:1.473,150930:1.468,151030:1.532,151130:1.471,151231:1.48,160226:1.485,160331:1.515,160429:1.451,160531:1.453,160630:1.475,160729:1.531,160831:1.604,160930:1.614,161031:1.633,161130:1.604,161230:1.607,170124:1.64,170224:1.679,170331:1.657,170428:1.668,170531:1.67,170630:1.728,170731:1.736,170831:1.812,170930:1.778,171031:1.845,171130:1.746,180131:1.836,180227:1.775,180331:1.751,180430:1.705,180531:1.682,180629:1.685,180731:1.71,180831:1.756,180928:1.749,181031:1.57,181130:1.539,181228:1.515,190130:1.546,190227:1.607,190329:1.651,190430:1.705,190531:1.556,190628:1.592,190731:1.603,190830:1.629,190927:1.662,191031:1.74,191129:1.737,191231:1.815,200131:1.738,200227:1.704,200331:1.447,200430:1.637,200529:1.69,200630:1.794,200731:1.952,200831:1.917,200930:1.902,201030:1.905,201130:2.025,201231:2.178,210129:2.239,210226:2.339,210331:2.299,210531:2.327,210630:2.421,210730:2.354,210831:2.341,210930:2.257,211029:2.25,211130:2.278,211230:2.394,220126:2.326,220225:2.296,220331:2.222,220429:2.079,220531:2.081,220630:1.84,220729:1.858,220831:1.992,220930:1.82,221031:1.725,221130:1.907,221230:1.812,230131:1.956,230224:1.961,230331:1.958,230428:1.921,230531:2.022,230630:2.065,230731:2.094,230831:2.04,230928:2.006,231031:1.957,231130:2.075,231229:2.136,240131:2.134,240229:2.25,240329:2.365,240430:2.374,240531:2.398,240628:2.61,240731:2.514,240830:2.485,240930:2.475,241030:2.538,241129:2.422,241231:2.505,250122:2.56,250227:2.476,250331:2.197,250430:2.147,250529:2.244,250630:2.338,250731:2.489,250829:2.729,250930:2.918,251031:3.175,251128:2.93,251231:3.063,260130:3.389,260226:3.677,260331:3.163,260430:3.871,260529:4.303,260630:4.435,260731:4.128,260831:4.056,260930:4.196,261030:3.931,261130:3.401,261224:3.145"


def _get(url, tries=3):
    for k in range(tries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "ignore"))
        except Exception as e:
            err = e; time.sleep(8 * (k + 1))
    raise RuntimeError(err)


def _num(v):
    try: return float(str(v).replace(",", "").strip())
    except Exception: return None


def _tables(js):
    t = [(x.get("fields"), x.get("data")) for x in js.get("tables", []) if isinstance(x, dict)]
    if js.get("fields"): t.append((js.get("fields"), js.get("data")))
    return [(f, d) for f, d in t if f and d]


def _col(f, k):
    for i, x in enumerate(f):
        if k in re.sub(r"\s", "", str(x)): return i
    return None


def _ok(c):
    c = str(c).strip(); return len(c) == 4 and c.isdigit() and not c.startswith("0")


def day_pe(d, close):
    js = _get(f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={d:%Y%m%d}&selectType=ALL&response=json")
    pe = {}
    for f, rows in _tables(js):
        ic, ip, icl, ib = _col(f, "代號"), _col(f, "本益比"), _col(f, "收盤價"), _col(f, "淨值比")
        if ic is None or ip is None: continue
        for r in rows:
            if _ok(r[ic]):
                p = _num(r[ip]); c = _num(r[icl]) if icl is not None else None
                pe[str(r[ic]).strip()] = (p, c, _num(r[ib]) if ib is not None else None)
    time.sleep(3.5)
    js = _get(f"https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json")
    sh = {}
    for f, rows in _tables(js):
        ic, ish = _col(f, "代號"), _col(f, "發行股數")
        if ic is None or ish is None: continue
        for r in rows:
            if _ok(r[ic]): sh[str(r[ic]).strip()] = _num(r[ish])
    time.sleep(3.5)
    cap = earn = capb = book = 0.0; n = 0; capall = 0.0
    for c, (p, cl, b) in pe.items():
        px = close.get(c) or cl; s = sh.get(c)
        if not px or not s: continue
        mv = px * s; capall += mv
        if p and p > 0:
            cap += mv; earn += mv / p; n += 1
        if b and b > 0:
            capb += mv; book += mv / b
    if not n or not earn: return None
    return dict(date=d.isoformat(), pe=round(cap / earn, 2), n=n, cap=round(capall / 1e12, 2), pb=round(capb / book, 3) if book else "")


_YC = {}


def closes(d):
    """data/stk 該年檔案讀一次快取:{日期: {代號: 收盤}}(只留月底附近用到的日子也行,這裡全留)"""
    if d.year not in _YC:
        _YC.clear(); m = {}
        p = f"data/stk/{d.year}.csv.gz"
        if os.path.exists(p):
            with gzip.open(p, "rt", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["code"][0] == "T": m.setdefault(r["date"], {})[r["code"][1:]] = _num(r["c"])
        _YC[d.year] = m
    return _YC[d.year].get(d.isoformat(), {})


def _days():
    ds = [date.fromisoformat(r["Date"][:10]) for r in csv.DictReader(open("data/taiex.csv", encoding="utf-8"))]
    return [d for d in ds if d >= FROM]


def month_ends():
    ds = _days()
    out = [d for i, d in enumerate(ds) if i + 1 == len(ds) or ds[i + 1].month != d.month]
    return out


def load():
    rows = {r["date"]: r for r in csv.DictReader(open(PATH, encoding="utf-8"))} if os.path.exists(PATH) else {}
    sd = dict(x.split(":") for x in PB_SEED.split(",") if x)
    for k, r in rows.items():                               # 舊檔沒有淨值比:用先抓好的歷史補上
        r.pop(None, None)
        if not r.get("pb"): r["pb"] = sd.get(k.replace("-", "")[2:], "")
    return rows


def save(rows):
    os.makedirs("data", exist_ok=True)
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "pe", "n", "cap", "pb"], extrasaction="ignore"); w.writeheader()
        for k in sorted(rows): w.writerow(rows[k])


def run(daily=False, budget=3000):
    t0 = time.time(); rows = load()
    todo = month_ends()
    if daily: todo = todo[-2:]
    todo = [d for d in todo if d.isoformat() not in rows or not rows[d.isoformat()].get("pb") or (d == todo[-1] and not daily)]
    if daily and todo and todo[-1] == month_ends()[-1]:      # 當天資料證交所晚上才公布:抓不到就往前找最近 3 個交易日
        have = max(rows) if rows else ""
        new = [d for d in _days()[-4:][::-1] if d.isoformat() > have]
        todo = todo[:-1]
        for d in new:
            if time.time() - t0 > budget: break
            try:
                r = day_pe(d, closes(d))
                if r and r.get("pb"): rows[d.isoformat()] = r; print(d, r["pe"], r.get("pb"), r["n"]); break
            except Exception as e:
                print("⚠", d, e)
    for d in todo:
        if time.time() - t0 > budget: break
        try:
            r = day_pe(d, closes(d))
            if r: rows[d.isoformat()] = r; print(d, r["pe"], r.get("pb"), r["n"])
        except Exception as e:
            print("⚠", d, e)
    last = {}                                               # KEEP1:同一個月只留最新一天(月中先記的那天,月底要換掉)
    for k in sorted(rows): last[k[:7]] = k
    rows = {k: rows[k] for k in sorted(last.values())}
    save(rows)
    print("大盤本益比:共", len(rows), "個月")


# ================= 網頁卡片:本益比 / 淨值比 位置圖 + 河流圖 =================
RV_COL = ["#cfe9d6", "#e6f3dc", "#fdf3cf", "#fbdfc4", "#f6c6bf"]
RV_NM = ["最低 20%", "20~40%", "40~60%", "60~80%", "最高 20%"]
BT_H = ["筆數", "12 個月後平均", "勝率", "賺賠比", "最差一成", "2015 以前", "2016 起"]
BT_PE = [("全部", "181", "+12.5%", "69%", "2.3", "−13%", "+0.8%", "+18.8%"), ("最低 20%", "28", "+13.6%", "89%", "2.5", "+2%", "+9.5%", "+15.2%"), ("20~40%", "20", "−0.8%", "35%", "1.6", "−13%", "−3.4%", "+0.6%"),
         ("40~60%", "37", "−0.4%", "38%", "1.6", "−19%", "−10.5%", "+7.3%"), ("60~80%", "42", "+13.9%", "69%", "2.6", "−14%", "+3.0%", "+25.8%"), ("<b>最高 20%</b>", "55", "<b>+23.9%</b>", "<b>91%</b>", "3.6", "0%", "+9.5%", "+27.5%")]
BT_PB = [("全部", "181", "+12.4%", "69%", "2.3", "−13%", "+0.8%", "+18.8%"), ("<b>最低 20%</b>", "26", "<b>+14.7%</b>", "<b>100%</b>", "沒虧過", "+7%", "+10.2%", "+19.9%"), ("20~40%", "28", "+10.2%", "79%", "2.4", "−5%", "+5.2%", "+15.1%"),
         ("40~60%", "34", "+3.9%", "56%", "1.6", "−12%", "−0.7%", "+13.5%"), ("60~80%", "27", "+2.3%", "41%", "2.1", "−15%", "−9.5%", "+10.4%"), ("最高 20%", "66", "+21.1%", "71%", "2.7", "−15%", "−20.0%(只有 2 筆)", "+22.4%")]
_LIM = "<b>限制</b>:月資料 181 筆、每筆看 12 個月,相鄰月份高度重疊;扣成本 0.47%。買賣還是看估值燈與 6/6。歷史統計/回測,不是投資建議。"
NT_PE = ("<div class=fcnt><b>怎麼看</b>:大盤本益比「高 = 貴、該賣」不成立。本益比用過去 12 個月獲利算,景氣谷底時獲利掉很多、本益比被撐高(例如 2009、2023),之後常是起漲;獲利高峰時本益比反而看起來低。"
         "<b>要注意</b>:① 門檻每月重算;② 月資料,不能抓短線;③ 這次的高本益比若是股價下跌造成、不是獲利谷底,準不準要打問號;④ 40~60% 那組前後段差很多。" + _LIM + "</div>")
NT_PB = ("<div class=fcnt><b>怎麼看</b>:淨值比<b>低的時候比較準</b>。落在當時歷史最低 20% 的 26 個月(2011~12、2015~16、2018 底~2019、2020/3),12 個月後全部上漲,前後兩段都成立。"
         "<b>高的時候不準</b>:2020 年後淨值比幾乎一直在最高 20%,指數照樣漲,所以「高 = 該賣」不成立;但最差一成 −15%,跌起來也比較痛。淨值比不受單年獲利大起大落影響,和本益比一起看比較完整。" + _LIM + "</div>")
_RVN = "<div class=fcnt><b>怎麼看</b>:虛線是加權指數,落在哪條河道就是現在的位置;每條河道 = 當時每 1 倍{0}對應的點數 × 歷史分位的倍數。座標用對數,早年才看得清楚。<br><b>要注意</b>:河道的倍數是用 2005 年到現在的全部資料算的,屬於事後來看,當時不會知道;回測請看「{1}」分頁(只用當時以前的資料)。{2}</div>"
NT_RV = {"pe": _RVN.format("本益比", "📊 本益比", "本益比河道會跟著獲利上下跳,河道突然變寬或變窄是獲利變了,不是股價變了。"),
         "pb": _RVN.format("淨值比", "📊 淨值比", "淨值通常慢慢長大,所以河道比本益比平穩;站在最上面那條不代表馬上會跌。")}


def _pos(v):
    import numpy as np, pandas as pd
    return pd.Series([(v.iloc[:i + 1] <= v.iloc[i]).mean() if i >= 59 else np.nan for i in range(len(v))], index=v.index)


def _pos_svg(v, p, px, hv, name, col, nd):
    """倍數走勢 + 當時歷史最高 20% 的月份標淡紅"""
    import numpy as np
    W, H, L, R, T, B = 760, 200, 40, 76, 8, 20; n = len(v); q80, q50 = float(np.percentile(v, 80)), float(np.percentile(v, 50))
    lo, hi = float(v.min()) * .93, float(v.max()) * 1.05
    X = lambda i: L + i * (W - L - R) / (n - 1); Y = lambda a: T + (hi - a) / (hi - lo) * (H - T - B)
    st = next(x for x in (.25, .5, 1, 2, 5, 10) if (hi - lo) / x <= 7); g = ""; a = np.ceil(lo / st) * st
    while a < hi:
        g += f"<line x1='{L}' x2='{W - R}' y1='{Y(a):.1f}' y2='{Y(a):.1f}' stroke='#eee'/><text x='{L - 4}' y='{Y(a) + 3:.1f}' font-size='10' fill='#999' text-anchor='end'>{a:g}倍</text>"; a += st
    bw = (W - L - R) / (n - 1)
    for i, q in enumerate(p):
        if q == q and q >= .8:
            g += f"<rect x='{X(i) - bw / 2:.1f}' y='{T}' width='{bw + .3:.1f}' height='{H - T - B}' fill='rgba(192,57,43,.06)'/><rect x='{X(i) - bw / 2:.1f}' y='{H - B - 4}' width='{bw + .3:.1f}' height='4' fill='rgba(192,57,43,.55)'/>"
    g += _yrs(v.index, X, H)
    for a, c, t in ((q50, "#888", "中位"), (q80, "#c0392b", "80%")):
        g += f"<line x1='{L}' x2='{W - R}' y1='{Y(a):.1f}' y2='{Y(a):.1f}' stroke='{c}' stroke-dasharray='4 3'/><text x='{W - R + 4}' y='{Y(a) + 3:.1f}' font-size='10.5' fill='{c}' font-weight='700'>{t} {a:.{nd}f}倍</text>"
    lp = np.log(px.to_numpy()); Z = lambda i: T + 6 + (lp.max() - lp[i]) / (lp.max() - lp.min()) * (H - T - B - 18)      # 加權指數:對數比例,自己的上下範圍
    g += "<polyline fill='none' stroke='#8a94a6' stroke-width='1.4' stroke-dasharray='4 3' points='" + " ".join(f"{X(i):.1f},{Z(i):.1f}" for i in range(n)) + "'/>"
    g += f"<polyline fill='none' stroke='{col}' stroke-width='1.6' points='" + " ".join(f"{X(i):.1f},{Y(a):.1f}" for i, a in enumerate(v)) + f"'/><circle cx='{X(n - 1):.1f}' cy='{Y(v.iloc[-1]):.1f}' r='3.5' fill='{col}'/>"
    tip = [f"{d:%Y/%m}\n{name} {a:.{nd}f} 倍・加權 {c:,.0f}" + (f"\n當時歷史位置 {q:.0%}" + ("・最高 20%" if q >= .8 else "・最低 20%" if q <= .2 else "") if q == q else "\n(資料未滿 5 年,不算位置)") for d, a, q, c in zip(v.index, v, p, px)]
    return f"<svg viewBox='0 0 {W} {H}' style='width:100%;height:auto;display:block'{hv(X(0), X(n - 1), W, tip)}>{g}</svg>"


def _yrs(ix, X, H):
    return "".join(f"<text x='{X(i):.1f}' y='{H - 6}' font-size='10' fill='#999' text-anchor='middle'>{d.year}</text>" for i, d in enumerate(ix) if d.month == 1 and d.year % 3 == 0)


def _river_svg(v, px, hv, name, nd):
    """河流圖:每 1 倍對應的指數 × 歷史 20/40/60/80 分位的倍數;對數座標(不然早年會擠成一條線)"""
    import numpy as np
    W, H, L, R, T, B = 760, 300, 44, 104, 8, 20; n = len(v); u = (px / v).to_numpy(); pv = px.to_numpy()
    M = [float(v.min())] + [float(np.percentile(v, q)) for q in (20, 40, 60, 80)] + [float(v.max())]
    lo, hi = np.log(min((u * M[0]).min(), pv.min()) * .95), np.log(max((u * M[-1]).max(), pv.max()) * 1.05)
    X = lambda i: L + i * (W - L - R) / (n - 1); Y = lambda a: T + (hi - np.log(a)) / (hi - lo) * (H - T - B); g = ""
    for k in range(5):
        a, b = u * M[k + 1], u * M[k]
        g += f"<polygon fill='{RV_COL[k]}' points='" + " ".join(f"{X(i):.1f},{Y(q):.1f}" for i, q in enumerate(a)) + " " + " ".join(f"{X(i):.1f},{Y(b[i]):.1f}" for i in range(n - 1, -1, -1)) + "'/>"
    for a in (3000, 5000, 10000, 20000, 30000, 50000, 80000):
        if lo < np.log(a) < hi: g += f"<line x1='{L}' x2='{W - R}' y1='{Y(a):.1f}' y2='{Y(a):.1f}' stroke='rgba(0,0,0,.09)'/><text x='{L - 4}' y='{Y(a) + 3:.1f}' font-size='10' fill='#999' text-anchor='end'>{a / 1000:g}k</text>"
    ys = [Y(u[-1] * a) for a in M]
    for i in range(4, -1, -1): ys[i] = max(ys[i], ys[i + 1] + 12)
    for a, y, c in zip(M, ys, ("#1f7a3d", "#4c8a3a", "#8a7a1c", "#a8621c", "#b3402f", "#8e2a1f")):
        g += f"<text x='{W - R + 5}' y='{y + 3:.1f}' font-size='10.5' fill='{c}' font-weight='700'>{a:.{nd}f}倍 {u[-1] * a:,.0f}</text>"
    g += _yrs(v.index, X, H) + "<polyline fill='none' stroke='#1a3f7a' stroke-width='1.9' stroke-dasharray='6 3' points='" + " ".join(f"{X(i):.1f},{Y(a):.1f}" for i, a in enumerate(pv)) + f"'/><circle cx='{X(n - 1):.1f}' cy='{Y(pv[-1]):.1f}' r='4' fill='#1a3f7a' stroke='#fff'/>"
    z = lambda a: RV_NM[sum(a > q for q in M[1:5])]
    tip = [f"{d:%Y/%m}\n加權 {a:,.0f}\n{name} {b:.{nd}f} 倍({z(b)})\n中間({M[2]:.{nd}f}~{M[3]:.{nd}f} 倍)= {c * M[2]:,.0f}~{c * M[3]:,.0f}" for d, a, b, c in zip(v.index, pv, v, u)]
    tb = "".join(f"<tr><td class=fcn>{RV_NM[k]}</td><td data-l='倍數'>{M[k]:.{nd}f}~{M[k + 1]:.{nd}f} 倍</td><td data-l='現在對應的指數'>{u[-1] * M[k]:,.0f}~{u[-1] * M[k + 1]:,.0f}</td><td data-l=''>{'<b>◀ 現在在這</b>' if z(float(v.iloc[-1])) == RV_NM[k] else ''}</td></tr>" for k in range(4, -1, -1))
    return (f"<svg viewBox='0 0 {W} {H}' style='width:100%;height:auto;display:block'{hv(X(0), X(n - 1), W, tip)}>{g}</svg>"
            "<div class=fclg>" + "".join(f"<span><i style='background:{c}'></i>{t}</span>" for c, t in zip(RV_COL, RV_NM)) + "<span><b style='color:#1a3f7a'>┅ 加權指數</b></span></div>"
            f"<table class=fct><tr><th>河道</th><th>{name}</th><th>現在對應的指數</th><th></th></tr>{tb}</table>")


def _bt(rows, name):
    return (f"<table class=fct><tr><th>當月{name}位置</th>" + "".join(f"<th>{h}</th>" for h in BT_H) + "</tr>"
            + "".join("<tr>" + "".join(f"<td class=fcn>{x}</td>" if i == 0 else f"<td data-l='{BT_H[i - 1]}'>{x}</td>" for i, x in enumerate(q)) + "</tr>" for q in rows) + "</table>")


def card(px, hv):
    """→ (本益比 Series, 整張卡片 HTML);px = 加權指數每日收盤。淨值比沒資料時只出本益比"""
    import numpy as np, pandas as pd
    D = pd.DataFrame(load().values()); D["date"] = pd.to_datetime(D["date"]); D = D.set_index("date").sort_index()
    out, S = {}, []
    for k, nm, nd, col, bt, nt in (("pe", "本益比", 1, "#6a3fb5", BT_PE, NT_PE), ("pb", "淨值比", 2, "#0f7f8c", BT_PB, NT_PB)):
        v = pd.to_numeric(D[k], errors="coerce").dropna() if k in D else pd.Series(dtype=float)
        if len(v) < 61: continue
        p = _pos(v); q = float(p.iloc[-1]); run = 0
        for a in p.iloc[::-1]:
            if a == a and a >= .8: run += 1
            else: break
        tag = f"最高 20%・連 {run} 個月" if q >= .8 else "偏高" if q >= .6 else "中間" if q >= .4 else "偏低" if q > .2 else "最低 20%"
        S.append(f"{nm} <b>{v.iloc[-1]:.{nd}f} 倍</b>・歷史 <b>{q:.0%}</b>・{tag}")
        c = px.reindex(v.index.union(px.index)).ffill().reindex(v.index)
        out[k + "0"] = ("📊 " + nm, _pos_svg(v, p, c, hv, nm, col, nd) + f"<div style='font-size:11.5px;color:#666'><b style='color:{col}'>━ {nm}</b>　<b style='color:#7a8496'>┅ 加權指數</b>(對數比例,看走勢用,數字滑過去看)<br><span style='display:inline-block;width:14px;height:4px;background:rgba(192,57,43,.55);vertical-align:2px'></span> 淡紅底 + 圖底紅條 = {nm}在當時歷史「最高 20%」的月份(百分位只用當時以前的資料,前 5 年不算)</div>" + _bt(bt, nm) + nt)
        out[k + "1"] = ("🌊 " + nm + "河流圖", _river_svg(v, c, hv, nm, nd) + NT_RV[k])
    ks = [k for k in ("pe0", "pb0", "pe1", "pb1") if k in out]
    js = "var b=event.target.closest('button');if(b){var r=this.parentNode;[].forEach.call(this.children,function(x){x.className=x==b?'on':''});[].forEach.call(r.querySelectorAll('[data-pv]'),function(x){x.style.display=x.dataset.pv==b.dataset.k?'':'none'})}"
    return ("<style>.pvt{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 4px}.pvt button{border:1.5px solid #c9b8ec;background:#fff;color:#5a32a3;border-radius:999px;padding:4px 12px;font-size:13px;font-weight:700;cursor:pointer}.pvt .on{background:#6a3fb5;color:#fff;border-color:#6a3fb5}</style>"
            "<details id=pecard class=fcb style='margin:0 0 8px;border-color:#6a3fb5'><summary>📐 <b>大盤本益比・淨值比</b><small>(月底,2005 年起)</small>" + "".join(f"<span>{x}</span>" for x in S) + "<span class=fca>▾</span></summary>"
            f"<div><div class=pvt onclick=\"{js}\">" + "".join(f"<button type=button data-k={k}{' class=on' if i == 0 else ''}>{out[k][0]}</button>" for i, k in enumerate(ks)) + "</div>"
            + "".join(f"<div data-pv={k}{'' if i == 0 else ' style=display:none'}>{out[k][1]}</div>" for i, k in enumerate(ks)) + "</div></details>")


if __name__ == "__main__":
    run(daily="--daily" in sys.argv)
