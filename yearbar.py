"""「規則 vs 一直持有」下面的逐年直條圖(2000 年起),可以選哪一年到哪一年。
2000~2006 = build.EQ_CURVE(月底值,未扣成本);2007 年起 = data/nav20.json(每天更新、已扣成本),和「逐年報酬」彈窗同一份數字"""
import json

import numpy as np
import pandas as pd

MARK = "<!--YRV-->"


def calc(eq, J, close):
    """四條:0 照規則・大盤、1 持有大盤、2 照規則・00631L、3 持有 00631L。→ {r: [[年, 四條的 %]…], w: 四條每月最後一天(1999/12 = 1 萬), e: 算到哪一天}
    00631L = 加權每日 2 倍、每年扣 1%(和上面線圖同一套模擬);照規則・00631L 2007 年起 = 6/6 完整規則每天的報酬,把股票那部分換成 00631L"""
    m = [tuple(map(float, a[1:5])) for a in (x.split(",") for x in eq.split(";")) if a[0] == "9912" or "0001" <= a[0] <= "0612"]
    t = close.dropna().astype(float); t = t[t.index >= pd.Timestamp(J["s"])].iloc[:len(J["c"])]; c = np.array(J["c"], float); x = t.values
    w = np.array([z[0] for z in J["w"]]) / 100; r1 = x[1:] / x[:-1] - 1; r2 = 2 * r1 - .01 / 252
    N = pd.DataFrame({0: c, 1: x, 2: np.r_[1, np.cumprod(c[1:] / c[:-1] + w[:-1] * (r2 - r1))], 3: np.r_[1, np.cumprod(1 + r2)]}, index=t.index)
    M = N.groupby([N.index.year, N.index.month]).last()
    if len(m) != 85 or M.index[0] != (2006, 12) or M.index[1] != (2007, 1): raise ValueError("月資料接不起來")
    W = [[v[k] / m[0][k] * 1e4 for v in m] + [float(v / M[k].iloc[0]) * m[-1][k] / m[0][k] * 1e4 for v in M[k].iloc[1:]] for k in range(4)]
    n = len(W[0]) - 1; at = lambda y: min((y - 1999) * 12, n)
    return dict(r=[[y, *(round((W[k][at(y)] / W[k][at(y - 1)] - 1) * 100, 2) for k in range(4))] for y in range(2000, N.index[-1].year + 1)],
                w=[[round(v) for v in z] for z in W], e=f"{N.index[-1]:%Y/%m/%d}")


HTML = r"""<style>.yv{border-top:1px dashed var(--line);margin-top:8px;padding-top:6px;font-size:13px;line-height:1.55}.yv .h{font-weight:700}.yv .c{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;margin:4px 0}.yv select{font:700 13px/1.4 inherit;font-family:inherit;border:1.5px solid #1a5fb4;border-radius:7px;padding:2px 4px;background:#fff;color:#1a5fb4}
.yv button{font:700 12px/1.5 inherit;font-family:inherit;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:1px 9px;cursor:pointer}.yv button.on{background:#1a5fb4;color:#fff}.yv .b{background:#fff;color:#222;border:1px solid #d5dce5;border-radius:8px;padding:4px 9px;margin:4px 0}.yv #yvj{min-height:42px;background:#f3f8fe;border-color:#c5d8ef}.yv #yvi{min-height:42px;background:#fff9e6;border-color:#ecd68a}
.yv svg{display:block;width:100%;touch-action:pan-y}.yv .u{color:#c0392b}.yv .d{color:#1e7d45}.yv i{display:inline-block;width:10px;height:10px;margin-right:3px}.yv table{border-collapse:collapse;width:100%;font-size:12px;color:#222;background:#fff}.yv th,.yv td{padding:3px 3px;border-bottom:1px solid #e8ecf1;text-align:right;white-space:nowrap}.yv th:first-child,.yv td:first-child{text-align:left}.yv #yvt th{cursor:pointer;background:#f3f6fa}.yv summary{cursor:pointer;color:#1a5fb4;font-weight:700}.yv .n{color:var(--mut);font-size:11.5px}</style>
<div class=yv id=yv><div class=h>📊 逐年比較:6/6 vs 一直持有</div><div class=c id=yvm></div><div class=c>從 <select id=yva></select> 年初到 <select id=yvb></select> 年底</div><div class=c id=yvq></div><div class=b id=yvs></div><div id=yvc></div><svg id=yvg height=230></svg><div class=b id=yvi></div><div class=h style="margin-top:8px">📈 走勢:一開始投入 100 萬</div><div class=b id=yvj></div><svg id=yvl height=230></svg>
<details><summary>逐年表格和回測數字</summary><table id=yvk style="margin:5px 0"></table><table id=yvt></table></details>
<div class=n style="margin-top:4px">大盤 = 加權指數,都不含股息。<b>00631L 是模擬的</b>:加權每日 2 倍、每年扣 1%(2014 年才上市);2026 年模擬 +58.8%,實際約 +48%,以實際價格為準。照 6/6 的買賣日和停損都跟大盤版同一天,只把股票換成 00631L。2007 年起每天更新、已扣成本 0.47%;2000~2006 是月底值、沒扣成本,成績會稍微好看一點。上面那張線圖從 1999/06 算起、全程沒扣成本、只到 2026/12 中旬,所以年化比這裡高。反1 在 2015 以前是模擬價格,中華電是估算。用現在的規則回頭算,會偏樂觀。走勢圖每月一點、回落用月底值算(月中會更深)、對數刻度(同樣的漲幅,高度一樣)。歷史統計/回測,不是投資建議。</div></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},R=D.r,C=['#d9534f','#1565c0','#e67e22','#5aa9e6'],NM=['照 6/6・大盤','持有大盤','照 6/6・00631L','持有 00631L'],md=0,y0=R[0][0],y1=R[R.length-1][0],a=y0,b=y1,sel=y1,sk=0,sd=1,at=null,G={};if(!$('yv'))return;
var K=function(){return md==2?[0,1,2,3]:md?[2,3]:[0,1]},PR=function(){return md==2?[0,2]:md?[2]:[0]},f=function(v,n){return (v>0?'+':v<0?'−':'')+Math.abs(v).toLocaleString('en',{minimumFractionDigits:n==null?1:n,maximumFractionDigits:n==null?1:n})},p=function(v){return '<b class='+(v>0?'u':v<0?'d':'')+'>'+f(v)+'%</b>'},cn=function(k,t){return '<b style="color:'+C[k]+'">'+(t||NM[k])+'</b>'},yl=function(y){return y==y1&&D.e.slice(5)<'12/28'?y+' 至今':''+y},In=function(){return R.filter(function(r){return r[0]>=a&&r[0]<=b})},dif=function(r,k){return Math.round((r[k+1]-r[k+2])*10)/10},ix=function(y){return Math.min((y-y0+1)*12,D.w[0].length-1)},mm=function(v){return v>=1e4?(v/1e4).toFixed(2)+' 億':Math.round(v).toLocaleString('en')+' 萬'},dt_=function(i){return i==D.w[0].length-1?D.e:(y0-1+Math.floor((i+11)/12))+'/'+('0'+((i+11)%12+1)).slice(-2)+' 底'};
[$('yva'),$('yvb')].forEach(function(s,i){R.forEach(function(r){var o=document.createElement('option');o.value=o.textContent=r[0];s.appendChild(o)});s.onchange=function(){if(i)b=+s.value;else a=+s.value;if(a>b){if(i)a=b;else b=a}if(sel<a||sel>b)sel=b;go()}});
[['全部',y0,y1],['近 10 年',y1-9,y1],['近 5 年',y1-4,y1],['2000~2009',2000,2009],['2010~2019',2010,2019]].forEach(function(z){var e=document.createElement('button');e.type='button';e.textContent=z[0];e.dataset.k=z[1]+'-'+z[2];e.onclick=function(){a=z[1];b=z[2];if(sel<a||sel>b)sel=b;go()};$('yvq').appendChild(e)});
$('yvm').innerHTML='標的 ';['大盤','00631L','一起比'].forEach(function(t,i){var e=document.createElement('button');e.type='button';e.textContent=t;e.onclick=function(){md=i;sk=0;sd=1;go()};$('yvm').appendChild(e)});
function info(){var r=R.filter(function(r){return r[0]==sel})[0];$('yvi').innerHTML='<b>'+(sel-1)+' 年底 → '+(yl(sel)==sel?sel+' 年底':D.e)+'</b>'+PR().map(function(k){var x=dif(r,k);return '<br>'+cn(k,k?'6/6・00631L':'6/6'+(md==2?'・大盤':''))+' '+p(r[k+1])+'　'+cn(k+1,'持有')+' '+p(r[k+2])+'　'+(Math.abs(x)<.5?'差不多':x>0?'<b class=u>多賺 '+x.toFixed(1)+'</b>':'<b class=d>少賺 '+(-x).toFixed(1)+'</b>')}).join('')}
function draw(){var v=$('yvg'),V=v.clientWidth;if(!V)return;var ks=K(),m=ks.length,hi=0,lo=0,L=38,T=8,H=204,Q=In();Q.forEach(function(r){ks.forEach(function(k){hi=Math.max(hi,r[k+1]);lo=Math.min(lo,r[k+1])})});var g0=hi-lo>200?50:20;hi=Math.ceil((Q.length<=6?hi*1.12:hi)/g0)*g0||g0;lo=Math.floor(lo/g0)*g0;var Y=function(x){return T+(hi-x)*(H-T)/(hi-lo)},s=(V-L-2)/Q.length,w=Math.min(22,s*.84/m),h='';
for(var g=lo;g<=hi;g+=g0)h+='<path d="M'+L+' '+Y(g)+'H'+V+'" stroke="'+(g?'#e3e7ec':'#8a94a6')+'"/><text x='+(L-4)+' y='+(Y(g)+4)+' text-anchor=end font-size=10.5 fill="#777">'+g+'%</text>';
var st=s>30?1:s>17?2:s>11?3:5;Q.forEach(function(r,i){var x=L+s*(i+.5);if(r[0]==sel)h+='<rect x='+(x-s/2)+' y='+T+' width='+s+' height='+(H-T)+' fill="#ffe9a8"/>';ks.forEach(function(k,j){var q=r[k+1],t=Y(Math.max(0,q)),z=Y(Math.min(0,q)),xx=x+(j-m/2)*w;h+='<rect x='+xx+' y='+t+' width='+Math.max(1,w-(w>4?.6:.2))+' height='+Math.max(1,z-t)+' fill="'+C[k]+'"/>';if(w>13)h+='<text x='+(xx+w/2)+' y='+(q>=0?Math.max(T+9,Y(q)-3):Y(q)+11)+' text-anchor=middle font-size='+(w<20?8.5:10)+' font-weight=700 fill="'+C[k]+'">'+f(q,0)+'</text>'});
if(i%st==0)h+='<text x='+x+' y='+(H+17)+' text-anchor=middle font-size=11 font-weight=700 fill="'+(r[0]==sel?'#a86b00':'#555')+'">'+(s>30?r[0]:"'"+String(r[0]).slice(2))+'</text>';h+='<rect data-y='+r[0]+' x='+(x-s/2)+' y=0 width='+s+' height=230 fill="transparent" style="cursor:pointer"/>'});v.innerHTML=h}
function line(){var v=$('yvl'),V=v.clientWidth;if(!V)return;var ks=K(),s=ix(a-1),n=ix(b)-s,Z=ks.map(function(k){var w=D.w[k];return w.slice(s,s+n+1).map(function(q){return q/w[s]*100})}),lo=1e9,hi=0;Z.forEach(function(z){z.forEach(function(q){lo=Math.min(lo,q);hi=Math.max(hi,q)})});var L=4,E=58,T=8,H=204,la=Math.log(lo*.95),lb=Math.log(hi*1.06),X=function(i){return L+i*(V-L-E)/n},Y=function(q){return T+(lb-Math.log(q))*(H-T)/(lb-la)},h='',ly=1e9;G={s:s,n:n,L:L,E:E,V:V};
if(sel>=a&&sel<=b)h+='<rect x='+X(ix(sel-1)-s)+' y='+T+' width='+(X(ix(sel)-s)-X(ix(sel-1)-s))+' height='+(H-T)+' fill="#ffe9a8"/>';
[5,10,20,30,40,50,60,70,80,90,100,110,120,130,150,170,200,250,300,400,500,700,1000,1500,2000,3000,5000,7000,10000,20000,50000,100000].forEach(function(q){var l=Math.log(q);if(l<la||l>lb)return;var y=Y(q);if(ly-y<24)return;ly=y;h+='<path d="M'+L+' '+y+'H'+(V-E)+'" stroke="'+(q==100?'#9aa5b1':'#e3e7ec')+'"/><text x='+(V-E+5)+' y='+(y+4)+' font-size=10.5 fill="#777">'+mm(q)+'</text>'});
var sw=(V-L-E)/(b-a+1),lx=-99;for(var y=a;y<=b;y++){var x=X(ix(y-1)-s),t=sw>30?''+y:"'"+(''+y).slice(2);if(x-lx>(sw>30?30:26)&&x<V-E-12){lx=x;h+='<path d="M'+x+' '+T+'V'+H+'" stroke="#e9edf1"/><text x='+(x+1)+' y='+(H+17)+' font-size=11 font-weight=700 fill="#555">'+t+'</text>'}}
for(var j=ks.length-1;j>=0;j--)h+='<polyline fill=none stroke="'+C[ks[j]]+'" stroke-width='+(ks[j]%2?1.6:2.2)+(ks[j]==3?' stroke-dasharray="4 2"':'')+' stroke-linejoin=round points="'+Z[j].map(function(z,i){return X(i).toFixed(1)+','+Y(z).toFixed(1)}).join(' ')+'"/>';
var i=at==null?n:Math.min(at,n);h+='<path d="M'+X(i)+' '+T+'V'+H+'" stroke="#555" stroke-dasharray="3 3"/>'+ks.map(function(k,j){return '<circle cx='+X(i)+' cy='+Y(Z[j][i])+' r=4 fill="'+C[k]+'" stroke="#fff"/>'}).join('');v.innerHTML=h;
$('yvj').innerHTML='<b>'+dt_(s+i)+'</b>　從 '+dt_(s)+'起'+PR().map(function(k){var j=ks.indexOf(k),g=Z[j][i]-Z[j+1][i];return '<br>'+cn(k,(k?'6/6・00631L ':md==2?'6/6・大盤 ':'6/6 ')+mm(Z[j][i]))+'　'+cn(k+1,'持有 '+mm(Z[j+1][i]))+(md==2?'':'　'+(g>=0?'多 ':'少 ')+mm(Math.abs(g)))}).join('')}
function mv(e){if(!G.V)return;var i=Math.max(0,Math.min(G.n,Math.round((e.clientX-$('yvl').getBoundingClientRect().left-G.L)*G.n/(G.V-G.L-G.E))));if(i!==at){at=i;line()}}
function tab(){var q=In(),ks=K(),F=[function(r){return r[0]}].concat(ks.map(function(k){return function(r){return r[k+1]}}));if(md<2)F.push(function(r){return dif(r,ks[0])});q.sort(function(m,n){return (F[sk](n)-F[sk](m))*sd});var hd=md==2?['年','6/6<br>大盤','持有<br>大盤','6/6<br>00631L','持有<br>00631L']:['年','6/6','一直持有','差距'];
$('yvt').innerHTML='<tr>'+hd.map(function(t,i){return '<th data-i='+i+'>'+t+(i==sk?(sd>0?' ▼':' ▲'):'')+'</th>'}).join('')+'</tr>'+q.map(function(r){var x=dif(r,ks[0]);return '<tr><td><b>'+yl(r[0])+'</b></td>'+ks.map(function(k){return '<td>'+p(r[k+1])+'</td>'}).join('')+(md<2?'<td class='+(x>=.5?'u':x<=-.5?'d':'')+'>'+f(x)+'</td>':'')+'</tr>'}).join('')}
function stat(q,k){var r=q.map(function(z){return z[k+1]}),W=r.filter(function(v){return v>0}),S=r.filter(function(v){return v<=0}),m=function(z){return z.reduce(function(i,j){return i+j},0)/z.length},o=r.slice().sort(function(i,j){return i-j}),t=(o.length-1)*.1,l=Math.floor(t),c=o[l]+(o[Math.min(l+1,o.length-1)]-o[l])*(t-l),h=Math.floor(q.length/2),an=function(z){return z.length?f((Math.pow(z.reduce(function(m,r){return m*(1+r[k+1]/100)},1),1/z.length)-1)*100)+'%':'—'};return [r.length,f(m(r))+'%',Math.round(W.length/r.length*100)+'%',S.length?(W.length?(m(W)/-m(S)).toFixed(2):'0'):'沒虧過',f(c)+'%',an(q.slice(0,h))+' / '+an(q.slice(h))]}
function go(){at=null;$('yva').value=a;$('yvb').value=b;[].forEach.call($('yvq').children,function(e){e.className=e.dataset.k==a+'-'+b?'on':''});[].forEach.call($('yvm').querySelectorAll('button'),function(e,i){e.className=i==md?'on':''});var q=In(),n=q.length,ks=K(),s=ix(a-1),e=ix(b);
$('yvc').innerHTML=ks.map(function(k){return '<span style="white-space:nowrap"><i style="background:'+C[k]+'"></i>'+NM[k]+'</span>'}).join('　')+'　<span class=n>點一年看數字</span>';
$('yvs').innerHTML='100 萬變成'+ks.map(function(k){var v=D.w[k][e]/D.w[k][s],d=0,h=0;for(var i=s;i<=e;i++){h=Math.max(h,D.w[k][i]);d=Math.min(d,D.w[k][i]/h-1)}return '<br>'+cn(k)+' <b>'+mm(v*100)+'</b><span class=n>'+(n>1?'・年化 '+f((Math.pow(v,1/n)-1)*100)+'%':'')+'・回落 '+f(d*100,0)+'%</span>'}).join('')+PR().map(function(k){var w=q.filter(function(r){return dif(r,k)>=.5}).length,l=q.filter(function(r){return dif(r,k)<=-.5}).length;return '<br>'+(md==2?(k?'00631L:':'大盤:'):n+' 年裡,')+'6/6 贏 <b class=u>'+w+'</b> 年、輸 <b class=d>'+l+'</b> 年'+(n-w-l?'、差不多 '+(n-w-l)+' 年':'')}).join('');
$('yvk').innerHTML='<tr><th></th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差<br>一成</th><th>前/後段年化</th></tr>'+ks.map(function(k){return '<tr><td style="white-space:normal">'+NM[k]+'</td><td>'+stat(q,k).join('</td><td>')+'</td></tr>'}).join('');info();draw();line();tab()}
function pick(y){if(y&&+y!=sel){sel=+y;info();draw();line()}}
$('yvg').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')pick(e.target.dataset.y)});$('yvg').addEventListener('click',function(e){pick(e.target.dataset.y)});$('yvl').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')mv(e)});$('yvl').addEventListener('click',mv);$('yvt').addEventListener('click',function(e){var h=e.target.closest('th');if(!h)return;var i=+h.dataset.i;if(i==sk)sd=-sd;else{sk=i;sd=1}tab()});
var dt=$('yv').closest('details');if(dt)dt.addEventListener('toggle',function(){if(dt.open){draw();line()}});addEventListener('resize',function(){draw();line()});go()})();</script>"""


def put(page, eq, close, f="data/nav20.json"):
    try:
        if page.count(MARK) != 1: raise ValueError(f"標記 {page.count(MARK)} 個")
        d = calc(eq, json.load(open(f, encoding="utf-8")), close)
        print(f"逐年直條圖:{d['r'][0][0]}~{d['r'][-1][0]},最後一年 6/6 {d['r'][-1][1]:+}% 大盤 {d['r'][-1][2]:+}%")
        return page.replace(MARK, HTML.replace("@DATA@", json.dumps(d, separators=(",", ":"))))
    except Exception as e:
        print("逐年直條圖失敗", e); return page.replace(MARK, "")
