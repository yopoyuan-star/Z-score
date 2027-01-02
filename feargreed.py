"""台股恐懼燈:11 個情緒指標換成「過去 3 年裡的百分位」再加權 → 0(最恐懼)~100(最貪婪);≤ 20 亮恐懼燈。
權重由 2005~2015 決定、2016 起驗證;新聞 20% 是看過兩段資料後選的。貪婪端回測抓不到高點,只顯示分數不亮燈。
資料:本站的廣度、融資、外資、成交值、加權指數;VIX(Yahoo)、CNN 恐懼貪婪、舊金山聯準會新聞情緒。快取在 data/fg/*.csv"""
import csv, io, json, os, re, time, urllib.request
import numpy as np
import pandas as pd

DIR = "data/fg"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept": "*/*"}
W = {"站上月線比例": .17286, "站上季線比例": .14956, "站上年線比例": .07311, "新高減新低": .18714, "大盤離半年線": .10327, "大盤波動": .0212, "VIX": .01891, "CNN": .07153, "外資": .15913, "融資": .04329}
WN = .2                                                                    # 新聞 20 天變化
NM = {"站上月線比例": "站上月線的股票比例", "站上季線比例": "站上季線的股票比例", "站上年線比例": "站上年線的股票比例", "新高減新低": "創一年新高減新低家數", "大盤離半年線": "大盤離半年線多遠", "大盤波動": "大盤近 20 天波動",
      "VIX": "美股 VIX", "CNN": "CNN 恐懼貪婪指數", "外資": "外資近 20 天買賣超", "融資": "融資近 20 天增減", "新聞": "新聞情緒近 20 天變化(美國)"}
LOW = 20


def _get(url, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def _rd(k):
    d = pd.read_csv(f"{DIR}/{k}.csv", encoding="utf-8-sig"); d["date"] = pd.to_datetime(d["date"])
    return d.dropna().drop_duplicates("date", keep="last").set_index("date")["v"].astype(float).sort_index()


def _merge(k, s, dg):
    """新抓到的併進快取;同一天以新的為準"""
    o = _rd(k); s = s.dropna().sort_index(); s = s[~s.index.duplicated(keep="last")]
    n = pd.concat([o[~o.index.isin(s.index)], s]).sort_index().round(dg); n.index.name = "date"; n.name = "v"
    n.to_csv(f"{DIR}/{k}.csv", date_format="%Y-%m-%d"); return n


def _vix():
    r = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX?period1={int(time.time()) - 200 * 86400}&period2={int(time.time()) + 86400}&interval=1d"))["chart"]["result"][0]
    return pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize(), dtype=float)


def _cnn():
    d = pd.read_csv(io.BytesIO(_get("https://raw.githubusercontent.com/whit3rabbit/fear-greed-data/main/fear-greed.csv"))); s = pd.Series(d["Fear Greed"].values, index=pd.to_datetime(d["Date"]), dtype=float)
    try:                                                                   # CNN 官網(近一年,含最新一天);擋住時就用上面那份備份
        j = json.loads(_get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata", 15))["fear_and_greed_historical"]["data"]
        c = pd.Series([x["y"] for x in j], index=pd.to_datetime([x["x"] for x in j], unit="ms").normalize(), dtype=float); c = c[~c.index.duplicated(keep="last")]
        s = pd.concat([s, c[c.index > s.index[-1]]])
    except Exception as e:
        print("恐懼燈:CNN 官網抓不到,用備份", e)
    return s[s.between(0, 100)]


def _news():
    for f in ("news-sentiment-chart-1.csv", "news-sentiment-chart-2.csv"):
        try:
            R = [r for r in csv.reader(io.StringIO(_get("https://www.frbsf.org/wp-content/uploads/" + f).decode("utf-8-sig", "replace"))) if len(r) >= 2 and re.match(r"\d", r[0])]
            s = pd.Series([float(r[1]) for r in R], index=pd.to_datetime([r[0] for r in R], format="mixed"))
            if len(s) > 300 and s.abs().max() < 3: return s[s.index >= "2003-01-01"]
        except Exception as e:
            print("恐懼燈:新聞情緒失敗", f, e)
    raise RuntimeError("新聞情緒兩個檔都抓不到")


def update():
    for k, fn, dg in (("vix", _vix, 2), ("cnn", _cnn, 1), ("news", _news, 3)):
        try:
            s = _merge(k, fn(), dg); print(f"恐懼燈:{k} 到 {s.index[-1]:%Y-%m-%d},{len(s)} 筆")
        except Exception as e:
            print("恐懼燈:更新失敗,用上次的", k, e)
    try:
        h = pd.read_csv("data/inst_hist.csv", dtype={"date": str}).dropna(); _merge("inst", pd.Series(pd.to_numeric(h["外資"]).values, index=pd.to_datetime(h["date"])), 2)
    except Exception as e:
        print("恐懼燈:外資併檔失敗", e)


def score():
    g = lambda f, c="Date": pd.read_csv(f, parse_dates=[c]).drop_duplicates(c, keep="last").set_index(c).sort_index()
    T = pd.concat([g("data/taiex_1997.csv"), g("data/taiex.csv")]); C = T[~T.index.duplicated(keep="last")].sort_index()["Close"].astype(float); ix = C.index[C.index >= "2004-01-02"]
    B = g("data/breadth_mk.csv").reindex(ix); rt = lambda a, b: B[a] / B[b].where(B[b] > 0)

    def us(s, extra=0):                                                    # 台股當天只能用前一天(含)以前的美國資料;最多沿用 12 天
        s = s.dropna().copy(); s.index = s.index + pd.Timedelta(days=1 + extra); u = s.index.union(ix); return s.reindex(u).ffill(limit=12).reindex(ix)
    amt = g("data/twvol.csv")["Amt"].reindex(ix).ffill(limit=5); fi = _rd("inst").reindex(ix)
    m = pd.concat([g("data/margin_hist.csv", "date")["bal"], g("data/margin_bal.csv", "date")["bal"]]); m = m[~m.index.duplicated(keep="last")].sort_index(); m = m.reindex(m.index.union(C.index)).ffill().reindex(C.index)
    R = pd.DataFrame({"站上月線比例": rt("tw20a", "tw20t"), "站上季線比例": rt("tw60a", "tw60t"), "站上年線比例": rt("tw200a", "tw200t"),
                      "新高減新低": ((B["twup"] - B["twdn"]) / B["tw200t"].where(B["tw200t"] > 0)).rolling(10).mean(), "大盤離半年線": (C / C.rolling(125).mean() - 1).reindex(ix),
                      "大盤波動": -C.pct_change().rolling(20).std().reindex(ix), "VIX": -us(_rd("vix")), "CNN": us(_rd("cnn")),
                      "外資": fi.rolling(20, min_periods=15).sum() / amt.rolling(20).sum(), "融資": (m / m.shift(20) - 1).reindex(ix)}, index=ix)
    n = us(_rd("news"), 7); R["新聞"] = n - n.shift(20)                    # 官方每週更新 → 延後 7 天才用
    S = R.apply(lambda s: s.rolling(750, min_periods=250).rank(pct=True) * 100)
    w = pd.Series(W); X = S[list(W)]; ok = (X.notna() * w).sum(axis=1); b = ((X.fillna(0) * w).sum(axis=1) / ok).where(ok >= .6)
    f = (b * (1 - WN) + S["新聞"] * WN).where(S["新聞"].notna(), b)
    return C.reindex(ix), f, S


def events(c, f):
    """恐懼燈:≤ 20 且 20 個交易日內沒亮過 → [序號, 抓到低點 1/0/None, 之後 60 天最低 %, 抱 60 天報酬 %, 分數]"""
    E, last, v = [], -999, c.values; lo = pd.Series(v)
    for i in np.where((f <= LOW).values)[0]:
        if i - last < 20: continue
        last = i; a, b = max(0, i - 60), min(len(v), i + 61); full = i + 60 < len(v)
        q = int(v[i] / v[a:b].min() - 1 <= .03) if full else None
        mn = (v[i + 1:b].min() / v[i] - 1) * 100 if i + 1 < len(v) else None
        r = (v[i + 61] / v[i + 1] - 1) * 100 - .47 if i + 61 < len(v) else None
        E.append([int(i), q, None if mn is None else round(mn, 1), None if r is None else round(r, 1), int(round(f.iloc[i]))])
    return E


# 止跌確認:三個燈亮起的日子(2021/11 以前 = 回測重算,和「近 20 年加權走勢」同一份;之後讀 data/tri3.json)
ST = {"止跌燈": "2008-12-17 2009-03-18 2011-10-13 2011-10-28 2012-02-02 2015-08-31 2016-02-18 2020-04-07",
      "共振": "2008-02-15 2008-07-25 2008-12-12 2009-01-16 2009-03-27 2011-09-16 2011-10-28 2014-10-24 2015-09-11 2015-12-25 2016-02-19 2018-11-02 2019-01-04 2020-04-24",
      "廣度回升": "2007-12-27 2009-03-19 2012-01-31 2015-10-01 2018-11-13 2020-04-08"}


def confirm(c, f):
    """恐懼燈亮過 20 個交易日內 + 三個止跌燈有兩個在 20 個交易日內亮起 → (今天狀態, 歷次成立日序號)"""
    ix = c.index
    try: H = json.load(open("data/tri3.json", encoding="utf-8")).get("hist") or {}
    except Exception: H = {}
    R = {}; on = {}
    for k, t in ST.items():
        a = pd.Series(False, ix); L = sorted(set(t.split()) | {x[0] for x in H.get(k, [])}); u = None
        for d in L:                                                        # 連著的兩段(前一段結束隔天又開始)算同一次
            i = ix.searchsorted(pd.Timestamp(d))
            if i < len(ix): a.iloc[i] = True; u = i
        R[k] = a.rolling(20, min_periods=1).max() > 0; on[k] = f"{ix[u]:%m/%d}" if u is not None and len(ix) - 1 - u < 20 else ""
    n = sum(x.astype(int) for x in R.values()); fe = (f <= LOW).rolling(20, min_periods=1).max() > 0; z = (n >= 2) & fe
    ev, last = [], -99
    for i in np.where((z & ~(n >= 2).shift(1, fill_value=False)).values)[0]:
        if i - last >= 20: ev.append(int(i)); last = i
    i = len(ix) - 1; j = i
    while j > 0 and z.iloc[j]: j -= 1
    return dict(on=on, n=sum(bool(v) for v in on.values()), fear=bool(fe.iloc[-1]), ok=bool(z.iloc[-1]), days=i - j, since=f"{ix[j + 1]:%m/%d}" if j < i else "", lv=(n.clip(upper=2) + fe) / 3), ev


def _tw_log():
    """台灣新聞標題:每天記正面/負面字數,累積滿一年再驗證要不要給權重(現在不影響分數)"""
    try:
        J = json.load(open("data/news.json", encoding="utf-8")); t = [x["t"] for x in J.get("國內", [])]; d = f"{pd.Timestamp.now(tz='Asia/Taipei'):%Y-%m-%d}"
        P = "漲|創高|新高|利多|買超|成長|上修|看好|反彈|強勢|調升|優於"; N = "跌|重挫|崩|利空|賣超|衰退|下修|看壞|警訊|風險|調降|低於|破底|恐慌"
        row = [d, sum(bool(re.search(P, x)) for x in t), sum(bool(re.search(N, x)) for x in t), len(t)]; p = f"{DIR}/tw_news.csv"
        L = [r for r in csv.reader(open(p, encoding="utf-8"))][1:] if os.path.exists(p) else []
        with open(p, "w", encoding="utf-8", newline="") as h: csv.writer(h, lineterminator="\n").writerows([["date", "pos", "neg", "n"]] + [r for r in L if r[0] != d] + [row])
    except Exception as e:
        print("恐懼燈:台灣新聞紀錄失敗", e)


CSS = """<style>#fgm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:none;align-items:center;justify-content:center;color:#1c2733;text-align:left}#fgm .fgb{background:#fff;width:min(900px,96vw);max-height:92vh;overflow:auto;border-radius:12px;padding:12px 16px;font-size:14px;line-height:1.6}
#fgm h4{font-size:16px;margin:12px 0 6px}#fgm .m{color:#66758a;font-size:13px}#fgm button{font:inherit;padding:4px 11px;border:1px solid #c5ced8;background:#fff;color:#1c2733;border-radius:7px;margin:0 4px 6px 0;cursor:pointer}#fgm button.o{background:#1a5fb4;color:#fff;border-color:#1a5fb4}#fgm .fgx{float:right}
#fgi{height:48px;overflow:hidden;background:#f4f6f8;border-radius:7px;padding:2px 8px}#fgc{width:100%;height:400px;display:block;touch-action:pan-y}#fgm table{border-collapse:collapse;width:100%;font-size:13.5px}#fgm td,#fgm th{padding:5px 6px;border-bottom:1px solid #e8edf2;text-align:left;white-space:nowrap;background:none;color:inherit}
#fgm i{display:inline-block;height:9px;border-radius:3px;margin-right:6px}#fgm .x{overflow-x:auto}#fgm details{border:1px solid #dde3ea;border-radius:9px;padding:8px 10px;margin-top:10px}#fgm summary{cursor:pointer;font-weight:700}
#fgm .bar{height:12px;border-radius:6px;background:linear-gradient(90deg,#0a8f5b 20%,#a9cfbe 20% 40%,#dfe4ea 40% 60%,#efc3bb 60%);position:relative;margin:8px 0}#fgm .bar b{position:absolute;top:-4px;width:4px;height:20px;background:#1c2733}</style>"""
JS = """<script>(function(){var D=__J__,n=D.c.length,Y=5,X=-1,q=function(s){return document.getElementById(s)},cv=q('fgc'),a=0,EM={};if(!cv)return;var KM={};D.e.forEach(function(e){EM[e[0]]=e});D.k.forEach(function(e){KM[e[0]]=e});
function st(u){return u[1]==null?'未滿 60 天':u[1]?'抓到相對低點':u[2]<-3?'太早亮':'太晚亮'}
function dr(){var w=cv.clientWidth;if(!w)return;a=Math.max(0,n-Y*245);var H=400,p=window.devicePixelRatio||1;cv.width=w*p;cv.height=H*p;var x=cv.getContext('2d');x.scale(p,p);var L=46,R=w-8,mn=1e9,mx=0,i;for(i=a;i<n;i++){mn=Math.min(mn,D.c[i]);mx=Math.max(mx,D.c[i])}mn*=.94;mx*=1.04;
var fx=function(i){return L+(i-a)/(n-1-a)*(R-L)},fy=function(v){return 255-Math.log(v/mn)/Math.log(mx/mn)*245},fs=function(v){return 375-v*.95};
x.font='11px sans-serif';x.fillStyle='#66758a';x.strokeStyle='#e8edf2';for(i=0;i<5;i++){var v=mn*Math.pow(mx/mn,(i+.3)/5),y=fy(v);x.beginPath();x.moveTo(L,y);x.lineTo(R,y);x.stroke();x.fillText((Math.round(v/100)*100).toLocaleString(),2,y+4)}
x.fillStyle='#d9f0e5';x.fillRect(L,fs(20),R-L,19);x.fillStyle='#66758a';[0,20,50,100].forEach(function(v){x.fillText(v,22,fs(v)+4)});
var lp='',ly=-99;for(i=a;i<n;i++){var yy=D.d[i].slice(0,4);if(yy!=lp){lp=yy;if(fx(i)-ly>38&&fx(i)<R-26){x.fillText(yy,fx(i),393);ly=fx(i)}}}
function ln(f,z,cl){x.strokeStyle=cl;x.lineWidth=1.4;x.beginPath();var on=0;for(var i=a;i<n;i++){if(z[i]==null){on=0;continue}on?x.lineTo(fx(i),f(z[i])):x.moveTo(fx(i),f(z[i]));on=1}x.stroke()}
ln(fy,D.c,'#1c2733');ln(fs,D.s,'#1a5fb4');
D.e.forEach(function(e){if(e[0]<a)return;var u=fx(e[0]),y=fy(D.c[e[0]])+5;x.beginPath();x.moveTo(u,y);x.lineTo(u-6,y+11);x.lineTo(u+6,y+11);x.closePath();x.lineWidth=1.6;x.strokeStyle=e[1]==null?'#8a97a6':'#0a8f5b';x.fillStyle=e[1]==null?'#c5ced8':e[1]?'#0a8f5b':'#fff';x.fill();x.stroke()});
D.k.forEach(function(e){if(e[0]<a)return;var u=fx(e[0]),y=fy(D.c[e[0]])-6;x.beginPath();x.moveTo(u,y);x.lineTo(u-7,y-13);x.lineTo(u+7,y-13);x.closePath();x.fillStyle='#e60000';x.fill()});
if(X>=a){x.strokeStyle='#8a97a6';x.lineWidth=1;x.beginPath();x.moveTo(fx(X),8);x.lineTo(fx(X),378);x.stroke()}}
function mv(e){var b=cv.getBoundingClientRect();X=Math.max(a,Math.min(n-1,Math.round(a+(e.clientX-b.left-46)/(b.width-54)*(n-1-a))));var u=null;for(var k=0;k<=Math.ceil((n-a)/120);k++){u=EM[X-k]||EM[X+k]||KM[X-k]||KM[X+k];if(u)break}if(u)X=u[0];var kk=KM[X];u=EM[X];
q('fgi').innerHTML=D.d[X]+'　大盤 '+D.c[X].toLocaleString()+'　分數 '+(D.s[X]==null?'—':Math.round(D.s[X]))+(u?'<br>▲ 恐懼燈・'+st(u)+(u[2]==null?'':'・之後 60 天內最低 '+(u[2]>0?'+':'')+u[2]+'%'):kk?'<br><b style="color:#e60000">▼ 恐懼 + 止跌確認</b>・'+(kk[2]==null?'未滿 120 天':'抱 120 天 '+(kk[2]>0?'+':'')+kk[2]+'%'):'');dr()}
cv.onpointermove=mv;cv.onpointerdown=mv;[1,5,10,20].forEach(function(y){var b=document.createElement('button');b.type='button';b.textContent=y+' 年';b.className=y==Y?'o':'';b.onclick=function(){Y=y;X=-1;[].forEach.call(q('fgr').children,function(z){z.className=z==b?'o':''});dr()};q('fgr').appendChild(b)});
window.addEventListener('resize',dr);window.FG_DRAW=dr;setTimeout(dr,50);
var pf=function(z){return z==null?'還沒滿':(z>0?'+':'')+z+'%'};q('fgk').innerHTML='<tr><th>成立日</th><th>大盤</th><th>抱 60 天</th><th>抱 120 天</th></tr>'+D.k.slice().reverse().map(function(e){return '<tr><td>'+D.d[e[0]]+'</td><td>'+D.c[e[0]].toLocaleString()+'</td><td>'+pf(e[1])+'</td><td>'+pf(e[2])+'</td></tr>'}).join('');
q('fgt').innerHTML='<tr><th>亮燈日</th><th>大盤</th><th>分數</th><th>結果</th><th>60 天內最低</th><th>抱 60 天</th></tr>'+D.e.slice().reverse().map(function(e){return '<tr><td>'+D.d[e[0]]+'</td><td>'+D.c[e[0]].toLocaleString()+'</td><td>'+e[4]+'</td><td>'+st(e)+'</td><td>'+(e[2]==null?'—':e[2]+'%')+'</td><td>'+(e[3]==null?'—':(e[3]>0?'+':'')+e[3]+'%')+'</td></tr>'}).join('')})();</script>"""


def page_html(fetch=True):
    """→ (標頭按鈕, 彈窗)"""
    if fetch: update()
    global LAST
    _tw_log(); c, f, S = LAST = score(); k = f.dropna().index[-1]; now = float(f[k]); on = now <= LOW
    global CF
    cf, ce = confirm(c, f); CF = cf; i0 = max(0, len(c) - 20 * 245 - 5); c0, f0 = c.iloc[i0:], f.iloc[i0:]; E = [[e[0] - i0] + e[1:] for e in events(c, f) if e[0] >= i0]
    D = dict(d=[f"{x:%Y/%m/%d}" for x in c0.index], c=[round(float(v)) for v in c0], s=[None if v != v else round(float(v), 1) for v in f0], e=E, k=[[i - i0, *[None if i + 1 + h >= len(c) else round((c.iloc[i + 1 + h] / c.iloc[i + 1] - 1) * 100 - .47, 1) for h in (60, 120)]] for i in ce if i >= i0])
    mk = " ".join(f"{'✔' if v else '✘'}{k}{v and f'({v})'}" for k, v in cf["on"].items()); print("恐懼燈:止跌確認", cf, "歷次", [f"{c.index[i]:%Y-%m-%d}" for i in ce])
    t = "極端恐懼" if on else "恐懼" if now <= 40 else "中性" if now < 60 else "貪婪" if now < 80 else "極端貪婪"; last = D["d"][E[-1][0]] if E else "—"
    hn = S["新聞"].loc[k] == S["新聞"].loc[k]; ws = {**{a: b * (1 - WN if hn else 1) for a, b in W.items()}, "新聞": WN if hn else 0}
    rows = "".join(f"<tr><td>{NM[a]}</td><td>{w * 100:.0f}%</td><td>" + ("<span class=m>暫時沒有資料</span>" if S[a].loc[k] != S[a].loc[k] else f"<i style='width:{S[a].loc[k] * .6:.0f}px;background:{'#0a8f5b' if S[a].loc[k] <= 20 else '#9aa7b5'}'></i>{S[a].loc[k]:.0f}") + "</td></tr>" for a, w in sorted(ws.items(), key=lambda z: -z[1]))
    print(f"恐懼燈:{k:%Y-%m-%d} {now:.0f} 分({t}),新聞{'有' if hn else '沒有'}算進去,歷史亮燈 {len(E)} 次,最近 {last}")
    sty = ("background:#e60000;color:#fff;font-weight:800;box-shadow:0 0 0 3px #f6b3b1" if cf["ok"] else "background:#0a8f5b;color:#fff;font-weight:800" if on else "background:#fff0dd;color:#b35300;border:1px solid #f2a65a" if now >= 80 else "background:#f4f6f8;color:#33475b;border:1px solid #c5ced8")
    txt = (f"🔔 恐懼 + 止跌確認 <b>成立</b>(3 項要 2 項,已 {cf['n']} 項)・{cf['since']} 起第 {cf['days']} 天" if cf["ok"] else f"😨 極端恐懼 <b>{now:.0f} 分</b>・等止跌確認(要 2 項,已 {cf['n']} 項)" if on else f"{'🟠' if now >= 80 else '😐'} 恐懼貪婪 <b>{now:.0f} 分</b>・{t}")
    chip = (f"<a{' data-z=1' if cf['ok'] else ''} href='#' class='tchip fgopen'" " onclick=\"var m=document.getElementById('fgm');if(m){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';window.FG_DRAW&&FG_DRAW()}return false\" "
            f"title='恐懼貪婪 {now:.0f} 分({t})。20 分以下 = 大盤可能在相對低檔。&#10;止跌確認:{mk}&#10;恐懼燈亮後 20 個交易日內,三個亮兩個才算確認。只當加分,進出仍看 6/6。點開看走勢和回測' style='{sty}'>{txt}"
            + (f" <small style='color:inherit;opacity:.9'>{mk}・現在 {now:.0f} 分</small>" if cf["ok"] or on else "") + "</a>")
    H = [("恐懼燈 2005~2015", 26, "31%", "-1.5%", "62%", "0.46", "-22.6%"), ("恐懼燈 2016~2026", 21, "52%", "+3.3%", "62%", "1.64", "-7.3%"), ("隨便買 2005~2015", 136, "5%", "+0.8%", "58%", "0.90", "-10.3%"), ("隨便買 2016~2026", 131, "8%", "+3.8%", "67%", "1.46", "-8.8%")]
    m = ("<div id=fgm onclick=\"if(event.target===this)this.style.display='none'\"><div class=fgb><button type=button class=fgx onclick=\"document.getElementById('fgm').style.display='none'\">✕</button><b style='font-size:17px'>台股恐懼燈</b>"
         f"<div><b style='font-size:30px'>{now:.0f}</b> 分・{t}　<span class=m>資料到 {k:%Y/%m/%d}・最近一次亮燈 {last}</span></div><div class=bar><b style='left:{min(99, now):.0f}%'></b></div>"
         "<div class=m>0 = 最恐懼,100 = 最貪婪。<b>20 分以下亮燈 = 大盤可能在相對低檔,只是提醒,不是買進訊號;進出仍看 6/6。</b><b>80 分以上只變橘色,不是賣出訊號</b>:回測 2005~2026 共 27 次,之後 60 個交易日平均還是上漲(2015 年以前 +4.1%、2016 年起 +5.6%)。</div>"
         f"<div style='margin-top:8px;padding:7px 10px;border-radius:9px;border:1.5px solid {'#e60000' if cf['ok'] else '#dde3ea'};background:{'#fff1f0' if cf['ok'] else '#fafbfd'}'><b>止跌確認 {cf['n']}/3</b>　{mk}" + (f"<br><b style='color:#c0392b'>🔔 已成立,{cf['since']} 起第 {cf['days']} 天</b>" if cf["ok"] else "<br>還沒成立" + ("" if cf["fear"] else "(近 20 個交易日沒亮過恐懼燈)")) + "<div class=m>恐懼燈亮後 20 個交易日內,三個亮兩個 = 確認。日期 = 近 20 個交易日內亮起的那天。只當加分,分批買回仍照 6/6。</div></div>"
         "<h4>歷史走勢</h4><div id=fgr></div><div id=fgi>點圖或滑過去看當天數字</div><canvas id=fgc></canvas><div class=m>▲ 實心 = 抓到相對低點;空心 = 太早或太晚亮;灰色 = 未滿 60 個交易日。<b style='color:#e60000'>▼ 紅色 = 恐懼 + 止跌確認</b>。相對低點 = 離前後各 60 個交易日的最低收盤 3% 以內,事後才知道。</div>"
         f"<h4>用了哪些指標</h4><div class=x><table><tr><th>指標</th><th>權重</th><th>目前位置(0 恐懼~100 貪婪)</th></tr>{rows}</table></div>"
         "<details><summary>恐懼 + 止跌確認・回測成績</summary><div class=x><table><tr><th>抱 120 個交易日</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>2015 前 / 2016 起</th></tr>"
         + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in q) + "</tr>" for q in [("<b>恐懼 + 三個亮兩個</b>", 8, "<b>+16.2%</b>", "100%", "沒有虧損", "+3.5%", "+12.8% / +18.3%"), ("恐懼 + 三個亮一個", 16, "+7.8%", "75%", "1.03", "−9.8%", "+1.6% / +15.8%"), ("三個亮兩個(不看恐懼)", 10, "+16.6%", "90%", "2.13", "+2.0%", "+15.0% / +18.3%"), ("只看恐懼燈", 46, "+1.3%", "57%", "0.95", "−15.6%", "−1.6% / +5.0%"), ("隨便買", 262, "+5.4%", "69%", "1.19", "−12.6%", "+2.3% / +8.7%")])
         + "</table></div><div class=m>成立隔天收盤買、扣成本 0.47%。<b>只有 8 次,而且是從幾十種搭配挑出來的,不能當成以後都會賺。</b>功勞主要在止跌訊號,恐懼燈的用處是提早提醒。只抱 60 天時勝率 62%、平均 +7.0%。</div><div class=x><table id=fgk></table></div></details>"
         "<details><summary>只看恐懼燈・回測成績</summary><div class=x><table><tr><th></th><th>筆數</th><th>抓到低點</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th></tr>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in r) + "</tr>" for r in H)
         + "</table></div><div class=m>2026/12/30 做的回測。亮燈隔天收盤買、抱 60 個交易日、扣成本 0.47%。樣本偏少;新聞的算法和權重是看過兩段資料後選的,成績可能偏樂觀。抓低點比隨便買準很多,但報酬沒有比較好。</div></details>"
         "<details><summary>歷次亮燈</summary><div class=x><table id=fgt></table></div></details>"
         "<div class=m style='margin-top:8px'>新聞用舊金山聯準會的美國新聞情緒指數,每週更新。台灣新聞從現在開始每天記錄,還沒算進分數。歷史統計,不是投資建議。</div></div></div>")
    return chip, CSS + m + JS.replace("__J__", json.dumps(D, separators=(",", ":")))


# ---------------------------------------------------------------- 高檔燈
WT = {"站上月線比例": .0437, "站上季線比例": .14301, "站上年線比例": .01896, "新高減新低": .0214, "大盤離半年線": .09831, "大盤波動": .09102, "VIX": .14356, "CNN": .17256, "外資": .1577, "融資": .10977}     # 過熱分數的權重(2005~2015 抓高點的能力)
HOT = 75
LAST = None
CF = {}
JS2 = """<script>(function(){var D=__J__,n=D.c.length,Y=5,X=-1,q=function(s){return document.getElementById(s)},cv=q('tpc'),a=0,E={};if(!cv)return;D.m.forEach(function(e){E[e[0]]=e});
var CO=['#e67e22','#e60000','#8a97a6','#7b3fb5'],NM=['6/6 出場','高檔確認(出場後第一次背離)','背離,但 6/6 持有中 → 不賣','先跌破年線 → 隔天買反1'];
function dr(){var w=cv.clientWidth;if(!w)return;a=Math.max(0,n-Y*245);var H=400,p=window.devicePixelRatio||1;cv.width=w*p;cv.height=H*p;var x=cv.getContext('2d');x.scale(p,p);var L=46,R=w-8,mn=1e9,mx=0,i;for(i=a;i<n;i++){mn=Math.min(mn,D.c[i]);mx=Math.max(mx,D.c[i])}mn*=.96;mx*=1.12;
var fx=function(i){return L+(i-a)/(n-1-a)*(R-L)},fy=function(v){return 255-Math.log(v/mn)/Math.log(mx/mn)*245},fs=function(v){return 375-v*.95};
D.o.forEach(function(o){var u=Math.max(a,o[0]),z=o[1]==null?n-1:o[1];if(z<a)return;x.fillStyle='rgba(120,130,145,.10)';x.fillRect(fx(u),10,fx(z)-fx(u),245)});
x.font='11px sans-serif';x.fillStyle='#66758a';x.strokeStyle='#e8edf2';for(i=0;i<5;i++){var v=mn*Math.pow(mx/mn,(i+.3)/5),y=fy(v);x.beginPath();x.moveTo(L,y);x.lineTo(R,y);x.stroke();x.fillText((Math.round(v/100)*100).toLocaleString(),2,y+4)}
x.fillStyle='#fdebd8';x.fillRect(L,fs(100),R-L,fs(75)-fs(100));x.fillStyle='#66758a';[0,50,75,100].forEach(function(v){x.fillText(v,22,fs(v)+4)});
var lp='',ly=-99;for(i=a;i<n;i++){var yy=D.d[i].slice(0,4);if(yy!=lp){lp=yy;if(fx(i)-ly>38&&fx(i)<R-26){x.fillText(yy,fx(i),393);ly=fx(i)}}}
function ln(f,z,cl){x.strokeStyle=cl;x.lineWidth=1.4;x.beginPath();var on=0;for(var i=a;i<n;i++){if(z[i]==null){on=0;continue}on?x.lineTo(fx(i),f(z[i])):x.moveTo(fx(i),f(z[i]));on=1}x.stroke()}
ln(fy,D.c,'#1c2733');ln(fs,D.s,'#c25e00');
D.m.forEach(function(e){if(e[0]<a)return;var u=fx(e[0]),y=fy(D.c[e[0]])-6;x.beginPath();x.moveTo(u,y);x.lineTo(u-7,y-13);x.lineTo(u+7,y-13);x.closePath();x.lineWidth=1.6;x.strokeStyle=CO[e[1]];x.fillStyle=e[1]==2?'#fff':CO[e[1]];x.fill();x.stroke()});
if(X>=a){x.strokeStyle='#8a97a6';x.lineWidth=1;x.beginPath();x.moveTo(fx(X),8);x.lineTo(fx(X),378);x.stroke()}}
function pf(z){return z==null?'還沒滿':(z>0?'+':'')+z+'%'}
function mv(e){var b=cv.getBoundingClientRect();X=Math.max(a,Math.min(n-1,Math.round(a+(e.clientX-b.left-46)/(b.width-54)*(n-1-a))));var u=null;for(var k=0;k<=Math.ceil((n-a)/120);k++){u=E[X-k]||E[X+k];if(u)break}if(u)X=u[0];
q('tpi').innerHTML=D.d[X]+'　大盤 '+D.c[X].toLocaleString()+'　過熱 '+(D.s[X]==null?'—':Math.round(D.s[X]))+(u?'<br><b style="color:'+CO[u[1]]+'">▼ '+NM[u[1]]+'</b>・之後 60 天大盤 '+pf(u[2]):'');dr()}
cv.onpointermove=mv;cv.onpointerdown=mv;[1,5,10,20].forEach(function(y){var b=document.createElement('button');b.type='button';b.textContent=y+' 年';b.className=y==Y?'o':'';b.onclick=function(){Y=y;X=-1;[].forEach.call(q('tpr').children,function(z){z.className=z==b?'o':''});dr()};q('tpr').appendChild(b)});
window.addEventListener('resize',dr);window.TP_DRAW=dr;setTimeout(dr,50);
q('tpt').innerHTML='<tr><th>日期</th><th>訊號</th><th>大盤</th><th>當天過熱</th><th>120 天內最高</th><th>之後 60 天</th><th>之後 120 天</th></tr>'+D.m.slice().reverse().map(function(e){return '<tr><td>'+D.d[e[0]]+'</td><td style="color:'+CO[e[1]]+';font-weight:700">'+NM[e[1]]+'</td><td>'+D.c[e[0]].toLocaleString()+'</td><td>'+(D.s[e[0]]==null?'—':Math.round(D.s[e[0]]))+'</td><td>'+(e[4]==null?'—':e[4]+(e[4]>=75?' ⭐':''))+'</td><td>'+pf(e[2])+'</td><td>'+pf(e[3])+'</td></tr>'}).join('')})();</script>"""


def top_html(pairs, dv, up, q, holding, days=3):
    """高檔燈。pairs = [(6/6 出場日, 全部買回日或 None)];dv = 廣度背離日;up = 廣度回升日;q = inv66_state 的結果(和反1 燈同一份狀態);holding = 6/6 持有中→ (按鈕, 彈窗)"""
    c, _, S = LAST or score(); ix = c.index; w = pd.Series(WT); X = S[list(WT)]; ok = (X.notna() * w).sum(axis=1); g = ((X.fillna(0) * w).sum(axis=1) / ok).where(ok >= .6)
    n = len(ix) - 1; pos = lambda d: int(min(ix.searchsorted(pd.Timestamp(d)), n)); gm = g.rolling(120, min_periods=20).max(); now = float(g.dropna().iloc[-1]); fut = lambda i, h: None if i + 1 + h > n else round((c.iloc[i + 1 + h] / c.iloc[i + 1] - 1) * 100, 1)
    dv = sorted(pd.Timestamp(d) for d in dv); up = [pd.Timestamp(d) for d in up]; M = []
    for a, b in pairs:
        if a >= ix[0]: M.append((pos(a), 0))
    for d in dv:
        z = next(((a, b) for a, b in pairs if a < d and (b is None or d <= b)), None)
        if z is None: M.append((pos(d), 2))
        elif not any(z[0] < x < d for x in dv) and not any(z[0] < x <= d for x in up): M.append((pos(d), 1))
    ma = c.rolling(220).mean(); bl = (c < ma).to_numpy()
    for a, b in pairs:                                       # 出場後先跌破年線(背離還沒出現)→ 反1、put 燈也買
        if a < ix[0]: continue
        k = next((i for i in range(pos(a), (n if b is None else pos(b)) + 1) if bl[i]), None)
        if k is not None and not any(a < x <= ix[k] for x in dv) and not any(a < x <= ix[k] for x in up): M.append((k, 3))
    s = q["s"]; mb = q.get("why") == "ma"; lastdv = dv[-1] if dv else None; md = lambda d: f"{d:%m/%d}"; star = lambda d: "・⭐ 之前過熱過" if gm.iloc[pos(d)] >= HOT else ""
    hold = s == "hold" or (holding and s in ("end", "sell", "skip", "wait")); rec = lastdv is not None and n - pos(lastdv) < 20
    G, Y, O, R = ("#f4f6f8", "#33475b", "1px solid #c5ced8"), ("#fffbe0", "#7a5c00", "1.5px solid #e6c84f"), ("#fff0dd", "#b35300", "1.5px solid #f2a65a"), ("#e60000", "#fff", "1.5px solid #e60000")
    if hold and rec: st, col, t, sub = 0, Y, "🟡 高檔背離・先不賣", f"{md(lastdv)} 出現,但 6/6 還持有中;過去 12 次有 11 次 60 天後還是漲"
    elif hold: st, col, t, sub = (1, O, f"🟠 過熱 {now:.0f} 分・不追", "不是賣出訊號,等 6/6 出場") if now >= HOT else (0, G, f"🏔 高檔燈 過熱 {now:.0f} 分", "6/6 持有中,沒有高檔訊號")
    elif s == "wait": st, col, t, sub = 2, O, "⚠ 高檔燈 2/3・6/6 已出場", f"{md(q['ex'])} 出場,等背離或跌破年線 {q['ma']:,.0f}{star(q['ex'])}"
    elif s == "skip": st, col, t, sub = 2, G, "🏔 高檔燈:這次不算", f"{md(q['ex'])} 出場後先出現廣度回升,大跌可能已結束"
    else:
        i = pos(q["d"]); lo = (c.iloc[i + 1:].min() / c.iloc[min(i + 1, n)] - 1) * 100 if i < n else 0; dn = f"・之後最多跌 {abs(lo):.1f}%" if lo < -.05 else ""
        st, col, t, sub = (3, G, "🏔 高檔燈:這次已結束", f"{md(q['d'])} {'跌破年線' if mb else '確認'}{dn}・等下一次 6/6 出場") if s in ("end", "sell") else (3, R, "🟢 跌破年線 3/3・買反1" if mb else "🟢 高檔確認 3/3", f"{md(q['d'])} {'跌破年線' if mb else '背離'},第 {n - i + 1} 天{dn}{star(q['d'])}")
    done = not hold and s in ("end", "sell", "skip"); tick = lambda k, a, b: f"<tr{' style=opacity:.55' if done and k > 1 else ''}><td>{'✔' if k else '✘'}</td><td><b>{a}</b></td><td style='white-space:normal'>{b}</td></tr>"
    exd = q.get("ex"); hx = gm.iloc[pos(exd)] if exd is not None and not hold else gm.iloc[-1]
    steps = ("<div class=x><table>" + tick(int(hx >= HOT), "① 過熱(只當加分 ⭐)", f"現在 {now:.0f} 分;{'出場前' if not hold else '近'} 120 天最高 {int(hx)} 分,75 分以上才算。不追高,但不是賣訊")
             + tick(0 if hold else 2, "② 6/6 出場", "還持有中" if hold else f"{exd:%Y/%m/%d} 出場。照 6/6 規則分批轉出") + tick(2 if st == 3 else 0, "③ 出場後背離或跌破年線", f"{q['d']:%Y/%m/%d} 收盤跌破年線,比背離先到" if st == 3 and mb else f"{q['d']:%Y/%m/%d} 背離。指數創 60 日新高,但站上年線的股票變少" if st == 3 else "先出現廣度回升,這次不算" if s == "skip" and not hold else "還沒出現(持有中的背離不算)" if hold else "還沒出現") + "</table></div>")
    print(f"高檔燈:{t}|{sub}|確認", [f"{ix[i]:%Y-%m-%d}" for i, k in M if k == 1], "持有中背離", sum(k == 2 for _, k in M))
    chip = (f"<a{' data-z=1' if st == 3 and s not in ('end', 'sell') else ''} href='#' class='tchip tpopen'" " onclick=\"var m=document.getElementById('tpm');if(m){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';window.TP_DRAW&&TP_DRAW()}return false\" "
            f"title='高檔燈:① 過熱 ② 6/6 出場 ③ 出場後第一次廣度背離,或先跌破年線。&#10;三段走完和反1 燈的買進同一天。6/6 持有中出現的背離不賣。點開看走勢和回測' style='background:{col[0]};color:{col[1]};border:{col[2]}'><b>{t}</b> <small style='color:inherit;opacity:.9'>{sub}</small></a>")
    i0 = max(0, len(c) - 20 * 245 - 5); rv = lambda i: None if gm.iloc[i] != gm.iloc[i] else int(gm.iloc[i])
    D = dict(d=[f"{x:%Y/%m/%d}" for x in ix[i0:]], c=[round(float(v)) for v in c.iloc[i0:]], s=[None if v != v else round(float(v), 1) for v in g.iloc[i0:]],
             m=[[i - i0, k, fut(i, 60), fut(i, 120), rv(i)] for i, k in sorted(M) if i >= i0], o=[[pos(a) - i0, None if b is None else pos(b) - i0] for a, b in pairs if b is None or pos(b) > i0])
    T = [("<b>③ 高檔確認</b>", 6, "<b>−11.3%</b>", "<b>83%</b>", "83%", "3.67", "−0.7%", "−12.7% / −9.9%"), ("③ 先跌破年線", 4, "−0.7%", "25%", "25%", "3.22", "−4.6%", "−5.2% / +3.8%"), ("背離,但 6/6 持有中", 12, "<b>+5.8%</b>", "8%", "8%", "0.41", "−10.8%", "+5.3% / +6.4%"), ("② 6/6 出場當天", 10, "−0.5%", "50%", "50%", "1.00", "−7.4%", "−4.9% / +4.0%"),
         ("① 過熱 75 分以上", 57, "+1.7%", "42%", "37%", "0.66", "−11.7%", "+0.9% / +3.0%"), ("隨便一天", 265, "+2.8%", "35%", "33%", "0.85", "−15.1%", "+1.4% / +4.3%")]
    U = [("🏔 灰色", "沒有高檔訊號,或這次已經結束", "不用動作"), ("🟠 過熱・不追", "6/6 持有中,過熱 75 分以上", "手上的<b>續抱</b>,不要加碼追高。不是賣訊"), ("🟡 高檔背離・先不賣", "6/6 持有中就出現背離", "<b>續抱</b>,等 6/6 出場。過去 12 次有 11 次 60 天後還是漲"),
         ("⚠ 2/3・6/6 已出場", "6 項全部成立", "照網站的 6/6 規則<b>分批轉出</b>,開始等背離或跌破年線"), ("🟢 跌破年線 3/3", "出場後還沒背離,就先收盤跌破年線", "<b>隔天買 00632R(反1)</b>,就是反1 燈那筆,同一輪不要買兩次"), ("🟢 高檔確認 3/3", "出場後第一次背離", "<b>隔天買 00632R(反1)</b>,就是反1 燈那筆,不要買兩次(先跌破年線時已經買過就不再買)。賣出也看反1 燈")]
    use = ("<details><summary>📖 使用方法・燈亮了怎麼做</summary><div class=x><table><tr><th>燈號</th><th>怎麼做</th></tr>" + "".join(f"<tr><td style='white-space:normal;width:46%'><b>{a}</b><br><span class=m>{b}</span></td><td style='white-space:normal'>{d}</td></tr>" for a, b, d in U)
           + "</table></div><div class=m>一句話:<b>分數高不賣,6/6 出場才賣,出場後背離或跌破年線才買反1。</b></div></details>"
           "<details><summary>📖 條件說明・三階段怎麼算</summary><div style='font-size:13.5px'><b>① 過熱(加分用 ⭐)</b>:10 個指標換成過去 3 年的位置再加權,75 分以上。沒有過熱也可以走到 ③。<br>"
           f"<b>② 6/6 出場</b>:下面 6 項全部成立,而且連續 {days} 個交易日(這條 2026/12/21 起才有):<br>　・本段 Z 曾大於 1.5<br>　・9 個天期曾同時全部 BUY<br>　・BUY 數降到 3 個以下<br>　・週 KD、月 KD 都是死亡交叉<br>　・本段 5 年線乖離曾大於 15%<br>　・90&gt;120、120&gt;150、150&gt;180 曾同時全部 BUY<br>"
           "<b>③ 高檔確認</b>:出場之後,<b>第一次</b>同一天符合這兩項:<br>　・加權收盤創 60 日新高<br>　・上市櫃站上年線的股票比例,比近 120 天最高時少 15 個百分點以上<br>白話:指數還在創高,但只剩少數大型股在撐。<br>"
           "<b>③ 的另一種:先跌破年線</b>:出場之後還沒背離,加權收盤就先低於 MA220。這不是高點訊號,是下跌確認,反1 燈和 put 燈會一樣亮。<br>"
           "<b>不算的情況</b>:出場後先出現「廣度回升」(上市站上年線比例跌破 11% 後回到 15% 以上),大跌可能已經結束,這次就不算。</div></details>")
    m = (CSS.replace("fgm", "tpm").replace("fgb", "tpb").replace("fgx", "tpx").replace("#fgi", "#tpi").replace("#fgc", "#tpc") + "<div id=tpm onclick=\"if(event.target===this)this.style.display='none'\"><div class=tpb><button type=button class=tpx onclick=\"document.getElementById('tpm').style.display='none'\">✕</button><b style='font-size:17px'>台股高檔燈(貪婪)</b>"
         f"<div style='margin:8px 0;padding:8px 12px;border-radius:9px;background:{col[0]};color:{col[1]};border:{col[2]}'><b>{t}</b>　{sub}</div>{steps}"
         "<div class=m><b>③(背離或跌破年線,哪個先到)和反1 燈的買進同一天,不是另一個買賣點。</b>背離如果出現在 6/6 持有中,不要賣。</div>"
         + use + "<h4>歷史走勢</h4><div id=tpr></div><div id=tpi>點圖或滑過去看當天數字</div><canvas id=tpc></canvas><div class=m><b style='color:#e60000'>▼ 紅</b> = 高檔確認;<b style='color:#7b3fb5'>▼ 紫</b> = 先跌破年線;<b style='color:#e67e22'>▼ 橘</b> = 6/6 出場;▽ 空心 = 背離但 6/6 持有中,不賣。灰底 = 6/6 出場到全部買回。下方橘線 = 過熱分數(0~100),和恐懼燈用同樣 10 個指標,但權重是抓高點用的,所以分數會不一樣。</div>"
         "<details><summary>📖 回測說明・成績(之後 60 個交易日)</summary><div class=x><table><tr><th>訊號</th><th>筆數</th><th>大盤平均</th><th>下跌機率</th><th>放空勝率</th><th>放空賺賠比</th><th>放空最差一成</th><th>大盤 2015 前 / 2016 起</th></tr>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in z) + "</tr>" for z in T)
         + "</table></div><div class=m>2026/12/30 做的回測,2005~2026,訊號隔天收盤起算,放空扣成本 0.47%(用加權指數模擬,不是 00632R 實際價格)。</div>"
         "<div style='font-size:13.5px;margin-top:6px'><b>怎麼看這張表</b><br>・<b>大盤平均</b>:訊號之後 60 個交易日,加權指數平均漲跌多少。負的才代表高檔訊號有用。<br>・<b>放空賺賠比</b>:放空賺錢時平均賺多少 ÷ 賠錢時平均賠多少,大於 1 比較好。<br>・<b>最差一成</b>:最不順的那 10% 大約賠多少。<br>"
         "<b>結論</b><br>・只看過熱去賣會太早下車:之後 60 天平均還漲 1.7%。<br>・同樣是背離,6/6 持有中平均漲 5.8%,出場後第一次平均跌 11.3%。差別在 6/6。<br>・6/6 出場當天,之後 60 天漲跌各半,所以是分批轉出,不是一次全部放空。<br>・把「過熱過」當必要條件會漏掉 2026/09/22 那次(之後跌 22.6%),所以只當加分。<br>"
         "・先跌破年線只有 4 次,固定抱 60 天只有 2015 那次賺;要照反1 燈的賣法(跌 15%、25% 分批賣)才有用,4 次是 −5.6%、+18.0%、+3.6%、+19.2%。<br>"
         "<b>限制</b>:高檔確認<b>只有 6 次</b>,其中 2014 年那次之後反而漲 3.3%。過熱的權重用 2005~2015 決定;背離條件是看過歷史後訂的,以後不一定一樣準。</div></details>"
         "<details><summary>每一次</summary><div class=x><table id=tpt></table></div><div class=m>⭐ = 120 天內過熱分數到過 75。</div></details><div class=m style='margin-top:8px'>歷史統計/回測,不是投資建議。</div></div></div>")
    return chip, m + JS2.replace("__J__", json.dumps(D, separators=(",", ":")))


if __name__ == "__main__":
    a, b = page_html(False); print(a[:200], len(b))
