"""🌊 量縮後放量燈(低檔止跌的輔助提示,不影響買賣規則):跌深 15% → 20 日均量縮到一年最高的一半以下 → 均量從低點回升 10% 且 5 日均量 > 20 日均量 → 收盤站上月線。
2004~2026 回測 11 次:60 天內又破底 18%(跌深就算 62%),120 天平均 +13.6%、勝率 82%;10 次在 2012 年以前,樣本偏舊。有用的是「放量」,只有量縮不行(47% 又破底)。"""
import pandas as pd

MK = []                                                       # 圖上的註記 [(日期, "on" 四個條件成立 / "wait" 量縮到位、還沒放量)],calc() 之後才有
COL = "#00838f"
LIT = 20                                                      # 成立後亮 20 個交易日
HIST = [("2005/02/03", "−3.7%", "+3.6%", "+6.1%", 1), ("2005/06/01", "+0.2%", "+1.4%", "+13.4%", 0), ("2006/08/17", "+6.1%", "+15.6%", "+34.1%", 0), ("2008/01/15", "+9.1%", "−18.0%", "−43.4%", 1), ("2008/12/11", "+9.1%", "+42.3%", "+62.3%", 0), ("2009/02/17", "+42.4%", "+54.0%", "+70.1%", 0),
        ("2009/04/15", "+8.2%", "+24.9%", "+32.9%", 0), ("2010/07/08", "+7.4%", "+15.9%", "+10.5%", 0), ("2012/01/13", "+4.8%", "−2.4%", "+6.9%", 0), ("2012/08/09", "−3.9%", "+4.3%", "+8.5%", 0), ("2023/02/03", "+0.9%", "+8.1%", "+15.5%", 0)]
# 跌深之後, 筆數, 60 天內又破底, 120 天:平均, 勝率, 賺賠比, 最差一成, 2012 前, 2013 起
BT = [("跌深 15% 就算(對照)", 66, "62%", "+4.7%", "59%", "1.2", "−18%", "+3%", "+9%", ""), ("只有量縮到一半", 18, "47%", "+4.1%", "59%", "1.1", "−25%", "+5%", "−1%", "r"), ("只站上月線,不看量", 71, "37%", "+3.8%", "61%", "1.1", "−21%", "+2%", "+10%", ""),
      ("有放量,但之前沒縮到一半", 17, "19%", "+7.5%", "81%", "0.8", "−10%", "+2%", "+11%", ""), ("<b>四個條件都成立</b>", 11, "<b>18%</b>", "<b>+13.6%</b>", "82%", "1.9", "−2%", "+14%", "+8%", "g")]


def calc(c, v):
    """c = 加權收盤、v = 每日成交金額(億);索引都是日期"""
    c = c.astype(float).dropna(); v = v.astype(float).reindex(c.index)
    if v.iloc[-250:].isna().mean() > .05: return None             # 缺太多量就不顯示
    new = v.index[v.notna()][-1]; c = c[:new]; v = v[:new].ffill()       # 當天成交量還沒公布 → 看到最近有量的那天
    m5, m20, ma = v.rolling(5).mean(), v.rolling(20).mean(), c.rolling(20).mean(); pk = m20.rolling(250, min_periods=200).max(); rat = m20 / pk; dd = c / c.rolling(250, min_periods=200).max() - 1; mn = m20.rolling(40, min_periods=1).min()
    K = [dd.rolling(40, min_periods=1).min() <= -.15, rat.rolling(40, min_periods=1).min() <= .5, (m20 >= mn * 1.1) & (m5 > m20), c > ma]; on = K[0] & K[1] & K[2] & K[3]; last = -999; sig = []
    for i, o in enumerate(on.to_numpy()):
        if o and i - last > 40: sig.append(i); last = i
    MK[:] = [(c.index[i], "on") for i in sig]
    if K[0].iloc[-1] and K[1].iloc[-1] and not (sig and len(c) - 1 - sig[-1] <= 40):      # 量縮到位、等放量:標在這一輪第一次縮到一半以下那天
        h = rat.iloc[-40:] <= .5; MK.append((h.index[h.to_numpy().argmax()], "wait"))
    n = len(c) - 1; ago = n - sig[-1] if sig else 999
    lv = sum(x.astype(float) for x in K) / 4                     # 亮度軌跡:符合幾成;成立後 LIT 天內都算亮
    for i in sig: lv.iloc[i:i + LIT] = 1.
    return dict(lv=lv, d=c.index[-1], k=[bool(x.iloc[-1]) for x in K], dd=float(dd.iloc[-1]), ddm=float(dd.iloc[-40:].min()), rat=float(rat.iloc[-1]), rmn=float(rat.iloc[-40:].min()), m5=float(m5.iloc[-1]), m20=float(m20.iloc[-1]), need=float(mn.iloc[-1] * 1.1), half=float(pk.iloc[-1] / 2), pk=float(pk.iloc[-1]),
                c=float(c.iloc[-1]), ma=float(ma.iloc[-1]), up=float(m20.iloc[-1] / mn.iloc[-1] - 1), ix=c.index, sig=c.index[sig[-1]] if ago < LIT else None, ago=ago, S=pd.DataFrame({"c": c, "a": m20, "f": m5}).iloc[-250:])


def label(k): return "量縮放量" if k == "on" else "量縮到位"


def tip(d, k):
    if k == "wait": return f"量縮到位 {d:%Y/%m/%d}:大盤跌深 15% 以上,20 日均量縮到一年最高的一半以下;等放量 10% 且站上月線才算止跌提示"
    h = next((x for x in HIST if x[0] == f"{d:%Y/%m/%d}"), None)
    return f"量縮後放量 {d:%Y/%m/%d}:跌深 15%、量縮到一半後回升 10%、站上月線(止跌輔助提示)" + (f"・之後 60 天 {h[1]}、120 天 {h[2]}、240 天 {h[3]}" if h else "")


def detail(k, ds):
    """放大圖點標籤時的內容"""
    if k == "wait": return f"<b>◇ 量縮到位 {ds[0]:%Y/%m/%d}</b><br>跌深 15% 以上,20 日均量縮到一年最高的一半以下。<br>還在等:均量從低點回升 10%、收盤站上月線"
    H = {x[0]: x for x in HIST}; R = []
    for d in ds:
        h = H.get(f"{d:%Y/%m/%d}"); R.append(f"<b>{d:%Y/%m/%d}</b>" + (f":60 天 {h[1]}・120 天 {h[2]}・240 天 {h[3]}{'・又破底' if h[4] else ''}" if h else ":剛成立,還沒有結果"))
    return f"<b>◆ 量縮後放量{f' × {len(ds)} 次' if len(ds) > 1 else ''}</b><br>" + "<br>".join(R) + ("<br>靠很近,其實是同一個底部區" if len(ds) > 1 else "") + "<br><small>止跌輔助提示,不影響買賣規則</small>"


def _chart(q):
    S = q["S"]; W, H, L, R = 360, 250, 40, 8; n = len(S); X = lambda i: L + i * (W - L - R) / (n - 1); a0, a1, b0, b1 = 8, 104, 128, 226
    lo, hi = S.c.min() * .98, S.c.max() * 1.02; top = max(S.f.max(), S.a.max()) * 1.05; Y = lambda v: a1 - (v - lo) / (hi - lo) * (a1 - a0); Z = lambda v: b1 - v / top * (b1 - b0)
    pl = lambda s, f, c, w: f"<polyline fill='none' stroke='{c}' stroke-width='{w}' points='" + " ".join(f"{X(i):.1f},{f(v):.1f}" for i, v in enumerate(s) if v == v) + "'/>"
    g = "".join(f"<line x1='{L}' x2='{W - R}' y1='{f(v):.1f}' y2='{f(v):.1f}' stroke='#eee'/><text x='{L - 4}' y='{f(v) + 4:.1f}' font-size='11' fill='#777' text-anchor='end'>{t}</text>"
                for f, v, t in [(Y, v, f"{v / 1000:.0f}k") for v in range(int(lo // 10000 + 1) * 10000, int(hi), 10000)] + [(Z, 0, "0"), (Z, q["pk"], f"{q['pk'] / 1e4:.1f}兆")])
    lm = None
    for i, d in enumerate(S.index):
        if lm is not None and d.month != lm and d.month % 3 == 1: g += f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1='{a0}' y2='{b1}' stroke='#f3f3f3'/>" + (f"<text x='{X(i):.1f}' y='{H - 8}' font-size='11' fill='#777' text-anchor='middle'>{d:%y/%m}</text>" if X(i) < W - 20 else "")
        lm = d.month
    g += f"<line x1='{L}' x2='{W - R}' y1='{Z(q['half']):.1f}' y2='{Z(q['half']):.1f}' stroke='#c62828' stroke-dasharray='5 3'/><text x='{L + 4}' y='{Z(q['half']) + 13:.1f}' font-size='11' fill='#c62828'>一半 {q['half']:,.0f} 億</text>"
    return (f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='加權指數與 20 日均量近一年'>{g}{pl(S.c, Y, '#1a5fb4', 1.8)}{pl(S.f, Z, '#e8b878', 1)}{pl(S.a, Z, '#c0571b', 2)}<circle cx='{X(n - 1):.1f}' cy='{Z(q['m20']):.1f}' r='3.5' fill='#c0571b'/></svg>"
            "<small class=vlg><b style='color:#1a5fb4'>━ 加權指數</b>　<b style='color:#c0571b'>━ 20 日均量</b>　<span style='color:#a86a1c'>━ 5 日均量</span>　<span style='color:#c62828'>┅ 一年最高均量的一半</span></small>")


def _combo(q):
    """成立那天(還沒成立 = 今天)往前 60 個交易日內,落底組合第 1~7 名亮過沒有 → 最近一次成立日;沒有 = None"""
    import cond3
    return cond3.recent(q["ix"], q["ix"].get_loc(q["sig"]) if q["sig"] is not None else len(q["ix"]) - 1)


def html(q):
    """→ (低檔訊號燈的按鈕, 彈窗)"""
    if not q: return "", ""
    k = q["k"]; n = sum(k); lit = q["sig"] is not None; f = lambda ok: "✔" if ok else "✘"; near = k[0]
    sub = (f"{q['sig']:%m/%d} 四個條件成立・第 {q['ago'] + 1} 天" if lit else "大盤沒有跌深 15%,先不看" if not near else
           "量縮到位,等放量" if k[1] and not k[2] else "已放量,等站上月線" if k[1] and k[2] else f"量還沒縮到一半(最低 {q['rmn']:.0%})")
    cb = _combo(q); ct = (f"✔ 前 3 個月有組合燈({cb:%m/%d}),比較可信" if cb is not None else "✘ 前 3 個月沒有組合燈,小心假止跌") if lit else (f"組合燈 {cb:%m/%d} 已成立 ✔,放量後會比較可信" if cb is not None else "前 3 個月沒有組合燈 ✘,放量後也要小心")
    chip = (f"<a{' data-z=1' if lit else ''} href='#' class='lchip vlp' title='點一下看四個條件、走勢圖和回測'>🌊 量縮後放量 <b>{n}</b>/4・{sub}"
            + (f"<small> {f(k[0])}跌深 {f(k[1])}量縮 {f(k[2])}放量 {f(k[3])}站上月線<br>{ct}</small>" if near or lit else "") + "</a>")
    C = [("跌深", "近 40 日內,離一年高點跌過 15% 以上", f"現在 {q['dd']:.1%},最深 {q['ddm']:.1%}"), ("量縮到極致", "20 日均量曾縮到一年最高時的一半以下", f"現在是最高時的 {q['rat']:.0%},近 40 日最低 {q['rmn']:.0%}"),
         ("開始放量", "均量比近 40 日最低點多 10% 以上,而且 5 日均量 > 20 日均量", f"20 日 {q['m20']:,.0f} 億(比低點多 {q['up']:.0%},要到 {q['need']:,.0f} 億)・5 日 {q['m5']:,.0f} 億"), ("站上月線", "收盤高於 20 日均線", f"收盤 {q['c']:,.0f},月線 {q['ma']:,.0f}")]
    li = "".join(f"<div class='vlc {'y' if o else 'n'}'><i>{f(o)}</i><div><b>{a}</b><small>{b}</small><span>{d}</span></div></div>" for o, (a, b, d) in zip(k, C))
    tb = "".join(f"<tr class='{r[9]}'>" + "".join(f"<td>{x}" for x in r[:9]) + "</tr>" for r in BT); hs = "".join(f"<tr><td>{d}" + "".join(f"<td style='color:{'#c0392b' if x[0] == '+' else '#1a7f37'}'>{x}" for x in (a, b, c)) + f"<td>{'又破底' if z else '沒有'}</tr>" for d, a, b, c, z in HIST)
    box = ("<style>.vlp{cursor:pointer}#vlm{position:fixed;inset:0;z-index:9990;background:rgba(0,0,0,.5);display:none;align-items:flex-start;justify-content:center;padding:1vh 0;overflow:auto}#vlm.on{display:flex}.vlw{background:#fff;color:#222;width:min(720px,97vw);max-height:98vh;overflow:auto;border-radius:12px;padding:10px 14px;box-sizing:border-box;font-size:14px;line-height:1.55}.vlh{display:flex;align-items:center;gap:8px}.vlh b{font-size:17px}.vlh .x{margin-left:auto;min-width:44px;min-height:40px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:8px;font-size:16px;cursor:pointer}"
           ".vls{border-radius:10px;padding:7px 12px;margin:8px 0;font-weight:800;background:#eef0f3}.vls.on{background:#e60000;color:#fff}.vlc{display:flex;gap:10px;border:1px solid #dde5f2;border-left:5px solid #b9bec6;border-radius:10px;padding:6px 10px;margin:6px 0}.vlc.y{border-left-color:#e60000}.vlc i{font-style:normal;font-weight:900;font-size:18px;color:#8a8f98}.vlc.y i{color:#e60000}.vlc small{display:block;color:#666;font-size:12px}.vlc span{display:block;font-variant-numeric:tabular-nums}"
           ".vlk{border-radius:10px;padding:7px 12px;margin:8px 0;background:#eaf7ee;border:1px solid #9fd3b0}.vlk.n{background:#fff4e5;border-color:#f2c27a}.vlk small{display:block;color:#555;font-size:12px}.vlw svg{width:100%;height:auto;display:block;margin-top:8px}.vlg{color:#666;display:block}.vlw h4{margin:12px 0 4px;font-size:15px}.vlw .w{overflow-x:auto}.vlw table{border-collapse:collapse;width:100%;font-size:12.5px}.vlw th,.vlw td{padding:4px 7px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap;position:static;background:none;color:#222}.vlw th:first-child,.vlw td:first-child{text-align:left}.vlw tr.g td{background:#eaf7ee}.vlw tr.r td{background:#fdf0ee}.vlw p{margin:6px 0;color:#555;font-size:13px}</style>"
           f"<div id=vlm role=dialog aria-modal=true aria-label=量縮後放量><div class=vlw><div class=vlh><b>🌊 量縮後放量</b><small style='color:#777'>{q['d']:%Y/%m/%d}</small><button type=button class=x aria-label=關閉>✕</button></div><div class='vls{' on' if lit else ''}'>{n}/4・{sub}</div>{li}<div class='vlk {'y' if cb is not None else 'n'}'><b>{ct}</b><small>「落底組合」燈(第 1~7 名)= 大盤跌夠了;「量縮放量」= 開始有人買了。兩個都出現比較可信。</small></div>{_chart(q)}"
           f"<h4>跌深之後,哪種量比較容易止跌</h4><div class=w><table><tr><th rowspan=2>條件<th rowspan=2>筆數<th rowspan=2>60 天內<br>又破底<th colspan=6>120 天後</tr><tr><th>平均<th>勝率<th>賺賠比<th>最差一成<th>2012 前<th>2013 起</tr>{tb}</table></div>"
           "<p><b>有用的是「放量」</b>:只有量縮,之後還有 47% 會再破底;開始放量後降到 18~19%。量縮比例改 45%~55%、跌幅改 10%~20%,破底率都在 10~29%。</p>"
           "<h4>前 3 個月有沒有組合燈,差在哪</h4><div class=w><table><tr><th>量縮放量成立時<th>筆數<th>60 天內<br>又破底<th>120 天<br>平均<th>勝率<th>賺賠比<th>最差一成<th>2014 前<th>2015 起</tr><tr class=g><td><b>前 60 個交易日有組合燈</b><td>4<td><b>0%</b><td><b>+21.2%</b><td>75%<td>12.2<td>+1%<td>+26%<td>+8%</tr><tr class=r><td>前 60 個交易日沒有<td>4<td>25%<td>+11.1%<td>75%<td>1.2<td>−11%<td>+11%<td>—</tr></table></div><p>2008 年起(組合燈的資料從 2008 年開始)。沒有組合燈的 4 次裡,2008/1 之後大跌。兩邊都只有 4 次,只能參考。</p>"
           f"<h4>歷史 11 次</h4><div class=w><table><tr><th>成立日<th>60 天<th>120 天<th>240 天<th>60 天內破底</tr>{hs}</table></div>"
           "<p><b>要注意</b>:11 次裡有 10 次在 2012 年以前,之後只有 2023/2 一次;2008/1 成立後 240 天跌 43%。2008/12、2009/2、2009/4 這三次其實是同一個大底部,拿掉後其餘 8 次 120 天平均只有 +3.6%、勝率 75%、60 天內破底 25%。連假前後量本來就少,可能提早算成量縮。只當止跌的輔助提示,不影響買賣規則。</p><p>隔天開盤買、扣成本 0.47%,40 個交易日內只算第一次;成立後燈亮 20 個交易日。以上是歷史統計/回測,不是投資建議。</p></div></div>"
           "<script>(function(){var M=document.getElementById('vlm');if(!M)return;function c(){M.classList.remove('on');document.body.style.overflow=''}document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.vlp');if(a){e.preventDefault();M.classList.add('on');M.firstChild.scrollTop=0;document.body.style.overflow='hidden';if(window.NAVPOP)NAVPOP()}});M.querySelector('.x').onclick=c;M.addEventListener('click',function(e){if(e.target===M)c()});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&M.classList.contains('on'))c()})})()</script>")
    return chip, box
