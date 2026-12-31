"""🛢 商品・航運位階:原油、黃金、白銀、BDI、SCFI 與航運股的 5 年位階、低檔/見頂標示(標頭按鈕 + 彈窗)
資料:Yahoo 期貨日線 → 月均(抓不到時用 GitHub datasets 的公開檔);BDI 用公開歷史檔 + data/cyc/bdi.csv;SCFI 用 data/cyc/scfi.csv(2026/12 起累積)
      航運股用 data/stk(還原股價)。月資料存 data/cmdty.csv,來源全失敗時照樣能顯示。
位階 = 目前價格在近 5 年(60 個月)最低~最高之間的位置(取對數),0 最低、100 最高。規則與回測見 BT(2026-12-27)。
"""
import csv, io, json, math, os, time, urllib.request
import html as _h
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
PATH = "data/cmdty.csv"
GH = "https://raw.githubusercontent.com/"
ITEMS = {"WTI": ("WTI 原油", "美元/桶", "CL=F", GH + "datasets/oil-prices/main/data/wti-daily.csv"),
         "BRENT": ("布蘭特原油", "美元/桶", "BZ=F", GH + "datasets/oil-prices/main/data/brent-daily.csv"),
         "GOLD": ("黃金", "美元/盎司", "GC=F", GH + "datasets/gold-prices/main/data/monthly-processed.csv"),
         "SILVER": ("白銀", "美元/盎司", "SI=F", GH + "datasets/silver-prices/main/data/monthly.csv"),
         "BDI": ("BDI 散裝運價", "點", None, GH + "yieldchaser/Shipping/main/data/indices/bdiy_historical.csv")}
STK = [("2603", "長榮", "貨櫃"), ("2609", "陽明", "貨櫃"), ("2615", "萬海", "貨櫃"), ("2606", "裕民", "散裝"), ("2637", "慧洋-KY", "散裝"), ("2605", "新興", "散裝"),
       ("5608", "四維航", "散裝"), ("2612", "中航", "散裝")]
# 回測(月資料,訊號次月買、抱 12 個月;同訊號 6 個月內不重複算;股票扣 0.47%):名稱, 筆數, 平均, 勝率, 賺賠比, 最差一成, 前段平均/勝率, 後段平均/勝率, 樣式
BT = [("商品(前段 ~2009、後段 2010~)", None),
      ("WTI 原油:全部(對照)", 444, 9.9, 55, 1.73, -30.3, "+12.4%・58%", "+6.6%・52%", ""), ("🟢 WTI 位階 20 以下", 11, 55.2, 82, 3.58, -2.9, "+41.5%・86%", "+79.1%・75%", "g"),
      ("黃金:全部(對照)", 575, 9.1, 59, 2.32, -13.7, "+8.6%・57%", "+9.9%・63%", ""), ("黃金 位階 20 以下", 20, 2.6, 50, 2.02, -9.7, "+2.2%・44%", "+4.2%・75%", ""),
      ("🟢 黃金 位階 80 以上還在漲", 42, 19.1, 79, 1.90, -13.3, "+20.8%・80%", "+16.5%・76%", "g"),
      ("白銀:全部(對照)", 575, 11.7, 49, 2.58, -24.2, "+10.8%・48%", "+13.3%・52%", ""), ("🟢 金銀比 80 以上買白銀", 21, 26.1, 76, 6.78, -6.8, "+10.2%・62%", "+35.8%・85%", "g"),
      ("航運股(前段 ~2018、後段 2019~)", None),
      ("貨櫃三雄:全部(對照)", 648, 51.1, 49, 5.79, -36.5, "+0.9%・43%", "+131.4%・59%", ""), ("🔴 貨櫃 見頂", 17, -18.1, 18, 0.88, -44.7, "−26.4%・0%", "−13.5%・27%", "r"),
      ("貨櫃 落底", 18, 180.4, 61, 19.12, -19.6, "+5.9%・50%", "+529.5%・83%", ""),
      ("散裝五檔:全部(對照)", 1009, 12.9, 46, 2.78, -26.9, "−3.3%・41%", "+36.0%・55%", ""), ("🔴 散裝 見頂", 27, -9.9, 30, 0.86, -35.1, "−5.6%・36%", "−14.6%・23%", "r"),
      ("散裝 落底", 26, 47.0, 50, 6.76, -24.5, "+3.8%・45%", "+190.8%・67%", ""), ("BDI 低檔時買散裝股", 54, -0.1, 46, 1.15, -24.5, "−0.1%・45%", "+0.5%・60%", "")]


def _get(u, t=40):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t).read().decode("utf-8", "ignore")


def _yahoo(sym):
    for host in ("query1", "query2"):
        try:
            r = json.loads(_get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=10y&interval=1d"))["chart"]["result"][0]
            s = pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s").normalize(), dtype=float).dropna()
            if len(s) > 500: return s[s > 0]
        except Exception as e:
            err = e
    print(f"商品 {sym} Yahoo 抓取失敗:", err)
    return None


def _open(u):
    d = pd.read_csv(io.StringIO(_get(u)))
    s = pd.Series(pd.to_numeric(d.iloc[:, 1], errors="coerce").values, index=pd.to_datetime(d.iloc[:, 0], errors="coerce"))
    return s[s.index.notna()].dropna()


def update():
    """回傳 {代碼: 月均 Series(月底為索引)}, {代碼: (最新日期, 最新值)}"""
    old = pd.read_csv(PATH, parse_dates=["date"]) if os.path.exists(PATH) else pd.DataFrame(columns=["date", "item", "value", "last", "last_date"])
    M, L = {}, {}
    for k, (nm, _u, y, gh) in ITEMS.items():
        s = _yahoo(y) if y else None
        if s is None:
            try: s = _open(gh)
            except Exception as e: print("商品", nm, "公開檔抓取失敗:", e)
        if k == "BDI":
            try:
                c = pd.read_csv("data/cyc/bdi.csv", parse_dates=["date"]).set_index("date").value.astype(float)
                s = c if s is None else pd.concat([s[~s.index.isin(c.index)], c]).sort_index()
            except Exception as e: print("BDI 累積檔:", e)
        o = old[old.item == k].set_index("date")
        if s is None or not len(s):
            if len(o): M[k] = o.value.astype(float); L[k] = (str(o.last_date.iloc[-1])[:10], float(o["last"].iloc[-1]))
            continue
        m = s.resample("ME").mean().dropna()
        if len(o): m = pd.concat([o.value.astype(float)[~o.index.isin(m.index)], m]).sort_index()
        M[k] = m[m.index >= m.index[-1] - pd.DateOffset(years=12)]; L[k] = (f"{s.index[-1]:%Y-%m-%d}", float(s.iloc[-1]))
    rows = [dict(date=f"{d:%Y-%m-%d}", item=k, value=round(v, 4), last=round(L[k][1], 4), last_date=L[k][0]) for k in M for d, v in M[k].items()]
    if rows: pd.DataFrame(rows).to_csv(PATH, index=False)
    return M, L


def stocks(years=12):
    """航運股還原股價(月底)與最新收盤"""
    y1 = datetime.now(TPE).year; want = {"T" + c for c, *_ in STK}; L = []
    for y in range(y1 - years, y1 + 1):
        f = f"data/stk/{y}.csv.gz"
        if os.path.exists(f):
            d = pd.read_csv(f, usecols=["date", "code", "c", "chg", "x"], dtype={"code": str}, low_memory=False); L.append(d[d.code.isin(want)])
    if not L: return {}, {}
    a = pd.concat(L); a["date"] = pd.to_datetime(a.date); M, P = {}, {}
    for c, *_ in STK:
        d = a[(a.code == "T" + c) & (a.c > 0)].drop_duplicates("date").set_index("date").sort_index()
        if len(d) < 250: continue
        r = (d.c / (d.c - d.chg) - 1).where(pd.to_numeric(d.x, errors="coerce").fillna(0) == 0, 0).fillna(0); r = r.where(r.abs() < .12, 0)      # 除權息日當天漲跌不計
        q = (1 + r).cumprod(); M[c] = (q / q.iloc[-1] * d.c.iloc[-1]).resample("ME").last().dropna(); P[c] = (f"{d.index[-1]:%Y-%m-%d}", float(d.c.iloc[-1]))
    return M, P


def feat(P):
    """位階(0~1)、是否站上前 3 個月均、見頂/落底月份(同訊號 6 個月內不重複)"""
    L = np.log(P); lo, hi = L.rolling(60, min_periods=36).min(), L.rolling(60, min_periods=36).max()
    pos = (L - lo) / (hi - lo); up = P > P.shift(1).rolling(3).mean()
    rl, rh = (pos <= .2).rolling(4).max() > 0, (pos >= .8).rolling(4).max() > 0
    tu, td = up & ~up.shift(1, fill_value=False), ~up & up.shift(1, fill_value=True)

    def first(m):
        o, l = [], -99
        for i, v in enumerate(m.values):
            if v and i - l >= 6: o.append(i); l = i
        return o
    return pos, up, first(rh & td & (pos >= .55)), first(rl & tu & (pos <= .45))


def _state(kind, P, ratio=None):
    pos, up, top, bot = feat(P); p, u, n = pos.iloc[-1] * 100, bool(up.iloc[-1]), len(P)
    ym = lambda i: f"{P.index[i]:%Y/%m}"
    t3 = "站上近 3 個月均" if u else "跌破近 3 個月均"
    if kind == "oil":
        z = ("g", "低檔,可留意", "過去位階 20 以下買進,一年後勝率 82%") if p <= 20 else ("n", "高檔", "油價抓高點不準,不當賣出訊號") if p >= 80 else ("n", "中間", "位階 20 以下才算低檔")
    elif kind == "gold":
        z = ("g", "強勢,順勢", "位階 80 以上還在漲,過去一年後勝率 79%") if p >= 80 and u else ("n", "轉弱", "高檔但跌破均價,順勢條件不成立") if p >= 80 else ("n", "低檔,但不是買點", "黃金便宜時買,過去比平常差") if p <= 20 else ("n", "中間", "位階 80 以上還在漲才算強勢")
    elif kind == "silver":
        z = ("g", "相對黃金便宜", f"金銀比 {ratio:.1f},80 以上過去一年後勝率 76%") if ratio and ratio >= 80 else ("n", "中間", f"金銀比 {ratio:.1f},80 以上才算便宜" if ratio else "")
    elif kind == "bdi":
        z = ("n", "高檔" if p >= 80 else "低檔" if p <= 20 else "中間", "股價通常比 BDI 早動,不拿來抄底航運股")
    else:
        a = n - 1 - top[-1] if top else 99; b = n - 1 - bot[-1] if bot else 99
        if a <= 6 and a < b: z = ("r", f"見頂 {ym(top[-1])}", "高檔後跌破 3 個月均" + (",目前又站回" if u else ",還沒站回"))
        elif p >= 80: z = ("o", "高檔,還沒轉弱", "跌破 3 個月均就是見頂訊號")
        elif b <= 6: z = ("b", f"落底 {ym(bot[-1])}", "低檔後站回 3 個月均" + ("" if u else ",目前又跌破"))
        elif p <= 20: z = ("n", "低檔,還沒止跌", "站回 3 個月均才算落底")
        else: z = ("n", "中間", t3)
    return dict(p=round(p), up=u, t3=t3, c=z[0], s=z[1], d=z[2], hi=P.iloc[-1] / P.iloc[-60:].max() - 1, top=top, bot=bot)


def _pos(kind, P, rs=None):
    """照回測規則走一遍:符合買進條件 → 下個月買 → 抱滿 12 個月賣(抱著的時候不重複買)。回傳最近一筆 dict 或 None(月資料;本月還沒結束的訊號不算)"""
    if kind == "bdi": return None
    pos, up, top, bot = feat(P); n = len(P); now = pd.Timestamp(datetime.now(TPE).date())
    if kind == "oil": m = pos <= .2
    elif kind == "gold": m = (pos >= .8) & up
    elif kind == "silver": m = (rs.reindex(P.index) >= 80) if rs is not None else pos < -1
    else: m = pd.Series(False, P.index); m.iloc[bot] = True
    last = None; free = 0
    for i in np.where(m.fillna(False).to_numpy())[0]:
        if i < free or (P.index[i].to_period("M") >= now.to_period("M")): continue
        last = int(i); free = i + 13
    if last is None: return None
    e, x = last + 1, last + 13; mth = lambda i: (P.index[last].to_period("M") + (i - last)).strftime("%Y/%m")
    if n - 1 - x >= 3: return None                                         # 到期後保留 3 個月
    return dict(sig=mth(last), e=mth(e), x=mth(x), ep=float(P.iloc[e]) if e < n else None, xp=float(P.iloc[x]) if x < n else None, left=x - (n - 1), top=[mth(t) for t in top if t >= e] if kind == "stk" else [])


def page_html():
    M, L = update(); S, SP = stocks(); R = []
    if not M and not S: return "", ""
    ratio = None
    if "GOLD" in M and "SILVER" in M:
        i = M["GOLD"].index.intersection(M["SILVER"].index); ratio = float(M["GOLD"][i[-1]] / M["SILVER"][i[-1]]) if len(i) else None
    rs = (M["GOLD"] / M["SILVER"]).dropna() if ratio is not None else None; T = []
    KD = dict(WTI="oil", BRENT="oil", GOLD="gold", SILVER="silver", BDI="bdi")
    for k, kd in (("WTI", "oil"), ("BRENT", "oil"), ("GOLD", "gold"), ("SILVER", "silver"), ("BDI", "bdi")):
        if k in M and len(M[k]) >= 40: R.append((k, ITEMS[k][0], "商品" if k != "BDI" else "運價", ITEMS[k][1], M[k], L[k], _state(kd, M[k], ratio)))
    for c, nm, g in STK:
        if c in S and len(S[c]) >= 40: R.append((c, f"{nm} {c}", g, "元", S[c], SP[c], _state("stk", S[c])))
    for k, nm, g, u, P, l, z in R:
        try: q = _pos(KD.get(k, "stk"), P, rs)
        except Exception as e: print("商品進場績效", nm, e); q = None
        if q: T.append((k, nm, g, u, l, z, q))
    J = {}
    for k, nm, g, u, P, l, z in R:
        Q = P.iloc[-84:]; off = len(P) - len(Q); w = np.log(P.iloc[-60:]); lo, hi = w.min(), w.max()
        J[k] = dict(n=nm, u=u, m=[f"{d:%Y/%m}" for d in Q.index], v=[round(float(x), 2) for x in Q], t=[i - off for i in z["top"] if i >= off] if g in ("貨櫃", "散裝") else [],
                    b=[i - off for i in z["bot"] if i >= off] if g in ("貨櫃", "散裝") else [], lo=round(math.exp(lo + .2 * (hi - lo)), 2), hi=round(math.exp(lo + .8 * (hi - lo)), 2), w=min(60, len(Q)))
    f = lambda v: f"{v:,.0f}" if v >= 1000 else f"{v:,.1f}" if v >= 100 else f"{v:,.2f}"
    old = lambda d: d[5:].replace('-', '/') if (datetime.now(TPE).date() - datetime.strptime(d, '%Y-%m-%d').date()).days <= 12 else f"<span class=qold title='這筆不是最新報價,狀態僅供參考'>⚠ 舊 {d[5:].replace('-', '/')}</span>"
    ord_ = {"r": 4, "o": 3, "b": 2, "g": 5, "n": 1}
    tr = "".join(f"<tr data-k='{k}'><td class=l><b>{_h.escape(nm)}</b><br><small>{g}・{old(l[0])}</small></td><td data-v={l[1]}>{f(l[1])}<br><small>{u}</small></td>"
                 f"<td data-v={z['p']}><b>{z['p']}</b><div class=qpb><i style='left:{min(96, max(0, z['p'] - 2))}%'></i></div></td><td class=l data-v={ord_[z['c']]}><span class='qcs {z['c']}'>{z['s']}</span><br><small>{z['d']}</small></td>"
                 f"<td data-v={z['hi']:.4f} style='color:#2e9e5b'>{z['hi']:+.0%}</td></tr>" for k, nm, g, u, P, l, z in R)
    grp = lambda c: "、".join(nm.split(" ")[0] if g in ("貨櫃", "散裝") else nm for k, nm, g, u, P, l, z in R if z["c"] == c) or "目前沒有"
    nx = sum(t[6]["left"] == 0 for t in T)
    def _tr(t):
        k, nm, g, u, l, z, q = t; r = None if q["ep"] is None else ((q["xp"] if q["left"] < 0 and q["xp"] else l[1]) / q["ep"] - 1); c = "#999" if r is None else "#c0392b" if r > 0 else "#2e9e5b"
        pill = ("#222", "🚨 本月到期,該賣") if q["left"] == 0 else ("#6b7280", f"{q['x']} 已出場") if q["left"] < 0 else ("#d95f00", f"⚠ 剩 {q['left']} 個月到期") if q["left"] <= 2 else ("#1e8449", "續抱") if q["ep"] else ("#1a5fb4", "本月買進")
        nt = (f"<br><small style='color:#c0392b'>⚠ {q['top'][-1]} 見頂:減碼提醒</small>" if q["top"] and q["left"] >= 0 else "") + ("<br><small>落底訊號不穩,只當參考</small>" if g in ("貨櫃", "散裝") else "")
        return (f"<tr><td class=l><b>{_h.escape(nm)}</b>{nt}</td><td class=l><span class=qcs style='background:{pill[0]};color:#fff'>{pill[1]}</span></td><td><b style='color:{c}'>{'—' if r is None else f'{r:+.1%}'}</b></td>"
                f"<td>{q['e']}<br><small>{'—' if q['ep'] is None else f(q['ep'])}</small></td><td>{f(l[1])}<br><small>{old(l[0])}</small></td><td>{q['x']}</td></tr>")
    pt = ("<div class=qcxr><b>🛒 什麼時候買</b>:出現買進條件的<b>下個月</b>買(WTI/布蘭特位階 20 以下、黃金位階 80 以上還在漲、白銀金銀比 80 以上;航運股落底)。<br><b>🚪 什麼時候賣</b>:<b>抱滿 12 個月就賣</b>(回測就是這樣算)。航運股中途出現「見頂」只當減碼提醒,2024 年後不準。</div>"
          f"<div class=qcps{' style=\"border:2px solid #222\"' if nx else ''}><b>📌 照規則買進的,進場迄今績效</b>　" + (f"<b style='color:#c62828'>🚨 本月有 {nx} 項抱滿 12 個月,該賣</b>" if nx else "目前沒有到期要賣的")
          + (f"<div class=qcmt><table><tr><th class=l>項目</th><th class=l>狀態</th><th>進場迄今</th><th>進場月<br><small>價格</small></th><th>現價<br><small>日期</small></th><th>出場月</th></tr>{''.join(map(_tr, sorted(T, key=lambda t: (t[6]['left'] != 0, t[6]['left'] < 0, t[6]['left']))))}</table></div>" if T else "<br>近一年沒有出現買進條件")
          + "<div style='font-size:12px;color:#777;margin-top:3px'>用月資料算:商品進場價 = 進場月平均價,航運股 = 進場月月底價(還原除權息);還沒扣成本。同一項抱著的時候不重複買,出場後保留 3 個月。</div></div>")
    sc = ""
    try:
        c = pd.read_csv("data/cyc/scfi.csv"); c = c[c.item == "SCFI"].drop_duplicates("date", keep="last").sort_values("date")
        a, b = c.iloc[-1], (c.iloc[-2] if len(c) > 1 else None); n = 0
        while n + 1 < len(c) and c.value.iloc[-1 - n] > c.value.iloc[-2 - n]: n += 1
        sc = (f"<div class=qcnt>🚢 <b>SCFI 貨櫃運價 {a.value:,.0f} 點</b>({str(a.date).replace('-', '/')})" + ("" if b is None else f",比前一週 {a.value / b.value - 1:+.1%}")
              + (f",網站開始記錄以來連漲 {n} 週" if n > 1 else "") + "。歷史資料還在累積,暫時不算位階。</div>")
    except Exception as e: print("SCFI:", e)
    bt = "".join(f"<tr class=qhd><td colspan=8 class=l>{r[0]}</td></tr>" if r[1] is None else
                 f"<tr class='{r[8]}'><td class=l>{r[0]}</td><td>{r[1]}</td><td>{r[3]}%</td><td><b>{r[4]:.2f}</b></td><td>{r[2]:+.1f}%</td><td>{r[5]:+.1f}%</td><td>{r[6]}</td><td>{r[7]}</td></tr>" for r in BT)
    css = """<style>.qcmm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}.qcmm.on{display:flex}
.qcmb{background:var(--bg,#fff);color:var(--txt,#222);width:min(860px,97%);max-height:94%;overflow:auto;overscroll-behavior:contain;border-radius:12px;padding:12px 16px;box-sizing:border-box;font-size:13.5px;line-height:1.5}
.qcmb h3{margin:0 0 6px;font-size:17px}.qcmx{position:sticky;top:0;float:right;z-index:3;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:3px 11px;font-weight:700;cursor:pointer}
.qcmb table{border-collapse:collapse;width:100%}.qcmb th,.qcmb td{border-bottom:1px solid var(--line,#e5e5e5);padding:6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.qcmb th{font-size:12px;color:var(--mut,#777);cursor:pointer}
.qcmb .l{text-align:left}.qcmb td small{color:var(--mut,#777);font-size:11.5px}.qcmt{overflow-x:auto}#qcml tr[data-k]{cursor:pointer}#qcml tr.on>td{background:#fff3c4;color:#222}#qcml tr.on small{color:#666}
#qcml td:nth-child(4) small{white-space:normal;display:inline-block;min-width:150px;max-width:230px;line-height:1.35}
.qpb{position:relative;width:64px;height:7px;border-radius:4px;margin:4px 0 0 auto;background:linear-gradient(90deg,#57b277 0 20%,#d9dde5 20% 80%,#e58a8a 80%)}.qpb i{position:absolute;top:-3px;width:4px;height:13px;border-radius:2px;background:#222;border:1px solid #fff}
.qcs{display:inline-block;border-radius:999px;padding:1px 10px;font-weight:700;font-size:12.5px;background:#eef0f3;color:#555}.qcs.r{background:#d32f2f;color:#fff}.qcs.o{background:#ef7d00;color:#fff}.qcs.g{background:#1e8449;color:#fff}.qcs.b{background:#1565c0;color:#fff}
.qcsum{display:grid;gap:5px;margin:4px 0 8px}.qcsum div{border-radius:9px;padding:6px 11px;color:#222}.qcsum .r{background:#fdecec}.qcsum .o{background:#fff4e5}.qcsum .g{background:#e8f6ec}
.qcxr{border:2px solid #c62828;background:#fff5f5;color:#8e1c1c;border-radius:9px;padding:7px 11px;margin:6px 0;font-size:13px}.qcps{border:1.5px solid #c9ced6;border-radius:9px;padding:7px 11px;margin:6px 0}
.qcnt{background:#fff8e0;color:#5c4300;border:1px solid #ecd37e;border-radius:9px;padding:7px 11px;font-size:12.5px;margin:8px 0}#qcmd{border:1.5px solid #c9d6ea;border-radius:10px;padding:8px 10px;margin:8px 0}#qcmd svg{display:block;width:100%;height:auto;touch-action:pan-y}
#qcmr{min-height:22px;font-size:13px}.qcmb details summary{cursor:pointer;font-weight:700;color:#1a5fb4;padding:6px 0}.qcmb tr.qhd td{font-weight:700;background:rgba(26,95,180,.08)}.qcmb tr.g td{background:#e8f6ec;color:#222}.qcmb tr.r td{background:#fdecec;color:#222}
@media(max-width:620px){.qcmb{padding:10px 11px}.qcmb th,.qcmb td{padding:6px 4px}#qcml td:nth-child(4) small{min-width:0;width:122px}.qcmb details td.l{white-space:normal;min-width:104px;max-width:124px;line-height:1.35}.qcmb details tr.qhd td.l{max-width:none}}.qold{color:#c0392b;font-weight:700}</style>"""
    js = """<script>(function(){try{var D=__D__,m=document.getElementById('qcmm'),box=document.getElementById('qcmd'),cur=null;if(!m)return;
var NS='http://www.w3.org/2000/svg',el=function(t,a,p){var e=document.createElementNS(NS,t);for(var k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e},fm=function(v){return v>=1000?Math.round(v).toLocaleString():v>=100?v.toFixed(1):v.toFixed(2)};
function draw(k){var d=D[k],n=d.v.length,sm=innerWidth<620,W=sm?440:800,H=sm?230:270,L=48,R=14,T=12,B=22,lo=Math.min.apply(0,d.v)*.95,hi=Math.max.apply(0,d.v)*1.05,l0=Math.log(lo),l1=Math.log(hi),X=function(i){return L+i*(W-L-R)/(n-1)},Y=function(v){return T+(l1-Math.log(v))/(l1-l0)*(H-T-B)};
box.hidden=false;document.getElementById('qcmh').textContent='📈 '+d.n+' 近 '+Math.round(n/12)+' 年';var o=document.getElementById('qcms'),s=o.cloneNode(false);o.replaceWith(s);s.setAttribute('viewBox','0 0 '+W+' '+H);
var x0=X(n-d.w);el('rect',{x:x0,y:Y(hi),width:W-R-x0,height:Math.max(0,Y(d.hi)-Y(hi)),fill:'#d32f2f',opacity:.09},s);el('rect',{x:x0,y:Y(d.lo),width:W-R-x0,height:Math.max(0,H-B-Y(d.lo)),fill:'#1e8449',opacity:.11},s);
[[d.hi,'高檔 '+fm(d.hi),'#c0392b'],[d.lo,'低檔 '+fm(d.lo),'#1e8449']].forEach(function(z){el('line',{x1:x0,x2:W-R,y1:Y(z[0]),y2:Y(z[0]),stroke:z[2],'stroke-dasharray':'5 4'},s);var t=el('text',{x:x0+4,y:Y(z[0])-4,'font-size':11,fill:z[2],'font-weight':700},s);t.setAttribute('stroke','#fff');t.setAttribute('stroke-width',3);t.setAttribute('paint-order','stroke');t.textContent=z[1]});
for(var i=0;i<=4;i++){var v=Math.exp(l0+(l1-l0)*i/4),t=el('text',{x:L-5,y:Y(v)+4,'font-size':10.5,fill:'#999','text-anchor':'end'},s);t.textContent=fm(v)}
d.m.forEach(function(a,i){if(a.slice(5)=='01'){var t=el('text',{x:X(i),y:H-6,'font-size':10.5,fill:'#999','text-anchor':'middle'},s);t.textContent=a.slice(0,4)}});
el('polyline',{points:d.v.map(function(v,i){return X(i).toFixed(1)+','+Y(v).toFixed(1)}).join(' '),fill:'none',stroke:'#1a5fb4','stroke-width':2.2,'stroke-linejoin':'round'},s);
[[d.t,'#d32f2f','見頂',-11],[d.b,'#1565c0','落底',20]].forEach(function(z){z[0].forEach(function(i){el('circle',{cx:X(i),cy:Y(d.v[i]),r:5.5,fill:z[1],stroke:'#fff','stroke-width':1.6},s);var t=el('text',{x:Math.min(X(i),W-R-14),y:Y(d.v[i])+z[3],'font-size':11.5,'font-weight':700,fill:z[1],'text-anchor':'middle',stroke:'#fff','stroke-width':3,'paint-order':'stroke'},s);t.textContent=z[2]})});
var ln=el('line',{y1:T,y2:H-B,stroke:'#999','stroke-dasharray':'3 3',visibility:'hidden'},s),rd=document.getElementById('qcmr'),tx=function(i){return '<b>'+d.m[i]+'</b> '+fm(d.v[i])+' '+d.u+(d.t.indexOf(i)>=0?" <b style='color:#d32f2f'>● 見頂</b>":'')+(d.b.indexOf(i)>=0?" <b style='color:#1565c0'>● 落底</b>":'')};rd.innerHTML=tx(n-1);
function mv(e){var p=e.touches?e.touches[0]:e,r=s.getBoundingClientRect(),i=Math.max(0,Math.min(n-1,Math.round(((p.clientX-r.left)/r.width*W-L)/(W-L-R)*(n-1))));ln.setAttribute('x1',X(i));ln.setAttribute('x2',X(i));ln.setAttribute('visibility','visible');rd.innerHTML=tx(i)}
s.addEventListener('mousemove',mv);s.addEventListener('touchstart',mv,{passive:true});s.addEventListener('touchmove',mv,{passive:true})}
function pick(k){m.querySelectorAll('#qcml tr[data-k]').forEach(function(r){r.classList.toggle('on',r.dataset.k==k)});if(k){draw(k)}else box.hidden=true;cur=k}
m.querySelectorAll('#qcml tr[data-k]').forEach(function(r){r.addEventListener('click',function(){var k=r.dataset.k;if(k==cur)return pick(null);pick(k);var b=box.getBoundingClientRect(),w=m.firstChild.getBoundingClientRect();if(b.top<w.top||b.bottom>w.bottom)box.scrollIntoView({behavior:'smooth',block:'nearest'})})});
var hs=m.querySelectorAll('#qcml th');hs.forEach(function(h,c){h.addEventListener('click',function(){var a=h.dataset.a=h.dataset.a=='-1'?'1':'-1',rs=[].slice.call(m.querySelectorAll('#qcml tr[data-k]')),kv=function(r){var v=r.children[c].dataset.v;return v===undefined?r.children[c].textContent:+v};rs.sort(function(x,y){var p=kv(x),q=kv(y);return (typeof p=='number'?p-q:String(p).localeCompare(q,'zh-Hant'))*a});rs.forEach(function(r){r.parentNode.appendChild(r)})})});
var vv=window.visualViewport;function fit(){if(!vv||!m.classList.contains('on'))return;m.style.left=vv.offsetLeft+'px';m.style.top=vv.offsetTop+'px';m.style.right=m.style.bottom='auto';m.style.width=vv.width+'px';m.style.height=vv.height+'px'}if(vv){vv.addEventListener('resize',fit);vv.addEventListener('scroll',fit)}
document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.qcmopen');if(o){e.preventDefault();m.classList.add('on');fit();m.firstChild.scrollTop=0;return}if(e.target===m||e.target.classList.contains('qcmx'))m.classList.remove('on')});
document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});pick(Object.keys(D)[0])}catch(e){console.error('商品航運卡片',e)}})();</script>""".replace("__D__", json.dumps(J, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    nr, ng = sum(r[6]["c"] == "r" for r in R), sum(r[6]["c"] in "gb" for r in R)
    body = (f"<div class=qcmm id=qcmm><div class=qcmb><button class=qcmx>✕</button><h3>🛢 商品・航運位階</h3><div class=qcsum><div class=r>🔴 <b>近 6 個月見頂:</b>{grp('r')}<br><small>2024 年後這個訊號變不準,只當減碼提醒,不要當放空訊號</small></div><div class=o>🟠 <b>高檔,還沒轉弱:</b>{grp('o')}</div>"
            f"<div class=g>🟢 <b>符合買進條件:</b>{grp('g')}" + (f"・🔵 落底:{grp('b')}" if any(r[6]["c"] == "b" for r in R) else "") + "</div></div>" + pt +
            "<div id=qcmd><b id=qcmh></b><div id=qcmr></div><svg id=qcms viewBox='0 0 800 270'></svg></div><div class=sm style='color:#1a5fb4;font-size:12.5px'>👉 點一列換走勢圖,再點一次收起;點表頭可排序</div>"
            f"<div class=qcmt><table id=qcml><tr><th class=l>項目</th><th>最新</th><th>5 年位階</th><th class=l>狀態</th><th>距 5 年高點</th></tr>{tr}</table></div>{sc}"
            f"<details><summary>🧪 回測:訊號出現後抱 1 年</summary><div class=qcmt><table><tr><th class=l>訊號</th><th>筆數</th><th>勝率</th><th>賺賠比</th><th>平均</th><th>最差一成</th><th>前段</th><th>後段</th></tr>{bt}</table></div>"
            "<div class=qcnt><b>見頂在 2021~2022 年很準,2024 年後失靈</b>:滿一年的 8 次裡有 5 次反而上漲,平均 +12%。<b>落底的高報酬幾乎都來自 2020~2021 年航運狂飆</b>;拿掉那段,貨櫃平均 +8.5%、勝率 53%,散裝 +1.3%、41%。多數訊號只有 10~40 筆,而且常擠在同一段行情。航運股只含現在還在交易的公司。以上是歷史統計/回測,不是投資建議。</div></details>"
            "<div class=qcnt><b>位階</b>:現在的價格在近 5 年最低(0)到最高(100)之間的位置。<b>各商品用法不同</b>:油看便宜、黃金看趨勢、白銀看金銀比、航運股避開高點。<b>見頂</b> = 位階到過 80 以上後,跌破前 3 個月均價;<b>落底</b> = 位階到過 20 以下後,站回前 3 個月均價。"
            "用月資料判斷,<b>本月還沒結束時狀態可能會變</b>。圖中股價是還原除權息的價格。<br>資料:Yahoo Finance、GitHub datasets、上海航交所、證交所。</div></div></div>")
    bd = f" <span style='padding:0 7px;border-radius:999px;background:#d32f2f;color:#fff;font-size:11.5px'>見頂 {nr}</span>" if nr else ""
    bd += f" <span style='padding:0 7px;border-radius:999px;background:#1e8449;color:#fff;font-size:11.5px'>可留意 {ng}</span>" if ng else ""
    bd += f" <span style='padding:0 8px;border-radius:999px;background:#222;color:#fff;font-size:11.5px;font-weight:800'>🚨 到期 {nx}</span>" if nx else ""
    chip = ("<a href='#' class=qcmopen style='padding:7px 12px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none' "
            f"title='原油、黃金、白銀、BDI 與航運股的 5 年位階、見頂與低檔標示'>🛢 商品・航運{bd}</a>")
    return chip, css + body + js


if __name__ == "__main__":
    c, h = page_html(); open("/tmp/cm_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8><meta name=viewport content='width=device-width,initial-scale=1'></head><body>" + c + h + "</body></html>"); print(c)
