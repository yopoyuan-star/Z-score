"""▽ 月線「價高量縮」提醒(只是提醒,不影響買賣規則):① 當月收盤曾創一年新高 ② 當月的日均成交金額比近 12 個月最大的那個月少 25% 以上 ③ 最近 12 個月內發生過月 KD 死叉;6 個月內只算第一次,月份走完才算。
③ 是 2027/01 加的:大跌後第一段上漲、中間還沒冷卻過時,量縮不代表到頂(濾掉 2009/09 距死叉 22 個月、2016/10 距 16 個月;門檻設 9~15 個月結果都一樣)。
2004~2026 共 5 次(2007/10、2010/11、2015/02、2021/12、2026/09),都在離高點 3 個月內;漏掉 2018、2020、2024 的高點。滿 120 天的 4 次平均 −12.5%、上漲 25%(沒加 ③:6 次 −6.4%、50%)。
門檻不穩(25% 改 20%,加了 ③ 也只剩 −3.1%)、次數很少,條件又是看過結果才加的,所以不做成賣出燈。"""
import pandas as pd

COL, CUT, GAP, DCM = "#7b1fa2", .75, 6, 12
MK, INFO = [], {}                                             # MK = [(當月最後交易日, 量比, 離高點幾個月, …, 距上次月 KD 死叉幾個月)];INFO = 目前狀態
NAME = "價高量縮"


def _cross(px):
    """每個月距離上一次月 KD 死叉幾個月(9、3、3,和月 K 圖同一套);還沒發生過 = 999"""
    q = px[["High", "Low", "Close"]].astype(float).dropna(); m = q.groupby(q.index.to_period("M")).agg({"High": "max", "Low": "min", "Close": "last"})
    lo = m.Low.rolling(9).min(); rs = ((m.Close - lo) / (m.High.rolling(9).max() - lo) * 100).fillna(50); k = d = 50.; z = 999; old = False; out = {}
    for g, x in rs.items():
        k = k * 2 / 3 + x / 3; d = d * 2 / 3 + k / 3; now = k < d; z = 0 if now and not old else min(999, z + 1); old = now; out[g] = z
    return out


def stat():
    """「歷史 N 次,…」:跟著資料走"""
    n = len(MK); a = sum(1 for x in MK if x[2] <= 3)
    return f"歷史 {n} 次" + (",都在離高點 3 個月內" if a == n else f",{a} 次接近高點、{n - a} 次太早") + "。次數少,只當提醒"


def calc(px, v):
    """px = 日 K(Open、High、Low、Close);v = 每日成交金額(億)"""
    c = px.Close.astype(float).dropna(); o = px.Open.astype(float).reindex(c.index); o = o.where(o > 0, c); v = v.astype(float).reindex(c.index); G = c.index.to_period("M")
    hi = c.rolling(245, min_periods=200).max(); nv = v.groupby(G).count(); V = v.groupby(G).mean()[nv >= 8]; R = V / V.rolling(12, min_periods=12).max(); new = (c >= hi * .999).groupby(G).any()
    last = pd.Series(c.index, c.index).groupby(G).last(); n = len(c) - 1; MK.clear(); prev = None; X = _cross(px)
    done = lambda g: g < G[-1] or (g.end_time.normalize() - pd.offsets.BMonthEnd(0) <= c.index[-1]) or pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).to_period("M") > g
    f = lambda p, h: None if p + 1 + h > n else round((c.iloc[p + 1 + h] / o.iloc[p + 1] - 1) * 100 - .47, 1)
    f0 = f; f = lambda p, h: None if (x := f0(p, h)) is None else float(x)
    for g in R.dropna().index:
        if not (new.get(g, False) and R[g] <= CUT and X.get(g, 999) <= DCM and done(g)) or (prev is not None and (g - prev).n < GAP): continue
        prev = g; d = last[g]; p = c.index.get_loc(d); w = c.iloc[max(0, p - 20):p + 241]; pk = w.idxmax()
        MK.append((d, float(R[g]), (pk.to_period("M") - g).n, pk, (w.max() / c.iloc[p] - 1) * 100, [f(p, h) for h in (60, 120, 240)], p + 240 <= n, X[g]))
    g = R.dropna().index[-1]; INFO.clear(); INFO.update(x=X.get(g, 999), m=g, r=float(R[g]), dd=float(c.iloc[-1] / hi.iloc[-1] - 1), new=bool(new.get(g, False)), v=float(V[g]), mx=float(V.iloc[-12:].max()), mm=V.iloc[-12:].idxmax())
    return MK


def tip(x): return f"月線價高量縮 {x[0]:%Y/%m}:當月創一年新高,但月量只有一年最大量的 {x[1]:.0%}(高檔提醒,不是賣出訊號)"


def detail(x):
    d, r, k, pk, up, F, full, xc = x; p = lambda v: "還沒滿" if v is None else f"{v:+.1f}%".replace("-", "−")
    return (f"<b>▽ 月線價高量縮 {d:%Y/%m}</b><br>當月創一年新高,月量只有一年最大量的 <b>{r:.0%}</b><br>{'這個月剛發生月 KD 死叉' if xc == 0 else f'{xc} 個月前發生過月 KD 死叉'}<br>{'前後一年' if full else '到目前'}最高收盤:{pk:%Y/%m/%d}"
            + (f"(又漲 {up:.0f}%)" if up >= 1 else "") + f"<br>之後 60 天 {p(F[0])}・120 天 {p(F[1])}・240 天 {p(F[2])}<br><small>{stat()},不影響買賣規則</small>")


def line():
    """月 K 圖下面的一行說明"""
    if not INFO: return ""
    q = INFO; a = MK[-1] if MK else None
    st = "⚠ 這個月創一年新高、量卻縮了" if q["new"] and q["r"] <= CUT and q["x"] <= DCM else "目前不符合"
    return (f"<div class=mvl style='margin:6px 0;padding:6px 10px;border:1px solid #d9c2e3;border-radius:9px;background:#faf5fc;color:#333;font-size:13px;line-height:1.6'><b style='color:{COL}'>▽ 價高量縮</b> = 創一年新高,月量卻比一年最大量少 25% 以上,而且最近 12 個月內發生過月 KD 死叉。{q['m'].month} 月:量是最大量的 {q['r']:.0%}、離一年高 {q['dd'] * 100:.0f}%、{'這個月剛死叉' if q['x'] == 0 else '一年內沒有死叉' if q['x'] > DCM else str(q['x']) + ' 個月前死叉'} → <b>{st}</b>"
            + (f";上次 {a[0]:%Y/%m}" if a else "") + f"。<span style='color:#666'>{stat()}</span></div>").replace("高 -", "高 −")
