"""🛟 樂活備援的績效・回測圖(卡片下方展開)。走勢每天用最新收盤畫;歷次日期、績效是 2027/01 回測結果(2007~2026,整套規則含反1、中華電、分批買回)"""
import json

import pandas as pd

# (6/6 出場, 沒有 6/6 時樂活備援會賣的日子, 全部買回)
PAST = [("2007-09-13", "2008-06-27", "2009-02-06"), ("2011-03-16", "2011-08-05", "2012-02-29"), ("2014-08-13", "2014-10-17", "2015-02-09"),
        ("2015-06-08", "2015-06-18", "2016-03-18"), ("2017-08-17", "2018-10-05", "2019-03-22"), ("2020-02-27", "2020-03-13", "2020-06-03"),
        ("2021-05-04", "2022-04-15", "2023-01-30"), ("2024-07-26", "2025-03-14", "2025-07-03"), ("2026-07-09", "2026-11-06", None)]
# 沒有 6/6 時,年線備援(收盤跌破年線 1.5%)會賣的日子;FALSE = 年線搶在 6/6 前誤賣:(賣, 全部買回, 同期大盤 %, 照規則 %)
MAD = ["2007-11-23", "2011-08-03", "2014-10-13", "2015-07-08", "2018-10-05", "2020-03-11", "2022-03-08", "2025-03-11", "2026-11-19"]
FALSE = [("2010-05-20", "2010-12-09", 17.9, -0.3), ("2012-10-23", "2013-02-04", 8.0, -3.3)]
MISSM = [(27.9, -28), (30.8, -21), (29.3, -21), (29.1, -21), (32.9, -21), (28.7, -21), (32.1, -21), (29.2, -21), (23.5, -24)]      # 漏掉那次時用年線備援
# 漏掉那次 6/6 時,整套規則 20 年變幾倍 / 最大回落:(沒有備援, 有備援)
MISS = [(23.0, -58, 34.9, -32), (31.2, -25, 34.8, -21), (44.3, -21, 37.5, -21), (30.2, -22, 40.8, -21), (36.7, -21, 43.5, -21),
        (26.7, -29, 34.1, -21), (35.1, -21, 43.1, -21), (26.5, -29, 38.3, -21), (30.3, -28, 33.3, -21)]
# 100 萬每年底變成多少萬(2006~2026)
_H = ("一直抱著", "#888", "2 3", [100, 109, 59, 105, 115, 90, 98, 110, 119, 107, 118, 136, 124, 153, 188, 233, 181, 229, 294, 370, 496])
_B, _O = "#1a5fb4", "#e67e22"
EQ = [[("6/6+樂活備援(和只用 6/6 相同)", _B, "", [100, 123, 103, 188, 206, 208, 227, 254, 257, 306, 330, 367, 378, 433, 702, 731, 839, 1047, 1318, 2262, 4124]),
       ("6/6+年線備援", _O, "", [100, 123, 103, 188, 174, 176, 174, 192, 194, 231, 249, 277, 285, 327, 530, 552, 634, 790, 995, 1708, 3113]), _H],
      [("樂活備援", _B, "", [100, 122, 102, 184, 202, 201, 219, 245, 246, 292, 315, 352, 363, 416, 661, 703, 794, 991, 1250, 2123, 3782]),
       ("沒有備援", "#d61f26", "5 3", [100, 122, 98, 178, 195, 194, 210, 234, 240, 277, 298, 333, 337, 386, 598, 638, 707, 874, 1103, 1799, 3158]),
       ("年線備援", _O, "", [100, 122, 102, 185, 172, 174, 172, 189, 191, 225, 243, 271, 279, 320, 515, 547, 617, 770, 971, 1652, 2927]), _H]]      # 6/6 正常 / 漏一次(9 種平均)

CSS = """<style>.lhb{border:1px solid #b9cbe4;border-radius:8px;margin:8px 0 10px;padding:0 10px;background:var(--card,#fff);font-size:13px}.lhb>summary{cursor:pointer;padding:9px 0;font-weight:700;color:#1a5fb4;margin:0}
.lhb h4{font-size:14px;margin:12px 0 4px}.lhb>summary{list-style:none}.lhb>summary::-webkit-details-marker{display:none}.lhb .lbbt{display:grid;grid-template-columns:repeat(4,1fr);gap:5px;margin:4px 0;max-width:420px}.lhb .lbbt button{min-height:40px;padding:0;border:1px solid #9db9e3;border-radius:6px;background:transparent;color:inherit;font:inherit;font-weight:700;cursor:pointer}
.lhb .lbbt button[aria-pressed=true]{background:#1a5fb4;color:#fff}.lhb svg{display:block;width:100%;height:auto;touch-action:pan-y}.lhb .lbrd{min-height:2.9em;line-height:1.45;margin:2px 0}.lhb .lbmd{display:grid;grid-template-columns:1fr 1fr;gap:5px;margin:4px 0;max-width:420px}.lhb .lbmd button{min-height:40px;border:1px solid #9db9e3;border-radius:6px;background:transparent;color:inherit;font:inherit;font-weight:700;cursor:pointer}.lhb .lbmd button[aria-pressed=true]{background:#1a5fb4;color:#fff}.lhb .lblg{display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12px}
.lhb .lblg i{display:inline-block;width:18px;border-top:3px solid;vertical-align:4px;margin-right:4px}.lhb table{border-collapse:collapse;width:100%;font-size:12.5px}.lhb td,.lhb th{border:1px solid #cdd6e2;padding:4px 5px;text-align:right}.lhb td:first-child,.lhb th:first-child{text-align:left}.lhb tr.on td{background:#fff3cd;color:#222}
.lhb small{color:var(--mut,#666);line-height:1.5;display:block;margin:4px 0 8px}</style>"""

JS = r"""<script>(function(){var D=__D__,R=document.getElementById('lhbt');if(!R)return;var q=function(s){return R.querySelector(s)},N='#8a93a0',cur=0;
var dt=[],a=0;D.d.forEach(function(x){a+=x;dt.push(a)});var ds=function(i){var t=new Date((dt[i]+D.t0)*864e5);return t.getUTCFullYear()+'/'+('0'+(t.getUTCMonth()+1)).slice(-2)+'/'+('0'+t.getUTCDate()).slice(-2)},fm=function(v){return Math.round(v).toLocaleString('en-US')},pc=function(v){return (v>=0?'+':'−')+Math.abs(v*100).toFixed(1)+'%'};
function mk(x,y,k,s){return k=='s'||k=='x'?'<rect x="'+(x-s*.85)+'" y="'+(y-s*.85)+'" width="'+s*1.7+'" height="'+s*1.7+'" fill="'+(k=='x'?'#fff':'#e67e22')+'" stroke="'+(k=='x'?'#e67e22':'#fff')+'" stroke-width="'+(k=='x'?2:1)+'"/>':k=='v'?'<path d="M'+(x-s)+','+(y-s*1.8)+'h'+2*s+'L'+x+','+y+'Z" fill="#d61f26" stroke="#fff"/>':k=='d'?'<path d="M'+x+','+(y-s)+'l'+s+','+s+'l-'+s+','+s+'l-'+s+',-'+s+'Z" fill="#1a5fb4" stroke="#fff"/>':'<path d="M'+(x-s)+','+(y+s*1.8)+'h'+2*s+'L'+x+','+y+'Z" fill="#0a8f3c" stroke="#fff"/>'}
var V={};function draw(k){cur=k;var n=D.c.length,p=k?(k<10?D.r[k-1]:[D.f[k-10][0],null,D.f[k-10][1]]):null,A=p?Math.max(0,p[0]-65):0,B=p?Math.min(n-1,(p[2]==null?n-1:p[2])+30):n-1,lo=1e9,hi=0,i;for(i=A;i<=B;i++){lo=Math.min(lo,D.c[i]);hi=Math.max(hi,D.c[i])}
if(k)D.b.forEach(function(b){if(b[0]>=A&&b[0]<=B)lo=Math.min(lo,b[1],b[2])});var W=360,H=230,L=36,T=18,G=H-20,lg=Math.log,l0=lg(lo*.95),l1=lg(hi*(k?1.03:1.12)),X=function(i){return +(L+(i-A)/(B-A)*(W-L-6)).toFixed(1)},Y=function(v){return +(T+(l1-lg(v))/(l1-l0)*(G-T)).toFixed(1)},s='';
D.f.forEach(function(r){if(r[0]>B||r[1]<A)return;var x0=X(Math.max(A,r[0])),x1=X(Math.min(B,r[1]));s+='<rect x="'+x0+'" y="'+T+'" width="'+Math.max(1,x1-x0)+'" height="'+(G-T)+'" fill="#e67e22" opacity=".18"/>'});D.r.forEach(function(r,j){if(r[0]>B||(r[2]!=null&&r[2]<A))return;var x0=X(Math.max(A,r[0])),x1=X(r[2]==null?B:Math.min(B,r[2]));s+='<rect x="'+x0+'" y="'+T+'" width="'+Math.max(1,x1-x0)+'" height="'+(G-T)+'" fill="#7f93ad" opacity=".16"/>'});
var st=k?(hi-lo>12000?5000:hi-lo>5000?2000:hi-lo>2200?1000:500):0,g=k?[]:[5000,10000,20000,40000];if(k)for(i=Math.ceil(lo/st)*st;i<=hi;i+=st)g.push(i);g.forEach(function(v){s+='<line x1="'+L+'" x2="'+(W-6)+'" y1="'+Y(v)+'" y2="'+Y(v)+'" stroke="'+N+'" stroke-opacity=".25"/><text x="'+(L-3)+'" y="'+(Y(v)+3.5)+'" text-anchor="end" font-size="10" fill="'+N+'">'+(v/1000)+'k</text>'});
var m=k?4:5;for(i=0;i<m;i++){var z=Math.round(A+(B-A)*(i+.5)/m);s+='<text x="'+X(z)+'" y="'+(H-6)+'" text-anchor="middle" font-size="10" fill="'+N+'">'+(k?ds(z).slice(2,7):ds(z).slice(0,4))+'</text>'}
if(k)[[1,'#1a5fb4'],[2,'#e67e22']].forEach(function(z){var bp=D.b.filter(function(b){return b[0]>=A&&b[0]<=B}).map(function(b){return X(b[0])+','+Y(b[z[0]])}).join(' ');s+='<polyline points="'+bp+'" fill="none" stroke="'+z[1]+'" stroke-dasharray="4 3"/>'});
var sp=k?1:5,pt=[];for(i=A;i<=B;i+=sp)pt.push(X(i)+','+Y(D.c[i]));pt.push(X(B)+','+Y(D.c[B]));s+='<polyline points="'+pt.join(' ')+'" fill="none" stroke="currentColor" stroke-width="'+(k?1.5:1.1)+'" stroke-linejoin="round"/>';
D.r.forEach(function(r,j){if(k&&j!=k-1)return;var z=k?6:3.6;s+=mk(X(r[0]),Y(D.c[r[0]])-2,'v',z)+mk(X(r[1]),Y(D.c[r[1]]),'d',z);s+=mk(X(D.m[j]),Y(D.c[D.m[j]]),'s',k?5.5:3);if(r[2]!=null)s+=mk(X(r[2]),Y(D.c[r[2]])+2,'t',z);if(!k)s+='<text x="'+X(r[0])+'" y="'+(Y(D.c[r[0]])-11)+'" text-anchor="middle" font-size="11" font-weight="700" fill="#d61f26">'+(j+1)+'</text>'});
D.f.forEach(function(r,j){if(k&&k!=j+10)return;var z=k?6:3;s+=mk(X(r[0]),Y(D.c[r[0]]),'x',z)+mk(X(r[1]),Y(D.c[r[1]])+2,'t',z);if(!k)s+='<text x="'+X(r[0])+'" y="'+(Y(D.c[r[0]])-9)+'" text-anchor="middle" font-size="10" font-weight="700" fill="#e67e22">誤</text>'});s+='<line class="lbcx" y1="'+T+'" y2="'+G+'" stroke="'+N+'" stroke-dasharray="2 2" visibility="hidden"/>';q('.lbg1').innerHTML=s;V={A:A,B:B,L:L,W:W,X:X};
[].forEach.call(R.querySelectorAll('.lbbt button'),function(b,j){b.setAttribute('aria-pressed',j==k)});[].forEach.call(R.querySelectorAll('.lbms tr[data-k]'),function(t){t.className=t.dataset.k==k?'on':''});
if(!k){q('.lbr1').innerHTML='點編號放大那一次,手指在圖上滑動看每天收盤。'}else if(k>9){var F=D.f[k-10];q('.lbr1').innerHTML='<b style="color:#c25f00">年線備援 '+ds(F[0])+' 誤賣 '+fm(D.c[F[0]])+'</b><br>'+ds(F[1])+' 全部買回 '+fm(D.c[F[1]])+'<br>這段大盤 +'+F[2]+'%,照規則 −'+Math.abs(F[3])+'%;樂活沒有賣'}else{var c6=D.c[p[0]],cb=D.c[p[1]],dd=dt[p[1]]-dt[p[0]];q('.lbr1').innerHTML='<b style="color:#d61f26">6/6 '+ds(p[0])+' 賣 '+fm(c6)+'</b><br><b style="color:#1a5fb4">樂活 '+ds(p[1])+' 賣 '+fm(cb)+'</b>(晚 '+dd+' 天,'+(cb<c6?'低 ':'高 ')+Math.abs((cb/c6-1)*100).toFixed(1)+'%)'+ml(k-1,c6)+(p[2]==null?'<br>還沒全部買回':'<br>'+ds(p[2])+' 全部買回 '+fm(D.c[p[2]]))}}
function ml(j,c6){var i=D.m[j],v=D.c[i],g=(v/c6-1)*100;return '<br><b style="color:#c25f00">年線 '+ds(i)+' 賣 '+fm(v)+'</b>(晚 '+(dt[i]-dt[D.r[j][0]])+' 天,'+(g<0?'低 ':'高 ')+Math.abs(g).toFixed(1)+'%)'}
function mv(e){var o=q('.lbg1').getBoundingClientRect(),x=(e.clientX-o.left)/o.width*360,i=Math.round(V.A+(x-V.L)/(V.W-V.L-6)*(V.B-V.A));i=Math.max(V.A,Math.min(V.B,i));var l=q('.lbcx');l.setAttribute('x1',V.X(i));l.setAttribute('x2',V.X(i));l.setAttribute('visibility','visible');q('.lbt1').textContent=ds(i)+' 收 '+fm(D.c[i])}

var E,n=D.e[0][0][3].length,lx=function(i){return +(40+i/(n-1)*300).toFixed(1)},ly=function(v){return +(12+(Math.log(5200)-Math.log(v))/(Math.log(5200)-Math.log(50))*170).toFixed(1)};
function d2(k){E=D.e[k];var s='';[100,300,1000,3000].forEach(function(v){s+='<line x1="40" x2="352" y1="'+ly(v)+'" y2="'+ly(v)+'" stroke="'+N+'" stroke-opacity=".25"/><text x="36" y="'+(ly(v)+3.5)+'" text-anchor="end" font-size="10" fill="'+N+'">'+v+'萬</text>'});for(var i=0;i<n;i+=5)s+='<text x="'+lx(i)+'" y="198" text-anchor="middle" font-size="10" fill="'+N+'">'+(2006+i)+'</text>';
E.slice().reverse().forEach(function(e){s+='<polyline points="'+e[3].map(function(v,i){return lx(i)+','+ly(v)}).join(' ')+'" fill="none" stroke="'+e[1]+'" stroke-width="2" stroke-dasharray="'+e[2]+'" stroke-linejoin="round"/>'});s+='<line class="lbcy" y1="12" y2="182" stroke="'+N+'" stroke-dasharray="2 2" visibility="hidden"/>';q('.lbg2').innerHTML=s;
q('.lblg').innerHTML=E.map(function(e){return '<span><i style="border-color:'+e[1]+';border-top-style:'+(e[2]?'dashed':'solid')+'"></i>'+e[0]+' <b></b></span>'}).join('');[].forEach.call(R.querySelectorAll('.lbmd button'),function(b,j){b.setAttribute('aria-pressed',j==k)});sh(n-1)}
function m2(e){var o=q('.lbg2').getBoundingClientRect(),i=Math.max(0,Math.min(n-1,Math.round(((e.clientX-o.left)/o.width*360-40)/300*(n-1)))),l=q('.lbcy');l.setAttribute('x1',lx(i));l.setAttribute('x2',lx(i));l.setAttribute('visibility','visible');sh(i)}function sh(i){q('.lby2').textContent=(2006+i)+' 年底';E.forEach(function(e,j){R.querySelectorAll('.lblg b')[j].textContent=e[3][i].toLocaleString('en-US')+' 萬'})}
function on(e){var t=e.target.closest&&e.target.closest('#lhbt');if(!t)return;R=t;var b=e.target.closest('.lbbt button'),w=e.target.closest('.lbmd button');if(e.type=='click'){if(w)d2([].indexOf.call(R.querySelectorAll('.lbmd button'),w));if(b){q('.lbt1').textContent='';draw([].indexOf.call(R.querySelectorAll('.lbbt button'),b))}}else if(e.target.closest('.lbg1'))mv(e);else if(e.target.closest('.lbg2'))m2(e)}
['click','pointermove','pointerdown'].forEach(function(k){document.addEventListener(k,on,true)});d2(0);draw(0)})()</script>"""


def html(c, op=False):
    """c = 加權每日收盤"""
    import lhbak
    full = c.astype(float).dropna(); s = full["2006-12-29":]; ix = s.index; at = lambda d: int(ix.searchsorted(pd.Timestamp(d))) if d else None
    w = full.resample("W-FRI").last().dropna(); lo = (w.rolling(20).mean() - 2 * w.rolling(20).std()).dropna(); lo = lo[(lo.index >= ix[0])]
    ma = full.rolling(220).mean().reindex(ix); pos = lambda d: min(int(ix.searchsorted(d, side="right")) - 1, len(ix) - 1)
    b = [[pos(d), round(float(v)), round(float(ma.iloc[pos(d)]))] for d, v in lo.items()]
    o = (ix - pd.Timestamp("1970-01-01")).days; J = lhbak_full()
    R = [[at(x), at(y), at(z or J.get(x))] for x, y, z in PAST]
    D = dict(t0=0, d=[int(o[0])] + [int(q) for q in (o[1:] - o[:-1])], c=[round(float(v)) for v in s], r=R, b=b, e=EQ, m=[at(x) for x in MAD], f=[[at(x), at(y), u, v] for x, y, u, v in FALSE])
    def cel(u, v, p=None): return f"<td>{'<b style=color:' + ('#d61f26' if u > p else '#2e9e5b') + '>' if p else ''}{u:.1f} 倍{'</b>' if p else ''}<br>{str(v).replace('-', '−')}%</td>"
    ms = "".join(f"<tr data-k={i + 1}><td>{i + 1}. 漏 {x[:4]}</td>{cel(p, q)}{cel(u, v, p)}{cel(a_, b_, p)}</tr>" for i, ((x, _, _), (p, q, u, v), (a_, b_)) in enumerate(zip(PAST, MISS, MISSM)))
    ms += "<tr><td><b>平均</b></td><td>31.6 倍<br>−28%</td><td><b style=color:#d61f26>37.8 倍</b><br>−22%</td><td><b style=color:#2e9e5b>29.3 倍</b><br>−22%</td></tr>"
    return (CSS + f"<details class=lhb id=lhbt{' open' if op else ''}><summary>📈 備援績效・回測圖(樂活 vs 年線)▾</summary>"
            "<h4>近 20 年:6/6、樂活備援、年線備援賣在哪</h4><div class=lbbt><button type=button>全部</button>" + "".join(f"<button type=button aria-label='第 {i + 1} 次 {x[0][:4]}'>{i + 1}</button>" for i, x in enumerate(PAST)) + "".join(f"<button type=button aria-label='年線誤賣 {x[0][:4]}' style='border-color:#e67e22'>誤 {x[0][:4]}</button>" for x in FALSE) + "</div>"
            "<div class='lbrd lbr1' aria-live=polite></div><svg class=lbg1 viewBox='0 0 360 230' role=img aria-label='加權指數近 20 年,標出 9 次 6/6 出場、樂活備援、年線備援會賣的位置與全部買回'></svg>"
            "<small class=lbt1 style='min-height:1.5em;margin:0'></small><small><b style='color:#d61f26'>▼ 6/6 出場</b>　<b style='color:#1a5fb4'>◆ 樂活備援</b>　<b style='color:#c25f00'>■ 年線備援</b>　<b style='color:#c25f00'>□ 年線誤賣</b>　<b style='color:#0a8f3c'>▲ 全部買回</b><br>◆■ = 萬一 6/6 沒出現時會賣的位置。灰底 = 6/6 出場到全部買回,橘底 = 年線誤賣那兩段。放大時:藍虛線 = 樂活下緣、橘虛線 = 年線。<br>樂活平均晚 181 天、賣價低 5.8%,沒誤賣過;年線平均晚 155 天、低 3.7%,但在 6/6 前誤賣 2 次。</small>"
            "<h4>100 萬放 20 年(整套規則)</h4><div class=lbmd><button type=button>6/6 都正常</button><button type=button>6/6 漏掉一次</button></div><b class=lby2></b><div class=lblg></div>"
            "<svg class=lbg2 viewBox='0 0 360 204' role=img aria-label='100 萬放 20 年:6/6 加樂活備援 4124 萬、加年線備援 3113 萬、一直抱著 496 萬;漏一次時樂活 3782 萬、沒備援 3158 萬、年線 2927 萬'></svg>"
            "<small>漏一次 = 假設 9 次裡有一次 6/6 沒出現,9 種情況取平均。手指滑動看每年。</small>"
            "<h4>每輪績效(賣出到全部買回)</h4><table><tr><th></th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th></tr><tr><td>6/6+樂活備援</td><td>9</td><td>+14.8%</td><td>78%</td><td>2.81</td><td>−6.0%</td></tr><tr><td>6/6+年線備援</td><td>11</td><td>+11.8%</td><td>64%</td><td>4.53</td><td>−4.9%</td></tr><tr><td>只用樂活出場</td><td>9</td><td>+11.1%</td><td>78%</td><td>2.04</td><td>−7.1%</td></tr><tr><td>只用年線出場</td><td>11</td><td>+9.1%</td><td>64%</td><td>3.11</td><td>−5.2%</td></tr></table>"
            "<small>年化(2018 以前/2019 起)、最大回落:<br>6/6+樂活備援 20.4%(11.7%/34.7%)、−21%<br>6/6+年線備援 18.8%(9.1%/34.7%)、−21%<br>只用樂活 15.6%(8.2%/27.6%)、−32%<br>只用年線 15.3%(7.4%/28.2%)、−28%</small>"
            "<h4>萬一漏掉那一次 6/6</h4><table class=lbms><tr><th>20 年變幾倍/最大回落</th><th>沒備援</th><th>樂活備援</th><th>年線備援</th></tr>" + ms + "</table>"
            "<small>紅 = 比沒備援好,綠 = 比較差。樂活 9 次有 8 次較好,2014 那種小回檔會賣錯;年線只有 3 次較好,因為每次都多了 2010、2012 兩次誤賣。反1、中華電是模擬值,買回條件只看台股,已扣成本、不含股息,只有 9 輪。以上是歷史統計/回測,不是投資建議。</small></details>"
            + JS.replace("__D__", json.dumps(D, separators=(",", ":"), ensure_ascii=False)))


def lhbak_full():
    import os
    return json.load(open("data/cyc_full.json", encoding="utf-8")) if os.path.exists("data/cyc_full.json") else {}
