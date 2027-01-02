"""融資跌幅 vs 大盤跌幅:大盤從近一年最高收盤下跌時,上市融資餘額跌了多少。
融資跌幅 ÷ 大盤跌幅 = 融資(散戶槓桿)出清的程度;2001 年以來 11 次真正落底時平均 1.19 倍(±1σ 0.88~1.50);沒落底的 2 次(2007/08、2024/08)都在 0.45 倍以下。
資料:證交所 MI_MARGN 信用交易統計「融資金額(仟元)今日餘額」,每天補進 data/margin_bal.csv(億元)。"""
import html as _h
import json
import os
import time
import urllib.request
from datetime import timedelta

import numpy as np
import pandas as pd

PATH = os.path.join("data", "margin_bal.csv")
HIST_PATH = os.path.join("data", "margin_hist.csv")   # 2001-01 ~ 2026-05 歷史融資餘額(億;大跌期間每 2 天、其他時間每週或每月)
PRE_PATH = os.path.join("data", "taiex_1997.csv")
# 歷次大跌 15% 以上(2001 起,證交所融資資料從 2001 年開始;大盤高點日 → 大盤低點日,融資以大盤高點當天為基準;單位 億元)
# 「沒落底」= 一年內又跌破這個低點
HIST = [
        ('2001/02/15', '2001/10/03', 6104.0, 3446.0, 2416.68, 1111.31, '落底'),
        ('2002/04/22', '2002/10/11', 6462.0, 3850.0, 2751.94, 1800.44, '落底'),
        ('2004/03/04', '2004/08/04', 7034.1, 5316.87, 3372.7, 2587.57, '落底'),
        ('2006/05/08', '2006/07/17', 7474.05, 6257.8, 2653.67, 2418.17, '落底'),
        ('2007/07/24', '2007/08/17', 9744.06, 8090.29, 3634.57, 3725.51, '沒落底'),
        ('2007/10/29', '2008/11/20', 9809.88, 4089.93, 4132.91, 1180.53, '落底'),
        ('2011/01/28', '2011/12/19', 9145.35, 6633.33, 3161.0, 1982.88, '落底'),
        ('2015/04/27', '2015/08/24', 9973.12, 7410.34, 2152.56, 1325.25, '落底'),
        ('2018/01/23', '2019/01/04', 11253.11, 9382.51, 1750.18, 1261.55, '落底'),
        ('2020/01/14', '2020/03/19', 12179.81, 8681.34, 1419.42, 928.64, '落底'),
        ('2022/01/04', '2022/10/25', 18526.35, 12666.12, 2835.77, 1678.84, '落底'),
        ('2024/07/11', '2024/08/05', 24390.03, 19830.88, 3345.42, 3075.69, '沒落底'),
        ('2025/01/07', '2025/04/09', 23651.27, 17391.76, 3291.73, 2237.85, '落底'),
]
_R = [((ml / mh - 1) / (lo / hi - 1)) for _, _, hi, lo, mh, ml, o in HIST if o == "落底"]
AVG = sum(_R) / len(_R)
SD = (sum((x - AVG) ** 2 for x in _R) / (len(_R) - 1)) ** .5


LAST = None   # 最近一次 update() 的融資餘額(給 ② 提早判斷用)


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def update(today, max_back=15):
    """補齊最近 max_back 天的上市融資餘額(億),回傳 Series"""
    try:
        df = pd.read_csv(PATH, parse_dates=["date"]).set_index("date")
    except Exception:
        df = pd.DataFrame(columns=["bal"])
    have = set(df.index)
    for k in range(max_back, -1, -1):
        d = pd.Timestamp(today.date()) - timedelta(days=k)
        if d.weekday() >= 5 or d in have:
            continue
        try:
            a = _get(f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={d:%Y%m%d}&selectType=MS&response=json")
            if a.get("stat") == "OK":
                df.loc[d] = round(float(str(a["tables"][0]["data"][2][5]).replace(",", "")) / 1e5, 2)
        except Exception as e:
            print("融資餘額抓取失敗", d.date(), e)
        time.sleep(2)
    df = df.sort_index()
    try:
        os.makedirs("data", exist_ok=True)
        df.to_csv(PATH, index_label="date", float_format="%.2f")
    except Exception as e:
        print("融資餘額寫檔失敗", e)
    global LAST
    LAST = df["bal"].astype(float) if len(df) else None
    return LAST


def _hv(x0, x1, w, labels):
    return ' data-hv="' + _h.escape(json.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": "", "up": 1}, ensure_ascii=False)) + '"'


def _zoom(close, bal):
    """歷年放大走勢圖資料:2001 起每週(最近半年每天)的 大盤、跌幅、融資、融資跌幅"""
    try:
        hb = pd.read_csv(HIST_PATH, parse_dates=["date"]).set_index("date")["bal"].astype(float)
        mg = pd.concat([hb[hb.index < bal.index[0]], bal]).sort_index()
    except Exception:
        mg = bal
    try:
        pre = pd.read_csv(PRE_PATH, parse_dates=["Date"]).set_index("Date")["Close"].astype(float)
        close = pd.concat([pre[pre.index < close.index[0]], close])
    except Exception:
        pass
    close = close[~close.index.duplicated(keep="last")].sort_index()
    close = close[close.index >= "2000-01-01"]
    cv = close.to_numpy(); n = len(cv)
    hid = np.array([max(0, i - 249) + int(np.argmax(cv[max(0, i - 249):i + 1])) for i in range(n)])
    md = mg.reindex(mg.index.union(close.index)).interpolate(method="time", limit_area="inside").reindex(close.index)
    near = pd.Series(mg.index, index=mg.index).reindex(close.index, method="nearest")
    md[(near - close.index.to_series()).abs().dt.days > 25] = np.nan       # 附近 25 天內沒有實際資料就不畫
    mv = md.to_numpy(); ref = mv[hid]
    df = pd.DataFrame({"c": cv, "i": cv / cv[hid] - 1, "g": mv, "m": mv / ref - 1}, index=close.index)
    df = df[df.index >= mg.index[0]]
    t0 = pd.Timestamp("2000-01-01")
    sg = [(df.index[k] - t0).days for k in _stop_first(df["i"].to_numpy(), df["m"].to_numpy())]
    cut = df.index[-1] - pd.Timedelta(days=183)
    w = df[df.index < cut].groupby(df.index[df.index < cut].to_period("W-FRI")).tail(1)
    df = pd.concat([w, df[df.index >= cut]])
    t0 = pd.Timestamp("2000-01-01")
    nz = lambda v, k: None if v != v else round(float(v) * k)
    z = {"d": [(d - t0).days for d in df.index], "c": [round(float(v)) for v in df.c], "i": [nz(v, 1000) for v in df.i],
         "g": [nz(v, 1) for v in df.g], "m": [nz(v, 1000) for v in df.m],
         "e": [[(pd.Timestamp(a.replace("/", "-")) - t0).days, (pd.Timestamp(b_.replace("/", "-")) - t0).days, oc,
                round((ml / mh - 1) / (lo / hi - 1), 2)] for a, b_, hi, lo, mh, ml, oc in HIST],
         "avg": round(AVG, 3), "sd": round(SD, 3), "sg": sg}
    return json.dumps(z, separators=(",", ":"))


ZOOM_JS = r"""<script>(function(){var Z=window.MGZ;if(!Z||window.MGZinit)return;window.MGZinit=1;
var N=Z.d.length,T0=Date.UTC(2000,0,1),a=0,b=N-1,NS='http://www.w3.org/2000/svg';
function dt(k){return new Date(T0+Z.d[k]*864e5)}
function fd(k){var d=dt(k);return d.getUTCFullYear()+'/'+('0'+(d.getUTCMonth()+1)).slice(-2)+'/'+('0'+d.getUTCDate()).slice(-2)}
function rt(k){var i=Z.i[k],m=Z.m[k];return(i!=null&&m!=null&&i<=-100)?m/i:null}
function pct(v){return(v>0?'+':'')+(v/10).toFixed(1)+'%'}
function el(t,at,tx){var e=document.createElementNS(NS,t);for(var k in at)e.setAttribute(k,at[k]);if(tx!=null)e.textContent=tx;return e}
var L=56,R=70,W=1000,PW=W-L-R,P=[[10,130],[150,300],[320,440]],VH=470,OW=1000;
function bs(v){var lo=0,hi=N-1;while(lo<hi){var md=(lo+hi)>>1;if(Z.d[md]<v)lo=md+1;else hi=md}return lo}
function build(){var m=document.createElement('div');m.id='mgzm';
m.innerHTML="<div class=mgzb><div style='display:flex;justify-content:space-between;align-items:center;gap:8px'><b style='font-size:15px'>📉 融資跌幅 vs 大盤跌幅・歷年走勢</b><button class=mgzx title='關閉'>✕</button></div>"
+"<div style='font-size:12px;margin:3px 0'><span style='color:#1565c0;font-weight:700'>━ 大盤跌幅</span>　<span style='color:#e67e22;font-weight:700'>━ 融資跌幅</span>　<span style='color:#7b3fb0;font-weight:700'>━ 融資跌幅÷大盤跌幅</span>(大盤跌 10% 以上才算)　<span style='color:#d9534f;font-weight:700'>▲ 止跌燈</span>(大盤跌≥20% 且融資多跌≥3% 的第一天)　<span style='color:#2e9e5b'>■ 落底</span> <span style='color:#d9534f'>■ 沒落底</span>(歷次跌 15% 以上:高點→低點)</div>"
+"<div style='position:relative'><svg id=mgzs width='100%' style='display:block;touch-action:pan-y' font-size='11'></svg><div id=mgzi></div></div>"
+"<div class=mgzn><svg id=mgzo width='100%' height='44' style='display:block'></svg><input type=range id=mgza min=0 max="+(N-1)+"><input type=range id=mgzc min=0 max="+(N-1)+"></div>"
+"<div style='display:flex;flex-wrap:wrap;gap:5px;align-items:center;margin-top:5px;font-size:12px'>區間 <b id=mgzt></b><span style='flex:1'></span>"+[[1,'1 年'],[3,'3 年'],[5,'5 年'],[10,'10 年'],[0,'全部']].map(function(x){return "<button class=mgzp data-y="+x[0]+">"+x[1]+"</button>"}).join('')+"</div>"
+"<div style='font-size:11px;color:var(--mut);margin-top:4px'>拖曳下方橫軸兩端的藍色把手可調整區間,拖中間可整段移動;滑鼠移到圖上(手機用手指點)看當天數值。比值 ≥ 1.0 且大盤跌超過 25%:② −30% 那批可提早買。資料:證交所(融資 2001 起)</div></div>";
document.body.appendChild(m);
m.addEventListener('click',function(e){if(e.target===m||e.target.classList.contains('mgzx'))m.style.display='none'});
document.addEventListener('keydown',function(e){if(e.key==='Escape')m.style.display='none'});
var A=m.querySelector('#mgza'),C=m.querySelector('#mgzc');
function fromIn(){var x=+A.value,y=+C.value;a=Math.min(x,y);b=Math.max(x,y);if(b-a<8){b=Math.min(N-1,a+8);a=b-8}draw()}
A.oninput=C.oninput=fromIn;
m.querySelectorAll('.mgzp').forEach(function(bt){bt.onclick=function(){var y=+bt.dataset.y;b=N-1;a=y?bs(Z.d[N-1]-365*y):0;draw()}});
var O=m.querySelector('#mgzo'),drag=null;
O.addEventListener('pointerdown',function(e){var r=O.getBoundingClientRect(),k=Math.round((e.clientX-r.left)/r.width*(N-1));if(k>a&&k<b){drag={x:e.clientX,a:a,b:b,w:r.width};O.setPointerCapture(e.pointerId)}});
O.addEventListener('pointermove',function(e){if(!drag)return;var dk=Math.round((e.clientX-drag.x)/drag.w*(N-1)),s=drag.b-drag.a;a=Math.max(0,Math.min(N-1-s,drag.a+dk));b=a+s;draw()});
O.addEventListener('pointerup',function(){drag=null});
var S=m.querySelector('#mgzs');
function hov(e){var r=S.getBoundingClientRect(),sx=(e.clientX-r.left)/r.width*W;if(sx<L||sx>L+PW){return}var dv=Z.d[a]+(sx-L)/PW*(Z.d[b]-Z.d[a]),k=bs(dv);if(k>a&&dv-Z.d[k-1]<Z.d[k]-dv)k--;show(k)}
S.addEventListener('pointermove',hov);S.addEventListener('pointerdown',hov);
S.addEventListener('pointerleave',function(){show(null)});
return m}
var cur=null;
function show(k){var S=document.getElementById('mgzs'),I=document.getElementById('mgzi'),h=document.getElementById('mgzh');if(h)h.remove();if(k==null){I.style.display='none';return}
var x=xs(k);S.appendChild(el('line',{id:'mgzh',x1:x,x2:x,y1:P[0][0],y2:P[2][1],stroke:'#888','stroke-dasharray':'3 3'}));
var r=rt(k);I.innerHTML='<b>'+fd(k)+'</b><br>大盤 '+Z.c[k].toLocaleString()+(Z.i[k]!=null?'('+pct(Z.i[k])+')':'')+(Z.g[k]!=null?'<br>融資 '+Z.g[k].toLocaleString()+' 億'+(Z.m[k]!=null?'('+pct(Z.m[k])+')':''):'')+(r!=null?'<br>比值 <b style="color:#7b3fb0">'+r.toFixed(2)+'</b> 倍':'');
I.style.display='block';var rr=S.getBoundingClientRect(),px=x/W*rr.width;I.style.left=(px>rr.width/2?Math.max(0,px-I.offsetWidth-8):px+8)+'px'}
function xs(k){return L+PW*(Z.d[k]-Z.d[a])/Math.max(1,Z.d[b]-Z.d[a])}
function draw(){var S=document.getElementById('mgzs'),O=document.getElementById('mgzo');S.innerHTML='';O.innerHTML='';
var cw=S.parentElement.clientWidth||1000,sm=cw<700;W=Math.max(cw,340);L=sm?44:56;R=sm?54:70;PW=W-L-R;P=sm?[[8,108],[122,252],[266,376]]:[[10,130],[150,300],[320,440]];VH=P[2][1]+30;S.setAttribute('viewBox','0 0 '+W+' '+VH);S.setAttribute('font-size',sm?10:11);OW=O.parentElement.clientWidth||1000;O.setAttribute('viewBox','0 0 '+OW+' 44');
document.getElementById('mgza').value=a;document.getElementById('mgzc').value=b;document.getElementById('mgzt').textContent=fd(a)+' ~ '+fd(b);
var g=getComputedStyle(document.documentElement),mut=g.getPropertyValue('--mut')||'#888',ln=g.getPropertyValue('--line')||'#ddd';
// 歷次大跌區間
Z.e.forEach(function(e){if(e[1]<Z.d[a]||e[0]>Z.d[b])return;var x0=Math.max(L,xs(bs(e[0]))),x1=Math.min(L+PW,xs(Math.min(bs(e[1]),N-1)));var c=e[2]=='落底'?'#2e9e5b':'#d9534f';
S.appendChild(el('rect',{x:x0,y:P[0][0],width:Math.max(1,x1-x0),height:P[2][1]-P[0][0],fill:c,opacity:.08}));
S.appendChild(el('text',{x:x1-2,y:P[2][1]-3,'text-anchor':'end',fill:c,'font-size':10},e[3].toFixed(2)))});
// 1 大盤(對數)
var cmin=1e9,cmax=0;for(var k=a;k<=b;k++){cmin=Math.min(cmin,Z.c[k]);cmax=Math.max(cmax,Z.c[k])}var l0=Math.log(cmin*0.97),l1=Math.log(cmax*1.03);
function yc(v){return P[0][1]-(Math.log(v)-l0)/(l1-l0)*(P[0][1]-P[0][0])}
[0,.5,1].forEach(function(f){var v=Math.exp(l0+(l1-l0)*(0.08+0.84*f));S.appendChild(el('line',{x1:L,x2:L+PW,y1:yc(v),y2:yc(v),stroke:ln,'stroke-width':.5}));S.appendChild(el('text',{x:L-3,y:yc(v)+4,'text-anchor':'end',fill:mut},Math.round(v).toLocaleString()))});
S.appendChild(el('text',{x:L+2,y:P[0][0]+10,fill:mut},'加權指數(對數)'));
line(function(k){return Z.c[k]},yc,'#444',1.2);
// 2 跌幅
var lo=0,hi=0;for(k=a;k<=b;k++){if(Z.i[k]!=null)lo=Math.min(lo,Z.i[k]);if(Z.m[k]!=null){lo=Math.min(lo,Z.m[k]);hi=Math.max(hi,Z.m[k])}}lo=Math.floor(lo/100-0.5)*100;hi=Math.ceil(hi/100)*100+20;
function yd(v){return P[1][0]+(hi-v)/(hi-lo)*(P[1][1]-P[1][0])}
var st=(hi-lo)>600?200:100;for(var v=0;v>=lo;v-=st){S.appendChild(el('line',{x1:L,x2:L+PW,y1:yd(v),y2:yd(v),stroke:ln,'stroke-width':v==0?1:.5}));S.appendChild(el('text',{x:L-3,y:yd(v)+4,'text-anchor':'end',fill:mut},v/10+'%'))}
for(v=st;v<=hi;v+=st){S.appendChild(el('line',{x1:L,x2:L+PW,y1:yd(v),y2:yd(v),stroke:ln,'stroke-width':.5}));S.appendChild(el('text',{x:L-3,y:yd(v)+4,'text-anchor':'end',fill:mut},'+'+v/10+'%'))}
S.appendChild(el('text',{x:L+2,y:P[1][0]+10,fill:mut},sm?'跌幅(距一年最高收盤)':'距一年最高收盤的跌幅(融資以大盤高點當天為基準)'));
if(lo<-250){S.appendChild(el('line',{x1:L,x2:L+PW,y1:yd(-250),y2:yd(-250),stroke:'#d9534f','stroke-dasharray':'6 4'}));S.appendChild(el('text',{x:L+PW-2,y:yd(-250)-3,'text-anchor':'end',fill:'#d9534f'},'−25%'))}
line(function(k){return Z.i[k]},yd,'#1565c0',1.3);
(Z.sg||[]).forEach(function(dv){if(dv<Z.d[a]||dv>Z.d[b])return;var k=bs(dv);if(Z.i[k]==null)return;var xx=L+PW*(dv-Z.d[a])/Math.max(1,Z.d[b]-Z.d[a]),yy=yd(Z.i[k]);S.appendChild(el('path',{d:'M'+xx.toFixed(1)+','+(yy+4).toFixed(1)+' l-5,9 h10z',fill:'#d9534f'}));S.appendChild(el('text',{x:xx,y:yy+24,'text-anchor':'middle',fill:'#d9534f','font-size':10,'font-weight':700},'止跌燈'))});line(function(k){return Z.m[k]},yd,'#e67e22',1.5);
// 3 比值
var r0=-0.5,r1=2.5;function yr(v){return P[2][0]+(r1-Math.max(r0,Math.min(r1,v)))/(r1-r0)*(P[2][1]-P[2][0])}
S.appendChild(el('rect',{x:L,y:yr(Z.avg+Z.sd),width:PW,height:yr(Z.avg-Z.sd)-yr(Z.avg+Z.sd),fill:'#f0a040',opacity:.18}));
[-0.5,0,0.5,1,1.5,2,2.5].forEach(function(v){S.appendChild(el('line',{x1:L,x2:L+PW,y1:yr(v),y2:yr(v),stroke:ln,'stroke-width':v==0?1:.4}));S.appendChild(el('text',{x:L-3,y:yr(v)+4,'text-anchor':'end',fill:mut},v.toFixed(1)))});
S.appendChild(el('line',{x1:L,x2:L+PW,y1:yr(Z.avg),y2:yr(Z.avg),stroke:'#d9534f','stroke-dasharray':'5 3'}));S.appendChild(el('text',{x:L+PW+3,y:yr(Z.avg)+4,fill:'#d9534f'},'平均 '+Z.avg.toFixed(2)));
S.appendChild(el('line',{x1:L,x2:L+PW,y1:yr(1),y2:yr(1),stroke:'#2e9e5b','stroke-dasharray':'2 3'}));S.appendChild(el('text',{x:L+PW+3,y:yr(1)+12,fill:'#2e9e5b'},'提早 1.0'));
S.appendChild(el('text',{x:L+2,y:P[2][0]+10,fill:mut},sm?'比值(灰底=大盤跌不到10%不計算)':'融資跌幅 ÷ 大盤跌幅(倍,橘色帶 = 過去落底 ±1σ;灰底 = 大盤跌不到 10%,不計算)'));
(function(){var k=a;while(k<=b){if(Z.i[k]==null||Z.i[k]>-100){var k2=k;while(k2+1<=b&&(Z.i[k2+1]==null||Z.i[k2+1]>-100))k2++;var xa=xs(k),xb=xs(k2);S.insertBefore(el('rect',{x:xa,y:P[2][0],width:Math.max(xb-xa,1),height:P[2][1]-P[2][0],fill:mut,opacity:.08}),S.firstChild);k=k2+1}else k++}})();
line(rt,yr,'#7b3fb0',1.5);
// 右側最新值
var li=Z.i[b],lm=Z.m[b],rb=rt(b);if(li!=null)S.appendChild(el('text',{x:L+PW+3,y:yd(li)+4,fill:'#1565c0','font-weight':700},pct(li)));if(lm!=null)S.appendChild(el('text',{x:L+PW+3,y:yd(lm)+(Math.abs(yd(lm)-yd(li))<12?(lm<li?10:-6):4),fill:'#e67e22','font-weight':700},pct(lm)));
S.appendChild(el('text',{x:L+PW+3,y:yc(Z.c[b])+4,fill:'#444','font-weight':700},Z.c[b].toLocaleString()));if(rb!=null)S.appendChild(el('text',{x:L+PW+3,y:yr(rb)-4,fill:'#7b3fb0','font-weight':700},rb.toFixed(2)));
// x 軸
var span=(Z.d[b]-Z.d[a])/365,y0=dt(a).getUTCFullYear(),y1=dt(b).getUTCFullYear(),ys=span>(sm?7:14)?4:span>(sm?3.5:7)?2:1;
for(var yy=y0;yy<=y1+1;yy++){var mos=span<(sm?1.3:2.5)?[0,3,6,9]:[0];mos.forEach(function(mo){if(yy%ys&&mo==0&&ys>1)return;var dv=(Date.UTC(yy,mo,1)-T0)/864e5;if(dv<Z.d[a]||dv>Z.d[b])return;var x=L+PW*(dv-Z.d[a])/(Z.d[b]-Z.d[a]);
S.appendChild(el('line',{x1:x,x2:x,y1:P[0][0],y2:P[2][1],stroke:ln,'stroke-width':mo?.3:.6}));S.appendChild(el('text',{x:x,y:P[2][1]+16,'text-anchor':'middle',fill:mut},mo?(mo+1)+'月':String(yy)))})}
// 下方總覽
var gl=Math.log(Math.min.apply(null,Z.c)),gh=Math.log(Math.max.apply(null,Z.c)),pts=[];for(k=0;k<N;k+=2)pts.push((k/(N-1)*OW).toFixed(1)+','+(40-(Math.log(Z.c[k])-gl)/(gh-gl)*34).toFixed(1));
O.appendChild(el('rect',{x:0,y:0,width:OW,height:44,fill:'var(--card)'}));
O.appendChild(el('polyline',{points:pts.join(' '),fill:'none',stroke:'#888','stroke-width':1}));
O.appendChild(el('rect',{x:a/(N-1)*OW,y:0,width:Math.max(2,(b-a)/(N-1)*OW),height:44,fill:'#1a5fb4',opacity:.18,style:'cursor:grab'}));
[2005,2010,2015,2020,2025].forEach(function(yy){var k=bs((Date.UTC(yy,0,1)-T0)/864e5);O.appendChild(el('text',{x:k/(N-1)*OW+3,y:10,fill:mut,'font-size':9},String(yy)))});
show(null)}
function line(f,y,c,w){var S=document.getElementById('mgzs'),seg=[];function fl(){if(seg.length>1)S.appendChild(el('polyline',{points:seg.join(' '),fill:'none',stroke:c,'stroke-width':w}));seg=[]}
for(var k=a;k<=b;k++){var v=f(k);if(v==null){fl();continue}seg.push(xs(k).toFixed(1)+','+y(v).toFixed(1))}fl()}
window.addEventListener('resize',function(){var m=document.getElementById('mgzm');if(m&&m.style.display=='flex')setTimeout(draw,60)});
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('.mgzbtn');if(!t)return;var m=document.getElementById('mgzm')||build();m.style.display='flex';b=N-1;a=bs(Z.d[N-1]-365*5);draw()});
})();</script>"""

ZOOM_CSS = ("<style>#mgzm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:none;align-items:center;justify-content:center}"
            "#mgzm .mgzb{background:var(--bg);color:var(--fg);width:min(1100px,97vw);max-height:96vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35)}"
            "#mgzm button{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 9px;font-weight:700;cursor:pointer}"
            "#mgzi{position:absolute;top:4px;display:none;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:4px 7px;font-size:12px;line-height:1.45;pointer-events:none;box-shadow:0 2px 8px rgba(0,0,0,.15);white-space:nowrap}"
            ".mgzn{position:relative;height:44px;margin-top:6px;border:1px solid var(--line);border-radius:4px}"
            ".mgzn input{position:absolute;left:0;top:0;width:100%;height:44px;margin:0;-webkit-appearance:none;appearance:none;background:transparent;pointer-events:none}"
            ".mgzn input::-webkit-slider-thumb{-webkit-appearance:none;pointer-events:auto;width:14px;height:44px;background:#1a5fb4;opacity:.75;border-radius:3px;cursor:ew-resize}"
            ".mgzn input::-moz-range-thumb{pointer-events:auto;width:14px;height:44px;background:#1a5fb4;opacity:.75;border-radius:3px;border:0;cursor:ew-resize}"
            ".mgzn input::-moz-range-track{background:transparent}"
            ".mgzbtn{display:inline-block;vertical-align:top;margin-top:2px;padding:3px 10px;border:1.5px solid #1a5fb4;border-radius:6px;color:#1a5fb4;background:var(--bg);font-size:12px;font-weight:700;cursor:pointer}</style>")


STOP = None        # 最近一次 html() 算出的止跌燈狀態(build.py ② 表格用)
STOP_DD, STOP_GAP = 0.20, 0.03      # 止跌燈:大盤跌 ≥20% 且 融資跌幅比大盤多 ≥3%(回測 2001 起 9 次,120 日平均 +17.6%)


def _stop_first(iv, mv):
    """每一段下跌(大盤回到 −5% 以內就重來)第一次符合止跌燈的位置"""
    out, armed = [], True
    for k in range(len(iv)):
        if iv[k] != iv[k] or mv[k] != mv[k]:
            continue
        if iv[k] > -0.05:
            armed = True
        if armed and iv[k] <= -STOP_DD and iv[k] - mv[k] >= STOP_GAP:
            out.append(k); armed = False
    return out


def _mgi(k, z):
    """三圖聯動的資訊列(固定在圖下方,不遮圖);JS 版在 MGC_JS"""
    i, m = z["i"][k], z["m"][k]
    r = f"{m / i:.2f}" if i <= -100 else "—"
    return (f"<b>{z['d'][k]}</b> 大盤 {z['c'][k]:,}(<span style='color:#1565c0'>{i / 10:+.1f}%</span>)"
            f" 融資 {z['g'][k]:,} 億(<span style='color:#e67e22'>{m / 10:+.1f}%</span>) 比值 <b style='color:#7b3fb0'>{r}</b>")


MGC_JS = r"""<style>.mglamp{font-size:12.5px;line-height:1.45;margin:3px 0 5px;padding:4px 7px;border:1.5px solid var(--line);border-radius:6px;background:var(--bg)}.mglamp small{font-size:11px}.mgi{font-size:11.5px;line-height:1.4;min-height:32px;box-sizing:border-box;margin:3px 0 1px;padding:2px 6px;border-radius:5px;background:var(--bg);border:1px solid var(--line)}</style>
<script>(function(){if(window.MGCinit)return;window.MGCinit=1;
function fmt(z,k){var i=z.i[k],m=z.m[k],r=i<=-100?(m/i).toFixed(2):'—';function p(v){return(v>0?'+':'')+(v/10).toFixed(1)+'%'}
return '<b>'+z.d[k]+'</b> 大盤 '+z.c[k].toLocaleString()+'(<span style="color:#1565c0">'+p(i)+'</span>) 融資 '+z.g[k].toLocaleString()+' 億(<span style="color:#e67e22">'+p(m)+'</span>) 比值 <b style="color:#7b3fb0">'+r+'</b>'}
function init(){document.querySelectorAll('.mgc[data-mg]').forEach(function(c){if(c.dataset.on)return;c.dataset.on=1;var z=JSON.parse(c.dataset.mg),n=z.d.length,S=c.querySelectorAll('svg.mgs'),I=c.querySelector('.mgi'),def=I.innerHTML;
function off(){S.forEach(function(v){v.querySelector('.mgx').setAttribute('visibility','hidden')});I.innerHTML=def;I.style.borderColor=''}
function at(e){var s=e.currentTarget,r=s.getBoundingClientRect(),vb=s.viewBox.baseVal,sx=(e.clientX-r.left)/r.width*vb.width,k=Math.round((sx-z.x0)/(z.x1-z.x0)*(n-1));if(k<0||k>=n){off();return}
var x=z.x0+(z.x1-z.x0)*k/Math.max(n-1,1);S.forEach(function(v){var l=v.querySelector('.mgx');l.setAttribute('x1',x);l.setAttribute('x2',x);l.setAttribute('visibility','visible')});I.innerHTML=fmt(z,k);I.style.borderColor='#7b3fb0'}
S.forEach(function(s){s.addEventListener('pointermove',at);s.addEventListener('pointerdown',at);s.addEventListener('pointerleave',off)})})}
if(document.readyState=='loading')document.addEventListener('DOMContentLoaded',init);else init()})();</script>"""



def m3_html(close, bal, months=3):
    """放大彈窗:近 3 個月融資每日增減(長條)+ 累積增減(線,疊加權指數)"""
    bal = bal.astype(float).sort_index()
    end = bal.index[-1]
    st = end - pd.DateOffset(months=months)
    prev = bal[bal.index < st]
    w = bal[bal.index >= st]
    if len(w) < 10:
        return ""
    base = float(prev.iloc[-1]) if len(prev) else float(w.iloc[0])
    chg = w.diff(); chg.iloc[0] = float(w.iloc[0]) - base
    cum = w - base
    cc = close.astype(float).copy(); cc.index = pd.to_datetime(cc.index); cc = cc.reindex(w.index).ffill()
    n = len(w)
    W, L, R, T, B = 1000, 58, 64, 12, 22
    pw = W - L - R; bw = pw / n
    xc = lambda k: L + (k + .5) * bw
    up, dn = "#d9534f", "#2e9e5b"
    col = lambda v: up if v > 0 else dn if v < 0 else "#999"
    def ticks(lo, hi, k=5):
        rg = hi - lo or 1; st_ = 10 ** np.floor(np.log10(rg / k)); st_ *= min((m for m in (1, 2, 5, 10) if rg / (st_ * m) <= k), default=10)
        v = np.ceil(lo / st_) * st_; out = []
        while v <= hi + 1e-9: out.append(round(float(v), 6)); v += st_
        return out
    labs = []
    for k, d in enumerate(w.index):
        c = cc.iloc[k]; pc = cc.iloc[k - 1] if k else None
        _cc = lambda v: "#d9534f" if v > 0 else "#2e9e5b" if v < 0 else "inherit"
        labs.append(f"<b>{d:%Y/%m/%d}</b>" + (f"・加權 {c:,.0f}" + (f"(<span style='color:{_cc(c - pc)}'>{c / pc - 1:+.2%}</span>)" if pc else "") if c == c else "")
                    + f"・融資餘額 <b>{w.iloc[k]:,.0f}</b> 億・當日 <b style='color:{_cc(chg.iloc[k])}'>{chg.iloc[k]:+,.1f} 億</b>"
                    + f"・累積 <b style='color:{_cc(cum.iloc[k])}'>{cum.iloc[k]:+,.0f} 億</b>({w.iloc[k] / base - 1:+.1%})")
    hv = f" class=m3sv data-x0='{xc(0):.1f}' data-x1='{xc(n - 1):.1f}' data-w='{W}'"
    xl = lambda h_: f"<line class=m3l x1='0' x2='0' y1='{T}' y2='{h_ - B}' stroke='#888' stroke-dasharray='3 3' visibility='hidden'/>"
    # ---- 每日增減長條
    H1 = 230; ph = H1 - T - B
    lo, hi = min(float(chg.min()), 0), max(float(chg.max()), 0); pad = (hi - lo) * .08 or 1; lo -= pad; hi += pad
    y = lambda v: T + (hi - v) / (hi - lo) * ph
    o = [f"<svg{hv} viewBox='0 0 {W} {H1}' width='100%' style='display:block' font-size='12'>"]
    for v in ticks(lo, hi):
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line)' stroke-width='{1 if v == 0 else .5}'/>"
                 f"<text x='{L - 5}' y='{y(v) + 4:.1f}' text-anchor='end' fill='var(--mut)'>{v:+g}</text>")
    for k, v in enumerate(chg):
        y0, y1 = (y(v), y(0)) if v > 0 else (y(0), y(v))
        o.append(f"<rect x='{L + k * bw + bw * .14:.1f}' y='{y0:.1f}' width='{bw * .72:.1f}' height='{max(y1 - y0, .6):.1f}' fill='{col(v)}'/>")
    ix, iv = int(np.argmax(chg.values)), int(np.argmin(chg.values))
    for kk, anc in ((ix, -5), (iv, 15)):
        v = float(chg.iloc[kk])
        o.append(f"<text x='{xc(kk):.1f}' y='{(y(v) + anc) if v != 0 else y(0):.1f}' text-anchor='middle' fill='{col(v)}' font-weight='700'>{v:+,.0f}</text>")
    cv1 = cc.dropna()                                                  # 疊加權指數(右軸),看融資增減和指數漲跌的對應
    if len(cv1) > 2:
        a_lo, a_hi = float(cv1.min()), float(cv1.max()); ap = (a_hi - a_lo) * .08 or 1; a_lo -= ap; a_hi += ap
        ya = lambda v: T + (a_hi - v) / (a_hi - a_lo) * ph
        o.append("<polyline points='" + " ".join(f"{xc(k):.1f},{ya(v):.1f}" for k, v in enumerate(cc) if v == v)
                 + "' fill='none' stroke='#1565c0' stroke-width='1.8' opacity='.9'/>")
        for v in ticks(a_lo, a_hi, 4):
            o.append(f"<text x='{L + pw + 5}' y='{ya(v) + 4:.1f}' fill='#1565c0'>{v:,.0f}</text>")
    else:
        o.append(f"<text x='{L + pw + 5}' y='{T + 10}' fill='var(--mut)'>億元</text>")
    for k in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
        o.append(f"<text x='{xc(k):.1f}' y='{H1 - 5}' text-anchor='middle' fill='var(--mut)'>{w.index[k]:%m/%d}</text>")
    o.append(xl(H1) + "</svg>")
    # ---- 累積增減(線)+ 加權指數(右軸)
    H2 = 250; ph2 = H2 - T - B
    lo2, hi2 = min(float(cum.min()), 0), max(float(cum.max()), 0); pad = (hi2 - lo2) * .08 or 1; lo2 -= pad; hi2 += pad
    y2 = lambda v: T + (hi2 - v) / (hi2 - lo2) * ph2
    o2 = [f"<svg{hv} viewBox='0 0 {W} {H2}' width='100%' style='display:block' font-size='12'>"]
    for v in ticks(lo2, hi2):
        o2.append(f"<line x1='{L}' x2='{L + pw}' y1='{y2(v):.1f}' y2='{y2(v):.1f}' stroke='var(--line)' stroke-width='{1 if v == 0 else .5}'/>"
                  f"<text x='{L - 5}' y='{y2(v) + 4:.1f}' text-anchor='end' fill='#e67e22'>{v:+,.0f}</text>")
    pts = " ".join(f"{xc(k):.1f},{y2(v):.1f}" for k, v in enumerate(cum))
    o2.append(f"<polygon points='{xc(0):.1f},{y2(0):.1f} {pts} {xc(n - 1):.1f},{y2(0):.1f}' fill='#e67e22' opacity='.15'/>"
              f"<polyline points='{pts}' fill='none' stroke='#e67e22' stroke-width='2.4'/>")
    cv = cc.dropna()
    if len(cv) > 2:
        c_lo, c_hi = float(cv.min()), float(cv.max()); cp = (c_hi - c_lo) * .08 or 1; c_lo -= cp; c_hi += cp
        yc = lambda v: T + (c_hi - v) / (c_hi - c_lo) * ph2
        o2.append("<polyline points='" + " ".join(f"{xc(k):.1f},{yc(v):.1f}" for k, v in enumerate(cc) if v == v)
                  + "' fill='none' stroke='#1565c0' stroke-width='1.6' opacity='.85'/>")
        for v in ticks(c_lo, c_hi, 4):
            o2.append(f"<text x='{L + pw + 5}' y='{yc(v) + 4:.1f}' fill='#1565c0'>{v:,.0f}</text>")
    o2.append(f"<circle cx='{xc(n - 1):.1f}' cy='{y2(float(cum.iloc[-1])):.1f}' r='4' fill='#e67e22'/>"
              f"<text x='{xc(n - 1) - 6:.1f}' y='{y2(float(cum.iloc[-1])) + (18 if cum.iloc[-1] < 0 else -8):.1f}' text-anchor='end' fill='#e67e22' font-weight='700'>{float(cum.iloc[-1]):+,.0f} 億</text>")
    for k in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
        o2.append(f"<text x='{xc(k):.1f}' y='{H2 - 5}' text-anchor='middle' fill='var(--mut)'>{w.index[k]:%m/%d}</text>")
    o2.append(xl(H2) + "</svg>")
    # ---- 摘要
    c5, c20 = float(chg.iloc[-5:].sum()), float(chg.iloc[-20:].sum())
    pos, neg = int((chg > 0).sum()), int((chg < 0).sum())
    cl = lambda v: f"<b style='color:{col(v)}'>{v:+,.0f} 億</b>"
    summ = (f"<div class=m3s>融資 {base:,.0f} 億({(prev.index[-1] if len(prev) else w.index[0]):%m/%d})→ <b>{w.iloc[-1]:,.0f} 億</b>({end:%m/%d})"
            f" 累積 {cl(float(cum.iloc[-1]))}({w.iloc[-1] / base - 1:+.1%})"
            f"<br>近 5 日 {cl(c5)}・近 20 日 {cl(c20)}・增加 {pos} 天 / 減少 {neg} 天"
            f"・單日最多增 {cl(float(chg.iloc[ix]))}({w.index[ix]:%m/%d})・最多減 {cl(float(chg.iloc[iv]))}({w.index[iv]:%m/%d})</div>")
    summ += ("<div class=m3i data-l=\"" + _h.escape(json.dumps(labs, ensure_ascii=False)) + "\">" + labs[-1] + "</div>")
    return ("<div class=m3m><div class=m3b><div class=m3h><b style='font-size:16px'>💳 上市融資餘額 近 3 個月</b><button class=m3x>✕</button></div>" + summ
            + "<div class=m3t><span style='color:#d9534f'>■ 增加</span> <span style='color:#2e9e5b'>■ 減少</span> 每日增減(億元,左軸)  <span style='color:#1565c0;font-weight:700'>━ 加權指數(右軸)</span></div><div class=m3w>" + "".join(o) + "</div>"
            + "<div class=m3t><span style='color:#e67e22;font-weight:700'>━ 累積增減(億元,左軸)</span>  <span style='color:#1565c0;font-weight:700'>━ 加權指數(右軸)</span></div><div class=m3w>" + "".join(o2) + "</div>"
            + "<div style='font-size:11.5px;color:var(--mut);margin-top:4px'>資料:證交所 MI_MARGN 上市融資金額今日餘額。滑鼠移到圖上(手機點一下)看當天數字;按 ✕、空白處或 Esc 關閉</div></div></div>")


M3_CSS = ("<style>.mgdd{position:relative}.m3btn{position:absolute;top:24px;right:8px;z-index:2;border:1.5px solid #e67e22;color:#e67e22;background:var(--bg);border-radius:6px;padding:1px 7px;font:inherit;font-size:12px;font-weight:700;cursor:pointer}"
          ".m3btn:hover{background:#e67e22;color:#fff}.m3m{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
          ".m3b{background:var(--bg);color:var(--fg);width:min(1100px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
          ".m3h{display:flex;justify-content:space-between;align-items:center}.m3x{border:1.5px solid #e67e22;color:#e67e22;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
          ".m3s{margin:4px 0 6px;line-height:1.6}.m3i{position:sticky;top:-10px;z-index:3;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:3px 8px;font-size:12.5px;line-height:1.5;margin-bottom:2px}.m3t{font-size:12px;margin-top:6px}.m3w{position:relative;overflow-x:auto}.m3w svg{min-width:640px}</style>")
M3_JS = ("<script>(function(){var c=document.currentScript.previousElementSibling;if(!c)return;var m=c.querySelector('.m3m'),b=c.querySelector('.m3btn');if(!m||!b)return;"
         "var info=m.querySelector('.m3i'),L=[];try{L=JSON.parse(info.getAttribute('data-l'))}catch(e){}var sv=[].slice.call(m.querySelectorAll('.m3sv'));"
         "function at(ev,s){var r=s.getBoundingClientRect(),x0=+s.dataset.x0,x1=+s.dataset.x1,W=+s.dataset.w,n=L.length;if(n<2)return;"
         "var cx=ev.touches?ev.touches[0].clientX:ev.clientX,x=(cx-r.left)/r.width*W,i=Math.round((x-x0)/(x1-x0)*(n-1));i=Math.max(0,Math.min(n-1,i));var vx=x0+(x1-x0)*i/(n-1);"
         "sv.forEach(function(q){var l=q.querySelector('.m3l');l.setAttribute('x1',vx);l.setAttribute('x2',vx);l.setAttribute('visibility','visible')});info.innerHTML=L[i]}"
         "sv.forEach(function(s){s.addEventListener('mousemove',function(e){at(e,s)});s.addEventListener('click',function(e){at(e,s)});s.addEventListener('touchstart',function(e){at(e,s)},{passive:true})});"
         "function cls(){m.style.display='none'}b.addEventListener('click',function(){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';m.querySelectorAll('.m3w').forEach(function(x){x.scrollLeft=x.scrollWidth})});"
         "m.addEventListener('click',function(e){if(e.target===m||(e.target.closest&&e.target.closest('.m3x')))cls()});"
         "document.addEventListener('keydown',function(e){if(e.key==='Escape')cls()})})();</script>")

def html(close, bal):
    """close:加權收盤(日期索引);bal:融資餘額(億)。回傳卡片 HTML"""
    if bal is None or len(bal) < 20:
        return ""
    close = close.astype(float).copy(); close.index = pd.to_datetime(close.index)
    w = close.iloc[-250:]; hi_d = w.idxmax(); hi = float(w.max())
    now_d, now = close.index[-1], float(close.iloc[-1])
    b = bal[bal.index <= hi_d]
    ref_d, ref = (b.index[-1], float(b.iloc[-1])) if len(b) else (bal.index[0], float(bal.iloc[0]))
    mb = bal[bal.index <= now_d]; m_now, m_d = float(mb.iloc[-1]), mb.index[-1]
    idd = now / hi - 1; mdd = m_now / ref - 1
    ratio = mdd / idd if idd <= -0.10 else None
    # ---- 走勢圖:大盤高點前 40 個交易日起
    st = max(close.index[max(close.index.get_loc(hi_d) - 40, 0)], bal.index[0])
    dd = pd.DataFrame({"i": close / hi - 1, "m": bal / ref - 1}).loc[st:].dropna()
    dd = dd[dd.index.isin(bal.index)]
    if len(dd) < 5:
        return ""
    # ---- 止跌燈
    _iv, _mv = dd["i"].to_numpy(), dd["m"].to_numpy()
    _sg = [k for k in _stop_first(_iv, _mv) if not any(_iv[j] > -0.05 for j in range(k, len(_iv)))]
    sig_k = _sg[-1] if _sg else None
    gap_now = idd - mdd
    if sig_k is not None:
        ok_now = idd <= -STOP_DD and gap_now >= STOP_GAP
        lamp = (f"<div class=mglamp style='border-color:#d9534f'><b style='color:#d9534f'>🔴 止跌燈 亮</b>({dd.index[sig_k]:%m/%d} 起)"
                f" <small>大盤 {_iv[sig_k]:+.1%}、融資 {_mv[sig_k]:+.1%},多跌 {_iv[sig_k] - _mv[sig_k]:.1%}</small>"
                f"<br><small>目前大盤 {idd:+.1%}、融資多跌 {gap_now:.1%}" + ("(仍成立)" if ok_now else "(目前未達,燈號保留到大盤回到 −5% 以內)") + "</small>")
    else:
        need = []
        if idd > -STOP_DD: need.append(f"大盤再跌到 −20%(還差 {idd + STOP_DD:.1%})")
        if gap_now < STOP_GAP: need.append(f"融資要比大盤多跌 3%(目前 {gap_now:+.1%})")
        lamp = (f"<div class=mglamp><b style='color:var(--mut)'>⚪ 止跌燈 未亮</b> <small>目前大盤 {idd:+.1%}、融資多跌 {gap_now:+.1%}</small>"
                f"<br><small>還需要:{'、'.join(need)}</small>")
    global STOP
    STOP = {"on": sig_k is not None, "since": f"{dd.index[sig_k]:%Y-%m-%d}" if sig_k is not None else None,
            "sig_i": round(float(_iv[sig_k]), 4) if sig_k is not None else None, "sig_m": round(float(_mv[sig_k]), 4) if sig_k is not None else None,
            "idd": round(idd, 4), "mdd": round(mdd, 4), "gap": round(gap_now, 4), "ratio": None if ratio is None else round(ratio, 3),
            "ok_now": bool(idd <= -STOP_DD and gap_now >= STOP_GAP), "date": f"{now_d:%Y-%m-%d}", "mdate": f"{m_d:%Y-%m-%d}",
            "hi": round(hi), "hi_d": f"{hi_d:%Y-%m-%d}", "rule": "大盤跌 ≥20% 且 融資跌幅比大盤多 ≥3%"}
    try:       # 給金字塔加碼試算頁讀(raw.githubusercontent.com/yopoyuan-star/Z-score/main/data/stop_lamp.json)
        with open(os.path.join("data", "stop_lamp.json"), "w", encoding="utf-8") as f:
            json.dump(STOP, f, ensure_ascii=False)
    except Exception as e:
        print("止跌燈 json 寫入失敗", e)
    lamp += ("<br><small style='color:var(--mut)'>條件:大盤跌 ≥20% 且 融資跌幅比大盤多 ≥3%。回測 2001 起 9 次:120 日平均 +17.6%、上漲機率 67%,"
             "訊號後平均再跌 −7%(最差 2002 −23%);只看跌幅 120 日平均 +8.8%。止跌機率較高,不保證見底。</small></div>")
    W, H, L, R, T, B = 470, 104, 30, 56, 8, 14
    pw, ph = W - L - R, H - T - B
    lo = min(dd.min().min(), -0.05) * 1.1; top = max(dd.max().max(), 0) + 0.03
    x = lambda k: L + pw * k / max(len(dd) - 1, 1)
    y = lambda v: T + ph * (top - v) / (top - lo)
    o = []
    v = 0.0
    while v >= lo:
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line)' stroke-width='{.8 if v == 0 else .4}'/>"
                 f"<text x='{L - 2}' y='{y(v) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{v:.0%}</text>")
        v -= 0.1
    if lo < -0.25:      # −25%:② 跌幅超過 25% 且比值 ≥1.0 → −30% 那批提早買
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(-0.25):.1f}' y2='{y(-0.25):.1f}' stroke='#d9534f' stroke-width='1' stroke-dasharray='4 3'/>"
                 f"<text x='{L + 2}' y='{y(-0.25) - 2:.1f}' fill='#d9534f' font-size='8'>−25%</text>")
    k_hi = dd.index.get_indexer([hi_d], method="nearest")[0]
    o.append(f"<line x1='{x(k_hi):.1f}' x2='{x(k_hi):.1f}' y1='{T}' y2='{T + ph}' stroke='#999' stroke-dasharray='2 2'/>"
             f"<text x='{x(k_hi) + 2:.1f}' y='{T + 8}' fill='var(--mut)'>高點 {hi_d:%m/%d}</text>")
    for col, c, sw in (("i", "#1565c0", 1.4), ("m", "#e67e22", 1.6)):
        o.append(f"<polyline points='{' '.join(f'{x(k):.1f},{y(v):.1f}' for k, v in enumerate(dd[col]))}' fill='none' stroke='{c}' stroke-width='{sw}'/>")
    if sig_k is not None:
        _xs, _ys = x(sig_k), y(_iv[sig_k])
        o.append(f"<path d='M{_xs:.1f},{_ys + 3:.1f} l-4,7 h8z' fill='#d9534f'/>"
                 f"<text x='{_xs:.1f}' y='{_ys + 19:.1f}' text-anchor='middle' fill='#d9534f' font-size='8' font-weight='700'>止跌燈</text>")
    li, lm = float(dd["i"].iloc[-1]), float(dd["m"].iloc[-1])
    yi, ym = y(li), y(lm)
    if abs(yi - ym) < 10: (yi, ym) = (yi - 5, ym + 5) if yi < ym else (yi + 5, ym - 5)
    o.append(f"<text x='{L + pw + 3}' y='{yi + 3:.1f}' fill='#1565c0' font-weight='700'>大盤 {li:+.1%}</text>"
             f"<text x='{L + pw + 3}' y='{ym + 3:.1f}' fill='#e67e22' font-weight='700'>融資 {lm:+.1%}</text>")
    o.append(f"<text x='{L}' y='{H - 2}' fill='var(--mut)'>{dd.index[0]:%m/%d}</text><text x='{L + pw}' y='{H - 2}' text-anchor='end' fill='var(--mut)'>{dd.index[-1]:%m/%d}</text>")
    lab = [f"{d:%Y/%m/%d}\n大盤 {float(close.loc[d]):,.0f}({r.i:+.1%})\n融資 {float(bal.loc[d]):,.0f} 億({r.m:+.1%})"
           + (f"\n融資跌幅 ÷ 大盤跌幅 {r.m / r.i:.2f} 倍" if r.i <= -0.10 else "") for d, r in dd.iterrows()]
    svg = f"<svg class=mgs viewBox='0 0 {W} {H}' width='100%' style='display:block;margin-top:3px;touch-action:pan-y' font-size='9'>" + "".join(o) + f"<line class=mgx x1='0' x2='0' y1='0' y2='{H}' stroke='#888' stroke-dasharray='2 2' visibility='hidden'/></svg>"
    # ---- 大盤走勢(同一條時間軸)
    cc = close.reindex(dd.index).astype(float)
    H0, T0_, B0 = 62, 6, 12; ph0 = H0 - T0_ - B0
    c_lo, c_hi = float(cc.min()) * 0.985, float(cc.max()) * 1.01
    y0 = lambda v: T0_ + ph0 * (c_hi - v) / (c_hi - c_lo)
    o0 = []
    for v in (c_lo + (c_hi - c_lo) * f for f in (0.15, 0.5, 0.85)):
        vv = round(v, -3) if c_hi - c_lo > 4000 else round(v, -2)
        if c_lo < vv < c_hi:
            o0.append(f"<line x1='{L}' x2='{L + pw}' y1='{y0(vv):.1f}' y2='{y0(vv):.1f}' stroke='var(--line)' stroke-width='.4'/>"
                      f"<text x='{L - 2}' y='{y0(vv) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{vv / 1000:g}k</text>")
    o0.append(f"<line x1='{x(k_hi):.1f}' x2='{x(k_hi):.1f}' y1='{T0_}' y2='{T0_ + ph0}' stroke='#999' stroke-dasharray='2 2'/>"
              f"<circle cx='{x(k_hi):.1f}' cy='{y0(hi):.1f}' r='2' fill='#d9534f'/>"
              f"<text x='{x(k_hi) + 3:.1f}' y='{y0(hi) + 3:.1f}' fill='#d9534f'>{hi:,.0f}</text>")
    o0.append(f"<polyline points='{' '.join(f'{x(k):.1f},{y0(v):.1f}' for k, v in enumerate(cc))}' fill='none' stroke='#444' stroke-width='1.3'/>")
    o0.append(f"<text x='{L + pw + 3}' y='{y0(float(cc.iloc[-1])) + 3:.1f}' fill='#444' font-weight='700'>{float(cc.iloc[-1]):,.0f}</text>"
              f"<text x='{L}' y='{H0 - 1}' fill='var(--mut)'>{dd.index[0]:%m/%d}</text><text x='{L + pw}' y='{H0 - 1}' text-anchor='end' fill='var(--mut)'>{dd.index[-1]:%m/%d}</text>")
    svg0 = (f"<div style='font-size:11px;margin-top:3px'><span style='color:#444;font-weight:700'>━ 加權指數</span></div>"
            f"<svg class=mgs viewBox='0 0 {W} {H0}' width='100%' style='display:block;touch-action:pan-y' font-size='9'>" + "".join(o0) + f"<line class=mgx x1='0' x2='0' y1='0' y2='{H0}' stroke='#888' stroke-dasharray='2 2' visibility='hidden'/></svg>")
    # ---- 比值走勢(大盤跌 10% 以上才算;同一條時間軸)
    H2, T2, B2 = 70, 6, 12; ph2 = H2 - T2 - B2; r0, r1 = -0.3, 2.2
    y2 = lambda v: T2 + ph2 * (r1 - min(max(v, r0), r1)) / (r1 - r0)
    o2 = [f"<rect x='{L}' y='{y2(AVG + SD):.1f}' width='{pw}' height='{y2(AVG - SD) - y2(AVG + SD):.1f}' fill='#f0a040' opacity='.22'/>"]
    for v in (0, 0.5, 1, 1.5, 2):
        o2.append(f"<line x1='{L}' x2='{L + pw}' y1='{y2(v):.1f}' y2='{y2(v):.1f}' stroke='var(--line)' stroke-width='{.8 if v == 0 else .4}'/>"
                  f"<text x='{L - 2}' y='{y2(v) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{v:g}</text>")
    o2.append(f"<line x1='{L}' x2='{L + pw}' y1='{y2(AVG):.1f}' y2='{y2(AVG):.1f}' stroke='#d9534f' stroke-dasharray='4 2'/>"
              f"<line x1='{L}' x2='{L + pw}' y1='{y2(1):.1f}' y2='{y2(1):.1f}' stroke='#2e9e5b' stroke-dasharray='2 2'/>"
              f"<text x='{L + pw + 3}' y='{y2(AVG) - 1:.1f}' fill='#d9534f'>平均 {AVG:.2f}</text>"
              f"<text x='{L + pw + 3}' y='{y2(1) + 9:.1f}' fill='#2e9e5b'>提早 1.0</text>")
    seg, segs = [], []
    for k, r in enumerate(dd.itertuples()):
        if r.i <= -0.10:
            seg.append(f"{x(k):.1f},{y2(r.m / r.i):.1f}")
        elif seg:
            segs.append(seg); seg = []
    if seg: segs.append(seg)
    for sg in segs:
        if len(sg) > 1:
            o2.append(f"<polyline points='{' '.join(sg)}' fill='none' stroke='#7b3fb0' stroke-width='1.6'/>")
    if ratio is not None:
        o2.append(f"<circle cx='{x(len(dd) - 1):.1f}' cy='{y2(ratio):.1f}' r='2.2' fill='#7b3fb0'/>")
    # 大盤跌不到 10% 的區段不計算比值(分母太小會失真)→ 灰底標示,避免看起來像缺資料
    k = 0; nd = len(dd); iv = dd["i"].to_numpy()
    while k < nd:
        if iv[k] > -0.10:
            k2 = k
            while k2 + 1 < nd and iv[k2 + 1] > -0.10:
                k2 += 1
            xa, xb = x(k), x(k2)
            o2.insert(0, f"<rect x='{xa:.1f}' y='{T2}' width='{max(xb - xa, 1):.1f}' height='{ph2}' fill='var(--mut)' opacity='.09'/>")
            if xb - xa > 60:
                o2.append(f"<text x='{(xa + xb) / 2:.1f}' y='{y2(1.75) + 3:.1f}' text-anchor='middle' fill='var(--mut)' font-size='8.5'>大盤跌不到 10%,不計算</text>")
            k = k2 + 1
        else:
            k += 1
    o2.append(f"<line x1='{x(k_hi):.1f}' x2='{x(k_hi):.1f}' y1='{T2}' y2='{T2 + ph2}' stroke='#999' stroke-dasharray='2 2'/>"
              f"<text x='{L}' y='{H2 - 1}' fill='var(--mut)'>{dd.index[0]:%m/%d}</text><text x='{L + pw}' y='{H2 - 1}' text-anchor='end' fill='var(--mut)'>{dd.index[-1]:%m/%d}</text>")
    svg2 = (f"<div style='font-size:11px;margin-top:3px'><span style='color:#7b3fb0;font-weight:700'>━ 融資跌幅 ÷ 大盤跌幅</span>"
            f" <span style='color:var(--mut)'>(大盤跌 10% 以上才算,橘帶 = 過去落底 ±1σ)</span></div>"
            f"<svg class=mgs viewBox='0 0 {W} {H2}' width='100%' style='display:block;touch-action:pan-y' font-size='9'>" + "".join(o2) + f"<line class=mgx x1='0' x2='0' y1='0' y2='{H2}' stroke='#888' stroke-dasharray='2 2' visibility='hidden'/></svg>")
    _mgd = {"x0": round(x(0), 2), "x1": round(x(len(dd) - 1), 2), "d": [f"{d:%m/%d}" for d in dd.index],
            "c": [round(float(close.loc[d])) for d in dd.index], "i": [round(float(v) * 1000) for v in dd["i"]],
            "g": [round(float(bal.loc[d])) for d in dd.index], "m": [round(float(v) * 1000) for v in dd["m"]]}
    _mgc0 = "<div class=mgc data-mg=\"" + _h.escape(json.dumps(_mgd, separators=(",", ":"))) + "\">"
    # ---- 倍數刻度條
    lo_b, hi_b = AVG - SD, AVG + SD
    if ratio is None:
        verdict, vc = f"大盤離高點只跌 {idd:.1%},還沒進入修正(跌 10% 以上才計算)", "var(--mut)"
    elif ratio >= AVG:
        verdict, vc = f"已達過去落底的平均水準({AVG:.2f} 倍)→ 融資籌碼清洗充分,<b>落底機率高</b>", "#d9534f"
    elif ratio >= lo_b:
        tgt = ref * (1 + AVG * idd)
        verdict, vc = (f"進入過去落底區間(±1σ {lo_b:.2f}~{hi_b:.2f} 倍)的下緣 → <b>可能接近落底</b>,但還沒到平均;"
                       f"若大盤不再跌,融資降到約 {tgt:,.0f} 億(再少 {m_now - tgt:,.0f} 億)才到平均水準"), "#e67e22"
    else:
        verdict, vc = f"低於過去落底區間({lo_b:.2f} 倍以下),籌碼還沒洗乾淨,<b>小心像 2024/08 之後再殺一段</b>", "#2e9e5b"
    bar = ""
    if ratio is not None:
        bw, b0, b1 = 470, 0.0, 2.0
        bx = lambda v: 4 + (bw - 8) * (min(max(v, b0), b1) - b0) / (b1 - b0)
        bar = (f"<svg viewBox='0 0 {bw} 30' width='100%' style='display:block;margin-top:3px' font-size='8.5'>"
               f"<rect x='4' y='6' width='{bw - 8}' height='7' fill='#e9ecef'/>"
               f"<rect x='{bx(lo_b):.1f}' y='6' width='{bx(hi_b) - bx(lo_b):.1f}' height='7' fill='#f0a040' opacity='.45'/>"
               f"<line x1='{bx(AVG):.1f}' x2='{bx(AVG):.1f}' y1='3' y2='16' stroke='#d9534f' stroke-width='1.4'/>"
               + "".join(f"<text x='{bx(v):.1f}' y='26' text-anchor='middle' fill='var(--mut)'>{v:g}</text>" for v in (0, 0.5, 1, 1.5, 2) if abs(v - AVG) > 0.2)
               + f"<text x='{bx(AVG):.1f}' y='26' text-anchor='middle' fill='#d9534f'>平均 {AVG:.2f}</text>"
               f"<path d='M{bx(ratio) - 4:.1f},0 L{bx(ratio) + 4:.1f},0 L{bx(ratio):.1f},6Z' fill='#222'/>"
               f"<line x1='{bx(ratio):.1f}' x2='{bx(ratio):.1f}' y1='5' y2='14' stroke='#222' stroke-width='1.8'/></svg>")
    try:
        _zjs = "<script>window.MGZ=" + _zoom(close, bal) + ";</script>" + ZOOM_CSS + ZOOM_JS
    except Exception as e:
        print("融資歷年放大圖失敗", e); _zjs = ""
    # ---- 歷年表
    def cl(v): return "#2e9e5b" if v < 0 else "#d9534f"
    rows = ""
    for a, b_, h_, l_, mh, ml, oc in HIST:
        i_, m_ = l_ / h_ - 1, ml / mh - 1; r_ = m_ / i_
        rows += (f"<tr><td>{a[2:]}<br><small>→{b_[2:]}</small></td><td style='color:{cl(i_)}'>{i_:+.1%}</td><td style='color:{cl(m_)}'>{m_:+.1%}</td>"
                 f"<td style='font-weight:700'>{r_:.2f}</td><td><small style='color:{'#2e9e5b' if oc == '落底' else '#d9534f'}'>{oc}</small></td></tr>")
    rows += (f"<tr class=now><td>{hi_d:%y/%m/%d}<br><small>→{now_d:%m/%d}</small></td><td style='color:{cl(idd)}'>{idd:+.1%}</td><td style='color:{cl(mdd)}'>{mdd:+.1%}</td>"
             f"<td style='font-weight:700;color:{vc}'>{'—' if ratio is None else f'{ratio:.2f}'}</td><td><small>進行中</small></td></tr>"
             f"<tr class=sxs><td colspan=3>2001 起落底 {len(_R)} 次 平均 / ±1σ</td><td style='font-weight:700'>{AVG:.2f}</td><td><small>{lo_b:.2f}~{hi_b:.2f}</small></td></tr>")
    tip = ("融資跌幅 ÷ 大盤跌幅:大盤從近一年最高收盤跌下來時,上市融資餘額(以大盤高點當天為基準)跌了幾倍。"
           f"2001 年以來大跌 15% 以上共 13 次:11 次真正落底,倍數平均 {AVG:.2f}(±1σ {lo_b:.2f}~{hi_b:.2f});沒落底的 2007/08(−0.15 倍,融資還在增加)和 2024/08(0.43 倍)都在 0.5 倍以下,之後又再跌一段。"
           "2010 年以前落底時倍數常不到 1(2002、2004、2006),近 10 年落底多在 1.2~1.7。只算上市、不含上櫃,只當籌碼面參考,買回時機仍照 ③。資料:證交所 MI_MARGN(2001 起)")
    try:
        _m3 = m3_html(close, bal)
    except Exception as e:
        print("融資近 3 月放大圖失敗", e); _m3 = ""
    return (M3_CSS + f"<div class='altb mgdd' title='{tip}'><div><b>📉 融資跌幅 vs 大盤跌幅</b> <span>上市・以大盤高點日為基準</span></div>"
            + ("<button type=button class=m3btn title='近 3 個月融資每日增減與累積走勢'>📊 近3月</button>" if _m3 else "") +
            f"<div style='margin:2px 0;font-size:12.5px;line-height:1.5'>大盤 {hi:,.0f}({hi_d:%m/%d})→ <b>{now:,.0f}</b> <b style='color:{cl(idd)}'>{idd:+.1%}</b>"
            f"<br>融資 {ref:,.0f} 億({ref_d:%m/%d})→ <b>{m_now:,.0f} 億</b>({m_d:%m/%d}) <b style='color:{cl(mdd)}'>{mdd:+.1%}</b>"
            f"<br>融資跌幅 ÷ 大盤跌幅 = <b style='font-size:15px;color:{vc}'>{'—' if ratio is None else f'{ratio:.2f} 倍'}</b>"
            f"<br><small style='color:{vc}'>{verdict}</small></div>"
            + lamp + bar + _mgc0 + svg0 +
            f"<div style='font-size:11px;margin-top:2px'><span style='color:#1565c0;font-weight:700'>━ 大盤跌幅</span>  <span style='color:#e67e22;font-weight:700'>━ 融資跌幅</span></div>"
            + svg + svg2 + "<div class=mgi>" + _mgi(len(_mgd["d"]) - 1, _mgd) + "</div></div>" + MGC_JS +
            "<div style='margin-top:4px'><details class=sxd><summary><span class=sxo>▼ 歷年數據</span><span class=sxc>▲ 收合</span>(平均 ±1σ)</summary>"
            "<table class=rt style='width:100%;margin-top:4px;font-size:12px'><tr><th>高點→低點</th><th>大盤</th><th>融資</th><th>倍數</th><th>之後</th></tr>"
            + rows + "</table></details><button type=button class=mgzbtn>🔍 歷年放大走勢</button></div>"
            + _zjs + _m3 + "</div>" + (M3_JS if _m3 else ""))
