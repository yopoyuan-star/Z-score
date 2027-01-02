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


RISK = [("一年內有死叉 + 量少 25% 以上", "▽ 就是這個標記", "5(4)", 75, "−12.5%|25%|0.37|−23.9%|−8.7%|−23.9%"), ("一年內有死叉 + 量少 10~25%", "", "9", 11, "+8.9%|89%|0.80|−0.8%|+3.6%|+27.7%"),
        ("一年內有死叉 + 量差不到 10%", "", "15", 13, "+5.7%|67%|1.82|−8.5%|+1.1%|+12.5%"), ("一年內沒死叉 + 量少 25% 以上", "", "2", 0, "+5.6%|100%|沒跌過|+4.6%|+5.6%|無"),
        ("平常每個月", "對照", "265(259)", 19, "+5.0%|68%|1.13|−13.0%|+2.0%|+10.7%")]      # 2026/12 回測:2004 年底起創一年新高的月份,同組 6 個月內只算一次


LEG = [("2007/10 → 2008/01", 24.5, 1, ""), ("2011/01 → 2011/12", 27.5, 1, ""), ("2015/04 → 2015/08", 25.7, 1, ""), ("2022/01 → 2022/10", 31.6, 1, ""), ("2026/10 → 2026/11", 27.7, 1, ""),
       ("2008/05 → 2008/11", 56.0, 0, "2007/10 大空頭的第二波"), ("2020/01 → 2020/03", 28.7, 0, "新冠疫情,突發"), ("2025/02 → 2025/04", 26.7, 0, "關稅衝擊,突發")]      # 2004 年底起,收盤從高點跌 15% 以上(反彈 15% 算結束)共 15 段;有 = 高點前 3 個月內有 ▽


def legs():
    """有出現 ▽ 的下跌段 vs 沒出現的,跌多深"""
    b = lambda z: "".join(f"<div class=mvb{' data-h=1' if h else ''}><span>{a}{f'<br><small>{t}</small>' if t else ''}</span><i><u style='width:{p / 60 * 100:.0f}%'></u></i><b>−{p:.1f}%</b></div>" for a, p, h, t in z)
    return ("<div style='font-weight:800;color:#7b1fa2;margin:14px 0 2px;padding-top:9px;border-top:1.5px dashed #d9c2e3'>有出現 ▽ 的那幾段,跌得比較深嗎?</div><div>往往是。2004 年底以來,大盤從高點跌 15% 以上共 15 段:</div>"
            "<div class='mvt mv2'><table><tr><th>高點前<br>3 個月</th><th>段數</th><th>平均<br>跌幅</th><th>中間值</th><th>跌超過<br>20%</th><th>跌多久</th></tr>"
            "<tr class=h><td>有 ▽</td><td>5</td><td class=d>−27.4%</td><td class=d>−27.5%</td><td>5 段</td><td>117 天</td></tr><tr><td>沒出現</td><td>10</td><td class=d>−22.7%</td><td class=d>−16.8%</td><td>3 段</td><td>70 天</td></tr></table></div>"
            "<div style='font-weight:700;margin:9px 0 0'>有出現的 5 段</div>" + b([x for x in LEG if x[2]]) + "<div style='font-weight:700;margin:9px 0 0'>沒出現,卻跌超過 20% 的 3 段</div>" + b([x for x in LEG if not x[2]]) +
            "<div style='margin:7px 0 0'>・<b>有出現</b>:要有跌 25% 左右的心理準備,通常也跌比較久。<br>・<b>沒出現不代表安全</b>:它抓不到突發的大跌,還是要靠 6/6 和停損。</div>"
            "<small style='color:#666;display:block;line-height:1.55'>看收盤價,反彈 15% 算一段結束,天數 = 交易日,資料到 2026/12/31。只有 5 段,條件又是看過歷史才調的;只比平均跌幅的話,差距還不能排除是巧合。</small>")


def risk():
    """「創新高卻沒量,有多危險?」點開看:120 天內跌 15% 以上的機率(長條)+ 完整回測表"""
    bar = "".join(f"<div class=mvb{' data-h=1' if i == 0 else ''}><span>{a}{f' <small>{b}</small>' if b else ''}</span><i><u style='width:{max(p, 1)}%'></u></i><b>{p}%</b></div>" for i, (a, b, n, p, r) in enumerate(RISK))
    tb = "".join(f"<tr{' class=h' if i == 0 else ''}><td>{a}</td><td>{n}</td><td><b>{p}%</b></td>" + "".join(f"<td class={'u' if x[0] == '+' else 'd' if x[0] == '−' else 'n'}>{x}</td>" for x in r.split("|")) + "</tr>" for i, (a, b, n, p, r) in enumerate(RISK))
    return ("<style>.mvr{margin-top:5px}.mvr>summary{cursor:pointer;font-weight:800;color:#7b1fa2;padding:5px 0;list-style:none}.mvr>summary:before{content:'▸ '}.mvr[open]>summary:before{content:'▾ '}"
            ".mvb{display:grid;grid-template-columns:minmax(0,1fr) 34% 54px;gap:8px;align-items:center;padding:5px 0;border-bottom:1px solid #eee2f3;font-size:12.5px;line-height:1.35}.mvb small{color:#7b1fa2;font-weight:700}.mvb i{height:12px;background:#ece6f0;border-radius:6px;overflow:hidden}.mvb u{display:block;height:100%;background:#9aa3ad;border-radius:6px}.mvb b{text-align:right;font-variant-numeric:tabular-nums}.mvb[data-h] u{background:#d9480f}.mvb[data-h] b,.mvb[data-h]>span{color:#b23a05;font-weight:800}"
            ".mvt{overflow-x:auto;margin-top:8px}.mvt table{border-collapse:collapse;font-size:12px;white-space:nowrap}.mvt th,.mvt td{padding:4px 8px;text-align:right;border-bottom:1px solid #eee2f3}.mvt th{background:#f0e6f5;color:#4a1763}.mvt th:first-child,.mvt td:first-child{text-align:left;position:sticky;left:0;background:#faf5fc;white-space:normal;min-width:104px}.mvt th:first-child{background:#f0e6f5}.mvt tr.h td{background:#fff1e8;font-weight:700}.mv2 table{width:100%}.mv2 td,.mv2 th{padding:4px 5px!important}.mv2 th:first-child,.mv2 td:first-child{min-width:52px!important}.mvt .u{color:#c0392b}.mvt .d{color:#1e7e45}</style>"
            "<details class=mvr><summary>創新高卻沒量,有多危險?會跌多深?</summary>"
            "<div style='font-weight:700;margin:2px 0'>之後 120 天內,跌 15% 以上的機率</div>" + bar +
            "<div style='margin:7px 0 0'>・<b>兩個條件同時有才危險</b>:75%,平常是 19%,大約 4 倍。<br>・只少一點量(10~25%)不危險,之後大多上漲。<br>・不一定馬上跌:2010/11 那次 120 天內只跌 2.3%,一年內才跌 18.4%。<br>・2026/09 這次還沒滿 120 天,沒算進機率;到 2026/12/31 最深跌 24.9%。</div>"
            "<div class=mvt><table><tr><th>創新高時的狀況</th><th>次數</th><th>跌 15%<br>機率</th><th>120 天<br>平均</th><th>上漲<br>機率</th><th>賺賠比</th><th>最差<br>一成</th><th>2018<br>以前</th><th>2019 起</th></tr>" + tb + "</table></div>"
            "<small style='color:#666;display:block;line-height:1.55'>量 = 和一年內最大量的月份比;括號 = 已滿 120 天的次數。2004 年底~2026 年,買大盤、已扣成本 0.47%。<b>75% 只來自 4 次</b>,死叉條件也是看過結果才加的,只能當提醒。</small>" + legs() + "<small style='color:#666;display:block;margin-top:6px'>以上是歷史統計/回測,不是投資建議。</small></details>")


def line():
    """月 K 圖下面的一行說明"""
    if not INFO: return ""
    q = INFO; a = MK[-1] if MK else None
    st = "⚠ 這個月創一年新高、量卻縮了" if q["new"] and q["r"] <= CUT and q["x"] <= DCM else "目前不符合"
    return (f"<div class=mvl style='margin:6px 0;padding:6px 10px;border:1px solid #d9c2e3;border-radius:9px;background:#faf5fc;color:#333;font-size:13px;line-height:1.6'><b style='color:{COL}'>▽ 價高量縮</b> = 創一年新高,月量卻比一年最大量少 25% 以上,而且最近 12 個月內發生過月 KD 死叉。{q['m'].month} 月:量是最大量的 {q['r']:.0%}、離一年高 {q['dd'] * 100:.0f}%、{'這個月剛死叉' if q['x'] == 0 else '一年內沒有死叉' if q['x'] > DCM else str(q['x']) + ' 個月前死叉'} → <b>{st}</b>"
            + (f";上次 {a[0]:%Y/%m}" if a else "") + f"。<span style='color:#666'>{stat()}</span>{risk()}</div>").replace("高 -", "高 −")
