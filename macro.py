"""🇺🇸 美國 CPI、PPI 年增率與原油:走勢 + 接下來幾個月的「基期」高低與推估年增率。
基期 = 去年同月的單月漲幅 − 平常(近 10 年同月份的中位數;原油平常 = 0)。去年漲得比平常多 = 高基期,今年年增率容易下降;反過來 = 低基期。
資料:美國勞工統計局(BLS)未季調指數 CUUR0000SA0、WPUFD4,存 data/macro/;原油用 data/cmdty.csv 的 WTI 月均。"""
import csv, io, json, os, urllib.request
import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0"}
S = {"cpi": ("CPI 消費者物價", "CUUR0000SA0", .15), "ppi": ("PPI 生產者物價", "WPUFD4", .25), "wti": ("原油 WTI", None, 5)}
TAG = [("低基期", "#b3261e", "#fdecea"), ("正常", "#555", "#eef0f3"), ("高基期", "#0a6b2c", "#d9f2df")]
# 條件, 筆數, S&P 之後 3 個月:平均, 勝率, 賺賠比, 最差一成, 前段, 後段, 台股:平均, 勝率(每月一筆、次月 16 日買、抱 3 個月、沒扣成本)
BT = {"cpi": [("高基期", 86, "+1.8%", "66%", "0.87", "−10.2%", "+2.1%", "+1.5%", "+2.0%", "63%"), ("正常", 128, "+3.6%", "80%", "1.00", "−3.8%", "+3.3%", "+3.9%", "+4.5%", "73%"), ("低基期", 71, "+1.5%", "65%", "0.95", "−4.8%", "+0.6%", "+3.1%", "+0.1%", "55%"),
              ("年增真的降了", 97, "+2.7%", "73%", "0.83", "−7.6%", "+2.9%", "+2.5%", "+3.7%", "67%"), ("年增真的升了", 97, "+1.5%", "64%", "1.00", "−7.6%", "+0.3%", "+2.6%", "+0.5%", "57%"), ("全部", 285, "+2.5%", "72%", "0.93", "−6.7%", "+2.1%", "+3.0%", "+2.6%", "65%")],
      "ppi": [("高基期", 33, "+0.6%", "64%", "0.71", "−10.0%", "—", "+0.6%", "+1.3%", "52%"), ("正常", 29, "+5.4%", "90%", "1.09", "−0.4%", "—", "+5.4%", "+7.9%", "83%"), ("低基期", 15, "+6.9%", "93%", "2.30", "+2.3%", "—", "+6.9%", "+11.2%", "87%"),
              ("年增真的降了", 20, "+4.6%", "80%", "1.75", "−2.9%", "—", "+4.6%", "+3.1%", "60%"), ("年增真的升了", 42, "+4.0%", "81%", "0.95", "−4.7%", "—", "+4.0%", "+7.5%", "74%"), ("全部", 77, "+3.6%", "79%", "0.96", "−5.5%", "—", "+3.6%", "+5.7%", "70%")],
      "wti": [("高基期", 96, "+0.6%", "64%", "0.68", "−10.7%", "+0.9%", "+0.2%", "0.0%", "53%"), ("正常", 140, "+3.5%", "78%", "1.13", "−4.0%", "+2.6%", "+4.3%", "+3.9%", "72%"), ("低基期", 49, "+3.8%", "73%", "1.74", "−4.0%", "+4.0%", "+3.6%", "+3.8%", "67%"),
              ("年增真的降了", 93, "+0.4%", "65%", "0.62", "−10.8%", "−0.4%", "+1.3%", "−0.5%", "54%"), ("年增真的升了", 86, "+3.1%", "72%", "1.30", "−4.2%", "+2.3%", "+3.7%", "+2.8%", "64%"), ("全部", 285, "+2.5%", "72%", "0.93", "−6.7%", "+2.1%", "+3.0%", "+2.6%", "65%")]}
SAY = {"cpi": "高基期時,CPI 年增率 3 個月後有 69% 真的下降,這部分成立;但基期是公開資訊,股市可能早就反映,<b>單靠高基期買進並沒有比較好</b>。要等年增率「真的降下來」,台股才比較好(+3.7% 對 升高時 +0.5%)。",
       "ppi": "高基期時,PPI 年增率 3 個月後有 58% 下降;資料只夠回測 2020 年起 77 個月,樣本少,<b>看不出高基期對股市有利</b>。",
       "wti": "高基期時,油價年增率 3 個月後有 85% 下降;但<b>油價年增率下降時股市反而較弱</b>,因為大跌常是景氣變差(例如 2008、2020)。油價的好處主要是讓 CPI、PPI 降下來,不能直接當股市利多。"}


# BLS 官方公布日(美東 08:30),依序是 2026/12、2027/01…的數字;2028 年的日程公布後接在後面
REL = {"cpi": "2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10".split(),
       "ppi": "2027-01-14 2027-02-12 2027-03-12 2027-04-14 2027-05-13 2027-06-11 2027-07-15 2027-08-10 2027-09-10 2027-10-15 2027-11-12 2027-12-15".split()}


def rel(k):
    """{月份: 台灣時間公布時刻}(自動處理美國夏令時間:21:30 或 20:30)"""
    return {pd.Period("2026-12", "M") + i: pd.Timestamp(d + " 08:30", tz="America/New_York").tz_convert("Asia/Taipei") for i, d in enumerate(REL.get(k, []))}


def _get(u): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read().decode("utf-8", "ignore")


def update():
    """抓最新數字合併進 data/macro/*.csv(官方會修正前幾個月,所以新值蓋舊值);全失敗就沿用舊檔"""
    for k in ("cpi", "ppi"):
        p = f"data/macro/{k}.csv"; sid = S[k][1]; old = {r["month"]: r["v"] for r in csv.DictReader(open(p, encoding="utf-8"))}; new = {}
        try:
            j = json.loads(_get(f"https://api.bls.gov/publicAPI/v1/timeseries/data/{sid}"))
            for r in j["Results"]["series"][0]["data"]:
                if r["period"][0] == "M" and r["period"] != "M13":
                    try: new[f"{r['year']}-{r['period'][1:]}"] = f"{float(r['value']):g}"
                    except ValueError: pass
            if not new: raise RuntimeError(str(j.get("message"))[:120])
            src = "BLS"
        except Exception as e:
            print(k.upper(), "BLS 抓取失敗", e)
            try:
                for r in csv.reader(io.StringIO(_get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + {"cpi": "CPIAUCNS", "ppi": "PPIFID"}[k]))):
                    try: new[r[0][:7]] = f"{float(r[1]):g}"
                    except (ValueError, IndexError): pass
                src = "FRED"
            except Exception as e2: print(k.upper(), "FRED 抓取失敗,沿用舊檔", e2)
        new = {a: b for a, b in new.items() if a >= min(old) and (a not in old or abs(float(b) / float(old[a]) - 1) < .03)}      # 和舊值差太多 = 基準不同,不收
        if new:
            add = sorted(set(new) - set(old)); old.update(new)
            open(p, "w", encoding="utf-8").write("month,v\n" + "".join(f"{a},{old[a]}\n" for a in sorted(old)))
            print(f"{k.upper()}:{src},新增 {add or 0},最新 {max(old)} {old[max(old)]}")


def _ser(k):
    if k == "wti":
        d = pd.read_csv("data/cmdty.csv"); d = d[d.item == "WTI"]; s = pd.Series(d.value.astype(float).values, index=pd.PeriodIndex(d.date.str[:7], freq="M")); ld = pd.Timestamp(str(d.last_date.iloc[-1]))
        if s.index[-1] == ld.to_period("M") and ld.day < 25: s = s.iloc[:-1]                 # 還沒過完的月份不算
        return s, set(), (float(d["last"].iloc[-1]), ld)
    d = pd.read_csv(f"data/macro/{k}.csv"); s = pd.Series(d.v.astype(float).values, index=pd.PeriodIndex(d.month, freq="M")); f = s.reindex(pd.period_range(s.index[0], s.index[-1], freq="M"))
    return f.interpolate(), set(f.index[f.isna()]), None


def calc(k, n=6):
    s, gap, last = _ser(k); th = S[k][2]; m = s.pct_change(fill_method=None) * 100; y = s.pct_change(12, fill_method=None) * 100; e = s.index[-1]; R = []; v = last[0] if last else s[e]; var = 0
    for i in range(1, n + 1):
        p = e + i; h = [m.get(p - 12 * j, np.nan) for j in range(1, 11)]; u = 0.0 if k == "wti" else float(np.nanmedian(h)); v *= 1 + u / 100; var += float(np.nanstd(h)) ** 2
        b = p - 12; d = round(float(m[b]) - u, 2); g = (v / s[b] - 1) * 100; w = var ** .5 * (1 + g / 100)
        R.append(dict(p=p, yb=float(y[b]), mb=float(m[b]), u=u, d=d, t=2 if d >= th else 0 if d <= -th else 1, g=g, lo=g - w, hi=g + w))
    c = sum(r["d"] for r in R[:3]); return dict(k=k, y=y.dropna(), e=e, now=float(y[e]), R=R, c=c, t=2 if c >= 2 * th else 0 if c <= -2 * th else 1, gap=gap, last=last)


def _chart(q):
    W, H, L, R, T, B = 420, 220, 36, 10, 10, 22; y = q["y"].iloc[-60:]; F = q["R"]; n = len(y); N = n + len(F); v = list(y) + [r["g"] for r in F] + [r["lo"] for r in F[:3]] + [r["hi"] for r in F[:3]]
    lo, hi = min(v + [0]), max(v); pad = (hi - lo) * .06; lo -= pad if lo < 0 else 0; hi += pad; X = lambda i: L + i * (W - L - R) / (N - 1); Y = lambda a: T + (hi - a) / (hi - lo) * (H - T - B)
    st = next(a for a in (1, 2, 5, 10, 20, 25, 50, 100) if (hi - lo) / a <= 6); g = f"<rect x='{X(n - .5):.1f}' y={T} width='{X(n + 2.5) - X(n - .5):.1f}' height={H - T - B} fill='#fff3d6'/>"
    for a in range(int(np.ceil(lo / st)) * st, int(hi) + 1, st): g += f"<line x1={L} x2={W - R} y1='{Y(a):.1f}' y2='{Y(a):.1f}' stroke='{'#aaa' if a == 0 else '#eee'}'/><text x={L - 4} y='{Y(a) + 4:.1f}' font-size=11 fill='#888' text-anchor=end>{a}%</text>"
    P = list(y.index) + [r["p"] for r in F]
    for i, p in enumerate(P):
        if p.month == 1 and i > 1: g += f"<line x1='{X(i):.1f}' x2='{X(i):.1f}' y1={T} y2={H - B} stroke='#f2f2f2'/><text x='{X(i):.1f}' y={H - 7} font-size=11 fill='#888' text-anchor=middle>{p.year}</text>"
    pt = lambda z: " ".join(f"{X(i):.1f},{Y(a):.1f}" for i, a in z); f0 = [(n - 1, y.iloc[-1])]
    g += f"<polygon fill='rgba(230,126,34,.18)' points='{pt(f0 + [(n + i, r['hi']) for i, r in enumerate(F[:3])] + [(n + i, r['lo']) for i, r in reversed(list(enumerate(F[:3])))])}'/>"
    g += f"<polyline fill=none stroke='#1a5fb4' stroke-width=2 points='{pt(enumerate(y))}'/><polyline fill=none stroke='#e67e22' stroke-width=2 stroke-dasharray='5 4' points='{pt(f0 + [(n + i, r['g']) for i, r in enumerate(F)])}'/><circle cx='{X(n - 1):.1f}' cy='{Y(y.iloc[-1]):.1f}' r=3.5 fill='#1a5fb4'/>"
    hvj = json.dumps([[f"{p.year}/{p.month:02d}", round(float(a), 1), 1 if i >= n else 2 if p in q["gap"] or p - 12 in q["gap"] else 0] for i, (p, a) in enumerate(zip(P, list(y) + [r["g"] for r in F]))], separators=(",", ":"))
    return f"<div class=mcxc data-l={L} data-r={R} data-w={W} data-v='{hvj}'><svg viewBox='0 0 {W} {H}' role=img aria-label='{S[q['k']][0]} 近 5 年年增率與推估'>{g}<line class=c y1={T} y2={H - B} stroke='#999' stroke-dasharray='2 2' style='display:none'/></svg><div class=tp></div></div>"


def _pane(q, on):
    k = q["k"]; nm = S[k][0]; t, fg, bg = TAG[q["t"]]; F = q["R"]; sg = lambda a, d=1: f"{a:+.{d}f}%".replace("-", "−")
    hint = {2: "年增率容易往下", 1: "基期幫助不大", 0: "年增率容易往上"}[q["t"]]; cards = ""
    Z = rel(k)
    for i, r in enumerate(F):
        a, c, b = TAG[r["t"]]; d1 = 0 if k == "wti" else 2
        cards += (f"<div class='mcxm{'' if i < 3 else ' f'}' style='border-left-color:{c}'><div><b>{r['p'].year}/{r['p'].month:02d}</b> <span style='background:{b};color:{c}'>{a}</span>" + (f" <small>📅 {Z[r['p']]:%-m/%-d %H:%M} 公布</small>" if r['p'] in Z else "") + "</div>"
                  f"<div class=g><p>推估年增<b>{sg(r['g'])}</b></p><p>去年同月年增<b>{sg(r['yb'])}</b></p><p>去年單月<b>{sg(r['mb'], d1)}</b></p><p>{'平常單月' if k != 'wti' else '假設油價'}<b>{sg(r['u'], d1) if k != 'wti' else f'{q["last"][0]:.0f} 美元'}</b></p></div></div>")
    hi = [r for r in F if r["t"] == 2]; nx = f"基期最高的是 <b>{max(hi, key=lambda r: r['d'])['p'].month} 月</b>(去年單月 {sg(max(hi, key=lambda r: r['d'])['mb'], 1 if k == 'wti' else 2)})。" if hi else ""
    tb = "".join(f"<tr{' class=on' if i == 2 - q['t'] else ''}><td>{r[0]}" + "".join(f"<td>{x}" for x in r[2:]) + f"<td>{r[1]}</tr>" for i, r in enumerate(BT[k]))
    return (f"<div class=mcxp data-k={k}{'' if on else ' hidden'}><p class=mcxs>{nm} 最新 <b>{q['e'].year}/{q['e'].month:02d} 年增 {sg(q['now'])}</b>。接下來 3 個月合計:<span class=tg style='background:{bg};color:{fg}'>{t}</span> {hint}。{nx}</p>" + (f"<p class=mcxn data-k={k}></p>" if Z else "") +
            f"<small class=lg><span style='color:#1a5fb4'>━ 實際年增率</span>　<span style='color:#c8640c'>┅ 推估</span>　黃底 = 接下來 3 個月　(點圖看數字)</small>{_chart(q)}"
            f"<div class=mcxg>{cards}</div><small class=lg>淡色 = 再後面 3 個月,越遠越不準</small>"
            f"<details><summary>高基期對股市真的有利嗎?回測</summary><p>{SAY[k]}</p><div class=w><table><tr><th rowspan=2>條件<th colspan=6>S&amp;P 500 之後 3 個月<th colspan=2>台股<th rowspan=2>筆數</tr><tr><th>平均<th>勝率<th>賺賠比<th>最差一成<th>2014 前<th>2015 起<th>平均<th>勝率</tr>{tb}</table></div>"
            "<p><b>怎麼測</b>:2003 年起(PPI 從 2020 年起)每月一筆,數字公布後(次月 16 日)買、抱 3 個月,沒扣成本;前後月重疊。「年增真的降/升」是事後才知道,不能拿來進場。</p></details>"
            f"<details><summary>基期怎麼算</summary><p>{'油價假設停在現在的 ' + f'{q["last"][0]:.2f} 美元({q["last"][1]:%m/%d})' + '。去年同月比前一個月漲 5% 以上 = 高基期、跌 5% 以上 = 低基期;油價變動大,推估很容易偏。' if k == 'wti' else f'今年每個月假設照「平常」漲(近 10 年同月份的中位數)。去年同月漲得比平常多 {S[k][2]} 個百分點以上 = 高基期,少 {S[k][2]} 以上 = 低基期。'}橘色範圍 = 過去波動 ±1 個標準差。"
            + ("2025/10 因美國政府關門沒有公布 CPI,用前後兩個月的平均代替。" if k == "cpi" and q["gap"] else "") + f"資料:{'Yahoo CL=F 月均' if k == 'wti' else '美國勞工統計局(BLS),未季調'}。以上是歷史統計/回測,不是投資建議。</p></details></div>")


def html():
    Q = [calc(k) for k in S if k == "wti" or os.path.exists(f"data/macro/{k}.csv")]
    top = "".join(f"<span>{S[q['k']][0].split(' ')[0]} <b>{q['now']:+.1f}%</b> <i style='background:{TAG[q['t']][2]};color:{TAG[q['t']][1]}'>{TAG[q['t']][0]}</i></span>" for q in Q).replace("+-", "−")
    return ("<style>.mcx{border:1.5px solid #1a5fb4;border-radius:14px;background:#fff;color:#222;padding:6px 14px;margin:0 0 8px;font-size:13.5px;max-width:960px;box-sizing:border-box}.mcx>summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center;margin:0;padding:4px 0}.mcx>summary::-webkit-details-marker{display:none}.mcx>summary i,.mcx .tg{font-style:normal;border-radius:999px;padding:1px 9px;font-weight:800;font-size:12px}"
            ".mcxt{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:6px 0;max-width:460px}.mcxt button{min-height:42px;border:1.5px solid #1a5fb4;background:#fff;color:#1a5fb4;border-radius:8px;font:inherit;font-weight:800;cursor:pointer}.mcxt button.on{background:#1a5fb4;color:#fff}.mcx p{margin:6px 0;line-height:1.65}.mcxs{font-size:14.5px}.mcx .lg{color:#666;display:block;margin:2px 0}"
            ".mcxc{position:relative;max-width:640px}.mcxc svg{width:100%;height:auto;display:block}.mcxc .tp{display:none;position:absolute;top:4px;background:rgba(255,255,255,.96);border:1px solid #bbb;border-radius:6px;padding:2px 7px;font-size:12px;pointer-events:none;white-space:nowrap}"
            ".mcxg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:6px 0}.mcxm{border:1px solid #dde5f2;border-left:5px solid;border-radius:10px;padding:6px 10px}.mcxm.f{opacity:.72}.mcxm span{border-radius:999px;padding:1px 9px;font-weight:800;font-size:12px}.mcxm .g{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}.mcxm p{margin:3px 0;font-size:11.5px;color:#777;line-height:1.35}.mcxm p b{display:block;font-size:14.5px;color:#222}@media(max-width:720px){.mcxg{grid-template-columns:1fr}.mcxm .g{grid-template-columns:repeat(4,auto)}}"
            ".mcxp .mcxn{background:#eef5fd;border:1px solid #a9c8ec;border-radius:10px;padding:6px 10px}.mcx summary .mcxn{color:#15569c;font-weight:700}.mcxm small{color:#15569c;font-size:12px}.mcxp details summary{cursor:pointer;color:#1a5fb4;font-weight:700;padding:7px 0;margin:0}.mcx .w{overflow-x:auto}.mcx table{border-collapse:collapse;font-size:12px;width:100%}.mcx th,.mcx td{padding:4px 7px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap;position:static;background:none}.mcx th:first-child,.mcx td:first-child{text-align:left}.mcx tr.on td{background:#fff3d6;font-weight:800}</style>"
            f"<details class=mcx id=mcxcard><summary>🇺🇸 <b>CPI・PPI・原油 年增率與基期</b>{top}<small class=mcxn data-k=all></small><span style='color:#1a5fb4;font-weight:900'>▾</span></summary>"
            "<div class=mcxt>" + "".join(f"<button type=button data-k={q['k']}{' class=on' if i == 0 else ''}>{S[q['k']][0].split(' ')[0]}</button>" for i, q in enumerate(Q)) + "</div>" + "".join(_pane(q, i == 0) for i, q in enumerate(Q)) + "</details>"
            "<script>(function(){var M=document.getElementById('mcxcard');if(!M)return;var RL=" + json.dumps({k: [[int(t.timestamp()), p.month] for p, t in rel(k).items()] for k in REL}, separators=(",", ":")) + ";"
            # 下次公布:開網頁時才依現在時間挑,顯示台灣時間和倒數天數
            "function dy(t){return Math.floor((t+28800)/86400)}function nx(k){var n=Date.now()/1000;return (RL[k]||[]).filter(function(x){return x[0]>n})[0]}"
            "function tx(k,s){var x=nx(k);if(!x)return s?'':'📅 下次公布:官方還沒公布日程';var d=new Date((x[0]+28800)*1000),g=dy(x[0])-dy(Date.now()/1000),a=(d.getUTCMonth()+1)+'/'+d.getUTCDate(),h=('0'+d.getUTCHours()).slice(-2)+':'+('0'+d.getUTCMinutes()).slice(-2),w=g?'還有 '+g+' 天':'今天';return s?a+' 公布 '+k.toUpperCase()+'('+w+')':'📅 <b>下次公布:'+a+'('+'日一二三四五六'[d.getUTCDay()]+')'+h+'</b>・'+x[1]+' 月 '+k.toUpperCase()+'・'+w+'<br><small>台灣時間;網頁隔天早上更新後換成新數字</small>'}"
            "M.querySelectorAll('.mcxn').forEach(function(e){var k=e.dataset.k;if(k==='all'){k=['cpi','ppi'].filter(nx).sort(function(a,b){return nx(a)[0]-nx(b)[0]})[0];e.textContent=k?'📅 '+tx(k,1):''}else e.innerHTML=tx(k)});"
            "M.querySelector('.mcxt').onclick=function(e){var b=e.target.closest('button');if(!b)return;M.querySelectorAll('.mcxt button').forEach(function(x){x.classList.toggle('on',x===b)});M.querySelectorAll('.mcxp').forEach(function(p){p.hidden=p.dataset.k!==b.dataset.k})};"
            "M.querySelectorAll('.mcxc').forEach(function(c){var V=JSON.parse(c.dataset.v),L=+c.dataset.l,R=+c.dataset.r,W=+c.dataset.w,s=c.querySelector('svg'),t=c.querySelector('.tp'),l=c.querySelector('.c');"
            "function mv(e){var r=s.getBoundingClientRect(),k=r.width/W,x=(e.touches?e.touches[0].clientX:e.clientX)-r.left,n=V.length-1,i=Math.max(0,Math.min(n,Math.round((x/k-L)/((W-L-R)/n)))),p=L+i*(W-L-R)/n;l.setAttribute('x1',p);l.setAttribute('x2',p);l.style.display='';t.innerHTML='<b>'+V[i][0]+'</b> '+['','推估 ','(估) '][V[i][2]]+'年增 <b>'+(V[i][1]>0?'+':'')+V[i][1].toFixed(1)+'%</b>';t.style.display='block';var q=p*k+10;if(q+t.offsetWidth>r.width)q=p*k-t.offsetWidth-10;t.style.left=Math.max(0,q)+'px'}"
            "s.addEventListener('mousemove',mv);s.addEventListener('touchstart',mv,{passive:true});s.addEventListener('touchmove',mv,{passive:true});s.addEventListener('mouseleave',function(){t.style.display='none';l.style.display='none'})})})()</script>")


if __name__ == "__main__": update()
