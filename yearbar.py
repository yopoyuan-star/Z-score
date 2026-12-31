"""「規則 vs 一直持有」下面的逐年直條圖(2000 年起),可以選哪一年到哪一年。
2000~2006 = build.EQ_CURVE(月底值,未扣成本);2007 年起 = data/nav20.json(每天更新、已扣成本),和「逐年報酬」彈窗同一份數字"""
import json

import numpy as np
import pandas as pd

MARK = "<!--YRV-->"


def calc(eq, J, close):
    """→ {r: [[年, 6/6 %, 持有 %]…], e: 算到哪一天}"""
    d = {}
    for x in eq.split(";"):
        a = x.split(","); y = int(a[0][:2]); d[y + (1900 if y > 50 else 2000)] = (float(a[1]), float(a[2]))
    R = [[y, *(round((d[y][k] / d[y - 1][k] - 1) * 100, 2) for k in (0, 1))] for y in range(2000, 2007)]
    t = close.dropna().astype(float); t = t[t.index >= pd.Timestamp(J["s"])].iloc[:len(J["c"])]
    N = pd.DataFrame({"c": np.array(J["c"], float), "x": t.values}, index=t.index); L = N.groupby(N.index.year).last()
    if L.index[0] != 2006: raise ValueError("nav20 起點不是 2006 年底")
    R += [[int(y), *(round(float((L.loc[y, k] / L.loc[y - 1, k] - 1) * 100), 2) for k in "cx")] for y in L.index[1:]]
    # 線圖:每月最後一天(1999/12 = 1 萬);2006/12 接上 nav20
    m = [(float(a[1]), float(a[2])) for a in (x.split(",") for x in eq.split(";")) if "0001" <= a[0] <= "0612"]; b = d[1999]
    W = [[10000, *(round(v[k] / b[k] * 1e4) for v in m)] for k in (0, 1)]; M = N.groupby([N.index.year, N.index.month]).last().iloc[1:]
    if len(m) != 84 or M.index[0] != (2007, 1): raise ValueError("月資料接不起來")
    for k, c in enumerate("cx"): z = W[k][-1] / float(L.loc[2006, c]); W[k] += [round(float(v) * z) for v in M[c]]
    return dict(r=R, w=W, e=f"{N.index[-1]:%Y/%m/%d}")


HTML = r"""<style>.yv{border-top:1px dashed var(--line);margin-top:8px;padding-top:6px;font-size:13px;line-height:1.55}.yv .h{font-weight:700}.yv .c{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;margin:4px 0}.yv select{font:700 13px/1.4 inherit;font-family:inherit;border:1.5px solid #1a5fb4;border-radius:7px;padding:2px 4px;background:#fff;color:#1a5fb4}
.yv button{font:700 12px/1.5 inherit;font-family:inherit;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:1px 9px;cursor:pointer}.yv button.on{background:#1a5fb4;color:#fff}.yv .b{background:#fff;color:#222;border:1px solid #d5dce5;border-radius:8px;padding:4px 9px;margin:4px 0}.yv #yvj{min-height:42px;background:#f3f8fe;border-color:#c5d8ef}.yv #yvi{min-height:42px;background:#fff9e6;border-color:#ecd68a}
.yv svg{display:block;width:100%;touch-action:pan-y}.yv .u{color:#c0392b}.yv .d{color:#1e7d45}.yv i{display:inline-block;width:10px;height:10px;margin-right:3px}.yv table{border-collapse:collapse;width:100%;font-size:12px;color:#222;background:#fff}.yv th,.yv td{padding:3px 3px;border-bottom:1px solid #e8ecf1;text-align:right;white-space:nowrap}.yv th:first-child,.yv td:first-child{text-align:left}.yv #yvt th{cursor:pointer;background:#f3f6fa}.yv summary{cursor:pointer;color:#1a5fb4;font-weight:700}.yv .n{color:var(--mut);font-size:11.5px}</style>
<div class=yv id=yv><div class=h>📊 逐年比較:6/6 vs 大盤</div><div class=c>從 <select id=yva></select> 年初到 <select id=yvb></select> 年底</div><div class=c id=yvq></div><div class=b id=yvs></div><div><i style="background:#d9534f"></i>照 6/6　<i style="background:#7d9cc4"></i>一直持有大盤　<span class=n>點一年看數字</span></div><svg id=yvg height=230></svg><div class=b id=yvi></div><div class=h style="margin-top:8px">📈 走勢:一開始投入 100 萬</div><div class=b id=yvj></div><svg id=yvl height=230></svg>
<details><summary>逐年表格和回測數字</summary><table id=yvk style="margin:5px 0"></table><table id=yvt></table></details>
<div class=n style="margin-top:4px">大盤 = 加權指數,兩邊都不含股息。2007 年起每天更新、已扣成本 0.47%;2000~2006 是月底值、沒扣成本,成績會稍微好看一點。上面那張線圖從 1999/06 算起、全程沒扣成本、只到 2026/12 中旬,所以年化比這裡高。反1 在 2015 以前是模擬價格,中華電是估算。用現在的規則回頭算,會偏樂觀。走勢圖每月一點、對數刻度(同樣的漲幅,高度一樣)。歷史統計/回測,不是投資建議。</div></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},R=D.r,A='#d9534f',B='#7d9cc4',y0=R[0][0],y1=R[R.length-1][0],a=y0,b=y1,sel=y1,sk=0,sd=1;if(!$('yv'))return;
var f=function(v,n){return (v>0?'+':v<0?'−':'')+Math.abs(v).toLocaleString('en',{minimumFractionDigits:n==null?1:n,maximumFractionDigits:n==null?1:n})},p=function(v){return '<b class='+(v>0?'u':v<0?'d':'')+'>'+f(v)+'%</b>'},yl=function(y){return y==y1&&D.e.slice(5)<'12/28'?y+' 至今':''+y},In=function(){return R.filter(function(r){return r[0]>=a&&r[0]<=b})},cum=function(q,k){return q.reduce(function(m,r){return m*(1+r[k]/100)},1)};
[$('yva'),$('yvb')].forEach(function(s,i){R.forEach(function(r){var o=document.createElement('option');o.value=o.textContent=r[0];s.appendChild(o)});s.onchange=function(){if(i)b=+s.value;else a=+s.value;if(a>b){if(i)a=b;else b=a}if(sel<a||sel>b)sel=b;go()}});
[['全部',y0,y1],['近 10 年',y1-9,y1],['近 5 年',y1-4,y1],['2000~2009',2000,2009],['2010~2019',2010,2019]].forEach(function(z){var e=document.createElement('button');e.type='button';e.textContent=z[0];e.dataset.k=z[1]+'-'+z[2];e.onclick=function(){a=z[1];b=z[2];if(sel<a||sel>b)sel=b;go()};$('yvq').appendChild(e)});
function dif(r){return Math.round((r[1]-r[2])*10)/10}
function info(){var r=R.filter(function(r){return r[0]==sel})[0],x=dif(r);$('yvi').innerHTML='<b>'+(sel-1)+' 年底 → '+(yl(sel)==sel?sel+' 年底':D.e)+'</b><br>6/6 '+p(r[1])+'　大盤 '+p(r[2])+'　'+(Math.abs(x)<.5?'差不多':x>0?'<b class=u>多賺 '+x.toFixed(1)+'</b>':'<b class=d>少賺 '+(-x).toFixed(1)+'</b>')}
function draw(){var v=$('yvg'),V=v.clientWidth;if(!V)return;var hi=0,lo=0,L=34,T=8,H=204,Q=In();Q.forEach(function(r){hi=Math.max(hi,r[1],r[2]);lo=Math.min(lo,r[1],r[2])});hi=Math.ceil((Q.length<=6?hi*1.12:hi)/20)*20||20;lo=Math.floor(lo/20)*20;var Y=function(x){return T+(hi-x)*(H-T)/(hi-lo)},s=(V-L-2)/Q.length,w=Math.min(22,s*.42),h='';
for(var g=lo;g<=hi;g+=20)h+='<path d="M'+L+' '+Y(g)+'H'+V+'" stroke="'+(g?'#e3e7ec':'#8a94a6')+'"/><text x='+(L-4)+' y='+(Y(g)+4)+' text-anchor=end font-size=10.5 fill="#777">'+g+'%</text>';
var st=s>30?1:s>17?2:s>11?3:5;Q.forEach(function(r,i){var x=L+s*(i+.5);if(r[0]==sel)h+='<rect x='+(x-s/2)+' y='+T+' width='+s+' height='+(H-T)+' fill="#ffe9a8"/>';[[r[1],A,-w],[r[2],B,0]].forEach(function(q){var t=Y(Math.max(0,q[0])),z=Y(Math.min(0,q[0]));h+='<rect x='+(x+q[2])+' y='+t+' width='+Math.max(1,w-.6)+' height='+Math.max(1,z-t)+' fill="'+q[1]+'"/>'});if(Q.length<=6)[[r[1],-w/2,A],[r[2],w/2,'#4a6f9e']].forEach(function(q){h+='<text x='+(x+q[1])+' y='+(q[0]>=0?Math.max(T+9,Y(q[0])-3):Y(q[0])+11)+' text-anchor=middle font-size=10 font-weight=700 fill="'+q[2]+'">'+f(q[0],0)+'</text>'});
if(i%st==0)h+='<text x='+x+' y='+(H+17)+' text-anchor=middle font-size=11 font-weight=700 fill="'+(r[0]==sel?'#a86b00':'#555')+'">'+(s>30?r[0]:"'"+String(r[0]).slice(2))+'</text>';h+='<rect data-y='+r[0]+' x='+(x-s/2)+' y=0 width='+s+' height=230 fill="transparent" style="cursor:pointer"/>'});v.innerHTML=h}
var at=null,G={},ix=function(y){return Math.min((y-y0+1)*12,D.w[0].length-1)},mm=function(v){return (v>=1e4?(v/1e4).toFixed(2)+' 億':v.toLocaleString('en',{maximumFractionDigits:v<1000&&v%1?1:0})+' 萬')},dt_=function(i){return i==D.w[0].length-1?D.e:(y0-1+Math.floor((i+11)/12))+'/'+('0'+((i+11)%12+1)).slice(-2)+' 底'};
function line(){var v=$('yvl'),V=v.clientWidth;if(!V)return;var s=ix(a-1),n=ix(b)-s,C=D.w.map(function(w){return w.slice(s,s+n+1).map(function(q){return q/w[s]*100})}),lo=1e9,hi=0;C[0].concat(C[1]).forEach(function(q){lo=Math.min(lo,q);hi=Math.max(hi,q)});var L=4,E=58,T=8,H=204,la=Math.log(lo*.95),lb=Math.log(hi*1.06),X=function(i){return L+i*(V-L-E)/n},Y=function(q){return T+(lb-Math.log(q))*(H-T)/(lb-la)},h='',ly=1e9;G={s:s,n:n,L:L,E:E,V:V};
if(sel>=a&&sel<=b)h+='<rect x='+X(ix(sel-1)-s)+' y='+T+' width='+(X(ix(sel)-s)-X(ix(sel-1)-s))+' height='+(H-T)+' fill="#ffe9a8"/>';
[20,30,40,50,60,70,80,90,100,110,120,130,150,170,200,250,300,400,500,700,1000,1500,2000,3000,5000,7000,10000,20000,50000].forEach(function(q){var l=Math.log(q);if(l<la||l>lb)return;var y=Y(q);if(ly-y<24)return;ly=y;h+='<path d="M'+L+' '+y+'H'+(V-E)+'" stroke="'+(q==100?'#9aa5b1':'#e3e7ec')+'"/><text x='+(V-E+5)+' y='+(y+4)+' font-size=10.5 fill="#777">'+mm(q)+'</text>'});
var sw=(V-L-E)/(b-a+1),lx=-99;for(var y=a;y<=b;y++){var x=X(ix(y-1)-s),t=sw>30?''+y:"'"+(''+y).slice(2);if(x-lx>(sw>30?30:26)&&x<V-E-12){lx=x;h+='<path d="M'+x+' '+T+'V'+H+'" stroke="#e9edf1"/><text x='+(x+1)+' y='+(H+17)+' font-size=11 font-weight=700 fill="#555">'+t+'</text>'}}
[[C[1],B,1.7],[C[0],A,2.2]].forEach(function(q){h+='<polyline fill=none stroke="'+q[1]+'" stroke-width='+q[2]+' stroke-linejoin=round points="'+q[0].map(function(z,i){return X(i).toFixed(1)+','+Y(z).toFixed(1)}).join(' ')+'"/>'});
var i=at==null?n:Math.min(at,n);h+='<path d="M'+X(i)+' '+T+'V'+H+'" stroke="#555" stroke-dasharray="3 3"/><circle cx='+X(i)+' cy='+Y(C[1][i])+' r=4 fill="'+B+'" stroke="#fff"/><circle cx='+X(i)+' cy='+Y(C[0][i])+' r=4 fill="'+A+'" stroke="#fff"/>';v.innerHTML=h;
var g=C[0][i]-C[1][i];$('yvj').innerHTML='<b>'+dt_(s+i)+'</b>　從 '+dt_(s)+'起<br><b style="color:'+A+'">6/6 '+mm(Math.round(C[0][i]))+'</b>　<b style="color:#4a6f9e">大盤 '+mm(Math.round(C[1][i]))+'</b>　'+(g>=0?'多 ':'少 ')+mm(Math.round(Math.abs(g)))}
function mv(e){if(!G.V)return;var i=Math.max(0,Math.min(G.n,Math.round((e.clientX-$('yvl').getBoundingClientRect().left-G.L)*G.n/(G.V-G.L-G.E))));if(i!==at){at=i;line()}}
function tab(){var q=In(),K=[function(r){return r[0]},function(r){return r[1]},function(r){return r[2]},dif];q.sort(function(m,n){return (K[sk](n)-K[sk](m))*sd});$('yvt').innerHTML='<tr>'+['年','6/6','大盤','差距'].map(function(t,i){return '<th data-i='+i+'>'+t+(i==sk?(sd>0?' ▼':' ▲'):'')+'</th>'}).join('')+'</tr>'+q.map(function(r){var x=dif(r);return '<tr><td><b>'+yl(r[0])+'</b></td><td>'+p(r[1])+'</td><td>'+p(r[2])+'</td><td class='+(x>=.5?'u':x<=-.5?'d':'')+'>'+f(x)+'</td></tr>'}).join('')}
function stat(q,k){var r=q.map(function(z){return z[k]}),W=r.filter(function(v){return v>0}),S=r.filter(function(v){return v<=0}),m=function(z){return z.reduce(function(i,j){return i+j},0)/z.length},o=r.slice().sort(function(i,j){return i-j}),t=(o.length-1)*.1,l=Math.floor(t),c=o[l]+(o[Math.min(l+1,o.length-1)]-o[l])*(t-l),h=Math.floor(q.length/2),an=function(z){return z.length?f((Math.pow(cum(z,k),1/z.length)-1)*100)+'%':'—'};return [r.length,f(m(r))+'%',Math.round(W.length/r.length*100)+'%',S.length?(W.length?(m(W)/-m(S)).toFixed(2):'0'):'沒虧過',f(c)+'%',an(q.slice(0,h))+' / '+an(q.slice(h))]}
function go(){$('yva').value=a;$('yvb').value=b;[].forEach.call($('yvq').children,function(e){e.className=e.dataset.k==a+'-'+b?'on':''});at=null;var q=In(),n=q.length,x=D.w[0][ix(b)]/D.w[0][ix(a-1)],z=D.w[1][ix(b)]/D.w[1][ix(a-1)],an=function(v){return n>1?'・年化 '+f((Math.pow(v,1/n)-1)*100)+'%':''},w=q.filter(function(r){return dif(r)>=.5}).length,l=q.filter(function(r){return dif(r)<=-.5}).length;
$('yvs').innerHTML='100 萬 → <b style="color:'+A+'">6/6 '+mm(Math.round(x*100))+'</b>'+an(x)+'<br>100 萬 → <b style="color:#4a6f9e">大盤 '+mm(Math.round(z*100))+'</b>'+an(z)+'<br>'+n+' 年裡,6/6 贏 <b class=u>'+w+'</b> 年、輸 <b class=d>'+l+'</b> 年'+(n-w-l?'、差不多 '+(n-w-l)+' 年':'');
$('yvk').innerHTML='<tr><th></th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>前/後段年化</th></tr>'+[['6/6',1],['大盤',2]].map(function(t){return '<tr><td>'+t[0]+'</td><td>'+stat(q,t[1]).join('</td><td>')+'</td></tr>'}).join('');info();draw();line();tab()}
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
