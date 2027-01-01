"""高檔訊號燈「🛡 買 put」:6/6 出場後廣度背離或跌破年線哪個先到 → 隔天買約 3 個月、價外 5% 的台指賣權,到期續買,反1 賣完那天全賣。
權利金沒有歷史報價 → 用 Black-Scholes 估:IV = 近 30 日波動 ×1.1 + 價外加成(用 2025/04/02 三個真實報價校正),買貴 5%、提前賣便宜 5%。和反1 燈共用狀態"""
import json
from datetime import date, timedelta
from math import erf, log, sqrt

import numpy as np
import pandas as pd

import inv6t

H, OT, SK, BUY, SELL = 63, (0, .05, .10), .688, 1.05, .95
N = lambda x: .5 * (1 + erf(x / sqrt(2)))


def bs(S, K, T, v):
    if T <= 0: return max(K - S, 0)
    d = (log(S / K) + v * v * T / 2) / (v * sqrt(T)); return K * N(v * sqrt(T) - d) - S * N(-d)


def iv(b, m, T): return max(b * 1.1, .13) + min(.35, max(0, m) * SK * sqrt(21 / 252 / max(T, 5 / 252)))


class Mkt:
    def __init__(s, px):
        t = px.dropna().astype(float); r = np.log(t / t.shift()); s.t, s.p, s.ix = t, t.values, t.index; s.rv = np.sqrt((r ** 2).ewm(span=30).mean() * 252).values

    def cost(s, i, o): K = s.p[i] * (1 - o); return K, max(bs(s.p[i], K, H / 252, iv(s.rv[i], o, H / 252)), s.p[i] * 1e-5) * BUY

    def val(s, j, K, left): return bs(s.p[j], K, left / 252, iv(s.rv[j], (s.p[j] - K) / s.p[j], left / 252)) * SELL if left > 0 else max(K - s.p[j], 0)

    def segs(s, i, e, o):
        """從第 i 天收盤買,每 63 個交易日到期續買,到第 e 天全賣 → [[起點, [每天價值倍數…]]…]"""
        L, k = [], i
        while k < e:
            K, c = s.cost(k, o); z = min(k + H, e); L.append([k - i, [1.0] + [round(s.val(j, K, k + H - j) / c, 3) for j in range(k + 1, z + 1)], round(c * 50)]); k = z
        return L


def _st(r, y):
    r, y = np.array(r, float), np.array(y); w, l = r[r > 0], r[r <= 0]; f = lambda v: f"{v.mean():+.0f}%".replace("-", "−") if len(v) else "—"; p = np.percentile(r, 10)
    return [str(len(r)), f"<b>{f(r)}</b>", f"{(r > 0).mean():.0%}", f"{w.mean() / -l.mean():.1f}" if len(w) and len(l) else "—", "全賠" if p <= -99 else f"{p:+.0f}%".replace("-", "−"), f(r[y <= 2018]), f(r[y >= 2019])]


def contract(day):
    """最接近 3 個月(91 天)的月選:可交易 = 最近連續 3 個月 + 之後 2 個季月"""
    w3 = lambda y, m: (lambda a: a + timedelta(days=(2 - a.weekday()) % 7 + 14))(date(y, m, 1)); M, y, m = [], day.year, day.month
    if w3(y, m) <= day: y, m = y + m // 12, m % 12 + 1
    for n in range(12):
        if n < 3 or m % 3 == 0: M.append((w3(y, m), n >= 3))
        if len(M) == 5: break
        y, m = y + m // 12, m % 12 + 1
    return min(M, key=lambda q: abs((q[0] - day).days - 91))[0]


CSS = """<style>.ptb{font-size:13px;color:#333}.ptb h5{margin:11px 0 3px;font-size:14px;color:#222}.ptb svg{display:block;width:100%}.ptb .st{margin:3px 0;padding:4px 9px;border-left:4px solid #7b3fb5;background:#faf6fe;border-radius:0 8px 8px 0}.ptb .eg{border:1.5px dashed #7b3fb5;border-radius:10px;padding:6px 10px;margin:6px 0;line-height:1.7}
.ptb .bt{display:flex;flex-wrap:wrap;gap:5px;margin:5px 0;align-items:center}.ptb button{border:1.5px solid #7b3fb5;color:#5b2a8c;background:#fff;border-radius:99px;padding:1px 11px;font:700 12.5px/1.7 inherit;font-family:inherit;cursor:pointer}.ptb button.on{background:#7b3fb5;color:#fff}.ptb input{font:700 13px/1.5 inherit;font-family:inherit;padding:2px 6px;border:1.5px solid #b9a3d3;border-radius:7px;background:#fff;color:#222;box-sizing:border-box}
#ptn .wn{background:#fff3cd;color:#7a5200;border-radius:8px;padding:4px 9px;margin-top:4px;font-size:12.5px}#pti{background:#faf6fe;border:1px solid #dccbef;border-radius:8px;padding:4px 9px;height:52px;box-sizing:border-box;overflow:auto;line-height:1.7}#pto:not(:empty){margin-top:6px;padding:5px 10px;border-radius:8px}#pto.ok{background:#e6f6ea;color:#14602c}#pto.no{background:#fdeaea;color:#a11d1d}#pto small{display:block;color:#666;font-size:12px}.ptb .k2{display:grid;grid-template-columns:1fr 1fr;gap:7px;margin:5px 0}.ptb .k2 div{border:1px solid #e0d6ea;border-radius:9px;padding:4px 9px}.ptb .k2 b{display:block;font-size:18px}.ptb .u{color:#c0392b}.ptb .g{color:#1e7d45}
.iv6 .ptb table{font-size:12px}.iv6 .ptb th,.iv6 .ptb td{padding:3px 4px}.iv6 .ptb td:first-child,.iv6 .ptb th:first-child{min-width:0}#ptt tr[data-i]{cursor:pointer}#ptt tr.on td{background:#fff6da}@media(max-width:600px){.ptb .k2 b{font-size:15px}.iv6 .ptb th,.iv6 .ptb td{padding:3px 2px;font-size:11px}}</style>"""

SIM = r"""<h5>📈 模擬:買 put vs 買反1</h5>
<div class=bt><label>本金 <input id=ptm inputmode=numeric style='width:104px'> 元</label><label>put 每次用 <input id=ptf inputmode=decimal style='width:44px'> %</label><label>反1 每次用 <input id=ptg inputmode=decimal style='width:50px'> %</label></div>
<div class=bt id=ptx><button type=button data-c=1>複利</button><button type=button data-c=0>單利</button><i style='width:6px'></i><button type=button data-o=0>價平</button><button type=button data-o=1>價外 5%</button><button type=button data-o=2>價外 10%</button></div><div id=ptn style='font-size:12px;color:#666'></div>
<div class=k2 id=ptk></div><div class=bt id=ptr></div><div id=pti></div><svg id=ptl height=240></svg><div style='overflow-x:auto'><table id=ptt></table></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},P='#7b3fb5',G='#0a8f3c',KEY='putsim',o={m:1000000,f:5,g:100,c:1,o:1},cur=-1,at=null,g={},R=[];try{Object.assign(o,JSON.parse(localStorage.getItem(KEY)||'{}')||{})}catch(e){}
var n=function(x){return Math.round(x).toLocaleString('en')},w=function(x){return (Math.abs(x)>=1e8?(x/1e8).toFixed(2)+' 億':(x/1e4).toLocaleString('en',{maximumFractionDigits:1})+' 萬')},s=function(x){return '<b class='+(x>0?'u':x<0?'g':'')+' style="display:inline;font-size:inherit">'+(x>0?'+':x<0?'−':'')+w(Math.abs(x))+'</b>'},num=function(e){return parseFloat(String(e.value).replace(/[^0-9.]/g,''))||0},L=function(a){return a[a.length-1]},yr=function(t){return '20'+t.d[0].slice(0,2)};
function path(t,A,B){var a=A,b=B,pa=[A],pb=[];t.p[o.o].forEach(function(q){var put=(o.c?a:o.m)*o.f/100;put=Math.min(put,Math.max(a,0));var a0=a;q[1].forEach(function(v,k){if(k)pa[q[0]+k]=a0+put*(v-1)});a=pa[q[0]+q[1].length-1]});var gi=Math.min((o.c?b:o.m)*o.g/100,Math.max(b,0));t.s.forEach(function(v,k){pb[k]=B+gi*v/100});return {a:pa,b:pb}}
function calc(){R=[];var a=o.m,b=o.m,all={d:[],a:[],b:[],y:[],r:[],n:[]},nn=function(t){var z=t.p[o.o];return z.map(function(q,i){return z.length>1?i+1:0})};D.forEach(function(t){var one=path(t,o.m,o.m),q=path(t,a,b);all.y.push([all.d.length,yr(t)]);t.p[o.o].forEach(function(z){all.r.push(all.d.length+z[0])});all.n=all.n.concat(nn(t));all.d=all.d.concat(t.d);all.a=all.a.concat(q.a);all.b=all.b.concat(q.b);R.push({t:t,d:t.d,a:one.a,b:one.b,r:t.p[o.o].map(function(z){return z[0]}),n:nn(t),da:L(q.a)-a,db:L(q.b)-b,ea:L(q.a),eb:L(q.b)});a=L(q.a);b=L(q.b)});R.all=all}
var dd=function(a){var h=-1e18,m=0;a.forEach(function(v){h=Math.max(h,v);m=Math.min(m,v/h-1)});return (m*100).toFixed(0).replace('-','−')+'%'};
function kpi(){var A=R.all;$('ptk').innerHTML=[['買 put',A.a,P],['買反1',A.b,G]].map(function(k){var e=L(k[1]);return '<div><small>'+k[0]+'・6/6 出場後 '+D.length+' 輪</small><b style="color:'+k[2]+'">'+w(o.m)+' → '+w(e)+'</b><small>賺賠 '+s(e-o.m)+'・最大回落 '+dd(k[1])+'</small></div>'}).join('');
var Q=[];D.forEach(function(t,k){var a=k?R[k-1].ea:o.m;t.p[o.o].forEach(function(q){Q.push([yr(t),q[2],(o.c?a:o.m)*o.f/100])})});var bad=Q.filter(function(z){return z[1]>z[2]}),z=L(Q);
$('ptn').innerHTML=(o.c?'複利:賺賠都滾進下一次,每次用「當時資產」的比例買。':'單利:每次都用一開始本金的固定比例買,賺的錢放著不動。')+(o.f>20?' ⚠️ put 比例太高,連賠幾次就很難翻身。':'')+(bad.length?'<div class=wn>⚠️ 模擬可以買零點幾口,實際不行:這 '+Q.length+' 次有 <b>'+bad.length+' 次</b>用這個金額買不到一口。最近一次('+z[0]+')一口約 '+w(z[1])+',這裡只有 '+w(z[2])+'。</div>':'<div>這 '+Q.length+' 次都買得起至少一口。</div>')}
function info(){var t=cur<0?R.all:R[cur],k=at==null?t.d.length-1:at,d=t.d[k].split('/');$('pti').innerHTML='<b>20'+t.d[k]+'</b>　'+(cur<0?D.length+' 輪接起來':'這輪第 '+k+' 天')+(t.r.indexOf(k)>=0?'　<b style="color:'+P+'">▲ 買 put'+(t.n[t.r.indexOf(k)]?'(這輪第 '+t.n[t.r.indexOf(k)]+' 次)':'')+'</b>':'')+'<br><b style="color:'+P+'">put '+w(t.a[k])+'</b>　<b style="color:'+G+'">反1 '+w(t.b[k])+'</b>　差 '+s(t.a[k]-t.b[k])}
function line(){var v=$('ptl'),V=v.clientWidth;if(!V)return;var t=cur<0?R.all:R[cur],N=t.d.length-1,hi=-1e18,lo=1e18;t.a.concat(t.b).forEach(function(x){hi=Math.max(hi,x);lo=Math.min(lo,x)});var pad=(hi-lo)*.05||1;hi+=pad;lo-=pad;var l=6,r=62,X=function(i){return l+i*(V-l-r)/Math.max(1,N)},Y=function(x){return 12+(hi-x)*200/(hi-lo)},h='',raw=(hi-lo)/5,e=Math.pow(10,Math.floor(Math.log10(raw))),st=[1,2,5,10].map(function(z){return z*e}).filter(function(z){return z>=raw})[0];g={l:l,r:r,V:V,N:N};
for(var y=Math.ceil(lo/st)*st;y<=hi;y+=st)h+='<path d="M'+l+' '+Y(y)+'H'+(V-r)+'" stroke="#eceff2"/><text x='+(V-r+4)+' y='+(Y(y)+4)+' font-size=11 fill="#777">'+w(y)+'</text>';h+='<path d="M'+l+' '+Y(o.m)+'H'+(V-r)+'" stroke="#9aa5b1" stroke-dasharray="4 3"/>';
if(cur<0){var lx=-99;t.y.forEach(function(q){var x=X(q[0]),ok=x-lx>32&&x<V-r-20;if(ok)lx=x;h+='<path d="M'+x+' 12V212" stroke="#c9d1da" stroke-dasharray="3 3"/>'+(ok?'<text x='+(x+2)+' y=228 font-size=11 font-weight=700 fill="#444">'+q[1]+'</text>':'')})}else [0,N].forEach(function(i,k){h+='<text x='+X(i)+' y=228 text-anchor='+['start','end'][k]+' font-size=11 fill="#666">20'+t.d[i]+'</text>'});
[[t.b,G,2],[t.a,P,2.4]].forEach(function(q){h+='<polyline fill=none stroke="'+q[1]+'" stroke-width='+q[2]+' stroke-linejoin=round points="'+q[0].map(function(z,i){return X(i).toFixed(1)+','+Y(z).toFixed(1)}).join(' ')+'"/>'});
var i=at==null?N:at;h+='<path d="M'+X(i)+' 12V212" stroke="#555" stroke-dasharray="3 3"/><circle cx='+X(i)+' cy='+Y(t.b[i])+' r=4 fill="'+G+'" stroke="#fff"/><circle cx='+X(i)+' cy='+Y(t.a[i])+' r=4 fill="'+P+'" stroke="#fff"/>';
t.r.forEach(function(k,j){var nx=t.r[j+1],hit=nx!=null&&X(nx)-X(k)<13&&t.n[j],x=X(k)-(hit?9:0),y=Math.min(Y(t.a[k])+15+(hit?24:0),199),q=t.n[j];if(hit)h+='<path d="M'+X(k)+' '+(Y(t.a[k])+4)+'L'+x+' '+(y-8)+'" stroke="'+P+'" stroke-width=1 />';h+='<path d="M'+(x-5)+' '+y+'h10l-5 -8z" fill="'+P+'" stroke="#fff" stroke-width=1 paint-order=stroke />'+(q?'<text x='+x+' y='+(y+11)+' text-anchor=middle font-size=11 font-weight=800 fill="'+P+'" stroke="#fff" stroke-width=3 paint-order=stroke>'+q+'</text>':'')});v.innerHTML=h;info()}
function tab(){$('ptt').innerHTML='<tr><th>輪次<th>買 put<th>put 賺賠<th>put 累積<th>反1 賺賠<th>反1 累積</tr>'+R.map(function(q,i){return '<tr data-i='+i+(i==cur?' class=on':'')+'><td>'+yr(q.t)+(q.t.z?'':' 進行中')+'<td>'+q.r.length+' 次<td>'+s(q.da)+'<td>'+w(q.ea)+'<td>'+s(q.db)+'<td>'+w(q.eb)}).join('')}
function own(){var e=$('pto');if(!e)return;var c=+e.dataset.c,q=c/o.m*100,k=Math.floor(o.m*.05/c);e.className=k?'ok':'no';e.innerHTML='你的本金 <b>'+w(o.m)+'</b>:一口占 <b>'+(q<.1?'不到 0.1':q.toFixed(1))+'%</b><br>'+(k?'✅ 在 5% 以內,最多買 <b>'+n(k)+' 口</b>':'❌ 超過 5% 上限,<b>照規則不要買</b>')+'<small>本金在下面「模擬」改,這裡會跟著變</small>'}
function go(){try{localStorage.setItem(KEY,JSON.stringify(o))}catch(e){}calc();[].forEach.call($('ptx').querySelectorAll('button'),function(b){b.className=(b.dataset.c!=null?+b.dataset.c==o.c:+b.dataset.o==o.o)?'on':''});[].forEach.call($('ptr').children,function(b){b.className=+b.dataset.i==cur?'on':''});kpi();line();tab();own()}
[-1].concat(D.map(function(t,i){return i})).forEach(function(i){var b=document.createElement('button');b.type='button';b.dataset.i=i;b.textContent=i<0?D.length+' 輪接起來':yr(D[i]);$('ptr').appendChild(b)});
var pick=function(i){cur=+i;at=null;go()};$('ptr').onclick=function(e){if(e.target.dataset.i!=null)pick(e.target.dataset.i)};$('ptt').onclick=function(e){var r=e.target.closest('tr[data-i]');if(r)pick(r.dataset.i)};$('ptx').onclick=function(e){var d=e.target.dataset;if(d.c!=null)o.c=+d.c;else if(d.o!=null)o.o=+d.o;else return;go()};
$('ptm').value=n(o.m);$('ptf').value=o.f;$('ptg').value=o.g;$('ptm').addEventListener('input',function(){var v=num(this);this.value=v?n(v):'';if(v){o.m=v;go()}});$('ptf').addEventListener('input',function(){o.f=Math.min(100,num(this));go()});$('ptg').addEventListener('input',function(){o.g=Math.min(100,num(this));go()});
var mv=function(e){if(!g.V)return;var i=Math.round((e.clientX-$('ptl').getBoundingClientRect().left-g.l)*g.N/(g.V-g.l-g.r));i=Math.max(0,Math.min(g.N,i));if(i!==at){at=i;line()}};$('ptl').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')mv(e)});$('ptl').addEventListener('click',mv);
var dt=$('ptd');dt.addEventListener('toggle',function(){if(dt.open)go()});window.addEventListener('resize',function(){if(dt.open)line()})})()</script>"""


def html(px, q):
    """px = 加權收盤;q = build.inv66_state 的狀態(反1 燈同一個)。失敗回空字串"""
    try:
        m = Mkt(px); t = m.t; L = list(inv6t.PAST); s = q["s"]; f = lambda d: f"{d:%Y/%m/%d}"
        if q.get("d") is not None and f"{q['d']:%Y-%m-%d}" not in [d for d, _ in L]:
            b = [d for d, _, y in q["ev"] if y in ("6/6 買回", "站回年線")]; L.append((f"{q['d']:%Y-%m-%d}", b[0] if b else None))
        D, A, Y, inv = [], [[], [], []], [], []
        for d, b in L:
            x = inv6t.trade(t, d, b)
            if not x or len(x["s"]) < 2: continue
            i = int(m.ix.get_loc(pd.Timestamp(d))) + 1; e = i + len(x["s"]) - 1; S = [m.segs(i, e, o) for o in OT]
            D.append(dict(d=[z[2:] for z in x["d"]], s=x["s"], z=x["z"], p=S))
            if x["z"]:
                Y += [int(d[:4])] * len(S[0]); inv.append((x["f"][0], int(d[:4])))
                for k in range(3): A[k] += [(g[1][-1] - 1) * 100 for g in S[k]]
        Z = [(i, *m.cost(i, .05)) for i in range(int(m.ix.searchsorted(pd.Timestamp("2007-01-02"))), len(t) - H, H)]
        base = _st([(max(K - m.p[i + H], 0) / c - 1) * 100 for i, K, c in Z], [m.ix[i].year for i, _, _ in Z])
        rows = [("put 價平", _st(A[0], Y)), ("<b>put 價外 5% ★</b>", _st(A[1], Y)), ("put 價外 10%", _st(A[2], Y)), ("同期買反1", _st([a for a, _ in inv], [b for _, b in inv])), ("對照:平時每 3 個月都買", base)]
        tb = "<div style='overflow-x:auto'><table><tr><th>買法" + "".join(f"<th>{h}" for h in ("筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起")) + "</tr>" + "".join(f"<tr><td style='white-space:normal;min-width:78px'>{a}" + "".join(f"<td>{x}" for x in r) for a, r in rows) + "</table></div>"
        wy = "跌破年線" if q.get("why") == "ma" else "廣度背離"; G, LG, O = ("#efe4fa", "#5b2a8c", "#7b3fb5"), ("#f3f3f3", "#555", "#bbb"), ("#fff0dc", "#a14a00", "#e67e22"); n = len(t) - 1; act = s in ("new", "run", "part") and D and not D[-1]["z"]
        S = D[-1]["p"][1] if act else []; i0 = n - (len(D[-1]["s"]) - 1) if act else n; k = i0 + S[-1][0] if S else n; ago = n - k; K, c = m.cost(k if act and S else n, .05); r2 = lambda v: int(round(v / 200) * 200)
        exp = contract(m.ix[k if act and S else n].date()); cn = f"{exp.year} 年 {exp.month} 月到期(最後交易日約 {exp:%m/%d})、履約價約 {r2(K):,} 的台指賣權"
        nx = f"・到 {exp:%Y/%m/%d} 還沒出場就續買下一張"
        if act and q.get("pu") is not None: a, sub, col = ("🟠 put 全部賣掉", f"{f(q['pu'])} 先出現 ▲廣度回升,大跌可能已經結束・不再續買(反1 照自己的規則)", O) if q["pn"] < 5 else ("⚪ put 這次已結束", f"{f(q['pu'])} 出現 ▲廣度回升時已賣掉・不再續買,等下一次 6/6 出場", LG)
        elif s == "new": a, sub, col = "🟢 買 put(Buy Put)", f"{f(q['d'])} {wy}・買 {cn}", ("#7b3fb5", "#fff", "#c9a4ee")
        elif act and ago < 5 and len(S) > 1: a, sub, col = f"🔁 put 到期,續買第 {len(S)} 張", f"買 {cn}・反1 還沒賣完就繼續", ("#7b3fb5", "#fff", "#c9a4ee")
        elif act: a, sub, col = f"🟢 抱著 put(第 {max(1, len(S))} 張)", f"履約價約 {r2(K):,}{nx}・反1 全部賣掉那天,put 也全賣", G
        elif s == "sell": a, sub, col = "🟠 put 全部賣掉", "反1 已賣完,同一天賣掉 put,不再續買", O
        elif s == "end": z = D[-1]; a, sub, col = "⚪ put 這次已結束", f"{f(q['d'])} {wy}後買 {len(z['p'][1])} 次・20{z['d'][-1]} 跟反1 一起賣完・等下一次 6/6 出場", LG
        elif s == "wait": a, sub, col = "⚪ 買 put:等背離或跌破年線", f"6/6 已在 {f(q['ex'])} 出場・收盤跌破年線 {q['ma']:,.0f} 或廣度背離,哪個先到就隔天買;先出現 ▲廣度回升就不買", LG
        elif s == "skip": a, sub, col = "⚪ 買 put:這次不買", "先出現 ▲廣度回升,大跌可能已經結束・等下一次 6/6 出場", LG
        else: a, sub, col = "⚪ 買 put:6/6 持有中,不要買", "6/6 出場後,廣度背離或跌破年線哪個先到才買", LG
        pt = int(round(c / 10) * 10); eg = ("" if act or s == "new" else "<b style='color:#a14a00'>示意(現在不是買點)</b><br>") + f"以{'買進時' if act and S else '現在'}指數 {m.p[k if act and S else n]:,.0f} 來算:買 <b>{cn}</b><br>估計權利金約 {pt:,} 點,一口約 <b>{pt * 50:,} 元</b>(最多就賠這些)<br>到期時指數要低於 <b>{r2(K) - pt:,}</b> 才開始賺,高於 {r2(K):,} 就歸零<br>⚠️ 只用總資金 5% 的話,<b>至少要有約 {pt * 50 / .05 / 1e4:,.0f} 萬</b>才買得起一口。不夠就不要買,改買反1<div id=pto data-c={pt * 50}></div>"
        how = ("<h5>🛒 怎麼買</h5><div class=st><b>① 什麼時候</b>:6/6 出場後,「▼廣度背離」或「收盤跌破年線 MA220」<b>哪個先到,就隔天買</b>。先出現 ▲廣度回升就不買。</div>"
               "<div class=st><b>② 買哪一種</b>:臺指選擇權(TXO)的<b>月選賣權,買方(Buy Put)</b>。到期日約 <b>3 個月後</b>,履約價比指數<b>低 5%</b>。不要買週選或 1 個月的,訊號後常要等一兩個月才大跌。</div>"
               "<div class=st><b>③ 買多少</b>:每次最多用總資金 <b>5%</b>,先當作會全部賠掉。至少留 5 次的錢,2021 那輪拖了一年才等到大跌。</div>"
               "<div class=st><b>④ 沒跌怎麼辦</b>:到期歸零,只要反1 還沒賣完,就再買一張新的 3 個月 put。</div>"
               "<h5>💰 怎麼賣</h5><div class=st><b>⑤ 反1 全部賣掉那天,put 也全部賣掉</b>:大盤距近一年高點跌 25%,或跌 15% 賣過反1 的 1/3 後站上 10 日線,或大盤又站回年線 +2%(看錯了)。不要抱到結算等更多。</div>"
               "<div class=st><b>⑥ 最後防線</b>:還沒跌到位就先出現 ▲廣度回升,剩下的 put 賣掉、不再續買(保險用,歷史上沒用到,沒有回測能證明)。</div>"
               f"<div class=eg>{eg}</div>")
        note = ("<div style='font-size:12px;color:#666;line-height:1.7;margin-top:6px'><b>先看這些限制</b><br>・只有 9 輪,進出規則就是看這 9 次調出來的,成績會偏樂觀。<br>・<b>權利金是公式估的,不是真實成交價</b>:只用 2025/04/02 三個真實報價校正過。3 個月合約成交少、買賣價差大,實際會比較差。<br>"
                "・只能當<b>買方</b>。賣 put 的人可能賠超過本金。<br>・一點 50 元、歐式、現金結算,最後交易日是到期月份第三個星期三。以上是歷史統計/回測,不是投資建議。</div>")
        print("put 燈:", s, "・價外5%", rows[1][1][:4], "對照", base[:4])
        return (CSS + f"<details class=iv6 id=ptd><summary{' data-z=s' if s == 'sell' or (act and q.get('pu') is not None and q['pn'] < 5) else ' data-z=1' if s in ('new', 'run', 'part') and q.get('pu') is None else ''} style='background:{col[0]};color:{col[1]};border-color:{col[2]}' title='點一下看怎麼買賣、回測和模擬'><b>{a}</b> <span style='float:right;font-size:11.5px'>買賣方式・回測・模擬 ▾</span><small>{sub}</small></summary><div class='ivb ptb'>"
                + how + "<h5>📋 回測(每買一張算一筆)</h5>" + tb + SIM.replace("@DATA@", json.dumps(D, separators=(",", ":"))) + note + "</div></details>")
    except Exception as e:
        print("put 燈失敗", repr(e))
        return ""
