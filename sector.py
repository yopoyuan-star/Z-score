"""族群熱度:各產業的資金流向(成交金額佔比)與相對強弱
資料:data/stk(全市場日K,還原價由 nkcard.load 計算)、產業別 nkcard.industries()(證交所/櫃買 OpenAPI)
每天算:成交佔比(20 日平均)與 20/60 日前比較、相對強度(產業中位數漲幅 − 加權指數)、創 60 日新高比例、站上月線比例
"""
import json, os
import numpy as np
import pandas as pd

import nkcard

MIN_N = 5                       # 產業至少幾檔流動性夠的股票才列入
SKIP = {"管理股票", "存託憑證", "其他", "綜合", ""}
FALLBACK = {"11": "水泥", "12": "食品", "13": "塑膠", "14": "紡織", "15": "電機機械", "16": "電器電纜", "17": "化學生技", "18": "玻璃陶瓷",
            "19": "造紙", "20": "鋼鐵", "21": "橡膠", "22": "汽車", "25": "建材營造", "26": "航運", "27": "觀光餐旅", "28": "金融保險", "29": "貿易百貨"}


def _ind(code, ind):
    v = ind.get(code)
    if v: return v
    return FALLBACK.get(code[1:3], "")                 # 抓不到產業別時,用代號前兩碼粗分(電子股無法分,會略過)


def compute(A, ind, tx=None):
    C, AMT = A["c"], A["amt"]
    idx = C.index
    amt20 = AMT.rolling(20, min_periods=10).mean()
    liq = (amt20 >= 2e7) & (C >= 10)
    sec = pd.Series({c: _ind(c, ind) for c in C.columns})
    sec = sec[~sec.isin(SKIP)]
    r20 = C / C.shift(20) - 1; r60 = C / C.shift(60) - 1; r5 = C / C.shift(5) - 1
    nh = C >= C.rolling(60, min_periods=40).max()
    nh5 = nh.rolling(5, min_periods=1).max().astype(bool)
    ab20 = C > C.rolling(20).mean()
    tot = AMT.sum(axis=1)
    if tx is not None:
        t = tx.reindex(idx).ffill()
        b20, b60, b5 = t / t.shift(20) - 1, t / t.shift(60) - 1, t / t.shift(5) - 1
    else:
        b20 = r20.where(liq).median(axis=1); b60 = r60.where(liq).median(axis=1); b5 = r5.where(liq).median(axis=1)
    rows, hist = [], {}
    for s, cols in sec.groupby(sec).groups.items():
        cols = list(cols)
        L = liq[cols]
        n = int(L.iloc[-1].sum())
        if n < MIN_N: continue
        share = (AMT[cols].sum(axis=1) / tot * 100).rolling(20, min_periods=10).mean()
        rs20 = (r20[cols].where(L).median(axis=1) - b20) * 100
        rs60 = (r60[cols].where(L).median(axis=1) - b60) * 100
        nhr = nh5[cols].where(L).mean(axis=1) * 100
        br = ab20[cols].where(L).mean(axis=1) * 100
        d5 = r5[cols].where(L).median(axis=1) * 100
        sh0, sh20, sh60 = share.iloc[-1], share.iloc[-21], share.iloc[-61]
        top = []
        for c in cols:
            if not L[c].iloc[-1]: continue
            top.append(dict(code=c, r5=float(r5[c].iloc[-1] * 100), r20=float(r20[c].iloc[-1] * 100), amt=float(amt20[c].iloc[-1] / 1e8),
                            nh=bool(nh[c].iloc[-1]), close=float(A["raw"][c].iloc[-1])))
        top.sort(key=lambda z: -z["r20"])
        rows.append(dict(s=s, n=n, share=sh0, dsh20=sh0 - sh20, dsh60=sh0 - sh60, rsh20=(sh0 / sh20 - 1) * 100 if sh20 else 0,
                         rs20=float(rs20.iloc[-1]), rs60=float(rs60.iloc[-1]), nh=float(nhr.iloc[-1]), br=float(br.iloc[-1]), d5=float(d5.iloc[-1] - b5.iloc[-1] * 100), top=top[:8]))
        hist[s] = dict(d=[f"{x:%m/%d}" for x in idx[-120:]], share=[round(float(x), 2) if x == x else None for x in share.iloc[-120:]],
                       rs=[round(float(x), 1) if x == x else None for x in rs20.iloc[-120:]])
    df = pd.DataFrame(rows)
    if df.empty: return df, hist, idx
    # 熱度分數:成交佔比 20 日變化(相對)、相對強度 20 日、創新高比例、月線廣度 的排名平均(0~100)
    score = (df["rsh20"].rank(pct=True) + df["rs20"].rank(pct=True) + df["nh"].rank(pct=True) + df["br"].rank(pct=True)) / 4 * 100
    df["score"] = score.round(0)
    def tag(r):
        if r.rsh20 > 10 and r.rs20 > 0 and r.br >= 60: return "🔥 資金流入"
        if r.rsh20 > 0 and r.rs20 > 0: return "↗ 轉強"
        if r.rsh20 < -10 and r.rs20 < 0: return "❄ 資金流出"
        if r.rs20 < 0 and r.br < 40: return "↘ 轉弱"
        return "— 持平"
    df["tag"] = df.apply(tag, axis=1)
    return df.sort_values("score", ascending=False).reset_index(drop=True), hist, idx


def _line(vals, dates, unit, W=300, H=90, col="#1a5fb4", zero=False):
    """小走勢圖;滑鼠移上去顯示日期與數值(提示框避開線)"""
    v = [x for x in vals if x is not None]
    if len(v) < 3: return ""
    lo, hi = min(v + ([0] if zero else [])), max(v + ([0] if zero else []))
    rg = (hi - lo) or 1
    y = lambda x: H - 4 - (x - lo) / rg * (H - 8)
    xs = lambda i: i * (W - 4) / (len(vals) - 1) + 2
    pts = " ".join(f"{xs(i):.1f},{y(x):.1f}" for i, x in enumerate(vals) if x is not None)
    z = f"<line x1=0 x2={W} y1={y(0):.1f} y2={y(0):.1f} stroke='#bbb' stroke-dasharray='3 2'/>" if zero and lo < 0 < hi else ""
    data = json.dumps(dict(W=W, H=H, d=dates[-len(vals):], v=vals, y=[None if x is None else round(y(x), 1) for x in vals], u=unit), ensure_ascii=False, separators=(",", ":"))
    return (f"<div class=sgch data-v='{data}'><div class=sgtp></div><svg viewBox='0 0 {W} {H}' style='width:100%;height:{H}px;display:block' preserveAspectRatio='none'>{z}"
            f"<polyline points='{pts}' fill=none stroke='{col}' stroke-width=1.6 vector-effect='non-scaling-stroke'/>"
            f"<line class=sgcx x1=0 x2=0 y1=0 y2={H} stroke='#555' stroke-dasharray='3 2' vector-effect='non-scaling-stroke' style='display:none'/>"
            f"<circle class=sgcd r=3 fill='{col}' style='display:none'/></svg></div>")


CSS = ("<style>.sgm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}.sgm.on{display:flex}"
       ".sgb{background:var(--bg,#fff);color:var(--txt,#222);width:min(1000px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.45}"
       ".sgb h3{margin:0 0 4px;font-size:17px}.sgx{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
       ".sgt{overflow-x:auto}.sgb table{border-collapse:collapse;width:100%;min-width:780px}.sgb th,.sgb td{border-bottom:1px solid var(--line,#e5e5e5);padding:4px 6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}"
       ".sgb th{font-size:12px;color:var(--mut,#777)}.sgb td.l,.sgb th.l{text-align:left}.sgb tr.sgr{cursor:pointer}.sgb tr.sgr:hover td{background:#f6f8fb}"
       ".sgb tr.sgd{display:none}.sgb tr.sgd.on{display:table-row}.sgb tr.sgd td{background:#fafbfd;white-space:normal}.sgdd{display:flex;flex-wrap:wrap;gap:10px}.sgdd>div{flex:1 1 280px;min-width:240px}"
       ".sgch{position:relative}.sgtp{position:absolute;display:none;pointer-events:none;background:rgba(255,255,255,.93);border:1px solid #ddd;border-radius:5px;padding:1px 6px;font-size:11.5px;white-space:nowrap;box-shadow:0 1px 4px rgba(0,0,0,.12);z-index:2}"
       ".sgb th.ss{cursor:pointer;user-select:none}.sgb th.ss:hover{color:#1a5fb4}.sgb th.ss i{font-style:normal;font-size:10px;color:#aaa;margin-left:2px}.sgb th.ss.up i,.sgb th.ss.dn i{color:#1a5fb4}"
       ".sgb .sm{font-size:12px;color:var(--mut,#777)}.sgbar{display:inline-block;height:8px;border-radius:4px;background:#e67e22;vertical-align:middle}</style>")


def page_html(tx=None):
    A = nkcard.load(years=4)                                   # 裸K 條件要 120 週資料
    try: nkcard.signals(A)
    except Exception as e: print("族群熱度:裸K 條件失敗", e)
    P = nkcard.PARTS
    try: ind = nkcard.industries()
    except Exception as e: print("產業別失敗", e); ind = {}
    names = json.load(open(f"{nkcard.DIR}/names.json", encoding="utf-8")) if os.path.exists(f"{nkcard.DIR}/names.json") else {}
    df, hist, idx = compute(A, ind, tx)
    cap = nkcard.capital()
    def nk(code):
        """個股是否符合裸K A:今日訊號 / 近 20 日訊號 / 三條件符合幾項"""
        try:
            f = P["f"][code]; d = f.index
            if bool(f.iloc[-1]): return "<b style='color:#c0392b'>🎯 今日訊號</b>"
            hit = d[-20:][f.iloc[-20:].to_numpy()]
            if len(hit): return f"<span style='color:#c25e00;font-weight:700'>✔ 訊號 {hit[-1]:%m/%d}</span>"
            ok = [("120週新高", bool(P["c1"][code].iloc[-1])), ("60日新高", bool(P["c2"][code].iloc[-1])), ("量縮", bool(P["c3"][code].iloc[-1]))]
            n = sum(v for _, v in ok); miss = "、".join(k for k, v in ok if not v)
            if not bool(P["U"][code].iloc[-1]): return "<span class=sm title='上市未滿一年或流動性不足'>不在範圍</span>"
            tip = "・".join(f"{k}{'✔' if v else '✘'}" for k, v in ok)
            return f"<span class=sm title='{tip}'>{n}/3" + (f"・差{miss}" if n >= 2 else "") + "</span>"
        except Exception:
            return ""
    if df.empty: return "", ""
    pc = lambda v, d=1, suf="%": f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else 'inherit'}'>{v:+.{d}f}{suf}</span>"
    trs = ""
    for k, r in df.iterrows():
        tc = {"🔥": "#c0392b", "↗": "#e67e22", "❄": "#1a5fb4", "↘": "#2e9e5b"}.get(r.tag[:1], "var(--mut,#777)")
        trs += (f"<tr class=sgr data-k={k}><td class=l><b>{r.s}</b><small class=sm> {r.n} 檔</small></td>"
                f"<td><span class=sgbar style='width:{max(r.score, 3) * 0.5:.0f}px'></span> {r.score:.0f}</td>"
                f"<td class=l style='color:{tc};font-weight:700'>{r.tag}</td>"
                f"<td>{r.share:.1f}%</td><td>{pc(r.dsh20, 1, '')}</td><td>{pc(r.rsh20, 0)}</td>"
                f"<td>{pc(r.rs20)}</td><td>{pc(r.rs60)}</td><td>{r.nh:.0f}%</td><td>{r.br:.0f}%</td><td>{pc(r.d5)}</td></tr>")
        h = hist.get(r.s, {})
        tops = "".join(f"<tr><td class=l><a href='https://tw.stock.yahoo.com/quote/{t['code'][1:]}' target=_blank rel=noopener>{t['code'][1:]}</a> {names.get(t['code'], '')}"
                       f"{' <b style=\"color:#c0392b\">新高</b>' if t['nh'] else ''}</td><td>{t['close']:,.2f}</td><td>{pc(t['r5'])}</td><td>{pc(t['r20'])}</td><td>{t['amt']:.1f}</td><td>{'' if cap.get(t['code']) is None else f"{cap[t['code']]:,.1f}"}</td><td class=l>{nk(t['code'])}</td></tr>"
                       for t in r.top)
        trs += (f"<tr class=sgd data-k={k}><td colspan=11><div class=sgdd>"
                f"<div><div class=sm>成交金額佔全市場 %(20 日平均,近 120 日)</div>{_line(h.get('share', []), h.get('d', []), '%', col='#e67e22')}"
                f"<div class=sm style='margin-top:4px'>相對強度(產業 20 日漲幅中位數 − 加權,近 120 日)</div>{_line(h.get('rs', []), h.get('d', []), ' 百分點', col='#1a5fb4', zero=True)}</div>"
                f"<div><table style='min-width:0'><tr><th class=l>20 日漲幅前幾名</th><th>收盤</th><th>5 日</th><th>20 日</th><th>日均額<br><small>億</small></th><th>股本<br><small>億</small></th><th class=l>裸K<br><small>A 量縮突破</small></th></tr>{tops}</table></div>"
                f"</div></td></tr>")
    hot = [r.s for _, r in df.iterrows() if r.tag.startswith("🔥")][:3]
    body = (f"<div class=sgm id=sgm><div class=sgb><button class=sgx>✕</button><h3>🔥 族群熱度・資金流向</h3>"
            f"<div class=sm>資料日 {idx[-1]:%Y/%m/%d}・" + ("資金流入:" + "、".join(hot) if hot else "目前沒有明顯資金流入的族群") + "・點產業看走勢與成分股</div>"
            "<div class=sgt><table class=sgtb><tr><th class=\"ss l\" data-c=0>產業<i>⇅</i></th><th class=\"ss\" data-c=1>熱度<i>⇅</i></th><th class=\"ss l\" data-c=2>狀態<i>⇅</i></th><th class=\"ss\" data-c=3>成交佔比<i>⇅</i></th><th class=\"ss\" data-c=4>佔比<br>20 日變化<i>⇅</i></th><th class=\"ss\" data-c=5>佔比<br>20 日增減<i>⇅</i></th><th class=\"ss\" data-c=6>相對強度<br>20 日<i>⇅</i></th><th class=\"ss\" data-c=7>相對強度<br>60 日<i>⇅</i></th><th class=\"ss\" data-c=8>創新高<br>比例<i>⇅</i></th><th class=\"ss\" data-c=9>站上<br>月線<i>⇅</i></th><th class=\"ss\" data-c=10>5 日<br>相對漲跌<i>⇅</i></th></tr>" + trs + "</table></div>"
            "<div class=sm style='margin-top:6px'>成交佔比 = 產業成交金額 ÷ 全市場(20 日平均);佔比 20 日增減 = 和 20 日前相比多了幾成(資金流入的證據)。"
            "相對強度 = 產業內股票漲幅中位數 − 加權指數漲幅(百分點)。創新高比例 = 近 5 日曾創 60 日新高的股票比例;站上月線 = 收盤在 20 日線上的比例。"
            "熱度 = 佔比增減、相對強度、創新高比例、站上月線四項的排名平均(0~100)。"
            "🔥 資金流入 = 佔比增 10% 以上、強於大盤、7 成股票站上月線以上 6 成;❄ 資金流出 = 佔比減 10% 以上且弱於大盤。"
            "只算 20 日均成交 ≥ 2,000 萬、股價 ≥ 10 元的普通股;產業別來自證交所/櫃買。不是投資建議。</div></div></div>"
            "<script>(function(){var m=document.getElementById('sgm');if(!m)return;document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.sgopen');"
            "if(o){e.preventDefault();m.classList.add('on');return}var r=e.target.closest&&e.target.closest('tr.sgr');"
            "if(r&&m.contains(r)){var d=m.querySelector('tr.sgd[data-k=\"'+r.dataset.k+'\"]');if(d)d.classList.toggle('on');return}"
            "if(e.target===m||e.target.classList.contains('sgx'))m.classList.remove('on')});"
            "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});"
            "m.addEventListener('click',function(e){var th=e.target.closest&&e.target.closest('th.ss');if(!th)return;var tb=th.closest('table'),c=+th.dataset.c,dn=!th.classList.contains('dn');"
            "tb.querySelectorAll('th.ss').forEach(function(h){h.classList.remove('up','dn');h.querySelector('i').textContent='⇅'});th.classList.add(dn?'dn':'up');th.querySelector('i').textContent=dn?'▼':'▲';"
            "var rs=[].slice.call(tb.querySelectorAll('tr.sgr'));function key(r){var t=r.cells[c].textContent.replace(/[,%+]/g,'').trim();var n=parseFloat(t.replace(/[^0-9.\\-]/g,''));return isNaN(n)||c===0||c===2?t:n}"
            "rs.sort(function(a,b){var x=key(a),y=key(b);var r=(typeof x==='number'&&typeof y==='number')?x-y:String(x).localeCompare(String(y),'zh-Hant');return dn?-r:r});"
            "var body=rs[0].parentNode;rs.forEach(function(r){var d=tb.querySelector('tr.sgd[data-k=\"'+r.dataset.k+'\"]');body.appendChild(r);if(d)body.appendChild(d)})});"
            "function hv(ev){var c=ev.target.closest&&ev.target.closest('.sgch');if(!c)return;var D=c._d||(c._d=JSON.parse(c.dataset.v)),sv=c.querySelector('svg'),r=sv.getBoundingClientRect();"
            "var px=((ev.touches?ev.touches[0].clientX:ev.clientX)-r.left)/r.width;var i=Math.max(0,Math.min(D.v.length-1,Math.round(px*(D.v.length-1))));if(D.v[i]===null)return;"
            "var x=i*(D.W-4)/(D.v.length-1)+2,ln=c.querySelector('.sgcx'),dt=c.querySelector('.sgcd');ln.setAttribute('x1',x);ln.setAttribute('x2',x);ln.style.display='';dt.setAttribute('cx',x);dt.setAttribute('cy',D.y[i]);dt.style.display='';"
            "var tp=c.querySelector('.sgtp');tp.textContent=D.d[i]+'  '+(D.v[i]>0&&D.u!=='%'?'+':'')+D.v[i]+D.u;tp.style.display='block';var lx=x/D.W*r.width,ly=D.y[i]/D.H*r.height;"
            "tp.style.top=(ly<r.height/2?(r.height-22):2)+'px';if(lx>r.width/2){tp.style.left='';tp.style.right=(r.width-lx+8)+'px'}else{tp.style.right='';tp.style.left=(lx+8)+'px'}}"
            "function out(c){['.sgtp','.sgcx','.sgcd'].forEach(function(q){var z=c.querySelector(q);if(z)z.style.display='none'})}"
            "m.addEventListener('mousemove',hv);m.addEventListener('touchmove',hv,{passive:true});m.addEventListener('mouseout',function(ev){var c=ev.target.closest&&ev.target.closest('.sgch');if(c&&!c.contains(ev.relatedTarget))out(c)})})();</script>")
    chip = ("<a href='#' class=sgopen style='padding:7px 12px;border-radius:999px;background:#fff3e6;color:#c25e00;font-size:13px;font-weight:600;text-decoration:none' "
            f"title='族群熱度:各產業成交佔比變化、相對強度、創新高比例'>🔥 族群" + (f" {hot[0]}" if hot else "") + "</a>")
    return chip, CSS + body


if __name__ == "__main__":
    tx = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).set_index("Date")["Close"]
    c, h = page_html(tx)
    open("/tmp/sg.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + c + h + "<script>document.getElementById('sgm').classList.add('on')</script></body></html>")
    print(c)
