"""反1 燈卡片裡的「逐次操作 vs 同期大盤」:直條圖 + 走勢圖 + 表格。
每次更新用加權收盤重算(賣法和 build.inv66_state 相同),新的一輪開始後會自動多一筆「進行中」"""
import json

import numpy as np
import pandas as pd

PAST = [("2007-10-29", None), ("2011-06-01", None), ("2014-10-13", "2014-11-27"), ("2015-06-09", None), ("2018-02-06", None), ("2020-03-09", None), ("2021-06-29", None), ("2024-10-18", None), ("2026-09-22", None)]   # (訊號日 = 背離或跌破年線先到的那天;2014、2015、2018、2020 是跌破年線, 6/6 買回日:都沒跌到才用)
WHY = {"2014-11-27": "站回年線"}                              # 賣出日不是 6/6 買回、而是「站回年線 +2% 且費半在年線上」的
FEE, DECAY = 0.47, 0.05                                      # 來回成本 %;00632R 長抱每年約輸反向指數 5%


def trade(t, d, back=None):
    """訊號隔天收盤買;距一年高 −15% 賣 1/3,−25% 或(−15% 以下且站上 MA10)賣剩下,都沒到就在 back 那天賣(站回年線 +2%,或 6/6 買回)。沒賣完 = 算到今天"""
    hi, m = t.rolling(250, min_periods=1).max(), t.rolling(10).mean(); i = int(t.index.get_loc(pd.Timestamp(d))) + 1
    if i + 1 >= len(t): return None                            # 背離當天 / 買進當天還沒有報酬可算
    v, k, ev, S, X, end = 1.0, 0.0, [], [0.0], [0.0], 0
    for j in range(i + 1, len(t)):
        v *= 1 - (t.iloc[j] / t.iloc[j - 1] - 1) - DECAY / 252; q = t.iloc[j] / hi.iloc[j] - 1; w = 0
        if q <= -.25: w, y = 1, "跌 25%"
        elif not ev and q <= -.15: w, y = 1 / 3, "跌 15%"
        elif ev and q <= -.15 and t.iloc[j] > m.iloc[j]: w, y = 1, "站上 MA10"
        elif back is not None and t.index[j] >= pd.Timestamp(back): w, y = 1, WHY.get(f"{pd.Timestamp(back):%Y-%m-%d}", "6/6 買回")
        if w: k += v * w; v *= 1 - w; ev.append([j - i, ("賣剩下" if ev else "全賣") if w == 1 else "賣 1/3", y])
        S.append(round((k + v - 1) * 100 - FEE, 1)); X.append(round((t.iloc[j] / t.iloc[i] - 1) * 100, 1))
        if w == 1: end = 1; break
    return dict(f=((k + v - 1) * 100 - FEE, (t.iloc[j] / t.iloc[i] - 1) * 100), d=[f"{x:%Y/%m/%d}" for x in t.index[i:i + len(S)]], s=S, x=X, e=ev, z=end)


def _st(r, y):
    r = np.array(r); w, l = r[r > 0], r[r <= 0]; f = lambda v: f"{v:+.1f}%".replace("-", "−") if len(np.atleast_1d(v)) else "—"
    a, b = r[np.array(y) <= 2018], r[np.array(y) >= 2019]
    return [str(len(r)), f(r.mean()), f"{(r > 0).mean():.0%}", f"{w.mean() / -l.mean():.2f}" if len(w) and len(l) else "—", f(np.percentile(r, 10)), f(a.mean()), f(b.mean())]


CSS_JS = r"""<style>.i6t{border-top:0;margin:0 0 8px;font-size:13px}.i6t h5{margin:8px 0 2px;font-size:13.5px;color:#222}.i6t svg{display:block;width:100%}.i6t .lg{font-size:12px;color:#555}.i6t .lg i{display:inline-block;width:10px;height:10px;margin:0 3px 0 8px}
.i6t .cp{display:flex;flex-wrap:wrap;gap:5px;margin:4px 0}.i6t .cp button{border:1.5px solid #0a8f3c;color:#0a6b2e;background:#fff;border-radius:99px;padding:1px 10px;font:700 12.5px/1.6 inherit;font-family:inherit;cursor:pointer}.i6t .cp button.on{background:#0a8f3c;color:#fff}
#i6i{background:#f3faf5;border:1px solid #cfe5d6;border-radius:8px;padding:4px 9px;height:62px;box-sizing:border-box;overflow:auto;line-height:1.6;color:#333}.iv6 .i6t th,.iv6 .i6t td,.iv6 .i6t td:first-child{white-space:nowrap;min-width:0}#i6b th{cursor:pointer}#i6b tr.on td{background:#fff6da}#i6b tbody tr{cursor:pointer}.iv6 .i6t .i6s th,.iv6 .i6t .i6s td{padding:3px 3px;font-size:11.5px;letter-spacing:-.2px}@media(max-width:600px){.iv6 .i6t .i6s th,.iv6 .i6t .i6s td{padding:3px 2px;font-size:10px;letter-spacing:-.3px}}.i6t .u{color:#c0392b}.i6t .g{color:#1e7d45}</style>
<div class=i6t id=i6t><h5>📊 每一次:反1 賺多少、大盤同期漲跌多少</h5><div class=lg><i style='background:#0a8f3c'></i>反1 這筆<i style='background:#8a94a6'></i>同期大盤　點柱子看那一次的走勢</div><svg id=i6v height=210></svg>
<h5>📈 買進後的走勢</h5><div class=cp id=i6c></div><div id=i6i></div><svg id=i6l height=230></svg>
<div style='overflow-x:auto'><table id=i6b><thead></thead><tbody></tbody></table></div>@STAT@</div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},G='#0a8f3c',B='#8a94a6',cur=D.length-1,at=null,sk=0,sd=1,g={};
var f=function(v){return (v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1)+'%'},c=function(v){return '<b class='+(v>0?'u':v<0?'g':'')+'>'+f(v)+'</b>'},L=function(a){return a[a.length-1]},yy=function(t){return t.d[0].slice(0,4)};
var all={d:[],s:[],x:[],e:[],b:[],z:1},a=1,b=1;D.forEach(function(t,k){all.b.push([all.d.length,yy(t)]);t.d.forEach(function(d,i){all.d.push(d);all.s.push(Math.round((a*(1+t.s[i]/100)-1)*1e3)/10);all.x.push(Math.round((b*(1+t.x[i]/100)-1)*1e3)/10)});a*=1+L(t.s)/100;b*=1+L(t.x)/100});
var T=function(){return cur<0?all:D[cur]},nm=function(t){return yy(t)+(t.z?'':' 進行中')};
function bars(){var v=$('i6v'),V=v.clientWidth;if(!V)return;var hi=0,lo=0;D.forEach(function(t){hi=Math.max(hi,L(t.s),L(t.x));lo=Math.min(lo,L(t.s),L(t.x))});hi+=5;lo-=5;var Y=function(x){return 6+(hi-x)*176/(hi-lo)},s=V/D.length,w=Math.min(34,s*.36),h='<path d="M0 '+Y(0)+'H'+V+'" stroke="#9aa5b1"/>',k='';
D.forEach(function(t,i){var x=s*(i+.5);if(i==cur)h='<rect x='+(x-s/2+2)+' y=0 width='+(s-4)+' height=208 rx=6 fill="#fff3cd"/>'+h;[[L(t.s),G,-w],[L(t.x),B,0]].forEach(function(q){var p=Y(Math.max(0,q[0])),z=Y(Math.min(0,q[0]));k+='<rect x='+(x+q[2]+.5)+' y='+p+' width='+(w-1)+' height='+Math.max(1,z-p)+' fill="'+q[1]+'"/><text x='+(x+q[2]+w/2)+' y='+(q[0]>=0?p-3:z+11)+' text-anchor=middle font-size='+(s<62?9.5:11)+' font-weight=700 fill="'+(q[1]==G?'#0a6b2e':'#5d6875')+'">'+(q[0]>0?'+':q[0]<0?'−':'')+Math.abs(q[0]).toFixed(s<62?0:1)+'</text>'});k+='<text x='+x+' y=202 text-anchor=middle font-size=12 font-weight=700 fill="#333">'+yy(t)+'</text><rect data-i='+i+' x='+(x-s/2)+' y=0 width='+s+' height=210 fill="transparent" style="cursor:pointer"/>'});v.innerHTML=h+k}
function info(){var t=T(),n=t.d.length-1,i=at==null?n:at,o='';t.e.forEach(function(e){if(e[0]==i)o='　<b style="color:#a14a00">△ '+e[1]+'('+e[2]+')</b>'});if(i==0&&cur>=0)o='　<b style="color:#0a6b2e">▲ 買進</b>';var df=t.s[i]-t.x[i];
$('i6i').innerHTML='<b>'+t.d[i]+'</b>'+(cur<0?'　'+D.length+' 次接起來':'　第 '+i+' 天')+o+'<br>反1 '+c(t.s[i])+'　同期大盤 '+c(t.x[i])+'　差 <b>'+(df>0?'+':df<0?'−':'')+Math.abs(df).toFixed(1)+'</b>'}
function line(){var v=$('i6l'),V=v.clientWidth;if(!V)return;var t=T(),n=t.d.length-1,hi=2,lo=-2;t.s.concat(t.x).forEach(function(x){hi=Math.max(hi,x);lo=Math.min(lo,x)});var st=[2,5,10,20,50,100].filter(function(z){return (hi-lo)/z<=7})[0]||200;hi=Math.ceil(hi/st)*st;lo=Math.floor(lo/st)*st;var l=40,r=8,X=function(i){return l+i*(V-l-r)/Math.max(1,n)},Y=function(x){return 14+(hi-x)*184/(hi-lo)},h='';g={l:l,r:r,V:V,n:n};
for(var y=lo;y<=hi;y+=st)h+='<path d="M'+l+' '+Y(y)+'H'+(V-r)+'" stroke="'+(y?'#eceff2':'#9aa5b1')+'"/><text x='+(l-5)+' y='+(Y(y)+4)+' text-anchor=end font-size=11 fill="#777">'+y+'%</text>';
var lx=-99;if(cur<0)t.b.forEach(function(q){var ok=X(q[0])-lx>26&&X(q[0])<V-r-20;if(ok)lx=X(q[0]);h+='<path d="M'+X(q[0])+' 14V200" stroke="#c9d1da" stroke-dasharray="3 3"/>'+(!ok?'':'<text x='+(X(q[0])+2)+' y=216 font-size=11 font-weight=700 fill="#444">'+(V<420?"'"+q[1].slice(2):q[1])+'</text>')});else [0,Math.round(n/2),n].forEach(function(i,k){if(k==1&&n<4)return;h+='<text x='+X(i)+' y=216 text-anchor='+['start','middle','end'][k]+' font-size=11 fill="#666">'+t.d[i].slice(2)+'</text>'});
[[t.x,B,1.8],[t.s,G,2.4]].forEach(function(q){h+='<polyline fill=none stroke="'+q[1]+'" stroke-width='+q[2]+' stroke-linejoin=round points="'+q[0].map(function(x,i){return X(i).toFixed(1)+','+Y(x).toFixed(1)}).join(' ')+'"/>'});
if(cur>=0)h+='<path d="M'+(X(0)-1)+' '+(Y(0)+15)+'h12l-6 -10z" fill="#0a8f3c" stroke="#fff"/>';t.e.forEach(function(e){var x=X(e[0]),y=Y(t.s[e[0]]);h+='<path d="M'+(x-6)+' '+(y-15)+'h12l-6 10z" fill="#e67e22" stroke="#fff"/><text x='+Math.min(x,V-r-2)+' y='+(y-18<10?y+18:y-18)+' text-anchor='+(x>V-60?'end':'middle')+' font-size=11 font-weight=700 fill="#a14a00">'+e[1]+'</text>'});
var i=at==null?n:at;h+='<path d="M'+X(i)+' 14V200" stroke="#555" stroke-dasharray="3 3"/><circle cx='+X(i)+' cy='+Y(t.s[i])+' r=4 fill="'+G+'" stroke="#fff"/><circle cx='+X(i)+' cy='+Y(t.x[i])+' r=4 fill="'+B+'" stroke="#fff"/>';v.innerHTML=h;info()}
function tab(){var K=[function(t){return t.d[0]},function(t){return L(t.d)},function(t){return t.d.length-1},function(t){return L(t.s)},function(t){return L(t.x)},function(t){return L(t.s)-L(t.x)}],O=D.map(function(t,i){return i}).sort(function(p,q){var u=K[sk](D[p]),w=K[sk](D[q]);return (u<w?1:u>w?-1:0)*sd});
$('i6b').tHead.innerHTML='<tr>'+['買進','賣完','天數','反1','大盤','差'].map(function(n,i){return '<th data-k='+i+'>'+n+(i==sk?(sd>0?' ▼':' ▲'):'')}).join('')+'</tr>';$('i6b').tBodies[0].innerHTML=O.map(function(i){var t=D[i],d=L(t.s)-L(t.x);return '<tr data-i='+i+(i==cur?' class=on':'')+'><td>'+t.d[0].slice(2)+'<td>'+(t.z?L(t.d).slice(2):'還抱著')+'<td>'+(t.d.length-1)+'<td>'+c(L(t.s))+'<td>'+c(L(t.x))+'<td>'+(d>0?'+':d<0?'−':'')+Math.abs(d).toFixed(1)}).join('')}
function go(){[].forEach.call($('i6c').children,function(q){q.className=+q.dataset.i==cur?'on':''});bars();line();tab()}
function pick(i){cur=+i;at=null;go()}
D.forEach(function(t,i){var q=document.createElement('button');q.type='button';q.dataset.i=i;q.textContent=nm(t);$('i6c').appendChild(q)});var q0=document.createElement('button');q0.type='button';q0.dataset.i=-1;q0.textContent=D.length+' 次接起來';$('i6c').appendChild(q0);
$('i6c').onclick=function(e){if(e.target.dataset.i!=null)pick(e.target.dataset.i)};$('i6v').onclick=function(e){if(e.target.dataset.i!=null)pick(e.target.dataset.i)};
$('i6b').onclick=function(e){var h=e.target.closest('th');if(h){var k=+h.dataset.k;if(k==sk)sd=-sd;else{sk=k;sd=1}tab();return}var r=e.target.closest('tr');if(r)pick(r.dataset.i)};
function mv(e){if(!g.V)return;var i=Math.round((e.clientX-$('i6l').getBoundingClientRect().left-g.l)*g.n/(g.V-g.l-g.r));i=Math.max(0,Math.min(g.n,i));if(i!=at){at=i;line()}}
$('i6l').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')mv(e)});$('i6l').addEventListener('click',mv);
var dt=$('i6t').closest('details');if(dt)dt.addEventListener('toggle',function(){if(dt.open)go()});window.addEventListener('resize',function(){if($('i6t').offsetWidth){bars();line()}});go()})()</script>"""


def html(px, q):
    """px = 加權收盤(到今天);q = build.inv66_state 的結果。失敗回傳空字串"""
    try:
        t = px.dropna().astype(float); L = list(PAST)
        if q.get("d") is not None and f"{q['d']:%Y-%m-%d}" not in [d for d, _ in PAST]:
            o = [d for d, _, y in q["ev"] if y in ("6/6 買回", "站回年線")]; WHY.update({f"{d:%Y-%m-%d}": "站回年線" for d, _, y in q["ev"] if y == "站回年線"}); L.append((f"{q['d']:%Y-%m-%d}", o[0] if o else None))
        D = [x for x in (trade(t, d, b) for d, b in L) if x and len(x["s"]) > 1]
        F = [x for x in D if x["z"]]; y = [int(x["d"][0][:4]) for x in F]
        H = ("", "筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起")
        st = ("<div style='overflow-x:auto;margin-top:6px'><table class=i6s><tr>" + "".join(f"<th>{h}" for h in H) + "</tr>" + "".join(f"<tr><td>{n}" + "".join(f"<td>{v}" for v in _st([x["f"][k] for x in F], y)) + "</tr>" for n, k in (("<b>反1</b>", 0), ("同期大盤", 1))) + "</table></div>"
              "<div style='font-size:12px;color:#666;line-height:1.6;margin-top:4px'>期間 = 反1 買進那天收盤 → 全部賣完那天收盤。先賣掉的 1/3 之後當現金,不再漲跌。「接起來」= 每次都全部投入,中間沒買反1 的日子跳過。</div>")
        print("反1 逐次:" + "、".join(f"{x['d'][0]} {x['s'][-1]:+}/{x['x'][-1]:+}" for x in D))
        return CSS_JS.replace("@STAT@", st).replace("@DATA@", json.dumps([{k: v for k, v in x.items() if k != "f"} for x in D], ensure_ascii=False, separators=(",", ":")))
    except Exception as e:
        print("反1 逐次圖失敗", e)
        return ""
