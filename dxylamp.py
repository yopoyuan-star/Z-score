"""💵 美元指數估值燈:和加權、ETF 同一套年線乖離法(週收盤距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ 換算價格)+ 5 年走勢圖含估值帶。
回測 2010/10~2026/12 每週、只用當時已知資料:燈號越貴,台股之後 6 個月越弱。只當背景參考,不影響買賣規則。"""
import json
import numpy as np
import pandas as pd

LV = [("很便宜", "#0a7d32", "#fff"), ("便宜", "#d9f2df", "#0a6b2c"), ("合理", "#eef0f3", "#555"), ("偏高", "#fff0dd", "#b35300"), ("非常高", "#ffd9b3", "#a04500")]
SOLID = ("#0a7d32", "#2e9e5b", "#8a8f98", "#e67e22", "#c0571b")        # 匯率區那一列用的實色
# 燈號, 週數, 段數, 台股 6 個月後:平均, 勝率, 賺賠比, 最差一成, 中途跌≥15%, 2018 以前, 2019 起, 美元自己 6 個月後:平均, 上漲
BT = [("很便宜", 2, 1, "+3.3%", "100%", "—", "+2.6%", "0%", "+3.3%", "—", "−1.6%", "0%"), ("便宜", 123, 8, "+12.7%", "88%", "2.33", "−0.5%", "3%", "+1.5%", "+22.1%", "+0.9%", "55%"),
      ("合理", 580, 10, "+6.4%", "74%", "1.52", "−8.0%", "12%", "+2.1%", "+11.6%", "+0.6%", "56%"), ("偏高", 51, 10, "−4.0%", "39%", "0.77", "−17.3%", "44%", "+1.3%", "−8.7%", "+6.3%", "83%"),
      ("非常高", 44, 2, "−3.6%", "41%", "0.67", "−16.9%", "43%", "−6.7%", "−1.0%", "+0.1%", "49%"), ("全部", 800, 1, "+6.2%", "72%", "1.38", "−10.7%", "14%", "+1.6%", "+11.2%", "+1.0%", "57%")]


def weekly(yahoo_hl):
    """週收盤(2006 年底起):Yahoo 日線;抓不到就用基金走勢檔裡的週資料"""
    try:
        d = yahoo_hl("DX-Y.NYB", retries=1, start=1136073600, min_len=2000)
        if d is not None: return d.Close.dropna()
    except Exception as e: print("美元指數長資料失敗", e)
    try:
        f = json.load(open("docs/funds_ch.json", encoding="utf8")); i, v = f["b"]["美元指數"]
        return pd.Series(v, index=pd.to_datetime(f["t"][i:i + len(v)]), dtype=float).dropna()
    except Exception as e: print("美元指數備用資料失敗", e); return None


def calc(cl, last=None):
    """cl = 收盤(日或週);last = (日期, 最新價),比 cl 新就補上"""
    if cl is None or not len(cl): return None
    if last is not None and last[0] >= cl.index[-1] - pd.Timedelta(days=6): cl = pd.concat([cl[cl.index < last[0].normalize()], pd.Series([float(last[1])], [last[0].normalize()])])
    w = cl.resample("W-FRI").last().dropna(); ma = w.rolling(48).mean(); dv = w / ma - 1
    mu, sd = dv.rolling(260, min_periods=152).mean(), dv.rolling(260, min_periods=152).std()
    if len(w) < 210 or mu.iloc[-1] != mu.iloc[-1]: return None
    P = [float(ma.iloc[-1] * (1 + mu.iloc[-1] + k * sd.iloc[-1])) for k in (-2, -1, 0, 1, 2)]; px = float(w.iloc[-1])
    B = pd.DataFrame({"c": w, **{f"b{j}": ma * (1 + mu + k * sd) for j, k in enumerate((-2, -1, 0, 1, 2))}}).dropna().iloc[-260:]
    return dict(px=px, P=P, lv=0 if px <= P[0] else 1 if px <= P[1] else 2 if px <= P[3] else 3 if px <= P[4] else 4, B=B)


def chart(B):
    W, H, L, R, T, Bt = 420, 210, 32, 8, 8, 20
    lo, hi = float(B.min().min()) * .985, float(B.max().max()) * 1.01; n = len(B)
    X = lambda i: L + i * (W - L - R) / max(n - 1, 1); Y = lambda v: T + (hi - v) / (hi - lo) * (H - T - Bt)
    pl = lambda c: " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(B[c]))
    zn = lambda a, b, c: f"<polygon fill='{c}' points='{pl(a)} " + " ".join(reversed(pl(b).split(" "))) + "'/>"
    g = zn("b0", "b1", "rgba(46,158,91,.16)") + zn("b3", "b4", "rgba(240,140,60,.16)")
    for v in range(int(np.ceil(lo / 5) * 5), int(hi) + 1, 5):
        g += f"<line x1={L} x2={W - R} y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='#eee'/><text x={L - 4} y='{Y(v) + 4:.1f}' font-size=11 fill='#888' text-anchor=end>{v}</text>"
    for y in sorted({d.year for d in B.index})[1:]:
        i = int(np.searchsorted(B.index, pd.Timestamp(y, 1, 1)))
        if i < n: g += f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1={T} y2={H - Bt} stroke='#f2f2f2'/>" + (f"<text x='{X(i):.1f}' y={H - 6} font-size=11 fill='#888' text-anchor=middle>{y}</text>" if X(i) < W - 20 else "")
    for k, c, d in (("b0", "#0a7d32", ""), ("b1", "#5bbf7f", "4 3"), ("b2", "#888", "4 3"), ("b3", "#e8963c", "4 3"), ("b4", "#c0571b", "")):
        g += f"<polyline fill=none stroke='{c}' stroke-width=1.2 stroke-dasharray='{d}' points='{pl(k)}'/>"
    g += f"<polyline fill=none stroke='#1a5fb4' stroke-width=2 points='{pl('c')}'/><circle cx='{X(n - 1):.1f}' cy='{Y(B.c.iloc[-1]):.1f}' r=3.5 fill='#1a5fb4'/>"
    js = json.dumps({"d": [f"{d:%Y/%m/%d}" for d in B.index], "v": [[round(float(x), 2) for x in r] for r in B.to_numpy()]}, separators=(",", ":"))
    return (f"<div class=dxlc><svg id=dxlsv viewBox='0 0 {W} {H}' role=img aria-label='美元指數近 5 年週線與估值帶'>{g}<line id=dxlcl y1={T} y2={H - Bt} stroke='#999' stroke-dasharray='2 2' style='display:none'/></svg><div class=dxltp id=dxltp></div></div>"
            "<script>(function(){var D=" + js + f",L={L},R={R},W={W},S=document.getElementById('dxlsv'),t=document.getElementById('dxltp'),c=document.getElementById('dxlcl'),N=['很便宜','便宜','合理','偏高','非常高'];if(!S)return;"
            "function mv(e){var r=S.getBoundingClientRect(),s=r.width/W,x=(e.touches?e.touches[0].clientX:e.clientX)-r.left,n=D.d.length-1,i=Math.max(0,Math.min(n,Math.round((x/s-L)/((W-L-R)/n)))),a=D.v[i],p=L+i*(W-L-R)/n,v=a[0],k=v<=a[1]?0:v<=a[2]?1:v<=a[4]?2:v<=a[5]?3:4;"
            "c.setAttribute('x1',p);c.setAttribute('x2',p);c.style.display='';t.innerHTML='<b>'+D.d[i]+'</b> <b style=\"color:#1a5fb4\">'+v.toFixed(2)+'</b> → '+N[k]+'<br><small>便宜 '+a[2].toFixed(1)+'・合理 '+a[3].toFixed(1)+'・偏高 '+a[4].toFixed(1)+'</small>';t.style.display='block';var l=p*s+10;if(l+t.offsetWidth>r.width)l=p*s-t.offsetWidth-10;t.style.left=Math.max(0,l)+'px'}"
            "S.addEventListener('mousemove',mv);S.addEventListener('touchstart',mv,{passive:true});S.addEventListener('touchmove',mv,{passive:true});S.addEventListener('mouseleave',function(){t.style.display='none';c.style.display='none'})})()</script>")


def html(q):
    P, px, lv = q["P"], q["px"], q["lv"]; lo, hi = min(P[0], px) * .985, max(P[4], px) * 1.01; pos = lambda v: (v - lo) / (hi - lo) * 100
    seg = "".join(f"<i style='left:{pos(a):.2f}%;width:{pos(b) - pos(a):.2f}%;background:{c}'></i>" for a, b, c in
                  ((lo, P[0], "#0a7d32"), (P[0], P[1], "#8fd3a5"), (P[1], P[3], "#e3e6ea"), (P[3], P[4], "#f7c48c"), (P[4], hi, "#f08c3c")))
    tk = "".join(f"<span style='left:{pos(p):.2f}%'>{n[0]}<br><b>{p:.1f}</b></span>" for n, p in zip(LV, P))
    t, bg, fg = LV[lv]; b = BT[lv]; tip = "台股順風" if lv <= 1 else "中性" if lv == 2 else "台股逆風"
    H = ("燈號", "平均", "勝率", "賺賠比", "最差一成", "中途跌<br>15% 以上", "2018<br>以前", "2019<br>起", "筆數<br>(週)")
    tb = "".join(f"<tr{' class=on' if i == lv else ''}><td>{r[0]}" + "".join(f"<td>{x}" for x in (r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[1])) + "</tr>" for i, r in enumerate(BT))
    return ("<style>.dxl{border:1.5px solid #c9b8ec;border-radius:12px;padding:7px 10px;margin:6px 0;background:#fcfaff;color:#222;font-size:13px}.dxlh{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}.dxlh .l{padding:1px 12px;border-radius:999px;font-weight:900;font-size:15px}"
            ".dxlb{position:relative;height:70px;margin:2px 14px 0}.dxlb .bar{position:absolute;left:0;right:0;top:24px;height:10px;border-radius:5px;overflow:hidden}.dxlb .bar i{position:absolute;top:0;bottom:0}.dxlb span{position:absolute;top:37px;transform:translateX(-50%);text-align:center;font-size:11px;color:#666;white-space:nowrap;line-height:1.3}"
            ".dxlb .n{top:0;font-size:12px;font-weight:900;color:#1a5fb4}.dxlb .n:after{content:'';display:block;width:0;border:5px solid transparent;border-top-color:#1a5fb4;margin:0 auto}"
            ".dxlc{position:relative}.dxlc svg{width:100%;height:auto;display:block;background:#fff;border-radius:8px}.dxltp{display:none;position:absolute;top:6px;z-index:5;background:rgba(255,255,255,.96);border:1px solid #bbb;border-radius:6px;padding:2px 7px;font-size:12px;line-height:1.45;pointer-events:none;white-space:nowrap}"
            ".dxl summary{cursor:pointer;color:#1a5fb4;font-weight:700;padding:6px 0}.dxl .w{overflow-x:auto}.dxl table{border-collapse:collapse;font-size:12px;width:100%}.dxl th,.dxl td{padding:4px 6px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap;position:static;background:none}.dxl th:first-child,.dxl td:first-child{text-align:left}.dxl tr.on td{background:#fff3d6;font-weight:800}.dxl p{margin:6px 0;color:#555;font-size:12px;line-height:1.6}</style>"
            f"<div class=dxl id=dxl><div class=dxlh>💵 <b>美元指數估值燈</b><span class=l style='background:{bg};color:{fg}'>{t}</span><b style='color:{'#0a6b2c' if lv <= 1 else '#555' if lv == 2 else '#b35300'}'>{tip}</b><small style='color:#888'>距合理價 {(px / P[2] - 1) * 100:+.1f}%</small></div>"
            f"<div class=dxlb><span class=n style='left:{pos(px):.2f}%'>現在 {px:.2f}</span><div class=bar>{seg}</div>{tk}</div>"
            "<small style='color:#666'>📈 近 5 年週線+估值帶:<span style='color:#1a5fb4'>━ 收盤</span>　<span style='color:#0a7d32'>綠 = 便宜區</span>　<span style='color:#c0571b'>橘 = 偏高區</span>(點圖看數字)</small>" + chart(q["B"]) +
            f"<details><summary>每種燈號之後,台股 6 個月怎麼走</summary><div class=w><table><tr>{''.join(f'<th>{h}' for h in H)}</tr>{tb}</table></div>"
            f"<p><b>「{b[0]}」不代表美元會跌</b>:過去同樣燈號時,美元指數自己 6 個月後平均 {b[10]}、上漲機率 {b[11]}。"
            f"<br><b>要注意</b>:這是每週統計,前後週重疊;「{b[0]}」其實只有 {b[2]} 段行情,樣本很少。沒有扣交易成本。只當背景參考,不影響買賣規則。"
            "<br><b>方法</b>:週收盤距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ 換算價格(和加權、ETF 估值燈同一套)。回測 2010/10~2026/12,每週只用當時已知的資料。以上是歷史統計/回測,不是投資建議。</p></details></div>")
