"""▽ 月線「價高量縮」提醒(只是提醒,不影響買賣規則):當月收盤曾創一年新高,但當月的日均成交金額比近 12 個月最大的那個月少 25% 以上;6 個月內只算第一次,月份走完才算。
2004~2026 共 7 次:5 次離高點不到 3 個月(2007/10、2010/11、2015/02、2021/12、2026/09),2 次太早(2009/09、2016/10);漏掉 2018、2020、2024 的高點。
門檻不穩(25% 改 20%,120 天平均從 −6.4% 變 −0.6%),所以不做成賣出燈。"""
import pandas as pd

COL, CUT, GAP = "#7b1fa2", .75, 6
MK, INFO = [], {}                                             # MK = [(當月最後交易日, 量比, 離高點幾個月, 之後 60/120/240 天 %)];INFO = 目前狀態
NAME = "價高量縮"


def calc(px, v):
    """px = 日 K(Open、Close);v = 每日成交金額(億)"""
    c = px.Close.astype(float).dropna(); o = px.Open.astype(float).reindex(c.index); o = o.where(o > 0, c); v = v.astype(float).reindex(c.index); G = c.index.to_period("M")
    hi = c.rolling(245, min_periods=200).max(); nv = v.groupby(G).count(); V = v.groupby(G).mean()[nv >= 8]; R = V / V.rolling(12, min_periods=12).max(); new = (c >= hi * .999).groupby(G).any()
    last = pd.Series(c.index, c.index).groupby(G).last(); n = len(c) - 1; MK.clear(); prev = None
    done = lambda g: g < G[-1] or (g.end_time.normalize() - pd.offsets.BMonthEnd(0) <= c.index[-1]) or pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).to_period("M") > g
    f = lambda p, h: None if p + 1 + h > n else round((c.iloc[p + 1 + h] / o.iloc[p + 1] - 1) * 100 - .47, 1)
    f0 = f; f = lambda p, h: None if (x := f0(p, h)) is None else float(x)
    for g in R.dropna().index:
        if not (new.get(g, False) and R[g] <= CUT and done(g)) or (prev is not None and (g - prev).n < GAP): continue
        prev = g; d = last[g]; p = c.index.get_loc(d); w = c.iloc[max(0, p - 20):p + 241]; pk = w.idxmax()
        MK.append((d, float(R[g]), (pk.to_period("M") - g).n, pk, (w.max() / c.iloc[p] - 1) * 100, [f(p, h) for h in (60, 120, 240)], p + 240 <= n))
    g = R.dropna().index[-1]; INFO.clear(); INFO.update(m=g, r=float(R[g]), dd=float(c.iloc[-1] / hi.iloc[-1] - 1), new=bool(new.get(g, False)), v=float(V[g]), mx=float(V.iloc[-12:].max()), mm=V.iloc[-12:].idxmax())
    return MK


def tip(x): return f"月線價高量縮 {x[0]:%Y/%m}:當月創一年新高,但月量只有一年最大量的 {x[1]:.0%}(高檔提醒,不是賣出訊號)"


def detail(x):
    d, r, k, pk, up, F, full = x; p = lambda v: "還沒滿" if v is None else f"{v:+.1f}%".replace("-", "−")
    return (f"<b>▽ 月線價高量縮 {d:%Y/%m}</b><br>當月創一年新高,月量只有一年最大量的 <b>{r:.0%}</b><br>{'前後一年' if full else '到目前'}最高收盤:{pk:%Y/%m/%d}"
            + (f"(又漲 {up:.0f}%)" if up >= 1 else "") + f"<br>之後 60 天 {p(F[0])}・120 天 {p(F[1])}・240 天 {p(F[2])}<br><small>7 次裡 5 次接近高點、2 次太早。只是提醒,不影響買賣規則</small>")


def line():
    """月 K 圖下面的一行說明"""
    if not INFO: return ""
    q = INFO; a = MK[-1] if MK else None
    st = "⚠ 這個月創一年新高、量卻縮了" if q["new"] and q["r"] <= CUT else "目前不符合"
    return (f"<div class=mvl style='margin:6px 0;padding:6px 10px;border:1px solid #d9c2e3;border-radius:9px;background:#faf5fc;color:#333;font-size:13px;line-height:1.6'><b style='color:{COL}'>▽ 價高量縮</b> = 創一年新高,月量卻比一年最大量少 25% 以上。{q['m'].month} 月:量是最大量的 {q['r']:.0%}、離一年高 {q['dd'] * 100:.0f}% → <b>{st}</b>"
            + (f";上次 {a[0]:%Y/%m}" if a else "") + "。<span style='color:#666'>歷史 7 次,5 次接近高點、2 次太早,只當提醒</span></div>").replace("高 -", "高 −")
