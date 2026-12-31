"""買賣規則卡「📊 逐年報酬」彈窗:6/6 完整規則 vs 一直持有加權指數,近 20 年每年報酬。
資料 = data/nav20.json 的 c(6/6 完整規則每日淨值,build.py 每次更新會接著算)和加權收盤,所以今年的數字每天自動更新"""
import json

import numpy as np
import pandas as pd

MARK = "<!--YRB-->"
BTN = "<span class='rbw y66b' tabindex=0 role=button id=y66o title='近 20 年每年報酬:6/6 vs 一直持有'>逐年報酬</span>"


def _stat(r):
    r = np.array(r); w, l = r[r > 0], r[r <= 0]
    return [round(float(r.mean()), 1), int(round((r > 0).mean() * 100)), None if not len(l) else round(float(w.mean() / -l.mean()), 2) if len(w) else 0, round(float(np.percentile(r, 10)), 1), round(float(r.min()), 1)]


def calc(J, close):
    """每年 [年, 6/6, 持有, 年內最大回落 6/6, 持有](%);年內回落從前一年最後一天算起"""
    t = close.dropna().astype(float); t = t[t.index >= pd.Timestamp(J["s"])].iloc[:len(J["c"])]
    N = pd.DataFrame({"c": np.array(J["c"], float), "x": t.values}, index=t.index)
    ys = sorted(set(N.index.year))[1:][-20:]; E = {y: N[N.index.year == y].index[-1] for y in [ys[0] - 1, *ys]}
    dd = lambda s: round(float((s / s.cummax() - 1).min() * 100), 1)
    R = []
    for y in ys:
        s = N.loc[E[y - 1]:E[y]]; R.append([y, *(round(float((s[k].iloc[-1] / s[k].iloc[0] - 1) * 100), 1) for k in "cx"), dd(s.c), dd(s.x)])
    P = {}
    cg = lambda a, b, k: round(float(((N[k][E[b]] / N[k][E[a]]) ** (365.25 / (E[b] - E[a]).days) - 1) * 100), 1)
    for n in (20, 10, 5):
        q = R[-n:]; a, z = q[0][0] - 1, q[-1][0]; h = q[len(q) // 2 - 1][0]; s = N.loc[E[a]:E[z]]
        P[n] = [[cg(a, z, k), round(float(s[k].iloc[-1] / s[k].iloc[0] * 100)), dd(s[k]), *_stat([r[i] for r in q]), cg(a, h, k), cg(h, z, k)] for i, k in ((1, "c"), (2, "x"))] + [[a + 1, h, h + 1, z]]
    e = N.index[-1]; iso = N.index.isocalendar(); Z = N[(~pd.Index(iso.year * 100 + iso.week).duplicated(keep="last")) | N.index.isin(list(E.values()))]    # 走勢圖:每週最後一天 + 每年最後一天
    Z = Z.loc[E[ys[0] - 1]:]; ch = "0123456789abcdefghijklmnopqrstuvwxyz"
    W = dict(s=f"{Z.index[0]:%Y-%m-%d}", g="".join(ch[min(35, (b - a).days)] for a, b in zip(Z.index[:-1], Z.index[1:])), c=[round(float(v / Z.c.iloc[0]) * 1e4) for v in Z.c], x=[round(float(v / Z.x.iloc[0]) * 1e4) for v in Z.x])
    return dict(r=R, p=P, e=f"{e:%Y/%m/%d}", now=e.year, w=W)


HTML = r"""<style>.rbw.y66b{margin-left:3px;padding:0 4px;cursor:pointer}#y66w{position:fixed;inset:0;z-index:2147482000;background:rgba(0,0,0,.45);display:none;align-items:center;justify-content:center;padding:10px;box-sizing:border-box}#y66w.on{display:flex}
#y66w .bx{background:#fff;color:#222;border-radius:14px;width:min(860px,100%);max-height:calc(100dvh - 20px);overflow:auto;padding:12px 16px 14px;box-sizing:border-box;font-size:14px;line-height:1.6}
#y66w .hd{display:flex;align-items:center;gap:8px;font-size:17px;font-weight:800;position:sticky;top:-12px;background:#fff;padding:4px 0 6px;z-index:2}#y66w .hd button{margin-left:auto;border:0;background:#eef1f5;border-radius:99px;width:34px;height:34px;font-size:16px;cursor:pointer;color:#333}
#y66w .pb{display:flex;gap:6px;margin:0 0 8px}#y66w .pb button{border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:2px 14px;font:700 13.5px/1.6 inherit;font-family:inherit;cursor:pointer}#y66w .pb button.on{background:#1a5fb4;color:#fff}
#y66w .k{display:grid;grid-template-columns:1fr 1fr;gap:8px}#y66w .k div{border:1px solid #dde3ea;border-radius:10px;padding:6px 11px}#y66w .k b{font-size:21px;display:block;line-height:1.35}#y66w small{color:#666;font-size:12.5px}
#y66i{background:#f5f8fd;border:1px solid #d5e2f3;border-radius:8px;padding:5px 10px;margin:8px 0 4px;height:54px;box-sizing:border-box;font-size:13.5px;overflow:auto}#y66s,#y66l{display:block;width:100%}#y66l{touch-action:pan-y}#y66j{background:#f5f8fd;border:1px solid #d5e2f3;border-radius:8px;padding:4px 10px;margin:5px 0 2px;height:54px;box-sizing:border-box;font-size:13.5px;overflow:auto}
#y66w table{border-collapse:collapse;width:100%;font-size:14px;margin-top:6px}#y66w th,#y66w td{padding:5px 6px;border-bottom:1px solid #e8ecf1;text-align:right;white-space:nowrap}#y66w th{font-size:12.5px;color:#555;background:#f7f9fb}#y66t th{cursor:pointer}#y66w th:first-child,#y66w td:first-child{text-align:left}#y66t tr.on td{background:#fff6da}#y66t tbody tr{cursor:pointer}#y66w .u{color:#c0392b}#y66w .d{color:#1e7d45}
#y66w .nt{font-size:12.5px;color:#666;line-height:1.7;margin-top:8px}#y66w h4{margin:12px 0 0;font-size:14.5px}@media(max-width:600px){#y66w{padding:6px}#y66w .bx{padding:10px 10px 12px}#y66w table{font-size:13px}#y66w th,#y66w td{padding:5px 3px}#y66w th{font-size:11.5px;white-space:normal}#y66w .k b{font-size:18px}#y66i{height:76px}#y66j{height:56px;font-size:13px}}</style>
<div id=y66w><div class=bx><div class=hd>📊 6/6 逐年報酬 vs 一直持有<button type=button id=y66x aria-label=關閉>✕</button></div><div class=pb id=y66p></div><div class=k id=y66k></div><div id=y66i></div><svg id=y66s height=250></svg><h4>📈 走勢:一開始投入 100 萬</h4><div id=y66j></div><svg id=y66l height=270></svg><table id=y66t><thead></thead><tbody></tbody></table>
<h4>回測數字(每年算一筆)</h4><table id=y66b></table>
<div class=nt><b>6/6</b> = 完整規則(出場後用反1、中華電、現金,跌深分批買回),已扣來回成本 0.47%。<b>一直持有</b> = 加權指數。兩邊都不含股息,一直持有的人領到的股息較多,實際差距會小一點。<br>這裡現金不計利息,所以年化會比「📈 回測績效」那張表低一些。走勢圖是每週一點、對數刻度(同樣的漲幅,高度一樣),最大回落用每日收盤算。反1 在 2015 年以前是模擬價格,中華電是估算值。<br>這是用現在的規則回頭算,規則是看過這些年才調整的,成績會偏樂觀;以上是歷史統計/回測,不是投資建議。</div></div></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},n=20,sel=null,sk=0,sd=1,A='#e07b00',B='#8a94a6';
var f=function(v){return (v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1)},p=function(v){return '<span class='+(v>0?'u':v<0?'d':'')+'>'+f(v)+'%</span>'},df=function(r){return Math.round((r[1]-r[2])*10)/10},yl=function(y){return y==D.now&&D.e.slice(5)<'12/28'?y+' 至今':''+y},rows=function(){return D.r.slice(-n)};
[20,10,5].forEach(function(k){var b=document.createElement('button');b.type='button';b.textContent='近 '+k+' 年';b.onclick=function(){n=k;at=null;if(!rows().some(function(r){return r[0]==sel}))sel=D.now;go()};b.dataset.n=k;$('y66p').appendChild(b)});
function info(){var r=D.r.filter(function(r){return r[0]==sel})[0];if(!r)return;var x=df(r);$('y66i').innerHTML='<b>'+yl(r[0])+'</b>　<b style="color:#c96a00">6/6 '+f(r[1])+'%</b>　持有 '+f(r[2])+'%　'+(Math.abs(x)<.5?'差不多':x>0?'<b class=u>6/6 多賺 '+x.toFixed(1)+'</b>':'<b class=d>6/6 少賺 '+(-x).toFixed(1)+'</b>')+'<br>年內最大回落:6/6 '+f(r[3])+'%、持有 '+f(r[4])+'%'}
function draw(){var v=$('y66s'),V=v.clientWidth;if(!V)return;var R=rows(),L=36,T=10,H=222,hi=0,lo=0;R.forEach(function(r){hi=Math.max(hi,r[1],r[2]);lo=Math.min(lo,r[1],r[2])});hi=Math.ceil(hi/20)*20;lo=Math.floor(lo/20)*20;var Y=function(x){return T+(hi-x)*(H-T)/(hi-lo)},s=(V-L-4)/R.length,w=Math.min(20,s*.4),h='';
for(var g=lo;g<=hi;g+=20)h+='<path d="M'+L+' '+Y(g)+'H'+V+'" stroke="'+(g?'#eceff2':'#8a94a6')+'"/><text x='+(L-5)+' y='+(Y(g)+4)+' text-anchor=end font-size=11 fill="#777">'+g+'%</text>';
R.forEach(function(r,i){var x=L+s*(i+.5);if(r[0]==sel)h+='<rect x='+(x-s/2)+' y='+T+' width='+s+' height='+(H-T)+' fill="#fff3cd"/>';[[r[1],A,-w],[r[2],B,0]].forEach(function(b){var a=Y(Math.max(0,b[0])),z=Y(Math.min(0,b[0]));h+='<rect x='+(x+b[2]+.5)+' y='+a+' width='+(w-1)+' height='+Math.max(1,z-a)+' fill="'+b[1]+'"/>'});if(s>34||i%2==(R.length-1)%2)h+='<text x='+x+' y='+(H+18)+' text-anchor=middle font-size=11.5 font-weight=700 fill="#444">'+(s>34?r[0]:"'"+String(r[0]).slice(2))+'</text>';h+='<rect data-y='+r[0]+' x='+(x-s/2)+' y=0 width='+s+' height=250 fill="transparent" style="cursor:pointer"/>'});
v.innerHTML=h}
var wd=[Date.parse(D.w.s+'T00:00:00Z')];for(var q=0;q<D.w.g.length;q++)wd.push(wd[q]+parseInt(D.w.g[q],36)*864e5);var ds=function(i){return new Date(wd[i]).toISOString().slice(0,10).replace(/-/g,'/')},at=null,G={},w_=function(v){return v.toLocaleString('en',{maximumFractionDigits:v<100?1:0})+' 萬'};
function line(){var v=$('y66l'),V=v.clientWidth;if(!V)return;var y0=rows()[0][0],N=wd.length,s=0,i;while(s+1<N&&+ds(s+1).slice(0,4)<y0)s++;var n=N-1-s,C=D.w.c.slice(s).map(function(q,k,a){return q/a[0]*100}),X_=D.w.x.slice(s).map(function(q,k,a){return q/a[0]*100}),lo=1e9,hi=0;C.concat(X_).forEach(function(q){lo=Math.min(lo,q);hi=Math.max(hi,q)});
var L=4,R=54,a=Math.log(lo*.93),b=Math.log(hi*1.08),X=function(i){return L+i*(V-L-R)/n},Y=function(q){return 8+(b-Math.log(q))*232/(b-a)},h='',ly=1e9;G={s:s,n:n,L:L,R:R,V:V};
for(i=1;i<=n;i++){var y=ds(s+i).slice(0,4);if(+y==sel){var e=i;while(e<n&&ds(s+e+1).slice(0,4)==y)e++;h+='<rect x='+X(i-1)+' y=8 width='+(X(e)-X(i-1))+' height=232 fill="#fff3cd"/>';break}}
[30,40,50,60,80,100,150,200,300,400,500,700,1000,1500,2000,3000,5000,7000,10000,20000,50000].forEach(function(q){if(Math.log(q)<a||Math.log(q)>b)return;var y=Y(q);if(ly-y<22)return;ly=y;h+='<path d="M'+L+' '+y+'H'+(V-R)+'" stroke="'+(q==100?'#9aa5b1':'#eceff2')+'"/><text x='+(V-R+5)+' y='+(y+4)+' font-size=11 fill="#777">'+w_(q)+'</text>'});
var yw=(V-L-R)/rows().length,lx=-99;for(i=1;i<=n;i++)if(ds(s+i).slice(0,4)!=ds(s+i-1).slice(0,4)){var x=X(i-1);h+='<path d="M'+x+' 8V240" stroke="#eef0f3"/>';if(x-lx>(yw>36?34:24)&&x<V-R-14){lx=x;h+='<text x='+(x+2)+' y=257 font-size=11.5 font-weight=700 fill="#444">'+(yw>36?ds(s+i).slice(0,4):"'"+ds(s+i).slice(2,4))+'</text>'}}
[[X_,B,1.7],[C,A,2.3]].forEach(function(q){h+='<polyline fill=none stroke="'+q[1]+'" stroke-width='+q[2]+' stroke-linejoin=round points="'+q[0].map(function(z,i){return X(i).toFixed(1)+','+Y(z).toFixed(1)}).join(' ')+'"/>'});
i=at==null?n:Math.min(at,n);h+='<path d="M'+X(i)+' 8V240" stroke="#555" stroke-dasharray="3 3"/><circle cx='+X(i)+' cy='+Y(X_[i])+' r=4 fill="'+B+'" stroke="#fff"/><circle cx='+X(i)+' cy='+Y(C[i])+' r=4 fill="'+A+'" stroke="#fff"/>';v.innerHTML=h;
$('y66j').innerHTML='<b>'+ds(s+i)+'</b>　從 '+ds(s)+' 起<br><b style="color:#c96a00">6/6 '+w_(C[i])+'</b>　一直持有 <b>'+w_(X_[i])+'</b>　'+(C[i]>=X_[i]?'6/6 多 '+w_(C[i]-X_[i]):'6/6 少 '+w_(X_[i]-C[i]))}
function mv(e){if(!G.V)return;var i=Math.round((e.clientX-$('y66l').getBoundingClientRect().left-G.L)*G.n/(G.V-G.L-G.R));i=Math.max(0,Math.min(G.n,i));if(i!==at){at=i;line()}}
$('y66l').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')mv(e)});$('y66l').addEventListener('click',mv);
function tab(){var R=rows().slice(),K=[function(r){return r[0]},function(r){return r[1]},function(r){return r[2]},df,function(r){return r[3]},function(r){return r[4]}];R.sort(function(a,b){return (K[sk](a)-K[sk](b))*-sd});
$('y66t').tHead.innerHTML='<tr>'+['年','6/6','一直持有','差距','6/6 回落','持有回落'].map(function(t,i){return '<th data-i='+i+'>'+t+(i==sk?(sd>0?' ▼':' ▲'):'')+'</th>'}).join('')+'</tr>';
$('y66t').tBodies[0].innerHTML=R.map(function(r){var x=df(r);return '<tr data-y='+r[0]+(r[0]==sel?' class=on':'')+'><td><b>'+yl(r[0])+'</b></td><td><b>'+p(r[1])+'</b></td><td>'+p(r[2])+'</td><td>'+(x>=.5?'<b class=u>'+f(x)+'</b>':x<=-.5?'<span class=d>'+f(x)+'</span>':f(x))+'</td><td>'+f(r[3])+'%</td><td>'+f(r[4])+'%</td></tr>'}).join('')}
function go(){[].forEach.call($('y66p').children,function(b){b.className=+b.dataset.n==n?'on':''});var P=D.p[n],R=rows(),wn=R.filter(function(r){return df(r)>=.5}).length,ls=R.filter(function(r){return df(r)<=-.5}).length;
$('y66k').innerHTML=[['6/6 完整規則','#c96a00'],['一直持有加權指數','#5d6875']].map(function(k,i){var q=P[i];return '<div><small><i style="display:inline-block;width:10px;height:10px;background:'+[A,B][i]+'"></i> '+k[0]+'</small><b style="color:'+k[1]+'">年化 '+f(q[0])+'%</b><small>100 萬 → '+q[1].toLocaleString()+' 萬・最大回落 '+f(q[2])+'%</small></div>'}).join('')+'<div style="grid-column:1/3;padding:4px 11px"><small>'+R.length+' 年裡,6/6 贏 <b style="display:inline;font-size:14px;color:#c0392b">'+wn+'</b> 年、輸 <b style="display:inline;font-size:14px;color:#1e7d45">'+ls+'</b> 年'+(R.length-wn-ls?'、差不多 '+(R.length-wn-ls)+' 年':'')+'(算到 '+D.e+')</small></div>';
var y=P[2];$('y66b').innerHTML='<tr><th></th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>最差一年</th></tr>'+['6/6','一直持有'].map(function(t,i){var q=P[i];return '<tr><td>'+t+'</td><td>'+R.length+'</td><td>'+f(q[3])+'%</td><td>'+q[4]+'%</td><td>'+(q[5]==null?'沒有虧損年':q[5].toFixed(2))+'</td><td>'+f(q[6])+'%</td><td>'+f(q[7])+'%</td></tr>'}).join('')+'<tr><td colspan=7 style="text-align:left;white-space:normal;border:0"><small>前後兩段年化:'+y[0]+'~'+y[1]+' 6/6 '+f(P[0][8])+'%、持有 '+f(P[1][8])+'%;'+y[2]+'~'+y[3]+' 6/6 '+f(P[0][9])+'%、持有 '+f(P[1][9])+'%</small></td></tr>';
info();draw();line();tab()}
function pick(y){if(!y||+y==sel)return;sel=+y;info();draw();line();[].forEach.call($('y66t').tBodies[0].rows,function(r){r.className=+r.dataset.y==sel?'on':''})}
$('y66s').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')pick(e.target.dataset.y)});$('y66s').addEventListener('click',function(e){pick(e.target.dataset.y)});
$('y66t').addEventListener('click',function(e){var h=e.target.closest('th');if(h){var i=+h.dataset.i;if(i==sk)sd=-sd;else{sk=i;sd=1}tab();return}var r=e.target.closest('tr');if(r)pick(r.dataset.y)});
function shut(){$('y66w').classList.remove('on');document.documentElement.style.overflow=''}
function open_(e){e.preventDefault();e.stopPropagation();sel=sel||D.now;$('y66w').classList.add('on');document.documentElement.style.overflow='hidden';go()}
$('y66o').addEventListener('click',open_);$('y66o').addEventListener('keydown',function(e){if(e.key=='Enter'||e.key==' ')open_(e)});$('y66x').onclick=shut;$('y66w').addEventListener('click',function(e){if(e.target===this)shut()});window.addEventListener('resize',function(){if($('y66w').classList.contains('on')){draw();line()}})})()</script>"""


def put(page, close, f="data/nav20.json"):
    """把按鈕放進買賣規則卡、彈窗放到網頁最後;失敗就只是沒有按鈕"""
    try:
        d = calc(json.load(open(f, encoding="utf-8")), close)
        if page.count(MARK) != 1 or "</body></html>" not in page: raise ValueError(f"標記 {page.count(MARK)} 個")
        print(f"逐年報酬:{d['r'][0][0]}~{d['now']},今年 6/6 {d['r'][-1][1]:+}% 持有 {d['r'][-1][2]:+}%")
        return page.replace(MARK, BTN).replace("</body></html>", HTML.replace("@DATA@", json.dumps(d, separators=(",", ":"))) + "</body></html>", 1)
    except Exception as e:
        print("逐年報酬失敗", e)
        return page.replace(MARK, "")
