"""💵 美元指數:估值燈(年線乖離法,和加權、ETF 同一套)+ 五線譜(近 3.5 年回歸 ±1σ/2σ)+ 樂活通道(20 週均線 ±2σ),可切換、可放大到 20 年。
回測 2003/12~2026/12 每週、只用當時已知資料。2027-01-02 補上 2003~2010 的資料後更正:「美元偏高 = 台股弱」只在 2016 年以後成立。
進出規則單獨用比一直抱好,但加進 6/6 反而變差 → 只當背景參考,不影響買賣規則。"""
import json
import numpy as np
import pandas as pd

LV = [("很便宜", "#0a7d32", "#fff"), ("便宜", "#d9f2df", "#0a6b2c"), ("合理", "#eef0f3", "#555"), ("偏高", "#fff0dd", "#b35300"), ("非常高", "#ffd9b3", "#a04500")]
SOLID = ("#0a7d32", "#2e9e5b", "#8a8f98", "#e67e22", "#c0571b")        # 匯率區那一列用的實色
N5 = 182                                                               # 五線譜:3.5 年 = 182 週
# 位置, 台股 6 個月後:平均, 勝率, 賺賠比, 最差一成, 中途跌≥15%, 2015 以前, 2016 起, 週數, 段數, 美元自己 6 個月後平均, 上漲
BT = [("很便宜", "+3.3%", "100%", "—", "+2.8%", "0%", "—", "+3.3%", 2, 1, "−2.4%", "0%"), ("便宜", "+8.3%", "79%", "1.06", "−14.4%", "11%", "−7.4%", "+14.1%", 167, 13, "+2.3%", "63%"),
      ("合理", "+4.9%", "70%", "1.15", "−10.3%", "14%", "+1.2%", "+9.5%", 824, 16, "+0.1%", "49%"), ("偏高", "+3.2%", "64%", "0.93", "−16.5%", "27%", "+6.9%", "−7.0%", 113, 15, "+2.1%", "58%"),
      ("非常高", "+10.6%", "61%", "1.92", "−17.2%", "36%", "+16.5%", "−0.6%", 70, 5, "−2.0%", "36%"), ("全部", "+5.6%", "70%", "1.16", "−12.3%", "16%", "+2.5%", "+9.1%", 1176, 1, "+0.5%", "51%")]
# 規則, 筆數, 平均, 勝率, 賺賠比, 最差一成, 20 年變幾倍, 年化, 最大回落, 前半年化, 後半年化, 樣式
RT = [("一直抱加權(對照)", 1, "+393%", "—", "—", "—", "4.9", "+8.3%", "−57%", "+0.7%", "+15.3%", ""), ("<b>五線 +1σ 以上賣,回到 +1σ 以下買回</b>", 28, "+11.9%", "64%", "4.20", "−4.6%", "<b>7.3</b>", "+10.4%", "−35%", "+2.5%", "+17.7%", "g"),
      ("樂活突破上緣賣,跌破中線買回", 18, "+12.9%", "61%", "3.19", "−9.0%", "5.9", "+9.3%", "−33%", "+4.6%", "+13.3%", ""), ("五線 +1σ 且樂活 80% 以上賣,樂活破中線買回", 16, "+21.2%", "56%", "4.58", "−11.7%", "6.5", "+9.8%", "−38%", "+1.3%", "+17.6%", ""),
      ("估值燈偏高賣,離開偏高買回", 16, "+15.6%", "56%", "5.87", "−6.6%", "6.4", "+9.7%", "−34%", "+1.7%", "+17.0%", ""), ("樂活突破上緣賣,跌破下緣才買回", 13, "+10.7%", "77%", "1.43", "−9.0%", "3.1", "+5.8%", "−32%", "−0.2%", "+11.2%", "r"),
      ("<b>6/6(出場放現金)</b>", 9, "+36.0%", "89%", "12.16", "+3.9%", "<b>12.1</b>", "+13.3%", "−23%", "+8.6%", "+17.3%", "g"), ("6/6 + 五線規則", 20, "+13.6%", "80%", "5.65", "−1.9%", "8.8", "+11.5%", "−22%", "+4.4%", "+17.9%", "r"),
      ("6/6 + 樂活規則", 17, "+15.7%", "82%", "2.43", "−6.0%", "8.7", "+11.4%", "−25%", "+7.6%", "+14.6%", "r")]
RU = [("一直抱美元指數(對照)", 1, "+27.0%", "—", "—", "—", "1.27", "+1.2%", "−18%", "+1.3%", "+1.0%", ""), ("<b>估值燈便宜買,偏高賣</b>", 8, "+4.9%", "100%", "—", "+1.5%", "<b>1.46</b>", "+1.9%", "−9%", "+1.7%", "+2.0%", "g"),
      ("五線低於 −1σ 後、樂活站回中線買;五線 +1σ 以上且樂活跌破中線賣", 4, "+9.4%", "100%", "—", "+4.2%", "1.43", "+1.8%", "−16%", "+2.3%", "+1.3%", ""), ("五線 −1σ 買,+1σ 賣", 6, "+2.2%", "83%", "0.80", "−1.9%", "1.13", "+0.6%", "−14%", "+0.9%", "+0.3%", ""),
      ("樂活突破上緣買,跌破下緣賣", 13, "+0.9%", "54%", "1.23", "−5.2%", "1.10", "+0.5%", "−23%", "+1.6%", "−0.6%", ""), ("樂活 20% 以下買,80% 以上賣", 21, "−1.0%", "57%", "0.40", "−8.1%", "0.79", "−1.2%", "−26%", "−1.7%", "−0.7%", "r")]


def weekly(yahoo_hl):
    """收盤(1999 年起):Yahoo 日線;抓不到就用 data/macro/dxy_weekly.csv(1999~2006 由六種匯率依官方權重算出)"""
    old = None
    try:
        d = pd.read_csv("data/macro/dxy_weekly.csv", parse_dates=["date"]); old = pd.Series(d.v.astype(float).values, index=d.date)
    except Exception as e: print("美元指數備用資料失敗", e)
    try:
        d = yahoo_hl("DX-Y.NYB", retries=1, start=915148800, min_len=2000)
        if d is not None:
            c = d.Close.dropna(); return c if old is None else pd.concat([old[old.index < c.index[0]], c])
    except Exception as e: print("美元指數長資料失敗", e)
    return old


def calc(cl, last=None):
    """cl = 收盤(日或週);last = (日期, 最新價),比 cl 新就補上"""
    if cl is None or not len(cl): return None
    if last is not None and last[0] >= cl.index[-1] - pd.Timedelta(days=6): cl = pd.concat([cl[cl.index < last[0].normalize()], pd.Series([float(last[1])], [last[0].normalize()])])
    w = cl.resample("W-FRI").last().ffill().dropna()
    if len(w) < 260: return None
    ma = w.rolling(48).mean(); dv = w / ma - 1; mu, sd = dv.rolling(260, min_periods=152).mean(), dv.rolling(260, min_periods=152).std()
    v = w.to_numpy(); X = np.arange(N5) - (N5 - 1) / 2; sx = (X ** 2).sum(); lm, ls = np.full(len(v), np.nan), np.full(len(v), np.nan); b = 0.0
    for i in range(N5 - 1, len(v)):
        y = v[i - N5 + 1:i + 1]; b = (X * (y - y.mean())).sum() / sx; f = y.mean() + b * X; lm[i] = f[-1]; ls[i] = (y - f).std()
    B = pd.DataFrame({"c": w, "fm": ma * (1 + mu), "fs": ma * sd, "lm": lm, "ls": ls, "tm": w.rolling(20).mean(), "ts": w.rolling(20).std()}).iloc[-1044:]
    z = B.iloc[-1]; P = [float(z.fm + k * z.fs) for k in (-2, -1, 0, 1, 2)]; px = float(z.c)
    return dict(px=px, P=P, lv=0 if px <= P[0] else 1 if px <= P[1] else 2 if px <= P[3] else 3 if px <= P[4] else 4, B=B, b=float(b), z5=float((px - z.lm) / z.ls), ch=float((px - z.tm + 2 * z.ts) / (4 * z.ts)))


def _table(R, head):
    H = ("筆數", "平均", "勝率", "賺賠比", "最差<br>一成", "變成<br>幾倍", "年化", "最大<br>回落", "前半<br>年化", "後半<br>年化")
    return (f"<div class=w><table><tr><th>{head}" + "".join(f"<th>{h}" for h in H) + "</tr>" + "".join(f"<tr class='{r[11]}'><td class=rn>{r[0]}" + "".join(f"<td>{x}" for x in r[1:11]) + "</tr>" for r in R) + "</table></div>")


def rules(q):
    z, c = q["z5"], q["ch"]; s1 = "出場中" if z >= 1 else "可以抱"
    return (f"<div class=dxlr><p class=dxlk><b>結論:不要加進 6/6。</b>6/6(出場放現金)20 年 12.1 倍,再加美元規則只剩 8.7~8.8 倍;差最多的是 2009/2~5 月大反彈時被叫出場,少賺約 50%。</p>"
            f"<p>現在:五線 <b>{z:+.1f}σ</b>、樂活 <b>{c:.0%}</b> → 五線規則是「{s1}」。</p><h4>拿來決定台股(加權)進出</h4>{_table(RT, '規則')}"
            "<p>單獨用時,五線規則比一直抱好(7.3 倍對 4.9 倍,最大回落 −35% 對 −57%)。門檻從 0.5σ 換到 2σ 都是 5.8~7.3 倍,不是剛好挑到;但用 3~5 年回歸時只有 4.8~6.0 倍,優勢不算大。</p>"
            f"<h4>買賣美元本身</h4>{_table(RU, '規則')}<p>美元長期沒什麼方向,最好的規則一年也只賺約 1.9%,而且只有 8 筆,樣本太少。</p>"
            "<p><b>怎麼測</b>:2006/12~2026/12,週五收盤出現訊號,台股用下一個交易日開盤買賣、美元用下一週收盤,每次扣成本 0.47%;不含股息,空手時放現金不算利息。前半到 2016/6。1999~2006 的美元指數用六種匯率依官方權重算出。以上是歷史統計/回測,不是投資建議。</p></div>")


def html(q):
    P, px, lv = q["P"], q["px"], q["lv"]; lo, hi = min(P[0], px) * .985, max(P[4], px) * 1.01; pos = lambda v: (v - lo) / (hi - lo) * 100; B = q["B"]
    seg = "".join(f"<i style='left:{pos(a):.2f}%;width:{pos(b) - pos(a):.2f}%;background:{c}'></i>" for a, b, c in
                  ((lo, P[0], "#0a7d32"), (P[0], P[1], "#8fd3a5"), (P[1], P[3], "#e3e6ea"), (P[3], P[4], "#f7c48c"), (P[4], hi, "#f08c3c")))
    tk = "".join(f"<span style='left:{pos(p):.2f}%'>{n[0]}<br><b>{p:.1f}</b></span>" for n, p in zip(LV, P))
    t, bg, fg = LV[lv]; b = BT[lv]; tip = "近 10 年台股偏順" if lv <= 1 else "中性" if lv == 2 else "近 10 年台股偏逆"
    H = ("燈號", "平均", "勝率", "賺賠比", "最差一成", "中途跌<br>15% 以上", "2015<br>以前", "2016<br>起", "週數")
    tb = "".join(f"<tr{' class=on' if i == lv else ''}>" + "".join(f"<td>{x}" for x in r[:9]) + "</tr>" for i, r in enumerate(BT))
    z = q["z5"]; n5 = "極度樂觀" if z >= 2 else "樂觀" if z >= 1 else "極度悲觀" if z <= -2 else "悲觀" if z <= -1 else "正常"; c = q["ch"]; nc = "超過上緣" if c > 1 else "貼近上緣" if c >= .8 else "跌破下緣" if c < 0 else "貼近下緣" if c <= .2 else "通道中間"
    js = json.dumps({"s": f"{B.index[0]:%Y-%m-%d}", "b": round(q["b"], 5), "v": [[None if x != x else round(float(x), 2) for x in r] for r in B.to_numpy()]}, separators=(",", ":"))
    tabs = "<div class=dxlt><button type=button data-m=f>估值帶</button><button type=button data-m=l>五線譜</button><button type=button data-m=t>樂活通道</button></div>"
    return ("<style>.dxl{border:1.5px solid #c9b8ec;border-radius:12px;padding:7px 10px;margin:6px 0;background:#fcfaff;color:#222;font-size:13px}.dxlh{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px}.dxlh .l{padding:1px 12px;border-radius:999px;font-weight:900;font-size:15px}"
            ".dxlb{position:relative;height:70px;margin:2px 14px 0}.dxlb .bar{position:absolute;left:0;right:0;top:24px;height:10px;border-radius:5px;overflow:hidden}.dxlb .bar i{position:absolute;top:0;bottom:0}.dxlb span{position:absolute;top:37px;transform:translateX(-50%);text-align:center;font-size:11px;color:#666;white-space:nowrap;line-height:1.3}"
            ".dxlb .n{top:0;font-size:12px;font-weight:900;color:#1a5fb4}.dxlb .n:after{content:'';display:block;width:0;border:5px solid transparent;border-top-color:#1a5fb4;margin:0 auto}"
            ".dxlt{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin:6px 0}.dxlt button,.dxlg button,.dxlz{min-height:38px;border:1.5px solid #6a3fb5;background:#fff;color:#6a3fb5;border-radius:8px;font:inherit;font-weight:800;cursor:pointer;padding:2px 8px}.dxlt button.on,.dxlg button.on{background:#6a3fb5;color:#fff}.dxlz{width:100%;margin:6px 0;border-color:#1a5fb4;color:#1a5fb4}"
            ".dxlg{display:flex;gap:5px;margin:6px 0;flex-wrap:wrap}.dxlg button{flex:1 1 52px}.dxl5{display:flex;flex-wrap:wrap;gap:3px 14px;margin:4px 0;font-size:13px}.dxlc{position:relative}.dxlc svg{width:100%;height:auto;display:block;background:#fff;border-radius:8px;touch-action:pan-y}.dxltp{display:none;position:absolute;top:4px;z-index:5;background:rgba(255,255,255,.96);border:1px solid #bbb;border-radius:6px;padding:2px 7px;font-size:12px;line-height:1.45;pointer-events:none;white-space:nowrap;color:#222}.dxll{display:block;color:#666;font-size:12px;line-height:1.6;min-height:38px}"
            ".dxl summary,.dxlm summary{cursor:pointer;color:#1a5fb4;font-weight:700;padding:6px 0;margin:0}.dxl .w,.dxlm .w{overflow-x:auto}.dxl table,.dxlm table{border-collapse:collapse;font-size:12px;width:100%}.dxl th,.dxl td,.dxlm th,.dxlm td{padding:4px 6px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap;position:static;background:none}.dxl th:first-child,.dxl td:first-child,.dxlm th:first-child,.dxlm td:first-child{text-align:left}.dxlm td.rn{white-space:normal;min-width:150px;max-width:230px;position:sticky;left:0;background:#fff}.dxlm tr.g td{background:#eaf7ee}.dxlm tr.r td{background:#fdf0ee}.dxl tr.on td{background:#fff3d6;font-weight:800}.dxl p,.dxlm p{margin:6px 0;color:#555;font-size:12.5px;line-height:1.6}.dxlk{background:#fff3d6;border-radius:8px;padding:6px 10px;color:#333!important}.dxlr h4{margin:10px 0 4px;font-size:14px}"
            ".dxlm{position:fixed;inset:0;z-index:9990;background:rgba(0,0,0,.5);display:none;align-items:flex-start;justify-content:center;padding:1vh 0;overflow:auto}.dxlm.on{display:flex}.dxlw{background:#fff;color:#222;width:min(1060px,98vw);max-height:98vh;overflow:auto;border-radius:12px;padding:10px 12px;box-sizing:border-box;font-size:13px}.dxlw .hh{display:flex;align-items:center;gap:8px}.dxlw .hh b{font-size:16px}.dxlw .x{margin-left:auto;min-width:44px;min-height:40px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:8px;font-size:16px;cursor:pointer}.dxlp{display:flex;align-items:center;gap:8px;font-size:12px;color:#666}.dxlp input{flex:1;min-width:0;height:32px;accent-color:#6a3fb5}</style>"
            f"<div class=dxl id=dxl><div class=dxlh>💵 <b>美元指數估值燈</b><span class=l style='background:{bg};color:{fg}'>{t}</span><b style='color:{'#0a6b2c' if lv <= 1 else '#555' if lv == 2 else '#b35300'}'>{tip}</b><small style='color:#888'>距合理價 {(px / P[2] - 1) * 100:+.1f}%</small></div>"
            f"<div class=dxlb><span class=n style='left:{pos(px):.2f}%'>現在 {px:.2f}</span><div class=bar>{seg}</div>{tk}</div>"
            f"<div class=dxl5><span>🎼 五線譜 <b>{z:+.1f}σ {n5}</b></span><span>🛤 樂活 <b>{c:.0%} {nc}</b></span></div>"
            f"{tabs}<div class=dxlc id=dxl1></div><small class=dxll id=dxll1></small><button type=button class=dxlz id=dxlz>🔍 放大・最多看 20 年・進出規則測試</button>"
            f"<details><summary>每種燈號之後,台股 6 個月怎麼走</summary><div class=w><table><tr>{''.join(f'<th>{h}' for h in H)}</tr>{tb}</table></div>"
            f"<p><b>2016 年以前和以後剛好相反</b>:美元偏高時,台股之後 6 個月在 2015 以前平均 +6.9%,2016 起是 −7.0%。所以只能說近 10 年偏逆風,不是固定規律。"
            f"<br><b>「{b[0]}」也不代表美元會跌</b>:過去同樣燈號時,美元自己 6 個月後平均 {b[10]}、上漲機率 {b[11]}。"
            f"<br><b>要注意</b>:每週統計、前後週重疊,「{b[0]}」其實只有 {b[9]} 段行情;沒有扣成本,不影響買賣規則。"
            "<br><b>方法</b>:週收盤距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ 換算價格。回測 2003/12~2026/12,每週只用當時已知的資料。以上是歷史統計/回測,不是投資建議。</p></details></div>"
            f"<div class=dxlm id=dxlm role=dialog aria-modal=true aria-label=美元指數走勢放大><div class=dxlw><div class=hh><b>💵 美元指數</b><button type=button class=x aria-label=關閉>✕</button></div>{tabs}<div class=dxlg id=dxlg></div><div class=dxlc id=dxl2></div><div class=dxlp id=dxlp><span>較早</span><input type=range min=0 max=1000 value=1000 aria-label=移動時間><span>最新</span></div><small class=dxll id=dxll2></small>"
            f"<details open><summary>進出規則測試</summary>{rules(q)}</details></div></div>"
            "<script>(function(){var D=" + js + ",V=D.v,N=V.length,T0=Date.parse(D.s),NL=" + str(N5) + ",$=function(i){return document.getElementById(i)};if(!$('dxl1'))return;"
            "var NM={f:['很便宜','便宜','合理','偏高','非常高'],l:['極度悲觀','悲觀','趨勢','樂觀','極度樂觀'],t:['下緣','','中線','','上緣']},CO=['#0a7d32','#5bbf7f','#888','#e8963c','#c0571b'],RG={f:[1,3,5,10,20],l:[3.5,5,10,20],t:[1,3,5,10,20]};"
            "function dt(i){return new Date(T0+i*6048e5).toISOString().slice(0,10).replace(/-/g,'/')}"
            # 第 i 週的 [中線, 1σ];五線 st=1:現在這條直線(只有最近 3.5 年)
            "function bd(m,i,st){var r=V[i];if(m==='f')return [r[1],r[2]];if(m==='t')return [r[5],r[6]];if(st){var k=i-(N-NL);return k<0?[null,null]:[V[N-1][3]-D.b*(N-1-i),V[N-1][4]]}return [r[3],r[4]]}"
            # 規則出場中:五線 ≥ +1σ;樂活 站上上緣後、跌破中線前
            "var OL=V.map(function(r){return r[3]!=null&&r[0]>=r[3]+r[4]}),OT=[],o=false;V.forEach(function(r,i){if(r[5]!=null){if(!o&&r[0]>=r[5]+2*r[6])o=true;else if(o&&r[0]<r[5])o=false}OT.push(o)});"
            "function draw(el,lg,m,yr,end,big){var w=Math.max(280,el.clientWidth||340),W=w,H=big?Math.max(300,Math.min(460,Math.round(innerHeight*.5))):220,L=34,R=8,T=8,B=big&&m!=='f'?34:22,n=Math.min(N,Math.round(yr*52.18)+1),e=Math.max(n-1,Math.min(N-1,end)),a=e-n+1,st=m==='l'&&yr<=3.5&&e===N-1,ks=m==='t'?[-2,0,2]:[-2,-1,0,1,2],lo=1e9,hi=-1e9,i;"
            "for(i=a;i<=e;i++){var x=V[i][0],q=bd(m,i,st);lo=Math.min(lo,x);hi=Math.max(hi,x);if(q[0]!=null&&q[1]!=null){lo=Math.min(lo,q[0]-2*q[1]);hi=Math.max(hi,q[0]+2*q[1])}}var pd=(hi-lo)*.04;lo-=pd;hi+=pd;"
            "var X=function(i){return L+(i-a)*(W-L-R)/Math.max(1,n-1)},Y=function(v){return T+(hi-v)/(hi-lo)*(H-T-B)},g='',s=[1,2,5,10,20].filter(function(z){return (hi-lo)/z<=7})[0]||25;"
            "for(var v=Math.ceil(lo/s)*s;v<hi;v+=s)g+='<line x1='+L+' x2='+(W-R)+' y1='+Y(v)+' y2='+Y(v)+' stroke=\"#eee\"/><text x='+(L-4)+' y='+(Y(v)+4)+' font-size=11 fill=\"#777\" text-anchor=end>'+v+'</text>';"
            "var ev=yr>12?4:yr>7?2:1,py='';for(i=a;i<=e;i++){var d=dt(i),yy=d.slice(0,4),key=yr<=1?d.slice(0,7):yy;if(py&&key!==py&&(yr<=1?(+d.slice(5,7)%3===1):(+yy%ev===0))){g+='<line x1='+X(i)+' x2='+X(i)+' y1='+T+' y2='+(H-B)+' stroke=\"#f1f1f1\"/>';if(X(i)<W-18&&X(i)>L+12)g+='<text x='+X(i)+' y='+(H-6)+' font-size=11 fill=\"#777\" text-anchor=middle>'+(yr<=1?d.slice(2,7):yy)+'</text>'}py=key}"
            "function ln(k){var z='',on=0;for(var i=a;i<=e;i++){var q=bd(m,i,st);if(q[0]==null||q[1]==null){on=0;continue}z+=(on?'L':'M')+X(i).toFixed(1)+','+Y(q[0]+k*q[1]).toFixed(1);on=1}return z}"
            "function zn(k1,k2,c){var f=[],b=[];for(var i=a;i<=e;i++){var q=bd(m,i,st);if(q[0]==null||q[1]==null)continue;f.push(X(i).toFixed(1)+','+Y(q[0]+k1*q[1]).toFixed(1));b.unshift(X(i).toFixed(1)+','+Y(q[0]+k2*q[1]).toFixed(1))}return '<polygon fill=\"'+c+'\" points=\"'+f.concat(b).join(' ')+'\"/>'}"
            "g+=m==='t'?zn(-2,2,'rgba(106,63,181,.08)'):zn(-2,-1,'rgba(46,158,91,.16)')+zn(1,2,'rgba(240,140,60,.16)');ks.forEach(function(k){g+='<path d=\"'+ln(k)+'\" fill=none stroke=\"'+CO[k+2]+'\" stroke-width=\"1.2\"'+(Math.abs(k)===2?'':' stroke-dasharray=\"4 3\"')+'/>'});"
            "var p='';for(i=a;i<=e;i++)p+=(i>a?'L':'M')+X(i).toFixed(1)+','+Y(V[i][0]).toFixed(1);g+='<path d=\"'+p+'\" fill=none stroke=\"#1a5fb4\" stroke-width=\"'+(yr>12?1.6:2)+'\"/><circle cx='+X(e)+' cy='+Y(V[e][0])+' r=3.5 fill=\"#1a5fb4\"/>';"
            "if(big&&m!=='f'){var O=m==='l'?OL:OT,s0=-1;for(i=a;i<=e+1;i++){if(i<=e&&O[i]){if(s0<0)s0=i}else if(s0>=0){g+='<rect x='+X(s0)+' y='+(H-B+3)+' width='+Math.max(1.5,X(i-1)-X(s0)+1)+' height=6 fill=\"#c62828\"/>';s0=-1}}}"
            "el.innerHTML='<svg viewBox=\"0 0 '+W+' '+H+'\" role=img aria-label=\"美元指數 '+({f:'估值帶',l:'五線譜',t:'樂活通道'})[m]+' '+dt(a)+' 到 '+dt(e)+'\">'+g+'<line class=c y1='+T+' y2='+(H-B)+' stroke=\"#999\" stroke-dasharray=\"2 2\" style=\"display:none\"/></svg><div class=dxltp></div>';"
            "lg.innerHTML={f:'<b style=\"color:#1a5fb4\">━ 收盤</b>　<span style=\"color:#0a7d32\">綠 = 便宜區</span>　<span style=\"color:#c0571b\">橘 = 偏高區</span>　每週只用當時已知的資料',l:'<b style=\"color:#1a5fb4\">━ 收盤</b>　<span style=\"color:#0a7d32\">綠 = 悲觀區</span>　<span style=\"color:#c0571b\">橘 = 樂觀區</span>　'+(st?'近 3.5 年回歸直線 ± 1σ / 2σ':'每週各自往回 3.5 年重算,所以是曲線'),t:'<b style=\"color:#1a5fb4\">━ 收盤</b>　<span style=\"color:#6a3fb5\">紫底 = 通道(20 週均線 ± 2σ)</span>　<span style=\"color:#0a7d32\">下緣</span>、<span style=\"color:#c0571b\">上緣</span>'}[m]+(big&&m!=='f'?'<br><span style=\"color:#c62828\">▬ 下方紅條</span> = 規則叫你離開台股的期間('+(m==='l'?'五線 +1σ 以上':'突破上緣後、跌破中線前')+')':'');"
            "var sv=el.querySelector('svg'),tp=el.querySelector('.dxltp'),cl=el.querySelector('.c');function mv(ev){var r=sv.getBoundingClientRect(),k=r.width/W,x=((ev.touches?ev.touches[0].clientX:ev.clientX)-r.left)/k,i=Math.max(a,Math.min(e,a+Math.round((x-L)/((W-L-R)/Math.max(1,n-1))))),q=bd(m,i,st),c=V[i][0],h='<b>'+dt(i)+'</b> <b style=\"color:#1a5fb4\">'+c.toFixed(2)+'</b>';"
            "if(q[0]!=null&&q[1]!=null){var z=(c-q[0])/q[1];if(m==='t')h+=' → 樂活 '+Math.round((z+2)/4*100)+'%<br><small>下緣 '+(q[0]-2*q[1]).toFixed(1)+'・中線 '+q[0].toFixed(1)+'・上緣 '+(q[0]+2*q[1]).toFixed(1)+'</small>';else h+=' → '+(m==='l'?(z>0?'+':'')+z.toFixed(1)+'σ ':'')+(m==='l'&&Math.abs(z)<1?'正常':NM[m][z<=-2?0:z<=-1?1:z<=1?2:z<=2?3:4])+'<br><small>'+NM[m][1]+' '+(q[0]-q[1]).toFixed(1)+'・'+NM[m][2]+' '+q[0].toFixed(1)+'・'+NM[m][3]+' '+(q[0]+q[1]).toFixed(1)+'</small>'}else h+='<br><small>這時資料還不夠長,沒有區間</small>';"
            "cl.setAttribute('x1',X(i));cl.setAttribute('x2',X(i));cl.style.display='';tp.innerHTML=h;tp.style.display='block';var l=X(i)*k+10;if(l+tp.offsetWidth>r.width)l=X(i)*k-tp.offsetWidth-10;tp.style.left=Math.max(0,l)+'px'}"
            "sv.addEventListener('mousemove',mv);sv.addEventListener('touchstart',mv,{passive:true});sv.addEventListener('touchmove',mv,{passive:true});sv.addEventListener('mouseleave',function(){tp.style.display='none';cl.style.display='none'})}"
            "var M=$('dxlm'),m='f',Y2={f:20,l:20,t:5},E=N-1;function small(){draw($('dxl1'),$('dxll1'),m,m==='l'?3.5:m==='t'?3:5,N-1,0);tb($('dxl'))}function tb(p){p.querySelectorAll('.dxlt button').forEach(function(b){b.classList.toggle('on',b.dataset.m===m)})}"
            "function big(){var y=Y2[m];tb(M);$('dxlg').innerHTML=RG[m].map(function(a){return '<button type=button data-y='+a+(a===y?' class=on':'')+'>'+a+' 年</button>'}).join('');$('dxlp').style.visibility=Math.round(y*52.18)+1<N?'':'hidden';draw($('dxl2'),$('dxll2'),m,y,E,1)}"
            "$('dxl').querySelector('.dxlt').onclick=function(e){var b=e.target.closest('button');if(b){m=b.dataset.m;small()}};M.querySelector('.dxlt').onclick=function(e){var b=e.target.closest('button');if(b){m=b.dataset.m;big()}};"
            "var R_=$('dxlp').querySelector('input');R_.oninput=function(){var n=Math.min(N,Math.round(Y2[m]*52.18)+1);E=Math.round(n-1+(N-n)*R_.value/1000);big()};$('dxlg').onclick=function(e){var b=e.target.closest('button');if(b){Y2[m]=+b.dataset.y;E=N-1;R_.value=1000;big()}};"
            "function cls(){M.classList.remove('on');document.body.style.overflow='';small()}$('dxlz').onclick=function(){if(M.parentNode!==document.body)document.body.appendChild(M);M.classList.add('on');document.body.style.overflow='hidden';big();if(window.NAVPOP)NAVPOP()};M.querySelector('.x').onclick=cls;M.addEventListener('click',function(e){if(e.target===M)cls()});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&M.classList.contains('on'))cls()});"
            # 匯率卡切到美元指數時才看得到 → 寬度變了就重畫
            "var lw=0;function rs(){var w=$('dxl1').clientWidth;if(w&&w!==lw){lw=w;small()}if(M.classList.contains('on'))big()}if(window.ResizeObserver)new ResizeObserver(function(){var w=$('dxl1').clientWidth;if(w!==lw)rs()}).observe($('dxl1'));addEventListener('resize',rs);small();lw=$('dxl1').clientWidth})()</script>")
