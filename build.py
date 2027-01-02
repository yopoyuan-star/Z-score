"""每日更新:證交所開高低收 → 480天Z-SCORE 模型 + 日/週/月動態 KD → docs/zscore.html、docs/zscore_output.csv"""
import os
import time
import json
import re
from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import model
import usma
import margin
import etfmargin
import etfchip
import fx
import inst
import breadth
import mkbr
import pe_mkt
import limcard
import mgdd
import fundcard
import stk
import nkcard
import spcard
import sector
import flyer                                         # 🚀 飆股候選
import news                                          # 國內外重點財經新聞(標頭按鈕 + 彈窗)
import cycboard
import pvdiv                                          # 量價背離提示
import cyc as cycq                                   # 景氣循環報價收集器(不可叫 cyc:下面 cyc 變數是 6/6 出場狀態)
import rev
from fetch_twse import update_data, TPE

PAGE_URL = "https://yopoyuan-star.github.io/Z-score/zscore.html"
CSV, OUT_HTML, OUT_CSV = "data/taiex.csv", "docs/zscore.html", "docs/zscore_output.csv"
NTC_TOP = ("<div id=ntctop style='border:2px solid #e0a800;border-radius:12px;padding:8px 14px;margin:0 0 10px;font-size:14px;line-height:1.6;background:#fff8e1;color:#4a3b00'>"
           "⚠️ <b>個人研究紀錄,不是投資建議。</b>頁面中的燈號、買賣條件和回測都是歷史統計,不代表未來,也不是叫任何人買賣。<a href='#ntc' style='color:#1a5fb4'>看完整聲明</a></div>")
NTC_BOT = ("<div id=ntc style='border:1px solid var(--line,#d8d8d2);border-radius:12px;padding:10px 14px;margin:16px 0;font-size:13px;line-height:1.7'>"
           "<b style='font-size:14.5px'>📋 網站使用及資料聲明</b><ol style='margin:6px 0 8px;padding-left:20px'>"
           "<li>本網站為站長個人的市場研究紀錄,內容僅供研究參考,不構成任何投資或交易建議,也不推薦買賣任何股票、ETF、基金、期貨或其他商品。本網站不提供證券投資顧問服務,不收費、不代客操作。</li>"
           "<li><b>燈號與買賣條件:</b>「進場」「出場」「買進」「賣出」「分批」「警示」等文字和部位比例,是把固定條件套用到歷史資料的研究結果,由程式自動產生,不考慮任何人的資金、年齡和風險承受度,不是對特定人或不特定人的買賣建議。</li>"
           "<li><b>回測:</b>勝率、賺賠比、平均報酬只反映過去特定期間和計算條件,部分筆數很少,個股回測只含目前仍在交易的股票,結果可能偏樂觀。部分結果以指數模擬,不是真實成交價。過去績效不保證未來報酬,投資可能損失本金。</li>"
           "<li><b>槓桿和反向商品:</b>00631L、00632R 等每日重新計算倍數,長期持有的報酬會和指數倍數不同,可能大幅虧損,不適合所有人。</li>"
           "<li><b>報價與估值:</b>股價、指數、匯率、淨值、本益比、股價淨值比、折溢價可能延遲、缺漏或因除權息、分割調整而不同,不應作為下單依據,請以交易所、櫃買中心、期交所和基金公司公告為準。</li>"
           "<li><b>推估數字:</b>未來走勢範圍、合理區間、河流圖和位階是用過去資料推算,不是預測,也不是目標價。</li>"
           "<li>資料來自公開資訊並經自行整理和計算,更新時間和統計口徑可能不同,以原始資料單位公告為準。程式或資料來源異常時,燈號可能錯誤或沒有更新,請先看頁面上的資料日期。</li>"
           "<li>自行製作之圖表、分析文字及版面編排依法受著作權保護,未經同意請勿大量重製、散布或作為商業用途。第三方資料、商標及著作之權利仍歸原權利人所有,依其原授權條款利用;引用及展示不代表有合作或背書關係。</li>"
           "<li>站長可能持有頁面中提到的商品。使用者應自行判斷並承擔風險。內容有誤或涉及權利爭議,請到 <a href='https://github.com/yopoyuan-star/Z-score/issues' target=_blank rel=noopener>這裡留言通知</a>,將儘速查核並處理。</li></ol>"
           "<b>📚 主要資料來源</b><br>"
           "・臺灣證券交易所、櫃買中心、期貨交易所、公開資訊觀測站、集保結算所。<br>"
           "・國際指數、ETF、基金、匯率和商品:Yahoo Finance、鉅亨網、MoneyDJ、FinMind、Cboe 等公開網頁。<br>"
           "・新聞只列標題、來源和連結,內容權利屬原媒體。</div>")
PRE_CSV = "data/taiex_1997.csv"            # 1997-07 ~ 2003-12 加權指數(只給 6/6 出場圖表用)
TABLE_DAYS, CHART_DAYS, CSV_DAYS = 200, 750, 300
pct = lambda v: "" if pd.isna(v) else f"{v:+.1%}"
num = lambda v, n=2: "" if pd.isna(v) else f"{v:,.{n}f}"



# ── 淨值走勢(可輸入兩筆各投入多少)
NAV_HTML = r"""<style>#n2p{border:1px solid #dde3ea;border-radius:12px;padding:10px 12px;margin-top:8px;background:#fff}#n2p .in{display:flex;gap:8px 14px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:13.5px}#n2p .in label{display:inline-flex;align-items:center;gap:5px;font-weight:700}#n2p input{width:86px;border:1.5px solid #9db3d6;border-radius:8px;padding:4px 8px;font:700 15px/1.4 inherit;font-family:inherit;text-align:right;color:#222;background:#fff}
#n2k{display:grid;grid-template-columns:repeat(5,1fr);gap:7px;margin-bottom:8px}#n2k div{border:1px solid #dde3ea;border-radius:9px;padding:5px 9px;line-height:1.45}#n2k b{display:block;font-size:19px}#n2k small{color:#666;font-size:12px}
#n2b{display:flex;gap:6px;flex-wrap:wrap}#n2b button{border:1.5px solid var(--c);color:var(--c);background:#fff;border-radius:99px;padding:2px 12px;font:600 13px/1.6 inherit;font-family:inherit;cursor:pointer}#n2b button.on{background:var(--c);color:#fff}
#n2i{background:#f5f8fd;border:1px solid #d5e2f3;border-radius:8px;padding:6px 10px;margin:8px 0;height:60px;font-size:13px;line-height:1.6;overflow:auto;box-sizing:border-box}#n2s{display:block;width:100%;touch-action:pan-y}#n2p .nt{font-size:12.5px;color:#666;line-height:1.65}@media(max-width:700px){#n2p{padding:7px}#n2k{grid-template-columns:1fr 1fr}#n2k div:first-child{grid-column:1/3}#n2k b{font-size:17px}#n2k small{font-size:11px}#n2i{height:124px}#n2p .in{gap:6px 10px;font-size:12.5px}#n2p input{width:58px;padding:3px 5px}#n2p .in label{gap:3px}}</style>
<div id=n2p style='display:none'><div class=in><label style='color:#d6008f'>6/6 投入<input id=n2a type=number min=0 step=1 inputmode=decimal value=20>萬</label><label style='color:#0a8f3c'>背離 投入<input id=n2c type=number min=0 step=1 inputmode=decimal value=20>萬</label><span class=nt id=n2t></span></div>
<div id=n2k></div><div id=n2b></div><div id=n2i></div><svg id=n2s height=500></svg>
<div class=nt><b style='color:#e60000'>●</b> 落底買(數字 = 當天排名)　<b style='color:#d6008f'>▼</b> 6/6 出場賣股票　<b style='color:#0a8f3c'>▲</b> 背離買反1　<b style='color:#0a8f3c'>△</b> 賣反1　・對數刻度</div>
<details class=nt style='margin-top:4px'><summary style='cursor:pointer;font-weight:700'>怎麼算的 ▾</summary><b>6/6 那筆</b>:一開始就買股票;6/6 出場隔天全賣,落底組合第 1~7 名成立的隔天起分 5 天買回。<br><b>廣度背離那筆</b>(只算背離,和上面的反1 燈不完全一樣:反1 燈還會在「先跌破年線」時買、「站回年線」時賣):先放現金;出場後第一次符合資格的廣度背離,隔天買反1,跌 15% 賣 1/3、跌 25% 或站上 MA10 賣剩下;再等落底訊號,和 6/6 那筆一起買股票,下次 6/6 出場各自拿回自己的錢。<br><b>6/6 完整規則、一直抱著</b>:用兩筆的合計金額一次投入來比較。完整規則 = 紅色警示那一套(反1、中華電、現金分配,分批買回、三條件、−15% 停損)。<br>都從 2006/12/29 開始;股票用加權指數計算,不含股息;已扣來回成本 0.47%,現金不計利息;反1 在 2015 以前是模擬價格,中華電用估算值。落底的名次是用同一段歷史排出來的,數字偏樂觀:只等第 1~4 名的話,40 萬只到 389 萬(算到 2026/12/29)。以上是歷史統計/回測,不是投資建議。</details></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},N=D.a.length,d=[],t0=Date.parse(D.s+'T00:00:00Z'),i;d.push(t0);for(i=0;i<D.g.length;i++){t0+=parseInt(D.g[i],36)*864e5;d.push(t0)}
var ds=function(i){return new Date(d[i]).toISOString().slice(0,10).replace(/-/g,'/')},yr=function(i){return +ds(i).slice(0,4)},KEY='n2amt',xa=20,xb=20,S=[],on=[1,0,0,1,1],sel=N-1,G={};
try{var q0=JSON.parse(localStorage.getItem(KEY));if(q0&&q0.length==2){xa=q0[0];xb=q0[1];$('n2a').value=xa;$('n2c').value=xb}}catch(e){}
var w=function(v){return v.toLocaleString('en',{maximumFractionDigits:v<100?1:0})+' 萬'};
function ST(a){var o=[],k=a=='a'?1:0;return function(i){var s=k?'股票':'現金';D.m.forEach(function(m){if(m[0]>i)return;if(m[1]=='X')s='現金';if(m[1]=='L')s=m[0]<i?'股票':s;if(!k&&m[1]=='I')s='反1';if(!k&&m[1]=='O')s=o_(m)?'現金':s});return s}}
function o_(m){var p=null;D.m.forEach(function(x){if(x[1]=='O'&&x[0]<m[0]&&!D.m.some(function(y){return y[1]=='I'&&y[0]>x[0]&&y[0]<m[0]}))p=x});return !!p||!D.m.some(function(x){return x[1]=='O'&&x[0]>m[0]&&!D.m.some(function(y){return y[1]!='O'&&y[0]>m[0]&&y[0]<=x[0]})})}
var sa=ST('a'),sb=ST('b'),SG=[sa,sb].map(function(f){var o=[],c=[0,N-1];D.m.forEach(function(m){c.push(m[0],Math.min(N-1,m[0]+1))});c=c.filter(function(x,i){return c.indexOf(x)==i}).sort(function(a,b){return a-b});c.forEach(function(x){var s=f(x),l=o[o.length-1];if(!l||l[1]!=s)o.push([x,s])});return o});
function W(i){var r=D.w[0];for(var k=0;k<D.w.length&&D.w[k][0]<=i;k++)r=D.w[k];return r}
function calc(){var t=xa+xb,f=function(a,x){return a.map(function(v){return v/1e4*x})},A=f(D.a,xa),B=f(D.b,xb);S=[['兩筆合計',A.map(function(v,i){return v+B[i]}),'#1a5fb4',t],['6/6 那筆',A,'#d6008f',xa],['廣度背離那筆',B,'#0a8f3c',xb],['6/6 完整規則',f(D.c,t),'#e07b00',t],['一直抱著',f(D.h,t),'#8a94a6',t]];
var y=(d[N-1]-d[0])/864e5/365.25;$('n2k').innerHTML=S.map(function(s){var p=0,m=0;s[1].forEach(function(v){p=Math.max(p,v);if(p>0)m=Math.min(m,v/p-1)});return '<div><small>'+s[0]+'　'+w(s[3])+' →</small><b style="color:'+s[2]+'">'+(s[3]>0?w(s[1][N-1]):'—')+'</b><small>'+(s[3]>0?'年化 '+((Math.pow(s[1][N-1]/s[3],1/y)-1)*100).toFixed(1)+'%・最大回撤 '+(m*100).toFixed(0)+'%':'沒有投入')+'</small></div>'}).join('');$('n2t').textContent='合計 '+w(t)+',從 '+ds(0)+' 開始算到 '+ds(N-1);draw()}
function info(){var i=sel,T='';D.m.forEach(function(m){if(m[0]!=i)return;var k=m[1];T+=(T?';':'')+(k=='L'?'🔴 落底第 '+m[2]+' 名成立,隔天起分 5 天投入 '+w(m[3]*xa+m[4]*xb):k=='X'?'▼ 6/6 賣出股票,拿回 '+w(m[2]*xa+m[3]*xb):k=='I'?'▲ 買反1 '+w(m[2]*xb):'△ 賣反1,拿回 '+w(m[2]*xb))});var q=W(i);
$('n2i').innerHTML='<b>'+ds(i)+'</b>　兩筆合計 <b style="color:#1a5fb4">'+w(S[0][1][i])+'</b>　6/6 完整規則 <b style="color:#c96a00">'+w(S[3][1][i])+'</b>(股票 '+q[1]+'%'+(q[2]?'、反1 '+q[2]+'%':'')+')　一直抱著 '+w(S[4][1][i])+'<br>6/6 那筆 '+w(S[1][1][i])+'('+sa(i)+')　背離那筆 '+w(S[2][1][i])+'('+sb(i)+')'+(T?'　<b>'+T+'</b>':'')}
function draw(){var v=$('n2s'),V=v.clientWidth;if(!V)return;var L=4,R=62,t=34,B=402,u=S.filter(function(s,k){return on[k]&&s[3]>0});if(!u.length)u=S.filter(function(s){return s[3]>0}).slice(0,1);if(!u.length){v.innerHTML='<text x=12 y=40 font-size=14 fill="#888">請輸入投入金額</text>';info();return}
var lo=1e15,hi=0,i;u.forEach(function(s){s[1].forEach(function(x){if(x<lo)lo=x;if(x>hi)hi=x})});var a=Math.log(lo*.92),b=Math.log(hi*1.15),X=function(i){return L+i*(V-L-R)/(N-1)},Y=function(x){return t+(b-Math.log(x))*(B-t)/(b-a)},h='';G={L:L,R:R,V:V};
var ly=1e9;for(var e=-2;e<8;e++)[1,2,3,5].forEach(function(k){var x=k*Math.pow(10,e);if(Math.log(x)<a||Math.log(x)>b)return;var y=Y(x);if(ly-y<20)return;ly=y;h+='<path d="M'+L+' '+y+'H'+(V-R)+'" stroke="#eceff2"/><text x='+(V-R+5)+' y='+(y+4)+' font-size=11.5 fill="#777">'+(x>=1e4?x/1e4+' 億':x.toLocaleString()+' 萬')+'</text>'});
for(i=1;i<N;i++)if(yr(i)!=yr(i-1)){h+='<path d="M'+X(i)+' '+t+'V474" stroke="#eef0f3"/>';if(V>700||yr(i)%3==0)h+='<text x='+(X(i)+2)+' y=491 font-size=11.5 fill="#444" font-weight=700>'+(V>700?yr(i):"'"+String(yr(i)).slice(2))+'</text>'}
u.slice().reverse().forEach(function(s){var q=Math.max(1,Math.floor(N/V/1.5)),p=[];for(var i=0;i<N;i+=q)p.push(X(i).toFixed(1)+','+Y(s[1][i]).toFixed(1));p.push(X(N-1).toFixed(1)+','+Y(s[1][N-1]).toFixed(1));h+='<polyline fill=none stroke="'+s[2]+'" stroke-width='+(s===S[0]?2.3:1.5)+' points="'+p.join(' ')+'"/>'});
var F=u[0][1];D.m.forEach(function(m){var x=X(m[0]),y=Y(F[m[0]]);if(m[1]=='L'){var z=y+24;h+='<path d="M'+x+' '+y+'V'+(z-8)+'" stroke="#e60000"/><circle cx='+x+' cy='+z+' r=9 fill="'+(m[2]<5?'#e60000':'#f08c00')+'"/><text x='+x+' y='+(z+4)+' text-anchor=middle font-size=11.5 font-weight=800 fill="#fff">'+m[2]+'</text>'}else if(m[1]=='X')h+='<path d="M'+(x-6)+' '+(y-16)+'h12l-6 10z" fill="#d6008f" stroke="#fff"/>';else h+='<path d="M'+(x-5.5)+' '+(y-6)+'h11l-5.5 -10z" fill="'+(m[1]=='I'?'#0a8f3c':'#fff')+'" stroke="'+(m[1]=='I'?'#fff':'#0a8f3c')+'" stroke-width=1.4 />'});
SG.forEach(function(g,k){var y=424+k*24;g.forEach(function(q,j){var e=j+1<g.length?g[j+1][0]:N-1;h+='<rect x='+X(q[0])+' y='+y+' width='+Math.max(1,X(e)-X(q[0]))+' height=17 fill="'+{'現金':'#dfe4ea','股票':'#ef8a80','反1':'#58b77c'}[q[1]]+'"/>'});h+='<text x='+(V-R+5)+' y='+(y+13)+' font-size=11.5 fill="#444">'+(k?'背離':'6/6')+'</text>'});
h+='<text x='+(L+2)+' y=419 font-size=11 fill="#666">持有什麼:<tspan fill="#d9534f">■股票</tspan> <tspan fill="#2e9e5b">■反1</tspan> <tspan fill="#9aa5b1">■現金</tspan></text><path d="M'+X(sel)+' '+t+'V474" stroke="#555" stroke-dasharray="3 3"/><circle cx='+X(sel)+' cy='+Y(F[sel])+' r=4 fill="#1a5fb4" stroke="#fff"/>';v.innerHTML=h;info()}
['兩筆合計','6/6 那筆','廣度背離那筆','6/6 完整規則','一直抱著'].forEach(function(n,k){var b=document.createElement('button');b.type='button';b.textContent=n;b.style.setProperty('--c',['#1a5fb4','#d6008f','#0a8f3c','#e07b00','#8a94a6'][k]);b.className=on[k]?'on':'';b.onclick=function(){on[k]=on[k]?0:1;b.className=on[k]?'on':'';draw()};$('n2b').appendChild(b)});
function rd(){var g=function(i){var v=parseFloat($(i).value);return v>0?Math.min(v,1e6):0};xa=g('n2a');xb=g('n2c');try{localStorage.setItem(KEY,JSON.stringify([xa,xb]))}catch(e){}calc()}
$('n2a').oninput=$('n2c').oninput=rd;['n2a','n2c'].forEach(function(i){$(i).onfocus=function(){this.select()}});
function pk(e){if(!G.V)return;var r=$('n2s').getBoundingClientRect(),i=Math.round((e.clientX-r.left-G.L)*(N-1)/(G.V-G.L-G.R));i=Math.max(0,Math.min(N-1,i));var bd=7*(N-1)/(G.V-66),k=i;D.m.forEach(function(m){var q=Math.abs(m[0]-i);if(q<bd){bd=q;k=m[0]}});if(k!=sel){sel=k;draw()}}
$('n2s').addEventListener('pointermove',function(e){if(e.pointerType=='mouse')pk(e)});$('n2s').addEventListener('click',pk);window.addEventListener('resize',function(){if($('n2p').style.display!='none')draw()});
$('n2o').onclick=function(){var p=$('n2p'),o=p.style.display!='none';if(!o&&window.C1SHUT)window.C1SHUT();p.style.display=o?'none':'block';this.classList.toggle('on',!o);this.textContent='💰 照訊號操作的淨值走勢 '+(o?'▼':'▲');if(!o)calc()};
window.N2SHUT=function(){if($('n2p').style.display!='none')$('n2o').onclick()}})()</script>"""


# ── 落底組合彈窗:近 20 年加權走勢(只畫看得到的那一段;1 / 5 / 10 / 20 年切換)
C20_HTML = r"""<button class='c1b' id=c1o>📈 近 20 年加權走勢 ▼</button>@NAVB@
<style>#c1p{user-select:none;-webkit-user-select:none}.c1y{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:2px 0 6px;font-size:12.5px;color:#666}.c1y b{border:1.5px solid #1a5fb4;color:#1a5fb4;border-radius:999px;padding:3px 13px;cursor:pointer;background:#fff;font-size:13px}.c1y b.on{background:#1a5fb4;color:#fff}.c1y .c1q{width:1px;height:20px;background:#ccd3da}.c1y b.mx{border-color:#d6008f;color:#d6008f}.c1y b.mx.on{background:#d6008f;color:#fff}.c1y b.mw{border-color:#00c853;color:#00873a}.c1y b.mw.on{background:#00c853;color:#04331a}
#c1i{background:#f5f8fd;border:1px solid #d5e2f3;border-radius:8px;padding:5px 10px;font-size:13px;line-height:1.55;height:76px;overflow:auto;box-sizing:border-box;color:#333}#c1i em{font-style:normal;font-weight:800}
#c1sc{overflow-x:auto;position:relative;cursor:grab;touch-action:pan-x pan-y}#c1s{position:sticky;left:0;display:block}@media(max-width:700px){.c1y .c1q{display:none}#c1i{height:112px;font-size:12.5px}#c1p{padding:6px!important}}</style>
<div id=c1p style='display:none'><div class=c1y><b data-n=1>1 年</b><b data-n=5>5 年</b><b data-n=10>10 年</b><b data-n=20 class=on>20 年</b><i class=c1q></i><b data-m=x class='mx on'>▼ 6/6 出場</b><b data-m=w class='mw on'>■ 高檔確認</b><span id=c1h></span></div>
<div id=c1i></div>
<div class=c1lg>圓圈數字 = 那段時間成立過的最佳排名(5 年以內會列出全部)<i style='background:#e60000'></i>1~4 名<i style='background:#f08c00'></i>5~7 名<i style='background:#8a94a6'></i>8~11 名　<b style='color:#d99a00;font-size:15px'>★</b> 3 個燈同時亮(4 種組合)　<b style='color:#d99a00;font-size:15px'>★★</b> 4 個燈全亮(11 種),訊號比較強　下方紅條 = 該訊號亮著的期間<br><b style='color:#d6008f'>▼</b> 6/6 出場　<b style='color:#00c853'>■</b> 高檔確認<br><b>高檔確認的成立條件(都要符合)</b>:① 6/6 已出場 ② 出場後第一次廣度背離:加權收盤創 60 日新高,但上市櫃站上年線的股票比例,比近 120 日最高時少 15 個百分點以上 ③ 出場後還沒出現 ▲廣度回升。成立 → 隔天買反1;如果先跌破年線,那時就先買。</div>
<div class=c1sc id=c1sc><div id=c1w></div><svg id=c1s></svg></div></div>
<script>(function(){var D=@DATA@,$=function(i){return document.getElementById(i)},c=D.c,N=c.length,d=[],t0=Date.parse(D.s+'T00:00:00Z');d.push(t0);for(var i=0;i<D.g.length;i++){t0+=parseInt(D.g[i],36)*864e5;d.push(t0)}
var ds=function(i){return new Date(d[i]).toISOString().slice(0,10).replace(/-/g,'/')},NM=['止跌燈','共振','廣度回升','外資'],sc=$('c1sc'),s=$('c1s'),w=$('c1w'),yr=20,px=1,H=480,T=84,B=360,M={x:1,w:1},L=6,R=52,sel=null,pin=null,rq=0,moved=0;
var E={};D.e.forEach(function(x){E[x[0]]=x[1]});
function col(r){return r<=4?'#e60000':r<=7?'#f08c00':'#8a94a6'}
function on(k,i){return D.v[k].some(function(x){return x[0]<=i&&i<=x[1]})}
function pc(a){return a==null?'還沒到':"<em style='color:"+(a>=0?'#c0392b':'#1e7d45')+"'>"+(a>=0?'+':'')+a.toFixed(1)+'%</em>'}
function info(i){var o=[0,1,2,3].filter(function(k){return on(k,i)}),h=[];D.k.forEach(function(q,j){if(q.every(function(k){return o.indexOf(k)>=0}))h.push(j+1)});var f=function(n){return i+n<N?(c[i+n]/c[i]-1)*100:null},lo=null;if(i+1<N)lo=(Math.min.apply(0,c.slice(i,i+127))/c[i]-1)*100;
$('c1i').innerHTML='<b>'+ds(i)+'</b>　加權 <b>'+c[i].toLocaleString()+'</b>　亮燈:'+(o.length?o.map(function(k){return NM[k]}).join('、'):'無')+(h.length?"　<em style='color:"+col(h[0])+"'><span style='color:#d99a00'>"+['','★ ','★★ '][sn(i)]+"</span>第 "+h.join('、')+' 名成立'+'</em>':'')+mk(i)+'<br>這天之後加權:3 個月 '+pc(f(63))+'　6 個月 '+pc(f(126))+'　1 年 '+pc(f(252))+(lo==null?'':'　半年內最多再跌 <b>'+Math.abs(lo).toFixed(1)+'%</b>')}
function sn(i){var n=[0,1,2,3].filter(function(k){return on(k,i)}).length;return n>3?2:n>2?1:0}
function mk(i){var o='';if(M.x)D.x.forEach(function(q){if(q[0]===i)o+="<br><em style='color:#d6008f'>▼ 6/6 出場</em>"+(q[1]==null?'・還沒買回':'・'+ds(q[1])+' 全部買回')});if(M.w)D.w.forEach(function(q){if(q[0]===i)o+="<br><em style='color:#00873a'>■ 高檔確認</em>"+(q[2]?'・這輪 '+q[2]+' 已先跌破年線,那時就買反1 了':'・隔天買反1'+(q[1]?'・這次賺賠 <b>'+q[1]+'</b>':''))});return o}
function size(k){var cw=sc.clientWidth;if(!cw)return;T=yr<=5?140:136;px=(cw-L-R)/(yr>=20?N-1:Math.min(N-1,yr*245));w.style.width=(L+R+(N-1)*px)+'px';w.style.height='0';s.setAttribute('width',cw);s.setAttribute('height',H);if(k!=null)sc.scrollLeft=k*px-(cw-L-R)/2;else sc.scrollLeft=1e7;draw()}
function draw(){rq=0;var cw=sc.clientWidth;if(!cw)return;var sl=sc.scrollLeft,X=function(i){return L+i*px-sl},a=Math.max(0,Math.floor((sl-L)/px)),z=Math.min(N-1,Math.ceil((sl+cw-R-L+1)/px));if(z<=a)return;
var lo=1e9,hi=0,i,j;for(i=a;i<=z;i++){if(c[i]<lo)lo=c[i];if(c[i]>hi)hi=c[i]}var lg=yr>=10,f=lg?Math.log:function(v){return v},a0=f(lo),a1=f(hi),pd=(a1-a0)*.06;a0-=pd;a1+=pd*.6;var Y=function(v){return T+(a1-f(v))*(B-T)/(a1-a0)},h='<rect width='+cw+' height='+H+' fill="#fff"/>';
var tk=[];if(lg){[3000,4000,5000,7000,10000,15000,20000,30000,40000,50000,70000,100000].forEach(function(v){tk.push(v)})}else{var u=(hi-lo)/5,p=Math.pow(10,Math.floor(Math.log(u)/Math.LN10));p*=u/p<=1?1:u/p<=2?2:u/p<=5?5:10;for(var v=Math.ceil(lo/p)*p;v<=hi;v+=p)tk.push(v)}
var ly=-99;tk.forEach(function(v){if(f(v)<a0||f(v)>a1)return;var y=Y(v);h+='<line x1='+L+' x2='+(cw-R)+' y1='+y+' y2='+y+' stroke="#eee"/>';h+='<text x='+(cw-R+5)+' y='+(y+4)+' font-size=11 fill="#888">'+v.toLocaleString()+'</text>'});
var yw=245*px,st=yw>34?1:yw>17?2:yw>9?3:5,lm='';for(i=Math.max(1,a);i<=z;i++){var q=new Date(d[i]),q0=new Date(d[i-1]);if(q.getUTCFullYear()!==q0.getUTCFullYear()){var y4=q.getUTCFullYear(),x=X(i);h+='<line x1='+x+' x2='+x+' y1='+T+' y2='+(H-22)+' stroke="#dfe3e8"/>';if(y4%st===0)lm+='<text x='+(x+2)+' y='+(H-8)+' font-size=11 font-weight=800 fill="#333">'+(yw>40?y4:"'"+String(y4).slice(2))+'</text>'}else if(yw>330&&q.getUTCMonth()!==q0.getUTCMonth())lm+='<text x='+(X(i)+2)+' y='+(H-8)+' font-size=10.5 fill="#999">'+(q.getUTCMonth()+1)+'月</text>'}
var P=[];if(px>=.7)for(i=a;i<=z;i++)P.push(X(i).toFixed(1)+','+Y(c[i]).toFixed(1));else{var g=Math.max(1,Math.round(1/px));for(i=a;i<=z;i+=g){var m=i,n=i;for(j=i;j<Math.min(z+1,i+g);j++){if(c[j]<c[m])m=j;if(c[j]>c[n])n=j}[Math.min(m,n),Math.max(m,n)].forEach(function(j){P.push(X(j).toFixed(1)+','+Y(c[j]).toFixed(1))})}}
h+='<polyline points="'+P.join(' ')+'" fill=none stroke="#1a5fb4" stroke-width=1.5 />';
NM.forEach(function(n,k){var y=B+14+k*21;h+='<rect x='+L+' y='+y+' width='+(cw-L-R)+' height=14 fill="#f4f5f7"/>';D.v[k].forEach(function(x){if(x[1]<a||x[0]>z)return;var x0=Math.max(L,X(x[0])),x1=Math.min(cw-R,X(x[1]));h+='<rect x='+x0+' y='+y+' width='+Math.max(2.5,x1-x0)+' height=14 fill="#e60000" opacity=.78 rx=1.5 />'});h+='<text x='+(cw-R+4)+' y='+(y+11)+' font-size=11 fill="#444">'+n+'</text>'});
var G=[],full=yw>170;D.e.forEach(function(x){if(x[0]<a||x[0]>z)return;var l=G[G.length-1];var bs=x[1][0];if(l&&(full?X(x[0])-X(l.i[0])<46:x[0]-l.i[l.i.length-1]<=130)){l.i.push(x[0]);l.r=l.r.concat(x[1]);if(bs<l.m){l.m=bs;l.k=x[0]}}else G.push({i:[x[0]],r:x[1].slice(),m:bs,k:x[0]})});
var qb=function(i){var b=Y(c[i])-3,x=X(i),v=M.x?D.x.filter(function(q){return q[0]>=a&&q[0]<=z&&Math.abs(X(q[0])-x)<13}).map(function(q){return Y(c[q[0]])-3}):[];v.sort(function(p,q){return q-p}).forEach(function(y){if(b>y-11.5&&b-12<y+1)b=y-12});return b},pv=[],ms=[];if(M.x)D.x.forEach(function(q){ms.push([q[0],'#d6008f','6/6 '])});if(M.w)D.w.forEach(function(q){ms.push([q[0],'#00873a','高檔確認 '])});ms.sort(function(p,q){return p[0]-q[0]});ms.forEach(function(q){if(q[0]>=a&&q[0]<=z){var y=q[1]=='#00873a'?qb(q[0]):Y(c[q[0]])-3;pv.push({x:X(q[0]),w:5,t:y-10,b:y})}});
ms.forEach(function(q){var i=q[0];if(i<a||i>z)return;var x=X(i),yp=q[1]=='#00873a'?qb(i):Y(c[i])-3,tx=yw>40,t=ds(i),lb=q[2]+(full?t.slice(2):t.slice(2,7)),hw=tx?(full?(q[2].length>4?50:40):(q[2].length>4?42:29)):6,xx=Math.max(L+hw,Math.min(cw-R-hw,x)),y=yp;for(var u=Math.max(a,i-Math.ceil(hw/px));u<=Math.min(z,i+Math.ceil(hw/px));u++)y=Math.min(y,Y(c[u])-3);
if(tx){var b0=Math.min(yp-13,y-3);for(var k=0;k<14;k++){var ht=pv.filter(function(p){return Math.abs(p.x-xx)<p.w+hw&&b0>p.t-2&&b0-12<p.b+2})[0];if(!ht)break;b0=ht.t-3}b0=Math.max(13,b0);pv.push({x:xx,w:hw,t:b0-12,b:b0});if(yp-9-b0>8)h+='<line x1='+x+' x2='+x+' y1='+(b0+2)+' y2='+(yp-10)+' stroke="'+q[1]+'" stroke-dasharray="2 2" opacity=.6 />';h+='<text x='+xx+' y='+(b0-2)+' text-anchor=middle font-size=10.5 font-weight=800 fill="'+q[1]+'" stroke="#fff" stroke-width=3 paint-order=stroke>'+lb+'</text>'}
if(q[1]=='#00873a'){if(Y(c[i])-3-yp>2)h+='<path d="M'+x+' '+yp+'V'+(Y(c[i])-3)+'" stroke="#00873a" stroke-width=1.2 />';h+='<rect x='+(x-5.5)+' y='+(yp-11)+' width=11 height=11 rx=2 fill="#00c853" stroke="#05421f" stroke-width=1 />'}else h+='<path d="M'+(x-5.5)+' '+(yp-9.5)+'h11l-5.5 9.5z" fill="'+q[1]+'" stroke="#fff" stroke-width=1 />'});G.forEach(function(g){var r=g.r.filter(function(v,i,a){return a.indexOf(v)===i}).sort(function(a,b){return a-b});g.i.forEach(function(i){h+='<circle cx='+X(i)+' cy='+Y(c[i])+' r='+(full?4:3)+' fill="#c00" stroke="#fff"/>'});var kk=full?g.i[0]:g.k,x=X(kk),y=1e9;for(var q=Math.max(a,kk-Math.ceil(24/px));q<=Math.min(z,(full?g.i[g.i.length-1]:kk)+Math.ceil(24/px));q++)y=Math.min(y,Y(c[q]));
var sh=full?r:[r[0]],pr=Math.min(4,sh.length),hw=full?Math.max(24,pr*10.5):17,rows=Math.ceil(sh.length/4),sk=g.i.reduce(function(a,i){return Math.max(a,sn(i))},0),sy=sk?14:0,hh=rows*21+13+sy;x=Math.max(L+hw,Math.min(cw-R-hw,x));var b0=Math.max(hh,y-10);for(var k=0;k<12;k++){var ht=pv.filter(function(p){return Math.abs(p.x-x)<p.w+hw&&b0>p.t-3&&b0-hh<p.b+3})[0];if(!ht)break;b0=ht.t-4;if(b0-hh<0){b0=Math.max(hh,ht.b+hh+4)}}pv.push({x:x,w:hw,t:b0-hh,b:b0});
if(y-b0>14)h+='<line x1='+x+' x2='+X(kk)+' y1='+b0+' y2='+(Y(c[kk])-4)+' stroke="#c00" stroke-dasharray="3 3" opacity=.5 />';sh.forEach(function(v,j){var ro=Math.floor(j/4),ni=Math.min(4,sh.length-ro*4),xx=x+(j%4-(ni-1)/2)*21,yy=b0-sy-10-ro*21;h+='<circle cx='+xx+' cy='+yy+' r=9.5 fill="'+col(v)+'" stroke="#fff" stroke-width=1.5 /><text x='+xx+' y='+(yy+4)+' text-anchor=middle font-size=11.5 font-weight=800 fill="#fff">'+v+'</text>'});
if(sk)h+='<text x='+x+' y='+(b0-1)+' text-anchor=middle font-size=15 fill="#f2ab00" stroke="#8a5a00" stroke-width=.5>'+(sk>1?'★★':'★')+'</text>';var t=ds(kk);h+='<text x='+x+' y='+(b0-sy-rows*21-2)+' text-anchor=middle font-size='+(full?11.5:10)+' font-weight=800 fill="#900">'+t.slice(2,full?10:7)+'</text>'});
if(sel!=null&&sel>=a&&sel<=z)h+='<line x1='+X(sel)+' x2='+X(sel)+' y1='+T+' y2='+(B+98)+' stroke="#555" stroke-dasharray="3 2"/><circle cx='+X(sel)+' cy='+Y(c[sel])+' r=4.5 fill="#1a5fb4" stroke="#fff" stroke-width=1.5 />';
s.innerHTML=h+lm;$('c1h').textContent=(lg?'對數刻度(漲跌同樣 % 看起來一樣高)':'')+(yr<20?(lg?'・':'')+'可左右拖移':'')}
function rd(){if(!rq)rq=requestAnimationFrame(draw)}
function pick(e){var b=s.getBoundingClientRect(),i=Math.round((e.clientX-b.left-L+sc.scrollLeft)/px);i=Math.max(0,Math.min(N-1,i));var bd=9/px,k=null;(M.x?D.x:[]).concat(M.w?D.w:[],D.e).forEach(function(x){var q=Math.abs(x[0]-i);if(q<bd){bd=q;k=x[0]}});sel=k==null?i:k;info(sel);rd()}
$('c1o').onclick=function(){var p=$('c1p'),o=p.style.display==='block';if(!o&&window.N2SHUT)window.N2SHUT();p.style.display=o?'none':'block';this.classList.toggle('on',!o);this.textContent='📈 近 20 年加權走勢 '+(o?'▼':'▲');if(!o){if(sel==null){info(N-1)}size()}};
$('c1p').querySelector('.c1y').onclick=function(e){var g=e.target.dataset||{},n=g.n;if(g.m){M[g.m]=M[g.m]?0:1;e.target.classList.toggle('on',!!M[g.m]);if(sel!=null)info(sel);rd();return}if(!n)return;yr=+n;[].forEach.call(this.querySelectorAll('b[data-n]'),function(x){x.classList.toggle('on',x===e.target)});size(pin)};
sc.addEventListener('scroll',rd,{passive:true});window.addEventListener('resize',function(){if(sc.clientWidth)size(Math.round((sc.scrollLeft+(sc.clientWidth-L-R)/2)/px))});
var dn=0,sx=0,l0=0;s.addEventListener('pointerdown',function(e){moved=0;if(e.pointerType!=='mouse')return;dn=1;sx=e.clientX;l0=sc.scrollLeft;e.preventDefault()});window.addEventListener('pointermove',function(e){if(dn){if(Math.abs(e.clientX-sx)>4)moved=1;sc.scrollLeft=l0-(e.clientX-sx)}});window.addEventListener('pointerup',function(){dn=0});
s.addEventListener('mousemove',function(e){if(!dn)pick(e)});window.C1SHUT=function(){if($('c1p').style.display==='block')$('c1o').onclick()};s.addEventListener('click',function(e){if(!moved){pick(e);pin=sel}})})()</script>"""


def fmt(v):
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.2f}"


def today_marks(last):
    """最新交易日的垂直虛線與「最新」標籤"""
    x = last.to_pydatetime()
    return dict(shapes=[dict(type="line", xref="x", yref="paper", x0=x, x1=x, y0=0, y1=1, line=dict(color="#888", width=1, dash="dot"))],
                annotations=[dict(x=x, xref="x", y=1, yref="paper", text=f"最新 {last:%m-%d}", showarrow=False, yanchor="bottom", font=dict(size=11, color="#888"))])


def chart(df, cols, title, h=400, first=False):
    f = go.Figure()
    last = df.index[-1]
    for name, color, w, dash in cols:
        f.add_scatter(x=df.index, y=df[name], name=name, line=dict(color=color, width=w, dash=dash))
    for name, color, w, dash in cols:                       # 最新一天:圓點 + 數值
        v = df[name].iloc[-1]
        if pd.notna(v):
            f.add_scatter(x=[last], y=[v], name=name, mode="markers+text", text=[fmt(v)], textposition="middle left",
                          marker=dict(color=color, size=7), textfont=dict(color=color, size=11), showlegend=False, hoverinfo="skip")
    f.update_layout(title=title, height=h, template="plotly_white", hovermode="x unified",
                    margin=dict(l=50, r=20, t=50, b=30), legend=dict(orientation="h", y=-0.12), **today_marks(last))
    return f.to_html(full_html=False, include_plotlyjs="cdn" if first else False)


UP_BAND, DN_BAND, DAYS, YEARS = 0.02, 0.015, 1, 3     # DAYS=1:收盤一站上 +2% / 跌破 −1.5% 當天就是訊號,隔天收盤買賣(2026-11 回測:當天優於連 3 天;−1.5% 各期間不輸 −1% 且交易較少)


def streak(flag):
    return flag.groupby((~flag).cumsum()).cumsum()


SLOPE_DAYS, FLAT = 20, 0.005     # MA220 方向:與 20 個交易日前比,> +0.5% 上彎、< −0.5% 下彎、其餘走平


def ma_trend(ma):
    """回傳 (文字, 顏色, 說明);ma = 220 日均線序列"""
    s = ma.dropna()
    if len(s) <= SLOPE_DAYS:
        return "", "#888", ""
    sl = s.iloc[-1] / s.iloc[-1 - SLOPE_DAYS] - 1
    txt, col = ("↗上彎", "#d9534f") if sl > FLAT else ("↘下彎", "#2e9e5b") if sl < -FLAT else ("→走平", "#888")
    return txt, col, f"MA220 近 {SLOPE_DAYS} 個交易日 {sl * 100:+.2f}%"


def cross_run(states):
    """目前黃金/死亡交叉已連續幾個交易日(含今天);回傳 (天數, 是否到資料上限)"""
    v = list(states)
    if not v or not v[-1]:
        return 0, False
    n = 0
    for x in reversed(v):
        if x != v[-1]:
            return n, False
        n += 1
    return n, True


JS2 = r"""
(function(){var i=document.getElementById('cpx'),c=document.getElementById('ccap');if(!i||!c)return;
function f(v){var d=v>=1000?0:2;return v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});}
function u(){var v=parseFloat(i.value),k=parseFloat(c.value);for(var p=5;p<=60;p+=5){var e=document.getElementById('cx'+p),q=document.getElementById('cs'+p);var px=(v>0)?v*(1-p/100):0;
if(e)e.textContent=px>0?f(px):'—';if(q)q.textContent=(px>0&&k>0)?Math.floor(k/px).toLocaleString('en-US'):'—';}
}
function sv(){try{localStorage.setItem('zs_cpx',i.value);localStorage.setItem('zs_cap',c.value);}catch(x){}}
try{var s=localStorage.getItem('zs_cpx');if(s)i.value=s;var t=localStorage.getItem('zs_cap');if(t)c.value=t;}catch(x){}
i.addEventListener('input',function(){u();sv();});c.addEventListener('input',function(){u();sv();});u();})();
(function(){var y=document.getElementById('cpy');if(!y)return;
function f(v){var d=v>=1000?0:2;return v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});}
function u(){var v=parseFloat(y.value);for(var p=2;p<=20;p+=2){var e=document.getElementById('cy'+p);if(e)e.textContent=(v>0)?f(v*(1-p/100)):'—';}}
try{var s=localStorage.getItem('zs_cpy');if(s)y.value=s;}catch(x){}
y.addEventListener('input',function(){u();try{localStorage.setItem('zs_cpy',y.value);}catch(x){}});u();})();
(function(){var h=document.getElementById('cph');if(!h)return;
function f(v){var d=v>=1000?0:2;return v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});}
function u(){var v=parseFloat(h.value);for(var p=10;p<=80;p+=10){var e=document.getElementById('ch'+p);if(e)e.textContent=(v>0)?f(v*(1-p/100)):'—';}}
try{var s=localStorage.getItem('zs_cph');if(s)h.value=s;}catch(x){}
h.addEventListener('input',function(){u();try{localStorage.setItem('zs_cph',h.value);}catch(x){}});u();})();

(function(){var t=document.getElementById('zmemo'),b=document.getElementById('zmemoclr'),K='zs_memo';
if(!t)return;try{t.value=localStorage.getItem(K)||''}catch(e){}
t.addEventListener('input',function(){try{localStorage.setItem(K,t.value)}catch(e){}});
b.addEventListener('click',function(){if(t.value&&!window.confirm('確定清除筆記?'))return;t.value='';try{localStorage.removeItem(K)}catch(e){}});})();
"""


def ma200_state(m):
    """220 日線狀態:BUY=收盤>MA220×1.02、SELL=收盤<MA220×0.985(單日狀態);DAYS 天(目前 1 天,當天收盤確認)即為『訊號』。
    回傳 (BUY/SELL/—, 連續天數, 說明, 今天是否剛好第 3 天)"""
    c, ma = m["台股收盤價"], m["220日均線"]
    ua, ub = streak(c > ma * (1 + UP_BAND)), streak(c < ma * (1 - DN_BAND))
    for lab, st, word, sig in (("BUY", ua, f"站上 MA220+{UP_BAND * 100:g}%", "買進"), ("SELL", ub, f"跌破 MA220−{DN_BAND * 100:g}%", "賣出")):
        n = int(st.iloc[-1])
        if n > 0:
            if n < DAYS:
                note = f"已連續 {n} 天{word}|再 {DAYS - n} 天確認{sig}訊號"
            elif n == DAYS:
                note = (f"今日收盤{word}|★{sig}訊號,隔天收盤{sig}" if DAYS == 1 else f"已連續 {n} 天{word}|★今日{sig}訊號(第 {DAYS} 天)")
            else:
                d3 = st[st == DAYS].index[-1]
                note = f"已連續 {n} 天{word}|{sig}訊號發出日 {d3:%Y-%m-%d}"
            return lab, n, note, n == DAYS
    return "—", 0, f"介於 MA220−{DN_BAND * 100:g}% ~ +{UP_BAND * 100:g}% 之間", False


def warn_state(m, extra=()):
    """過熱轉弱警示:Z 向上穿越 model.SEG_RESET_Z(0.5)起算一段,六條件同時成立 = 6/6。
    (原本是「Z 由負翻正」起算;回測顯示 Z 過熱後不一定會跌破 0,但近 25 年都會跌破 0.5)
    1 本段 Z 曾 >1.5;2 本段前 9 欄(5>10…80>90)曾同時全 BUY;3 現在 BUY 數 <=3;4 週KD、月KD 皆死亡交叉;5 本段 5 年線乖離率曾 >15%;6 本段 90>120、120>150、150>180 三欄曾同時全 BUY。
    Z<=0 的日子不計入統計、也不會觸發 6/6;但不會清掉本段已成立的條件,要等 Z 再次向上穿越 0.5 才重新統計。
    備用重算:加權指數跌破 220 日線至少 20 個交易日後再站回,也開始新的一段(以防 Z 沒跌破 0.5;回測 25 年不影響任何進出)。
    買回重算(extra):右側全部買回的那一天也開始新的一段,過熱條件從頭累積(台股大漲時不必等 Z 或 MA220;回測 25 年不影響任何進出)。"""
    z = m["Z-SCORE"]
    x = model.SEG_RESET_Z
    cnt = sum((m[c] == "BUY").astype(int) for c in XCOLS[:9])
    zup = (z > x) & (z.shift() <= x)                                # 向上穿越 0.5 → 新的一段
    c_, ma_ = m["台股收盤價"], m[f"{model.SEG_MA}日均線"]
    below = c_ < ma_
    run = below.astype(int).groupby((~below).cumsum()).cumsum()     # 連續在 220 日線下的天數
    maup = (~below) & below.shift(fill_value=False) & (run.shift(fill_value=0) >= model.SEG_MA_MIN_BELOW)  # 跌破 ≥20 天後站回
    ext = pd.Series(m.index.isin(list(extra)), index=m.index)       # 全部買回日 → 新的一段
    up = zup | maup | ext
    sid = up.cumsum()
    live = (z > 0) & (sid > 0)                                      # Z<=0 期間不計
    seg = lambda f: (f & live).astype(int).groupby(sid).cummax().astype(bool) & live
    c = [seg(z > 1.5), seg(cnt == 9), cnt <= 3, (m["週KD"] == "死亡交叉") & (m["月KD"] == "死亡交叉"), seg(m["5年線乖離%"] > 0.15),
         seg((m[XCOLS[9]] == "BUY") & (m[XCOLS[10]] == "BUY") & (m[XCOLS[11]] == "BUY"))]
    raw = c[0] & c[1] & c[2] & c[3] & c[4] & c[5] & live
    run6 = raw.astype(int).groupby((~raw).cumsum()).cumsum()       # 6/6 連續成立天數
    # 2026-12 起:6/6 須連續 W66_DAYS 天才轉出(擋掉「月 KD 用未收完月份、震盪月天天翻」的假訊號;
    #   回測 2000~2026 共 10 次出場,晚 2~5 天、出場價合計 +0.9%;BUY≤4 壓力測試可擋掉 2026/3~4 的假出場)。之前的日期維持原規則,歷史紀錄不變。
    allok = raw & ((run6 >= W66_DAYS) | (m.index < pd.Timestamp(W66_FROM)))
    now_ok = [bool(v.iloc[-1]) for v in c]
    first = start = None
    start_by_ma = None
    if live.iloc[-1]:
        start = up[up].index[-1]                                    # 本段起點:最近一次 Z 上穿 0.5、站回 220 日線或全部買回
        start_by_ma = ("buy" if bool(ext.loc[start]) else "ma" if bool(maup.loc[start]) and not bool(zup.loc[start]) else "z")
        cur = allok & (sid == sid.iloc[-1])
        first = cur[cur].index[0] if cur.any() else None            # 本段第一次 6/6 的日期
    global WARN_DET
    WARN_DET = dict(c=c, live=live, sid=sid, up=up, zup=zup, maup=maup, ext=ext, allok=allok, cnt=cnt, raw=raw, run6=run6)
    return now_ok, first, (start, start_by_ma), allok, sid


WARN_DET = None
W66_DAYS, W66_FROM = 3, "2026-12-21"                         # 6/6 確認天數、從哪天開始適用


def w66_conf():
    """(今天 6/6 是否已確認可轉出, 今天連續成立第幾天)"""
    d = WARN_DET
    if d is None: return False, 0
    return bool(d["allok"].iloc[-1]), int(d["run6"].iloc[-1])


def warn_dates():
    """6 個條件各自「符合」的起始日:本段累積型 = 本段第一次成立的日子;現在型(BUY≤3、週月 KD 雙死叉)= 這次連續成立的第一天"""
    d = WARN_DET
    if d is None:
        return [None] * 6
    c, live, sid = d["c"], d["live"], d["sid"]
    cur = sid == sid.iloc[-1]
    out = []
    for k, ser in enumerate(c):
        if not bool(ser.iloc[-1]):
            out.append(None); continue
        if k in (2, 3):                              # 現在型:往回找連續成立的第一天
            run = ser.astype(bool)
            brk = run[~run]
            out.append(run.index[0] if brk.empty else run[run.index > brk.index[-1]].index[0])
        else:
            hit = ser & live & cur
            out.append(hit[hit].index[0] if hit.any() else None)
    return out


def warn_detail_html(m, wok, wstart, wstart_ma, wfirst):
    """「6/6 重算條件」說明彈窗:重算規則 + 6 條件定義、目前符合哪些與何時符合 + 最近幾段的紀錄"""
    import html as _h
    d = WARN_DET
    if d is None:
        return ""
    dates = warn_dates()
    c, live, sid, up = d["c"], d["live"], d["sid"], d["up"]
    z = m["Z-SCORE"]; cur = (sid == sid.iloc[-1]) & live
    now = m.iloc[-1]
    zs = z[cur]; dv = m["5年線乖離%"][cur]
    names = ["本段 Z-SCORE 曾 > 1.5", "本段前 9 欄(5>10 … 80>90)曾同時全 BUY", "現在 BUY 數 ≤ 3(前 9 欄)", "現在週 KD、月 KD 都是死亡交叉",
             "本段 5 年線乖離曾 > 15%", "本段 90>120、120>150、150>180 曾同時全 BUY"]
    kind = ["本段曾", "本段曾", "現在", "現在", "本段曾", "本段曾"]
    val = [f"本段最高 {zs.max():.2f}({zs.idxmax():%m/%d})" if len(zs) else "—",
           f"本段最多同時 {int(d['cnt'][cur].max()) if cur.any() else 0} 個 BUY,現 {int(d['cnt'].iloc[-1])} 個",
           f"現 {int(d['cnt'].iloc[-1])} 個 BUY", f"週KD {now['週KD']}、月KD {now['月KD']}",
           f"本段最高 {dv.max():+.1%}({dv.idxmax():%m/%d}),現 {now['5年線乖離%']:+.1%}" if len(dv) else "—",
           f"現 {sum(now[x] == 'BUY' for x in XCOLS[9:12])}/3 個 BUY"]
    rows = "".join(
        f"<tr class='{'ok' if wok[k] else ''}'><td>{'✔' if wok[k] else '✖'}</td><td>{k + 1}. {names[k]}<br><small>{kind[k]}・{val[k]}</small></td>"
        f"<td>{(f'{dates[k]:%Y-%m-%d}' + (' 起' if k in (2, 3) else '')) if dates[k] is not None else '—'}</td></tr>" for k in range(6))
    why = {"z": f"Z 上穿 {model.SEG_RESET_Z:g}", "ma": f"跌破 MA{model.SEG_MA} ≥{model.SEG_MA_MIN_BELOW} 天後站回", "buy": "全部買回"}
    segh = ""
    starts = list(up[up].index)[-6:]
    tot = sum(x.astype(int) for x in c).where(live, 0)
    for i, st in enumerate(starts):
        en = starts[i + 1] if i + 1 < len(starts) else None
        msk = (m.index >= st) & ((m.index < en) if en is not None else True)
        r = "buy" if bool(d["ext"].loc[st]) else "ma" if bool(d["maup"].loc[st]) and not bool(d["zup"].loc[st]) else "z"
        al = d["allok"][msk]; f6 = al[al].index[0] if al.any() else None
        mx = int(tot[msk].max()) if msk.any() else 0
        segh += (f"<tr{' class=cur' if en is None else ''}><td>{st:%Y-%m-%d}</td><td>{why[r]}</td><td>{mx}/6</td>"
                 f"<td>{f'{f6:%Y-%m-%d}' if f6 is not None else '—'}</td></tr>")
    stxt = (f"{wstart:%Y-%m-%d}({why[wstart_ma]})" if wstart is not None else "目前 Z ≤ 0,不計")
    body = (f"<div class=w6m><div class=w6b><div class=w6h><b style='font-size:16px'>🔥 過熱轉弱 6/6:條件與重新計算</b><button class=w6x>✕</button></div>"
            f"<div class=w6s>目前 <b style='font-size:15px'>{sum(wok)}/6</b>・本段起點 <b>{stxt}</b>"
            + (f"・本段首次 6/6 <b style='color:#c0392b'>{wfirst:%Y-%m-%d}</b>" if wfirst is not None else "") + "</div>"
            "<table class=w6t><tr><th></th><th>條件</th><th>符合日期</th></tr>" + rows + "</table>"
            "<div class=w6n><b>什麼時候重新計算(開始新的一段)</b>:以下任一發生,「本段曾」那 4 個條件全部清掉、從那天重新累積"
            f"<br>① Z-SCORE 由下往上穿越 {model.SEG_RESET_Z:g}"
            f"<br>② 加權指數連續跌破 {model.SEG_MA} 日線至少 {model.SEG_MA_MIN_BELOW} 個交易日後,收盤再站回(以防 Z 沒跌破 {model.SEG_RESET_Z:g})"
            "<br>③ 右側全部買回的那一天(大漲時不必等 Z 或年線)"
            "<br><b>Z ≤ 0 的日子</b>:不統計、也不會觸發 6/6,但不會清掉本段已成立的條件,要等上面任一情況才重算。"
            "<br><b>「現在」型條件</b>(3、4)每天重新判斷,不累積;6 個條件在同一天全部成立 = 6/6,照規則轉出。</div>"
            "<div style='margin-top:10px;font-size:13px'><b>最近幾段紀錄</b> <small style='color:var(--mut)'>(每次重新計算就是新的一段)</small></div>"
            "<table class='w6t w6g'><tr><th>本段起點</th><th>重算原因</th><th>最多成立</th><th>首次 6/6</th></tr>" + segh + "</table>"
            "<div style='font-size:11.5px;color:var(--mut);margin-top:6px'>按 ✕、空白處或 Esc 關閉</div></div></div>")
    css = ("<style>.w6btn{float:right;margin-top:-1px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:0 7px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;line-height:1.5}"
           ".w6btn:hover{background:#1a5fb4;color:#fff}.w6m{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center;font-weight:400}"
           ".w6b{background:var(--bg);color:var(--fg);width:min(720px,96vw);max-height:92vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.5;text-align:left}"
           ".w6h{display:flex;justify-content:space-between;align-items:center}.w6x{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
           ".w6s{margin:6px 0}.w6t{border-collapse:collapse;width:100%;margin-top:4px}.w6t th,.w6t td{border-bottom:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top;font-size:13px}"
           ".w6t th{font-size:12px;color:var(--mut)}.w6t td:first-child{width:18px;font-weight:700;color:#999}.w6t tr.ok td:first-child{color:#2e9e5b}.w6t tr.ok td{background:rgba(46,158,91,.07)}"
           ".w6t td small{color:var(--mut);font-size:11.5px}.w6t tr.cur td{background:var(--yl);font-weight:700}.w6t.w6g td:first-child{width:auto;color:inherit;font-weight:400;white-space:nowrap}.w6t.w6g tr.cur td{font-weight:700}.w6t td:nth-child(3){white-space:nowrap}"
           ".w6n{margin-top:8px;padding:6px 9px;border:1px dashed #1a5fb4;border-radius:6px;font-size:12.5px;line-height:1.6}</style>")
    js = ("<script>(function(){var m=document.querySelector('.w6m');if(!m)return;function cls(){m.style.display='none'}"
          "document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('.w6btn')){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';return}"
          "if(e.target===m||(e.target.closest&&e.target.closest('.w6x')))cls()});document.addEventListener('keydown',function(e){if(e.key==='Escape')cls()})})();</script>")
    return css + body + js


# ===== 買賣規則(2026-11 回測定案,G1 版)=====
LEFT = [(0.10, 0.05), (0.15, 0.075), (0.20, 0.10), (0.25, 0.125), (0.30, 0.15)]   # 舊版:距一年高點跌幅 → 加碼比例(2026-11-20 以前的轉出循環沿用)
# 2026-11-21 起左側改看 MA220 乖離:收盤 ≤ MA220×(1−x) → 左側補到 t(累計,占總資金,左側合計 50%)
LEFT_MA = [(0.15, 0.15), (0.20, 0.30), (0.30, 0.50)]   # 乖離 −15% 買 15%、−20% 再買 15%、−30% 再買 20%(2026-11 回測優於 −25%)
LEFT_CUT = pd.Timestamp("1900-01-01")                # 2026-11-20 起全部改用 MA220 乖離規則(含目前這一輪,不保留舊規則買進的部位)
HALF_Z, ARM_DD, BACKUP_DAYS, STOP_DD = -2.5, 0.20, 252, 0.20
# 保險 B(MA220,與 A 並行,任一成立就轉出;2026-11 回測 D 版):全部買回後曾站上 MA220,之後
#   收盤 < MA220×0.99(當天)且 MA220 比 20 個交易日前低 0.5% 以上 → 轉出;轉出後連 3 天收盤站回 MA220 → 全部買回(不等 KD)
INS_DAYS, INS_BAND, INS_SLOPE = 3, 0.01, -0.005
INS_SELL_DAYS = 1      # 保險 B 賣出:收盤 < MA220×0.99 當天(+年線下彎)即成立;買回仍需連 INS_DAYS 天站回 MA220(2026-11 回測)
# ④ 左側停損(2026-11):收盤跌破左側已買部位平均成本 15% → 左側全部賣出,本次循環不再做左側,只等右側全部買回
#   回測 2006~2026:近 20 年回撤 −31.8% → −22.5%,年化 16.8% → 16.9%(只在 2008/9 觸發一次)
LEFT_STOP = 0.15
INV_IN2 = 0.25         # 6/6 轉出時 反1 先買 25%、中華電 50%、現金 25%;收盤第一次跌破 MA220 → 用現金再買反1 25%(2026-11 回測,動態KD 6/6:20 年 18.0%、回撤 −17.0%)
INV_S1 = 0.15         # 簡化版:收盤距一年最高收盤跌 15% → 反1 賣 1/3(2026-12 回測:近 10 年 +0.5%、近 15 年 +0.2%,淺跌也能先賣)
INV_ADD = 0.05        # 6/6 轉出後大盤續漲:收盤 ≥ 轉出日收盤 +5% → 用現金加碼反1(破年線前)
# ① 轉出配置(2026-12-15 起):反1 1/5、中華電 1/5、現金 3/5;續漲 +5% 加碼反1 1/5;破年線 中華電全轉反1(沒加碼過再用現金買 1/5)→ 反1 合計 3/5
#   回測 1999~2026:大盤 15.0%/−40%、近 20 年 18.3%/−17%(舊配置 1/8、1/4、5/8:14.5%、17.6%);① 平均 +8.1%(舊 +6.9%),最大浮虧 −5.1%(舊 −4.4%)
R1_NEW = dict(i0=1/5, t0=1/5, c0=3/5, add=1/5, full=3/5)
R1_OLD = dict(i0=1/8, t0=1/4, c0=5/8, add=1/8, full=1/2)
# 2027-01-01 起的轉出:背離也加碼 1/5(dv),破年線把剩下的中華電、現金全部買反1(full=1)。只有獲利的錢這樣做,本金放現金等 ②③
#   回測 2007~2026 共 9 輪:整筆都轉出 近 20 年 18.8%/−18% → 20.8%/−17%;只用獲利買反1 17.9%/−21% → 19.4%/−21%;只有 2014 變差(獲利那筆 −2.4% → −4.9%)
R1_27 = dict(i0=1/5, t0=1/5, c0=3/5, add=1/5, dv=1/5, full=1.0)
R1_27S = pd.Timestamp("2027-01-01")
R1_SWITCH = pd.Timestamp("2026-12-15")      # 這天(含)以後的 6/6 轉出用新配置;之前已執行的循環照舊配置顯示


def r1w(ex=None):
    return R1_27 if ex is None or pd.Timestamp(ex) >= R1_27S else R1_OLD if pd.Timestamp(ex) < R1_SWITCH else R1_NEW


def r1rule(W):
    """加碼規則的一句話(LINE、網頁共用)"""
    return (f"續漲 +5%、出場後第一次廣度背離:各用現金再買反1 {fr_(W['add'])};跌破年線:剩下的中華電和現金全部買反1" if W.get("dv") else
            f"續漲 +5%:現金加碼反1 {fr_(W['add'])};跌破年線:中華電全轉反1、反1 補到合計 {fr_(W['full'])}")


def br_marks(m):
    """年線廣度標記:(回升日, 背離日)。回升 = 上市 <11% 後站上 15%;背離 = 指數創 60 日高但廣度比 120 日高點低 ≥15pp,20 日內只標第一次。另回傳廣度表(c, p)"""
    _bu = [(pd.Timestamp(d), "up") for d in mkbr._sig_days(mkbr._rows(), "tw")]
    _bm2 = pd.read_csv("data/breadth_mk.csv", parse_dates=["Date"]).set_index("Date")
    _t2 = _bm2["tw200t"] + _bm2["otc200t"]; _q2 = (_bm2["tw200a"] + _bm2["otc200a"]) / _t2.where(_t2 > 300) * 100
    _j2 = pd.DataFrame({"c": m["台股收盤價"], "p": _q2}).dropna()
    _h2 = (_j2["c"] >= _j2["c"].rolling(60).max()) & (_j2["p"].rolling(120).max() - _j2["p"] >= 15)
    _ix = list(_j2.index); _bd = []; _lastk = -999
    for _k2, _d2 in enumerate(_ix):
        if _h2.iloc[_k2]:
            if _k2 - _lastk > 20: _bd.append((_d2, "dv"))
            _lastk = _k2
    return _bu, _bd, _j2


def fr_(x):
    from fractions import Fraction
    f = Fraction(x).limit_denominator(8); return f"{f.numerator}/{f.denominator}"
INV_S2 = 0.25         # 跌 25%,或在 −15%~−25% 間收盤站上 MA10 → 反1 賣剩下
INV_OUT = 0.15         # 轉出後收盤乖離第一次跌到 MA220−15% → 反1(00632R)全賣,改中華電、現金各半(2026-11 回測)
# 左側:Z<-2.5 時直接補到 50%;右側先決:Z≤0 或距一年高點跌 20% 或轉出滿 252 個交易日 → 已收完月K KD 金叉全部買回
# 保險 A(移動停損 −20%)2026-11 回測無幫助 → 停用(USE_INS_A=False),只留保險 B
USE_INS_A = False
# 保險 A 或 B 轉出後:一律連 3 天收盤站回 MA220 → 全部買回(不等 KD);回測 2000~今 年化 12.5%、回撤 −46%(原規則 11.3%、−64%)


# 一般股災(2011/2015/2018/2020/2022/2025,剔除 2000/2008):高點=最高收盤,低點=之後的最低價(盤中)
# 平均與標準差每次建置時用完整歷史重算;抓不到資料時用下面的備用值
CRASH_AVG = {"台股": (0.265, 0.052), "那斯達克": (0.252, 0.070), "費半": (0.339, 0.083), "S&P 500": (0.219, 0.069), "道瓊": (0.209, 0.083)}   # 顯示順序固定
CRASH_WIN = [("2011-01-01", "2011-12-31"), ("2015-03-01", "2016-03-31"), ("2018-01-01", "2019-01-31"),
             ("2020-01-01", "2020-06-30"), ("2021-11-01", "2023-03-31"), ("2024-12-01", "2025-06-30")]
CRASH_DD = {}   # 本波跌幅(落底指標共用)
CRASH_SYM = {"道瓊": "%5EDJI", "S&P 500": "%5EGSPC", "那斯達克": "%5EIXIC", "費半": "%5ESOX"}


def yahoo_hl(sym, retries=2, start=946684800, min_len=1000):
    """Yahoo 日線(2000 年起)的最低價與收盤價"""
    import json, time, urllib.request
    for _ in range(retries + 1):
        for host in ("query1", "query2"):
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?period1={start}&period2={int(time.time()) + 86400}&interval=1d"
                r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
                q = r["indicators"]["quote"][0]
                d = pd.DataFrame({"Low": q["low"], "Close": q["close"]}, dtype=float,
                                 index=pd.to_datetime(r["timestamp"], unit="s").normalize())
                d = d[~d.index.duplicated(keep="last")].dropna()
                if len(d) > min_len:
                    try: d = usma.add_latest(d, sym, cols=("Low", "Close"))   # 長區間日線常晚 1 天,用 5 日資料補最新一根
                    except Exception as e: print("補最新日K 失敗", sym, e)
                    return d
            except Exception as e:
                print("Yahoo 抓取失敗", sym, host, e)
        time.sleep(3)
    return None


VOL_RULES = [("VIX", "%5EVIX", 35, 25, None, "S&P 500 恐慌指數:收盤漲破 35 → 回到 25 以下(1990~2026 回測 18 次:S&P 6 個月後 89% 上漲、平均 +10%;台股 79% 上漲、平均 +12%)"),
             ("台指VIX", "VIXTWN", 40, 30, None, "台指選擇權波動率指數(期交所):收盤漲破 40 → 連 2 天回到 30 以下(2016~2026 回測 5 次:台股 60 日後 80% 上漲、平均 +12%;120 日後 100% 上漲、平均 +27%;樣本少)"),
             ("VXN", "%5EVXN", 40, 30, 0.40, "那斯達克波動率:收盤漲破 40 → 回到 30 以下或從高峰回落 40%(2001~2026 回測:台股 6 個月後 92~100% 上漲、平均 +18~21%)")]


RK_KEYS = ["台指VIX", "融資維持率", "跌停潮", "VXN", "週月KD", "年線廣度", "季線廣度", "MAD", "VIX", "融資多跌", "台美週線守低", "台股週線守低", "Z超低", "止跌訊號", "日線守低"]   # 兩張排名表的列順序


def rk_fill(html_, st):
    """把排名表的 @@LS:燈名@@ 換成目前燈號(紅=成立、黃=等待、灰=未成立)"""
    for k_ in RK_KEYS:
        html_ = html_.replace(f"@@LS:{k_}@@", lamp(st.get(k_, "off")))
    return html_


RANK_FULL = ("<div id=rkfull class=rkb style='display:none'><b>🏅 單一燈號準確度排名</b> <small>1999~2026,各燈第一次亮燈進場;格內=上漲機率 / 平均報酬(可左右滑動)</small>"
             "<div class=rkw><table class=rkt id=rktf><tr><th class=rks data-c=0 onclick='rkSort(this)' title='點一下回到原本名次'>#<i>⇅</i></th><th>燈號 <small style='font-weight:400;color:var(--mut)'>(燈=目前狀態)</small></th>"
             + "".join(f"<th class=rks data-c={k} onclick='rkSort(this)' title='點一下排序(由高到低),再點一下反過來'>{t}<i>⇅</i></th>"
                       for k, t in ((2, "次數"), (3, "3 個月後"), (4, "6 個月後"), (5, "12 個月後"), (6, "6 個月內再跌"), (7, "12 個月最差")))
             + "<th>特點</th></tr>"
             + "".join(f"<tr data-r={i + 1}{' class=g' if i < 3 else ''}><td>{['🥇','🥈','🥉','4','5','6','7','8','9','10','11','12','13','14','15'][i]}</td>"
                       + "".join(f"<td>{('@@LS:' + RK_KEYS[i] + '@@') if j == 0 else ''}{x}</td>" for j, x in enumerate(row)) + "</tr>"
                       for i, row in enumerate([
                           ("台指VIX", 5, "80% / +12.3%", "100% / +27.3%", "100% / +60.1%", "−4.4%(60 日)", "—", "台股自己的恐慌指標;2016 起資料,樣本少"),
                           ("融資維持率", 3, "100% / +15.2%", "100% / +25.1%", "100% / +63.4%", "−1.8%", "+22%", "不含ETF;斷頭賣壓出清後回升;2020 起自算,樣本少"),
                           ("跌停潮 <small>(新)</small>", 6, "83% / +12.9%", "100% / +20.6%", "100% / +37.8%", "−3.7%", "+4%", "上市 5 日跌停累積 ≥ 家數 40% 或上櫃 ≥45%;2015 起(漲跌幅 10%)樣本少;計入止跌燈"),
                           ("VXN", 12, "75% / +7.5%", "100% / +20.2%", "100% / +34.2%", "−8.1%", "+3%", "那斯達克恐慌退燒,對科技股為主的台股最準"),
                           ("動態週月 KD 金叉", 6, "67% / +8.4%", "83% / +22.3%", "100% / +30.5%", "−12.2%", "+5%", "中期趨勢轉強;月 KD 慢,買點較晚、樣本少"),
                           ("年線廣度回升 <small>(新)</small>", 8, "88% / +9.8%", "75% / +14.8%", "88% / +30.2%", "−4.4%", "−45%", "上市股票站上年線比例近 60 日曾 <11%,收盤回升站上 15%;2004 起資料,2007/12 亮後 2008 續跌(失敗);門檻 2026/12 由 10% 放寬到 11%(多抓到 2022/11);計入止跌燈"),
                           ("季線廣度 <small>(新)</small>", 9, "67% / +4.9%", "89% / +11.5%", "89% / +27.4%", "−5.7%", "−2%", "上市櫃 9 成股票跌破季線後回升到 25%;2010 起資料,不計入 11 盞"),
                           ("MAD 低檔", 10, "80% / +8.0%", "90% / +14.7%", "80% / +27.1%", "−7.0%", "−47%", "短期最穩、再跌最少;2008/2 失敗"),
                           ("VIX", 15, "73% / +6.0%", "80% / +11.2%", "80% / +19.4%", "−7.1%", "−10%", "穩定,最差不傷,報酬較低"),
                           ("融資多跌 <small>(新)</small>", 9, "67% / +11.6%", "67% / +19.3%", "89% / +25.8%", "−7.0%", "−39%", "大盤跌 ≥20% 且融資跌幅比大盤多 ≥3%(散戶槓桿出清);2001 起,2008/1 失敗;計入止跌燈"),
                           ("台美週線守低 <small>(新)</small>", 28, "68% / +6.4%", "71% / +9.6%", "86% / +19.7%", "−9.6%", "−42%", "台股撐 2 週不破+週收漲,美股三指數也撐住或在年線上;不計入 11 盞"),
                           ("台股週線守低 <small>(新)</small>", 37, "70% / +3.7%", "68% / +5.8%", "78% / +13.4%", "−11.5%", "−48%", "只看台股撐 2 週+週收漲,常再破底;不計入 11 盞"),
                           ("Z 超低站回", 8, "50% / −2.0%", "62% / +2.3%", "75% / +24.8%", "−13.8%", "−23%", "單獨看不準,用來湊燈數"),
                           ("止跌訊號", 13, "46% / +0.3%", "69% / +6.1%", "69% / +16.7%", "−13.3%", "−46%", "單獨看不準,空頭常失敗"),
                           ("日線守低 <small>(新)</small>", 22, "45% / −1.4%", "55% / +5.2%", "68% / +9.7%", "−15.3%", "−48%", "撐 5 天不破就算,太早,約一半再破底;不計入 11 盞")]))
             + "<tr class=rkc><td></td><td>近 20 日 ≥3 盞</td><td>9</td><td>67% / +7.1%</td><td>89% / +16.4%</td><td>100% / +34.8%</td><td>−7.4%</td><td>—</td><td>多燈互相確認,最穩</td></tr>"
             "<tr class=rkfix><td></td><td>隨便一天</td><td>—</td><td>64% / +2.5%</td><td>67% / +5.2%</td><td>69% / +9.4%</td><td>−10.4%</td><td>—</td><td>對照</td></tr></table></div>"
             "<style>.rks{cursor:pointer;user-select:none;white-space:nowrap}.rks i{font-style:normal;color:var(--mut);margin-left:3px;font-size:11px}.rks.up i,.rks.dn i{color:#1a5fb4}.rks:hover{color:#1a5fb4}</style>"
             "<script>function rkSort(th){var t=th.closest('table'),c=+th.dataset.c,dn=!th.classList.contains('dn');"
             "t.querySelectorAll('.rks').forEach(function(h){h.classList.remove('up','dn');h.querySelector('i').textContent='⇅'});th.classList.add(dn?'dn':'up');th.querySelector('i').textContent=(dn!==(c===0))?'▼':'▲';"
             "var rows=[].slice.call(t.rows,1).filter(function(r){return !r.classList.contains('rkc')&&!r.classList.contains('rkfix')}),fix=[].slice.call(t.querySelectorAll('tr.rkc,tr.rkfix'));"
             "function key(r){if(c===0)return[+r.dataset.r,0];var m=r.cells[c].textContent.replace(/−/g,'-').match(/-?[0-9.]+/g);if(!m)return null;return m.length>1?[+m[0],+m[1]]:[+m[0],0]}"
             "rows.sort(function(a,b){var x=key(a),y=key(b);if(x===null)return 1;if(y===null)return -1;var d=(x[0]-y[0])||(x[1]-y[1]);return (dn!==(c===0))?-d:d});"
             "var tb=t.tBodies[0]||t;rows.concat(fix).forEach(function(r){tb.appendChild(r)})}</script></div>")


RANK_HTML = ("<div class=rkb><b>🏅 單一燈號準確度排名</b><br><small>1999~2026,第一次亮燈進場;勝率/平均報酬</small>"
             "<table class=rkt2><tr><th class=rks data-c=0 onclick='rkSort(this)' title='點一下回到原本名次'>#<i>⇅</i></th><th>燈號</th>"
             + "".join(f"<th class=rks data-c={k} onclick='rkSort(this)' title='點一下排序(由高到低),再點一下反過來'>{t}<i>⇅</i></th>" for k, t in ((2, "次"), (3, "6 個月"), (4, "12 個月")))
             + "</tr>"
             + "".join(f"<tr data-r={i + 1}{' class=g' if i < 3 else ''}><td>{['🥇','🥈','🥉','4','5','6','7','8','9','10','11','12','13','14','15'][i]}</td><td>@@LS:{RK_KEYS[i]}@@{n}</td><td>{k}</td><td>{b}</td><td>{c}</td></tr>"
                       for i, (n, k, b, c) in enumerate([
                           ("台指VIX*", 5, "100%/+27%", "100%/+60%"), ("融資維持率*", 3, "100%/+25%", "100%/+63%"), ("跌停潮*", 6, "100%/+21%", "100%/+38%"), ("VXN", 12, "100%/+20%", "100%/+34%"), ("週月KD金叉", 6, "83%/+22%", "100%/+31%"),
                           ("年線廣度回升*", 8, "75%/+15%", "88%/+30%"), ("季線廣度*", 9, "89%/+12%", "89%/+27%"), ("MAD 低檔", 10, "90%/+15%", "80%/+27%"), ("VIX", 15, "80%/+11%", "80%/+19%"), ("融資多跌*", 9, "67%/+19%", "89%/+26%"),
                           ("台美週線守低", 28, "71%/+10%", "86%/+20%"), ("台股週線守低", 37, "68%/+6%", "78%/+13%"),
                           ("Z 超低站回", 8, "62%/+2%", "75%/+25%"), ("止跌訊號", 13, "69%/+6%", "69%/+17%"), ("日線守低", 22, "55%/+5%", "68%/+10%")]))
             + "<tr class=rkfix><td></td><td>隨便一天</td><td>—</td><td>67%/+5%</td><td>69%/+9%</td></tr></table><small style='color:var(--mut)'>*台指VIX 2016 起;融資維持率 2020 起只有 3 次;跌停潮 2015 起;年線廣度 2004 起;季線廣度 2010 起;融資多跌 2001 起;樣本少。季線廣度與守低不計入 11 盞燈</small>"
             "<button type=button class=rkbtn onclick=\"var f=document.getElementById('rkfull'),o=f.style.display=='none';f.style.display=o?'block':'none';this.textContent=o?'▲ 收起完整版':'▼ 看完整版(3 個月、再跌、最差、特點)';if(o)f.scrollIntoView({behavior:'smooth',block:'nearest'})\">▼ 看完整版(3 個月、再跌、最差、特點)</button></div>")


def lamp(st):
    """燈號:on=成立(紅燈亮)、wait=條件部分成立/等待中(黃燈)、off=未成立(灰)"""
    return {"on": "<span class='lmp on' title='成立'></span>", "wait": "<span class='lmp wait' title='部分成立/等待中'></span>"}.get(st, "<span class='lmp off' title='未成立'></span>")


LAMPS = []   # 本次建置各燈狀態(落底框標題統計用)
VOLH = {}    # VIX/VXN 各自的 html 與狀態
VOLSIG = {}  # VIX/VXN 最近一次止跌訊號日期


def vol_latest(sym):
    """VIX/VXN 最新收盤:Yahoo 日線常晚 1~2 天,改用 Yahoo 即時報價(meta)與 Cboe 延遲報價補最新一筆。回傳 [(日期, 收盤), ...]"""
    import json, urllib.request
    out = []
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"
        mt = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))["chart"]["result"][0]["meta"]
        if mt.get("regularMarketPrice") and mt.get("regularMarketTime"):
            out.append((pd.Timestamp(mt["regularMarketTime"], unit="s").tz_localize("UTC").tz_convert("America/New_York").normalize().tz_localize(None), float(mt["regularMarketPrice"])))
    except Exception as e:
        print("Yahoo 即時報價失敗", sym, e)
    try:
        cb = {"%5EVIX": "_VIX", "%5EVXN": "_VXN"}.get(sym)
        if cb:
            js = json.load(urllib.request.urlopen(urllib.request.Request(f"https://cdn.cboe.com/api/global/delayed_quotes/quotes/{cb}.json",
                                                                         headers={"User-Agent": "Mozilla/5.0"}), timeout=20))
            dt, px = js.get("timestamp") or js.get("data", {}).get("last_trade_time"), js.get("data", {}).get("current_price")
            if dt and px:
                out.append((pd.Timestamp(dt).normalize().tz_localize(None) if pd.Timestamp(dt).tzinfo is None else pd.Timestamp(dt).tz_convert("America/New_York").normalize().tz_localize(None), float(px)))
    except Exception as e:
        print("Cboe 報價失敗", sym, e)
    return out


def vixtwn_hist():
    """期交所台指 VIX:近 4 個月每日收盤(收盤前 1 分鐘平均);濾掉單日異常值(與前後兩天都差 40% 以上)"""
    import urllib.request
    rows = {}
    now = datetime.now(TPE)
    for k in range(4, -1, -1):
        y, mo = now.year, now.month - k
        while mo <= 0: y, mo = y - 1, mo + 12
        try:
            url = f"https://www.taifex.com.tw/file/taifex/Dailydownload/vix/log2data/{y}{mo:02d}new.txt"
            import tfx; txt = tfx.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read().decode("big5", "ignore")
            for ln in txt.splitlines():
                f = [x for x in ln.split("\t") if x.strip()]
                if len(f) >= 3 and f[0].isdigit() and len(f[0]) == 8:
                    rows[pd.Timestamp(f[0])] = float(f[-1])
        except Exception as e:
            print("台指VIX 抓取失敗", y, mo, e)
    if len(rows) < 20: return None
    v = pd.Series(rows).sort_index()
    bad = (v < v.shift(1) * 0.6) & (v < v.shift(-1) * 0.6) | (v > v.shift(1) * 1.6) & (v > v.shift(-1) * 1.6)
    v = v[~bad]
    return pd.DataFrame({"Low": v, "Close": v})


VIXTW_F = "data/vixtwn_last.json"      # 台指 VIX 最後一次抓到的狀態;期交所連不上時沿用並寫明「無法判斷」
VIXTW_OLD = False


def vixtwn_stale(tip):
    """期交所抓不到 → 顯示最後的數字,說明這盞燈現在無法判斷(已成立過的日期照算);沒有存檔回空字串"""
    global VIXTW_OLD
    VIXTW_OLD = True
    try: o = json.load(open(VIXTW_F, encoding="utf-8"))
    except Exception: o = None
    if not o: return f"<div class=stp style='margin-top:4px;border-color:#e6c84f;background:var(--yl)' title='{tip}'>{lamp('off')}<b>😱 台指VIX</b> <b style='color:#b35300'>期交所暫時連不上,這盞燈無法判斷</b></div>"
    md = lambda x: f"{pd.Timestamp(x):%m/%d}"
    sig = pd.Timestamp(o["sig"]) if o.get("sig") else None; on = o["st"] == "on" and (datetime.now() - sig).days <= 90
    VOLSIG["台指VIX"] = sig; VOLH["台指VIX"] = ("", "on" if on else "wait"); LAMPS.append("on" if on else "wait")
    t = (f"<b style='color:#d9534f'>✔ {md(sig)} 止跌訊號成立</b>;" if on else f"高峰 {o['pk']:.1f}({md(o['pkd'])}),還要連 2 天降到 {o['tgt']:.0f} 以下才亮;" if o["st"] == "wait" else "")
    return (f"<div class=stp style='margin-top:4px;border-color:#e6c84f;background:var(--yl)' title='{tip}'>{lamp('on' if on else 'wait')}<b>😱 台指VIX</b> {t}最後資料 <b>{o['px']:.1f}</b>({md(o['d'])})"
            f"<small style='display:block;color:#b35300;font-weight:700'>期交所暫時連不上,{md(o['d'])} 之後無法判斷(沒亮不代表沒成立),恢復後會自動補上</small></div>")


def vol_html():
    """VIX / VXN 恐慌退燒燈:漲破門檻 → 回落到目標即止跌訊號(失敗例:2022 升息空頭)"""
    import time
    out = []
    for nm, sym, X, Y, P, tip in VOL_RULES:
        try:
            d = vixtwn_hist() if sym == "VIXTWN" else yahoo_hl(sym, retries=1, start=int(time.time()) - 2 * 365 * 86400, min_len=200)
            if d is None:
                if sym == "VIXTWN": out.append(vixtwn_stale(tip))
                continue
            for _dt, _px in ([] if sym == "VIXTWN" else sorted(vol_latest(sym))):          # 補上日線還沒出現的最新收盤
                if _dt > d.index[-1] and _dt.weekday() < 5:
                    d.loc[_dt] = [_px, _px]
                elif _dt == d.index[-1]:
                    d.loc[_dt, "Close"] = _px
            d = d.sort_index()
            v = d.Close; armed = False; pk = 0.0; pkd = None; sig = None; last = -999
            for i in range(len(v)):
                x = float(v.iloc[i])
                if not armed and x > X and i - last > 20: armed, pk, pkd, sig = True, x, v.index[i], None
                if armed:
                    if x > pk: pk, pkd = x, v.index[i]
                    tgt = max(Y, pk * (1 - P)) if P else Y
                    _ok2 = sym != "VIXTWN" or (i > 0 and float(v.iloc[i - 1]) <= tgt)   # 台指VIX 要連 2 天(防期交所單日異常值)
                    if x <= tgt and _ok2: armed = False; last = i; sig = (v.index[i], x, pk, pkd)
            VOLSIG[nm] = sig[0] if sig is not None else None
            now, nd = float(v.iloc[-1]), v.index[-1]
            if armed:
                st_ = "wait"
                tgt = max(Y, pk * (1 - P)) if P else Y
                txt = (f"已漲破 {X}(高峰 {pk:.1f}・{pkd:%m/%d})→ 收盤 ≤ <b>{tgt:.1f}</b> 即止跌訊號;目前 <b>{now:.1f}</b>({nd:%m/%d})"
                       f"<small style='color:var(--mut)'>(還差 {now - tgt:+.1f})</small>")
                bg, bc = "var(--yl)", "#e6c84f"
            elif sig is not None and (nd - sig[0]).days <= 90:
                st_ = "on"
                txt = f"<b style='color:#d9534f'>✔ {sig[0]:%m/%d} 止跌訊號成立</b>(高峰 {sig[2]:.1f} → {sig[1]:.1f});目前 {now:.1f}({nd:%m/%d})"
                bg, bc = "#fde2e1", "#d9534f"
            else:
                st_ = "off"
                txt = f"目前 {now:.1f}({nd:%m/%d})・近期未漲破 {X}(恐慌不足,不算訊號)"
                bg, bc = "var(--bg)", "#ccd"
            out.append(f"<div class=stp style='margin-top:4px;border-color:{bc};background:{bg}' title='{tip}'>{lamp(st_)}<b>😱 {nm}</b> {txt}</div>"); LAMPS.append(st_); VOLH[nm] = (out[-1], st_)
            if sym == "VIXTWN": json.dump(dict(d=f"{nd:%Y-%m-%d}", px=round(now, 1), pk=round(pk, 1), pkd=f"{pkd:%Y-%m-%d}" if pkd is not None else None, tgt=float(Y), st=st_, sig=f"{sig[0]:%Y-%m-%d}" if sig is not None else None), open(VIXTW_F, "w", encoding="utf-8"))
        except Exception as e:
            print("波動率燈失敗", nm, e)
    return "".join(out)


VTS = {}   # VIX 期限結構(VIX ÷ VIX3M)卡片 html


def vts_html():
    """VIX 期限結構:VIX(30 天)÷ VIX3M(3 個月)。< 1 = 正價差(平穩,常態);> 1 = 逆價差(短期恐慌大於長期,急跌中)。
    只當觀察,不計入止跌燈;回測在 GitHub 上用 Yahoo 2007 起資料即時計算"""
    try:
        st = int(pd.Timestamp("2007-01-01").timestamp())
        a = yahoo_hl("%5EVIX", retries=1, start=st, min_len=500); b = yahoo_hl("%5EVIX3M", retries=1, start=st, min_len=500)
        g = yahoo_hl("%5EGSPC", retries=1, start=st, min_len=500)
        if a is None or b is None: return ""
        r = (a.Close / b.Close).dropna(); r = r[r.index >= b.index[0]]
        now, nd = float(r.iloc[-1]), r.index[-1]; v1, v3 = float(a.Close.loc[nd]), float(b.Close.loc[nd])
        # 回測:比值由 < 1 轉 > 1(前 20 日都 < 1)→ S&P 60 日後;回落 < 1(恐慌結束)→ S&P 60 日後
        ev_up, ev_dn = [], []; above = False; last = -99
        rv = r.to_numpy()
        for i in range(1, len(rv)):
            if not above and rv[i] > 1 and (rv[max(0, i - 20):i] < 1).all(): above = True; ev_up.append(r.index[i])
            elif above and rv[i] < 0.95: above = False; ev_dn.append(r.index[i])
        def fwd(evs, n=60):
            out = []
            if g is None: return out
            gc = g.Close
            for d_ in evs:
                k = gc.index.searchsorted(d_)
                if k + n < len(gc): out.append(float(gc.iloc[k + n] / gc.iloc[k] - 1))
            return out
        fu, fd = fwd(ev_up), fwd(ev_dn)
        stat = ""
        if len(fu) >= 3 and len(fd) >= 3:
            stat = (f"<small style='display:block;color:var(--mut)'>2007 起回測(S&P 60 日後):轉逆價差 {len(fu)} 次 → 平均 {np.mean(fu):+.1%}、上漲 {np.mean(np.array(fu) > 0):.0%};"
                    f"回落 0.95 以下(恐慌結束){len(fd)} 次 → 平均 {np.mean(fd):+.1%}、上漲 {np.mean(np.array(fd) > 0):.0%}</small>")
        if now > 1:
            tag, bg, bc = "<b style='color:#d9534f'>逆價差・短期恐慌</b>", "#fde2e1", "#d9534f"
        elif now > 0.9:
            tag, bg, bc = "<b style='color:#c98a00'>接近 1・警戒</b>", "var(--yl)", "#e6c84f"
        else:
            tag, bg, bc = "<b style='color:#2e9e5b'>正價差・平穩</b>", "var(--bg)", "#ccd"
        y1 = r[r.index >= nd - pd.Timedelta(days=365)]
        W, H, lo, hi = 260, 46, min(0.7, float(y1.min())), max(1.15, float(y1.max()))
        X = lambda i: 2 + i * (W - 4) / max(1, len(y1) - 1); Y = lambda v: 3 + (hi - v) / (hi - lo) * (H - 6)
        pts = " ".join(f"{X(i):.1f},{Y(float(v)):.1f}" for i, v in enumerate(y1))
        reds = "".join(f"<rect x='{X(i) - 0.8:.1f}' y='2' width='1.6' height='{H - 4}' fill='#d9534f' opacity='.18'/>" for i, v in enumerate(y1) if v > 1)
        _v1s, _v3s = a.Close.reindex(y1.index), b.Close.reindex(y1.index); _gs = g.Close.reindex(y1.index).ffill() if g is not None else None
        _lab = [f"{d_:%Y/%m/%d}\nVIX÷VIX3M {float(v_):.2f}" + (" 逆價差" if v_ > 1 else "") + f"\nVIX {float(_v1s.iloc[i]):.1f}|VIX3M {float(_v3s.iloc[i]):.1f}"
                + (f"\nS&P 500 {float(_gs.iloc[i]):,.0f}" if _gs is not None and _gs.iloc[i] == _gs.iloc[i] else "") for i, (d_, v_) in enumerate(y1.items())]
        svg = (f"<svg{hv(2, W - 2, W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px'>{reds}"
               f"<line x1='2' x2='{W - 2}' y1='{Y(1):.1f}' y2='{Y(1):.1f}' stroke='#d9534f' stroke-dasharray='3 2' stroke-width='.8'/>"
               f"<text x='{W - 3}' y='{Y(1) - 2:.1f}' font-size='7.5' fill='#d9534f' text-anchor='end'>1.0</text>"
               f"<polyline points='{pts}' fill='none' stroke='#1a5fb4' stroke-width='1.2'/>"
               f"<text x='2' y='{H - 1}' font-size='7' fill='#888'>{y1.index[0]:%y/%m}</text><text x='{W - 2}' y='{H - 1}' font-size='7' fill='#888' text-anchor='end'>{nd:%m/%d}</text></svg>")
        spx = (g.Close.reindex(y1.index).ffill() if g is not None else None)
        v1s, v3s = a.Close.reindex(y1.index), b.Close.reindex(y1.index)
        sp_svg = ""; big = ""
        if spx is not None and spx.notna().sum() > 50:
            sv = spx.ffill().bfill(); slo, shi = float(sv.min()), float(sv.max())
            H2 = 46; YS = lambda v: 3 + (shi - v) / (shi - slo) * (H2 - 6)
            sp_svg = (f"<svg{hv(2, W - 2, W, _lab)} viewBox='0 0 {W} {H2}' width='100%' style='display:block;max-width:{W}px;margin-top:3px'>{reds}"
                      f"<polyline points='{' '.join(f'{X(i):.1f},{YS(float(v)):.1f}' for i, v in enumerate(sv))}' fill='none' stroke='#2e7d32' stroke-width='1.2'/>"
                      f"<text x='2' y='9' font-size='7.5' fill='#2e7d32'>S&amp;P 500 {float(sv.iloc[-1]):,.0f}({float(sv.iloc[-1]) / float(sv.iloc[0]) - 1:+.1%},1 年)</text>"
                      f"<text x='{W - 2}' y='9' font-size='7' fill='#888' text-anchor='end'>高 {shi:,.0f}</text></svg>")
            # 放大圖(互動):2007 起全部資料(週資料),下方移軸;上 = S&P 500,下 = VIX÷VIX3M(紅底 = 逆價差)
            nq = None
            wv = pd.DataFrame({"r": r, "v": a.Close.reindex(r.index), "v3": b.Close.reindex(r.index), "s": g.Close.reindex(r.index).ffill(),
                               "n": (nq.Close.reindex(r.index).ffill() if nq is not None else np.nan)})
            wv = wv.resample("W-FRI").agg({"r": "max", "v": "last", "v3": "last", "s": "last", "n": "last"}).dropna(subset=["r", "s"])
            wv["rl"] = (a.Close / b.Close).resample("W-FRI").last().reindex(wv.index)
            # ▲ 買點:比值曾破 +2σ(極度恐慌)後,第一次跌回 +1σ 以下的那一週(週資料回測:台股 6 個月 75% / +7.0%,隨便一週 71% / +6.0%)
            _bs = []; _arm = False; _m2, _m1 = float(r.mean() + 2 * r.std()), float(r.mean() + r.std())
            _rl = wv.rl.fillna(wv.r).to_numpy(); _rx = wv.r.to_numpy()
            for _i in range(len(wv)):
                if _rx[_i] > _m2: _arm = True
                elif _arm and _rl[_i] < _m1: _bs.append(_i); _arm = False
            # ▲ 買回點(另一色):比值曾 > 1.0(逆價差,減碼)後,第一次收在 0.95 以下的那一週(恐慌結束)
            _bb = []; _arm = False
            for _i in range(len(wv)):
                if _rx[_i] > 1.0: _arm = True
                elif _arm and _rl[_i] < 0.95: _bb.append(_i); _arm = False
            # ★ 台美共振買點 = VIX 恐慌退燒(上面兩種 ▲ 任一)+ 台股上市年線廣度近 20 個交易日最低 < 20%;4 週內只算一次
            try:
                _bm = pd.read_csv("data/breadth_mk.csv", parse_dates=["Date"]).set_index("Date")
                _bq = (_bm["tw200a"] / _bm["tw200t"] * 100).where(_bm["tw200t"] > 300).dropna()
            except Exception:
                _bq = pd.Series(dtype=float)
            def _qmin(e_):
                s_ = _bq[_bq.index <= e_].iloc[-20:]
                return float(s_.min()) if len(s_) else np.nan
            _bc = []
            for _i in sorted(set(_bs) | set(_bb)):
                if _qmin(wv.index[_i]) < 20 and (not _bc or (wv.index[_i] - wv.index[_bc[-1]]).days > 28): _bc.append(_i)
            VTS["bc"] = [wv.index[_i] for _i in _bc]; VTS["bq"] = _bq
            VTS["vlast"] = wv.index[max(set(_bs) | set(_bb))] if (_bs or _bb) else None
            VJ = json.dumps({"d": [f"{x:%Y/%m/%d}" for x in wv.index], "r": [round(float(x), 3) for x in wv.rl.fillna(wv.r)], "x": [round(float(x), 3) for x in wv.r],
                             "v": [round(float(x), 1) if x == x else None for x in wv.v], "v3": [round(float(x), 1) if x == x else None for x in wv.v3],
                             "s": [round(float(x), 0) for x in wv.s], "n": [round(float(x), 0) if x == x else None for x in wv.n],
                             "m": round(float(r.mean()), 4), "sd": round(float(r.std()), 4), "bc": _bc, "bq": [round(_qmin(x), 1) for x in wv.index[_bc]] if _bc else []}).replace("</", "<\\/")
            big = ("<div id=vtm onclick=\"if(event.target===this)this.style.display='none'\"><div class=fiw>"
                   "<div class=fih><b>📐 VIX 期限結構 + S&amp;P 500(2007 起・週資料)</b><span class=vtb>"
                   + "".join(f"<button type=button data-y='{y_}'>{t_}</button>" for y_, t_ in ((1, "1 年"), (3, "3 年"), (5, "5 年"), (10, "10 年"), (0, "全部")))
                   + "</span><button type=button class=fix onclick=\"document.getElementById('vtm').style.display='none'\">✕</button></div>"
                   "<div class=fic><svg id=vtsv viewBox='0 0 1000 520' width='100%' style='display:block;touch-action:pan-y'></svg><div id=vttp class=fitp></div></div>"
                   "<div class=fio><svg id=vtov viewBox='0 0 1000 54' width='100%' preserveAspectRatio='none' style='display:block'></svg>"
                   "<input type=range id=vta min=0 step=1><input type=range id=vtb2 min=0 step=1></div>"
                   "<small style='color:var(--mut)'>拖曳下方移軸兩端調整區間長短;<b>按住圖或下方藍框左右拖曳可平移</b>(手機用手指)(或按上方 1 年 ~ 全部);滑鼠移到圖上(手機點)看數值;按 ✕、空白處或 Esc 關閉。紅底 = 該週 VIX ÷ VIX3M 曾 > 1(逆價差)</small></div></div>"
                   "<style>#vtm{display:none;position:fixed;inset:0;z-index:10001;background:rgba(0,0,0,.45);align-items:center;justify-content:center}"
                   "#vtm .fiw{background:var(--card,#fff);color:var(--fg,#222);width:min(1100px,97vw);max-height:96vh;overflow:auto;border-radius:10px;padding:10px 14px}"
                   "#vtm .fih{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px}#vtm .vtb button{font-size:12px;margin-right:3px;padding:2px 8px;border:1px solid #bbb;border-radius:5px;background:var(--bg,#f4f6f8);cursor:pointer}"
                   "#vtm .vtb button.on{background:#1a5fb4;color:#fff;border-color:#1a5fb4}#vtm .fix{margin-left:auto;border:1px solid #aaa;border-radius:5px;background:none;cursor:pointer;font-size:14px}"
                   "#vtm .fic{position:relative}#vtm .fitp{position:absolute;display:none;pointer-events:none;background:var(--card,#fff);border:1px solid #bbb;border-radius:6px;padding:4px 8px;font-size:12px;line-height:1.5;box-shadow:0 2px 6px rgba(0,0,0,.15);white-space:nowrap}"
                   "#vtm .fio{position:relative;height:54px;margin:4px 0 6px;border:1px solid #ddd;border-radius:4px}"
                   "#vtm .fio input{position:absolute;left:0;top:0;width:100%;height:54px;margin:0;-webkit-appearance:none;appearance:none;background:none;pointer-events:none}"
                   "#vtm .fio input::-webkit-slider-thumb{-webkit-appearance:none;width:14px;height:54px;background:#1a5fb4;opacity:.8;border-radius:3px;pointer-events:auto;cursor:ew-resize}"
                   "#vtm .fio input::-moz-range-thumb{width:14px;height:54px;background:#1a5fb4;opacity:.8;border-radius:3px;pointer-events:auto;cursor:ew-resize;border:0}"
                   "#vtm .fio input::-webkit-slider-runnable-track{background:none}#vtm .fio input::-moz-range-track{background:none}</style>"
                   "<script>(function(){var D=" + VJ + ",N=D.d.length,A=Math.max(0,N-1-260),B=N-1;"
                   "var sv=document.getElementById('vtsv'),ov=document.getElementById('vtov'),ia=document.getElementById('vta'),ib=document.getElementById('vtb2'),tp=document.getElementById('vttp');"
                   "ia.max=ib.max=N-1;var L=78,R=930,T1=30,H1=260,T2=340,H2=160;function f0(x){return Math.round(x).toLocaleString()}"
                   "function draw(){var n=B-A+1,X=function(i){return L+(i-A)*(R-L)/Math.max(1,n-1)};var sl=1e18,sh=0,nl=1e18,nh=0,rl=Math.min(.75,D.m-2.3*D.sd),rh=Math.max(1.15,D.m+2.3*D.sd);"
                   "for(var i=A;i<=B;i++){sl=Math.min(sl,D.s[i]);sh=Math.max(sh,D.s[i]);if(D.n[i]){nl=Math.min(nl,D.n[i]);nh=Math.max(nh,D.n[i])}rl=Math.min(rl,D.r[i]);rh=Math.max(rh,D.x[i])}"
                   "sl*=.97;sh*=1.02;nl*=.97;nh*=1.02;var Y1=function(v){return T1+(Math.log(sh)-Math.log(v))/(Math.log(sh)-Math.log(sl))*H1},YN=function(v){return T1+(Math.log(nh)-Math.log(v))/(Math.log(nh)-Math.log(nl))*H1},Y2=function(v){return T2+(rh-v)/(rh-rl)*H2};"
                   "var o=\"<text x='\"+L+\"' y='20' font-size='15' font-weight='700' fill='#2e7d32'>S&amp;P 500</text><text x='\"+L+\"' y='\"+(T2-10)+\"' font-size='15' font-weight='700' fill='#1a5fb4'>VIX ÷ VIX3M(> 1 = 逆價差・短期恐慌)</text>\";"
                   "for(var i=A;i<=B;i++)if(D.x[i]>1){var x=X(i),w=Math.max(1.5,(R-L)/Math.max(1,n-1));o+=\"<rect x='\"+(x-w/2)+\"' y='\"+T1+\"' width='\"+w+\"' height='\"+(T2+H2-T1)+\"' fill='#d9534f' opacity='.12'/>\"}"
                   "for(var k=0;k<5;k++){var v=sl*Math.pow(sh/sl,k/4),y=Y1(v);o+=\"<line x1='\"+L+\"' x2='\"+R+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#eee'/><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' font-size='12' text-anchor='end' fill='#888'>\"+f0(v)+\"</text>\"}"
                   "[[-2,'#2e9e5b','−2σ'],[-1,'#7fbf8f','−1σ'],[0,'#999','平均'],[1,'#e6a23c','+1σ'],[2,'#d9534f','+2σ']].forEach(function(q){var t=D.m+q[0]*D.sd,y=Y2(t);o+=\"<line x1='\"+L+\"' x2='\"+R+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='\"+q[1]+\"' stroke-dasharray='\"+(q[0]==0?'2 3':'6 3')+\"' stroke-width='1'/><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' font-size='11' text-anchor='end' fill='\"+q[1]+\"'>\"+q[2]+\" \"+t.toFixed(2)+\"</text>\"});"
                   "(function(){var y=Y2(1);o+=\"<line x1='\"+L+\"' x2='\"+R+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#d9534f' stroke-width='.6' opacity='.5'/><text x='\"+(R-2)+\"' y='\"+(y-3)+\"' font-size='10' text-anchor='end' fill='#d9534f' opacity='.7'>1.0 逆價差</text>\"})();"
                   "function pl_(a,f,c,w){var s='';for(var i=A;i<=B;i++)if(a[i])s+=X(i).toFixed(1)+','+f(a[i]).toFixed(1)+' ';return \"<polyline points='\"+s+\"' fill='none' stroke='\"+c+\"' stroke-width='\"+w+\"'/>\"}"
                   "o+=pl_(D.s,Y1,'#2e7d32',1.9)+pl_(D.r,Y2,'#1a5fb4',1.8);"
                   "(D.bc||[]).forEach(function(i,k){if(i<A||i>B)return;var x=X(i),y=Y1(D.s[i])+7;o+=\"<path d='M\"+x+\",\"+y+\" l8,15 l-16,0 z' fill='#e60000' stroke='#fff' stroke-width='1'><title>\"+D.d[i]+\" 週 台美共振買點:VIX 恐慌退燒 + 台股年線廣度近 20 日最低 \"+D.bq[k]+\"%</title></path>\";o+=\"<text x='\"+x+\"' y='\"+(y+28)+\"' font-size='11' font-weight='700' text-anchor='middle' fill='#e60000'>\"+D.d[i].slice(2,7)+\"</text>\";"
                   "var y2=Y2(D.r[i]);o+=\"<circle cx='\"+x+\"' cy='\"+y2+\"' r='4.5' fill='#e60000'/>\"});"
                   "o+=\"<text x='\"+R+\"' y='20' font-size='12.5' text-anchor='end' font-weight='700' fill='#e60000'>▲ 台美共振買點 = VIX 恐慌退燒 + 台股年線廣度近 20 日 < 20%(2007 起 18 次:台股 6 個月 +14.4%、勝率 81%,12 個月 +27.9%、88%)</text>\";"
                   "o+=\"<text x='\"+(R+6)+\"' y='\"+(Y1(D.s[B])+4)+\"' font-size='13' font-weight='700' fill='#2e7d32'>\"+f0(D.s[B])+\"</text><text x='\"+(R+6)+\"' y='\"+(Y2(D.r[B])+4)+\"' font-size='13' font-weight='700' fill='#1a5fb4'>\"+D.r[B].toFixed(2)+\"</text>\";"
                   ""
                   "var st=Math.max(1,Math.round(n/7));for(var i=A;i<=B;i+=st)o+=\"<text x='\"+X(i)+\"' y='514' font-size='12' text-anchor='middle' fill='#888'>\"+(n>420?D.d[i].slice(0,4):D.d[i].slice(2,7))+\"</text>\";"
                   "o+=\"<line id=vthl x1='0' x2='0' y1='\"+T1+\"' y2='\"+(T2+H2)+\"' stroke='#888' stroke-dasharray='3 3' style='display:none'/>\";sv.innerHTML=o;sv._X=X;"
                   "var m=ov.querySelector('#vtwin');if(m){var x0=A/(N-1)*1000,x1=B/(N-1)*1000;m.setAttribute('x',x0);m.setAttribute('width',Math.max(2,x1-x0))}"
                   "ia.value=A;ib.value=B;document.querySelectorAll('#vtm .vtb button').forEach(function(b){b.classList.remove('on')})}"
                   "(function(){var lo=1e18,hi=0;D.s.forEach(function(v){lo=Math.min(lo,v);hi=Math.max(hi,v)});var s='',rr='';for(var i=0;i<N;i++){var x=(i/(N-1)*1000);s+=x.toFixed(1)+','+(4+(Math.log(hi)-Math.log(D.s[i]))/(Math.log(hi)-Math.log(lo))*46).toFixed(1)+' ';if(D.x[i]>1)rr+=\"<rect x='\"+x.toFixed(1)+\"' y='0' width='1.2' height='54' fill='#d9534f' opacity='.25'/>\"}"
                   "ov.innerHTML=rr+\"<rect id=vtwin y='0' height='54' fill='#1a5fb4' opacity='.12'/><polyline points='\"+s+\"' fill='none' stroke='#555' stroke-width='1'/>\"})();"
                   "function setr(){var a=+ia.value,b=+ib.value;if(a>b-8){if(this===ia)a=b-8;else b=a+8}A=Math.max(0,a);B=Math.min(N-1,b);draw()}"
                   "ia.addEventListener('input',setr);ib.addEventListener('input',setr);"
                   "document.querySelectorAll('#vtm .vtb button').forEach(function(bt){bt.addEventListener('click',function(){var y=+bt.dataset.y;B=N-1;A=y?Math.max(0,N-1-y*52):0;draw();bt.classList.add('on')})});"
                   "function hov(e){var r=sv.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*1000;var n=B-A+1,i=Math.round(A+(vx-L)/(R-L)*(n-1));if(i<A||i>B){tp.style.display='none';return}"
                   "var x=sv._X(i),hl=document.getElementById('vthl');hl.setAttribute('x1',x);hl.setAttribute('x2',x);hl.style.display='';"
                   "tp.innerHTML='<b>'+D.d[i]+' 週</b>・S&amp;P 500 '+f0(D.s[i])+'<br>VIX÷VIX3M '+D.r[i].toFixed(2)+'('+((D.r[i]-D.m)/D.sd>=0?'+':'')+((D.r[i]-D.m)/D.sd).toFixed(1)+'σ)'+(D.x[i]>1?'(本週最高 '+D.x[i].toFixed(2)+',逆價差)':'')+(D.v[i]?'|VIX '+D.v[i]+'|VIX3M '+D.v3[i]:'');"
                   "tp.style.display='block';var px=(x/1000)*r.width;tp.style.left=Math.min(r.width-tp.offsetWidth-4,Math.max(4,px+12))+'px';tp.style.top='6px'}"
                   "sv.addEventListener('pointermove',hov);sv.addEventListener('pointerdown',hov);sv.addEventListener('pointerleave',function(){tp.style.display='none';var hl=document.getElementById('vthl');if(hl)hl.style.display='none'});"
                   "document.addEventListener('keydown',function(e){if(e.key==='Escape'){var m=document.getElementById('vtm');if(m)m.style.display='none'}});"
                   "window.vtOpen=function(){var m=document.getElementById('vtm');if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';draw();document.querySelector('#vtm .vtb button[data-y=\"5\"]').classList.add('on')};"
                   "(function(){var fio=ov.parentNode,dr=null;fio.style.touchAction='none';fio.style.cursor='grab';function vx(e){var r=fio.getBoundingClientRect();return (e.clientX-r.left)/r.width*(N-1)}fio.addEventListener('pointerdown',function(e){if(e.target.tagName==='INPUT')return;var i=vx(e),w=B-A;if(i<A||i>B){A=Math.round(Math.max(0,Math.min(N-1-w,i-w/2)));B=A+w;draw()}dr={x:i,a:A,b:B};try{fio.setPointerCapture(e.pointerId)}catch(_){}fio.style.cursor='grabbing';e.preventDefault()});fio.addEventListener('pointermove',function(e){if(!dr)return;var w=dr.b-dr.a,a=Math.max(0,Math.min(N-1-w,dr.a+Math.round(vx(e)-dr.x)));if(a!==A){A=a;B=a+w;draw()}});['pointerup','pointercancel'].forEach(function(t){fio.addEventListener(t,function(){dr=null;fio.style.cursor='grab'})});var dm=null;sv.style.touchAction='pan-y';sv.style.cursor='grab';sv.addEventListener('pointerdown',function(e){dm={x:e.clientX,a:A,b:B,mv:false};if(e.pointerType==='mouse')e.preventDefault()});sv.addEventListener('pointermove',function(e){if(!dm||(e.pointerType==='mouse'&&!(e.buttons&1)))return;var r=sv.getBoundingClientRect(),n=dm.b-dm.a;if(Math.abs(e.clientX-dm.x)>4)dm.mv=true;if(!dm.mv)return;sv.style.cursor='grabbing';var d=-Math.round((e.clientX-dm.x)/r.width*1000/(R-L)*n),a=Math.max(0,Math.min(N-1-n,dm.a+d));if(a!==A){A=a;B=a+n;draw()}});window.addEventListener('pointerup',function(){dm=null;sv.style.cursor='grab'})})();"
                   "A=Math.max(0,N-1-5*52)})();</script>")
        tip = ("VIX = S&P 500 未來 30 天預期波動;VIX3M = 未來 3 個月。平常 VIX < VIX3M(比值 < 1,正價差,VIX 期貨遠月較貴);"
               "急跌時短期恐慌飆高,比值 > 1(逆價差)。只當觀察,不計入止跌燈。VXX 等 VIX 期貨 ETN 在正價差時因轉倉長期下跌")
        # 進出參考(回測規則:比值 > 1.0 台股減碼、回落 < 0.95 買回;2007~2026 台股年化 13.6%、最大回撤 −37%,一直持有 9.1%、−58%)
        # ★ 台美共振買點狀態(卡片標籤 + 燈號列徽章):最近一次在 20 個交易日內 = 成立,紅底白字
        _bcl = VTS.get("bc") or []; _bqs = VTS.get("bq", pd.Series(dtype=float))
        try:
            _q20 = float(_bqs.iloc[-20:].min()); _qnow = float(_bqs.iloc[-1])
        except Exception:
            _q20 = _qnow = float("nan")
        _vl = VTS.get("vlast")
        _bdays = None
        if _bcl:
            _tix = tx_idx = (_bqs.index if len(_bqs) else r.index)
            _bdays = int((_tix > _bcl[-1]).sum())
        _on = _bdays is not None and _bdays <= 20
        _tip = ("台美共振買點 = VIX 恐慌退燒(VIX÷VIX3M 破 +2σ 後跌回 +1σ 以下,或 > 1.0 後回落 0.95 以下)"
                "+ 台股上市年線廣度近 20 個交易日最低 < 20%。回測 2007 起 18 次:台股 3 個月 +7.3%(81%)、6 個月 +14.4%(81%)、12 個月 +27.9%(88%),"
                "之後 6 個月內平均最深 −7.3%(隨便一天:6 個月 +5.1%、68%,最深 −8.7%)。樣本少,當參考")
        if _on:
            _btxt = f"▲ 台美共振買點 {_bcl[-1]:%m/%d}・VIX 恐慌退燒 + 台股廣度 {_qnow:.1f}%"
        else:
            _btxt = (f"台美共振:VIX ▲ {(_vl.strftime('%m/%d') if _vl is not None else '—')}・台股廣度近 20 日最低 {_q20:.1f}%(需 < 20%)")
        _st = ("background:#e60000;color:#fff;font-weight:800;box-shadow:0 0 0 3px #f6b3b1" if _on else "background:#eef1f5;color:#555;font-weight:700")
        adv = f"<span style='{_st};border-radius:999px;padding:2px 10px;font-size:12.5px;display:inline-block;max-width:100%;box-sizing:border-box;margin:4px 3px' title='{_tip}'>{_btxt}</span>"
        VTS["chip"] = (f"<a{' data-z=1' if _on else ''} href='#vtscard' class=tchip onclick=\"var k=document.getElementById('vtscard');if(k){{event.preventDefault();k.scrollIntoView({{behavior:'smooth',block:'center'}});k.classList.remove('kflash');void k.offsetWidth;k.classList.add('kflash')}}\" "
                       f"style='{_st};text-decoration:none' title='{_tip}。點一下跳到 VIX 期限結構卡片'>{_btxt}</a>")
        # 區間 → 該做什麼(數值在哪一列,那一列就亮起來)
        _m, _sd = float(r.mean()), float(r.std()); _p1, _p2 = _m + _sd, _m + 2 * _sd
        _fus = f"轉逆價差後 S&amp;P 60 日平均 {np.mean(fu):+.1%}、上漲 {np.mean(np.array(fu) > 0):.0%}({len(fu)} 次)" if len(fu) >= 3 else ""
        _fds = f"回落 0.95 以下後 S&amp;P 60 日平均 {np.mean(fd):+.1%}、上漲 {np.mean(np.array(fd) > 0):.0%}({len(fd)} 次)" if len(fd) >= 3 else ""
        _zones = [
            ("VIX ▲ 退燒<br><small>+ 台股廣度近 20 日 &lt; 20%</small>", "台美共振買點", "#e60000", _on,
             "<b>分批買進台股</b>:美股恐慌退燒、台股多數股票已跌破年線,歷史上勝率最高的買點之一",
             "2007 起 18 次:台股 3 個月 +7.3%(81%)、6 個月 +14.4%(81%)、12 個月 +27.9%(88%);之後 6 個月內平均最深 −7.3%(隨便一天 6 個月 +5.1%、68%)。樣本少,當參考"),
            ("< 0.95", "正價差・平穩", "#2e9e5b", now < 0.95,
             "照常持有。<b>之前因 > 1.0 減碼的台股部位 → 買回</b>(恐慌結束)", _fds + "<br>單看這個(2007 起 67 次):台股 6 個月 68% / +5.4%,跟隨便一週(71% / +6.0%)差不多;要搭配台股廣度 < 20%(第一列)才有優勢"),
            ("0.95 ~ 1.0", "接近 1・警戒", "#c98a00", 0.95 <= now <= 1.0,
             "先不加碼、不追高;準備好要減碼的部位", "VIX 短期恐慌升溫中,還沒逆價差"),
            (f"1.0 ~ {_p2:.2f}<br><small>(+2σ)</small>", "逆價差・短期恐慌", "#d9534f", 1.0 < now <= _p2,
             "<b>沒照 6/6 操作的台股部位:先減碼</b>;不要恐慌全賣(恐慌常很快反彈)", f"比值在 +1σ~+2σ 時 S&amp;P 之後 20 日平均 +2.1%(平常 +0.8%)" + ("<br>" + _fus if _fus else "")),
            (f"> {_p2:.2f}<br><small>(+2σ 以上)</small>", "極度恐慌", "#8e1b1b", now > _p2,
             "<b>不追殺、也先別撈底</b>;等比值跌回 +1σ({:.2f})/ 1.0 以下,再分批買回".format(_p1), "破 +2σ 當天買沒有優勢;等跌回 +1σ 以下(2007 起 26 次):台股 6 個月上漲 75%、平均 +7.0%(隨便一週 71% / +6.0%),只略好;同一週也回落 0.95 以下時反而 3 個月平均 0%、之後再跌 −12.8%"),
        ]
        _tb = ("<table class=vtact><tr><th>VIX ÷ VIX3M</th><th>狀態</th><th>該做什麼</th><th>歷史統計(2007 起)</th></tr>"
               + "".join(f"<tr class='{'on' if on_ else ''}' style='--zc:{c_}'><td><b>{rg_}</b>{('<br><span class=vtnow>◀ ' + ('成立中' if nm_ == '台美共振買點' else '目前 ' + format(now, '.2f')) + '</span>') if on_ else ''}</td>"
                         f"<td style='color:{c_};font-weight:700'>{nm_}</td><td>{do_}</td><td class=vts2>{st_}</td></tr>" for rg_, nm_, c_, on_, do_, st_ in _zones)
               + "</table><div class=vtft>照 <b>6/6</b> 操作的部位<b>不用跟</b>:加進 6/6 回測,> 1.0 減碼反而降低年化(16.7% → 15.7~16.1%),衝突時以 6/6 為準。"
               f"只用這個規則(> 1.0 減碼、< 0.95 買回):台股年化 13.6%、最大回撤 −37%(一直持有 9.1%、−58%)。平均 {_m:.2f}、σ {_sd:.3f}。</div>"
               "<style>.vtact{border-collapse:collapse;width:100%;font-size:13.5px;line-height:1.45;background:var(--card,#fff)}"
               ".vtact th{font-size:12px;color:var(--mut);text-align:left;padding:4px 6px;border-bottom:2px solid #ddd;white-space:nowrap}"
               ".vtact{table-layout:fixed;max-width:100%}.vtact th,.vtact td{white-space:normal!important;text-align:left!important;word-break:break-word}"
               ".vtact td{padding:6px;border-bottom:1px solid #eee;vertical-align:top}.vtact th:nth-child(1){width:7.2em}.vtact th:nth-child(2){width:5.6em}.vtact th:nth-child(3){width:34%}"
               ".vtact .vtnow{white-space:nowrap}"
               ".vtact tr.on td{background:#fff7d6}.vtact tr.on td:first-child{box-shadow:inset 4px 0 0 var(--zc)}"
               ".vtact .vts2{font-size:12px;color:var(--mut)}.vtact .vtnow,.vtnow{display:inline-block;margin-top:3px;background:var(--zc)!important;color:#fff!important;border-radius:999px;padding:1px 8px;font-size:12.5px!important;font-weight:800!important;opacity:1!important;letter-spacing:.3px}"
               ".vtft{font-size:12.5px;color:var(--mut);margin-top:5px;line-height:1.5}</style>")
        VTS["html"] = (f"<div class='stp' id=vtscard style='margin-top:4px;border-color:{bc};background:{bg}' title='{tip}'>"
                       f"<b>📐 VIX 期限結構</b> VIX ÷ VIX3M = <b>{now:.2f}</b> {tag} {adv}"
                       + (" <button type=button onclick='window.vtOpen&&vtOpen()' title='放大(2007 起全部資料,可拖曳移軸)' style='float:right;font-size:12px;padding:2px 8px;border:1px solid #1a5fb4;border-radius:6px;background:var(--card,#fff);color:#1a5fb4;cursor:pointer'>🔍 放大</button><button type=button id=vtcb onclick=\"var t=document.getElementById('vttb'),c=t.style.display!=='none';t.style.display=c?'none':'';this.textContent=c?'▼ 展開表格':'▲ 收合';try{localStorage.setItem('vtcol',c?'1':'0')}catch(e){}\" title='收合 / 展開「區間 → 該做什麼」表格' style='float:right;margin-right:6px;font-size:12px;padding:2px 8px;border:1px solid #1a5fb4;border-radius:6px;background:var(--card,#fff);color:#1a5fb4;cursor:pointer'>▲ 收合</button>" if big else "")
                       + f"<small class=czleg style='display:block'>VIX {v1:.1f}|VIX3M {v3:.1f}|{nd:%m/%d}・近一年(紅底 = > 1 逆價差)・目前 {(now - float(r.mean())) / float(r.std()):+.1f}σ</small>"
                       f"<div style='display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start;max-width:100%'><div style='flex:0 1 270px;min-width:220px'>{sp_svg}{svg}</div>"
                       f"<div id=vttb style='flex:1 1 380px;min-width:0;max-width:100%;overflow:hidden'>{_tb}</div><script>try{{if(localStorage.getItem('vtcol')==='1'){{document.getElementById('vttb').style.display='none';document.getElementById('vtcb').textContent='▼ 展開表格'}}}}catch(e){{}}</script></div></div>" + big)
        return VTS["html"]
    except Exception as e:
        print("VIX 期限結構失敗", e); return ""


VXR = {}   # VXN ÷ VIX 科技股恐慌溢價卡片 html


def vxr_html():
    """VXN(那斯達克 100 恐慌指數)÷ VIX(S&P 500)= 科技股恐慌溢價。比值高 = 市場特別怕科技股(相對大盤)。
    Cboe 沒有 VXN 的 3 個月指數,無法做 VXN 期限結構,改用這個。門檻用 2007 起的分位數(前 10% = 偏高)。只當觀察,不計入止跌燈"""
    try:
        st = int(pd.Timestamp("2007-01-01").timestamp())
        a = yahoo_hl("%5EVXN", retries=1, start=st, min_len=500); b = yahoo_hl("%5EVIX", retries=1, start=st, min_len=500)
        g = yahoo_hl("%5ENDX", retries=1, start=st, min_len=500)
        if a is None or b is None: return ""
        r = (a.Close / b.Close).dropna()
        now, nd = float(r.iloc[-1]), r.index[-1]; v1, v2 = float(a.Close.loc[nd]), float(b.Close.loc[nd])
        p90, p50 = float(r.quantile(.9)), float(r.median()); pct = float((r < now).mean())
        ev_up, ev_dn = [], []; hi_ = False; rv = r.to_numpy()
        for i in range(1, len(rv)):
            if not hi_ and rv[i] > p90 and (rv[max(0, i - 20):i] <= p90).all(): hi_ = True; ev_up.append(r.index[i])
            elif hi_ and rv[i] < p50: hi_ = False; ev_dn.append(r.index[i])
        def fwd(evs, n=60):
            out = []
            if g is None: return out
            gc = g.Close
            for d_ in evs:
                k = gc.index.searchsorted(d_)
                if k + n < len(gc): out.append(float(gc.iloc[k + n] / gc.iloc[k] - 1))
            return out
        fu, fd = fwd(ev_up), fwd(ev_dn)
        base = (g.Close.shift(-60) / g.Close - 1).dropna() if g is not None else []
        stat = ""
        if len(fu) >= 3 and len(fd) >= 3:
            stat = (f"<small style='display:block;color:var(--mut)'>2007 起回測(那斯達克 100 60 日後):溢價升到前 10%(> {p90:.2f}){len(fu)} 次 → 平均 {np.mean(fu):+.1%}、上漲 {np.mean(np.array(fu) > 0):.0%};"
                    f"回落到中位數 {p50:.2f} 以下 {len(fd)} 次 → 平均 {np.mean(fd):+.1%}、上漲 {np.mean(np.array(fd) > 0):.0%}"
                    + (f";隨便一天 {base.mean():+.1%}、{(base > 0).mean():.0%}" if len(base) else "") + "</small>")
        if now > p90:
            tag, bg, bc = f"<b style='color:#d9534f'>偏高・特別怕科技股(前 {1 - pct:.0%})</b>", "#fde2e1", "#d9534f"
        elif now > p50:
            tag, bg, bc = f"<b style='color:#c98a00'>中上(高於 {pct:.0%} 的日子)</b>", "var(--yl)", "#e6c84f"
        else:
            tag, bg, bc = f"<b style='color:#2e9e5b'>偏低(高於 {pct:.0%} 的日子)</b>", "var(--bg)", "#ccd"
        y1 = r[r.index >= nd - pd.Timedelta(days=365)]
        W, H = 260, 46; lo, hi = min(float(y1.min()), p50) * .98, max(float(y1.max()), p90) * 1.02
        X = lambda i: 2 + i * (W - 4) / max(1, len(y1) - 1); Y = lambda v: 3 + (hi - v) / (hi - lo) * (H - 6)
        reds = "".join(f"<rect x='{X(i) - 0.8:.1f}' y='2' width='1.6' height='{H - 4}' fill='#d9534f' opacity='.18'/>" for i, v in enumerate(y1) if v > p90)
        pts = " ".join(f"{X(i):.1f},{Y(float(v)):.1f}" for i, v in enumerate(y1))
        svg = (f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px'>{reds}"
               f"<line x1='2' x2='{W - 2}' y1='{Y(p90):.1f}' y2='{Y(p90):.1f}' stroke='#d9534f' stroke-dasharray='3 2' stroke-width='.8'/>"
               f"<text x='{W - 3}' y='{Y(p90) - 2:.1f}' font-size='7.5' fill='#d9534f' text-anchor='end'>前 10% {p90:.2f}</text>"
               f"<polyline points='{pts}' fill='none' stroke='#6a1b9a' stroke-width='1.2'/>"
               f"<text x='2' y='{H - 1}' font-size='7' fill='#888'>{y1.index[0]:%y/%m}</text><text x='{W - 2}' y='{H - 1}' font-size='7' fill='#888' text-anchor='end'>{nd:%m/%d}</text></svg>")
        sp_svg = big = ""
        ndx = g.Close.reindex(y1.index).ffill().bfill() if g is not None else None
        if ndx is not None and ndx.notna().sum() > 50:
            slo, shi = float(ndx.min()), float(ndx.max()); H2 = 46; YS = lambda v: 3 + (shi - v) / (shi - slo) * (H2 - 6)
            spts = " ".join(f"{X(i):.1f},{YS(float(v)):.1f}" for i, v in enumerate(ndx))
            sp_svg = (f"<svg viewBox='0 0 {W} {H2}' width='100%' style='display:block;max-width:{W}px;margin-top:3px'>{reds}"
                      f"<polyline points='{spts}' fill='none' stroke='#2e7d32' stroke-width='1.2'/>"
                      f"<text x='2' y='9' font-size='7.5' fill='#2e7d32'>那斯達克 100 {float(ndx.iloc[-1]):,.0f}({float(ndx.iloc[-1]) / float(ndx.iloc[0]) - 1:+.1%},1 年)</text></svg>")
            BW, BH, BL, BR = 1000, 560, 64, 70; P2T, P2H, P1T, P1H = 30, 250, 320, 200; n_ = len(y1)
            BX = lambda i: BL + i * (BW - BL - BR) / max(1, n_ - 1)
            BY1 = lambda v: P1T + (hi - v) / (hi - lo) * P1H; BY2 = lambda v: P2T + (shi - v) / (shi - slo) * P2H
            o = [f"<text x='{BL}' y='20' font-size='15' font-weight='700' fill='#2e7d32'>那斯達克 100</text>",
                 f"<text x='{BL}' y='{P1T - 12}' font-size='15' font-weight='700' fill='#6a1b9a'>VXN ÷ VIX 科技股恐慌溢價(紅底 = 前 10%)</text>"]
            o += [f"<rect x='{BX(i) - 1.6:.1f}' y='{P2T}' width='3.2' height='{P1T + P1H - P2T}' fill='#d9534f' opacity='.13'/>" for i, v in enumerate(y1) if v > p90]
            for t_, cl_ in ((p90, "#d9534f"), (p50, "#999")):
                o.append(f"<line x1='{BL}' x2='{BW - BR}' y1='{BY1(t_):.1f}' y2='{BY1(t_):.1f}' stroke='{cl_}' stroke-dasharray='5 3' stroke-width='1.1'/>"
                         f"<text x='{BL - 6}' y='{BY1(t_) + 4:.1f}' font-size='12' text-anchor='end' fill='{cl_}'>{t_:.2f}</text>")
            for k_ in range(5):
                vv = slo + (shi - slo) * k_ / 4
                o.append(f"<line x1='{BL}' x2='{BW - BR}' y1='{BY2(vv):.1f}' y2='{BY2(vv):.1f}' stroke='#eee'/><text x='{BL - 6}' y='{BY2(vv) + 4:.1f}' font-size='12' text-anchor='end' fill='#888'>{vv:,.0f}</text>")
            o.append("<polyline points='" + " ".join(f"{BX(i):.1f},{BY2(float(v)):.1f}" for i, v in enumerate(ndx)) + "' fill='none' stroke='#2e7d32' stroke-width='2'/>")
            o.append("<polyline points='" + " ".join(f"{BX(i):.1f},{BY1(float(v)):.1f}" for i, v in enumerate(y1)) + "' fill='none' stroke='#6a1b9a' stroke-width='2'/>")
            o.append(f"<text x='{BW - BR + 6}' y='{BY2(float(ndx.iloc[-1])) + 4:.1f}' font-size='13' font-weight='700' fill='#2e7d32'>{float(ndx.iloc[-1]):,.0f}</text>"
                     f"<text x='{BW - BR + 6}' y='{BY1(now) + 4:.1f}' font-size='13' font-weight='700' fill='#6a1b9a'>{now:.2f}</text>")
            for i in range(0, n_, max(1, n_ // 6)):
                o.append(f"<text x='{BX(i):.1f}' y='{BH - 6}' font-size='12' text-anchor='middle' fill='#888'>{y1.index[i]:%y/%m}</text>")
            v1s, v2s = a.Close.reindex(y1.index), b.Close.reindex(y1.index)
            labs = [f"{d_:%Y/%m/%d}\nVXN÷VIX {float(y1.iloc[i]):.2f}\nVXN {float(v1s.iloc[i]):.1f}|VIX {float(v2s.iloc[i]):.1f}\n那斯達克 100 {float(ndx.iloc[i]):,.0f}" for i, d_ in enumerate(y1.index)]
            big = f"<div style='display:none'><svg class=czbig{hv(BX(0), BX(n_ - 1), BW, labs)} viewBox='0 0 {BW} {BH}' width='100%' style='display:block'>" + "".join(o) + "</svg></div>"
        tip = "VXN = 那斯達克 100 未來 30 天預期波動;VIX = S&P 500。VXN ÷ VIX 越高 = 市場越怕科技股(相對大盤)。Cboe 沒有 VXN 3 個月指數,所以無法做 VXN 期限結構。只當觀察,不計入止跌燈"
        VXR["html"] = (f"<div class='stp eqzc' style='margin-top:4px;border-color:{bc};background:{bg}' title='{tip}'>"
                       f"<b>💻 VXN ÷ VIX 科技股恐慌溢價</b> = <b>{now:.2f}</b> {tag}"
                       + (" <button type=button class=czbtn data-t='💻 VXN ÷ VIX + 那斯達克 100(近一年)' title='放大' style='float:right'>🔍 放大</button>" if big else "")
                       + f"<small class=czleg style='display:block'>VXN {v1:.1f}|VIX {v2:.1f}|{nd:%m/%d}・中位數 {p50:.2f}、前 10% {p90:.2f}・近一年(紅底 = 前 10%)</small>{sp_svg}{svg}{stat}{big}</div>")
        return VXR["html"]
    except Exception as e:
        print("VXN÷VIX 失敗", e); return ""


FI60 = {}  # 外資 60 日累計賣超佔成交 觀察燈 html


def fi60_html(px):
    """外資(與三大法人合計)近 60 日累計買賣超 ÷ 同期上市成交金額。≤ −3% = 外資賣到極端(2004 起 12 次,一年後 75% 上漲、平均 +23%;
    2008/7、2022/4 失敗,之後再跌 20~40%)。只當觀察,不計入止跌燈、不進 6/6 規則"""
    try:
        def rd(fn, dc="date"):
            x = pd.read_csv(fn, dtype={dc: str}); x.index = pd.to_datetime(x.pop(dc)); return x
        I = rd("data/hist/inst_long.csv")
        if os.path.exists("data/inst_hist.csv"):
            h = rd("data/inst_hist.csv").apply(pd.to_numeric, errors="coerce").dropna()
            I = pd.concat([I, h[I.columns]]); I = I[~I.index.duplicated(keep="last")].sort_index()
        A = rd("data/hist/amt_long.csv")["成交金額億"]
        if os.path.exists("data/twvol.csv"):
            v = pd.read_csv("data/twvol.csv", parse_dates=["Date"]).set_index("Date")["Amt"]
            A = pd.concat([A, v]); A = A[~A.index.duplicated(keep="last")].sort_index()
        d = pd.concat([I, A.rename("amt"), px.rename("px")], axis=1, sort=True).dropna()
        if len(d) < 300: return ""
        R = {k: d[k].rolling(60).sum() / d.amt.rolling(60).sum() * 100 for k in ("外資", "合計")}
        fw250 = d.px.shift(-250) / d.px - 1; fw60 = d.px.shift(-60) / d.px - 1
        mdd = pd.Series([d.px.iloc[i + 1:i + 121].min() / d.px.iloc[i] - 1 if i + 1 < len(d) else np.nan for i in range(len(d))], index=d.index)
        ev = []; last = -999; r = R["外資"]
        FI60["ext"] = (r[r <= -3].index.max() if (r <= -3).any() else None)   # 最近一次 ≤ −3% 的日子(落底組合燈用)
        for i, (dt, x) in enumerate(r.items()):
            if x <= -3 and i - last > 60: ev.append(dt)
            if x <= -3: last = i
        now, nd = float(r.iloc[-1]), r.index[-1]; nowt = float(R["合計"].iloc[-1])
        fxv = d["外資"]; ma60 = d.px.rolling(60).mean()
        def conf(t0):
            i0 = d.index.get_loc(t0); c1 = c2 = None
            for j in range(i0, min(len(d), i0 + 250)):
                if c1 is None and j >= i0 + 4 and (fxv.iloc[j - 4:j + 1] > 0).all(): c1 = d.index[j]
                if c2 is None and d.px.iloc[j] > ma60.iloc[j]: c2 = d.index[j]
            return c1, c2
        rec = ev[-1] if ev else None; live = rec is not None and (nd - rec).days <= 120
        if now <= -3:
            tag, bg, bc = f"<b style='color:#d9534f'>✔ 外資賣到極端({rec:%m/%d} 觸發)</b>", "#fde2e1", "#d9534f"
        elif live:
            tag, bg, bc = f"<b style='color:#c98a00'>{rec:%m/%d} 觸發過,賣壓減輕中</b>", "var(--yl)", "#e6c84f"
        else:
            tag, bg, bc = "未達 −3%", "var(--bg)", "#ccd"
        done = [e for e in ev if e in fw250.index and fw250[e] == fw250[e]]
        if done:
            win = np.mean([fw250[e] > 0 for e in done]); avg = np.mean([fw250[e] for e in done])
            st_ = (f"2004 起 {len(done)} 次:觸發當天買,一年後 {win:.0%} 上漲、平均 {avg:+.0%},但之後最大再跌最差 −40%(2008/7、2022/4 失敗)。"
                   "<b>等止跌確認比較穩</b>:外資連買 5 天(平均等 57 天)一年後 92% 上漲、平均 +27%、最大再跌最差 −16%;"
                   "站上 60 日線(平均等 35 天)83% / +28%、最差 −18%,買進價和觸發日差不多。只等 1~3 天(連漲、外資連買 1~3 天、站上月線)沒有降低風險")
        else:
            st_ = ""
        tr = "".join(f"<tr><td>{e:%Y/%m/%d}</td><td>{d.px[e]:,.0f}</td>"
                     + (f"<td style='color:{'#d9534f' if fw60[e] > 0 else '#2e9e5b'}'>{fw60[e]:+.1%}</td>" if fw60[e] == fw60[e] else "<td>—</td>")
                     + (f"<td style='color:{'#d9534f' if fw250[e] > 0 else '#2e9e5b'};font-weight:700'>{fw250[e]:+.1%}</td>" if fw250[e] == fw250[e] else "<td>進行中</td>")
                     + f"<td style='color:#2e9e5b'>{mdd[e]:+.1%}</td>" + (lambda c_: f"<td>{c_[0]:%m/%d}" + (f"({fw250[c_[0]]:+.0%})" if fw250.get(c_[0], np.nan) == fw250.get(c_[0], np.nan) else "") + "</td>" if c_[0] is not None else "<td>—</td>")(conf(e)) + "</tr>" for e in ev)
        # 止跌確認:觸發後「外資連買 5 天」或「加權站上 60 日線」(回測:最差再跌從 −40% 降到 −16~18%,一年後勝率 83~92%)
        cf_ = ""
        if rec is not None and (nd - rec).days <= 365:
            c1, c2 = conf(rec)
            run_ = 0
            for x_ in fxv.iloc[::-1]:
                if x_ > 0: run_ += 1
                else: break
            g60 = float(d.px.iloc[-1] / ma60.iloc[-1] - 1)
            cf_ = ("<small style='display:block;margin-top:2px'>止跌確認:"
                   + (f"<b style='color:#d9534f'>✔ 外資連買 5 天({c1:%m/%d})</b>" if c1 else f"外資連買 5 天 ✘(目前連買 {run_} 天)")
                   + "・" + (f"<b style='color:#d9534f'>✔ 站上 60 日線({c2:%m/%d})</b>" if c2 else f"站上 60 日線 ✘(差 {g60:+.1%})") + "</small>")
        y2 = r[r.index >= nd - pd.Timedelta(days=730)]; t2 = R["合計"].reindex(y2.index)
        W, H = 260, 54; lo, hi = min(-5.0, float(min(y2.min(), t2.min()))), max(3.0, float(max(y2.max(), t2.max())))
        X = lambda i: 2 + i * (W - 4) / max(1, len(y2) - 1); Y = lambda v: 3 + (hi - v) / (hi - lo) * (H - 12)
        _pxs = d.px.reindex(y2.index); _fxs = d["外資"].reindex(y2.index)
        _lab = [f"{d_:%Y/%m/%d}・加權 {float(_pxs.iloc[i]):,.0f}\n外資當日 {float(_fxs.iloc[i]):+,.0f} 億\n60 日 {float(v_):+.1f}%|合計 {float(t2.iloc[i]):+.1f}%" for i, (d_, v_) in enumerate(y2.items())]
        svg = (f"<svg{hv(2, W - 2, W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px'>"
               f"<line x1='2' x2='{W - 2}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='#bbb' stroke-width='.5'/>"
               f"<line x1='2' x2='{W - 2}' y1='{Y(-3):.1f}' y2='{Y(-3):.1f}' stroke='#d9534f' stroke-dasharray='3 2' stroke-width='.8'/>"
               f"<text x='{W - 3}' y='{Y(-3) - 2:.1f}' font-size='7.5' fill='#d9534f' text-anchor='end'>−3%</text>"
               f"<polyline points='{' '.join(f'{X(i):.1f},{Y(float(v)):.1f}' for i, v in enumerate(t2) if v == v)}' fill='none' stroke='#999' stroke-width='.9'/>"
               f"<polyline points='{' '.join(f'{X(i):.1f},{Y(float(v)):.1f}' for i, v in enumerate(y2))}' fill='none' stroke='#1a5fb4' stroke-width='1.3'/>"
               f"<text x='2' y='{H - 1}' font-size='7' fill='#888'>{y2.index[0]:%y/%m}</text><text x='{W - 2}' y='{H - 1}' font-size='7' fill='#888' text-anchor='end'>{nd:%m/%d}</text></svg>")
        # 放大圖(互動):2004 起全部資料(週資料),下方移軸選區間;上 = 加權(▼ 觸發、▲ 外資連買 5 天確認),下 = 外資 / 合計 60 日佔成交
        wk = pd.DataFrame({"p": d.px, "r": r, "t": R["合計"], "f": d["外資"]}).dropna(subset=["r"])
        wk = wk.resample("W-FRI").agg({"p": "last", "r": "last", "t": "last", "f": "sum"}).dropna()
        def _wi(dt):
            k = int(wk.index.searchsorted(dt)); return min(k, len(wk) - 1)
        evw = sorted({_wi(e_) for e_ in ev})
        cfw = sorted({_wi(c_) for c_ in (conf(e_)[0] for e_ in ev) if c_ is not None})
        DJ = json.dumps({"d": [f"{x:%Y/%m/%d}" for x in wk.index], "p": [round(float(x), 0) for x in wk.p], "r": [round(float(x), 2) for x in wk.r],
                         "t": [round(float(x), 2) for x in wk.t], "f": [round(float(x), 0) for x in wk.f], "ev": evw, "cf": cfw}, ensure_ascii=False).replace("</", "<\\/")
        big = ("<div id=fim onclick=\"if(event.target===this)this.style.display='none'\"><div class=fiw>"
               "<div class=fih><b>🌏 外資 60 日累計賣超 + 加權(2004 起・週資料)</b><span class=fib>"
               + "".join(f"<button type=button data-y='{y_}'>{t_}</button>" for y_, t_ in ((1, "1 年"), (3, "3 年"), (5, "5 年"), (10, "10 年"), (0, "全部")))
               + "</span><button type=button class=fix onclick=\"document.getElementById('fim').style.display='none'\">✕</button></div>"
               "<div class=fic><svg id=fisv viewBox='0 0 1000 520' width='100%' style='display:block;touch-action:pan-y'></svg><div id=fitp></div></div>"
               "<div class=fio><svg id=fiov viewBox='0 0 1000 54' width='100%' preserveAspectRatio='none' style='display:block'></svg>"
               "<input type=range id=fia min=0 step=1><input type=range id=fib2 min=0 step=1></div>"
               "<small style='color:var(--mut)'>拖曳下方移軸兩端調整區間長短;<b>按住圖或下方藍框左右拖曳可平移</b>(手機用手指)(或按上方 1 年 ~ 全部);滑鼠移到圖上(手機點)看數值;按 ✕、空白處或 Esc 關閉。<b style='color:#d9534f'>▼ 紅</b> = 外資 60 日累計 ≤ −3%(賣到極端)、<b style='color:#13a05a'>▲ 綠</b> = 之後外資連買 5 天</small></div></div>"
               "<style>#fim{display:none;position:fixed;inset:0;z-index:10001;background:rgba(0,0,0,.45);align-items:center;justify-content:center}"
               "#fim .fiw{background:var(--card,#fff);color:var(--fg,#222);width:min(1100px,97vw);max-height:96vh;overflow:auto;border-radius:10px;padding:10px 14px}"
               "#fim .fih{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px}#fim .fib button{font-size:12px;margin-right:3px;padding:2px 8px;border:1px solid #bbb;border-radius:5px;background:var(--bg,#f4f6f8);cursor:pointer}"
               "#fim .fib button.on{background:#1a5fb4;color:#fff;border-color:#1a5fb4}#fim .fix{margin-left:auto;border:1px solid #aaa;border-radius:5px;background:none;cursor:pointer;font-size:14px}"
               "#fim .fic{position:relative}#fitp{position:absolute;display:none;pointer-events:none;background:var(--card,#fff);border:1px solid #bbb;border-radius:6px;padding:4px 8px;font-size:12px;line-height:1.5;box-shadow:0 2px 6px rgba(0,0,0,.15);white-space:nowrap}"
               "#fim .fio{position:relative;height:54px;margin:4px 0 6px;border:1px solid #ddd;border-radius:4px}"
               "#fim .fio input{position:absolute;left:0;top:0;width:100%;height:54px;margin:0;-webkit-appearance:none;appearance:none;background:none;pointer-events:none}"
               "#fim .fio input::-webkit-slider-thumb{-webkit-appearance:none;width:14px;height:54px;background:#1a5fb4;opacity:.8;border-radius:3px;pointer-events:auto;cursor:ew-resize}"
               "#fim .fio input::-moz-range-thumb{width:14px;height:54px;background:#1a5fb4;opacity:.8;border-radius:3px;pointer-events:auto;cursor:ew-resize;border:0}"
               "#fim .fio input::-webkit-slider-runnable-track{background:none}#fim .fio input::-moz-range-track{background:none}</style>"
               "<script>(function(){var D=" + DJ + ",N=D.d.length,A=Math.max(0,N-261),B=N-1;"
               "var sv=document.getElementById('fisv'),ov=document.getElementById('fiov'),ia=document.getElementById('fia'),ib=document.getElementById('fib2'),tp=document.getElementById('fitp');"
               "ia.max=ib.max=N-1;var L=64,R=930,T1=30,H1=270,T2=345,H2=150;"
               "function f0(x){return Math.round(x).toLocaleString()}"
               "function draw(){var n=B-A+1,X=function(i){return L+(i-A)*(R-L)/Math.max(1,n-1)};var pl=1e18,ph=0,rl=-5,rh=3;"
               "for(var i=A;i<=B;i++){pl=Math.min(pl,D.p[i]);ph=Math.max(ph,D.p[i]);rl=Math.min(rl,D.r[i],D.t[i]);rh=Math.max(rh,D.r[i],D.t[i])}pl*=.97;ph*=1.02;"
               "var Y1=function(v){return T1+(Math.log(ph)-Math.log(v))/(Math.log(ph)-Math.log(pl))*H1},Y2=function(v){return T2+(rh-v)/(rh-rl)*H2};"
               "var o=\"<text x='\"+L+\"' y='20' font-size='15' font-weight='700' fill='#333'>加權指數(<tspan fill='#d9534f'>▼ 外資賣到極端</tspan>、<tspan fill='#13a05a'>▲ 外資連買 5 天</tspan>)</text><text x='\"+L+\"' y='\"+(T2-10)+\"' font-size='15' font-weight='700' fill='#1a5fb4'>外資 60 日累計佔成交 %(灰 = 三大法人合計)</text>\";"
               "for(var k=0;k<5;k++){var v=pl*Math.pow(ph/pl,k/4),y=Y1(v);o+=\"<line x1='\"+L+\"' x2='\"+R+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#eee'/><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' font-size='12' text-anchor='end' fill='#888'>\"+f0(v)+\"</text>\"}"
               "[-6,-3,0,3].forEach(function(t){if(t<rl||t>rh)return;var y=Y2(t),c=t==-3?'#d9534f':'#ddd';o+=\"<line x1='\"+L+\"' x2='\"+R+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='\"+c+\"'\"+(t==-3?\" stroke-dasharray='5 3' stroke-width='1.2'\":\"\")+\"/><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' font-size='12' text-anchor='end' fill='\"+(t==-3?'#d9534f':'#888')+\"'>\"+(t>0?'+':'')+t+\"%</text>\"});"
               "function pl_(a,f,c,w){var s='';for(var i=A;i<=B;i++)s+=X(i).toFixed(1)+','+f(a[i]).toFixed(1)+' ';return \"<polyline points='\"+s+\"' fill='none' stroke='\"+c+\"' stroke-width='\"+w+\"'/>\"}"
               "o+=pl_(D.p,Y1,'#333',1.6)+pl_(D.t,Y2,'#aaa',1.1)+pl_(D.r,Y2,'#1a5fb4',1.8);"
               "D.ev.forEach(function(i){if(i<A||i>B)return;var x=X(i),y=Y1(D.p[i]);o+=\"<path d='M\"+(x-7)+\",\"+(y-22)+\" L\"+(x+7)+\",\"+(y-22)+\" L\"+x+\",\"+(y-10)+\"Z' fill='#d9534f'/><text x='\"+x+\"' y='\"+(y-26)+\"' font-size='11' text-anchor='middle' fill='#d9534f'>\"+D.d[i].slice(2,7)+\"</text>\"});"
               "D.cf.forEach(function(i){if(i<A||i>B)return;var x=X(i),y=Y1(D.p[i]);o+=\"<path d='M\"+(x-7)+\",\"+(y+22)+\" L\"+(x+7)+\",\"+(y+22)+\" L\"+x+\",\"+(y+10)+\"Z' fill='#13a05a'/><text x='\"+x+\"' y='\"+(y+35)+\"' font-size='11' text-anchor='middle' fill='#13a05a'>\"+D.d[i].slice(2,7)+\"</text>\"});"
               "o+=\"<text x='\"+(R+6)+\"' y='\"+(Y1(D.p[B])+4)+\"' font-size='13' font-weight='700' fill='#333'>\"+f0(D.p[B])+\"</text><text x='\"+(R+6)+\"' y='\"+(Y2(D.r[B])+4)+\"' font-size='13' font-weight='700' fill='#1a5fb4'>\"+(D.r[B]>0?'+':'')+D.r[B].toFixed(1)+\"%</text>\";"
               "var st=Math.max(1,Math.round(n/7));for(var i=A;i<=B;i+=st)o+=\"<text x='\"+X(i)+\"' y='514' font-size='12' text-anchor='middle' fill='#888'>\"+(n>420?D.d[i].slice(0,4):D.d[i].slice(2,7))+\"</text>\";"
               "o+=\"<line id=fihl x1='0' x2='0' y1='\"+T1+\"' y2='\"+(T2+H2)+\"' stroke='#888' stroke-dasharray='3 3' style='display:none'/>\";sv.innerHTML=o;sv._X=X;"
               "var x0=A/(N-1)*1000,x1=B/(N-1)*1000;var m=ov.querySelector('#fiwin');if(m){m.setAttribute('x',x0);m.setAttribute('width',Math.max(2,x1-x0))}"
               "ia.value=A;ib.value=B;document.querySelectorAll('#fim .fib button').forEach(function(b){b.classList.remove('on')})}"
               "(function(){var lo=1e18,hi=0;D.p.forEach(function(v){lo=Math.min(lo,v);hi=Math.max(hi,v)});var s='';for(var i=0;i<N;i++)s+=(i/(N-1)*1000).toFixed(1)+','+(4+(Math.log(hi)-Math.log(D.p[i]))/(Math.log(hi)-Math.log(lo))*46).toFixed(1)+' ';"
               "ov.innerHTML=\"<rect id=fiwin y='0' height='54' fill='#1a5fb4' opacity='.12'/><polyline points='\"+s+\"' fill='none' stroke='#555' stroke-width='1'/>\"})();"
               "function setr(){var a=+ia.value,b=+ib.value;if(a>b-8){if(this===ia)a=b-8;else b=a+8}A=Math.max(0,a);B=Math.min(N-1,b);draw()}"
               "ia.addEventListener('input',setr);ib.addEventListener('input',setr);"
               "document.querySelectorAll('#fim .fib button').forEach(function(bt){bt.addEventListener('click',function(){var y=+bt.dataset.y;B=N-1;A=y?Math.max(0,N-1-y*52):0;draw();bt.classList.add('on')})});"
               "function hov(e){var r=sv.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*1000;var n=B-A+1,i=Math.round(A+(vx-L)/(R-L)*(n-1));if(i<A||i>B){tp.style.display='none';return}"
               "var x=sv._X(i),hl=document.getElementById('fihl');hl.setAttribute('x1',x);hl.setAttribute('x2',x);hl.style.display='';"
               "tp.innerHTML='<b>'+D.d[i]+' 週</b>・加權 '+f0(D.p[i])+'<br>外資本週 '+(D.f[i]>0?'+':'')+f0(D.f[i])+' 億|60 日 '+(D.r[i]>0?'+':'')+D.r[i].toFixed(1)+'%|合計 '+(D.t[i]>0?'+':'')+D.t[i].toFixed(1)+'%';"
               "tp.style.display='block';var px=(x/1000)*r.width;tp.style.left=Math.min(r.width-tp.offsetWidth-4,Math.max(4,px+12))+'px';tp.style.top='6px'}"
               "sv.addEventListener('pointermove',hov);sv.addEventListener('pointerdown',hov);sv.addEventListener('pointerleave',function(){tp.style.display='none';var hl=document.getElementById('fihl');if(hl)hl.style.display='none'});"
               "document.addEventListener('keydown',function(e){if(e.key==='Escape'){var m=document.getElementById('fim');if(m)m.style.display='none'}});"
               "window.fiOpen=function(){var m=document.getElementById('fim');if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';draw();document.querySelector('#fim .fib button[data-y=\"5\"]').classList.add('on')};"
               "(function(){var fio=ov.parentNode,dr=null;fio.style.touchAction='none';fio.style.cursor='grab';function vx(e){var r=fio.getBoundingClientRect();return (e.clientX-r.left)/r.width*(N-1)}fio.addEventListener('pointerdown',function(e){if(e.target.tagName==='INPUT')return;var i=vx(e),w=B-A;if(i<A||i>B){A=Math.round(Math.max(0,Math.min(N-1-w,i-w/2)));B=A+w;draw()}dr={x:i,a:A,b:B};try{fio.setPointerCapture(e.pointerId)}catch(_){}fio.style.cursor='grabbing';e.preventDefault()});fio.addEventListener('pointermove',function(e){if(!dr)return;var w=dr.b-dr.a,a=Math.max(0,Math.min(N-1-w,dr.a+Math.round(vx(e)-dr.x)));if(a!==A){A=a;B=a+w;draw()}});['pointerup','pointercancel'].forEach(function(t){fio.addEventListener(t,function(){dr=null;fio.style.cursor='grab'})});var dm=null;sv.style.touchAction='pan-y';sv.style.cursor='grab';sv.addEventListener('pointerdown',function(e){dm={x:e.clientX,a:A,b:B,mv:false};if(e.pointerType==='mouse')e.preventDefault()});sv.addEventListener('pointermove',function(e){if(!dm||(e.pointerType==='mouse'&&!(e.buttons&1)))return;var r=sv.getBoundingClientRect(),n=dm.b-dm.a;if(Math.abs(e.clientX-dm.x)>4)dm.mv=true;if(!dm.mv)return;sv.style.cursor='grabbing';var d=-Math.round((e.clientX-dm.x)/r.width*1000/(R-L)*n),a=Math.max(0,Math.min(N-1-n,dm.a+d));if(a!==A){A=a;B=a+n;draw()}});window.addEventListener('pointerup',function(){dm=null;sv.style.cursor='grab'})})();"
                   "A=Math.max(0,N-1-5*52)})();</script>")
        FI60["html"] = (f"<div id=fi60card class='stp' style='margin-top:4px;scroll-margin-top:80px;border-color:{bc};background:{bg}' title='外資近 60 個交易日累計買賣超 ÷ 同期上市成交金額。只當觀察,不計入止跌燈'>"
                        f"<b>🌏 外資 60 日累計賣超</b> 佔成交 <b>{now:+.1f}%</b>(合計 {nowt:+.1f}%)・{tag}"
                        f" <button type=button onclick='window.fiOpen&&fiOpen()' title='放大(2004 起全部資料,可拖曳移軸)' style='float:right;font-size:12px;padding:2px 8px;border:1px solid #1a5fb4;border-radius:6px;background:var(--card,#fff);color:#1a5fb4;cursor:pointer'>🔍 放大</button>{cf_}"
                        f"<small class=czleg style='display:block'>近兩年:<span style='color:#1a5fb4'>藍 = 外資</span>、<span style='color:#999'>灰 = 三大法人合計</span>;≤ −3% = 賣到極端</small>{svg}"
                        f"<small style='display:block;color:var(--mut)'>{st_}</small>"
                        f"<details style='font-size:11.5px'><summary style='cursor:pointer'>歷次觸發({len(ev)} 次)</summary><table style='font-size:11.5px;border-collapse:collapse'>"
                        f"<tr><th>觸發日</th><th>加權</th><th>60 日後</th><th>一年後</th><th>120 日內最大再跌</th><th>外資連買 5 天<br>(之後一年)</th></tr>{tr}</table></details>{big}</div>")
        _c1 = conf(rec)[0] if (rec is not None and (nd - rec).days <= 365) else None
        _run = 0
        for x_ in fxv.iloc[::-1]:
            if x_ > 0: _run += 1
            else: break
        if _c1 is not None:
            cst, ctx = ("background:#e60000;color:#fff;box-shadow:0 0 0 3px #f6b3b1;animation:fiblink 1.6s ease-in-out infinite",
                        f"🌏 外資 60 日 {now:+.1f}%・✔ 止跌確認 {_c1:%m/%d}")
        elif rec is not None and (nd - rec).days <= 365:
            cst, ctx = ("background:#fde2e1;color:#c0392b;border:1.5px solid #d9534f",
                        f"🌏 外資 60 日 {now:+.1f}%・✔ 賣到極端・等止跌確認 連買 {min(_run, 5)}/5 天")
        else:
            cst, ctx = ("background:#eef1f5;color:#1a5fb4", f"🌏 外資 60 日 {now:+.1f}%")
        FI60["c1"] = _c1
        FI60["chip"] = ("<style>@keyframes fiblink{0%,100%{box-shadow:0 0 0 3px #f6b3b1}50%{box-shadow:0 0 0 7px #f6b3b155}}</style>"
                        f"<a{' data-z=1' if _c1 is not None else ''} href='#fi60card' title='外資 60 日累計買賣超佔成交。點一下跳到卡片。紅底亮燈 = 外資賣到極端(≤ −3%)後,外資已連續買超 5 天(止跌確認)' "
                        "onclick=\"var e=document.getElementById('fi60card');if(e){event.preventDefault();e.scrollIntoView({behavior:'smooth',block:'center'});e.style.transition='box-shadow .3s';e.style.boxShadow='0 0 0 3px #d9534f';setTimeout(function(){e.style.boxShadow=''},1600)}\" "
                        f"style='display:inline-block;padding:6px 12px;border-radius:999px;font-size:13px;font-weight:700;text-decoration:none;align-self:center;{cst}'>{ctx}</a>")
        return FI60["html"]
    except Exception as e:
        print("外資 60 日累計失敗", e); return ""


TOP5 = [("2330", "台積電"), ("2317", "鴻海"), ("2308", "台達電"), ("2454", "聯發科"), ("2382", "廣達")]   # 市值前五大(可自行修改)


def top5_html():
    """五大權值股:價格、一年高點、高點後最低價跌幅、季線(60)/半年線(120)/年線(240)位置"""
    import time
    tr = []
    for code, nm in TOP5:
        try:
            d = yahoo_hl(f"{code}.TW", retries=1, start=int(time.time()) - 3 * 365 * 86400, min_len=300)
            if d is None or len(d) < 260: continue
            c = d.Close; px = float(c.iloc[-1]); c250 = c.iloc[-250:]; hi = float(c250.max())
            low = float(d.Low.loc[c250.idxmax():].min())
            cells = []
            for n in (60, 120, 240):
                ma = float(c.iloc[-n:].mean()); x = px / ma - 1
                cells.append(f"<td style='color:{'#d9534f' if x >= 0 else '#2e9e5b'};font-weight:700' title='{n}日線 {ma:,.1f}'>{x:+.1%}</td>")
            dd = low / hi - 1; now_dd = px / hi - 1
            tr.append(f"<tr><td title='{code}'>{nm}</td><td style='font-weight:700' title='一年高點 {hi:,.0f}'>{px:,.0f}</td>"
                      f"<td title='高點 {c250.idxmax():%Y-%m-%d} 後最低 {low:,.1f};目前距高點 {now_dd:.1%}'>{dd:.1%}</td>" + "".join(cells) + "</tr>")
        except Exception as e:
            print("權值股抓取失敗", code, e)
    if not tr: return ""
    return ("<div class=t5b><b title='資料:Yahoo 日線。最低跌幅=近一年最高收盤後的最低價;均線位置=收盤 ÷ 均線 − 1,紅=在線上、綠=在線下'>🏆 五大權值股</b>"
            "<table><tr><th>股票</th><th>價格</th><th>最低跌幅</th><th>季線</th><th>半年</th><th>年線</th></tr>"
            + "".join(tr) + "</table></div>")


def calc_html(df, mc_k, consts):
    """盤中試算:把最近 1600 個交易日的最高/最低/收盤放進網頁,輸入假設收盤價後在瀏覽器重算"""
    import json
    x = df.iloc[-1600:]
    data = {"d": [t.strftime("%Y-%m-%d") for t in x.index], "h": [round(v, 2) for v in x.High], "l": [round(v, 2) for v in x.Low],
            "c": [round(v, 2) for v in x.Close], "mck": round(float(mc_k), 1), **consts}
    return ("<div class=calc><b>🧮 盤中試算</b><span>(輸入假設今日收盤,立即重算;不影響正式數字)</span>"
            "<div class=cin><label>假設收盤 <input id=cc type=number inputmode=decimal step=1></label>"
            "<label>最高 <input id=ch type=number inputmode=decimal placeholder=可不填></label>"
            "<label>最低 <input id=cl type=number inputmode=decimal placeholder=可不填></label>"
            "<button id=cgo>試算</button></div><div id=cout></div>"
            "<script>window.CALC=" + json.dumps(data, separators=(",", ":")) + ";</script>"
            + CALC_JS + "</div>")


CALC_JS = r"""<script>
(function(){
var D=window.CALC, $=function(i){return document.getElementById(i)};
$('cc').placeholder=Math.round(D.c[D.c.length-1]);$('cc').title='昨收 '+D.c[D.c.length-1].toLocaleString();
function kd(h,l,c){var k=[],d=[],pk=50,pd=50;for(var i=0;i<c.length;i++){var s=Math.max(0,i-8),hh=-1e18,ll=1e18;for(var j=s;j<=i;j++){if(h[j]>hh)hh=h[j];if(l[j]<ll)ll=l[j];}
 var r=hh>ll?(c[i]-ll)/(hh-ll)*100:50;pk=2/3*pk+r/3;pd=2/3*pd+pk/3;k.push(pk);d.push(pd);}return [k[k.length-1],d[d.length-1]];}
function dyn(H,L,C,bar,win){var n=C.length;if(win&&n>win){H=H.slice(n-win);L=L.slice(n-win);C=C.slice(n-win);n=win;}
 var m=Math.floor(n/bar)*bar,o=n-m,h=[],l=[],c=[];for(var b=0;b<m/bar;b++){var hh=-1e18,ll=1e18;for(var j=o+b*bar;j<o+b*bar+bar;j++){if(H[j]>hh)hh=H[j];if(L[j]<ll)ll=L[j];}h.push(hh);l.push(ll);c.push(C[o+b*bar+bar-1]);}
 return kd(h,l,c);}
function mean(a){var s=0;for(var i=0;i<a.length;i++)s+=a[i];return s/a.length;}
function f1(x){return x.toLocaleString(undefined,{maximumFractionDigits:0});}
function pc(x){return (x>=0?'+':'')+(x*100).toFixed(1)+'%';}
function ok(b){return b?'<b style="color:#d9534f">✔</b>':'<span style="color:var(--mut)">—</span>';}
function run(){
 var cc=parseFloat($('cc').value);if(!(cc>0)){$('cout').innerHTML='<span style="color:#d9534f">請輸入假設收盤價</span>';return;}
 var pc0=D.c[D.c.length-1],hh=parseFloat($('ch').value),ll=parseFloat($('cl').value);
 if(!(hh>0))hh=Math.max(cc,pc0);if(!(ll>0))ll=Math.min(cc,pc0);hh=Math.max(hh,cc);ll=Math.min(ll,cc);
 var H=D.h.concat([hh]),L=D.l.concat([ll]),C=D.c.concat([cc]),n=C.length;
 var kD=dyn(H,L,C,1,0),kW=dyn(H,L,C,5,1400),kM=dyn(H,L,C,22,0);
 var w1=dyn(H.slice(0,n-1),L.slice(0,n-1),C.slice(0,n-1),5,1400)[0],w2=dyn(H.slice(0,n-2),L.slice(0,n-2),C.slice(0,n-2),5,1400)[0],w3=dyn(H.slice(0,n-3),L.slice(0,n-3),C.slice(0,n-3),5,1400)[0];
 var wr=0;if(kW[0]>w1){wr=1;if(w1>w2){wr=2;if(w2>w3)wr=3;}}
 var mkY=dyn(H.slice(0,n-1),L.slice(0,n-1),C.slice(0,n-1),22,0)[0];
 var ma=mean(C.slice(n-220)),ma0=mean(D.c.slice(D.c.length-220)),dv=cc/ma-1,dv0=pc0/ma0-1;
 var z480=C.slice(n-480),mu=mean(z480),sd=0;for(var i=0;i<480;i++)sd+=(z480[i]-mu)*(z480[i]-mu);sd=Math.sqrt(sd/479);var z=(cc-mu)/sd;
 var c250=C.slice(n-250),hi=-1,hiI=0;for(var i=0;i<250;i++)if(c250[i]>hi){hi=c250[i];hiI=n-250+i;}
 var wl=1e18,wdv=9;for(var i=hiI;i<n;i++){if(L[i]<wl)wl=L[i];var mi=mean(C.slice(Math.max(0,i-219),i+1));if(L[i]/mi-1<wdv)wdv=L[i]/mi-1;}
 var wdd=wl/hi-1;
 var sig=dv>=D.up?'<b style="color:#d9534f">BUY 訊號(明日收盤買進)</b>':dv<=-D.dn?'<b style="color:#2e9e5b">SELL 訊號(明日收盤賣出)</b>':'通道內,無訊號';
 if(dv>=D.up&&dv0>=D.up)sig='已在 +'+(D.up*100)+'% 之上(延續)';if(dv<=-D.dn&&dv0<=-D.dn)sig='已在 −'+(D.dn*100)+'% 之下(延續)';
 var s3=wr>=3&&wdd<=-0.20&&dv<=-0.10;
 var B=[['最低價跌幅',wdd,D.a_dd,'p',D.s_dd],['最低價乖離',wdv,D.a_dv,'p',D.s_dv],['動態週K',kW[0],D.a_wk,'k',D.s_wk],['動態月K',kM[0],D.a_mk,'k',D.s_mk],['已收完月K',D.mck,D.a_ck,'k',D.s_ck],['Z-SCORE<0',z,0,'z',0]];
 var n1=0,n2=0,rows='';B.forEach(function(r){var v=r[1],a=r[2],h1,h2,th;
  if(r[3]!='z'){th=a+r[4];h1=v<=a;h2=v<=th;}else{th=null;h1=h2=v<0;}n1+=h1;n2+=h2;
  var fv=r[3]=='p'?pc(v):r[3]=='z'?v.toFixed(2):v.toFixed(1);rows+='<tr><td>'+r[0]+'</td><td><b>'+fv+'</b></td><td>'+ok(h1)+'</td><td>'+ok(h2)+'</td></tr>';});
 var lv=D.left.map(function(x){return 'MA220−'+(x*100)+'% '+f1(ma*(1-x))+(cc<=ma*(1-x)?' ✔':'');}).join('、');
 var cr=function(k){return k[0]>k[1]?'<b style="color:#d9534f">金叉</b>':'<b style="color:#2e9e5b">死叉</b>';};
 $('cout').innerHTML='<div class=cres>'+
  '<div>假設收盤 <b>'+f1(cc)+'</b>('+pc(cc/pc0-1)+')・最高 '+f1(hh)+'・最低 '+f1(ll)+'</div>'+
  '<table><tr><th></th><th>K / D</th><th>狀態</th></tr>'+
  '<tr><td>動態日KD</td><td>'+kD[0].toFixed(1)+' / '+kD[1].toFixed(1)+'</td><td>'+cr(kD)+'</td></tr>'+
  '<tr><td>動態週KD</td><td>'+kW[0].toFixed(1)+' / '+kW[1].toFixed(1)+'</td><td>'+cr(kW)+'・K '+(kW[0]>w1?'↑':'↓')+' 連升 '+wr+' 日</td></tr>'+
  '<tr><td>動態月KD</td><td>'+kM[0].toFixed(1)+' / '+kM[1].toFixed(1)+'</td><td>'+cr(kM)+'・K '+(kM[0]>mkY?'↑':'↓')+'</td></tr></table>'+
  '<div>MA220 '+f1(ma)+'・乖離 <b>'+pc(dv)+'</b>・'+sig+'</div>'+
  '<div>Z-SCORE <b>'+z.toFixed(2)+'</b>'+(z<0?'(跌破 0)':'')+'</div>'+
  '<div>左側價位:'+lv+'</div>'+
  '<div class=s3 style="background:'+(s3?'#fde2e1':'transparent')+'">🚦 止跌訊號:週K連升 '+Math.min(wr,3)+'/3・跌幅≤−20% '+ok(wdd<=-0.2)+'・乖離≤−10% '+ok(dv<=-0.1)+'→ '+(s3?'<b style="color:#d9534f">成立</b>':'未成立')+'</div>'+
  '<table><tr><th>落底指標(台股)</th><th>試算</th><th>達平均</th><th>達寬鬆</th></tr>'+rows+'</table>'+
  '<div style="color:var(--mut)">達成平均 '+n1+'/6・達成寬鬆 '+n2+'/6(那斯達克、費半不試算)</div></div>';
}
$('cgo').addEventListener('click',run);$('cc').addEventListener('keydown',function(e){if(e.key==='Enter')run();});
})();
</script>"""


def crash_avg(d):
    """六次一般股災:窗口內最低價 ÷ 之前一年內最高收盤 − 1,回傳 (平均跌幅, 標準差)"""
    v = []
    for a, b in CRASH_WIN:
        w = d.loc[a:b]
        if w.empty: return None
        t = w.Low.idxmin()
        peak = d.Close.loc[pd.Timestamp(a) - pd.DateOffset(years=1):t].max()
        v.append(1 - w.Low.min() / peak)
    return float(np.mean(v)), float(np.std(v, ddof=1))


def wave_dd(d):
    """近一年(250 個交易日)最高收盤 → 之後到今天的最低價 的跌幅"""
    c = d.Close.dropna().iloc[-250:]
    hd = c.idxmax(); lo = d.Low.loc[hd:]
    return float(lo.min() / c.max() - 1), hd, lo.idxmin()


ALT = [("BTC-USD", "比特幣", "#f39c12", 0), ("GC%3DF", "黃金", "#c9a227", 1)]   # Yahoo 代號、名稱、顏色、價格小數位


ALT_RULE = {"比特幣": (120, 0.02, 0.0, 2, "年化 83%、最大回撤 −53%(買進持有 60%、−83%;2015/09~2026)"),
            "黃金": (200, 0.01, 0.01, 3, "年化 8.4%、最大回撤 −38%(買進持有 11.0%、−44%;2001~2026),主要是降回撤,報酬比持有低")}


def alt_rule(c, n, u, dn, cd):
    """均線進出:收盤 > MA×(1+u) 連 cd 天進場;收盤 < MA×(1−dn) 連 cd 天出場。回傳 (是否持有, 訊號清單[(日期, 進/出, 價)], MA)"""
    ma = c.rolling(n).mean(); inn, ua, ub, sig = False, 0, 0, []
    for d, v in c.items():
        m = ma[d]
        if m != m: continue
        ua = ua + 1 if v > m * (1 + u) else 0; ub = ub + 1 if v < m * (1 - dn) else 0
        if not inn and ua >= cd: inn = True; sig.append((d, "進", float(v)))
        elif inn and ub >= cd: inn = False; sig.append((d, "出", float(v)))
    return inn, sig, ma


def alt_html():
    """比特幣、黃金:近 1.5 年日線收盤 + MA60 + MA200,以及近 1/3/6 個月報酬率"""
    import time
    rows, charts, rules = [], [], []
    for sym, nm, col, dp in ALT:
        try:
            d = yahoo_hl(sym, retries=1, start=int(time.time()) - 3 * 365 * 86400, min_len=300)
            if d is None or len(d) < 260: continue
            c = d.Close; ma60 = c.rolling(60).mean(); ma200 = c.rolling(200).mean()
            last = c.index[-1]; px = float(c.iloc[-1])
            def ret(days):
                b = c[c.index <= last - pd.Timedelta(days=days)]
                return px / float(b.iloc[-1]) - 1 if len(b) else None
            rs = [ret(30), ret(91), ret(182)]
            cell = lambda r: "<td>—</td>" if r is None else f"<td style='color:{'#d9534f' if r >= 0 else '#2e9e5b'}'>{r:+.1%}</td>"
            pos = lambda ma: "—" if pd.isna(ma.iloc[-1]) else ("<b style='color:#d9534f'>上</b>" if px >= ma.iloc[-1] else "<b style='color:#2e9e5b'>下</b>")
            rows.append(f"<tr><td>{nm}</td><td>{px:,.{dp}f}<br><small style='color:#888;font-weight:400' title='價格日期(美國時間,週末也交易的比較新)'>{last:%m/%d}</small></td>{''.join(cell(r) for r in rs)}<td>{pos(ma60)}</td><td>{pos(ma200)}</td></tr>")
            rn, ru, rd, rc, rbt = ALT_RULE[nm]
            r_in, r_sig, r_ma = alt_rule(c, rn, ru, rd, rc)
            mnow = float(r_ma.iloc[-1]); ls = r_sig[-1] if r_sig else None
            st = (f"<b style='color:#d9534f'>持有</b>" + (f"・{ls[0]:%m/%d} 進場 {ls[2]:,.{dp}f}({px / ls[2] - 1:+.1%})" if ls else "")
                  + f"・收盤 < <b>{mnow * (1 - rd):,.{dp}f}</b> 連 {rc} 天出場") if r_in else (
                  f"<b style='color:#2e9e5b'>空手</b>" + (f"・{ls[0]:%m/%d} 出場 {ls[2]:,.{dp}f}" if ls else "")
                  + f"・收盤 > <b>{mnow * (1 + ru):,.{dp}f}</b> 連 {rc} 天才進場")
            rules.append(f"<div class=altr><b>{nm}</b> SMA{rn}(站上{'+' + format(ru, '.0%') if ru else ''}連{rc}天進/跌破{'-' + format(rd, '.0%') if rd else ''}連{rc}天出)→ {st}"
                         f"<small>回測:{rbt}</small></div>")
            w = c.index >= last - pd.Timedelta(days=548)                    # 近 1.5 年
            cc, a6, a2 = c[w], ma60[w], ma200[w]
            W_, H_, L_, R_, T_, B_ = 340, 112, 40, 6, 14, 13
            allv = pd.concat([cc, a6.dropna(), a2.dropna()]); lo, hi = float(allv.min()), float(allv.max()); pad = (hi - lo) * .05; lo -= pad; hi += pad
            n = len(cc); x_ = lambda i: L_ + (W_ - L_ - R_) * i / (n - 1)
            y_ = lambda v: T_ + (H_ - T_ - B_) * (hi - v) / (hi - lo)
            pl = lambda ser, colr, wd: ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.1f}" for i, v in enumerate(ser) if not pd.isna(v))
                                       + f"' fill='none' stroke='{colr}' stroke-width='{wd}'/>")
            fmt = lambda v: f"{v / 1000:,.0f}k" if v >= 10000 else f"{v:,.0f}"
            tk = "".join(f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='var(--line)' stroke-width='.7'/>"
                         f"<text x='{L_ - 3}' y='{y_(v) + 3:.1f}' font-size='9' fill='var(--mut)' text-anchor='end'>{fmt(v)}</text>"
                         for v in (lo + (hi - lo) * k / 4 for k in (0.4, 2, 3.6)))
            xl = "".join(f"<text x='{x_(i):.1f}' y='{H_ - 2}' font-size='9' fill='var(--mut)' text-anchor='{an}'>{cc.index[i]:%y/%m}</text>"
                         for i, an in ((0, "start"), (n // 2, "middle"), (n - 1, "end")))
            cx, cy = x_(n - 1), y_(px)
            _lab = [f"{d:%Y/%m/%d}\n收盤 {v:,.{dp}f}\nMA60 " + (f"{a6[d]:,.{dp}f}" if a6[d] == a6[d] else "—") + "\nMA200 " + (f"{a2[d]:,.{dp}f}" if a2[d] == a2[d] else "—")
                    for d, v in cc.items()]
            charts.append(f"<div class=altc data-note='{nm} 近 1.5 年日線:{col}=收盤、藍=MA60、紫=MA200。資料:Yahoo Finance(美元;黃金為 COMEX 期貨 GC=F;收盤日 {last:%Y-%m-%d})'>"
                          f"<div style='text-align:right;line-height:1;margin:2px 0 -2px'><button type=button class=czbtn data-t='{nm} 近 1.5 年日線' title='放大走勢圖'>🔍 放大</button></div>"
                          f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block;max-width:{W_}px'>{tk}{xl}"
                          f"<text x='{L_}' y='10' font-size='10.5' font-weight='700' fill='var(--fg)'>{nm}</text>"
                          f"<text x='{W_ - R_}' y='10' font-size='9.5' text-anchor='end'><tspan fill='{col}'>━收盤</tspan> <tspan fill='#1a5fb4'>━MA60</tspan> <tspan fill='#8e44ad'>━MA200</tspan>" + (f" <tspan fill='#c0392b'>┅MA{rn}</tspan>" if rn != 200 else "") + "</text>"
                          + pl(a2, "#8e44ad", 1.3) + pl(a6, "#1a5fb4", 1.3)
                          + (pl(r_ma[w], "#c0392b", 1.2).replace("/>", " stroke-dasharray='4 2'/>") if rn != 200 else "") + pl(cc, col, 1.6)
                          + "".join((f"<path d='M{x_(cc.index.get_loc(d)):.1f},{y_(v) + 4:.1f} l-4,7 h8z' fill='#d9534f'><title>{nm} 規則進場 {d:%Y/%m/%d} {v:,.{dp}f}</title></path>" if t == "進" else
                                     f"<path d='M{x_(cc.index.get_loc(d)):.1f},{y_(v) - 4:.1f} l-4,-7 h8z' fill='#2e9e5b'><title>{nm} 規則出場 {d:%Y/%m/%d} {v:,.{dp}f}</title></path>")
                                    for d, t, v in r_sig if d in cc.index)
                          + f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='3' fill='{col}' stroke='#fff' stroke-width='1'/></svg></div>")
        except Exception as e:
            print("BTC/黃金 失敗", sym, e)
    if not rows: return ""
    return ("<div class=altb><div><b>₿ 比特幣・黃金</b> <span>美元・近 1.5 年日線</span></div>"
            "<table><tr><th></th><th>價格</th><th>1月</th><th>3月</th><th>6月</th><th>MA60</th><th>MA200</th></tr>"
            + "".join(rows) + "</table>" + "".join(rules)
            + "<small class=altn>▲ 規則進場 ▼ 規則出場(標在下圖)。每次進出以收盤價計,含 0.1% 手續費;歷史回測,不是投資建議。</small>"
            + "".join(charts) + "</div>")


FX_X = {"EURTWD%3DX": ("EURUSD%3DX", 1), "GBPTWD%3DX": ("GBPUSD%3DX", 1), "AUDTWD%3DX": ("AUDUSD%3DX", 1), "CNYTWD%3DX": ("CNY%3DX", -1), "THBTWD%3DX": ("THB%3DX", -1), "KRWTWD%3DX": ("KRW%3DX", -1)}      # Yahoo 直接報價缺資料時,用美元交叉算


def fx_hl(sym, start, min_len):
    """匯率日線。歐元、英鎊、人民幣對台幣:直接報價不夠長或太舊時,改用美元交叉匯率(歐元/美元 × 美元/台幣;美元/台幣 ÷ 美元/人民幣)"""
    d = None if sym.startswith("KRW") else yahoo_hl(sym, retries=1, start=start, min_len=min_len)      # 韓元直接報價小數位太少,固定用美元交叉
    if sym not in FX_X: return d
    if d is not None and len(d) >= min_len and (pd.Timestamp.now() - d.index[-1]).days <= 6: return d
    s2, p = FX_X[sym]; a = yahoo_hl(s2, retries=1, start=start, min_len=min_len); t = yahoo_hl("TWD%3DX", retries=1, start=start, min_len=min_len)
    if a is None or t is None: return d
    x = (t.Close * a.Close ** p).dropna()
    print(f"匯率 {sym}:直接報價不足,改用美元交叉匯率 {len(x)} 天")
    return pd.DataFrame({"Low": x, "Close": x}) if len(x) >= min_len else d


# 匯率位置回測(美國聯準會 H.10 每日匯率,2007/1~2025/12 出現的位置,隔天換、抱 12 個月,扣成本 0.47%,同一位置 20 個交易日內不重複):便宜(含超便宜)/隨時/貴(含超貴) → 筆數, 平均%, 勝率%, 賺賠比, 最差一成%, 2007~2016 平均, 2017~2025 平均
FX_BT = {"usd": [(79, 2.0, 62, 1.52, -5.4, 1.8, 2.2), (238, -0.4, 49, 0.86, -7.4, -1.1, 0.3), (59, -2.4, 34, 0.62, -7.9, -3.1, -1.6)],
         "jpy": [(118, -2.4, 31, 1.1, -12.1, 0.3, -4.6), (238, -1.9, 37, 0.98, -12.9, -0.2, -3.8), (59, 0.0, 58, 0.73, -11.2, 0.4, -8.1)],
         "eur": [(121, 1.4, 63, 1.05, -7.4, 0.0, 3.2), (238, -1.2, 45, 0.77, -10.2, -2.6, 0.3), (62, -1.9, 45, 0.57, -12.0, -3.5, 0.5)],
         "gbp": [(125, -0.1, 44, 1.2, -9.0, -2.4, 2.3), (238, -2.3, 39, 0.68, -11.5, -5.0, 0.6), (65, -5.4, 32, 0.33, -19.2, -11.5, 1.0)],
         "aud": [(119, 1.3, 44, 1.82, -10.9, 1.7, 1.1), (238, -1.2, 39, 1.1, -12.0, -1.4, -1.0), (72, -4.2, 39, 0.51, -20.4, -3.5, -9.4)],
         "cny": [(61, 1.4, 51, 2.18, -2.9, -2.8, 1.7), (238, 0.2, 51, 1.05, -7.0, 0.2, 0.2), (106, -0.7, 43, 0.95, -8.1, -0.2, -3.3)],
         "krw": [(119, -0.1, 47, 1.09, -7.5, 3.1, -1.1), (238, -2.5, 37, 0.66, -9.3, -2.6, -2.3), (45, -7.8, 9, 0.32, -19.6, -7.8, None)],
         "thb": [(75, 1.3, 61, 1.5, -4.0, -0.3, 3.2), (238, -0.5, 46, 0.93, -7.7, -1.5, 0.7), (64, -3.4, 28, 0.7, -9.4, -5.9, -1.5)]}


def fx_bt_html(key, nm):
    """匯率卡裡的回測表(預設收合)"""
    b = FX_BT.get(key)
    if not b: return ""
    f = lambda v: "–" if v is None else f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b'}'>{v:+.1f}%</span>"
    tr = "".join(f"<tr><td style='text-align:left'>{t}</td><td>{x[0]}</td><td><b>{f(x[1])}</b></td><td>{x[2]}%</td><td>{x[3]:.2f}</td><td>{f(x[4])}</td><td>{f(x[5])} / {f(x[6])}</td></tr>" for t, x in zip(("便宜時買", "隨時買", "貴時買"), b))
    g = b[0][1] - b[1][1]
    msg = (f"便宜時買{nm},平均還是虧,也沒有比隨時買好。便宜只代表位置低,不代表會漲,要用再換就好。" if key == "jpy" else
           f"便宜時買比隨時買平均好 {g:.1f}%" + (",但平均還是沒有賺到價差,適合要用錢的人分批換。" if b[0][1] <= 0 else "。") + ("貴的時候買,平均是虧的。" if b[2][1] < -.5 else ""))
    return (f"<details class=fxbt style='margin:4px 0;font-size:12px'><summary style='cursor:pointer;color:#1a5fb4;font-weight:700'>📋 回測:便宜時買{nm}有用嗎?</summary><div style='margin:4px 0'>{msg}</div>"
            "<div style='overflow-x:auto'><table style='border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;font-size:11.5px'><tr style='color:var(--mut)'><th style='text-align:left'>時機</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>前段/後段</th></tr>"
            f"{tr}</table></div><small style='color:var(--mut)'>2007~2025 年,換了抱 12 個月的匯差,已扣成本 0.47%,不含利息。前段 2007~2016、後段 2017~2025。筆數有重疊,實際的行情次數少很多。旅遊換現鈔的價差通常更大。資料:美國聯準會每日匯率。歷史統計,不是投資建議。</small></details>")


def usd_val_html(sym="TWD%3DX", nm="美金", rng=(20, 45), dec=2, bt=True, key="usd", title="美元/台幣", ic="💲", pdec=3):
    """美金貴不貴:美元/台幣在近 5 年均線的第幾個標準差 → 超便宜/便宜/合理/貴/超貴(方便換匯參考)
    回測 2010~2026(之後 12 個月美元/台幣):> +2σ 平均 −2.8%、上漲機率 20%;+1~+2σ −1.3%、44%;±1σ +1.1%、61%;−2~−1σ +1.9%、60%;< −2σ +2.1%、60%"""
    import time
    try:
        d = fx_hl(sym, int(time.time()) - int(5.3 * 365 * 86400), 900)
        if d is None or len(d) < 900: return ""
        c = d.Close.dropna(); c = c[(c > rng[0]) & (c < rng[1])]
        med = c.rolling(5, center=True, min_periods=3).median(); c = c[(c / med - 1).abs() <= 0.015]     # Yahoo 匯率偶有錯誤跳點,先濾掉
        w = c[c.index >= c.index[-1] - pd.DateOffset(years=5)]
        m, sd, px = float(w.mean()), float(w.std()), float(c.iloc[-1]); z = (px - m) / sd
        cuts = [m - 2 * sd, m - sd, m + sd, m + 2 * sd]
        zones = [("超便宜", "#1a7f37"), ("便宜", "#5cb85c"), ("合理", "#999"), ("貴", "#e67e22"), ("超貴", "#d9534f")]
        k = sum(px > x for x in cuts); lab, colr = zones[k]
        FXQ[key] = dict(nm=title, ic=ic, px=px, dec=pdec, cdec=dec, z=z, m=m, sd=sd, k=k, zones=zones, base="5 年均線",
                                           d1=float(c.iloc[-1] / c.iloc[-2] - 1), m1=float(c.iloc[-1] / c[c.index <= c.index[-1] - pd.DateOffset(months=1)].iloc[-1] - 1), day=c.index[-1])
        tip = {0: f"{nm}很便宜,適合分批買{nm}", 1: f"{nm}偏便宜,可以分批買{nm}", 2: "價位正常,有需要再換", 3: f"{nm}偏貴,先不急著買,手上{nm}可考慮換回台幣", 4: f"{nm}很貴,適合分批把{nm}換回台幣"}[k]
        pct = float((w < px).mean())
        # 刻度條:30~36 依區間畫 5 段
        lo_, hi_ = m - 3 * sd, m + 3 * sd; W_ = 300
        xs = lambda v: 4 + (W_ - 8) * (min(max(v, lo_), hi_) - lo_) / (hi_ - lo_)
        edges = [lo_] + cuts + [hi_]
        bar = "".join(f"<rect x='{xs(edges[i]):.1f}' y='4' width='{xs(edges[i + 1]) - xs(edges[i]):.1f}' height='8' fill='{zones[i][1]}' opacity='{1 if i == k else .35}'/>"
                      f"<text x='{(xs(edges[i]) + xs(edges[i + 1])) / 2:.1f}' y='24' font-size='9' text-anchor='middle' fill='{zones[i][1]}'>{zones[i][0]}</text>" for i in range(5))
        bar += "".join(f"<text x='{xs(v):.1f}' y='34' font-size='8.5' text-anchor='middle' fill='var(--mut)'>{v:.{dec}f}</text>" for v in cuts)
        bar += f"<path d='M{xs(px) - 4:.1f},0 L{xs(px) + 4:.1f},0 L{xs(px):.1f},5Z' fill='#222'/><line x1='{xs(px):.1f}' x2='{xs(px):.1f}' y1='3' y2='13' stroke='#222' stroke-width='1.6'/>"
        if key == "jpy" and k < 2: tip = "日圓位置偏低,但回測便宜時買一年後平均還是虧,要用再分批換就好"
        note = (f"{title}(1 {nm}換多少台幣)在近 5 年均線 ±1、±2 個標準差的位置。匯率方向只是機率,適合分批換匯參考。"
                + {"usd": "數字是 Yahoo TWD=X 即期中價,銀行牌告賣出價通常再高約 0.1~0.2。", "jpy": "數字是 Yahoo JPYTWD=X 即期中價,銀行牌告賣出價通常再高約 0.002~0.004。"}.get(key, f"數字是 Yahoo {title} 即期中價,銀行牌告賣出價會再高一些。"))
        return (f"<div class=usdv title='{note}' style='margin:2px 0 4px;font-size:12.5px;line-height:1.45'>{ic} {nm}價位 <b>{px:.{dec}f}</b>:"
                f"<b style='color:{colr};font-size:14px'>{lab}</b> <small style='color:var(--mut)'>(5 年均線 {z:+.1f}σ・近 5 年 {pct:.0%} 的時間比現在便宜)</small>"
                f"<br><small style='color:{colr}'>{tip}</small>"
                f"<svg viewBox='0 0 {W_} 36' width='100%' style='display:block;max-width:{W_}px;margin-top:2px'>{bar}</svg>"
                f"<small style='color:var(--mut)'>5 年均 {m:.{dec}f}|超便宜 &lt; {cuts[0]:.{dec}f}|便宜 &lt; {cuts[1]:.{dec}f}|貴 &gt; {cuts[2]:.{dec}f}|超貴 &gt; {cuts[3]:.{dec}f}</small></div>" + fx_bt_html(key, nm))
    except Exception as e:
        print(nm + "價位失敗", e); return ""


FXQ = {}                                                     # 匯率卡算好的位置,給表頭「匯率區」用


def fx_zone_html():
    """表頭匯率區:美元、日圓、歐元、英鎊、澳幣、人民幣、韓元、泰銖對台幣,加美元指數,各一條橫條(±1σ、±2σ 五段)+ 現在位置;點一下跳到匯率卡"""
    rows = ""
    for k in ("usd", "jpy", "eur", "gbp", "aud", "cny", "krw", "thb", "dxy"):
        q = FXQ.get(k)
        if not q: continue
        z, zs = q["z"], q["zones"]; lab, colr = zs[q["k"]][:2]; at = lambda v: min(max((v + 3) / 6 * 100, 1), 99)
        seg = "".join(f"<i style='left:{at(a) if a > -3 else 0:.2f}%;width:{(b - a) / 6 * 100:.2f}%;background:{c[1]};opacity:{1 if i == q['k'] else .32}'></i>" for i, (a, b, c) in enumerate(zip((-3, -2, -1, 1, 2), (-2, -1, 1, 2, 3), zs)))
        num = "".join(f"<u style='left:{at(a):.2f}%'>{q['m'] + a * q['sd']:.{q['cdec']}f}</u>" for a in (-2, -1, 1, 2))
        up = lambda v: f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else '#777'}'>{v:+.1%}</span>"
        tip = f"{q['nm']} {q['px']:.{q['dec']}f}({q['day']:%m/%d})\n{q['base']} {z:+.1f}σ → {lab}\n" + "|".join(f"{c[0]} {'<' if i < 2 else '>' if i > 2 else ''} {q['m'] + a * q['sd']:.{q['cdec']}f}" for i, (a, c) in enumerate(zip((-2, -1, 0, 1, 2), zs)) if i != 2) + "\n點一下看走勢圖"
        rows += (f"<a href='#' class=fxr data-fk={k} title='{tip}'><b class=fxn>{q['ic']} {q['nm']}</b><span class=fxv><b>{q['px']:.{q['dec']}f}</b><small>1 月 {up(q['m1'])}</small></span>"
                 f"<span class=fxbar>{seg}<em style='left:{at(z):.2f}%'></em>{num}</span><span class=fxl style='background:{colr}'>{lab}</span></a>")
    if not rows: return ""
    return ("<style>.fxz{border:1px solid #b9cdea;background:#f4f8fe;border-radius:12px;padding:6px 10px 4px;margin-top:10px}.fxz .gh small{color:#888;font-weight:400}"
            ".fxr{display:grid;grid-template-columns:104px 74px minmax(0,1fr) 58px;gap:0 10px;align-items:center;text-decoration:none;color:#333;padding:5px 2px 3px;border-top:1px solid #e1eaf6;font-size:13px}.fxr:hover{background:#eaf2fd}"
            ".fxn{color:#1a3f7a;white-space:nowrap}.fxv{line-height:1.15;text-align:right}.fxv b{font-size:15px;display:block}.fxv small{font-size:10.5px;color:#888;white-space:nowrap}"
            ".fxbar{position:relative;height:27px;display:block}.fxbar i{position:absolute;top:5px;height:9px}.fxbar em{position:absolute;top:0;width:3px;height:17px;background:#222;border-radius:2px;margin-left:-1.5px}"
            ".fxbar em::before{content:'';position:absolute;left:-4px;top:-3px;border:5.5px solid transparent;border-top-color:#222}.fxbar u{position:absolute;top:16px;transform:translateX(-50%);font-size:9.5px;color:#888;text-decoration:none}"
            ".fxl{color:#fff;font-weight:800;border-radius:999px;text-align:center;padding:2px 0;font-size:12.5px}@media(max-width:520px){.fxr{grid-template-columns:1fr auto 58px;gap:3px 10px}.fxv{display:flex;align-items:baseline;gap:6px}.fxbar{grid-column:1/-1;grid-row:2;margin:0 4px}}</style>"
            "<div class=fxz><div class=gh>💱 匯率區 <small>▼ 現在位置・點一下看走勢</small></div>" + rows + "</div>"
            "<script>document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('.fxr');if(!a)return;e.preventDefault();var b=document.querySelector('.fxtg button[data-k='+a.dataset.fk+']');"
            "if(b){b.click();b.closest('.fxb').scrollIntoView({behavior:'smooth',block:'center'})}});</script>")


# ── 6/6 出場後「廣度背離」或「收盤跌破年線 MA220」哪個先到 → 隔天買反1(00632R)(2027/01 加入年線:接起來 2.21 → 3.00 倍,回撤都是 −14%);訊號之前先出現 ▲廣度回升(上市 <11% 後站上 15%)就不買。距一年高點跌 15% 賣 1/3,跌 25% 或收盤站上 MA10 賣剩下。回測 2004~2026 共 6 次
INV66_BT = [("<b>跌 15% 賣 1/3,跌 25% 或站上 MA10 賣剩下;站回年線 +2% 全賣</b>", "9", "<b>+13.9%</b>", "89%", "2.89", "+2%", "+9.6%", "+19.1%"), ("跌 15% 賣一半,其餘同上", "9", "+12.6%", "89%", "2.63", "+2%", "+9.2%", "+16.7%"),
            ("跌 15% 全賣", "9", "+8.6%", "89%", "1.85", "+3%", "+8.0%", "+9.4%"), ("對照:沒有「站回年線」這條", "9", "+13.4%", "89%", "1.73", "+1%", "+8.9%", "+19.1%"),
            ("固定抱 60 個交易日", "9", "+6.9%", "67%", "2.16", "−6%", "+9.3%", "+4.0%"), ("抱到 6/6 買回", "9", "−0.8%", "33%", "1.68", "−10%", "0.0%", "−1.9%"),
            ("對照:只等背離(舊規則)", "6", "+14.5%", "83%", "6.45", "+4%", "+9.9%", "+19.1%"), ("對照:背離或跌破季線(太早買)", "9", "+6.9%", "67%", "3.53", "−4%", "+4.3%", "+10.3%"),
            ("對照:只等背離,有 ▲廣度回升也照買", "7", "+12.8%", "86%", "5.53", "0%", "+8.0%", "+19.1%"), ("對照:▲廣度回升之後才背離(現在不買)", "3", "<b>+2.9%</b>", "67%", "1.15", "−5%", "+7.7%", "−6.7%"),
            ("對照:出場隔天就買,同第一列賣法", "10", "+7.8%", "80%", "2.89", "−2%", "+3.9%", "+13.7%"), ("對照:6/6 持有中的背離,抱 60 日", "12", "<b>−7.3%</b>", "8%", "0.19", "−11%", "−6.5%", "−8.8%")]
INV66_EACH = "2007/10/29 +16.8%、2011/06/01 +15.6%、2014/12/29 −2.8%、2021/06/29 +11.4%、2024/10/18 +21.9%、2026/09/22 +24.0%"


ESC_JS = """<script>(function(){
/* 全站統一:按 Esc 關掉最上面那一層彈窗(一次關一層),效果和按 × 相同 */
function top_(){var b=null,bz=-1;[].forEach.call(document.querySelectorAll('div'),function(e){if(!e.offsetWidth||e.offsetWidth<innerWidth*.9||e.offsetHeight<innerHeight*.9)return;var c=getComputedStyle(e);if(c.position!=='fixed'||c.display==='none'||c.visibility==='hidden'||c.pointerEvents==='none')return;
var z=0;for(var x=e;x&&x!==document.body;x=x.parentElement){var q=getComputedStyle(x);if(q.position!=='static'&&q.zIndex!=='auto')z=Math.max(z,+q.zIndex||0)}if(z>bz||(z===bz&&b&&(b.contains(e)||b.compareDocumentPosition(e)&4))){b=e;bz=z}});return b}
function vis(e){return e.isConnected&&e.offsetWidth>0&&getComputedStyle(e).display!=='none'}
window.addEventListener('keydown',function(e){if(e.key!=='Escape'||e.isComposing||e.ctrlKey||e.altKey||e.metaKey)return;
var t=e.target,d=document.getElementById('fvcd');if(d&&d.offsetWidth&&t&&t.id==='fvcq')return;var cal=document.querySelector('.fdcal,#fdcal');if(cal&&cal.offsetWidth)return;
var m=top_();if(!m){var b=document.getElementById('tipbox');if(b&&vis(b))b.style.display='none';return}
e.stopImmediatePropagation();e.preventDefault();if(t&&t.blur&&m.contains(t))t.blur();
m.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true}));
if(vis(m)){var x=[].filter.call(m.querySelectorAll('button,a,span,b'),function(q){return /^[×✕✖xX]( ?關閉)?$/.test(q.textContent.trim())&&q.offsetWidth})[0];if(x)x.click()}
if(vis(m)){if(m.classList.contains('on'))m.classList.remove('on');if(vis(m))m.style.display='none'}},true)})();</script>"""
# 各區標題:滿版色條 + 白色大字,一眼看出是標題(內容的燈是圓角膠囊,標題是頂到邊的色條)
HEAD_CSS = (".gbx>.gh,.fxz>.gh,.lbox>.lampp>.lph{margin:-6px -10px 7px!important;padding:7px 12px!important;border-radius:10px 10px 0 0;color:#fff!important;font-size:16.5px!important;font-weight:800!important;line-height:1.35;letter-spacing:.5px}"
            ".lbox>.lampp>.lph>b{color:#fff!important;font-size:16.5px!important}.gbx>.gh small,.fxz>.gh small,.lbox>.lampp>.lph>small{color:rgba(255,255,255,.88)!important;font-size:12.5px!important;font-weight:500!important;letter-spacing:0}"
            ".g1>.gh{background:#0e7490}.g1.gbx{border-color:#0e7490;background:#f2fafc}.g2>.gh{background:#6a3fb5}.g2.gbx{border-color:#6a3fb5;background:#faf7ff}.fxz>.gh{background:#1a5fb4}.fxz{border:1.5px solid #1a5fb4!important}"
            ".lbox>.lb1>.lph{background:#b8480a}.lbox>.lb1{border-color:#b8480a!important}.lbox>.lb2>.lph{background:#1f7a4d}.lbox>.lb2{border-color:#1f7a4d!important}.lbox>.lb3>.lph{background:#465a73}.lbox>.lb3{border-color:#465a73!important}")


_ZL = ":where(a,span,div:not(.lph):not(#trim))"
Z_CSS = (                                                    # 統一亮燈:data-z=1(條件全部符合)→ 高檔亮綠、低檔亮紅、其他亮藍;data-z=s(該賣了)→ 橘;沒有 data-z = 還沒符合 → 一律灰
    f".lbox .lb1.lb1>{_ZL},.lbox .lb2.lb2>{_ZL},.lbox .lb3.lb3>{_ZL},.lbox .lb1.lb1>.iv6>summary{{background:#f3f4f6!important;color:#4b5563!important;border:1.5px solid #d0d5db!important;box-shadow:none!important;animation:none!important;font-weight:600!important}}"
    f".lbox .lb1.lb1>{_ZL} *,.lbox .lb2.lb2>{_ZL} *,.lbox .lb3.lb3>{_ZL} *,.lbox .lb1.lb1>.iv6>summary *{{color:inherit!important}}"
    ".lbox .lb1.lb1>[data-z='1'],.lbox .lb1.lb1>.iv6>summary[data-z='1']{background:#0a8f3c!important;color:#fff!important;border-color:#0a8f3c!important;box-shadow:0 0 0 3px #a9e0bd!important;font-weight:800!important}"
    ".lbox .lb2.lb2>[data-z='1']{background:#e60000!important;color:#fff!important;border-color:#e60000!important;box-shadow:0 0 0 3px #f6b3b1!important;font-weight:800!important}"
    ".lbox .lb3.lb3>a>span[style*=border-radius]{background:#fff!important;border:1.5px solid #aeb6c0}"
    ".lbox .lb3.lb3>[data-z='1']{background:#1a5fb4!important;color:#fff!important;border-color:#1a5fb4!important;box-shadow:0 0 0 3px #b3d0f2!important;font-weight:800!important}.lbox .lb3.lb3>[data-z='1']>span[style*=border-radius]{color:#1a5fb4!important;border-color:#fff}"
    ".lbox .lb1.lb1>.iv6>summary[data-z='s'],.lbox .lb2.lb2>[data-z='s']{background:#e67e22!important;color:#fff!important;border-color:#e67e22!important;box-shadow:0 0 0 3px #f8d3ae!important;font-weight:800!important}")


TRI_SELL = [("<b>下一次 6/6 出場</b>", 9, "<b>+53.4%</b>", "100%", "沒虧過", "+21.5%", "+37.7%", "+84.8%", "約 20 個月"), ("抱滿 12 個月就賣", 9, "+41.4%", "100%", "沒虧過", "+11.2%", "+27.8%", "+68.5%", "12 個月"),
            ("抱滿 6 個月就賣", 9, "+20.9%", "100%", "沒虧過", "+4.5%", "+17.0%", "+28.8%", "6 個月"), ("抱滿 3 個月就賣", 9, "+10.5%", "78%", "7.9", "−1%", "+7.2%", "+17.0%", "3 個月"),
            ("6/6 出場,或從高點回落 15%", 9, "+45.0%", "89%", "9.7", "+9.8%", "+25.1%", "+84.8%", "約 15 個月"), ("6/6 出場,或從高點回落 10%", 9, "+25.7%", "67%", "7.6", "−7%", "+6.1%", "+64.9%", "約 11 個月"),
            ("對照:隨便一天買,抱到 6/6 出場", "4,792", "+22.4%", "86%", "6.4", "−2%", "+12.8%", "+38.2%", "約 14 個月")]


def tri_sell(px, days, top, ex6, hold):
    """落底組合(第 1~7 名)買進後的賣出規則:下一次 6/6 出場,或收盤跌破平均買價 15%(保險)→ 隔天全賣。
    days/top = 每天是否成立;60 個交易日內算同一批。→ (說明 html, 剛觸發賣出時的燈號文字)"""
    st, last = None, -999
    for i, t in enumerate(top):
        if t and (i == 0 or not top[i - 1]) and i - last >= 60: st = last = i
    now = chip = ""
    if st is not None:
        d0 = days[st]; q = px[px.index > d0]; bq = q.iloc[:5]
        if len(bq):
            avg = len(bq) / float((1 / bq).sum()); stop = avg * .85; aft = q.iloc[len(bq):]; c = float(q.iloc[-1])
            a = next((d for d in sorted(ex6) if d > d0), None); b = next((d for d, v in aft.items() if v <= stop), None)
            hit = min([d for d in (a, b) if d is not None], default=None)
            head = f"<b>{d0:%Y/%m/%d} 亮燈那批</b>(假設隔天起分 5 天買,均價 {avg:,.0f})"
            if hit is None:
                now = (f"<div class='sn h'>{head}<br><b class=sg>現在:續抱,還不用賣</b>　大盤 {c:,.0f},迄今 <b>{(c / avg - 1) * 100:+.1f}%</b>"
                       f"<br>① 6/6:{'持有中,出場就賣' if hold else '還在上一次的「出場中」,那不是叫你賣這批。要等全部買回之後,下一次再出場才賣'}"
                       f"<br>② 停損價 <b>{stop:,.0f}</b>:收盤跌破就賣,離現在還有 {(1 - stop / c) * 100:.1f}%</div>")
            else:
                why = "6/6 出場" if hit == a else f"收盤跌破停損價 {stop:,.0f}"; n = int((px.index > hit).sum()); p1 = float(px[px.index > hit].iloc[0]) if n else None
                now = (f"<div class='sn s'>{head}<br><b class=sr>{hit:%Y/%m/%d} {why} → {'明天全部賣出' if n == 0 else '該賣了,還沒賣的趕快賣' if n < 5 else '已經賣出,這批結束'}</b>"
                       + (f"　隔天賣約 <b>{(p1 / avg - 1) * 100 - .47:+.1f}%</b>(扣成本)" if p1 else "") + "</div>")
                if n < 5: chip = f"落底那批該賣了({hit:%m/%d} {'6/6 出場' if hit == a else '跌破停損'})"
            print(f"落底賣出規則:{d0:%Y-%m-%d} 均價 {avg:,.0f} 停損 {stop:,.0f} 觸發 {hit}")
    H = ("賣法", "筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起", "抱多久(中位)")
    h = ("<div class=sel><div class=sh>🔔 買了之後,什麼時候賣?</div><div class=ss><b>下面兩個,先到哪個就照哪個。收盤確認,隔天全部賣出。</b></div>"
         "<div class=sr2><div><i>①</i><b>下一次 6/6 出場</b><span>過熱轉弱 6 項連續 3 天全中。這是主要的賣點</span></div><div><i>②</i><b>跌破平均買價 15%</b><span>停損,只是保險。例:均價 40,000,收盤低於 34,000 就賣</span></div></div>"
         "<div class=ss>✋ <b>這些情況不用賣</b>:燈熄了、組合結束、大盤從高點回檔 10%。賣掉之後,等下一次落底組合亮燈再買。</div>" + now
         + "<details><summary>為什麼這樣賣?看回測</summary><div style='overflow-x:auto'><table><tr>" + "".join(f"<th>{x}</th>" for x in H) + "</tr>" + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in z) + "</tr>" for z in TRI_SELL) + "</table></div>"
         "<div>・抱到 6/6 出場賺最多。早早賣掉或回檔 10% 就跑,會錯過後面的大漲。<br>・停損 15% 在這 9 次都沒碰到(途中最深比均價低約 10%),所以有沒有加它成績一樣。它是防以後遇到更大的跌勢,不保證有用。<br>"
         "・2006 年底起,第 1~7 名亮燈,60 個交易日內算同一批,隔天起分 5 天買加權指數,扣成本 0.47%,不含股息。<b>只有 9 次,名次也是用同一段歷史排的,數字偏樂觀。</b>歷史統計/回測,不是投資建議。</div></details></div>"
         "<style>.sel{border:2px solid #d9534f;border-radius:10px;margin:8px 0;background:#fffafa;font-size:14px;padding:8px 12px;color:#222}.sel .sh{font-size:16px;font-weight:800;color:#b3261e}.sel .ss{margin:3px 0}.sr2{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:6px 0}"
         ".sr2>div{background:#fff;border:1.5px solid #eeb4ae;border-radius:9px;padding:6px 10px}.sr2 i{font-style:normal;font-weight:900;color:#b3261e;margin-right:4px}.sr2 b{font-size:15px;color:#b3261e}.sr2 span{display:block;font-size:13px;color:#555}"
         ".sn{border-radius:9px;padding:6px 10px;margin:6px 0;line-height:1.7}.sn.h{background:#eef5fd;border:1.5px solid #a9c8ec}.sn.s{background:#fff0dd;border:2px solid #e67e22}.sg{color:#1a5fb4;font-size:15px}.sr{color:#b35300;font-size:15px}.sel summary{cursor:pointer;color:#1a5fb4;font-weight:700}.sel details>div{color:#444;font-size:13px}"
         ".sel table{border-collapse:collapse;width:100%;margin:4px 0}.sel th,.sel td{padding:4px 7px;border-bottom:1px solid #f0dcda;text-align:right;white-space:nowrap;color:#222}.sel th:first-child,.sel td:first-child{text-align:left}.sel tr:last-child td{background:#f3f4f6}@media(max-width:600px){.sr2{grid-template-columns:1fr}}</style>")
    return h, chip


def lamp_blocks(high, low, other, note=""):
    """訊號燈分三塊:高檔(過熱 → 出場 → 反1)、低檔(落底、止跌)、其他(趨勢、估值)。每塊各自是 .lampp,原本的樣式都沿用"""
    css = ("<style>.lbox{width:430px;flex:none;display:flex;flex-direction:column;gap:8px;margin:0 0 8px}.lbox>.lampp{width:100%;margin:0}.lbox .lb1{background:#fff7f1;border-color:#f0b48a}.lbox .lb2{background:#f2faf5;border-color:#a9d8ba}.lbox .lb3{background:#f7f9fc;border-color:#c9d6e6}"
           ".lbox .lb1 .lph b{color:#b8480a}.lbox .lb2 .lph b{color:#1f7a4d}.lbox .lb3 .lph b{color:#33557d}.lbox .lph{margin-bottom:6px}.lbox .lb3>a>span{display:inline-block}.lbox .lph b{font-size:14.5px}.lbox .lph small{font-weight:400;color:#777}" + HEAD_CSS + Z_CSS + "@media(max-width:1000px){.lbox{width:100%}}</style>")
    bk = lambda k, t, sub, L: f"<div class='lampp lb{k}'><div class=lph><b>{t}</b> <small>{sub}</small></div>{''.join(L)}</div>"
    return (css + "<div class=lbox>" + bk(1, "▲ 高檔訊號燈", "條件全部符合才亮綠燈", high) + bk(2, "▼ 低檔訊號燈", "條件全部符合才亮紅燈", low) + bk(3, "📊 其他訊號燈", "條件全部符合才亮藍燈", other) + note + "</div>")


GS_HTML = r"""<div class=gsw><input id=gsq type=search placeholder="🔍 搜尋股票、ETF、基金、功能" title="名稱、代號、關鍵字都可以,例如 2330、高股息、融資、匯率;用空格隔開 = 都要符合" autocomplete=off aria-label="全站搜尋"><div id=gsr></div></div>
<style>.gsr{display:flex;align-items:center;gap:6px 14px;flex-wrap:wrap;width:100%}.gsw{position:relative;flex:1 1 230px;max-width:340px;min-width:0}#gsq{width:100%;box-sizing:border-box;border:1.5px solid #1a5fb4;border-radius:999px;padding:6px 14px;font-size:14px;background:var(--bg);color:var(--fg)}
#gsr{display:none;position:absolute;left:0;top:calc(100% + 4px);z-index:900;width:min(430px,calc(100vw - 32px));max-height:min(64vh,520px);overflow:auto;background:var(--bg);color:var(--fg);border:1px solid #b9cdea;border-radius:12px;box-shadow:0 8px 28px rgba(0,0,0,.22);padding:4px 0;font-size:14px}
#gsr .gt{padding:6px 14px 2px;font-size:12px;color:var(--mut);font-weight:700}#gsr .gi{display:flex;justify-content:space-between;gap:10px;padding:7px 14px;cursor:pointer;line-height:1.35}#gsr .gi.on,#gsr .gi:hover{background:#eaf2fd;color:#123}#gsr .gi small{color:#888;white-space:nowrap}#gsr .gm{color:#1a5fb4;font-weight:700}#gsr .gn{padding:10px 14px;color:var(--mut)}@media(max-width:620px){.gsw{flex-basis:100%;max-width:none}#gsq{font-size:16px}}</style>
<script>(function(){var I=document.getElementById('gsq'),R=document.getElementById('gsr'),A=[],K=-1,S=null,F=null,LQ=null;
function n(x){return String(x||'').toLowerCase().replace(/臺/g,'台')}function E(t){return String(t).replace(/[&<>"']/g,function(c){return '&#'+c.charCodeAt(0)+';'})}
// 功能:頁面上的按鈕、燈號、標題;補幾個常用的別名
var AL=[['.nkopen','裸K 個股 查詢 K線'],['.fdopen','ETF 基金 績效 排名 估值 殖利率 股息 存股 打底起漲'],['.fyopen','飆股 平台突破'],['.sgopen','族群 產業 熱度'],['.cbopen','景氣循環'],['.qcmopen','原物料 金屬 能源 黃金 石油 銅 航運 商品'],['.spopen','美股 S&P 產業 本益比'],['.kzbtn','台股 大盤 加權 K線 放大 日線 週線 月線'],['.mbzb','廣度 月線 季線 年線 上市 上櫃'],['#instcard','三大法人 外資 投信 自營商 期貨'],['#iv6','反1 00632R 廣度背離'],['#pecard','大盤 本益比 股價淨值比 河流圖'],['.fxr[data-fk=usd]','匯率 美元 台幣'],['.fxr[data-fk=jpy]','匯率 日圓 日幣'],['.fxr[data-fk=eur]','匯率 歐元 歐洲'],['.fxr[data-fk=gbp]','匯率 英鎊 英國'],['.fxr[data-fk=aud]','匯率 澳幣 澳洲'],['.fxr[data-fk=cny]','匯率 人民幣 中國'],['.fxr[data-fk=krw]','匯率 韓元 韓圜 韓國'],['.fxr[data-fk=thb]','匯率 泰銖 泰國'],['.fxr[data-fk=dxy]','匯率 美元指數'],['#ntc','聲明 免責 資料來源']];
function lab(e){var c=e.childNodes[0],t=c&&c.nodeType===3&&c.textContent.trim().length>2?c:(e.querySelector('.fxn,summary b,b.t,b')||e);t=t.textContent.replace(/\s+/g,' ').trim();return t.length>30?t.slice(0,30)+'…':t}
function feats(){if(F)return F;F=[];var seen=[];function add(e,k){if(!e||seen.indexOf(e)>=0||e.closest('#gsr,.gsw'))return;var l=lab(e);if(!l||l.length<2)return;seen.push(e);F.push({e:e,l:l,t:n(l+' '+(k||''))})}
 AL.forEach(function(a){add(document.querySelector(a[0]),a[1])});document.querySelectorAll('.hnav a,.lampp>a,.lampp>details,.kdchip,h2,.yrbtn,.czbtn').forEach(function(e){if(e.closest('.fdbig,.fdm,[data-lz]'))return;add(e,(e.getAttribute('title')||'').slice(0,60))});return F}
function stocks(){if(!S){var x=document.getElementById('nklk');if(x)try{S=JSON.parse(x.textContent).map(function(r){return [r[0],r[1],r[2]+' '+r[3],n(r[0]+' '+r[1]),n(r[2]+' '+r[3]),r[17]]})}catch(e){}}return S}
function pct(v){return v==null?'':'<b style="color:'+(v>0?'#d9534f':v<0?'#2e9e5b':'#888')+'">今日 '+(v>0?'+':'')+v.toFixed(1)+'%</b>'}
function rank(code,name,q){code=n(code);name=n(name);return code===q?0:name===q?1:code.indexOf(q)===0?2:name.indexOf(q)===0?3:name.slice(-q.length)===q?4:5}
function all(w,t){return w.every(function(x){return t.indexOf(x)>=0})}
function flash(e){for(var p=e;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;if(window.NAVGO)NAVGO(e);else e.scrollIntoView({block:'start'});var o=e.style.boxShadow;e.style.boxShadow='0 0 0 3px #1a5fb4';setTimeout(function(){e.style.boxShadow=o},1800)}
function hide(){R.style.display='none';K=-1}
function go(){LQ=I.value;var q=n(I.value).trim(),w=q.split(/\s+/).filter(Boolean),h='';A=[];K=-1;if(!w.length){hide();return}
 function row(a,b,f,c,z){A.push(f);h+='<div class="gi'+(c||'')+'" data-i='+(A.length-1)+'><span>'+a+'</span><small>'+b+'</small>'+(z&&window.ZWB?ZWB(z):'')+'</div>'}
 var s=stocks(),m=s?s.filter(function(r){return all(w,r[3])}):[],m2=s?s.filter(function(r){return m.indexOf(r)<0&&all(w,r[3]+' '+r[4])}):[];m.sort(function(a,b){return rank(a[0],a[1],q)-rank(b[0],b[1],q)||(a[0]<b[0]?-1:1)});m=m.concat(m2);
 if(m.length){h+='<div class=gt>個股 '+m.length+' 檔</div>';m.slice(0,8).forEach(function(r){row('<b>'+E(r[0])+'</b> '+E(r[1]),pct(r[5])+' '+E(r[2]),function(){var o=document.querySelector('.nkopen'),x=document.getElementById('nkq');if(o)o.click();if(x){x.value=r[0];x.dispatchEvent(new Event('input'));var b=x.closest('.nkb');if(b)b.scrollTop=0}},'',r[0])});if(m.length>8)h+='<div class=gn style="padding:2px 14px 6px;font-size:12px">還有 '+(m.length-8)+' 檔,再多打幾個字</div>'}
 else if(!s)h+='<div class=gn>個股資料載入中,請等一下再試…</div>';
 var d=(window.FD_DATA||[]).filter(function(r){return all(w,n([r.code,r.name,r.kind,r.act,r.typ,r.area,r.lev].join(' ')))});d.sort(function(a,b){return rank(a.code,a.name,q)-rank(b.code,b.name,q)||((b.r&&b.r[5]||-9)-(a.r&&a.r[5]||-9))});
 if(d.length&&window.FD_OPEN){h+='<div class=gt>ETF・基金 '+d.length+' 檔</div>';d.slice(0,8).forEach(function(r){var y=r.r&&r.r[5];row('<b>'+E(r.kind==='ETF'?r.code:'基金')+'</b> '+E(r.name),pct(r.r&&r.r[0]!=null?r.r[0]*100:null)+' '+(y==null?E(r.area||''):'1 年 '+(y>0?'+':'')+(y*100).toFixed(1)+'%'),function(){window.FD_OPEN(r.code)},'',r.code)});if(d.length>1)row('在績效排名看這 '+d.length+' 檔 →','',function(){window.FD_SEARCH(I.value.trim())},' gm')}
 var f=feats().filter(function(x){return all(w,x.t)});if(f.length){h+='<div class=gt>網頁功能</div>';f.slice(0,8).forEach(function(x){row(E(x.l),'',function(){var e=x.e;if(e.matches('a,button')&&!e.matches('.gsw *')){e.click()}else flash(e)})})}
 R.innerHTML=h||'<div class=gn>找不到「'+E(I.value.trim())+'」。試試代號、短一點的名稱,或「融資」「匯率」「廣度」</div>';R.style.display='block';R.scrollTop=0;if(A.length)sel(0)}
function sel(i){K=(i+A.length)%A.length;R.querySelectorAll('.gi').forEach(function(x){var o=+x.dataset.i===K;x.classList.toggle('on',o);if(o&&x.scrollIntoView)x.scrollIntoView({block:'nearest'})})}
function run(i){var f=A[i];if(!f)return;hide();I.blur();f();if(window.NAVPOP)NAVPOP()}
var t;I.addEventListener('input',function(){clearTimeout(t);t=setTimeout(go,120)});I.addEventListener('focus',function(){if(I.value.trim())go()});
I.addEventListener('keydown',function(e){if(e.isComposing)return;if(e.key==='ArrowDown'&&A.length){e.preventDefault();sel(K+1)}else if(e.key==='ArrowUp'&&A.length){e.preventDefault();sel(K-1)}else if(e.key==='Enter'){e.preventDefault();clearTimeout(t);if(R.style.display!=='block'||LQ!==I.value)go();run(K<0?0:K)}else if(e.key==='Escape'){hide()}});
R.addEventListener('click',function(e){var x=e.target.closest('.gi');if(x){e.stopPropagation();run(+x.dataset.i)}});document.addEventListener('click',function(e){if(!e.target.closest('.gsw'))hide()})})();</script>"""


def inv66_state(px, dv, ex, hold, back=None, up=(), sox=None):
    """px = 加權收盤 Series(到今天);dv = 廣度背離日(跌破年線在這裡自己算,哪個先到用哪個;同一天算背離);up = ▲廣度回升日(出場後先出現就這一輪不買);ex = 6/6 出場日;hold = 6/6 持有中;back = 6/6 買回日
    訊號隔天收盤買;收盤距近 250 日最高 −15% 賣 1/3;之後 −25% 或(−15~−25% 且收盤站上 MA10)賣剩下;曾收破 MA220−1.5% 後站回 +2%、且費半在年線上(sox,和 6/6 買回條件一相同;沒資料就只看台股)→ 全賣;都沒到就在 6/6 買回那天賣"""
    if ex is None: return dict(s="hold")
    ix = px.index; ma = px.rolling(220).mean(); z = [d for d in dv if d > ex and (not hold or back is None or d <= back)]
    bk = [d for d in ix[(ix >= ex) & (px < ma).to_numpy()] if not hold or back is None or d <= back][:1]      # 出場當天就在年線下也算
    why = "ma" if bk and (not z or bk[0] < z[0]) else "dv"; z = bk if why == "ma" else z; m22 = float(ma.iloc[-1])
    u = [d for d in up if d > ex and (not z or d <= z[0])]        # 出場後、第一次訊號前就先廣度回升
    if hold and (u or not z): return dict(s="hold")
    if u: return dict(s="skip", ex=ex, u=u[0], d0=z[0] if z else None, why=why)
    if not z: return dict(s="wait", ex=ex, ma=m22, px=float(px.iloc[-1]))
    hi = px.rolling(250, min_periods=1).max(); m10 = px.rolling(10).mean(); i = int(ix.get_loc(z[0])) + 1; n = len(px) - 1 - i
    q = dict(d=z[0], why=why, ma=m22, ex=ex, n=n, ev=[], h=float(hi.iloc[-1]), px=float(px.iloc[-1]), m10=float(m10.iloc[-1]))
    arm = ((px < ma * (1 - BUYBACK_BRK)) & (ix >= ex)).cummax(); rt = arm & (px >= ma * 1.02)
    if sox is not None: rt &= sox.reindex(ix).fillna(False).astype(bool)
    for j in range(i + 1, len(px)):
        dd = px.iloc[j] / hi.iloc[j] - 1; half = bool(q["ev"])
        if dd <= -.25: q["ev"].append((ix[j], "剩下" if half else "全部", "距高點跌 25%")); q["out"] = j
        elif not half and dd <= -.15: q["ev"].append((ix[j], "1/3", "距高點跌 15%"))
        elif half and dd <= -.15 and px.iloc[j] > m10.iloc[j]: q["ev"].append((ix[j], "剩下", "收盤站上 MA10")); q["out"] = j
        elif rt.iloc[j]: q["ev"].append((ix[j], "剩下" if half else "全部", "站回年線")); q["out"] = j
        elif hold and back is not None and ix[j] >= back: q["ev"].append((ix[j], "剩下" if half else "全部", "6/6 買回")); q["out"] = j
        if "out" in q: break
    ago = len(px) - 1 - int(ix.get_loc(q["ev"][-1][0])) if q["ev"] else 999
    _u2 = next((d for d in sorted(up) if d > z[0] and not any(e[0] <= d for e in q["ev"])), None)      # 買進後、還沒跌 15% 就先廣度回升 → put 賣掉(put 燈規則 ⑥,反1 不受影響)
    if _u2 is not None: q["pu"] = _u2; q["pn"] = len(px) - 1 - int(ix.searchsorted(_u2))
    q["s"] = ("sell" if ago < 5 else "end") if "out" in q else "part" if ago < 5 else "new" if n < 5 and not q["ev"] else "run"
    return q


def inv66_html(q, tk=""):
    f = lambda d: f"{d:%Y/%m/%d}"; g = lambda d: f"{d:%m/%d}"; s = q["s"]; G, L = ("#e4f7ea", "#0a6b2e", "#0a8f3c"), ("#f3f3f3", "#555", "#bbb"); O = ("#fff0dc", "#a14a00", "#e67e22")
    wy = "跌破年線" if q.get("why") == "ma" else "廣度背離"
    if "d" in q:
        a, b = q["h"] * .85, q["h"] * .75; done = "、".join(f"{g(d)} 賣{w}({y})" for d, w, y in q["ev"])
        nxt = f"收盤跌破 {b:,.0f}(−25%)或站上 MA10({q['m10']:,.0f})賣剩下" if q["ev"] else f"加權收盤跌破 {a:,.0f}(−15%)賣 1/3、{b:,.0f}(−25%)賣剩下"
        nxt += f"・站回年線 +2%({q['ma'] * 1.02:,.0f})且費半在年線上就全賣"
    if s == "new": t, sub, c = "🟢 買 00632R(反1)", (f"6/6 出場後先跌破年線 {f(q['d'])}" if q["why"] == "ma" else f"6/6 出場後第一次廣度背離 {f(q['d'])}{pvdiv.txt(q['d'])}") + ("・隔天買" if q["n"] < 0 else f"・第 {q['n'] + 1} 天") + "・" + nxt, ("#0a8f3c", "#fff", "#7be0a0")
    elif s == "run": t, sub, c = "🟢 抱著 00632R" + ("(剩 2/3)" if q["ev"] else ""), f"{f(q['d'])} {wy}後買進{pvdiv.txt(q['d']) if wy == '廣度背離' else ''}・" + (done + "・" if done else "") + nxt, G
    elif s == "part": t, sub, c = "🟠 00632R 先賣 1/3", f"{done}・剩下的:{nxt}", O
    elif s == "sell": t, sub, c = "🟠 00632R 全部賣掉", f"{f(q['d'])} {wy}後買進・{done}・不要再追買", O
    elif s == "end": t, sub, c = "⚪ 反1 這次已賣完", f"{f(q['d'])} {wy}後買進{pvdiv.txt(q['d']) if wy == '廣度背離' else ''}・{done}・等下一次 6/6 出場", L
    elif s == "wait": t, sub, c = "⚪ 反1:等背離或跌破年線", f"6/6 已在 {f(q['ex'])} 出場・收盤跌破年線 {q['ma']:,.0f}(現在高 {q['px'] / q['ma'] - 1:.1%})或廣度背離,哪個先到就隔天買 00632R;先出現 ▲廣度回升就不買", L
    elif s == "skip": t, sub, c = "⚪ 反1:這次不買", f"6/6 {f(q['ex'])} 出場後,{f(q['u'])} 先出現 ▲廣度回升,大跌可能已經結束" + (f"・{f(q['d0'])} 的{wy}也不買" if q["d0"] is not None else "") + "・等下一次 6/6 出場", L
    else: t, sub, c = "⚪ 反1:6/6 持有中,不要買", "6/6 出場後,廣度背離或跌破年線哪個先到才買 00632R", L
    H = ("筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起")
    tb = "<div style='overflow-x:auto'><table><tr><th>賣法" + "".join(f"<th>{h}" for h in H) + "</tr>" + "".join("<tr>" + "".join(f"<td>{x}" for x in r) + "</tr>" for r in INV66_BT) + "</table></div>"
    return ("<style>.lampp details.iv6{margin:0 0 6px;border-radius:12px;font-size:13px}.iv6>summary{list-style:none;cursor:pointer;border-radius:12px;padding:6px 12px;border:2px solid;line-height:1.5}.iv6>summary::-webkit-details-marker{display:none}.iv6>summary b{font-size:14px}.iv6>summary small{display:block;font-size:12px}"
            ".iv6 .ivb{border:1px solid #cfe5d6;border-radius:10px;padding:6px 10px;margin-top:4px;background:#fff;font-size:12px;line-height:1.55;color:#444}.iv6 table{border-collapse:collapse;font-size:12px;width:100%}.iv6 th,.iv6 td{padding:3px 6px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap}.iv6 th:first-child,.iv6 td:first-child{text-align:left;white-space:normal;min-width:130px}</style>"
            f"<details class=iv6 id=iv6><summary{' data-z=1' if s in ('new', 'run', 'part') else ' data-z=s' if s == 'sell' else ''} style='background:{c[0]};color:{c[1]};border-color:{c[2]}' title='點一下看規則和回測'><b>{t}</b> <span style='float:right;font-size:11.5px'>{'逐次績效・' if tk else ''}回測 ▾</span><small>{sub}</small></summary>"
            "<div class=ivb>" + tk + "<b>買</b>:6/6 出場後,下面兩個<b>哪個先到,就隔天買 00632R</b>,每一輪只買一次。<br>・<b>廣度背離</b>:指數創 60 日新高,但站上年線的股票比例比 120 日高點低 15 個百分點以上<br>・<b>跌破年線</b>:加權收盤低於 MA220<br><span style='color:#a14a00'>💡 " + pvdiv.NOTE + "</span><br>"
            "<b>不買</b>:出場後先出現「▲廣度回升」(上市站上年線比例曾低於 11%、之後回升站上 15%),才出現背離或跌破年線。大跌可能已經結束,這一輪就不買,等下一次 6/6 出場。<br>"
            "<b>賣</b>:加權收盤距近一年最高跌 15% 先賣 1/3;之後跌到 25%,或還在 −15~−25% 時收盤站上 MA10,賣剩下 2/3。<br>"
            "<b>看錯了就賣</b>:收盤跌破年線 1.5% 以上之後,又站回年線 +2%,而且費半在自己的年線上 → 全部賣掉(和 6/6 買回條件一相同)。<br>以上都沒到,就在 6/6 買回那天賣。" + tb +
            ("" if tk else f"<b>每一次(第一列賣法)</b>:{INV66_EACH}<br>") + "<b>要注意</b>:只有 9 次,樣本很少,規則是看過歷史才訂的。2027/01 加入跌破年線後,多了 2015、2018、2020 三次(+18.0%、+3.6%、+19.2%),2014 提早買則多賠(−2.8% → −9.4%);再加「站回年線全賣」後,2014 縮小到 −5.6%,其他 8 次不變,只有一次的證據,當保險看。2021 那次抱了約 1 年,途中最多虧 8.1%。「不買」這條在這 9 次都沒用到,是保險,不是賺更多。"
            "報酬是用加權指數每日反向模擬,並扣 00632R 長抱的耗損(實際約每年輸反向指數 5%)和成本 0.47%,不是真實成交價。以上是歷史統計/回測,不是投資建議。</div></details>")


def dxy_z_html():
    """美元指數(DX-Y.NYB)在 1 年均線的第幾個標準差;回測 1998~2026:> +2σ 時台股 6 個月後上漲機率 50%、平均 −0.3%、6 個月內跌 ≥15% 機率 43%(平常 23%)"""
    import time
    try:
        d = yahoo_hl("DX-Y.NYB", retries=1, start=int(time.time()) - 420 * 86400, min_len=260)
        if d is None or len(d) < 260: return ""
        c = d.Close.dropna(); w = c.iloc[-252:]; m, sd = float(w.mean()), float(w.std()); px = float(c.iloc[-1]); z = (px - m) / sd
        if z > 2: tag, colr = "極強・台股逆風", "#d9534f"
        elif z > 1: tag, colr = "偏強", "#e67e22"
        elif z >= -1: tag, colr = "正常・台股順風", "#2e9e5b"
        elif z >= -2: tag, colr = "偏弱", "#1a5fb4"
        else: tag, colr = "極弱・留意全球風險", "#e67e22"
        note = ("美元指數在近 1 年均線的第幾個標準差。回測 1998~2026(台股之後 6 個月):高於 +2σ 上漲機率 50%、平均 −0.3%、期間跌 ≥15% 機率 43%;"
                "+1~+2σ 59%、+1.4%、34%;−1~+1σ 76%、+8.1%、14%;低於 −2σ 54%、+4.5%、36%;平常 67%、+5.1%、23%。"
                "只當背景參考,不影響買賣規則(拿來單獨進出台股:年化 9.6%、回撤 −43%,不如 6/6 系統)。資料:Yahoo DX-Y.NYB")
        return (f"<div class=dxz title='{note}' style='margin:2px 0 4px;font-size:12.5px;line-height:1.45'>💵 美元指數 <b>{px:.2f}</b>"
                f"・1 年均線 <b style='color:{colr}'>{z:+.1f}σ {tag}</b>"
                f"<br><small style='color:var(--mut)'>均 {m:.2f}|±1σ {m - sd:.2f}~{m + sd:.2f}|±2σ {m - 2 * sd:.2f}~{m + 2 * sd:.2f}"
                + (f"|回到 {m + sd:.2f}(+1σ)以下才算解除逆風" if z > 1 else "") + "</small></div>")
    except Exception as e:
        print("美元指數失敗", e); return ""


DXY_ZONE = [("極弱", "#e67e22", "<−2σ", 58, 5.3, 37, 6), ("偏弱", "#1a5fb4", "−2~−1σ", 68, 5.0, 23, 23),
            ("正常", "#2e9e5b", "±1σ", 73, 7.4, 16, 41), ("偏強", "#e67e22", "+1~+2σ", 56, 0.4, 37, 21),
            ("極強", "#d9534f", ">+2σ", 51, 0.1, 42, 8)]      # 回測 1998~2025:台股之後 6 個月 上漲機率%、平均%、期間跌≥15% 機率%、佔時間%


YR_JS = ("<style>.yrbtn{float:right;margin-left:6px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:0 7px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;line-height:1.5}"
         ".yrbtn:hover{background:#1a5fb4;color:#fff}.yrm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
         ".yrb{background:var(--bg);color:var(--fg);width:min(1100px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
         ".yrh{display:flex;justify-content:space-between;align-items:center}.yrx{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
         ".yrs{margin:4px 0 6px;line-height:1.6}.yri{position:sticky;top:-10px;z-index:3;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:3px 8px;font-size:12.5px;line-height:1.5;margin-bottom:2px}"
         ".yrb{position:relative}.yrtip{display:none;position:absolute;z-index:6;background:rgba(255,255,255,.82);color:#222;border:1px solid #ccc;border-radius:5px;padding:1px 6px;font-size:11.5px;line-height:1.4;pointer-events:none;white-space:nowrap}.yrt{font-size:12px;margin-top:6px}.yrw{overflow-x:auto}.yrw svg{min-width:640px}</style>"
         "<script>(function(){if(window.YRinit)return;window.YRinit=1;function cls(){document.querySelectorAll('.yrm').forEach(function(m){m.style.display='none'})}"
         "function bind(m){if(m._b)return;m._b=1;var info=m.querySelector('.yri'),L=[],S=[];try{L=JSON.parse(info.getAttribute('data-l'));S=JSON.parse(info.getAttribute('data-s'))}catch(e){}var sv=[].slice.call(m.querySelectorAll('.yrsv'));"
         "function at(ev,s){var r=s.getBoundingClientRect(),x0=+s.dataset.x0,x1=+s.dataset.x1,W=+s.dataset.w,n=L.length;if(n<2)return;"
         "var cx=ev.touches?ev.touches[0].clientX:ev.clientX,x=(cx-r.left)/r.width*W,i=Math.round((x-x0)/(x1-x0)*(n-1));i=Math.max(0,Math.min(n-1,i));var vx=x0+(x1-x0)*i/(n-1);"
         "sv.forEach(function(q){var l=q.querySelector('.yrl');l.setAttribute('x1',vx);l.setAttribute('x2',vx);l.setAttribute('visibility','visible');"
         "var ys=q._ys||(q._ys=JSON.parse(q.dataset.ys||'[]')),d=q.querySelector('.yrd');if(d&&ys[i]!=null){d.setAttribute('cx',vx);d.setAttribute('cy',ys[i]);d.setAttribute('visibility','visible')}});info.innerHTML=L[i];"
         "var bx=m.querySelector('.yrb'),br=bx.getBoundingClientRect();tip.innerHTML=S[i]||'';tip.style.display='block';"
         "var px=r.left-br.left+vx*r.width/W;tip.style.left=(px>br.width/2?px-tip.offsetWidth-8:px+8)+'px';tip.style.top=(r.top-br.top+bx.scrollTop+2)+'px'}"
         "var tip=document.createElement('div');tip.className='yrtip';m.querySelector('.yrb').appendChild(tip);"
         "function hide(){tip.style.display='none';sv.forEach(function(q){q.querySelectorAll('.yrl,.yrd').forEach(function(z){z.setAttribute('visibility','hidden')})});info.innerHTML=L[L.length-1]}"
         "sv.forEach(function(s){s.addEventListener('mousemove',function(e){at(e,s)});s.addEventListener('mouseleave',hide);s.addEventListener('click',function(e){at(e,s)});s.addEventListener('touchstart',function(e){at(e,s)},{passive:true})});"
         "m.addEventListener('click',function(e){if(e.target===m||(e.target.closest&&e.target.closest('.yrx')))cls()})}"
         "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.yrbtn');if(!b)return;var m=document.getElementById(b.getAttribute('data-m'));if(!m)return;"
         "if(m.parentNode!==document.body)document.body.appendChild(m);bind(m);m.style.display='flex';m.querySelectorAll('.yrw').forEach(function(x){x.scrollLeft=x.scrollWidth})});"
         "document.addEventListener('keydown',function(e){if(e.key==='Escape')cls()})})();</script>")


def yr_modal(mid, title, cur, tw, nm, dec=2, bands=(), up_bad=True, note=""):
    """近 1 年放大彈窗:上=匯率/指數(含 MA20、參考線),下=台股加權(同一條日期軸,十字線連動)。up_bad=True:數字上升對台股不利(紅)"""
    import html as _h
    cur = cur.dropna().astype(float)
    ma = cur.rolling(20).mean()
    c = cur[cur.index >= cur.index[-1] - pd.DateOffset(years=1)]; ma = ma.reindex(c.index)
    if len(c) < 60:
        return ""
    t = None
    if tw is not None and len(tw):
        tt = tw.astype(float).copy(); tt.index = pd.to_datetime(tt.index)
        t = tt.reindex(tt.index.union(c.index)).ffill().reindex(c.index)
    n = len(c); W, L, R, T, B = 1000, 64, 70, 12, 22; pw = W - L - R
    x = lambda k: L + pw * k / (n - 1)
    def ticks(lo, hi, k=5):
        rg = hi - lo or 1; st = 10 ** np.floor(np.log10(rg / k)); st *= min((q for q in (1, 2, 5, 10) if rg / (st * q) <= k), default=10)
        v = np.ceil(lo / st) * st; o = []
        while v <= hi + 1e-9: o.append(float(v)); v += st
        return o
    def panel(ser, H, colr, lab_fmt, extra="", ma_=None, refs=()):
        lo, hi = float(ser.min()), float(ser.max())
        for v, *_ in refs:
            if lo - (hi - lo) * .15 < v < hi + (hi - lo) * .15: lo, hi = min(lo, v), max(hi, v)
        pad = (hi - lo) * .06 or 1; lo -= pad; hi += pad; ph = H - T - B
        y = lambda v: T + (hi - v) / (hi - lo) * ph
        _ys = json.dumps([round(y(float(v)), 1) if v == v else None for v in ser])
        o = [f"<svg class=yrsv data-x0='{x(0):.1f}' data-x1='{x(n - 1):.1f}' data-w='{W}' data-ys='{_ys}' viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='12'>"]
        for v in ticks(lo, hi):
            o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line)' stroke-width='.5'/>"
                     f"<text x='{L - 5}' y='{y(v) + 4:.1f}' text-anchor='end' fill='var(--mut)'>{lab_fmt(v)}</text>")
        for v, txt, cc in refs:
            if lo < v < hi:
                o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='{cc}' stroke-dasharray='5 4' stroke-width='1'/>"
                         f"<text x='{L + pw + 4}' y='{y(v) + 4:.1f}' fill='{cc}'>{txt}</text>")
        if ma_ is not None:
            o.append("<polyline points='" + " ".join(f"{x(k):.1f},{y(v):.1f}" for k, v in enumerate(ma_) if v == v) + "' fill='none' stroke='#999' stroke-width='1.3'/>")
        o.append("<polyline points='" + " ".join(f"{x(k):.1f},{y(v):.1f}" for k, v in enumerate(ser) if v == v) + f"' fill='none' stroke='{colr}' stroke-width='2'/>")
        imx, imn = int(np.nanargmax(ser.values)), int(np.nanargmin(ser.values))
        an = lambda k: "end" if k > n * .9 else "start" if k < n * .1 else "middle"
        o.append(f"<text x='{x(imx):.1f}' y='{y(float(ser.iloc[imx])) - 6:.1f}' text-anchor='{an(imx)}' fill='#d9534f' font-weight='700'>{lab_fmt(float(ser.iloc[imx]))}({ser.index[imx]:%m/%d})</text>"
                 f"<text x='{x(imn):.1f}' y='{y(float(ser.iloc[imn])) + 16:.1f}' text-anchor='{an(imn)}' fill='#2e9e5b' font-weight='700'>{lab_fmt(float(ser.iloc[imn]))}({ser.index[imn]:%m/%d})</text>"
                 f"<circle cx='{x(n - 1):.1f}' cy='{y(float(ser.iloc[-1])):.1f}' r='4' fill='{colr}'/>")
        for k in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
            o.append(f"<text x='{x(k):.1f}' y='{H - 5}' text-anchor='{'start' if k == 0 else 'end' if k == n - 1 else 'middle'}' fill='var(--mut)'>{c.index[k]:%y/%m/%d}</text>")
        o.append(extra + f"<line class=yrl x1='0' x2='0' y1='{T}' y2='{H - B}' stroke='#888' stroke-dasharray='3 3' visibility='hidden'/>"
                 f"<circle class=yrd r='5' fill='{colr}' stroke='#fff' stroke-width='2' visibility='hidden'/></svg>")
        return "".join(o)
    fmt = lambda v: f"{v:,.{dec}f}"
    sv1 = panel(c, 280, "#1a5fb4", fmt, ma_=ma, refs=bands)
    sv2 = panel(t, 220, "#444", lambda v: f"{v:,.0f}") if t is not None and t.notna().sum() > 10 else ""
    cc = lambda v, bad: "#d9534f" if (v > 0) == bad and v != 0 else "#2e9e5b" if v != 0 else "inherit"
    labs, shorts = [], []
    for k, d in enumerate(c.index):
        v, pv = float(c.iloc[k]), float(c.iloc[k - 1]) if k else None
        s_ = f"<b>{d:%Y/%m/%d}</b>・{nm} <b>{v:,.{dec}f}</b>" + (f"(<span style='color:{cc(v - pv, up_bad)}'>{v / pv - 1:+.2%}</span>)" if pv else "")
        s_ += f"・MA20 {ma.iloc[k]:,.{dec}f}" if ma.iloc[k] == ma.iloc[k] else ""
        s_ += f"・1 年來 <b style='color:{cc(v - float(c.iloc[0]), up_bad)}'>{v / float(c.iloc[0]) - 1:+.1%}</b>"
        if t is not None and t.iloc[k] == t.iloc[k]:
            tv = float(t.iloc[k]); s_ += f"・台股 <b>{tv:,.0f}</b>(1 年來 <b style='color:{cc(tv - float(t.iloc[0]), True)}'>{tv / float(t.iloc[0]) - 1:+.1%}</b>)"
        labs.append(s_)
        sh = f"<b>{d:%m/%d}</b> {v:,.{dec}f}" + (f" <span style='color:{cc(v - pv, up_bad)}'>{v / pv - 1:+.2%}</span>" if pv else "")
        if t is not None and t.iloc[k] == t.iloc[k]:
            tv = float(t.iloc[k]); ptv = float(t.iloc[k - 1]) if k and t.iloc[k - 1] == t.iloc[k - 1] else None
            sh += f"<br>台股 {tv:,.0f}" + (f" <span style='color:{cc(tv - ptv, True)}'>{tv / ptv - 1:+.2%}</span>" if ptv else "")
        shorts.append(sh)
    c0, c1 = float(c.iloc[0]), float(c.iloc[-1])
    summ = (f"<div class=yrs>{c.index[0]:%Y/%m/%d} → {c.index[-1]:%Y/%m/%d}:{nm} {c0:,.{dec}f} → <b>{c1:,.{dec}f}</b> "
            f"<b style='color:{cc(c1 - c0, up_bad)}'>{c1 / c0 - 1:+.1%}</b>・1 年高 {c.max():,.{dec}f}({c.idxmax():%m/%d})・低 {c.min():,.{dec}f}({c.idxmin():%m/%d})"
            + (f"<br>同期台股 {float(t.iloc[0]):,.0f} → <b>{float(t.iloc[-1]):,.0f}</b> <b style='color:{cc(float(t.iloc[-1]) - float(t.iloc[0]), True)}'>{float(t.iloc[-1]) / float(t.iloc[0]) - 1:+.1%}</b>"
               if t is not None else "") + "</div>")
    info = ("<div class=yri data-l=\"" + _h.escape(json.dumps(labs, ensure_ascii=False)) + "\" data-s=\""
            + _h.escape(json.dumps(shorts, ensure_ascii=False)) + "\">" + labs[-1] + "</div>")
    return (f"<div class=yrm id={mid}><div class=yrb><div class=yrh><b style='font-size:16px'>{title}</b><button class=yrx>✕</button></div>{summ}{info}"
            f"<div class=yrt><span style='color:#1a5fb4;font-weight:700'>━ {nm}</span> <span style='color:#999;font-weight:700'>━ MA20</span>"
            + ("".join(f" <span style='color:{cc_}'>┅ {tx}</span>" for _, tx, cc_ in bands)) + "</div>"
            f"<div class=yrw>{sv1}</div>"
            + (f"<div class=yrt><span style='color:#444;font-weight:700'>━ 台股加權指數</span></div><div class=yrw>{sv2}</div>" if sv2 else "")
            + f"<div style='font-size:11.5px;color:var(--mut);margin-top:4px'>{note}滑鼠移到圖上(手機點一下)兩張圖一起對到同一天;按 ✕、空白處或 Esc 關閉</div></div></div>")



def dxy_card_html(tw=None, pane=False):
    """美元指數(DX-Y.NYB)獨立卡片:近 3 個月日線 + 1 年均線 ±σ 位置 + 各區間台股之後 6 個月表現(比照美元/台幣卡片編排)"""
    import time
    try:
        d = yahoo_hl("DX-Y.NYB", retries=1, start=int(time.time()) - 420 * 86400, min_len=260)
        if d is None or len(d) < 260: return ""
        cl = d.Close.dropna(); w = cl.iloc[-252:]; m, sd = float(w.mean()), float(w.std())
        px = float(cl.iloc[-1]); z = (px - m) / sd
        cuts = [m - 2 * sd, m - sd, m + sd, m + 2 * sd]; k = sum(px > x for x in cuts)
        lab, colr = DXY_ZONE[k][0], DXY_ZONE[k][1]
        tag = {0: "留意全球風險", 1: "台股順風", 2: "台股順風", 3: "台股小逆風", 4: "台股逆風"}[k]
        def ret(mon):                                              # 往前推 N 個月(和匯率區、燈號同一種算法)
            b_ = cl[cl.index <= cl.index[-1] - pd.DateOffset(months=mon)]
            return px / float(b_.iloc[-1]) - 1 if len(b_) else None
        r1, r3 = ret(1), ret(3)
        c = cl[cl.index >= cl.index[-1] - pd.Timedelta(days=92)]; n = len(c)
        if n < 20: return ""
        ma20 = cl.rolling(20).mean().reindex(c.index)
        # 刻度條(同美金價位)
        lo_, hi_ = m - 3 * sd, m + 3 * sd; BW = 300
        xs = lambda v: 4 + (BW - 8) * (min(max(v, lo_), hi_) - lo_) / (hi_ - lo_)
        edges = [lo_] + cuts + [hi_]
        bar = "".join(f"<rect x='{xs(edges[i]):.1f}' y='4' width='{xs(edges[i + 1]) - xs(edges[i]):.1f}' height='8' fill='{DXY_ZONE[i][1]}' opacity='{1 if i == k else .35}'/>"
                      f"<text x='{(xs(edges[i]) + xs(edges[i + 1])) / 2:.1f}' y='24' font-size='9' text-anchor='middle' fill='{DXY_ZONE[i][1]}'>{DXY_ZONE[i][0]}</text>" for i in range(5))
        bar += "".join(f"<text x='{xs(v):.1f}' y='34' font-size='8.5' text-anchor='middle' fill='var(--mut)'>{v:.2f}</text>" for v in cuts)
        bar += f"<path d='M{xs(px) - 4:.1f},0 L{xs(px) + 4:.1f},0 L{xs(px):.1f},5Z' fill='#222'/><line x1='{xs(px):.1f}' x2='{xs(px):.1f}' y1='3' y2='13' stroke='#222' stroke-width='1.6'/>"
        # 各區間回測表
        tb = ("<details class=sxd style='margin-top:2px'><summary><span class=sxo>▼ 各區間回測</span><span class=sxc>▲ 收合</span>(台股 6 個月後)</summary>"
              "<table class=rt style='width:100%;margin-top:3px;font-size:11.5px'><tr><th>位置</th><th>6 月後上漲</th><th>平均</th><th>期間跌≥15%</th></tr>"
              + "".join(f"<tr style='{'font-weight:700;background:var(--yl)' if i == k else ''}'><td><span style='color:{zc}'>{zl}</span> <small>{zr}</small></td>"
                        f"<td>{up}%</td><td style='color:{'#d9534f' if av >= 3 else 'var(--fg)'}'>{av:+.1f}%</td><td>{d15}%</td></tr>"
                        for i, (zl, zc, zr, up, av, d15, _t) in enumerate(DXY_ZONE)) + "</table></details>")
        # 走勢圖
        W_, H_, L_, R_, T_, B_ = 340, 128, 40, 6, 24, 13
        lo, hi = float(c.min()), float(c.max()); pad = (hi - lo) * .08 or .05; lo -= pad; hi += pad
        x_ = lambda i: L_ + (W_ - L_ - R_) * i / (n - 1); y_ = lambda v: T_ + (H_ - T_ - B_) * (hi - v) / (hi - lo)
        pl = lambda ser, cc, wd: ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.1f}" for i, v in enumerate(ser) if v == v)
                                  + f"' fill='none' stroke='{cc}' stroke-width='{wd}'/>")
        tk = "".join(f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='var(--line)' stroke-width='.5'/>"
                     f"<text x='{L_ - 3}' y='{y_(v) + 3:.1f}' font-size='9' fill='var(--mut)' text-anchor='end'>{v:.2f}</text>"
                     for v in (lo + (hi - lo) * q / 4 for q in (0.4, 2, 3.6)))
        for v, nm_, cc in ((m + sd, "+1σ", "#e67e22"), (m + 2 * sd, "+2σ", "#d9534f"), (m, "1 年均", "#2e9e5b"), (m - sd, "−1σ", "#1a5fb4")):
            if lo < v < hi:
                tk += (f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='{cc}' stroke-dasharray='4 3' stroke-width='.9'/>"
                       f"<text x='{W_ - R_ - 2}' y='{y_(v) - 2:.1f}' font-size='8.5' text-anchor='end' fill='{cc}'>{nm_} {v:.2f}</text>")
        xl = "".join(f"<text x='{x_(i):.1f}' y='{H_ - 2}' font-size='9' fill='var(--mut)' text-anchor='{an}'>{c.index[i]:%m/%d}</text>"
                     for i, an in ((0, "start"), (n // 2, "middle"), (n - 1, "end")))
        imx, imn = int(np.argmax(c.values)), int(np.argmin(c.values))
        _an = lambda i: "end" if i > n * 0.85 else ("start" if i < n * 0.15 else "middle")
        mk = (f"<text x='{x_(imx):.1f}' y='{y_(c.iloc[imx]) - 4:.1f}' font-size='9' fill='#d9534f' text-anchor='{_an(imx)}'>{c.iloc[imx]:.2f}</text>"
              f"<text x='{x_(imn):.1f}' y='{y_(c.iloc[imn]) + 10:.1f}' font-size='9' fill='#2e9e5b' text-anchor='{_an(imn)}'>{c.iloc[imn]:.2f}</text>")
        try:
            _yr = yr_modal("yrm-dxy", "💵 美元指數 近 1 年 vs 台股", cl, tw, "美元指數", 2,
                           bands=((m + 2 * sd, f"+2σ {m + 2 * sd:.2f}", "#d9534f"), (m + sd, f"+1σ {m + sd:.2f}", "#e67e22"), (m, f"1 年均 {m:.2f}", "#2e9e5b"), (m - sd, f"−1σ {m - sd:.2f}", "#1a5fb4"), (m - 2 * sd, f"−2σ {m - 2 * sd:.2f}", "#7b3fb0")),
                           note="美元指數上升 = 美元走強(紅,台股逆風)。參考線為近 1 年均線 ±σ(以今天計算)。資料:Yahoo DX-Y.NYB、證交所加權指數。")
        except Exception as e:
            print("美元指數近 1 年圖失敗", e); _yr = ""
        _lab = [f"{q:%Y/%m/%d}\n美元指數 {v:.2f}({(v - m) / sd:+.1f}σ)\nMA20 " + (f"{ma20[q]:.2f}" if ma20[q] == ma20[q] else "—") for q, v in c.items()]
        col = lambda r: "var(--mut)" if r is None else ("#d9534f" if r > 0 else "#2e9e5b")       # 美元走強=紅(台股逆風)、走弱=綠
        f_ = lambda r: "—" if r is None else f"{r:+.2%}"
        FXQ["dxy"] = dict(nm="美元指數", ic="💵", px=px, dec=2, cdec=1, z=z, m=m, sd=sd, k=k, zones=[(q_[0], q_[1]) for q_ in DXY_ZONE], base="1 年均線",
                          d1=float(cl.iloc[-1] / cl.iloc[-2] - 1), m1=r1 or 0.0, day=cl.index[-1])
        LP = ""                                            # 估值燈(和加權同一套):匯率區那一列也改用它;算不出來就維持 1 年均線的位置
        try:
            import dxylamp
            q_ = dxylamp.calc(dxylamp.weekly(yahoo_hl), (cl.index[-1], px))
            if q_:
                LP = dxylamp.html(q_); _m, _s = q_["P"][2], (q_["P"][3] - q_["P"][1]) / 2
                FXQ["dxy"].update(z=(px - _m) / _s, m=_m, sd=_s, k=q_["lv"], zones=[(n_[0], c_) for n_, c_ in zip(dxylamp.LV, dxylamp.SOLID)], base="估值燈(年線乖離)")
        except Exception as e:
            print("美元指數估值燈失敗", e)
        note = ("美元指數(DXY)在近 1 年均線 ±1、±2 個標準差的位置。回測 1998~2025(台股之後 6 個月):"
                + "、".join(f"{zl}({zr})上漲機率 {up}%、平均 {av:+.1f}%、期間跌 ≥15% 機率 {d15}%" for zl, _c, zr, up, av, d15, _t in DXY_ZONE)
                + "。美元太強時資金回流美國、外資常賣台股。只當背景參考,不影響買賣規則(單獨拿來進出台股:年化 9.6%、回撤 −43%,不如 6/6 系統)。資料:Yahoo DX-Y.NYB")
        return ((f"<div class=fxp data-k=dxy title='{note}'><div style='font-size:11px;color:var(--mut)'>💵 美元指數(DXY)・數字越大=美元越強</div>" if pane else
                 f"<div class='altb dxb' title='{note}'><div><b>💵 美元指數</b> <span>近 3 個月日線・數字越大=美元越強</span></div>") +
                f"<div style='margin:2px 0'>最新 <b style='font-size:15px'>{px:.2f}</b>({cl.index[-1]:%m/%d})"
                f"・1 月 <b style='color:{col(r1)}'>{f_(r1)}</b>・3 月 <b style='color:{col(r3)}'>{f_(r3)}</b>"
                f"・區間 {c.min():.2f}~{c.max():.2f}" + ("<button type=button class=yrbtn data-m=yrm-dxy title='近 1 年美元指數與台股走勢'>📊 近1年</button>" if _yr else "") + "</div>" + LP +
                f"<div style='margin:2px 0 4px;font-size:12.5px;line-height:1.45'>📍 1 年均線 <b>{z:+.1f}σ</b>:<b style='color:{colr};font-size:14px'>{lab}</b>"
                f" <small style='color:{colr}'>{tag}</small>"
                + (f"<br><small style='color:var(--mut)'>回到 {m + sd:.2f}(+1σ)以下才算解除逆風</small>" if k >= 3 else "")
                + f"<svg viewBox='0 0 {BW} 36' width='100%' style='display:block;max-width:{BW}px;margin-top:2px'>{bar}</svg>"
                f"<small style='color:var(--mut)'>1 年均 {m:.2f}|極弱 &lt; {cuts[0]:.2f}|偏弱 &lt; {cuts[1]:.2f}|偏強 &gt; {cuts[2]:.2f}|極強 &gt; {cuts[3]:.2f}</small></div>"
                + tb +
                f"<div class=altc style='margin-top:4px' data-note='美元指數近 3 個月:藍=收盤、灰=MA20,虛線=1 年均線與 ±σ。資料:Yahoo Finance DX-Y.NYB'>"
                f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block;max-width:{W_}px'>{tk}{xl}"
                f"<text x='{W_ - R_}' y='10' font-size='9.5' text-anchor='end'><tspan fill='#1a5fb4'>━收盤</tspan> <tspan fill='#999'>━MA20</tspan></text>"
                + pl(ma20, "#999", 1.1) + pl(c, "#1a5fb4", 1.6) + mk
                + f"<circle cx='{x_(n - 1):.1f}' cy='{y_(px):.1f}' r='3' fill='#1a5fb4' stroke='#fff' stroke-width='1'/></svg></div>" + _yr + "</div>" + (YR_JS if _yr else ""))
    except Exception as e:
        print("美元指數卡片失敗", e); return ""


FXW_DD, FXW_DEP = 0.15, 0.03     # 外資撤出警示:台股距一年高點跌 ≥15% 且 美元/台幣 60 個交易日上漲 ≥3%(台幣急貶)


def fx_warn_html(fx, tw):
    """外資撤出警示燈。回測 2004~2025(每段下跌第一次亮):4 次,之後 6 個月 25% 上漲、平均 −11.8%,6 個月內平均再跌 −21%;
    同期只看「台股第一次跌 >15%」6 個月 73% 上漲、平均 +10.1%。→ 台幣急貶時外資還在撤,短期續跌風險高(樣本少)"""
    try:
        if tw is None or fx is None or len(fx) < 70: return ""
        tw = tw.astype(float).dropna(); hi = tw.rolling(250, min_periods=1).max(); dd = tw / hi - 1
        f = fx.astype(float).dropna(); f = f[~f.index.duplicated(keep="last")]
        c60 = (f / f.shift(60) - 1).reindex(tw.index, method="ffill")
        on = (dd <= -FXW_DD) & (c60 >= FXW_DEP)
        dd_now, c_now = float(dd.iloc[-1]), float(c60.iloc[-1])
        since = None
        if bool(on.iloc[-1]):
            k = len(on) - 1
            while k > 0 and bool(on.iloc[k - 1]): k -= 1
            since = on.index[k]
        if since is not None:
            st_, bc, bg = "on", "#d9534f", "#fde2e1"
            txt = (f"<b style='color:#d9534f'>外資撤出警示 亮</b>({since:%m/%d} 起)<br>台股 {dd_now:+.1%}(≥15%)且台幣 60 日貶 {c_now:+.1%}(≥3%)"
                   "<br><small>外資還在撤,短期續跌風險高:② 照跌幅分批,不要一次買滿;不改變規則</small>")
        elif dd_now <= -0.10 or c_now >= 0.02:
            st_, bc, bg = "wait", "#e6c84f", "var(--yl)"
            txt = (f"<b>外資撤出警示 留意</b> 台股 {dd_now:+.1%}(需 ≤−15%)・台幣 60 日 {c_now:+.1%}(需 ≥+3% 貶)")
        else:
            st_, bc, bg = "off", "#ccd", "var(--bg)"
            txt = f"<b style='color:var(--mut)'>外資撤出警示 未亮</b> 台股 {dd_now:+.1%}・台幣 60 日 {c_now:+.1%}"
        tip = ("外資撤出警示:台股從一年高點跌 ≥15%,且美元/台幣 60 個交易日上漲 ≥3%(台幣急貶、外資匯出)。"
               "回測 2004~2025 每段下跌第一次亮燈 4 次(2008/8、2011/9、2015/8、2022/5):6 個月後 25% 上漲、平均 −11.8%,6 個月內平均再跌 −21%;"
               "只看台股第一次跌 >15% 則 6 個月 73% 上漲、平均 +10.1%。樣本少,只當風險提醒,不影響買賣規則")
        return (f"<div class=stp style='margin:3px 0;border-color:{bc};background:{bg};font-size:12px;line-height:1.45' title='{tip}'>{lamp(st_)}{txt}</div>")
    except Exception as e:
        print("外資撤出警示失敗", e); return ""


FX_PAIRS = [("usd", "TWD%3DX", "美元/台幣", "美金", "TWD=X", (20, 45), 3, 2, True),
            ("jpy", "JPYTWD%3DX", "日圓/台幣", "日圓", "JPYTWD=X", (0.1, 0.4), 4, 4, False),
            ("eur", "EURTWD%3DX", "歐元/台幣", "歐元", "EURTWD=X", (25, 55), 3, 2, False),
            ("gbp", "GBPTWD%3DX", "英鎊/台幣", "英鎊", "GBPTWD=X", (28, 65), 3, 2, False),
            ("aud", "AUDTWD%3DX", "澳幣/台幣", "澳幣", "AUDTWD=X", (12, 40), 3, 2, False),
            ("cny", "CNYTWD%3DX", "人民幣/台幣", "人民幣", "CNYTWD=X", (3, 7), 3, 3, False),
            ("krw", "KRWTWD%3DX", "韓元/台幣", "韓元", "KRWTWD=X", (0.012, 0.05), 5, 5, False),
            ("thb", "THBTWD%3DX", "泰銖/台幣", "泰銖", "THBTWD=X", (0.6, 1.8), 4, 3, False)]     # key, Yahoo 代號, 名稱, 幣別, 資料代號, 合理範圍, 小數位, 價位小數, 美元專用(回測/外資警示)


def fx3m_html(tw=None):
    """匯率卡:美元/台幣 ↔ 日圓/台幣 切換(各自近 3 個月日線、價位、近 1 年放大圖);外資撤出警示只看美元"""
    panes, btns = [], []
    for cfg in FX_PAIRS:
        h = _fx_pane(tw, *cfg)
        if h:
            panes.append(h); btns.append(f"<button type=button data-k={cfg[0]}>{cfg[2]}</button>")
    h = dxy_card_html(tw, pane=True)                         # 美元指數也放進匯率卡,用按鈕切換
    if h:
        panes.append(h); btns.append("<button type=button data-k=dxy>美元指數</button>")
    if not panes:
        return ""
    tg = (f"<span class=fxtg>{''.join(btns)}</span>" if len(panes) > 1 else "")
    return (f"<div class='altb fxb'><div><b>💱 匯率</b> {tg} <span>近 3 個月日線・匯率數字越大=台幣越弱</span></div>" + "".join(panes) + "</div>"
            + FX_JS + YR_JS)


FX_IC = {"usd": "💲", "jpy": "💴", "eur": "💶", "gbp": "💷", "aud": "🦘", "cny": "🧧", "krw": "🐯", "thb": "🐘"}
FX_JS = ("<style>.fxtg{display:inline-flex;flex-wrap:wrap;max-width:100%;border:1.5px solid #1a5fb4;border-radius:6px;overflow:hidden;vertical-align:1px}"
         ".fxtg button{border:0;background:var(--bg);color:#1a5fb4;font:inherit;font-size:11.5px;font-weight:700;padding:0 7px;cursor:pointer;line-height:1.55}"
         ".fxtg button+button{border-left:1px solid #1a5fb4}.fxb .fxp{display:none}.fxb .fxp.on{display:block}.fxtg button.on{background:#1a5fb4;color:#fff}</style>"
         "<script>(function(){if(window.FXinit)return;window.FXinit=1;"
         "function set(b,k){b.querySelectorAll('.fxp').forEach(function(p){p.classList.toggle('on',p.getAttribute('data-k')===k)});"
         "b.querySelectorAll('.fxtg button').forEach(function(x){x.classList.toggle('on',x.getAttribute('data-k')===k)})}"
         "function init(){var k='usd';try{k=localStorage.getItem('fxk')||'usd'}catch(_){}"
         "document.querySelectorAll('.fxb').forEach(function(b){if(!b.querySelector('.fxp[data-k='+k+']'))k='usd';set(b,k)})}"
         "document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('.fxtg button');if(!t)return;var k=t.getAttribute('data-k');"
         "try{localStorage.setItem('fxk',k)}catch(_){}set(t.closest('.fxb'),k)});"
         "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init()})();</script>")


def _fx_pane(tw, key, sym, title, cur_nm, dsym, rng, dec, vdec, is_usd):
    """單一幣別:最新/1月/3月/區間 + (美元:外資撤出警示) + 價位刻度 + 近 3 個月圖 + 近 1 年放大圖"""
    import time
    try:
        d = fx_hl(sym, int(time.time()) - 400 * 86400, 40)       # 400 天:放大圖看近 1 年
        if d is not None:
            _c = d.Close; d = d[(_c > rng[0]) & (_c < rng[1])]
        if d is None or len(d) < 40: return ""
        c = d.Close[d.index >= d.index[-1] - pd.Timedelta(days=92)]
        if len(c) < 20: return ""
        px, n = float(c.iloc[-1]), len(c)
        def ret(days):
            b = d.Close[d.index <= d.index[-1] - pd.Timedelta(days=days)]
            return px / float(b.iloc[-1]) - 1 if len(b) else None
        r1, r3 = ret(1), ret(3)
        _w1 = d.Close.iloc[-252:]; fm, fs = float(_w1.mean()), float(_w1.std())          # 近 1 年均線與標準差
        ma20 = d.Close.rolling(20).mean().reindex(c.index)
        W_, H_, L_, R_, T_, B_ = 340, 120, 40, 6, 14, 13
        lo, hi = float(c.min()), float(c.max()); pad = (hi - lo) * .08 or .05; lo -= pad; hi += pad
        x_ = lambda i: L_ + (W_ - L_ - R_) * i / (n - 1); y_ = lambda v: T_ + (H_ - T_ - B_) * (hi - v) / (hi - lo)
        pl = lambda ser, colr, wd: ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.1f}" for i, v in enumerate(ser) if v == v)
                                   + f"' fill='none' stroke='{colr}' stroke-width='{wd}'/>")
        tk = "".join(f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='var(--line)' stroke-width='.7'/>"
                     f"<text x='{L_ - 3}' y='{y_(v) + 3:.1f}' font-size='9' fill='var(--mut)' text-anchor='end'>{v:.{vdec}f}</text>"
                     for v in (lo + (hi - lo) * k / 4 for k in (0.4, 2, 3.6)))
        _ys = [y_(v) for v in c.values]
        for v, nm_, cc in ((fm + 2 * fs, "+2σ", "#d9534f"), (fm + fs, "+1σ", "#e67e22"), (fm, "1 年均", "#2e9e5b"), (fm - fs, "−1σ", "#1a5fb4"), (fm - 2 * fs, "−2σ", "#7b3fb0")):
            if lo < v < hi:
                _yl = y_(v); _k = max(3, n // 6)
                _left = min(abs(q - _yl) for q in _ys[:_k]) > min(abs(q - _yl) for q in _ys[-_k:])     # 文字放在離價格線較遠的一側
                tk += (f"<line x1='{L_}' x2='{W_ - R_}' y1='{_yl:.1f}' y2='{_yl:.1f}' stroke='{cc}' stroke-dasharray='4 3' stroke-width='.9'/>"
                       f"<text x='{L_ + 3 if _left else W_ - R_ - 2}' y='{_yl - 2:.1f}' font-size='8.5' text-anchor='{'start' if _left else 'end'}' fill='{cc}'>{nm_} {v:.{vdec}f}</text>")
        xl = "".join(f"<text x='{x_(i):.1f}' y='{H_ - 2}' font-size='9' fill='var(--mut)' text-anchor='{an}'>{c.index[i]:%m/%d}</text>"
                     for i, an in ((0, "start"), (n // 2, "middle"), (n - 1, "end")))
        imx, imn = int(np.argmax(c.values)), int(np.argmin(c.values))
        mk = (f"<text x='{x_(imx):.1f}' y='{y_(c.iloc[imx]) - 3:.1f}' font-size='9' fill='#2e9e5b' text-anchor='middle'>{c.iloc[imx]:.{vdec}f}</text>"
              f"<text x='{x_(imn):.1f}' y='{y_(c.iloc[imn]) + 10:.1f}' font-size='9' fill='#d9534f' text-anchor='middle'>{c.iloc[imn]:.{vdec}f}</text>")
        try:
            _yr = yr_modal("yrm-fx" if is_usd else f"yrm-{key}", f"💱 {title} 近 1 年 vs 台股", d.Close, tw, title, dec, up_bad=False,
                           bands=((fm + 2 * fs, f"+2σ {fm + 2 * fs:.{vdec}f}", "#d9534f"), (fm + fs, f"+1σ {fm + fs:.{vdec}f}", "#e67e22"), (fm, f"1 年均 {fm:.{vdec}f}", "#2e9e5b"),
                                  (fm - fs, f"−1σ {fm - fs:.{vdec}f}", "#1a5fb4"), (fm - 2 * fs, f"−2σ {fm - 2 * fs:.{vdec}f}", "#7b3fb0")),
                           note=(f"{title}上升 = 台幣貶值" + ("(外資常匯出;" if is_usd else "(") + f"顏色同卡片:台幣貶=綠、升=紅)。參考線為近 1 年均線 ±1σ、±2σ(以今天計算)。資料:Yahoo {dsym}、證交所加權指數。"))
        except Exception as e:
            print("匯率近 1 年圖失敗", e); _yr = ""
        _lab = [f"{k:%Y/%m/%d}\n{title} {v:.{dec}f}\nMA20 " + (f"{ma20[k]:.{dec}f}" if ma20[k] == ma20[k] else "—") for k, v in c.items()]
        col = lambda r: "var(--mut)" if r is None else ("#2e9e5b" if r > 0 else "#d9534f")       # 台幣貶=綠、升=紅
        f_ = lambda r: "—" if r is None else f"{r:+.2%}"
        _mid = "yrm-fx" if is_usd else f"yrm-{key}"
        return (f"<div class=fxp data-k={key}>"
                f"<div style='margin:2px 0'>{'' if is_usd else f'1 {cur_nm} '}最新 <b style='font-size:15px'>{px:.{dec}f}</b>({d.index[-1]:%m/%d})"
                f"・1 月 <b style='color:{col(r1)}'>{f_(r1)}</b>・3 月 <b style='color:{col(r3)}'>{f_(r3)}</b>"
                f"・區間 {c.min():.{vdec}f}~{c.max():.{vdec}f}" + (f"<button type=button class=yrbtn data-m={_mid} title='近 1 年{title}與台股走勢'>📊 近1年</button>" if _yr else "") + "</div>"
                + (fx_warn_html(d.Close, tw) if is_usd else "") + usd_val_html(sym, cur_nm, rng, vdec, is_usd, key, title, FX_IC[key], dec) +
                f"<div class=altc data-note='{title}近 3 個月:藍=收盤、灰=MA20;數字上升=台幣貶值" + ("(外資通常匯出)" if is_usd else "") + f",下降=台幣升值。資料:Yahoo Finance {dsym}'>"
                f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block;max-width:{W_}px'>{tk}{xl}"
                f"<text x='{W_ - R_}' y='10' font-size='9.5' text-anchor='end'><tspan fill='#1a5fb4'>━收盤</tspan> <tspan fill='#999'>━MA20</tspan></text>"
                + pl(ma20, "#999", 1.1) + pl(c, "#1a5fb4", 1.6) + mk
                + f"<circle cx='{x_(n - 1):.1f}' cy='{y_(px):.1f}' r='3' fill='#1a5fb4' stroke='#fff' stroke-width='1'/></svg></div>" + _yr + "</div>")
    except Exception as e:
        print(title + " 匯率失敗", e); return ""


def crash_html(tw):
    rows = []
    for nm in CRASH_AVG:
        try:
            d = tw if nm == "台股" else yahoo_hl(CRASH_SYM[nm])
            if d is None or len(d) < 260: continue
            ca = crash_avg(d)
            if ca: CRASH_AVG[nm] = ca                     # 用最新完整資料重算平均
            n = 240 if nm == "那斯達克" else 220                       # 各市場年線:那斯達克 MA240,其他 MA220
            ma = d.Close.rolling(n).mean().dropna()
            bend = (float(ma.iloc[-1] / ma.iloc[-21] - 1), float(ma.iloc[-1] - ma.iloc[-2]), n)
            maf = d.Close.rolling(n).mean(); hv, lv = [], []          # 高檔:股災前最高收盤日的正乖離;低檔:股災期間最低價的負乖離
            for a, b in CRASH_WIN:
                w = d.loc[a:b]; t = w.Low.idxmin()
                pk_ = d.Close.loc[pd.Timestamp(a) - pd.DateOffset(years=1):t].idxmax()
                hv.append(float(d.Close[pk_] / maf[pk_] - 1)); lv.append(float((w.Low / maf.loc[a:b] - 1).min()))
            zone = (float(d.Close.iloc[-1] / ma.iloc[-1] - 1), float(np.mean(hv)), float(np.std(hv, ddof=1)), float(np.mean(lv)), float(np.std(lv, ddof=1)), hv, lv)
            wd = wave_dd(d); _hd = wd[1]
            try:                                           # 本波:高點收盤日的年線乖離、高點之後最低價的年線乖離
                wh = float(d.Close[_hd] / maf[_hd] - 1)
                _w = (d.Low.loc[_hd:] / maf.loc[_hd:] - 1).dropna(); wl, wld = float(_w.min()), _w.idxmin()
            except Exception:
                wh = wl = float("nan"); wld = _hd
            zone = zone + (wh, wl, wld)
            rows.append((nm,) + wd + (bend, zone)); CRASH_DD[nm] = rows[-1][1]
        except Exception as e:
            print("股災跌幅抓取失敗", nm, e)
    tr = []
    _ck = lambda b: "<b style='color:#d9534f'>✔</b>" if b else "<span style='color:var(--mut)'>—</span>"
    for nm, dd, hd, ld, bend, zone in rows:
        cd, hm, hs, lm, ls, hv, lv, wh, wl, wld = zone
        whc = "#b3261e" if wh >= hm else "#d9534f" if wh >= hm - hs else "var(--fg)"
        wlc = "#1e7d46" if wl <= lm else "#2e9e5b" if wl <= lm + ls else "var(--fg)"
        zc = "#b3261e" if cd >= hm else "#d9534f" if cd >= hm - hs else "#1e7d46" if cd <= lm else "#2e9e5b" if cd <= lm + ls else "var(--fg)"
        zt = (f"{nm} 年線 MA{bend[2]} 乖離。高檔=股災前最高收盤日的正乖離,各次 " + "、".join(f"{x:+.1%}" for x in hv)
              + f";平均 {hm:+.1%}、寬鬆=平均−1σ {hm - hs:+.1%}。低檔=股災期間最低價的負乖離,各次 " + "、".join(f"{x:+.1%}" for x in lv)
              + f";平均 {lm:+.1%}、寬鬆=平均+1σ {lm + ls:+.1%}")
        mu, sd = CRASH_AVG[nm]; x = -dd
        tag, col = (("超過+1σ", "#b3261e") if x > mu + sd else ("超過平均", "#d9534f") if x > mu else
                    ("平均−1σ內", "#e67e22") if x > mu - sd else ("尚淺", "#2e9e5b"))
        tr.append(f"<tr title='{nm}:近一年高點 {hd:%Y-%m-%d} → 最低價 {ld:%Y-%m-%d};一般股災平均 −{mu:.1%}(±1σ:−{mu - sd:.1%}~−{mu + sd:.1%})'>"
                  f"<td>{nm}</td><td style='color:{col};font-weight:700'>{dd:.1%}</td><td>−{mu - sd:.1%}</td><td>−{mu:.1%}</td><td>−{mu + sd:.1%}</td>"
                  f"<td style='color:{col};font-weight:700'>{tag}</td>"
                  f"<td title='MA{bend[2]} 20 日斜率 {bend[0]:+.2%}'>{_ck(bend[0] < 0)}</td>"
                  f"<td title='MA{bend[2]} 今天比昨天 {bend[1]:+,.1f}'>{_ck(bend[1] < 0)}</td>"
                  f"<td class=zl title='{zt}' style='color:{zc};font-weight:700'>{cd:+.1%}</td>"
                  f"<td class=zw title='本波高點 {hd:%Y-%m-%d} 收盤的年線乖離' style='color:{whc};font-weight:700'>{wh:+.1%}</td>"
                  f"<td title='{zt}' style='color:#d9534f'>{hm:+.1%}</td><td title='{zt}' style='color:#e8908c'>{hm - hs:+.1%}</td>"
                  f"<td class=zw title='本波高點之後最低價({wld:%Y-%m-%d})的年線乖離' style='color:{wlc};font-weight:700'>{wl:+.1%}</td>"
                  f"<td title='{zt}' style='color:#2e9e5b'>{lm:+.1%}</td><td title='{zt}' style='color:#5fb37f'>{lm + ls:+.1%}</td></tr>")
    if not tr: return ""
    pk = ""
    try:                                                   # 股災前高點的 MA220 正乖離(台股)
        v = []
        for a, b in CRASH_WIN:
            w = tw.loc[a:b]; t = w.Low.idxmin()
            p = tw.Close.loc[pd.Timestamp(a) - pd.DateOffset(years=1):t].idxmax(); v.append(tw.Close[p] / tw.MA[p] - 1)
        mu, sd = float(np.mean(v)), float(np.std(v, ddof=1))
        c = tw.Close.iloc[-250:]; p = c.idxmax(); now_ = float(tw.Close[p] / tw.MA[p] - 1)
        tag, col = (("超過+1σ", "#b3261e") if now_ > mu + sd else ("超過平均", "#d9534f") if now_ > mu else
                    ("超過85%", "#e67e22") if now_ > mu * 0.85 else ("未過熱", "#2e9e5b"))
        pk = (f"<div class=pkb title='股災前最高收盤日的 MA220 正乖離;平均/標準差=2011、2015、2018、2020、2022、2025 六次一般股災。各次:"
              + "、".join(f"{x:+.1%}" for x in v) + "'>"
              f"<b>台股股災前高點乖離</b> 本波 <b style='color:{col}'>{now_:+.1%}</b>({p:%m/%d})・平均 {mu:+.1%}・"
              f"±1σ {mu - sd:+.1%}~{mu + sd:+.1%}・85% {mu * 0.85:+.1%} <b style='color:{col}'>{tag}</b></div>")
    except Exception as e:
        print("高點乖離計算失敗", e)
    return ("<div class=crash><b title='跌幅一律用最低價:本波=近一年最高收盤後的最低價;平均/+1σ=2011、2015、2018、2020、2022、2025 六次一般股災(剔除 2000/2008),高點收盤→之後最低價'>📉 股災跌幅比較</b><span>(以最低價計;平均=一般股災,不含2000/2008;年線:那斯達克 MA240、其他 MA220)</span>"
            "<table><tr><th rowspan=2>市場</th><th colspan=5 class=zg>跌幅</th><th colspan=2 class=zg>年線</th><th colspan=7 class='zg zl'>年線乖離</th></tr>"
            "<tr><th>本波</th><th>−1σ</th><th>平均</th><th>+1σ</th><th>位置</th><th title='年線 20 日斜率 &lt; 0'>下彎</th><th title='年線今天比昨天低'>日降</th>"
            "<th class=zl>目前</th><th class=zw title='本波高點收盤日的年線乖離'>本波高</th><th title='股災前高點正乖離平均'>高均</th><th title='高檔寬鬆=平均−1σ'>高寬</th>"
            "<th class=zw title='本波高點之後最低價的年線乖離'>本波低</th><th title='股災期間最低價負乖離平均'>低均</th><th title='低檔寬鬆=平均+1σ'>低寬</th></tr>" + "".join(tr) + "</table>" + pk + "</div>")


def closed_month_gold(df):
    """每天可用的「已收完月 K」KD 是否黃金交叉(月底最後一個交易日算當月已收完,其餘看上個月)"""
    per = df.index.to_period("M")
    g = df.groupby(per).agg(High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"))
    k, d = model._kd(g.High.to_numpy(), g.Low.to_numpy(), g.Close.to_numpy())
    gold = pd.Series(k > d, index=g.index)
    last = pd.Series(per != pd.Series(per, index=df.index).shift(-1).values, index=df.index)
    t = df.index[-1]
    last.iloc[-1] = t.normalize() >= (t + pd.offsets.MonthEnd(0)).normalize()
    use = [p if l else p - 1 for p, l in zip(per, last)]
    return pd.Series([bool(gold.get(p, False)) for p in use], index=df.index)


FULL_FROM, FULL_F = pd.Timestamp("2026-07-01"), "data/cyc_full.json"      # 這天起的 6/6 轉出:以 ③「任兩項成立」那天當作全部買回,不再用舊的月 KD 金叉


def full_load():
    """{轉出日: ③ 全部買回日}"""
    return json.load(open(FULL_F, encoding="utf-8")) if os.path.exists(FULL_F) else {}


def full_save(cyc, last):
    """③ 全部買回的隔天才記錄(當天還要顯示「請全部買回」;隔天重算仍成立才算數)→ 有新記錄回 True"""
    fd = (cyc.get("sr") or {}).get("full_d")
    if cyc["state"] == "持有" or cyc.get("maout") or fd is None or cyc.get("exit") is None or cyc["exit"] < FULL_FROM or not cyc["sr"].get("us_ok", True): return False
    J, k = full_load(), f"{cyc['exit']:%Y-%m-%d}"
    if k in J or pd.Timestamp(fd[0]) >= last: return False
    J[k] = f"{pd.Timestamp(fd[0]):%Y-%m-%d}"; json.dump(J, open(FULL_F, "w", encoding="utf-8")); return True


def exit_cycle(m, allok, sid, mgold, full=None):
    """依買賣規則逐日追蹤目前所在階段(與 ladder7_grid.py 的 G1 回測相同)。
    6/6 成立 → 轉出;左側:距一年高點 -10/-15/-20/-25/-30% 各買 5/7.5/10/12.5/15%(Z<-2.5 直接補到 50%);
    右側:先決(Z≤0 / 距一年高點跌 20% / 轉出滿 252 日)成立後,已收完月K KD 金叉 → 全部買回;
    全部買回後跌破均價 20% → 再轉出(月 KD 需重新金叉)。
    全部買回當天即開始新的一段(過熱條件從頭累積),之後才會再判斷 6/6。"""
    c = m["台股收盤價"].to_numpy(); hi = m["台股收盤價"].rolling(250, min_periods=1).max().to_numpy()
    z = m["Z-SCORE"].to_numpy(); ok = allok.to_numpy(); sd = sid.to_numpy(); g = mgold.reindex(m.index).fillna(False).to_numpy()
    mav = m["220日均線"].to_numpy(dtype=float)
    dnr = streak(pd.Series(c < mav * (1 - INS_BAND), index=m.index)).to_numpy()
    upr = streak(pd.Series(c > mav, index=m.index)).to_numpy()
    slp = (m["220日均線"] / m["220日均線"].shift(SLOPE_DAYS) - 1).to_numpy()
    st = dict(pos=1.0, ex=None, why=None, arm=None, done=set(), buys=[], blk=None, fresh=False, back=None, avg=None,
              seen=False, maout=False, top=None, leftoff=False, lstop=None, invoff=None, inv2=None, via=None, lhs=True)
    import lhbak; lw = lhbak.weeks(m["台股收盤價"])          # 🛟 樂活備援:6/6 沒出現,週收盤跌破樂活下緣也轉出
    backs, exits6, viax = [], [], []
    for i in range(len(m)):
        if st["pos"] >= 1:
            if st["avg"] is not None:
                if mav[i] == mav[i] and c[i] > mav[i]: st["seen"] = True
                st["top"] = max(st["top"] or c[i], c[i])
                if USE_INS_A and c[i] <= st["top"] * (1 - STOP_DD):          # 保險 A:跌破買回以來最高收盤 20%(移動停損)
                    st.update(pos=0.0, ex=i, why="A", via=None, arm=None, done=set(), buys=[], fresh=False, avg=None, seen=False, maout=True, invoff=None, inv2=(i if c[i] < mav[i] else None))
                    continue
                if st["seen"] and dnr[i] >= INS_SELL_DAYS and slp[i] < INS_SLOPE:      # 保險 B:MA220
                    st.update(pos=0.0, ex=i, why="B", via=None, arm=None, done=set(), buys=[], fresh=False, avg=None, seen=False, maout=True, invoff=None, inv2=(i if c[i] < mav[i] else None))
                    continue
            if ok[i] and sd[i] != st["blk"]:
                exits6.append(m.index[i])
                st.update(pos=0.0, ex=i, why="6/6", via=None, arm=None, done=set(), buys=[], fresh=False, avg=None, seen=False, leftoff=False, lstop=None, invoff=None, inv2=(i if c[i] < mav[i] else None))
            elif i in lw:
                _w, _m, _l = lw[i]
                if _w > _m: st["lhs"] = True
                elif st["lhs"] and _w < _l and m.index[i] >= lhbak.START:          # 之後的步驟和 6/6 轉出完全相同(why 仍是 6/6,via 記錄是備援)
                    exits6.append(m.index[i]); viax.append(m.index[i])
                    st.update(pos=0.0, ex=i, why="6/6", via="樂活", arm=None, done=set(), buys=[], fresh=False, avg=None, seen=False, leftoff=False, lstop=None, invoff=None, inv2=(i if c[i] < mav[i] else None))
            continue
        if st["inv2"] is None and mav[i] == mav[i] and c[i] < mav[i]:          # 跌破年線 → 現金再買反1 25%
            st["inv2"] = i
        if st["invoff"] is None and mav[i] == mav[i] and c[i] <= mav[i] * (1 - INV_OUT):   # 反1 全賣 → 中華電、現金各半
            st["invoff"] = i
        if st["maout"]:                                   # 保險 A 或 B 轉出後:連 3 天站回 MA220 → 全部買回
            if upr[i] >= INS_DAYS:
                st.update(pos=1.0, maout=False, avg=c[i], seen=True, back=i, top=c[i], lhs=False)
            continue
        _new = m.index[st["ex"]] >= FULL_FROM                # 新做法:只看 ③
        if _new and (full or {}).get(f"{m.index[st['ex']]:%Y-%m-%d}") is not None and m.index[i] >= pd.Timestamp(full[f"{m.index[st['ex']]:%Y-%m-%d}"]):
            st.update(pos=1.0, avg=c[i], back=i, seen=False, top=c[i], leftoff=False, lstop=None, blk=None, lhs=False); backs.append(m.index[i])
            continue
        dd = c[i] / hi[i] - 1
        if st["arm"] is None:
            if z[i] <= 0: st["arm"] = ("Z≤0", i)
            elif dd <= -ARM_DD: st["arm"] = (f"跌{ARM_DD:.0%}", i)
            elif i - st["ex"] >= BACKUP_DAYS: st["arm"] = ("轉出滿 12 個月", i)
        if st["pos"] > 0 and not st["leftoff"] and st["buys"]:                    # ④ 左側停損
            la = sum(w * p for _, w, p in st["buys"]) / sum(w for _, w, _ in st["buys"])
            if c[i] <= la * (1 - LEFT_STOP):
                st.update(pos=0.0, buys=[], leftoff=True, lstop=(i, c[i], la))
        new = st["pos"]
        if not st["leftoff"]:
            if z[i] < HALF_Z and new < 0.5: new = 0.5
            if m.index[i] < LEFT_CUT:
                for k, (x, w) in enumerate(LEFT):
                    if k not in st["done"] and dd <= -x:
                        st["done"].add(k); new = min(0.5, new + w)
            elif mav[i] == mav[i]:
                for x, t in LEFT_MA:                       # MA220 乖離:跌到哪一級,左側就補到該級的累計比例
                    if c[i] <= mav[i] * (1 - x): new = max(new, min(0.5, t))
        if not g[i]: st["fresh"] = False
        if st["arm"] is not None and g[i] and not st["fresh"] and not _new: new = 1.0
        if new > st["pos"]:
            st["buys"].append((i, new - st["pos"], c[i])); st["pos"] = new
            if new >= 1:
                st["avg"] = sum(w * p for _, w, p in st["buys"]) / sum(w for _, w, _ in st["buys"])
                st["back"] = i; backs.append(m.index[i]); st["seen"] = False; st["top"] = c[i]; st["leftoff"] = False; st["lstop"] = None; st["lhs"] = False
                st["blk"] = None      # 全部買回當天即重算本段(由 warn_state 的 extra 處理),不再封鎖
    idx = m.index; h = hi[-1]
    nxt = next(((x, t - st["pos"]) for x, t in LEFT_MA if t > st["pos"] + 1e-9), None) if st["pos"] < 0.5 else None
    inv = [(w, p) for _, w, p in st["buys"]] if st["pos"] < 1 else []
    return dict(state="持有" if st["pos"] >= 1 else "空手", pos=st["pos"], exit=idx[st["ex"]] if st["ex"] is not None else None,
                n=(len(m) - 1 - st["ex"]) if st["ex"] is not None else 0, why=st["why"], via=st["via"] if st["pos"] < 1 else None, lhs=st["lhs"],
                arm=(st["arm"][0], idx[st["arm"][1]]) if st["arm"] else None, hi=h,
                left_avg=(sum(w * p for w, p in inv) / sum(w for w, _ in inv)) if inv else None,
                nxt=(nxt[0], nxt[1], float(mav[-1]) * (1 - nxt[0])) if nxt else None, arm_px=h * (1 - ARM_DD),
                avg=st["avg"], top=st["top"] if st["avg"] else None, stop_px=st["top"] * (1 - STOP_DD) if st["avg"] and USE_INS_A else None, back=idx[st["back"]] if st["back"] is not None else None,
                backs=backs, exits6=exits6, viax=viax, maout=st["maout"], seen=st["seen"], leftoff=st["leftoff"],
                lstop=(idx[st["lstop"][0]], st["lstop"][1], st["lstop"][2]) if st["lstop"] else None,
                invoff=(idx[st["invoff"]] if st["invoff"] is not None else None) if st["pos"] < 1 else None,
                invoff_today=st["invoff"] == len(m) - 1 and st["pos"] < 1, inv_px=float(mav[-1]) * (1 - INV_OUT),
                inv2=(idx[st["inv2"]] if st["inv2"] is not None else None) if st["pos"] < 1 else None,
                inv2_today=st["inv2"] == len(m) - 1 and st["pos"] < 1, ma_px=float(mav[-1]),
                ins=dict(dn=int(dnr[-1]), up=int(upr[-1]), slope=float(slp[-1]), ma=float(mav[-1]), ma99=float(mav[-1]) * (1 - INS_BAND),
                         close=float(c[-1])))


def _p(x):
    return f"{x * 100:g}%"


def inv_line(cy):
    """轉出期間反1(00632R)的處理:轉出時反1 25%、中華電 50%、現金 25%;跌破年線 → 現金再買反1 25%;乖離 −15% 反1 全賣,改中華電、現金各半"""
    if cy.get("invoff_today"):
        return "⚠ 今日收盤跌破 MA220−15%:請賣出全部反1(00632R),改中華電、現金各半(空手部位:中華電 75%、現金 25%)"
    if cy.get("invoff"):
        return f"反1:{cy['invoff']:%Y-%m-%d} 乖離跌破 −15% 已全賣,空手部位為中華電 75%、現金 25%"
    if cy.get("inv2_today"):
        return f"⚠ 今日收盤跌破年線 MA220({cy['ma_px']:,.0f}):請用現金再買反1(00632R)25%(空手部位:反1 50%、中華電 50%)"
    if cy.get("inv2"):
        return f"反1:{cy['inv2']:%Y-%m-%d} 跌破年線已加到 50%;收盤跌到 MA220−15%(約 {cy['inv_px']:,.0f})→ 反1 全賣,改中華電、現金各半"
    return (f"反1 25%、中華電 50%、現金 25%:收盤跌破年線 MA220(約 {cy['ma_px']:,.0f})→ 現金再買反1 25%;"
            f"跌到 MA220−15%(約 {cy['inv_px']:,.0f})→ 反1 全賣,改中華電、現金各半")


def simple_lines(sr):
    """簡化規則 ②③ 的提示(今天新達成的放最前面)"""
    L = [(f"⚠ 今日融資比值 {st['rat']:.2f} ≥1.0(跌幅已超過 25%):−{st['x']:.0%} 那批提早成立,請把 {st['w']:.0%} 轉回股票" if st.get('early') else
          f"⚠ 今日跌破 −{st['x']:.0%}({st['px']:,.0f}):請把 {st['w']:.0%} 轉回股票") for st in sr["steps"] if st["new"]]
    L += [f"⚠ 今日{re.sub('<[^>]+>', '', c_['nm']).replace('成立時手上反1 全部賣掉轉現金', '')}成立:請" + ("全部買回(③ 任兩個條件已成立,② 沒買完的一起補)" if (len(sr['conds']) == 1 or sum(x_["ok"] for x_ in sr["conds"]) >= 2) else f"買回 1/{len(sr['conds'])}")
          + (",並把手上剩下的反1 全部賣掉轉現金" if k_ == 0 and len(sr['conds']) > 1 else "") for k_, c_ in enumerate(sr["conds"]) if c_["new"]]
    nx = sr["nxt"]
    L.append(f"② 跌幅 {sr['dd']:+.1%}(最高 {sr['hi']:,.0f}):已轉換 {sr['conv']:.0%}"
             + (f";下一檔 −{nx['x']:.0%}({nx['px']:,.0f})轉 {nx['w']:.0%}" if nx else ";已全部轉換"))
    n3 = sum(c_["ok"] for c_ in sr["conds"])
    L.append(f"③ 買回 {n3}/{len(sr['conds'])}" + ("(任兩項成立 → 已全部買回)" if len(sr['conds']) > 1 and n3 >= 2 else "") + ":" + "、".join(f"{re.sub('<[^>]+>', '', c_['nm']).replace('成立時手上反1 全部賣掉轉現金', '')}{'☑' if c_['ok'] else '☐'}" for c_ in sr["conds"]))
    if sr.get("avg"):
        a_ = sr["avg"]
        L.append((f"⚠ ④ 停損:{sr['stop_d']:%m/%d} 收盤跌破 {a_ * (1 - SIMPLE_STOP):,.0f}(②+③ 均價 {a_:,.0f} −15%)→ 全部賣回現金,重新等 ③"
                  if sr.get("stop_d") is not None else
                  f"④ 停損:②+③ 均價 {a_:,.0f},收盤跌破 {a_ * (1 - SIMPLE_STOP):,.0f}(−15%,00631L −20% {a_ * 0.8:,.0f})→ 全部賣回現金"))
    return L


def cycle_lines(cy, z):
    """已轉出期間的提示(LINE 與網頁滑鼠說明用);持有中只在保險有效時提示停損價"""
    if cy["state"] == "持有":
        return []
    if cy["maout"]:
        i_ = cy["ins"]; nm = "保險 B(MA220)"
        _w = r1w(cy.get("exit"))
        return [(f"今日{nm}成立,請轉出:獲利金額 反1(00632R){fr_(_w['i0'])}、中華電 {fr_(_w['t0'])}、現金 {fr_(_w['c0'])}" if cy["n"] == 0 else
                 f"{nm}轉出 {cy['n']} 個交易日({cy['exit']:%Y-%m-%d} 起)"),
                f"連 {INS_DAYS} 天收盤站回 MA220({i_['ma']:,.0f})→ 全部買回;目前 {min(i_['up'], INS_DAYS)}/{INS_DAYS}"]
    W_ = r1w(cy.get("exit"))
    _t6 = "⚠ 今日樂活備援成立(週收盤跌破下緣,6/6 沒出現)" if cy.get("via") else "今日 6/6 成立"
    head = (f"{_t6},請轉出獲利金額:反1(00632R){fr_(W_['i0'])}、中華電 {fr_(W_['t0'])}、現金 {fr_(W_['c0'])}({r1rule(W_)})" if cy["n"] == 0 and cy["why"] == "6/6" else
            f"已轉出 {cy['n']} 個交易日({cy['exit']:%Y-%m-%d} 起)")
    if cy.get("inv2_today"):
        _ad = cy.get("sr") and cy["sr"]["inv"].get("add") is not None
        if W_.get("dv"):
            _s2b = cy.get("sr") and cy["sr"]["inv"].get("s2") is not None and cy["sr"]["inv"]["s2"] < cy["inv2"]
            inv = (f"今日收盤跌破年線 MA220({cy['ma_px']:,.0f});反1 這一輪已賣完,不用再買" if _s2b else
                   f"⚠ 今日收盤跌破年線 MA220({cy['ma_px']:,.0f}):請把獲利那筆剩下的中華電和現金全部買反1(00632R)")
        else: inv = f"⚠ 今日收盤跌破年線 MA220({cy['ma_px']:,.0f}):請把中華電全部轉成反1" + (f",反1 已加碼過,合計剛好 {fr_(W_['full'])}" if _ad else f",並用現金再買反1(00632R){fr_(W_['add'])},反1 合計 {fr_(W_['full'])}")
    elif cy.get("inv2"):
        inv = (f"反1:{cy['inv2']:%m/%d} 已跌破年線,獲利那筆應已全部買反1" if W_.get("dv") else
               f"反1:{cy['inv2']:%m/%d} 已跌破年線,反1 應已加到 {fr_(W_['full'])}(含中華電轉入)、現金 {fr_(1 - W_['full'])}")
    else:
        _iv = cy["sr"]["inv"] if cy.get("sr") else {}
        if W_.get("dv"):
            _dn = [f"{_iv[k_]:%m/%d} {n_}" for k_, n_ in (("add", "續漲 +5%"), ("dv", "背離")) if _iv.get(k_) is not None]
            _td = ([f"收盤 ≥ {_iv.get('padd', 0):,.0f}(+5%)"] if _iv.get("add") is None else []) + (["第一次廣度背離"] if _iv.get("dv") is None else [])
            inv = (f"反1 {fr_(W_['i0'] + W_['add'] * len(_dn))}" + (f"({'、'.join(_dn)}已加碼)" if _dn else "") + (f";{'、'.join(_td)} → {'各' if len(_td) > 1 else ''}再買反1 {fr_(W_['add'])}" if _td else "")
                   + f";收盤跌破年線 MA220(約 {cy['ma_px']:,.0f})→ 剩下的中華電和現金全部買反1")
        else: inv = (f"反1:{_iv['add']:%m/%d} 已續漲 +5% 加碼 {fr_(W_['add'])}(合計 {fr_(W_['i0'] + W_['add'])})" if _iv.get("add") is not None else
               f"反1 {fr_(W_['i0'])}、中華電 {fr_(W_['t0'])};收盤 ≥ {_iv.get('padd', 0):,.0f}(轉出日 +5%)→ 現金加碼反1 {fr_(W_['add'])}") + f";收盤跌破年線 MA220(約 {cy['ma_px']:,.0f})→ 中華電全轉反1、反1 補到合計 {fr_(W_['full'])}"
    L = [head, inv]
    iv = cy["sr"]["inv"] if cy.get("sr") else None
    if iv:
        if iv["s2_new"]:
            L.insert(1, f"⚠ 今日{iv['why']}:請賣出剩下的反1(00632R)")
        if iv.get("add_new"):
            L.insert(1, f"⚠ 今日收盤 ≥ 轉出日 +5%({iv['padd']:,.0f}):請用現金加碼反1(00632R){fr_(W_['add'])}")
        if iv.get("dv_new"):
            L.insert(1, f"⚠ 今日出現 6/6 出場後第一次廣度背離:請用現金加碼反1(00632R){fr_(W_['dv'])}{pvdiv.txt(iv['dv'])}")
        if iv["s1_new"]:
            L.insert(1, f"⚠ 今日收盤跌破 −15%({iv['px1']:,.0f}):請賣出 1/3 反1(00632R),不管賺賠")
        if iv["s2"] is not None:
            L.append(f"反1:{iv['s1']:%m/%d} 賣 1/3、{iv['s2']:%m/%d} {iv['why']} 已全賣")
        elif iv["s1"] is not None:
            L.append(f"反1:{iv['s1']:%m/%d} 已賣 1/3;收盤跌破 {iv['px2']:,.0f}(−25%),或 −15%~−25% 間站上 MA10({iv['ma10']:,.0f})→ 賣剩下")
        else:
            L.append(f"反1 賣出:收盤跌破 {iv['px1']:,.0f}(−15%)→ 賣 1/3;跌破 {iv['px2']:,.0f}(−25%)或 −15%~−25% 間站上 MA10 → 賣剩下")
    return L + (simple_lines(cy["sr"]) if cy.get("sr") else [])


def cycle_short(cy):
    """網頁卡片用的一行版本(維持卡片高度)"""
    if cy["state"] == "持有":
        return ""
    if cy["n"] == 0 and cy["why"] == "6/6":
        _w = r1w(cy.get("exit")); return f"今日{'樂活備援' if cy.get('via') else ' 6/6 '}成立,請轉出:反1 {fr_(_w['i0'])}、中華電 {fr_(_w['t0'])}、現金 {fr_(_w['c0'])}"
    if cy["maout"]:
        return (f"今日保險 {cy['why']} 成立,請轉出" if cy["n"] == 0 else
                f"保險{cy['why']}轉出{cy['n']}日｜站回MA220 {min(cy['ins']['up'], INS_DAYS)}/{INS_DAYS}")
    if cy.get("inv2_today"):
        iv = (cy.get("sr") or {}).get("inv") or {}
        _w = r1w(cy.get("exit")); return ("今日破年線(反1 已賣完,不用買)" if iv.get("s2") is not None and iv["s2"] < cy["inv2"] else "今日破年線:獲利全部買反1") if _w.get("dv") else f"今日破年線:中華電轉反1、反1補到 {fr_(_w['full'])}"
    sr = cy.get("sr")
    if not sr:
        return f"已轉出{cy['n']}日"
    iv = sr.get("inv") or {}
    if iv.get("add_new"):
        return f"今日續漲+5%,請用現金加碼反1 {fr_(r1w(cy.get('exit'))['add'])}"
    if iv.get("dv_new"):
        return f"今日背離,請用現金加碼反1 {fr_(r1w(cy.get('exit'))['dv'])}"
    if iv.get("s2_new"):
        return f"今日{iv['why']},請賣剩下的反1"
    if iv.get("s1_new"):
        return "今日跌破−15%,請賣1/3反1"
    new = [st for st in sr["steps"] if st["new"]]
    if new:
        return (f"今日融資比值達標,−30%批提早,請轉{sum(st['w'] for st in new):.0%}回股票" if new[-1].get('early') else f"今日跌破−{new[-1]['x']:.0%},請轉{sum(st['w'] for st in new):.0%}回股票")
    nc = [c_ for c_ in sr["conds"] if c_["new"]]
    if nc:
        return f"今日{re.sub('<[^>]+>', '', nc[0]['nm']).replace('成立時手上反1 全部賣掉轉現金', '')},請" + ("全部買回" if (len(sr['conds']) == 1 or sum(x_["ok"] for x_ in sr["conds"]) >= 2) else f"買回1/{len(sr['conds'])}")
    _n3 = sum(c_['ok'] for c_ in sr['conds'])
    return f"已轉出{cy['n']}日｜跌幅{sr['dd']:+.0%}｜已轉{sr['conv']:.0%}｜" + (f"買回{_n3}/{len(sr['conds'])}・任兩項成立=已全部買回" if len(sr['conds']) > 1 and _n3 >= 2 else f"買回{_n3}/{len(sr['conds'])}")


def z_level(closes, target, n=480):
    """明天收盤要到多少,480 日 Z-SCORE 才會剛好等於 target(視窗含當天收盤,二分法求解)"""
    w = [float(x) for x in closes[-(n - 1):]]
    def zf(c):
        a = w + [c]; mu = sum(a) / n
        sd = (sum((x - mu) ** 2 for x in a) / (n - 1)) ** 0.5
        return (c - mu) / sd if sd else 0.0
    lo, hi = min(w) * 0.3, max(w) * 2.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if zf(mid) < target: lo = mid
        else: hi = mid
    return (lo + hi) / 2


QUOTE_JSON = "data/quotes.json"   # 上市+上櫃全部股票/ETF 最新收盤 {代號: [名稱, 收盤, 資料日]}


def all_quotes():
    """全部上市+上櫃股票/ETF 最新收盤 {代號: [名稱, 收盤, 民國日期 YYYMMDD]}
    先抓證交所/櫃買中心「當日行情」(收盤後約 14:30 就有),抓不到再用 OpenAPI(常晚一天),最後才用上次存檔"""
    import json as _j, urllib.request
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        return _j.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore"))
    def num(v):
        try:
            x = float(str(v).replace(",", "").strip()); return x if x > 0 else None
        except Exception:
            return None
    roc = lambda d: f"{d.year - 1911}{d:%m%d}"
    q, got_tw, got_otc = {}, None, None
    today = _dt.now(_tz(_td(hours=8))).date()
    for k in range(6):                                              # 今天沒有(休市/還沒公布)就往前找
        d = today - _td(days=k)
        if d.weekday() >= 5: continue
        if got_tw is None:
            try:
                js = get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json")
                if js.get("stat") in (None, "OK"):
                    tabs = [(t.get("fields"), t.get("data")) for t in js.get("tables", []) if isinstance(t, dict)]
                    for f, data in tabs:
                        if not f or not data: continue
                        f = [str(x) for x in f]
                        if not any("證券代號" in x for x in f) or not any("收盤價" in x for x in f): continue
                        ic = next(i for i, x in enumerate(f) if "證券代號" in x); inm = next(i for i, x in enumerate(f) if "證券名稱" in x)
                        ip = next(i for i, x in enumerate(f) if "收盤價" in x)
                        n0 = len(q)
                        for r in data:
                            v = num(r[ip]) if len(r) > ip else None
                            if v: q[str(r[ic]).strip()] = [str(r[inm]).strip(), v, roc(d)]
                        if len(q) - n0 > 500: got_tw = d; break
            except Exception as e:
                print("證交所當日行情抓取失敗", d, e)
        if got_otc is None:
            try:
                js = get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d:%Y/%m/%d}&type=EW&response=json")
                for t in js.get("tables", []):
                    f = [str(x) for x in (t.get("fields") or [])]; data = t.get("data") or []
                    if not data or not any("代號" in x for x in f) or not any("收盤" in x for x in f): continue
                    ic = next(i for i, x in enumerate(f) if "代號" in x); inm = next(i for i, x in enumerate(f) if "名稱" in x)
                    ip = next(i for i, x in enumerate(f) if "收盤" in x)
                    n0 = len(q)
                    for r in data:
                        code = str(r[ic]).strip(); v = num(r[ip]) if len(r) > ip else None
                        if v and code not in q: q[code] = [str(r[inm]).strip(), v, roc(d)]
                    if len(q) - n0 > 300: got_otc = d; break
            except Exception as e:
                print("櫃買中心當日行情抓取失敗", d, e)
        if got_tw and got_otc: break
    if got_tw is None:                                              # 備援:OpenAPI(更新較慢)
        try:
            for r in get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"):
                v = num(r.get("ClosingPrice"))
                if v: q.setdefault(str(r.get("Code", "")).strip(), [str(r.get("Name", "")).strip(), v, str(r.get("Date", ""))])
        except Exception as e:
            print("上市收盤(OpenAPI)抓取失敗", e)
    if got_otc is None:
        try:
            for r in get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"):
                v = num(r.get("Close")); code = str(r.get("SecuritiesCompanyCode", "")).strip()
                if v and code: q.setdefault(code, [str(r.get("CompanyName", "")).strip(), v, str(r.get("Date", ""))])
        except Exception as e:
            print("上櫃收盤(OpenAPI)抓取失敗", e)
    print(f"收盤價:上市 {got_tw or 'OpenAPI'}、上櫃 {got_otc or 'OpenAPI'},共 {len(q)} 檔")
    try:
        if len(q) > 500:
            os.makedirs("data", exist_ok=True); _j.dump(q, open(QUOTE_JSON, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        elif os.path.exists(QUOTE_JSON):
            q = _j.load(open(QUOTE_JSON, encoding="utf-8")); print("收盤價用上次存檔")
    except Exception as e:
        print("收盤價存檔/讀檔失敗", e)
    return q


HV_JS = """<script>(function(){
function hvBind(sv){
 var o;try{o=JSON.parse(sv.getAttribute('data-hv'))}catch(e){return}sv._hv=1;
 var n=o.d.length;if(n<2)return;var par=sv.parentNode;if(getComputedStyle(par).position==='static')par.style.position='relative';
 var ns='http://www.w3.org/2000/svg',ln=document.createElementNS(ns,'line');ln.setAttribute('y1',0);ln.setAttribute('y2',sv.viewBox.baseVal.height);
 ln.setAttribute('stroke','#888');ln.setAttribute('stroke-width','.8');ln.setAttribute('stroke-dasharray','3 2');ln.style.display='none';sv.appendChild(ln);
 var bx=document.createElement('div');bx.className='hvbox';par.appendChild(bx);
 var note=par.closest('[data-note]');note=note?note.getAttribute('data-note'):'';
 function at(ev){var r=sv.getBoundingClientRect(),cx=(ev.touches?ev.touches[0].clientX:ev.clientX),x=(cx-r.left)/r.width*o.w;
  var i=Math.round((x-o.x0)/(o.x1-o.x0)*(n-1));i=Math.max(0,Math.min(n-1,i));var vx=o.x0+(o.x1-o.x0)*i/(n-1);
  ln.setAttribute('x1',vx);ln.setAttribute('x2',vx);ln.style.display='';
  bx.innerHTML=o.d[i].split('\\n').map(function(t,k){return k?t:'<b>'+t+'</b>'}).join('<br>');bx.style.display='block';
  var pr=par.getBoundingClientRect(),px=r.left-pr.left+vx*r.width/o.w;var hh=bx.offsetHeight;bx.style.top=((r.top-hh-2>=0)?(r.top-pr.top-hh-2):(r.bottom-pr.top+2))+'px';
  bx.style.left=(px>pr.width/2?Math.max(0,px-bx.offsetWidth-8):Math.min(pr.width-bx.offsetWidth,px+8))+'px';
  var q=bx.getBoundingClientRect(),W=document.documentElement.clientWidth,dx=q.left<2?2-q.left:q.right>W-2?Math.max(2-q.left,W-2-q.right):0;if(dx)bx.style.left=(parseFloat(bx.style.left)+dx)+'px';   // 不超出畫面
  q=bx.getBoundingClientRect();var ov=q.top<r.top?q.bottom-r.top+2:0;if(ov>0)bx.style.top=(parseFloat(bx.style.top)-ov)+'px'}
 sv.addEventListener('mousemove',at);sv.addEventListener('click',at);sv.addEventListener('touchstart',at,{passive:true});sv.addEventListener('touchmove',at,{passive:true});
 sv.addEventListener('mouseleave',function(){bx.style.display='none';ln.style.display='none'});
 if(note)sv.setAttribute('aria-label',note);
}
window.hvBind=hvBind;function hvAll(){document.querySelectorAll('svg[data-hv]').forEach(function(s){if(!s._hv)hvBind(s)})}hvAll();document.addEventListener('DOMContentLoaded',hvAll);   // 後面才出現的彈窗圖也要綁
document.addEventListener('click',function(e){if(!e.target.closest('svg[data-hv]'))document.querySelectorAll('.hvbox').forEach(function(b){b.style.display='none'})});
})();</script>"""


SYNC_KEYS = ["expo-v1", "rule_q0", "rule_qr", "pyramid-plans-v1", "pyramid-cur"]
SYNC_JS = """<script src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script><script>(function(){
var KEYS=""" + json.dumps(SYNC_KEYS) + """;
function enc(o){return btoa(unescape(encodeURIComponent(JSON.stringify(o)))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'')}
function dec(t){t=t.replace(/-/g,'+').replace(/_/g,'/');while(t.length%4)t+='=';return JSON.parse(decodeURIComponent(escape(atob(t))))}
var h=location.hash;
if(h.indexOf('#sync=')===0){try{var o=dec(h.slice(6));
 if(confirm('要把另一台裝置的設定(曝險計算、買賣規則總資金、金字塔)套用到這台裝置嗎?\\n這台原本的這些設定會被取代。')){
  Object.keys(o).forEach(function(k){if(KEYS.indexOf(k)>=0){try{localStorage.setItem(k,o[k])}catch(e){}}});
  history.replaceState(null,'',location.pathname);location.reload();return}
 history.replaceState(null,'',location.pathname)}catch(e){alert('同步連結讀取失敗')}}
var b=document.getElementById('syncbtn');if(!b)return;var box=document.getElementById('syncbox');
b.addEventListener('click',function(){var o={};KEYS.forEach(function(k){try{var v=localStorage.getItem(k);if(v!=null)o[k]=v}catch(e){}});
 var url=location.origin+location.pathname+'#sync='+enc(o);document.getElementById('synclink').value=url;
 var q=document.getElementById('syncqr');q.innerHTML='';
 if(window.QRCode){try{new QRCode(q,{text:url,width:200,height:200,correctLevel:QRCode.CorrectLevel.L})}catch(e){q.textContent='資料太多,無法做成 QR code,請用複製連結'}}
 else q.textContent='QR code 載入失敗,請用複製連結';
 box.style.display='block'});
document.getElementById('synccopy').addEventListener('click',function(){var i=document.getElementById('synclink');i.select();
 try{navigator.clipboard.writeText(i.value)}catch(e){document.execCommand('copy')}this.textContent='已複製'});
document.getElementById('syncclose').addEventListener('click',function(){box.style.display='none'});
})();</script>"""


EXPO_HTML = ("<div class=exb><div class=exh><b>📊 曝險計算</b><span id=exmini></span><span id=exdate></span><button type=button id=extog title='收合/展開曝險計算'>▲ 收合</button><button type=button id=syncbtn title='把這台裝置的設定(曝險、買賣規則總資金、金字塔)做成連結/QR code,用手機開啟就能套用'>📱 同步</button></div>"
             "<div id=exbody><div id=syncbox style='display:none'><div class=sbt>用手機掃描 QR code,或把連結傳到手機開啟,就會套用這台裝置的設定</div><div id=syncqr></div>"
             "<input id=synclink readonly><button type=button id=synccopy>複製連結</button><button type=button id=syncclose>關閉</button>"
             "<div class=sbt>設定只放在連結的 # 後面,不會上傳到網站伺服器;連結裡有你的持股資料,請只傳給自己。</div></div>"
             "<div class=exg><label>銀行可動用資金<input id=exbank inputmode=numeric placeholder='例:1,000,000'></label>"
             "<label>可質押比例<input id=expr inputmode=numeric value='60' style='width:42px'>%</label><span class=exloop title='借出來買股票再質押,同比例一直循環下去的借款上限 = 股票市值 × 比例 ÷ (1 − 比例)'>無限循環可借 <b id=exloop>—</b></span></div>"
             "<div class=exs>質押可取得金額 <b id=expl>—</b> <small>(股票市值 × 比例)</small></div><div class=exnote>⚠ 若用正2(槓桿 ETF)質押,建議只動用約 <b>20%</b>(比例改 20),避免大跌時維持率不足被斷頭</div>"
             "<table class=ext><thead><tr><th>代號</th><th>股名</th><th>股數</th><th>市價</th><th>成本價</th><th title='正2(槓桿 ETF)市值 ×2'>×2</th><th></th></tr></thead><tbody id=exrows></tbody></table>"
             "<button type=button id=exadd>+ 新增股票</button>"
             "<div class=exsum id=exsum></div>"
             "<div class=exadj><b>調整曝險</b> 目標 <input id=extgt inputmode=numeric value='100' style='width:46px'>%<div id=exadjr></div></div></div></div>")
EXPO_JS = """<script>(function(){var b=document.getElementById('exbody'),t=document.getElementById('extog'),x=document.querySelector('.exb');if(!b||!t)return;
function set(o){b.style.display=o?'':'none';t.textContent=o?'▲ 收合':'▼ 展開';x.classList.toggle('exc',!o);try{localStorage.setItem('exopen',o?'1':'0')}catch(_){}}
var o=true;try{o=localStorage.getItem('exopen')!=='0'}catch(_){}set(o);t.addEventListener('click',function(){set(b.style.display==='none')});var sb=document.getElementById('syncbtn');if(sb)sb.addEventListener('click',function(){if(b.style.display==='none')set(true)})})();</script><script>(function(){
var K='expo-v1',st={bank:'',pr:'60',tgt:'100',rows:[]};
try{var v=JSON.parse(localStorage.getItem(K)||'null');if(v&&typeof v==='object'){st.bank=v.bank||'';st.pr=v.pr||'60';st.tgt=v.tgt||'100';st.rows=Array.isArray(v.rows)?v.rows:[]}}catch(e){}
if(!st.rows.length)st.rows=[{code:'',sh:'',cost:'',lev:false}];
var Q=window.QUOTES||{},$=function(i){return document.getElementById(i)};
function n(x){return parseFloat(String(x||'').replace(/[^0-9.]/g,''))||0}
function f0(x){return Math.round(x).toLocaleString('en-US')}
function save(){try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}}
function isLev(c){return /^00[0-9]{3}L$/i.test(c)}
function draw(){var tb=$('exrows');tb.innerHTML='';
 var qm='';for(var qk in Q)if(String(Q[qk][2])>qm)qm=String(Q[qk][2]);function qd(d){d=String(d||'');if(!/^\\d{7}$/.test(d))return '';var o=d<qm;return '<br><small title="價格日期" style="color:'+(o?'#b35300':'#888')+'">'+d.slice(3,5)+'/'+d.slice(5)+(o?' 後沒成交':'')+'</small>'}
 st.rows.forEach(function(r,i){var q=Q[(r.code||'').toUpperCase()];var tr=document.createElement('tr');
  tr.innerHTML='<td><input class=c value="'+(r.code||'')+'" placeholder="00631L"></td><td class=nm>'+(q?q[0]:'—')+'</td>'+
  '<td><input class=s inputmode=numeric value="'+(r.sh?f0(n(r.sh)):'')+'" placeholder="股數"></td><td class=px>'+(q?q[1].toLocaleString('en-US')+(q[3]==null?'':'<br><small style="font-weight:700;color:'+(q[3]>0?'#d9534f':q[3]<0?'#2e9e5b':'#888')+'">'+(q[3]>0?'▲':q[3]<0?'▼':'')+Math.abs(q[3]).toFixed(1)+'%</small>')+qd(q[2]):'—')+'</td>'+
  '<td><input class=k inputmode=decimal value="'+(r.cost||'')+'" placeholder="每股"></td><td><input type=checkbox class=l '+(r.lev?'checked':'')+'></td><td><button class=x title="刪除">✕</button></td>';
  tb.appendChild(tr);
  var c=tr.querySelector('.c'),s=tr.querySelector('.s'),k=tr.querySelector('.k'),l=tr.querySelector('.l');
  c.addEventListener('change',function(){r.code=c.value.trim().toUpperCase();if(isLev(r.code))r.lev=true;save();draw()});
  s.addEventListener('input',function(){r.sh=String(n(s.value));save();calc()});
  s.addEventListener('blur',function(){s.value=r.sh&&n(r.sh)?f0(n(r.sh)):''});
  k.addEventListener('input',function(){r.cost=k.value.replace(/[^0-9.]/g,'');save();calc()});
  l.addEventListener('change',function(){r.lev=l.checked;save();calc()});
  tr.querySelector('.x').addEventListener('click',function(){st.rows.splice(i,1);if(!st.rows.length)st.rows.push({code:'',sh:'',cost:'',lev:false});save();draw()});
 });calc()}
function calc(){var mv=0,ex=0,cost=0,mvL=0,d='';
 st.rows.forEach(function(r){var q=Q[(r.code||'').toUpperCase()];var sh=n(r.sh);if(!q||!sh)return;var v=q[1]*sh;mv+=v;ex+=v*(r.lev?2:1);if(r.lev)mvL+=v;cost+=n(r.cost)*sh;d=q[2]||d});
 var bank=n(st.bank),pl=mv*n(st.pr)/100,den=bank+pl+cost,e=den?ex/den:0;
 $('expl').textContent=mv?f0(pl):'—';var rr=n(st.pr)/100;$('exloop').textContent=mv&&rr<1?f0(mv*rr/(1-rr)):'—';
 $('exsum').innerHTML='股票市值 <b>'+f0(mv)+'</b>・曝險市值 <b>'+f0(ex)+'</b>'+(mvL?' <small>(正2 已 ×2)</small>':'')+'<br>分母 = 銀行 '+f0(bank)+' + 質押 '+f0(pl)+' + 成本 '+f0(cost)+' = <b>'+f0(den)+'</b>'+
  '<div class=exbig>曝險 <b style="color:'+(e>1.2?'#c0392b':e>0.8?'#e67e22':'#1f8a5b')+'">'+(den?(e*100).toFixed(1)+'%':'—')+'</b></div>';
 var t=n(st.tgt)/100,diff=ex-t*den,out='';
 if(den&&ex){if(Math.abs(diff)<1)out='已在目標';else if(diff>0)out='要降到 '+(t*100).toFixed(0)+'%:賣出 <b>正2 市值 '+f0(diff/2)+'</b> 或 <b>一般股票市值 '+f0(diff)+'</b>';
  else out='要升到 '+(t*100).toFixed(0)+'%:可再買 <b>正2 市值 '+f0(-diff/2)+'</b> 或 <b>一般股票市值 '+f0(-diff)+'</b>';
  out+='<br><small>以目前分母估算(賣出後分母會小幅變動)</small>'}
 $('exadjr').innerHTML=out;$('exmini').innerHTML=den?'曝險 <b style="color:'+(e>1.2?'#c0392b':e>0.8?'#e67e22':'#1f8a5b')+'">'+(e*100).toFixed(1)+'%</b>':'';$('exdate').textContent=d?'市價日 '+(/^[0-9]{7}$/.test(d)?d.slice(0,3)+'/'+d.slice(3,5)+'/'+d.slice(5):d):'';}
$('exbank').value=st.bank?f0(n(st.bank)):'';$('expr').value=st.pr;$('extgt').value=st.tgt;
$('exbank').addEventListener('input',function(){st.bank=String(n(this.value));save();calc()});
$('exbank').addEventListener('blur',function(){this.value=n(st.bank)?f0(n(st.bank)):''});
$('expr').addEventListener('input',function(){st.pr=this.value;save();calc()});
$('extgt').addEventListener('input',function(){st.tgt=this.value;save();calc()});
$('exadd').addEventListener('click',function(){st.rows.push({code:'',sh:'',cost:'',lev:false});save();draw()});
draw();})();</script>"""


PYR_HTML = ("<div class=pyb><div class=pyh><b>🔺 金字塔加碼</b><select id=pysel aria-label='選擇方案'></select>"
            "<a href='https://yopoyuan-star.github.io/Pyramid-Layout-Spreadsheet/' target=_blank rel=noopener>完整頁 →</a></div>"
            "<label class=pyl>可投入總金額 <input id=pyamt inputmode=numeric placeholder='例:1,000,000'></label>"
            "<table class=pyt><tr><th>下跌</th><th>比例</th><th>投入金額</th><th>已執行</th></tr>"
            + "".join(f"<tr><td>−{d}%</td><td>{w}%</td><td class=pyv>—</td><td><input type=checkbox class=pyck data-k={k}></td></tr>"
                      for k, (d, w) in enumerate(zip((15, 20, 25, 30), (20, 25, 25, 30))))
            + "</table><div class=pyf><span id=pymode></span><button type=button id=pyclr>清除打勾</button></div></div>")
PYR_JS = """<script>(function(){
var W=[20,25,25,30],KEY='pyramid-plans-v1',N=3,st=[],cur=0;
var sel=document.getElementById('pysel'),amt=document.getElementById('pyamt');if(!sel)return;
var v=document.querySelectorAll('.pyv'),ck=document.querySelectorAll('.pyck'),mode=document.getElementById('pymode');
function dg(x){return String(x||'').replace(/[^0-9]/g,'').slice(0,12)}
function fmt(n){return Math.round(n).toLocaleString('en-US')}
function load(){var a=null;try{a=JSON.parse(localStorage.getItem(KEY)||'null')}catch(e){}
 st=[];for(var i=0;i<N;i++){var o=(Array.isArray(a)&&a[i])||{};st.push({name:String(o.name||''),amount:dg(o.amount),memo:String(o.memo||''),done:W.map(function(_,k){return Array.isArray(o.done)&&o.done[k]===true})})}}
function save(){try{localStorage.setItem(KEY,JSON.stringify(st))}catch(e){}}
function opts(){sel.innerHTML='';for(var i=0;i<N;i++){var o=document.createElement('option');o.value=i;o.textContent=st[i].name||('方案 '+(i+1));sel.appendChild(o)}sel.value=cur}
function render(){var s=st[cur],t=parseInt(s.amount||'0',10)||0,demo=!t,T=demo?1000000:t,used=0,n=0,got=0;
 for(var k=0;k<W.length;k++){var x=k==W.length-1?T-used:Math.round(T*W[k]/100);used+=x;v[k].textContent=fmt(x);v[k].classList.toggle('demo',demo);v[k].classList.toggle('done',s.done[k]);ck[k].checked=s.done[k];if(s.done[k]){n++;got+=x}}
 if(document.activeElement!==amt)amt.value=t?fmt(t):'';
 mode.textContent=(demo?'範例:以 1,000,000 試算':'合計 '+fmt(T))+(n?' ・ 已執行 '+n+'/4 檔 '+fmt(got):'')}
load();try{cur=Math.min(N-1,parseInt(localStorage.getItem('pyramid-cur')||'0',10)||0)}catch(e){}opts();render();
sel.addEventListener('change',function(){cur=+sel.value;try{localStorage.setItem('pyramid-cur',cur)}catch(e){}render()});
amt.addEventListener('input',function(){st[cur].amount=dg(amt.value);amt.value=st[cur].amount?fmt(+st[cur].amount):'';save();render()});
ck.forEach(function(c,k){c.addEventListener('change',function(){st[cur].done[k]=c.checked;save();render()})});
document.getElementById('pyclr').addEventListener('click',function(){st[cur].done=W.map(function(){return false});save();render()});
window.addEventListener('storage',function(e){if(e.key===KEY){load();opts();render()}});
})();</script>"""


BUYBACK_BRK = 0.015   # ③ 買回:轉出後須先收盤跌破 MA220×(1−1.5%) 再站上 MA220+2%(2026-11 回測近 20 年 16.6%→17.0%)
SIMPLE_R2 = 0.6       # 簡化版 ② 預設用總資金 6 成(網頁可改)
SIMPLE_STOP = 0.15    # 簡化版 ④ 停損:②+③ 平均成本跌 15%(00631L 用 20%)
DD_STEPS = [(0.15, 0.20), (0.20, 0.25), (0.25, 0.25), (0.30, 0.30)]   # 簡化版 ②:最高點到最低點跌幅 → 轉換比例(合計 100%)
EARLY_DD, EARLY_RATIO = 0.25, 1.0   # −30% 那批提早:跌幅超過 25% 且融資跌幅÷大盤跌幅 ≥ 1.0


VOL_CSV = "data/twvol.csv"     # 大盤每日成交金額(億元),證交所 FMTQIK,只補缺的月份


def tw_volume(df, months=16):
    """回傳每日成交金額(億元) Series;快取在 data/twvol.csv,每次只抓缺少的月份和當月"""
    import json, time, urllib.request
    try:
        old = pd.read_csv(VOL_CSV, parse_dates=["Date"]).set_index("Date")["Amt"] if os.path.exists(VOL_CSV) else pd.Series(dtype=float)
    except Exception:
        old = pd.Series(dtype=float)
    try:                                                   # 2004 起的長期成交金額(data/hist/amt_long.csv,回補過)補在前面,放大 K 線 20 年才有量
        _lg = pd.read_csv("data/hist/amt_long.csv", dtype={"date": str})
        _lg = pd.Series(_lg["成交金額億"].values, index=pd.to_datetime(_lg["date"], format="%Y%m%d")).astype(float)
        old = pd.concat([_lg[~_lg.index.isin(old.index)], old]).sort_index()
    except Exception as e:
        print("長期成交金額讀取失敗", e)
    end = df.index[-1]; got = dict(old.items())
    have = {(d.year, d.month) for d in old.index}
    for k in range(months - 1, -1, -1):
        mth = (end.to_period("M") - k).to_timestamp()
        if (mth.year, mth.month) in have and k > 0:
            continue
        try:
            req = urllib.request.Request(f"https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={mth:%Y%m}01&response=json", headers={"User-Agent": "Mozilla/5.0"})
            js = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore"))
            tb = js.get("tables") or [{"fields": js.get("fields"), "data": js.get("data")}]
            for t in tb:
                f = t.get("fields") or []; data = t.get("data") or []
                if not f or "成交金額" not in "".join(map(str, f)): continue
                ia = next(i for i, x in enumerate(f) if "成交金額" in str(x))
                for r in data:
                    y, mo, dd = str(r[0]).strip().split("/")
                    got[pd.Timestamp(int(y) + 1911, int(mo), int(dd))] = float(str(r[ia]).replace(",", "")) / 1e8
            time.sleep(1.5)
        except Exception as e:
            print("成交金額抓取失敗", mth.strftime("%Y-%m"), e)
    ser = pd.Series(got, dtype=float).sort_index()
    try:
        if len(ser):
            os.makedirs("data", exist_ok=True); ser.rename("Amt").rename_axis("Date").to_frame().to_csv(VOL_CSV, float_format="%.2f")
    except Exception as e:
        print("成交金額存檔失敗", e)
    return ser


def hv(x0, x1, w, labels, note=""):
    """圖表滑鼠提示:回傳放在 <svg> 上的 data-hv 屬性(每個點一段文字,換行用 \\n)"""
    import html as _h
    return ' data-hv="' + _h.escape(json.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": note}, ensure_ascii=False)) + '"'


LZ_KEEP = set()                                              # 其他程式自己寫進 docs/lz/ 的檔案(lazy_frags 清檔時保留)
VER_JS = """<script>(function(){var V='__PV__',last=0,no='';function ck(){if(document.hidden||Date.now()-last<60000)return;last=Date.now();fetch('lz/ver.txt?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.ok?r.text():''}).then(function(t){t=t.trim();if(!/^\\d{14}$/.test(t)||t<=V||t===no||document.getElementById('pvbar'))return;
var d=document.createElement('div');d.id='pvbar';d.style.cssText='position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:2147483000;background:#1a5fb4;color:#fff;border-radius:999px;padding:9px 8px 9px 18px;font-size:15px;font-weight:800;box-shadow:0 4px 16px rgba(0,0,0,.35);cursor:pointer;white-space:nowrap;display:flex;align-items:center;gap:10px';
d.innerHTML="<span>🔄 有新資料,點我更新</span><span title='先不要' style='padding:0 10px;border-left:1px solid rgba(255,255,255,.4)'>✕</span>";
d.onclick=function(e){if(e.target===d.lastChild){no=t;d.remove();return}location.replace(location.pathname+'?v='+t)};document.body.appendChild(d);pos()}).catch(function(){})}
// 放大或「電腦版網站」時:固定在眼睛看得到的畫面下方、大小不變
var vv=window.visualViewport;function pos(){var d=document.getElementById('pvbar');if(!d||!vv)return;var k=screen.width<700?vv.width/Math.min(screen.width,innerWidth):1/vv.scale;d.style.transformOrigin='50% 100%';d.style.left=(vv.offsetLeft+vv.width/2)+'px';d.style.bottom='auto';d.style.top=(vv.offsetTop+vv.height-18*k-d.offsetHeight)+'px';d.style.transform='translateX(-50%) scale('+k+')'}
if(vv){vv.addEventListener('resize',pos);vv.addEventListener('scroll',pos)}window.addEventListener('scroll',pos,{passive:true});
document.addEventListener('visibilitychange',ck);window.addEventListener('pageshow',ck);window.addEventListener('focus',ck);setInterval(ck,600000)})();</script>"""
LAZY_IDS = ["kzbig", "mbm", "sgm", "cbm", "nkm", "yrm-jpy", "yrm-eur", "yrm-gbp", "yrm-aud", "yrm-cny", "yrm-krw", "yrm-thb", "yrm-fx", "yrm-dxy", "ecm", "instm", "fgm", "tpm", "gbm"]   # 彈窗內容改成網頁載入後才抓(docs/lz/)


def _el_span(page, eid):
    """找 id=eid 元素:回傳 (開始標籤起點, 開始標籤終點, 結束標籤起點);找不到回 None。用 HTMLParser,script 內的字串不會干擾"""
    from html.parser import HTMLParser
    VOID = {"br", "img", "input", "meta", "link", "hr", "wbr", "source", "col", "area", "base", "param", "track", "embed"}
    lines = page.split("\n"); cum = [0]
    for l in lines: cum.append(cum[-1] + len(l) + 1)

    class P(HTMLParser):
        def __init__(s_):
            super().__init__(convert_charrefs=False); s_.st = []; s_.res = None
        def off(s_):
            ln, col = s_.getpos(); return cum[ln - 1] + col
        def handle_starttag(s_, t, at):
            if s_.res or t in VOID: return
            o = s_.off(); txt = s_.get_starttag_text() or ""
            s_.st.append((t, dict(at).get("id"), o, o + len(txt)))
        def handle_startendtag(s_, t, at): pass
        def handle_endtag(s_, t):
            if s_.res: return
            for k in range(len(s_.st) - 1, -1, -1):
                if s_.st[k][0] == t:
                    tg, i_, a_, b_ = s_.st[k]; del s_.st[k:]
                    if i_ == eid: s_.res = (a_, b_, s_.off())
                    break
    p_ = P()
    try:
        p_.feed(page)
    except Exception:
        return None
    return p_.res


def lazy_frags(page):
    """大彈窗的內容搬到 docs/lz/<id>-<hash>.html,網頁載入完成後背景抓回來塞進去(首頁變小、手機打開較快)。
    還沒抓完前點按鈕:先擋住這次點擊,抓完再自動補點一次。任何一步失敗就保留原樣"""
    import hashlib, glob
    try:
        os.makedirs("docs/lz", exist_ok=True); keep = set(); moved = 0
        for eid in LAZY_IDS:
            sp = _el_span(page, eid)
            if not sp: continue
            a_, b_, c_ = sp; inner = page[b_:c_]
            if len(inner) < 20000: continue
            import re as _re
            e_end = page.find(">", c_) + 1; k = e_end; tail = ""             # 緊接在彈窗後面的 <script>(會在載入時抓彈窗內元素)一起搬進去
            while True:
                mm = _re.match(r"\s*<script\b[^>]*>.*?</script>", page[k:], _re.S)
                if not mm: break
                tail += mm.group(0); k += mm.end()
            inner = inner + tail
            h = hashlib.md5(inner.encode()).hexdigest()[:10]; fn = f"lz/{eid}-{h}.html"; keep.add(fn)
            with open("docs/" + fn, "w", encoding="utf-8") as f: f.write(inner)
            tag = page[a_:b_]; tag2 = tag[:-1] + f" data-lz='{fn}'>"
            page = page[:a_] + tag2 + page[c_:e_end] + page[k:]; moved += len(inner)
        for f in glob.glob("docs/lz/*.html"):
            if f[5:] not in keep and f[5:] not in LZ_KEEP: os.remove(f)
        if not keep: return page
        js = ("<script>(function(){var R=0,Q=[];document.documentElement.classList.add('lzw');"
              "function run(el){[].slice.call(el.querySelectorAll('script')).forEach(function(o){var n=document.createElement('script');"
              "[].slice.call(o.attributes).forEach(function(a){n.setAttribute(a.name,a.value)});n.text=o.text;o.parentNode.replaceChild(n,o)})}"
              "function go(){var L=[].slice.call(document.querySelectorAll('[data-lz]'));"
              "Promise.all(L.map(function(el){return fetch(el.getAttribute('data-lz')).then(function(r){if(!r.ok)throw 0;return r.text()}).then(function(t){return [el,t]})}))"
              ".then(function(a){a.forEach(function(x){x[0].insertAdjacentHTML('afterbegin',x[1]);x[0].removeAttribute('data-lz');run(x[0]);if(window.hvBind)[].slice.call(x[0].querySelectorAll('svg[data-hv]')).forEach(function(v){try{window.hvBind(v)}catch(e){}})});if(window._hvcGo)window._hvcGo();done()})"
              ".catch(function(){if(!go.n){go.n=1;setTimeout(go,3000)}else{console.log('lz 載入失敗');done()}})}"
              "function done(){R=1;document.documentElement.classList.remove('lzw');var q=Q;Q=[];q.forEach(function(t){try{t.click()}catch(e){}})}"
              "window.addEventListener('click',function(e){if(R)return;var t=e.target;if(!t||!t.closest)return;e.preventDefault();e.stopImmediatePropagation();Q=[t];document.body.style.cursor='progress';setTimeout(function(){document.body.style.cursor=''},1500)},true);"
              "if(document.readyState==='complete')setTimeout(go,50);else window.addEventListener('load',function(){setTimeout(go,50)})})();</script>")
        print(f"彈窗延後載入:{len(keep)} 個,首頁少 {moved / 1e6:.2f} MB")
        return page.replace("<head><meta charset=\"utf-8\">", "<head><meta charset=\"utf-8\">" + js, 1)
    except Exception as e:
        print("彈窗延後載入失敗,保留原樣:", e)
        return page


def lazy_plotly(page):
    """把 Plotly(cdn 同步載入 ~1 MB + 7 張圖一開網頁就畫)改成:圖捲到畫面附近(或切到該分頁)才載入 plotly.js、才畫。
    找不到 Plotly 就原樣回傳"""
    import re as _re
    m_ = _re.search(r'<script[^>]*src="(https://cdn\.plot\.ly/[^"]+)"[^>]*></script>', page)
    if not m_ or "Plotly.newPlot(" not in page: return page
    src = m_.group(1)
    page = page.replace(m_.group(0), "", 1).replace("Plotly.newPlot(", "__lzPlot(")
    js = ("<script>(function(){var P=[],L=0,U=" + json.dumps(src) + ";"
          "function need(cb){if(window.Plotly)return cb();P.push(cb);if(L)return;L=1;var s=document.createElement('script');s.src=U;s.charset='utf-8';"
          "s.onload=function(){var q=P;P=[];q.forEach(function(f){try{f()}catch(e){console.log(e)}})};document.head.appendChild(s)}"
          "function fity(g){if(!g||!g.on||g._fy)return;g._fy=1;var busy=0;g.on('plotly_relayout',function(e){if(busy)return;var xr=e['xaxis.range']||(e['xaxis.range[0]']!=null?[e['xaxis.range[0]'],e['xaxis.range[1]']]:null);if(!xr||e['yaxis.range[0]']!=null&&g._fullLayout.dragmode==='zoom')return;"
          "var a=+new Date(String(xr[0]).replace(' ','T')),b=+new Date(String(xr[1]).replace(' ','T')),lo=Infinity,hi=-Infinity;(g._fullData||[]).forEach(function(t){if((t.yaxis&&t.yaxis!=='y')||t.visible!==true||!t.x||!t.y)return;for(var i=0;i<t.x.length;i++){var x=+new Date(t.x[i]),y=t.y[i];if(x>=a&&x<=b&&y!=null&&isFinite(y)){if(y<lo)lo=y;if(y>hi)hi=y}}});"
          "if(!(hi>lo))return;var p=(hi-lo)*.06;busy=1;Plotly.relayout(g,{'yaxis.range':[lo-p,hi+p]}).then(function(){busy=0},function(){busy=0})})}"
          "function plot(a){var r=Plotly.newPlot.apply(Plotly,a);if(r&&r.then)r.then(fity);return r}"
          "var io=('IntersectionObserver' in window)?new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){io.unobserve(e.target);var a=e.target._lz;e.target._lz=null;if(a)need(function(){plot(a)})}})},{rootMargin:'900px 0px'}):null;"
          "window.__lzPlot=function(){var a=[].slice.call(arguments),el=typeof a[0]==='string'?document.getElementById(a[0]):a[0];"
          "if(!io||!el){need(function(){plot(a)});return}el._lz=a;io.observe(el)};})();</script>")
    return page.replace("<head><meta charset=\"utf-8\">", "<head><meta charset=\"utf-8\">" + js, 1)


def wk_last(df, d):
    """該週最後一個交易日"""
    s_ = df.index[(df.index <= d) & (df.index > d - pd.Timedelta(days=7))]
    return s_[-1] if len(s_) else d


VIAX = set()                                                 # 用樂活備援出場的日期(標籤不寫 6/6)
EX66 = []                                                    # 6/6 出場日(exit_cycle 算出,畫 K 線標記用)
IVQ = None                                                   # 反1 燈狀態(高檔燈共用)
HICF = {}                                                    # 高檔確認日 → (出場日, 站上年線 %, 120 日最高 %, 先跌破年線日)(6/6 出場後第一次廣度背離,和高檔燈同一套)→ K 線圖用亮綠標籤,不畫橘色廣度背離
BRMK = []                                                    # 年線廣度標記 (日期, "up"=回升止跌 / "dv"=高檔背離),畫 K 線用


def week_chart(df, vol, W_=460, H_=420, freq="W", warn=True, years=None):
    """台股週K:近一年最高點往前半年到今天,含 MA48 週線與每週成交金額"""
    try:
        c = df.Close; hi_i = c.iloc[-250:].idxmax()
        U = {"D": "日", "W": "週", "M": "月"}[freq]          # 日線 / 週線 / 月線 共用同一套畫法
        P3 = {"D": (20, 60, 220), "W": (12, 48, 260), "M": (12, 60, 120)}[freq]
        N3 = {"D": ("MA20 月", "MA60 季", "MA220 年"), "W": ("MA12 季", "MA48 週", "5年線"), "M": ("MA12 年", "MA60 5年", "MA120 10年")}[freq]
        S3 = {"D": "年線", "W": "5年線", "M": "10年線"}[freq]
        if freq == "D":
            wk = df[["Open", "High", "Low", "Close"]].copy()
            rule = None
        else:
            rule = "W-FRI"
            if freq == "M":
                try: pd.Series([1], index=pd.to_datetime(["2020-01-31"])).resample("ME").sum(); rule = "ME"
                except Exception: rule = "M"
            wk = df.resample(rule).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
        wk["MA12"] = wk.Close.rolling(P3[0]).mean()       # 短均線(橘)
        wk["MA48"] = wk.Close.rolling(P3[1]).mean()       # 中均線(紫)
        wk["MA260"] = wk.Close.rolling(P3[2]).mean()      # 長均線(綠虛線)
        if len(vol): wk["Vol"] = (vol if rule is None else vol.resample(rule).sum()).reindex(wk.index)
        else: wk["Vol"] = np.nan
        try: wk["Nd"] = 1.0 if rule is None or not len(vol) else vol.dropna().resample(rule).count().reindex(wk.index).replace(0, np.nan)
        except Exception: wk["Nd"] = 1.0
        # 收完週KD:只用已收完的週(今天不是週五就排除本週),9 週 RSV,K=2/3K+1/3RSV,D=2/3D+1/3K
        _done = (freq == "D" or (freq == "W" and df.index[-1].weekday() >= 4)
                 or (freq == "M" and (df.index[-1] + pd.offsets.BDay(1)).month != df.index[-1].month))
        wc = wk if _done else wk.iloc[:-1]
        rsv = ((wc.Close - wc.Low.rolling(9).min()) / (wc.High.rolling(9).max() - wc.Low.rolling(9).min()) * 100).fillna(50)
        Kc, Dc = [], []; k_, d_ = 50.0, 50.0
        for v in rsv: k_ = k_ * 2 / 3 + v / 3; d_ = d_ * 2 / 3 + k_ / 3; Kc.append(k_); Dc.append(d_)
        wk["cK"] = pd.Series(Kc, index=wc.index).reindex(wk.index); wk["cD"] = pd.Series(Dc, index=wc.index).reindex(wk.index)
        w = wk.iloc[-130:] if freq == "D" else wk.iloc[-120:] if freq == "M" else wk.loc[hi_i - pd.DateOffset(months=6):]
        if years:                                                      # 放大圖:近 N 年
            w = wk.loc[wk.index[-1] - pd.DateOffset(years=years):]
        n = len(w); L_, R_ = 6, 50; PT = 8; VH = 54; KH = 58; GP = 0 if years else 14 if freq == "W" else 48; PH = H_ - VH - KH - 46 - GP; VT = PT + PH + 10 + GP; KT = VT + VH + 14
        lo_, hi_ = float(min(w.Low.min(), w.MA48.min(), w.MA12.min(), w.MA260.min())), float(max(w.High.max(), w.MA48.max(), w.MA12.max(), w.MA260.max())); pad = (hi_ - lo_) * .04; lo_ -= pad; hi_ += pad * (3 if years else 6)      # 上方多留空間,標籤不會壓到 K 棒和價格刻度
        bw = (W_ - L_ - R_ - (12 if years else 0)) / n;      # 放大圖右邊留 12,最後一根下方的組合燈才不會蓋到價格刻度
        x_ = lambda i: L_ + bw * (i + .5)
        y_ = lambda v: PT + PH * (hi_ - v) / (hi_ - lo_)
        vmax = float(w.Vol.max()) if w.Vol.notna().any() else 0
        out = ""; yd = 3 if years else 1                          # 放大圖會再垂直拉大,座標要留 3 位小數
        out_v = ""                                                 # 放大圖的成交量另外放一層
        am = lambda v, t: f"<g class=aym data-y='{y_(v):.3f}'>{t}</g>" if years else t      # 標記:跟著價格移動、本身不變形
        if years: out += f"<clipPath id=kc{freq}{years}><rect x='0' y='{PT - 6}' width='{W_}' height='{PH + 12}'/></clipPath>"
        for k in range(5):                                         # 價格刻度
            v = lo_ + (hi_ - lo_) * k / 4
            out += (f"<line{' class=ays' if years else ''} x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='var(--line)' stroke-width='.6'/>"
                    f"<text class='yax{' ays' if years else ''}' x='{W_ - R_ + 3}' y='{y_(v) + 3:.1f}' font-size='9.5' fill='var(--mut)'>{v:,.0f}</text>")
        if years: out += f"<g clip-path='url(#kc{freq}{years})'><g class=ayz>"
        for i, (d, r) in enumerate(w.iterrows()):
            up = r.Close >= r.Open; col = "#d9534f" if up else "#2e9e5b"
            if years and i % 200 == 0:                             # 每 200 根一組,畫面外的先不畫,捲動才順
                _cg = ("</g>" if i else "") + f"<g class=ayc data-i={i}>"; out += _cg; out_v += _cg
            out += f"<line x1='{x_(i):.1f}' x2='{x_(i):.1f}' y1='{y_(r.High):.{yd}f}' y2='{y_(r.Low):.{yd}f}' stroke='{col}' stroke-width='1'/>"
            yt, yb = y_(max(r.Open, r.Close)), y_(min(r.Open, r.Close))
            if years:                                              # 實體用橫線框住:開收同價時仍看得到一條線,拉大也不會變厚
                out += f"<rect x='{x_(i) - bw * .36:.1f}' y='{yt:.3f}' width='{bw * .72:.1f}' height='{yb - yt + .001:.3f}' fill='{col}' stroke='{col}' stroke-width='.7'/>"
            else:
                out += f"<rect x='{x_(i) - bw * .36:.1f}' y='{yt:.1f}' width='{bw * .72:.1f}' height='{max(yb - yt, .8):.1f}' fill='{col}'/>"
            if vmax and r.Vol == r.Vol:
                vh = VH * r.Vol / vmax
                if years: out_v += f"<rect x='{x_(i) - bw * .36:.1f}' y='{VT + VH - vh:.2f}' width='{bw * .72:.1f}' height='{vh:.2f}' fill='{col}' opacity='.55'/>"
                else: out += f"<rect x='{x_(i) - bw * .36:.1f}' y='{VT + VH - vh:.1f}' width='{bw * .72:.1f}' height='{vh:.1f}' fill='{col}' opacity='.55'/>"
        if years: out += '</g>'; out_v += '</g>'
        out += ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.{yd}f}" for i, v in enumerate(w.MA48) if v == v)
                + "' fill='none' stroke='#8e44ad' stroke-width='1.6'/>")
        out += ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.{yd}f}" for i, v in enumerate(w.MA12) if v == v)
                + "' fill='none' stroke='#f39c12' stroke-width='1.6'/>")
        _p5 = [(i, v) for i, v in enumerate(w.MA260) if v == v and lo_ <= v <= hi_]
        if len(_p5) > 1:
            out += ("<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.{yd}f}" for i, v in _p5)
                    + "' fill='none' stroke='#16a085' stroke-width='1.6' stroke-dasharray='6 3'/>")
        if years: out += '</g></g>'; vlz = len(out)                    # 大量低點的線之後補進同一層
        _m5 = float(w.MA260.iloc[-1]) if w.MA260.iloc[-1] == w.MA260.iloc[-1] else None
        if _m5 is not None and (years or freq != "M"):               # 月線小圖太擠,10 年線數字上面那行已有,不重複寫
            out += am(_m5, f"<text x='{x_(len(w) - 1):.1f}' y='{y_(_m5) + (25 if years else 13):.1f}' font-size='10' font-weight='700' fill='#16a085' text-anchor='end' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>"      # 寫在線的下方空白處,不被組合燈、廣度回升蓋到
                           f"{S3} {_m5:,.0f}</text>")
        ws = df.index.to_series().resample("W-FRI").first().reindex(w.index)
        info = []                                                       # 滑鼠移到每一根顯示的資訊
        for i, (d, r) in enumerate(w.iterrows()):
            pcw = float(wk.Close.shift(1).get(d, float("nan")))
            ch = (float(r.Close) / pcw - 1) if pcw == pcw else None
            _dl = f"{ws[d]:%Y/%m/%d}~{wk_last(df, d):%m/%d}" if freq == "W" else f"{d:%Y/%m}" if freq == "M" else f"{d:%Y/%m/%d}"
            info.append(f"{_dl}|{r.Open:,.0f}|{r.High:,.0f}|{r.Low:,.0f}|{r.Close:,.0f}|"
                        + (f"{ch:+.2%}" if ch is not None else "—") + "|" + (f"{r.Vol:,.0f}" if r.Vol == r.Vol else "—")
                        + "|" + (f"{r.MA48:,.0f}" if r.MA48 == r.MA48 else "—") + "|" + ("u" if (ch or 0) >= 0 else "d")
                        + "|" + (f"{r.cK:.1f} / D {r.cD:.1f}" if r.cK == r.cK else "本週未收完")
                        + "|" + (f"{r.MA12:,.0f}" if r.MA12 == r.MA12 else "—")
                        + "|" + (f"{r.MA260:,.0f}" if r.MA260 == r.MA260 else "—"))
        ky = lambda v: KT + KH * (100 - v) / 100
        out += (f"<rect x='{L_}' y='{ky(20):.1f}' width='{W_ - L_ - R_}' height='{ky(0) - ky(20):.1f}' fill='#2e9e5b' opacity='.08'/>"
                f"<rect x='{L_}' y='{ky(100):.1f}' width='{W_ - L_ - R_}' height='{ky(80) - ky(100):.1f}' fill='#d9534f' opacity='.08'/>"
                + "".join(f"<line x1='{L_}' x2='{W_ - R_}' y1='{ky(v):.1f}' y2='{ky(v):.1f}' stroke='var(--line)' stroke-width='.6' stroke-dasharray='2 2'/>"
                          f"<text class=yax x='{W_ - R_ + 3}' y='{ky(v) + 3:.1f}' font-size='9' fill='var(--mut)'>{v}</text>" for v in (20, 50, 80))
                + "".join("<polyline points='" + " ".join(f"{x_(i):.1f},{ky(v):.1f}" for i, v in enumerate(w[col]) if v == v)
                          + f"' fill='none' stroke='{colr}' stroke-width='1.4'/>" for col, colr in (("cD", "#e67e22"), ("cK", "#1a5fb4")))
                + f"<text x='{L_ + 2}' y='{KT - 3}' font-size='9.5' fill='var(--mut)'>收完{U}KD <tspan fill='#1a5fb4'>━K</tspan> <tspan fill='#e67e22'>━D</tspan></text>")
        # K 值在圖上這段期間的最高、最低點標出來;最新一根如果就是這段期間的新高/新低,加註「新高/新低」
        _kk = [(i, float(v)) for i, v in enumerate(w["cK"]) if v == v]
        if len(_kk) >= 5:
            _ih, _vh = max(_kk, key=lambda t: t[1]); _il, _vl = min(_kk, key=lambda t: t[1]); _ie = _kk[-1][0]
            _anc = lambda i: "start" if i < n * .08 else "end" if i > n * .92 else "middle"
            _klb = []
            for _i, _v, _up in ((_ih, _vh, True), (_il, _vl, False)):
                _new = _i == _ie
                _c = "#d9534f" if _up else "#2e9e5b"
                _lab = (f"K {'新高' if _up else '新低'} {_v:.1f}" if _new else f"K{'高' if _up else '低'} {_v:.1f}({w.index[_i].strftime('%y/%m' if freq == 'M' else '%m/%d')})")
                out += f"<circle cx='{x_(_i):.1f}' cy='{ky(_v):.1f}' r='{3 if _new else 2.4}' fill='{_c}' stroke='#fff' stroke-width='.8'><title>{_lab}</title></circle>"
                _klb.append((x_(_i), _c, _lab, _new))
            if years:                                              # 放大圖:字寫在那個點的正上方(KD 圖外面),太近就錯開
                _klb.sort(key=lambda t: t[0]); _xk = [max(L_ + 190, min(t[0], W_ - R_ - 50)) for t in _klb]
                if _xk[1] - _xk[0] < 105: _xk[1] = _xk[0] + 105
                if _xk[1] > W_ - R_ - 50: _xk = [W_ - R_ - 155, W_ - R_ - 50]
                out += "".join(f"<text x='{_x:.1f}' y='{KT - 3}' font-size='10' font-weight='700' fill='{t[1]}' text-anchor='middle'>{t[2]}</text>" for _x, t in zip(_xk, _klb))
            else:                                                  # 小圖:統一靠右
                out += f"<text x='{W_ - R_}' y='{KT - 3}' font-size='9.5' font-weight='700' text-anchor='end'>" + "<tspan fill='var(--mut)'>・</tspan>".join(f"<tspan fill='{t[1]}'>{t[2]}</tspan>" for t in _klb) + "</text>"
        out += "<!--HCL-->"                                        # 高檔確認的綠色虛線放這裡(在所有標籤下面)
        _lx = []                                                       # 已畫的標籤 x,太近就往上錯開
        _bx = []                                                       # 6/6 出場文字的範圍:小圖的橘三角碰到就往上讓
        _tops = []                                                     # K 棒上方的標籤 (中心 x, 半寬):最高價數字要避開
        for _ed in EX66:                                               # 6/6 出場:K 棒上方實心三角形 + 日期
            try:
                _ed = pd.Timestamp(_ed)
                if _ed < w.index[0] - pd.Timedelta(days=40) or _ed > w.index[-1]: continue
                _bi = int(w.index.searchsorted(_ed))                    # 週/月 K:出場日所在那一根
                if _bi >= n or (_bi == 0 and _ed < w.index[0] - pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0))): continue
                _big = W_ > 600; _tw = 7 if _big else 5.5; _th = 11 if _big else 8.5
                _ty0 = max(y_(float(w.High.iloc[_bi])) - 3, PT + _th + (13 if _big else 10))
                _tx = x_(_bi)
                _anc = "start" if _tx < L_ + 40 else "end" if _tx > W_ - R_ - 40 else "middle"
                _ln = "樂活備援" if _ed in VIAX else "6/6"; _lab = f"{_ln} 出場 {_ed:%y/%m}" if freq == "M" else f"{_ln} 出場 {_ed:%y/%m/%d}" if _big or freq == "W" else f"{_ln} 出場 {_ed:%m/%d}"
                _lw = len(_lab) * (6.6 if _big else 5.6)
                _ly = _ty0 - _th - 2
                _lxx = _tx
                _hw = int(w.index.get_indexer([w.High.idxmax()])[0]); _hy = y_(float(w.High.max())) - 2
                if abs(_tx - x_(_hw)) < _lw / 2 + 20 and abs(_ly - _hy) < 14:      # 和最高點數字重疊 → 標籤改放三角形左邊
                    _anc, _lxx, _ly = "end", _tx - _tw - 2, _ty0 - _th / 2 + 3
                while any(abs(_lxx - a) < _lw and abs(_ly - b) < 11 for a, b in _lx): _ly -= 11
                _bx0 = _lxx - (0 if _anc == "start" else _lw if _anc == "end" else _lw / 2)
                _ly = max(_ly, PT + 8); _bx.append((_bx0, _bx0 + _lw, _ly)); _lx.append((_lxx, _ly)); _tops.append((_lxx + (_lw / 2 if _anc == "start" else -_lw / 2 if _anc == "end" else 0), _lw / 2))
                out += am(float(w.High.iloc[_bi]), f"<path d='M{_tx - _tw:.1f},{_ty0 - _th:.1f} L{_tx + _tw:.1f},{_ty0 - _th:.1f} L{_tx:.1f},{_ty0:.1f}Z' fill='#ff00b4' stroke='#fff' stroke-width='.8'>"
                        f"<title>6/6 出場 {_ed:%Y/%m/%d}</title></path>"
                        f"<text x='{_lxx:.1f}' y='{_ly:.1f}' font-size='{11 if _big else 9.5}' font-weight='800' fill='#ff00b4' text-anchor='{_anc}'"
                        f" stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>{_lab}</text>")
            except Exception as e:
                print("6/6 標記失敗", e)
        _hco = _hcl = ""; _seen = set(); _big = W_ > 600; _ex_bars = set()
        _hw2 = int(w.index.get_indexer([w.High.idxmax()])[0]); _lx.append((x_(_hw2), y_(float(w.High.max())) - 2))   # 最高點數字也要避開
        for _ed in EX66:
            try: _ex_bars.add(int(w.index.searchsorted(pd.Timestamp(_ed))))
            except Exception: pass
        for _bd_d, _bk in sorted(BRMK, key=lambda z_: (z_[0] not in HICF, z_[0])):      # 高檔確認先放,同一根 K 棒才不會被一般背離佔掉。年線廣度:▲綠 = 回升(止跌燈)畫在 K 棒下方;▼橘 = 高檔背離畫在上方
            try:
                if _bd_d < w.index[0] - pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0)) or _bd_d > w.index[-1]: continue
                _bi = int(w.index.searchsorted(_bd_d))
                if _bi >= n or (_bi, _bk) in _seen: continue
                _seen.add((_bi, _bk)); _tx = x_(_bi); _s = 5.5 if _big else 4.2
                _lb = "廣度回升" if _bk == "up" else "廣度背離"; _pvo = _bk != "up" and bool(_big) and pvdiv.on(_bd_d); _pvs = "<tspan fill='#c0392b'>+量縮</tspan>" if _pvo else ""; _lb = "背離" if _pvo else _lb
                if _bk == "up" and pvdiv.uon(_bd_d): _pvs = "<tspan fill='#c0392b'>+量增</tspan>"
                _tt = (f"年線廣度回升 {_bd_d:%Y/%m/%d}:上市股票站上年線比例近 60 日曾 <11%,回升站上 15%(止跌燈之一)" + pvdiv.utxt(_bd_d) if _bk == "up"
                       else f"年線廣度背離 {_bd_d:%Y/%m/%d}:指數創 60 日新高,但上市櫃站上年線比例比 120 日高點低 ≥15pp(高檔警示,不計入 6/6)" + pvdiv.txt(_bd_d))
                if _bk == "up":
                    _y0 = min(y_(float(w.Low.iloc[_bi])) + 3, PT + PH - 2)
                    out += am(float(w.Low.iloc[_bi]), f"<path d='M{_tx - _s:.1f},{_y0 + _s * 1.6:.1f} L{_tx + _s:.1f},{_y0 + _s * 1.6:.1f} L{_tx:.1f},{_y0:.1f}Z' fill='#13a05a' stroke='#fff' stroke-width='.8'><title>{_tt}</title></path>"
                            f"<text x='{_tx if years else min(_tx, W_ - R_ - 18 - (11 if _pvs else 0)):.1f}' y='{_y0 + _s * 1.6 + (11 if _big else 9):.1f}' font-size='{10 if _big else 8.5}' font-weight='700' fill='#13a05a' text-anchor='middle'"
                            f" stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'><title>{_tt}</title>{_lb}{_pvs}</text>")
                else:
                    _y0 = max(y_(float(w.High.iloc[_bi])) - 3 - ((14 if _big else 11) if _bi in _ex_bars else 0) - ((12 if _big else 10) if abs(_bi - _hw2) <= 1 else 0), PT + _s * 1.6 + 2)
                    if not years and _bd_d not in HICF:
                        for a_, b_, t_ in _bx:
                            if a_ - _s < _tx < b_ + _s and t_ - 9 < _y0 and _y0 - _s * 1.6 < t_ + 2: _y0 = max(t_ - 9.5, PT + _s * 1.6 + 2)
                    _hc = _bd_d in HICF; _lw2 = ((6.6 if _bd_d in HICF else 4.6) if _pvo else 4) * (10 if _big else 8.5) + (14 if _hc else 4); _ly2 = _y0 - _s * 1.6 - 2
                    _ly9 = _ly2
                    while any(abs(_tx - a_) < _lw2 and abs(_ly2 - b_) < 13 for a_, b_ in _lx): _ly2 -= 12
                    _sm = not _hc and _ly9 - _ly2 > (13 if years else 1)         # 太擠、字會飄離 ▼:不寫字,只留 ▼
                    _ly2 = max(_ly2, PT + 8)
                    if not _sm: _lx.append((_tx, _ly2)); _tops.append((_tx, ((6.6 if _pvo else 4) * (11 if _big else 9) + 10) / 2 if _hc else (4.6 if _pvo else 4) * (10 if _big else 8.5) / 2))
                    if _hc:                                            # 高檔確認:亮綠底標籤 + 指向 K 棒的尖角
                        _lx.append((_tx, _ly2 - 5)); _fs = 11 if _big else 9; _pw = (6.6 if _pvo else 4) * _fs + 10; _tt = f"高檔確認 {_bd_d:%Y/%m/%d}:6/6 出場後第一次廣度背離(隔天買反1;出場後先跌破年線時,那天就已經買了)" + pvdiv.txt(_bd_d)
                        import cond3; _ht = cond3.hi_detail(_bd_d, HICF[_bd_d], df.Close.astype(float)).replace('"', '&quot;')
                        _xc = min(max(_tx, L_ + _pw / 2 + 1), W_ - R_ - _pw / 2 - 1); _tl = min(max(_tx, _xc - _pw / 2 + 7), _xc + _pw / 2 - 7)      # 靠邊時框往內移,尖角還是對著 K 棒
                        _gy = f" data-y='{y_(float(w.High.iloc[_bi])):.3f}'"
                        _hcl += (f"<g class=aym{_gy}>" if years else "<g>") + f"<path d='M{_tx:.1f},{_ly2 + 8:.1f}V{max(_y0 + 2, _ly2 + 9):.1f}' stroke='#3ccf7a' stroke-width='1.1' stroke-dasharray='3 3' opacity='.75'/></g>"
                        _hco += (f"<g class='aym kch' data-c='#00873a' data-x='{_tx:.1f}' data-t=\"{_ht}\"{_gy}>" if years else "<g>") + (f"<path d='M{_xc - _pw / 2:.1f},{_ly2 - _fs - 1:.1f} h{_pw:.1f} v{_fs + 5} H{_tl + 5:.1f} l-5,5 l-5,-5 H{_xc - _pw / 2:.1f}Z' fill='#00c853' stroke='#05421f' stroke-width='.8' stroke-linejoin='round'><title>{_tt}</title></path>"
                                f"<text x='{_xc:.1f}' y='{_ly2:.1f}' font-size='{_fs}' font-weight='800' fill='#04331a' text-anchor='middle'><title>{_tt}</title>高檔確認{'+量縮' if _pvo else ''}</text></g>")
                        continue
                    out += am(float(w.High.iloc[_bi]), f"<path d='M{_tx - _s:.1f},{_y0 - _s * 1.6:.1f} L{_tx + _s:.1f},{_y0 - _s * 1.6:.1f} L{_tx:.1f},{_y0:.1f}Z' fill='#f08c00' stroke='#fff' stroke-width='.8'><title>{_tt}</title></path>"
                            + ("" if _sm else f"<text x='{_tx:.1f}' y='{_ly2:.1f}' font-size='{10 if _big else 8.5}' font-weight='700' fill='#f08c00' text-anchor='middle'"
                            f" stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'><title>{_tt}</title>{_lb}{_pvs}</text>"))
            except Exception as e:
                print("年線廣度標記失敗", e)
        if freq == "M":                                             # ▽ 月線價高量縮(紫色,畫在成交量柱上方,才不會和 K 棒上的標籤擠在一起;只是提醒)
            try:
                import mvdiv
                for _x in mvdiv.MK:
                    if _x[0] < w.index[0] - pd.Timedelta(days=31) or _x[0] > w.index[-1] + pd.Timedelta(days=31): continue
                    _bi = next(i_ for i_ in range(n) if (w.index[i_].year, w.index[i_].month) == (_x[0].year, _x[0].month)); _tx = x_(_bi); _fz = 10 if _big else 8.5; _s = 5 if _big else 3.8
                    if not vmax or w.Vol.iloc[_bi] != w.Vol.iloc[_bi]: continue
                    _y0 = VT + VH - VH * float(w.Vol.iloc[_bi]) / vmax - 2; _tb = _y0 - _s * 1.5; _xt = min(max(_tx, L_ + 2.1 * _fz), W_ - R_ - 2.1 * _fz)
                    _vt = (f"<path d='M{_tx - _s:.1f},{_tb:.1f} h{2 * _s} l{-_s},{_s * 1.5:.1f}Z' fill='var(--card,#fff)' stroke='{mvdiv.COL}' stroke-width='1.6'><title>{mvdiv.tip(_x)}</title></path>"
                           f"<text x='{_xt:.1f}' y='{_tb - 3:.1f}' font-size='{_fz}' font-weight='700' fill='{mvdiv.COL}' text-anchor='middle' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'><title>{mvdiv.tip(_x)}</title>{mvdiv.NAME}</text>")
                    _yl = y_(float(w.Low.iloc[max(0, _bi - 1):_bi + 2].min())); _rr = 8.5 if _big else 3.6; _pp = 2 * _rr + 6; _yt = _tb - 5 - _fz       # 往上拉一條紫色虛線到那根月 K 棒(墊在所有標籤下面)
                    _hcl += (f"<line{f" class=ayl data-y='{_yl:.3f}' data-b='{_y0 + 2:.3f}' data-o='{_yt - _y0 - 2:.2f}' data-p='{_pp}'" if years else ''} x1='{_tx:.1f}' x2='{_tx:.1f}' y1='{_yl + _pp:.1f}' y2='{max(_yt, _yl + _pp):.1f}' stroke='#a45cc4' stroke-width='1.2' stroke-dasharray='3 3' opacity='.8'/>")
                    _vc = (f"<circle cx='{_tx:.1f}' cy='{_yl + _rr + 4:.1f}' r='{_rr}' fill='{mvdiv.COL}' stroke='var(--card,#fff)' stroke-width='1.3'><title>{mvdiv.tip(_x)}</title></circle>"      # K 棒下方的「量」:提醒要看下面的成交量
                           f"<text x='{_tx:.1f}' y='{_yl + _rr + 4 + 4.4:.1f}' font-size='13' font-weight='500' fill='#fff' text-anchor='middle' pointer-events='none'>量</text>") if _big else f"<path d='M{_tx - 5:.1f},{_yl + 3:.1f} h10 l-5,8Z' fill='{mvdiv.COL}' stroke='var(--card,#fff)' stroke-width='1'><title>{mvdiv.tip(_x)}</title></path>"
                    _hco += f"<g class='aym kch' data-c='{mvdiv.COL}' data-x='{_tx:.1f}' data-t=\"{mvdiv.detail(_x).replace(chr(34), '&quot;')}\" data-y='{_yl:.3f}'>{_vc}</g>" if years else _vc
                    if years: _hco += f"<g class='ayq kch' data-c='{mvdiv.COL}' data-x='{_tx:.1f}' data-t=\"{mvdiv.detail(_x).replace(chr(34), '&quot;')}\" data-y='{_y0 + 2:.3f}'>{_vt}</g>"
                    else: out += _vt
            except Exception as e:
                print("月線價高量縮標記失敗", e)
        _vlp = []                                                  # 🌊 量縮後放量(青色菱形,畫在 K 棒下方;和「廣度回升」太近就往下排)
        try:
            import volamp
            _ub2 = [int(w.index.searchsorted(d_)) for d_, k_ in BRMK if k_ == "up" and w.index[0] <= d_ <= w.index[-1]]; _lo2 = w.Low.to_numpy(dtype=float); _s = 5.5 if _big else 4.2; _fz = 10 if _big else 8.5
            _gp = []                                               # 靠太近的同一種註記排成一排,字只寫一次
            for _d, _k in volamp.MK:
                if _d < w.index[0] - pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0)) or _d > w.index[-1] + pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0)): continue
                _bi = min(n - 1, int(w.index.searchsorted(_d)))
                if _gp and _gp[-1][0] == _k and x_(_bi) - x_(_gp[-1][1][-1][0]) < 5.2 * _fz: _gp[-1][1].append((_bi, _d))
                else: _gp.append((_k, [(_bi, _d)]))
            for _k, _g in _gp:
                _xa, _xb = x_(_g[0][0]), x_(_g[-1][0]); _tx = (_xa + _xb) / 2; _hg = max(2.1 * _fz, (_xb - _xa) / 2 + _s); _lv = min(float(_lo2[q_]) for q_, _ in _g); _of = 3.0; _on = _k == "on"
                for _ub in _ub2:
                    if abs(x_(_ub) - _tx) < _hg + 3.2 * _fz: _lv = min(_lv, float(_lo2[_ub])); _of = max(_of, 27.0 if _big else 22.0)
                for _q in _vlp:
                    if abs(_q[0] - _tx) < _q[1] + _hg: _lv = min(_lv, _q[2]); _of = max(_of, _q[3] + (25 if _big else 21))
                _vlp.append((_tx, _hg, _lv, _of, 36)); _y0 = min(y_(_lv), PT + PH - 2) + _of; _tt = "\n".join(volamp.tip(q_, _k) for _, q_ in _g)
                _vt = "".join(f"<path d='M{x_(q_):.1f},{_y0:.1f} l{_s},{_s} l{-_s},{_s} l{-_s},{-_s}Z' fill='{volamp.COL if _on else 'var(--card,#fff)'}' stroke='{'#fff' if _on else volamp.COL}' stroke-width='{.8 if _on else 1.8}'><title>{volamp.tip(d_, _k)}</title></path>" for q_, d_ in _g) \
                      + f"<text x='{min(_tx, W_ - R_ - 2 * _fz):.1f}' y='{_y0 + _s * 2 + _fz - 1:.1f}' font-size='{_fz}' font-weight='700' fill='{volamp.COL}' text-anchor='middle' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'><title>{_tt}</title>{volamp.label(_k)}{f'×{len(_g)}' if len(_g) > 1 else ''}</text>"
                if years: _hco += f"<g class='aym kch' data-c='{volamp.COL}' data-x='{_tx:.1f}' data-t=\"{volamp.detail(_k, [d_ for _, d_ in _g]).replace(chr(34), '&quot;')}\" data-y='{y_(_lv):.3f}'>{_vt}</g>"      # 放大圖:點標籤列出日期和之後漲跌
                else: out += _vt
        except Exception as e:
            print("量縮放量標記失敗", e)
        out += f"<line class=wkx x1='0' x2='0' y1='{PT}' y2='{KT + KH}' stroke='var(--mut)' stroke-width='.8' stroke-dasharray='3 2' style='display:none'/>"
        out += "".join(f"<rect class=wkh data-i='{i}' x='{x_(i) - bw / 2:.1f}' y='0' width='{bw:.1f}' height='{H_}' fill='transparent'/>" for i in range(n))
        out = out.replace("<!--HCL-->", _hcl, 1)
        out += _hco                                                # 高檔確認標籤:放在感應區上面才點得到
        if True:                                                   # 落底組合第 1~7 名 + 星星,實心圓圈貼在那根 K 棒下方,不蓋 K 棒(放大圖跟著價格移動、可用「組合燈」按鈕隱藏;小圖畫小一點,K 棒和成交量之間留 GP 空位給它)
            try:
                import cond3
                _cb = {}
                for _d, _r in cond3.events().items():
                    if _d < w.index[0] - pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0)) or _d > w.index[-1] + pd.Timedelta(days=(7 if freq == "W" else 31 if freq == "M" else 0)): continue
                    _cb.setdefault(min(n - 1, int(w.index.searchsorted(_d))), []).append((_d, _r))
                if years: out += f"<line class=kcl x1='0' x2='0' y1='{PT}' y2='{KT + KH}' stroke-width='1.3' stroke-dasharray='5 3' style='display:none;pointer-events:none'/>"
                out += "<g class=kcmb>"; _sb = []; _lw = w.Low.to_numpy(dtype=float)
                _ups = [int(w.index.searchsorted(d_)) for d_, k_ in BRMK if k_ == "up" and w.index[0] <= d_ <= w.index[-1]]      # 「廣度回升」文字:靠太近就排在文字下面
                _pl = list(_vlp)                                   # 已放好的 (x, 半寬, 價格, 位移, 高):圓圈一律正對自己的 K 棒,太近就往下疊
                for _bi in sorted(_cb):                       # 同時成立 4 種以上 = ★、11 種全部 = ★★
                    _v = _cb[_bi]; _dx = x_(_bi); _r = min(q_[1][1][0] for q_ in _v); _nk = max(len(q_[1][1]) for q_ in _v); _st = 2 if _nk == 11 else 1 if _nk >= 4 else 0; _cc = "#d62828" if _r <= 4 else "#e07b00"
                    _k = int(np.ceil(9.5 / bw)); _lv = float(np.nanmin(_lw[max(0, _bi - _k):_bi + _k + 1])); _ofs = 13
                    for _ub in _ups:
                        if abs(x_(_ub) - _dx) < 32: _lv = min(_lv, float(_lw[_ub])); _ofs = 36
                    _hw = 13 if _st == 2 else 9.5
                    for _p in _pl:
                        if abs(_p[0] - _dx) < _p[1] + _hw: _lv = min(_lv, _p[2]); _ofs = max(_ofs, _p[3] + _p[4])
                    _pl.append((_dx, _hw, _lv, _ofs, 35 if _st else 20)); _cy = y_(_lv) + _ofs
                    if not years:                                  # 小圖:圓圈 + 星星縮小;碰到別的圓圈就往下、放不下就往左讓
                        _cy = min(_cy, VT - 24); _sx = min(_dx, W_ - R_ - 10)
                        while any(abs(_sx - a_) < 19 and abs(_cy - b_) < 25 for a_, b_ in _sb): _cy, _sx = (_cy + 4, _sx) if _cy + 4 <= VT - 24 else (_cy, _sx - 4)
                        _sb.append((_sx, _cy)); _ct = "、".join(f"{q_[0]:%Y/%m/%d} 第 {q_[1][1][0]} 名" for q_ in _v)
                        out += (f"<g><title>落底組合成立:{_ct}</title><circle cx='{_sx:.1f}' cy='{_cy:.1f}' r='7' fill='{_cc}' stroke='var(--card,#fff)' stroke-width='1'/><text x='{_sx:.1f}' y='{_cy + 3.5:.1f}' font-size='10' font-weight='800' fill='#fff' text-anchor='middle'>{_r}</text>"
                                + "".join(f"<text x='{_sx + e_:.1f}' y='{_cy + 16.5:.1f}' font-size='{10.5 if _st == 2 else 12}' fill='#f2ab00' stroke='#8a5a00' stroke-width='.45' text-anchor='middle'>★</text>" for e_ in ((-4.6, 4.6) if _st == 2 else (0,) if _st else ())) + "</g>")
                        continue
                    _dt = "".join(cond3.detail(q_[0], *q_[1], df.Close.astype(float)) for q_ in _v).replace('"', '&quot;'); _ct = "、".join(f"{q_[0]:%Y/%m/%d} 第 {q_[1][1][0]} 名" for q_ in _v)
                    out += (f"<g class='aym kcg' data-i={_bi} data-c='{_cc}' data-x='{_dx:.1f}' data-t=\"{_dt}\" data-y='{y_(_lv):.3f}' data-mx='{VT - (23 if _st else 9) - _ofs:.1f}'><title>落底組合成立:{_ct}</title>"
                            f"<circle cx='{_dx:.1f}' cy='{_cy:.1f}' r='8.8' fill='{_cc}' stroke='var(--card,#fff)' stroke-width='1.2'/><text x='{_dx:.1f}' y='{_cy + 4.3:.1f}' font-size='12' font-weight='800' fill='#fff' text-anchor='middle'>{_r}</text>"
                            + "".join(f"<text x='{_dx + e_:.1f}' y='{_cy + 20.5:.1f}' font-size='{13 if _st == 2 else 15}' fill='#f2ab00' stroke='#8a5a00' stroke-width='.5' text-anchor='middle'>★</text>" for e_ in ((-5.8, 5.8) if _st == 2 else (0,) if _st else ()))
                            + f"<rect x='{_dx - 9.5:.1f}' y='{_cy - 13:.1f}' width='19' height='{38 if _st else 28}' fill='transparent'/></g>")
                out += "</g>"
            except Exception as e:
                print("K 線組合燈標記失敗", e)
        hi_w = w.index.get_indexer([w.High.idxmax()])[0]
        _hx, _ha, _hh, _hp = x_(hi_w), "middle", 18 if W_ > 600 else 15, ""         # 最高價數字:被旁邊的標籤蓋到就移到標籤右邊(右邊放不下就左邊)
        _nr = [t_ for t_ in _tops if abs(t_[0] - _hx) < t_[1] + _hh]
        if _nr:
            _rt, _lt = max([_hx + 5] + [a_ + b_ + 4 for a_, b_ in _nr]), min([_hx - 5] + [a_ - b_ - 4 for a_, b_ in _nr])
            if _rt + 2 * _hh < W_ - R_: _hx, _ha = _rt, "start"
            else:
                for _ in range(6):                                 # 左邊:連其他標籤也避開
                    _q = [a_ - b_ - 4 for a_, b_ in _tops if a_ - b_ < _lt and a_ + b_ > _lt - 62]
                    if not _q: break
                    _lt = min(_q)
                _hx, _ha, _hp = _lt, "end", "最高 "
        if years or _ha != "end" or x_(hi_w) - _hx < 120: out += am(float(w.High.max()), f"<text x='{_hx:.1f}' y='{y_(w.High.max()) + (4 if _nr else -2):.1f}' font-size='{11 if W_ > 600 else 9.5}' font-weight='700' fill='#d9534f' text-anchor='{_ha}' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>{_hp}{w.High.max():,.0f}</text>")
        if vmax:
            _v6 = w.Vol[w.index >= w.index[-1] - pd.DateOffset(months=6)].dropna()   # 最大量只看近半年
            if _v6.empty: _v6 = w.Vol.dropna()
            vmx6 = float(_v6.max())
            mi = w.index.get_indexer([_v6.idxmax()])[0]; ty = VT + VH - VH * vmx6 / vmax - 3
            _vt = (f"<polygon points='{x_(mi) - 4:.1f},{ty - 7:.1f} {x_(mi) + 4:.1f},{ty - 7:.1f} {x_(mi):.1f},{ty:.1f}' fill='#e60000'/>"
                    f"<text x='{x_(mi):.1f}' y='{ty - 9:.1f}' font-size='9' fill='#e60000' text-anchor='middle' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>{vmx6:,.0f}億</text>")
            out += f"<g class=ayq data-y='{ty + 3:.2f}'>{_vt}</g>" if years else _vt
            vlow = float(w.Low.iloc[mi]); vday = w.index[mi]             # 大量 K 棒低點:跌破要注意轉折
            _av = (w.Vol / w.Nd).loc[_v6.index].dropna()                  # 每根的日均量 → 最大量那根是期間中位數的幾倍(≥1.5 倍才算爆量)
            vratio = float(_av.loc[_v6.idxmax()] / _av.median()) if len(_av) > 3 and _av.median() > 0 else float("nan")
            _l1 = (f"<line x1='{x_(mi):.1f}' x2='{W_ - R_}' y1='{y_(vlow):.{yd}f}' y2='{y_(vlow):.{yd}f}' stroke='#e60000' stroke-width='1.2' stroke-dasharray='5 3'/>"
                   f"<line x1='{L_}' x2='{x_(mi):.1f}' y1='{y_(vlow):.{yd}f}' y2='{y_(vlow):.{yd}f}' stroke='#e60000' stroke-width='.8' stroke-dasharray='2 4' opacity='.6'/>")
            _l2 = (f"<text x='{x_(mi) - 8:.1f}' y='{y_(vlow) + 11:.1f}' font-size='9.5' font-weight='700' fill='#e60000' text-anchor='end' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>大量低點 {vlow:,.0f}</text>"
                   if x_(mi) > 90 else
                   f"<text x='{x_(mi) + 8:.1f}' y='{y_(vlow) + 11:.1f}' font-size='9.5' font-weight='700' fill='#e60000' stroke='var(--card,#fff)' stroke-width='3' paint-order='stroke' stroke-linejoin='round'>大量低點 {vlow:,.0f}</text>")
            if years: out = out[:vlz - 8] + _l1 + out[vlz - 8:]
            else: out += _l1
            out += am(vlow, _l2)
            out += (f"<line x1='{L_}' x2='{W_ - R_}' y1='{VT + VH}' y2='{VT + VH}' stroke='var(--line)'/>"
                    f"<text class=yax x='{W_ - R_ + 3}' y='{VT + VH}' font-size='9.5' fill='var(--mut)'>成交量</text>")
        if years:                                                       # 放大圖:每年 1 月畫淡色直線 + 年份(上方和下方都標,捲動時隨時看得到)
            _yrs = list(w.index.year); _yrs[-1] = int(df.index[-1].year)      # 最後一根用真正的資料日期(週線標的是週五,可能已跨年)
            for _i in range(1, n):
                if _yrs[_i] != _yrs[_i - 1]:
                    _x = x_(_i); _rt = _x + 34 > W_ - R_; _xt = _x - 3 if _rt else _x + 3; _an = " text-anchor='end'" if _rt else ""      # 靠右邊界時年份改寫在線的左邊,不超出圖框
                    out += (f"<line x1='{_x:.1f}' x2='{_x:.1f}' y1='{PT}' y2='{KT + KH}' stroke='#8aa' stroke-width='.7' stroke-dasharray='3 3' opacity='.55'/>"
                            f"<text x='{_xt:.1f}' y='{PT + 11}'{_an} font-size='12' font-weight='700' fill='#5a7'>{_yrs[_i]}</text>"
                            f"<text x='{_xt:.1f}' y='{H_ - 2}'{_an} font-size='11' font-weight='700' fill='var(--mut)'>{_yrs[_i]}</text>")
        out += (f"<text x='{L_}' y='{H_ - 2}' font-size='9.5' fill='var(--mut)'>{w.index[0]:%y/%m}</text>"
                f"<text x='{x_(n // 2):.1f}' y='{H_ - 2}' font-size='9.5' fill='var(--mut)' text-anchor='middle'>{w.index[n // 2]:%y/%m}</text>"
                f"<text x='{W_ - R_}' y='{H_ - 2}' font-size='9.5' fill='var(--mut)' text-anchor='end'>{'' if years and _yrs[-1] != _yrs[max(0, n - 1 - int(70 / bw))] else f'{(df if years else w).index[-1]:%m/%d}'}</text>")
        ayd = ""
        if years:
            if out_v: out = out.replace("<clipPath", f"<g class=ayv>{out_v}</g><clipPath", 1)
            _hx = w[["High", "MA48", "MA12", "MA260"]].max(axis=1); _lx2 = w[["Low", "MA48", "MA12", "MA260"]].min(axis=1)
            ayd = " data-ay='" + json.dumps(dict(x=L_, w=round(bw, 4), t=PT, b=round(PT + PH, 2), lo=round(lo_, 2), hi=round(hi_, 2), r=W_ - R_, vb=round(VT + VH, 2), vh=VH,
                                                 vm=round(vmax, 1), H=[round(float(v)) for v in _hx], L=[round(float(v)) for v in _lx2],
                                                 V=[0 if v != v else round(float(v)) for v in w.Vol]), separators=(",", ":")) + "'"
        last = w.iloc[-1]; ma48 = float(last.MA48); ma12 = float(last.MA12); ma260 = float(last.MA260)
        t = df.iloc[-1]; pc = float(df.Close.iloc[-2]); chg = float(t.Close) / pc - 1; cc = "#d9534f" if chg >= 0 else "#2e9e5b"
        wd = "一二三四五六日"[df.index[-1].weekday()]
        wchg = float(last.Close) / float(wk.Close.iloc[-2]) - 1 if len(wk) > 1 else 0
        today = (f"<div class=wkt><b>{df.index[-1]:%Y/%m/%d}({wd})</b> 開 {t.Open:,.0f}・高 {t.High:,.0f}・低 {t.Low:,.0f}・收 <b style='color:{cc}'>{t.Close:,.2f}</b> "
                 f"<b style='color:{cc}'>{float(t.Close) - pc:+,.2f}({chg:+.2%})</b>"
                 f"<span>本{U} {wchg:+.2%}</span></div>")
        vtxt = f"・本{U}成交 {last.Vol:,.0f} 億" if last.Vol == last.Vol and vmax else ""
        lk = wk.dropna(subset=["cK"]).iloc[-1]; kc_ = "#d9534f" if lk.cK > lk.cD else "#2e9e5b"
        _kdn = f"{wk_last(df, lk.name):%m/%d} 週" if freq == "W" else f"{lk.name:%Y/%m}" if freq == "M" else f"{lk.name:%m/%d}"
        vtxt += (f"<br>收完{U}KD(至 {_kdn}) <b style='color:#1a5fb4'>K {lk.cK:.1f}</b> / <b style='color:#e67e22'>D {lk.cD:.1f}</b> "
                 f"<b style='color:{kc_}'>{'金叉' if lk.cK > lk.cD else '死叉'}</b>")
        vwarn = ""
        if vmax:
            cl_ = float(t.Close); brk = cl_ < vlow
            hot = vratio == vratio and vratio >= 1.5                     # 爆量:大量那根日均量 ≥ 期間中位數 1.5 倍
            _vd = (f'{wk_last(df, vday):%m/%d}' if freq == 'W' else f'{vday:%Y/%m}' if freq == 'M' else f'{vday:%m/%d}')
            _rt = f"日均量是近半年中位數的 <b>{vratio:.1f} 倍</b>" if vratio == vratio else "倍數無資料"
            if brk and hot:
                cls, ttl = " on", "⚠ 跌破爆量低點,容易急殺!"
                msg = f"<b>已跌破 {cl_ / vlow - 1:+.1%}</b>,大量區變成上方壓力,先別急著加碼、留意趨勢轉空"
            elif brk:
                cls, ttl = " mid", "⚠ 跌破大量低點(未爆量)"
                msg = f"已跌破 {cl_ / vlow - 1:+.1%},但這根量不到 1.5 倍,歷史上之後急殺的機率和平常差不多,留意即可"
            else:
                cls, ttl = "", "⚠ 跌破大量低點就要注意轉折!"
                msg = f"還在上方 {cl_ / vlow - 1:+.1%},收盤跌破 {vlow:,.0f} " + ("就要警覺(已達爆量標準)" if hot else "時,因未達 1.5 倍爆量,只算黃燈")
            vwarn = (f"<div class='vwarn{cls}'><b>{ttl}</b>"
                     f"<br>最大量{U} {_vd}(近半年 {vmx6:,.0f} 億)低點 <b>{vlow:,.0f}</b>,{_rt}・目前收盤 {cl_:,.0f} → {msg}"
                     "<br><small>回測 2003~2026 週線:近半年最大量 ≥1.5 倍時被跌破,60 日內再跌 ≥15% 的機率 22%(平常 10%)、再跌 ≥10% 33%(平常 20%);"
                     "未達 1.5 倍時跌破和平常差不多。紅=爆量跌破、黃=未爆量跌破。</small></div>")
        if freq == "M" and not years:                               # ▽ 月線價高量縮:月 K 圖下面一行現況
            try: import mvdiv; vwarn = mvdiv.line() + vwarn
            except Exception as e: print("月線價高量縮說明失敗", e)
        cnote = ""
        if warn and not years and "落底組合成立" in out:              # 小圖下面一行:圓圈和星星是什麼
            cnote = ("<div style='font-size:11.5px;color:var(--mut);line-height:1.55;margin:3px 0'>K 棒下方圓圈 = 落底組合成立那天的名次(<b style='color:#d62828'>紅 1~4 名</b>、<b style='color:#e07b00'>橘 5~7 名</b>)・"
                     "<b style='color:#b07800'>★</b> 同時 4 種以上、<b style='color:#b07800'>★★</b> 11 種全部成立。細項按右上「🔍 放大」再點圓圈</div>")
        js = ("<script>(function(){var b=document.currentScript.parentNode,sv=b.querySelector('svg'),bx=b.querySelector('.wkinfo'),ln=sv.querySelector('.wkx');"
              "var D=" + json.dumps(info, ensure_ascii=False) + ";"
              "function show(i,x){var a=D[i].split('|'),c=a[8]=='u'?'#d9534f':'#2e9e5b';"
              "bx.innerHTML='<b>'+a[0]+'</b> 收 <b style=\"color:'+c+'\">'+a[4]+'</b> <i style=\"font-style:normal;color:'+c+'\">'+a[5]+'</i>'"
              "+'<br>開 '+a[1]+' 高 '+a[2]+' 低 '+a[3]+'<br>量 '+a[6]+' 億・'+(a[9].indexOf('/')>0?'K '+a[9]:a[9]);"
              "bx.style.display='block';var r=sv.getBoundingClientRect(),br=b.getBoundingClientRect(),px=r.left-br.left+x*r.width/" + str(W_) + ";"
              "bx.style.left=(px>br.width/2?px-bx.offsetWidth-10:px+10)+'px';ln.setAttribute('x1',x);ln.setAttribute('x2',x);ln.style.display=''}"
              "sv.querySelectorAll('.wkh').forEach(function(h){var x=+h.getAttribute('x')+(+h.getAttribute('width'))/2;"
              "h.addEventListener('mouseenter',function(){show(+h.dataset.i,x)});h.addEventListener('click',function(e){e.stopPropagation();show(+h.dataset.i,x)})});"
              "sv.addEventListener('mouseleave',function(){bx.style.display='none';ln.style.display='none'});})();</script>")
        js = (js.replace('">MA12 \'', '">' + N3[0] + ' \'').replace('">MA48 \'', '">' + N3[1] + ' \'')
                .replace('">5年 \'', '">' + S3 + ' \'').replace("週漲跌", U + "漲跌").replace("收完週K", "收完" + U + "K"))
        # 年線廣度警示(回升 = 止跌燈之一;背離 = 高檔警示):近 40 個交易日內發生過就在標題旁顯示徽章,圖下方加說明框
        bbadge = bwarn = ""
        try:
            _ix = df.index; _now = _ix[-1]; _ev = {}
            for _bd_d, _bk in BRMK:
                _n = int(_ix.searchsorted(_now)) - int(_ix.searchsorted(_bd_d))
                if 0 <= _n <= 40: _ev[_bk] = (_bd_d, _n)                 # 每種只留最近一次
            try:
                _bm = pd.read_csv("data/breadth_mk.csv", parse_dates=["Date"]).set_index("Date")
                _bq = float((_bm["tw200a"] / _bm["tw200t"] * 100).dropna().iloc[-1])
                _btx = f"目前上市站上年線比例 <b>{_bq:.1f}%</b>。"
            except Exception:
                _btx = ""
            for _bk, (_bd_d, _n) in sorted(_ev.items(), key=lambda kv: kv[1][1]):
                _ago = "今天" if _n == 0 else f"{_n} 個交易日前"
                if _bk == "up":
                    bbadge += (f"<span class='bbdg up{' new' if _n <= 5 else ' old' if _n > 20 else ''}' title='上市站上年線比例近 60 日曾 <11%,{_bd_d:%Y/%m/%d} 收盤回升站上 15%'>▲ 廣度回升 {_bd_d:%m/%d}{"+量增" if pvdiv.uon(_bd_d) else ""}{"・已過 20 日" if _n > 20 else ""}</span>")
                    bwarn += (f"<div class='vwarn bw-up'><b>▲ 年線廣度回升(止跌訊號){'・剛成立' if _n <= 5 else ''}</b>"
                              f"<br>{_bd_d:%Y/%m/%d}({_ago})上市股票站上年線的比例,從近 60 日曾跌破 11% 回升站上 15%:多數股票開始止跌,是歷史上不錯的分批加碼點。{_btx}<b>{pvdiv.utxt(_bd_d, '')}</b>"
                              "<br><small>回測 2004~2026 共 8 次:3 個月後 88% 上漲、平均 +9.8%;6 個月 75% / +14.8%;12 個月 88% / +30.2%;之後 6 個月內平均再跌 −4.4%。"
                              f"失敗例:2007/12 亮後遇金融海嘯。成立後 20 個交易日內計入止跌燈{"(現在已過,燈已熄)" if _n > 20 else ""}。<br>{pvdiv.UNOTE}</small></div>")
                else:
                    bbadge += (f"<span class='bbdg dv{' new' if _n <= 5 else ' old' if _n > 20 else ''}' title='指數創 60 日新高,但上市櫃站上年線比例比 120 日高點低 ≥15 個百分點'>▼ 廣度背離 {_bd_d:%m/%d}{"+量縮" if pvdiv.on(_bd_d) else ""}</span>")
                    bwarn += (f"<div class='vwarn bw-dv'><b>▼ 年線廣度背離(高檔警示){'・剛成立' if _n <= 5 else ''}</b>"
                              f"<br>{_bd_d:%Y/%m/%d}({_ago})指數創 60 日新高,但站上年線的股票比例比 120 日高點低 15 個百分點以上:漲勢只靠少數權值股撐,多數股票已轉弱,留意高檔反轉。{_btx}<b>{pvdiv.txt(_bd_d, '')}</b>"
                              "<br><small>回測 2006~2026:亮燈後 60 日指數平均 −0.6%、跌 ≥10% 的機率 23%(平常 +2.8%、14%);假警報約一半,只當警示、不計入 6/6 出場。</small></div>")
        except Exception as e:
            print("廣度警示失敗", e)
        KSEL = ("<select class=ksel title='切換日線/週線/月線'>" + "".join(f"<option value={k}{' selected' if k == freq else ''}>{v}線</option>" for k, v in (("D", "日"), ("W", "週"), ("M", "月"))) + "</select>")
        _span = (w.index[-1] - w.index[0]).days / 365.25                  # 這張圖涵蓋幾年(放大圖的 1/3/5/10 年按鈕用)
        return (f"<div class='ddc wkb kf{freq}{' on' if freq == 'W' else ''}' data-f='{freq}' data-span='{_span:.2f}'>"
                f"<b title='台股{U}K(紅漲綠跌),橘線={N3[0]}、紫線={N3[1]}、綠虛線={N3[2]};下方=每{U}成交金額(證交所,億元),紅色三角形=近半年最大量那一根;粉紅▼=6/6 出場、橘▼廣度背離=指數創 60 日新高但站上年線股票比例比 120 日高點低 ≥15pp(高檔警示)、綠▲廣度回升=上市站上年線比例曾 <11% 後回升站上 15%(止跌燈之一);滑鼠移到 K 棒(手機點一下)可看每一根的開高低收'>📊 台股</b>{KSEL}{bbadge if warn else ''}{today}<span>{U}收 {last.Close:,.0f}・<b style='color:#e67e22'>{N3[0]} {ma12:,.0f}</b>({last.Close / ma12 - 1:+.1%})・<b style='color:#8e44ad'>{N3[1]} {ma48:,.0f}</b>({last.Close / ma48 - 1:+.1%})・<b style='color:#16a085'>{N3[2]} {ma260:,.0f}</b>({last.Close / ma260 - 1:+.1%}){vtxt}</span>"
                f"<div class=wks><div class=wkw><svg{ayd} viewBox='0 0 {W_} {H_}' width='100%' style='display:block'>{out}</svg><div class=wkinfo></div>{js}</div></div>{(cnote + bwarn + vwarn) if warn else ''}</div>")
    except Exception as e:
        print("週線圖失敗", e); return ""


def dd_chart(df):
    """台股一年最高收盤日起到今天的收盤走勢,加上 −15%~−50% 價位線(跌破的線變深色)"""
    try:
        c = df.Close; hi_i = c.iloc[-250:].idxmax(); hi = float(c[hi_i]); s_ = c.loc[hi_i:]; lo = float(df.Low.loc[hi_i:].min())
        W_, H_, L_, R_, T_, B_ = 330, 300, 6, 92, 8, 16
        n = len(s_); x_ = lambda i: L_ + (W_ - L_ - R_) * i / max(n - 1, 1)
        top, bot = hi * 1.02, hi * 0.48
        y_ = lambda v: T_ + (H_ - T_ - B_) * (top - v) / (top - bot)
        lines = ""
        for k in range(15, 55, 5):
            v = hi * (1 - k / 100); hit = lo <= v; main = k <= 30
            col = ("#c0392b" if hit else "#e8908c") if main else ("#666" if hit else "#aaa")
            lines += (f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='{col}' stroke-width='{1.3 if main else 1}' stroke-dasharray='{'' if hit else '4 3'}'/>"
                      f"<text x='{W_ - R_ + 4}' y='{y_(v) + 3.5:.1f}' font-size='10.5' fill='{col}' font-weight='{700 if hit else 400}'>−{k}% {v:,.0f}</text>")
        lines += (f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(hi):.1f}' y2='{y_(hi):.1f}' stroke='#888' stroke-width='.8'/>"
                  f"<text x='{W_ - R_ + 4}' y='{y_(hi) + 3.5:.1f}' font-size='10.5' fill='var(--mut)'>高 {hi:,.0f}</text>")
        pts = " ".join(f"{x_(i):.1f},{y_(v):.1f}" for i, v in enumerate(s_))
        ma = c.rolling(220).mean().loc[hi_i:]
        pl = lambda ser, col, w, dash="": (f"<polyline points='" + " ".join(f"{x_(i):.1f},{y_(v):.1f}" for i, v in enumerate(ser) if v == v)
                                          + f"' fill='none' stroke='{col}' stroke-width='{w}' stroke-dasharray='{dash}'/>")
        mal = pl(ma * 1.02, "#d9534f", 1.1, "5 3") + pl(ma, "#8e44ad", 1.6) + pl(ma * 0.985, "#2e9e5b", 1.1, "5 3")
        m_now = float(ma.iloc[-1])
        cv = float(s_.iloc[-1]); cx, cy_ = x_(n - 1), y_(cv)
        li = int(df.Low.loc[hi_i:].values.argmin())
        _lab = [f"{d:%Y/%m/%d}\n收盤 {v:,.0f}(距高點 {v / hi - 1:+.1%})\n年線 " + (f"{ma[d]:,.0f}" if ma[d] == ma[d] else "—") for d, v in s_.items()]
        return (f"<div class=ddc data-note='台股從近一年最高收盤日({hi_i:%Y-%m-%d})到今天的收盤走勢;紅線 −15~−30% 是跌幅轉換的四檔,灰線 −35~−50%;實線=最低價已跌破;紫線=年線 MA220,紅虛線=MA220+2%(站上=買回條件),綠虛線=MA220−1.5%'>"
                f"<b>📉 高點迄今</b> <span>最高 {hi:,.0f}({hi_i:%m/%d})・現在 {cv:,.0f}({cv / hi - 1:+.1%})・最低 {lo:,.0f}({lo / hi - 1:+.1%})</span>"
                f"<span><b style='color:#8e44ad'>━ 年線 {m_now:,.0f}</b>　<b style='color:#d9534f'>┅ +2% {m_now * 1.02:,.0f}</b>　<b style='color:#2e9e5b'>┅ −1.5% {m_now * 0.985:,.0f}</b></span>"
                f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block'>{lines}{mal}"
                f"<polyline points='{pts}' fill='none' stroke='#1a5fb4' stroke-width='1.8'/>"
                f"<circle cx='{x_(li):.1f}' cy='{y_(lo):.1f}' r='2.6' fill='#2e9e5b'/>"
                f"<circle cx='{cx:.1f}' cy='{cy_:.1f}' r='3.4' fill='#e67e22' stroke='#fff' stroke-width='1'/>"
                f"<text x='{L_}' y='{H_ - 3}' font-size='9.5' fill='var(--mut)'>{s_.index[0]:%m/%d}</text>"
                f"<text x='{W_ - R_}' y='{H_ - 3}' font-size='9.5' fill='var(--mut)' text-anchor='end'>{s_.index[-1]:%m/%d}</text></svg></div>")
    except Exception as e:
        print("高點迄今圖失敗", e); return ""


def _us_above(usf, idx):
    """費半(MA220)是否在年線上(S&P MA220、NASDAQ MA240 只顯示參考);台股日期 d 用 d 之前最近一個美股收盤判斷(不偷看未來)"""
    out = pd.Series(True, index=idx); st = {}
    for nm, sy, n in (("S&P", "%5EGSPC", 220), ("NAS", "%5EIXIC", 240), ("費半", "%5ESOX", 220)):
        d_ = usf(sy)
        cl = d_["Close"].astype(float).copy(); ix = pd.to_datetime(cl.index)
        if getattr(ix, "tz", None) is not None: ix = ix.tz_localize(None)
        cl.index = ix.normalize(); cl = cl[~cl.index.duplicated(keep="last")]
        mav = cl.rolling(n).mean(); ab = (cl > mav)
        s_ = ab.astype(float).reindex(ab.index.union(idx)).ffill().shift(1).reindex(idx).fillna(0).astype(bool)
        if nm == "費半": out &= s_                      # 2026-12 回測:只看費半最好(1999 起 14.5%/−40%)
        st[nm] = (bool(ab.iloc[-1]), float(cl.iloc[-1] / mav.iloc[-1] - 1))
    return out, st


def simple_state(m, df, cy, mc, usf=None, lamp3=None):
    """簡化版規則的狀態:② 跌幅(最低價距一年最高收盤)各檔是否達成、今天新達成;③ 三個買回條件"""
    out = cy["state"] != "持有"
    c = df.Close; hi_i = c.iloc[-250:].idxmax(); hi = float(c[hi_i])
    lows = df.Low.loc[hi_i:]; lo = float(lows.min()); lo_prev = float(lows.iloc[:-1].min()) if len(lows) > 1 else hi
    dd = lo / hi - 1
    steps = [dict(x=x, w=w, px=hi * (1 - x), ok=dd <= -x, new=lo <= hi * (1 - x) < lo_prev,
                  d=(lows[lows <= hi * (1 - x)].index[0] if dd <= -x else None)) for x, w in DD_STEPS]      # d = 盤中最低第一次跌到該價位的日子
    # 2026-12 回測(融資 2001 起):−30% 那批也可在「收盤跌幅超過 25% 且 融資跌幅÷大盤跌幅 ≥ 1.0」時提早買(以當天收盤價)
    #   1999 起 15.0%→15.5%、近 15 年 20.1%→21.0%,MDD 不變;00631L 24.6%→25.4%
    try:
        bal = mgdd.LAST
        if bal is not None and len(bal):
            rb = bal[bal.index <= hi_i]
            if len(rb) and (hi_i - rb.index[-1]).days <= 10:
                ref = float(rb.iloc[-1]); cc = c.loc[hi_i:]
                bb = bal.reindex(bal.index.union(cc.index)).ffill(limit=6).reindex(cc.index)
                idd_ = cc / hi - 1; rat_ = (bb / ref - 1) / idd_
                hit_ = cc[(idd_ <= -EARLY_DD) & (rat_ >= EARLY_RATIO)]
                e_d = hit_.index[0] if len(hit_) else None
                if e_d is not None and (not steps[-1]["ok"] or e_d < steps[-1]["d"]):
                    steps[-1].update(ok=True, d=e_d, px=float(cc[e_d]), early=True, rat=float(rat_[e_d]),
                                     new=e_d == c.index[-1])
    except Exception as e:
        print("② 融資比值提早判斷失敗", e)
    cl = m["台股收盤價"]; ma = m["220日均線"]
    gold = mc["state"] == "黃金交叉"
    since = m.loc[cy["exit"]:] if out and cy.get("exit") is not None else m.iloc[0:0]
    a9 = (sum((since[cc] == "BUY").astype(int) for cc in XCOLS[:9]) == 9) if len(since) else pd.Series(dtype=bool)
    # 費半在年線上(2026-12 完整回測 1999~2026:三指數都站上 14.2%/−43% → 只看費半 14.5%/−40%)
    usab, usst = pd.Series(True, index=m.index), None
    if usf is not None:
        try:
            usab, usst = _us_above(usf, m.index)
        except Exception as e:
            print("③ 美股年線判斷失敗,暫只看台股", e)
    up2 = bool(cl.iloc[-1] >= ma.iloc[-1] * 1.02) and bool(usab.iloc[-1])
    # ③ 站上 MA220+2%:轉出後須先跌破年線、再收盤站上 MA220+2% 才算(成交價 = 當天收盤)
    g_d = g_px = None
    if len(since):
        bl = (since["台股收盤價"] < since["220日均線"] * (1 - BUYBACK_BRK)).cummax()   # 須先收盤跌破 MA220−1.5%(濾掉年線附近假跌破)
        hit = since[bl & (since["台股收盤價"] >= since["220日均線"] * 1.02) & usab.reindex(since.index).fillna(False)]
        if len(hit): g_d = hit.index[0]; g_px = float(hit["台股收盤價"].iloc[0])
    a9_d = a9_px = None
    if len(a9) and a9.any():
        a9_d = a9[a9].index[0]; a9_px = float(since.loc[a9_d, "台股收盤價"])
    g_ok = (g_d is not None) if out else up2
    _armed = bool(len(since)) and bool((since["台股收盤價"] < since["220日均線"] * (1 - BUYBACK_BRK)).any())
    _ust = ("<br><small>費半年線 " + " ".join(f"<span style='color:{'#d9534f' if a_ else '#2e9e5b'}'>{'✔' if a_ else '✘'}{k_} {d_:+.1%}</span>" for k_, (a_, d_) in usst.items() if k_ == "費半")
            + "<span style='color:var(--mut)'>(參考 " + " ".join(f"{k_} {d_:+.1%}" for k_, (a_, d_) in usst.items() if k_ != "費半") + ")</span></small>"
            if usst else "<br><small style='color:#b26a00'>美股資料暫缺,只看台股</small>")
    conds = [dict(nm="破 MA220−1.5% → 站上 +2%<br><small>且費半在年線上</small><br><small style='color:#1a5fb4'>成立時手上反1 全部賣掉轉現金</small>", det=f"{ma.iloc[-1] * 1.02:,.0f}(現 {cl.iloc[-1]:,.0f})" + _ust
                  + ("" if (_armed or not out) else f"<br><small>尚未收破 {ma.iloc[-1] * (1 - BUYBACK_BRK):,.0f}</small>") + (f"<br>{g_d:%m/%d} 已在 {g_px:,.0f} 成立" if g_d is not None else ""),
                  ok=g_ok, px=g_px, d=g_d, new=out and g_d is not None and g_d == m.index[-1]),
]
    # 2026-12 完整回測 1999~2026:③ 兩條件各一半(年線條件加上費半在年線上)→ 1999 起 14.5%/−40%、近 20 年 17.6%/−17%(舊 17.3%/−20%)
    conds.append(dict(nm="轉出後 9 欄曾全 BUY", det="5>10…80>90 同時 BUY" + (f"<br>{a9_d:%m/%d} 已在 {a9_px:,.0f} 成立" if a9_d is not None else ""),
                      ok=bool(a9.any()) if len(a9) else False, px=a9_px, d=a9_d,
                      new=bool(len(a9)) and bool(a9.iloc[-1]) and not bool(a9.iloc[:-1].any())))
    # ③ 條件三:止跌燈(6 盞回測版)≥3 盞(2026-12 回測:三條件各 1/3、任兩項就全部買回 → 近 20 年 18.8%→20.1%,MDD 不變)
    l3_d = l3_px = None
    if out and lamp3 and lamp3.get("d"):
        _d3 = pd.Timestamp(lamp3["d"])
        if cy.get("exit") is not None and _d3 >= cy["exit"] and _d3 in m.index:
            l3_d = _d3; l3_px = float(m.loc[_d3, "台股收盤價"])
    _n6now = (lamp3 or {}).get("n", 0)
    _c3 = (lamp3 or {}).get("on")                            # 有值 = 新規則:落底組合第 1~7 名(2027 年起的轉出,見 cond3.py)
    _rk3, _rkn = (lamp3 or {}).get("rk"), (lamp3 or {}).get("rkn")
    conds.append(dict(nm="落底組合 第 1~7 名<br><small>(轉出後任一組成立)</small>" if _c3 else "止跌燈 ≥3 盞<br><small>(6 盞回測版,近 20 日亮過)</small>",
                      det=((f"目前 第 {_rkn} 名成立" if _rkn else "目前 沒有成立") + "<br><small>" + " ".join(("✔" if v_ else "✘") + k_ for k_, v_ in _c3.items()) + "</small>" if _c3 else f"目前 {_n6now}/6") + (f"<br>{l3_d:%m/%d} 已在 {l3_px:,.0f} 成立" + (f"(第 {_rk3} 名)" if _c3 and _rk3 else "") if l3_d is not None else ""),
                      ok=(l3_d is not None) if out else (_rkn is not None if _c3 else _n6now >= 3), px=l3_px, d=l3_d,
                      new=out and l3_d is not None and l3_d == m.index[-1]))
    _dated = sorted((c_["d"], c_["px"]) for c_ in conds if c_["d"] is not None)
    full_d = _dated[1] if len(_dated) >= 2 else None              # 任兩個成立 → 全部買回
    ref9 = None
    # ④ 停損:轉出期間買回的股票(②+③)平均成本(預設 ② 用 6 成)跌 15% → 全賣回現金
    fills = []
    if out:
        lw = df.Low.loc[cy["exit"]:] if cy.get("exit") is not None else df.Low.iloc[0:0]
        for st in steps:
            hd = lw[lw <= st["px"]]
            if st.get("early"): fills.append((st["d"], st["px"], SIMPLE_R2 * st["w"]))
            elif st["ok"] and len(hd): fills.append((hd.index[0], st["px"], SIMPLE_R2 * st["w"]))
        for c_ in conds:
            if c_["d"] is not None: fills.append((c_["d"], c_["px"], (1 - SIMPLE_R2) / len(conds)))
        if full_d is not None and len(_dated) == 2:                # 第三個還沒成立的那 1/3,在全部買回那天一起買
            fills.append((full_d[0], full_d[1], (1 - SIMPLE_R2) / len(conds)))
    fills.sort(key=lambda t: t[0])
    avg = sum(w for *_, w in fills) / sum(w / p for _, p, w in fills) if fills else None
    stop_d = None
    if avg:
        aft = c.loc[fills[-1][0]:]; br = aft[aft <= avg * (1 - SIMPLE_STOP)]
        stop_d = br.index[0] if len(br) else None
    # 反1 賣出(2026-12 回測):收盤距一年最高收盤跌 15% → 賣 1/3;之後跌到 25%,或在 −15%~−25% 間收盤站上 MA10 → 賣剩下
    _hiS = c.rolling(250, min_periods=1).max(); _ddS = c / _hiS - 1; _m10 = c.rolling(10).mean()
    inv_s1 = inv_s2 = None; inv_why = ""
    if out and cy.get("exit") is not None:
        for d in c.loc[cy["exit"]:].index:
            if inv_s1 is None and _ddS[d] <= -INV_S1:
                inv_s1 = d
            if inv_s1 is not None and inv_s2 is None:
                if _ddS[d] <= -INV_S2: inv_s2, inv_why = d, f"跌破 −{INV_S2:.0%}"
                elif _ddS[d] <= -INV_S1 and c[d] > _m10[d]: inv_s2, inv_why = d, "區間站上 MA10"
            if inv_s2 is not None: break
    # ③ 條件一(站上 MA220+2% 且費半在年線上)成立時,手上剩下的反1 全部平倉轉現金(2026-12 回測:只影響 2014 年那次,近 20 年 18.3%→18.4%)
    if out and g_d is not None and (inv_s2 is None or g_d < inv_s2):
        inv_s2, inv_why = g_d, "③ 條件一成立,反1 全平倉"
    inv = dict(s1=inv_s1, s2=inv_s2, why=inv_why, px1=hi * (1 - INV_S1), px2=hi * (1 - INV_S2), ma10=float(_m10.iloc[-1]),
               dd=float(_ddS.iloc[-1]), s1_new=inv_s1 is not None and inv_s1 == c.index[-1], s2_new=inv_s2 is not None and inv_s2 == c.index[-1])
    # 續漲加碼:轉出日收盤 +5%(破年線、反1 全賣之前)→ 現金加碼反1(新配置 1/5)
    _px0 = float(c[cy["exit"]]) if out and cy.get("exit") is not None and cy["exit"] in c.index else None
    _brk = cy.get("inv2") if out else None
    add_d = None
    if _px0:
        _lim = min([d for d in (_brk, inv_s2) if d is not None], default=None)
        for d in c.loc[cy["exit"]:].index[1:]:
            if _lim is not None and d >= _lim: break
            if c[d] >= _px0 * (1 + INV_ADD): add_d = d; break
    dv_d = pd.Timestamp(cy["dv1"]) if _px0 and r1w(cy.get("exit")).get("dv") and cy.get("dv1") is not None and (_lim is None or pd.Timestamp(cy["dv1"]) < _lim) else None      # 出場後第一次背離(破年線、反1 賣完之前)
    # 各階段反1 持有比例(以獲利金額計):新配置 轉出 1/5、加碼後 2/5、破年線後 3/5(舊配置 1/8、1/4、1/2)
    _W = r1w(cy.get("exit") if out else None)
    def _hold(at):
        if _brk is not None and (at is None or _brk <= at): return _W["full"]
        return _W["i0"] + _W["add"] if add_d is not None and (at is None or add_d <= at) else _W["i0"]
    _h1 = _hold(inv_s1); _rem = _hold(inv_s2) if (inv_s1 is None and inv_s2 is not None) else (_W["full"] if (_brk is not None and inv_s1 is not None and _brk > inv_s1 and (inv_s2 is None or _brk <= inv_s2)) else _h1 * 2 / 3)
    if _W.get("dv"):                                       # 新買法:照日期一步步累加
        if _brk is not None and inv_s2 is not None and _brk > inv_s2: _brk = None      # 反1 已賣完才破年線 → 這一輪不再買
        _pos, _h1, _rem = _W["i0"], None, None
        for _dt, _k in sorted((pd.Timestamp(d_), k_) for d_, k_ in ((add_d, 0), (dv_d, 1), (_brk, 2), (inv_s1, 3), (inv_s2, 4)) if d_ is not None):
            if _k < 2: _pos += _W["add"] if _k == 0 else _W["dv"]
            elif _k == 2: _pos = _W["full"]
            elif _k == 3: _h1 = _pos; _pos *= 2 / 3
            else: _rem = _pos; _pos = 0.0
        if _h1 is None: _h1 = _rem if _rem is not None else _pos; _rem = _h1 if inv_s2 is not None else _h1 * 2 / 3
        elif _rem is None: _rem = _pos
    inv.update(s1_c=float(c[inv_s1]) if inv_s1 is not None else None, s2_c=float(c[inv_s2]) if inv_s2 is not None else None, dv=dv_d, dv_new=dv_d is not None and dv_d == c.index[-1], px0=_px0, padd=(_px0 or 0) * (1 + INV_ADD), add=add_d, add_new=add_d is not None and add_d == c.index[-1],
               brk=_brk, h1=_h1, rem=_rem)
    if _px0:   # 本次轉出後續漲到哪(到今天為止)
        _seg = c.loc[cy["exit"]:]; _pk = _seg.idxmax()
        inv.update(ex=cy['exit'], pk=float(_seg.max()), pk_d=_pk, pk_n=int(_seg.index.get_loc(_pk)), mn=float(_seg.loc[_pk:].min()))
    return dict(full_d=full_d, us_ok=usst is not None, inv=inv, out=out, hi=hi, hi_i=hi_i, lo=lo, dd=dd, steps=steps, conds=conds, ref9=ref9,
                close=float(c.iloc[-1]), avg=avg, stop_d=stop_d, fills=len(fills),
                conv=sum(st["w"] for st in steps if st["ok"]), nxt=next((st for st in steps if not st["ok"]), None))


# 歷次 6/6 轉出後大盤續漲(回測,轉出日收盤 → 之後股災低點前的最高收盤);(轉出日, 續漲, 幾個交易日到頂, 之後最深跌幅對轉出價)
SIX_HIST = [("2000/05/03", .083, 12, -.59), ("2004/05/07", .016, 15, -.12), ("2007/09/14", .086, 31, -.55), ("2011/03/17", .094, 54, -.20),
            ("2014/08/14", .031, 12, -.08), ("2015/06/09", .031, 12, -.19), ("2017/08/18", .090, 112, -.09), ("2020/03/02", .031, 3, -.22),
            ("2021/05/05", .100, 174, -.25), ("2024/07/29", .071, 149, -.22)]


def r6_html(iv):
    """① 轉出旁的展開表:歷次 6/6 出場後大盤還續漲多少"""
    rows = "".join(f"<tr><td>{d}</td><td>{u:+.1%}</td><td>{n}</td><td>{m:+.0%}</td></tr>" for d, u, n, m in SIX_HIST)
    if iv.get("px0") and iv.get("pk_d") is not None:
        rows += (f"<tr class=now><td>{iv['ex']:%Y/%m/%d}<br><small>本次,{iv['pk_d']:%m/%d} 最高</small></td><td>{iv['pk'] / iv['px0'] - 1:+.1%}</td><td>{iv['pk_n']}</td>"
                 f"<td>{iv['mn'] / iv['px0'] - 1:+.1%}</td></tr>")
    avg = sum(u for _, u, _, _ in SIX_HIST) / len(SIX_HIST)
    return ("<details class=r6h><summary>歷次 6/6 出場後還會續漲多少</summary>"
            "<table class=rt><tr><th>轉出日</th><th>續漲</th><th>到頂(日)</th><th>之後最深</th></tr>" + rows + "</table>"
            f"<small>續漲 = 轉出日收盤 → 股災低點前最高收盤;平均 {avg:+.1%}、最多 +10.0%(盤中 +10.5%);"
            f"10 次有 6 次 ≥ +5%(會觸發續漲加碼)。之後最深 = 之後最低收盤對轉出價。本次以今天為止計算。</small></details>")


# ① 轉出歷次績效(2026-12 回測:反1 以加權每日 −1 倍扣 1%/年模擬,2026 用 00632R 實價;中華電用含息價,2000 年為估計)
R1_HIST = [('00/05/02', '01/12/06*', 21.2, -0.7, 12.6, -39.7), ('04/05/06', '04/05/19', -0.4, 0.9, -0.1, -0.8), ('07/09/13', '07/12/24', 7.9, 0.3, 4.8, -8.9), ('11/03/16', '11/08/29', 11.3, 10.8, 9.2, -9.0), ('14/08/13', '15/02/09*', -6.7, -1.2, -4.2, 2.1), ('15/06/08', '15/08/24', 18.7, -0.7, 11.0, -20.9), ('17/08/17', '19/01/08', 7.0, 3.9, 5.1, -7.8), ('20/02/27', '20/03/19', 20.6, -0.5, 12.2, -23.1), ('21/05/04', '22/07/13', 11.6, 2.9, 7.6, -15.4), ('24/07/26', '25/04/09', 23.7, 4.1, 15.2, -21.4), ('26/07/09', '26/11/20', 19.1, 22.5, 16.8, -20.6)]   # 新配置 反1 1/5、中華電 1/5、現金 3/5、加碼 1/5


def r1_hist_html():
    def cl(v): return "#d9534f" if v > 0.05 else ("#2e9e5b" if v < -0.05 else "var(--txt)")
    def pc(v): return f"<td style='color:{cl(v)}'>{v:+.1f}%</td>"
    rows = "".join(f"<tr><td>{a}</td><td>{b}</td>{pc(x)}{pc(y)}<td class=r1h style='color:{cl(z)}'>{z:+.1f}%</td>{pc(w)}</tr>" for a, b, x, y, z, w in R1_HIST)
    n = len(R1_HIST); m = lambda k: sum(r[k] for r in R1_HIST) / n
    win = sum(r[4] > 0.05 for r in R1_HIST); flat = sum(abs(r[4]) <= 0.05 for r in R1_HIST)
    rows += f"<tr class=sxs><td colspan=2>平均</td>{pc(m(2))}{pc(m(3))}<td class=r1h style='color:{cl(m(4))}'>{m(4):+.1f}%</td>{pc(m(5))}</tr>"
    return (f"<details class=sxd><summary><span class=sxo>▼ 展開績效</span><span class=sxc>▲ 收合績效</span>(① 轉出 {n} 次)</summary>"
            "<div style='overflow-x:auto'><table class=rt style='width:100%;margin-top:4px'><tr><th>轉出</th><th>結束</th><th>反1</th><th>中華電</th><th>① 合計</th><th>同期<br>加權</th></tr>"
            + rows + "</table></div>"
            f"<small style='color:var(--mut);display:block;margin-top:4px'>{win} 次賺錢、{flat} 次打平、{n - win - flat} 次小賠。① 合計以投入全部資金計(2026/12 版配置 反1 1/5、中華電 1/5、現金 3/5,加碼 1/5,破年線補到 3/5;現金不計息);反1、中華電為各自投入部分的報酬。"
            "結束 = 反1 賣剩下那天;*表示反1 未出清,算到 ③ 買回日。反1 以加權指數每日 −1 倍、扣 1%/年模擬(2026 用 00632R 實價),中華電用含息價(2000 年無資料為估計),"
            "出場日為回測訊號、與上表可能差 1～2 天;不含手續費、稅;② 跌幅分批另計。2026-12 回測。</small></details>")


# 每段 6/6 出場的整體績效(2026-12 回測,現行規則:① 反1/中華電 + ② 跌幅分批 6 成 + ③ 買回(三條件各 1/3、任兩項全買;條件一時反1 平倉)+ ④ 停損;大盤版,不含股息)
#   欄位:出場、全部買回、天數、照規則、一直持有、超額、其中反1+中華電貢獻(和「轉出全放現金」相比)、停損次數
CYC_FULL = [('00/05/02', '01/11/28', 575, -4.5, -48.5, 44.0, 9.0, 2), ('04/05/06', '05/07/22', 442, 7.4, 8.0, -0.6, 0.1, 0), ('07/09/13', '09/02/06', 512, -6.9, -49.9, 43.0, 4.3, 1), ('11/03/16', '12/02/29', 350, 19.4, -2.4, 21.8, 8.2, 0), ('14/08/13', '15/02/09', 180, -0.9, 2.1, -3.0, -2.3, 0), ('15/06/08', '16/03/18', 284, 20.1, -6.0, 26.0, 10.7, 0), ('17/08/17', '19/03/22', 582, 7.9, 2.6, 5.3, 5.0, 0), ('20/02/27', '20/06/03', 97, 26.6, 0.2, 26.3, 11.8, 0), ('21/05/04', '23/01/30', 636, 14.1, -8.5, 22.6, 7.2, 0), ('24/07/26', '25/07/03', 342, 30.3, 2.7, 27.6, 14.5, 0), ('26/07/09', '進行中', 160, 8.7, -18.7, 27.5, 9.7, 0)]


# 6/6 規則 vs 一直持有的資產走勢(2026-12 回測,1999-06 = 100,月底值;現行規則大盤版)
EQ_CURVE = "9906,114.4,114.4,130.2,130.2;9907,100.2,100.2,98.4,98.4;9908,110.3,110.3,118.0,118.0;9909,102.7,102.7,102.0,102.0;9910,104.2,104.2,104.5,104.5;9911,104.4,104.4,104.2,104.2;9912,114.2,114.2,124.4,124.4;0001,131.7,131.7,164.5,164.5;0002,127.5,127.5,153.8,153.8;0003,133.2,133.2,165.1,165.1;0004,119.3,119.3,130.7,130.7;0005,114.6,120.8,123.7,132.8;0006,117.2,111.7,125.5,113.1;0007,117.0,109.7,124.5,108.1;0008,116.7,103.0,121.7,94.6;0009,113.4,86.9,108.7,66.7;0010,116.7,74.9,106.1,48.0;0011,117.6,71.1,107.1,41.9;0012,120.7,64.1,110.4,33.9;0101,113.8,80.2,102.8,52.4;0102,114.2,76.7,102.9,47.6;0103,114.6,78.4,103.7,49.4;0104,113.1,72.7,100.1,42.3;0105,112.1,68.2,97.6,37.0;0106,111.0,66.0,96.5,34.4;0107,113.4,58.8,95.9,27.1;0108,112.5,60.9,94.9,28.9;0109,117.6,49.2,100.5,18.6;0110,115.6,52.8,98.2,21.2;0111,111.3,60.0,92.9,27.2;0112,139.1,75.0,142.7,41.8;0201,147.2,79.4,158.3,46.4;0202,142.8,77.0,148.5,43.5;0203,154.6,83.4,173.0,50.7;0204,152.1,82.0,166.8,48.9;0205,142.3,76.7,144.6,42.4;0206,129.2,69.7,118.5,34.7;0207,123.8,66.8,107.7,31.5;0208,119.4,64.4,99.4,29.1;0209,105.1,56.7,76.3,22.3;0210,112.8,61.9,86.8,26.3;0211,112.9,62.8,86.9,27.0;0212,113.0,60.2,87.0,24.6;0301,113.1,67.8,87.1,31.1;0302,113.1,59.9,87.1,24.1;0303,113.2,58.4,87.2,22.8;0304,113.3,56.1,87.3,20.8;0305,113.4,61.6,87.3,25.0;0306,116.6,65.9,92.2,28.5;0307,127.3,71.9,109.2,33.8;0308,135.3,76.4,122.7,38.0;0309,134.3,75.8,120.7,37.4;0310,144.7,81.7,139.7,43.2;0311,138.2,78.0,127.0,39.3;0312,141.0,79.6,132.0,40.8;0401,152.6,86.2,154.2,47.7;0402,161.6,91.2,172.5,53.4;0403,156.1,88.2,158.9,49.2;0404,146.5,82.7,139.0,43.0;0405,143.5,80.8,132.4,40.4;0406,142.6,78.9,130.5,38.3;0407,139.9,73.3,125.5,32.9;0408,143.6,77.9,131.8,37.0;0409,144.5,79.0,133.3,38.0;0410,143.1,77.1,130.5,36.1;0411,144.6,79.0,133.0,37.7;0412,147.8,83.0,138.8,41.5;0501,146.4,81.0,135.8,39.5;0502,149.1,83.9,140.9,42.3;0503,146.1,81.2,135.0,39.5;0504,143.3,78.6,129.7,37.0;0505,146.3,81.3,134.9,39.4;0506,149.8,84.4,141.3,42.4;0507,150.3,85.3,142.1,43.3;0508,143.6,81.6,129.5,39.5;0509,145.7,82.7,132.9,40.5;0510,137.2,77.9,117.6,35.8;0511,147.7,83.9,135.9,41.4;0512,155.9,88.5,151.0,46.0;0601,155.5,88.3,149.8,45.7;0602,156.2,88.7,150.8,46.0;0603,157.5,89.4,152.9,46.6;0604,170.8,96.9,179.5,54.7;0605,163.0,92.6,163.1,49.7;0606,159.6,90.6,155.0,47.2;0607,153.7,87.2,143.2,43.6;0608,157.4,89.4,149.7,45.6;0609,163.9,93.0,161.9,49.3;0610,167.2,94.9,168.1,51.2;0611,180.2,102.3,194.9,59.4;0612,186.3,105.8,207.9,63.4;0701,183.3,104.1,200.8,61.2;0702,188.1,106.8,211.3,64.4;0703,187.7,106.6,209.4,63.8;0704,187.5,106.5,208.6,63.6;0705,193.9,110.1,222.7,67.9;0706,211.5,120.1,264.3,80.5;0707,221.1,125.5,287.4,87.6;0708,213.9,121.4,265.4,80.9;0709,212.0,128.1,262.8,89.8;0710,211.0,131.3,262.5,94.0;0711,217.1,116.1,265.7,72.8;0712,224.5,115.0,278.0,71.0;0801,217.6,101.7,261.0,54.7;0802,224.0,113.7,275.3,68.2;0803,225.3,115.9,277.6,70.3;0804,227.9,120.6,283.7,75.8;0805,225.9,116.5,278.3,70.5;0806,218.3,101.7,260.4,53.4;0807,211.6,94.9,244.2,45.9;0808,212.1,95.2,244.4,46.0;0809,199.8,77.3,201.8,29.7;0810,200.0,65.8,201.9,21.1;0811,200.1,60.3,202.1,17.4;0812,199.5,62.1,200.3,18.3;0901,194.6,57.4,190.6,15.5;0902,201.6,61.6,203.4,17.8;0903,230.6,70.4,263.8,23.0;0904,265.2,81.0,344.5,30.1;0905,304.9,93.1,451.9,39.4;0906,284.6,86.9,390.6,34.1;0907,313.2,95.7,470.8,41.1;0908,302.0,92.3,436.2,38.1;0909,332.3,101.5,526.0,45.9;0910,324.8,99.2,501.1,43.7;0911,335.5,102.5,532.9,46.5;0912,362.3,110.7,620.1,54.1;1001,338.1,103.3,537.7,46.9;1002,329.0,100.5,507.1,44.3;1003,350.4,107.1,573.8,50.1;1004,354.2,108.2,584.2,51.0;1005,326.3,99.7,492.9,43.0;1006,324.3,99.1,484.9,42.3;1007,343.4,104.9,542.5,47.3;1008,337.0,103.0,521.0,45.5;1009,364.5,111.4,608.2,53.1;1010,366.7,112.0,614.1,53.6;1011,370.5,113.2,625.7,54.6;1012,397.0,121.3,717.4,62.6;1101,404.7,123.6,743.9,64.9;1102,380.5,116.2,655.8,57.2;1103,366.3,117.4,609.6,58.1;1104,363.5,121.8,604.8,62.4;1105,364.1,121.5,605.9,62.1;1106,367.6,117.0,611.6,57.3;1107,367.5,116.8,611.5,57.1;1108,400.4,104.6,670.5,45.2;1109,393.2,97.7,645.1,39.0;1110,400.7,102.6,667.9,42.9;1111,383.9,93.3,612.3,35.3;1112,391.7,95.6,633.0,36.7;1201,412.1,101.6,697.6,41.4;1202,439.7,109.8,791.7,48.2;1203,429.5,107.2,753.3,45.9;1204,413.9,101.4,698.7,40.9;1205,414.3,98.7,699.3,38.5;1206,414.6,98.6,699.9,38.3;1207,415.0,98.3,700.5,37.9;1208,412.9,100.0,692.6,39.2;1209,430.7,104.3,752.0,42.6;1210,400.1,96.9,647.3,36.6;1211,423.2,102.5,722.3,40.9;1212,429.8,104.1,744.0,42.1;1301,438.2,106.1,771.8,43.7;1302,440.9,106.8,780.6,44.2;1303,442.1,107.0,783.4,44.3;1304,451.8,109.4,816.6,46.2;1305,460.8,111.6,847.8,48.0;1306,450.1,109.0,806.3,45.6;1307,452.6,109.6,813.1,46.0;1308,447.8,108.4,794.3,45.0;1309,456.3,110.5,823.4,46.6;1310,471.7,114.2,878.4,49.7;1311,469.3,113.6,867.9,49.1;1312,480.7,116.4,909.4,51.5;1401,472.4,114.4,877.1,49.6;1402,482.3,116.8,912.6,51.7;1403,494.0,119.6,956.0,54.1;1404,490.8,118.8,942.0,53.3;1405,506.7,122.7,1002.6,56.7;1406,524.4,127.0,1072.7,60.7;1407,520.1,125.9,1053.4,59.6;1408,514.1,127.6,1030.7,61.0;1409,518.7,121.2,1040.1,55.0;1410,511.6,121.3,1025.9,54.9;1411,505.5,124.2,1014.4,57.5;1412,508.1,125.8,1023.2,58.8;1501,509.3,126.5,1027.0,59.4;1502,521.4,130.1,1075.3,62.7;1503,519.4,129.6,1065.6,62.1;1504,532.1,132.7,1115.8,65.0;1505,525.7,131.1,1087.3,63.4;1506,504.6,126.0,1007.1,58.4;1507,526.9,117.1,1051.6,50.3;1508,576.1,110.5,1183.7,44.4;1509,576.5,110.6,1182.0,44.3;1510,595.8,115.6,1261.0,48.3;1511,583.9,112.5,1207.7,45.6;1512,585.0,112.7,1209.4,45.6;1601,575.2,110.1,1165.5,43.4;1602,588.9,113.7,1220.8,46.2;1603,605.0,118.2,1287.0,49.8;1604,579.6,113.2,1179.0,45.6;1605,585.0,115.4,1199.8,47.3;1606,594.0,117.1,1233.7,48.6;1607,615.7,121.4,1323.3,52.1;1608,621.5,122.6,1346.2,53.0;1609,628.2,123.9,1371.8,54.0;1610,636.7,125.6,1407.3,55.4;1611,633.3,124.9,1387.4,54.7;1612,634.2,125.1,1388.9,54.7;1701,647.5,127.7,1446.4,57.0;1702,668.2,131.8,1539.0,60.6;1703,672.4,132.6,1556.0,61.3;1704,676.6,133.4,1573.0,62.0;1705,688.1,135.7,1625.4,64.0;1706,712.4,140.5,1739.2,68.5;1707,714.6,140.9,1747.6,68.9;1708,709.0,143.1,1722.2,70.8;1709,712.0,140.4,1729.6,68.1;1710,709.0,145.9,1722.1,73.5;1711,712.2,142.7,1730.1,70.2;1712,712.4,143.9,1730.5,71.2;1801,706.7,150.1,1716.7,77.4;1802,705.0,146.2,1712.4,73.0;1803,700.7,147.6,1702.1,74.3;1804,710.6,144.1,1726.1,70.6;1805,702.0,147.0,1705.3,73.4;1806,703.1,146.5,1707.9,72.7;1807,694.7,149.5,1687.6,75.6;1808,694.2,149.6,1686.3,75.5;1809,696.2,148.8,1691.1,74.6;1810,751.6,132.5,1832.1,58.6;1811,750.2,133.7,1830.6,59.6;1812,752.6,131.5,1831.7,57.5;1901,759.4,134.3,1852.6,59.8;1902,764.1,140.4,1875.6,65.3;1903,767.0,143.8,1888.5,68.4;1904,790.6,148.3,2004.0,72.6;1905,756.8,141.9,1831.5,66.3;1906,773.5,145.1,1910.2,69.2;1907,780.2,146.3,1940.3,70.3;1908,765.4,143.5,1862.7,67.5;1909,780.6,146.4,1935.5,70.1;1910,818.8,153.5,2125.6,77.0;1911,828.2,155.3,2171.2,78.7;1912,864.8,162.2,2363.4,85.6;2001,828.6,155.4,2158.9,78.2;2002,814.0,152.6,2078.4,75.3;2003,923.1,131.2,2407.2,54.5;2004,1007.6,148.6,2864.5,69.5;2005,1004.3,147.9,2838.9,68.7;2006,1057.7,157.1,3145.4,77.3;2007,1152.6,171.2,3724.8,91.5;2008,1146.0,170.2,3668.3,90.1;2009,1139.1,169.2,3614.6,88.8;2010,1141.9,169.6,3626.6,89.1;2011,1248.9,185.5,4328.1,106.4;2012,1340.8,199.1,4975.8,122.3;2101,1377.8,204.6,5234.2,128.6;2102,1452.0,215.7,5790.1,142.3;2103,1495.4,222.1,6125.6,150.5;2104,1598.8,237.5,6989.5,171.8;2105,1539.1,230.7,6481.4,160.5;2106,1532.6,240.0,6453.7,173.4;2107,1552.2,233.1,6536.6,163.3;2108,1545.5,236.4,6508.0,167.3;2109,1563.9,228.9,6585.8,156.5;2110,1547.0,229.6,6514.6,157.0;2111,1523.5,235.6,6415.4,165.0;2112,1484.3,246.3,6250.6,180.0;2201,1510.2,238.9,6359.7,169.1;2202,1510.1,238.6,6359.1,168.3;2203,1504.9,239.2,6337.2,168.2;2204,1561.4,224.3,6575.2,147.4;2205,1582.2,227.2,6699.2,150.6;2206,1629.2,200.4,6797.7,116.6;2207,1662.3,202.8,6984.2,118.7;2208,1668.4,204.0,7021.2,119.8;2209,1561.4,181.5,6156.4,94.4;2210,1516.7,175.0,5794.9,87.3;2211,1699.4,201.1,7195.7,114.7;2212,1629.5,191.1,6612.3,103.2;2301,1731.9,206.3,7429.6,120.0;2302,1759.0,209.6,7648.4,123.5;2303,1800.3,214.5,7993.3,129.1;2304,1767.6,210.6,7694.3,124.3;2305,1881.0,224.1,8696.9,140.5;2306,1919.2,228.7,9037.8,146.0;2307,1945.3,231.8,9265.7,149.6;2308,1887.3,224.9,8700.0,140.5;2309,1855.4,221.1,8392.9,135.5;2310,1815.4,216.3,8017.3,129.5;2311,1978.0,235.7,9496.7,153.4;2312,2034.4,242.4,10033.4,162.0;2401,2029.7,241.8,9963.2,160.9;2402,2151.9,256.4,11180.7,180.6;2403,2302.5,274.3,12771.9,206.3;2404,2314.1,275.7,12827.9,207.2;2405,2402.3,286.2,13795.4,222.8;2406,2613.1,311.3,16274.9,262.8;2407,2508.7,300.1,14922.2,242.8;2408,2566.9,301.0,15507.0,240.3;2409,2568.7,300.4,15499.9,238.0;2410,2586.1,308.5,15667.6,250.4;2411,2596.5,300.9,15661.5,237.7;2412,2586.3,311.4,15679.3,253.7;2501,2580.0,318.0,15690.3,263.7;2502,2587.0,311.6,15668.5,252.3;2503,2662.5,279.7,15866.5,202.3;2504,3001.0,273.5,18605.5,187.6;2505,3121.8,288.6,20101.0,208.2;2506,3220.6,300.8,21358.9,225.4;2507,3389.4,318.2,23624.3,251.7;2508,3488.9,327.6,24937.9,265.7;2509,3717.4,349.0,28236.2,300.8;2510,4064.8,381.6,33653.0,358.5;2511,3977.4,373.4,32050.7,341.4;2512,4169.9,391.5,35142.3,374.4;2601,4616.2,433.4,42911.1,457.1;2602,5098.6,478.7,52171.0,555.8;2603,4567.2,428.8,41375.4,440.8;2604,5604.3,526.2,61785.5,658.2;2605,6440.2,604.7,80971.1,862.5;2606,6640.8,623.5,85222.9,907.8;2607,6671.5,582.9,84840.1,778.2;2608,6706.9,623.5,86165.2,887.8;2609,6726.9,648.0,86976.1,955.9;2610,6777.2,611.1,86677.3,845.8;2611,7568.4,555.8,99315.9,676.1;2612,7100.9,498.3,87105.8,538.6"
EQ_OUT = "000502-011206;040506-050722;070913-090505;110316-120321;140813-150209;150608-160803;170817-190322;200227-200714;210504-230208;240726-250731;260709-261210"     # 6/6 出場 → ③ 全部買回 的空手區間


def eq_curve_html(big=False):
    import math
    rows = [(pd.Timestamp(("19" if a[0][:2] >= "90" else "20") + a[0][:2] + "-" + a[0][2:4] + "-01") + pd.offsets.MonthEnd(0), *map(float, a[1:]))
            for a in (x.split(",") for x in EQ_CURVE.split(";"))]
    SER = [(1, "照規則・大盤", "#d9534f", "", 1.6), (2, "一直持有・加權", "#1565c0", "", 1.1),
           (3, "照規則・00631L", "#e67e22", "", 1.6), (4, "一直持有・00631L", "#5aa9e6", "3 2", 1.1)]
    W, H, L, R, T, B = (1100, 560, 42, 74, 10, 24) if big else (300, 170, 30, 46, 8, 16)
    FS = 13 if big else 9; GAP = 15 if big else 10
    pw, ph = W - L - R, H - T - B
    t0, t1 = rows[0][0], rows[-1][0]
    allv = [r[k] for r in rows for k in (1, 2, 3, 4)]
    lo, hi = math.log10(min(allv) * .85), math.log10(max(allv) * 1.2)
    x = lambda d: L + pw * (d - t0).days / max((t1 - t0).days, 1)
    y = lambda v: T + ph * (1 - (math.log10(v) - lo) / (hi - lo))
    o = []
    for a_, b_ in (z.split("-") for z in EQ_OUT.split(";")):
        d0, d1 = pd.Timestamp("20" + a_), pd.Timestamp("20" + b_)
        o.append(f"<rect x='{x(d0):.1f}' y='{T}' width='{max(x(d1) - x(d0), 1):.1f}' height='{ph}' fill='#f0a040' opacity='.13'/>")
    for v in (10, 30, 100, 1000, 10000, 30000):
        if lo <= math.log10(v) <= hi:
            o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line)' stroke-width='.5'/><text x='{L - 2}' y='{y(v) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{v / 100:g}x</text>")
    for yr in range(2000, t1.year + 1, 5):
        o.append(f"<text x='{x(pd.Timestamp(f'{yr}-01-01')):.1f}' y='{H - 4}' text-anchor='middle' fill='var(--mut)'>{yr}</text>")
    for k, nm, col, da, sw in sorted(SER, key=lambda z: z[4]):
        pts = " ".join(f"{x(r[0]):.1f},{y(r[k]):.1f}" for r in rows)
        o.append(f"<polyline points='{pts}' fill='none' stroke='{col}' stroke-width='{sw}'" + (f" stroke-dasharray='{da}'" if da else "") + "/>")
    # 右側終值標籤(避免重疊)
    labs = sorted([(y(rows[-1][k]), rows[-1][k] / 100, col) for k, nm, col, da, sw in SER])
    for i_ in range(1, len(labs)):
        if labs[i_][0] - labs[i_ - 1][0] < GAP: labs[i_] = (labs[i_ - 1][0] + GAP, *labs[i_][1:])
    o += [f"<text x='{L + pw + 3}' y='{yy + 3:.1f}' fill='{col}' font-weight='700'>{v:,.0f} 倍</text>" if v >= 100 else
          f"<text x='{L + pw + 3}' y='{yy + 3:.1f}' fill='{col}' font-weight='700'>{v:.1f} 倍</text>" for yy, v, col in labs]
    lab = []
    for r in rows:
        yrs = max((r[0] - t0).days / 365.25, .08)
        lab.append(f"{r[0]:%Y/%m}" + "".join(f"\n{nm} {r[k] / 100:,.2f} 倍(年化 {(r[k] / 100) ** (1 / yrs) - 1:+.1%})" for k, nm, col, da, sw in SER))
    svg = (f"<svg{hv(x(rows[0][0]), x(rows[-1][0]), W, lab)}" + (" class=czbig" if big else "") + f" viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:4px' font-size='{FS}'>" + "".join(o) + "</svg>")
    if big:
        return svg
    yrs = (t1 - t0).days / 365.25
    _DAILY = {1: "16.7%・−40%", 2: "6.2%・−66%", 3: "27.9%・−66%", 4: "6.7%・−92%"}     # 年化・最大回撤(日資料計算,2026-12 回測)
    def st(k): return _DAILY[k]
    leg = "<br>".join("  ".join(f"<span style='color:{col};font-weight:700'>{'┅' if da else '━'} {nm}</span> {st(k)}" for k, nm, col, da, sw in SER[i_:i_ + 2]) for i_ in (0, 2))
    return ("<div class=eqzc><div style='margin:4px 0 2px'><span style='font-weight:700'>📈 規則 vs 一直持有</span> <button type=button class=czbtn data-t='📈 規則 vs 一直持有(1999/06 投入 1 元,對數刻度)' title='放大走勢圖'>🔍 放大</button> <small style='color:var(--mut)'>1999/06 投入 1 元,對數刻度;數字=年化・最大回撤</small>"
            f"<br><small class=czleg>{leg}<br><span style='background:#f0a04033;padding:0 3px'>橘底</span> = 6/6 出場到全部買回;00631L 以加權每日 2 倍扣 1%/年模擬(2014 年才上市)</small></div>" + svg + "<div style='display:none'>" + eq_curve_html(big=True) + "</div></div>")


CYC_LOG = r'''[{"x":"00/05/02","h":10202,"ev":[["00/05/02",8639,-15.3,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["00/05/03",8420,-17.5,"反1 碰到跌幅 −15%:賣掉 1/3","反1 14%・中華 20%・現金 67%",0.4,-2.5],["00/05/03",8420,-17.5,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 12%・中華 17%・現金 59%",0.4,-2.5],["00/05/09",8636,-15.3,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 12%・中華 18%・現金 70%",0.5,0.0],["00/05/11",8350,-18.2,"跌破年線:中華電全部換成反1,再從現金加 1/5","股票 12%・反1 37%・現金 51%",0.0,-3.3],["00/06/29",8121,-20.4,"② 第 2 批:跌到 −20%,買股票","股票 27%・反1 32%・現金 42%",0.4,-6.0],["00/08/29",7817,-23.4,"② 第 3 批:跌到 −25%,買股票","股票 41%・反1 26%・現金 34%",0.3,-9.5],["00/09/15",7155,-29.9,"② 第 4 批:跌到 −30%,買股票","股票 56%・反1 20%・現金 24%",-0.9,-17.2],["00/09/22",6612,-35.2,"④ 停損:買回的股票平均成本跌 15% → 全部賣回現金,③ 三條件重新等","反1 22%・現金 78%",-3.5,-23.5],["01/02/22",5759,-43.6,"③ 條件二成立(轉出後 9 欄曾全 BUY):買 ③ 的 1/3","股票 33%・反1 16%・現金 51%",-2.0,-33.3],["01/06/26",4785,-45.5,"④ 停損:買回的股票平均成本跌 15% → 全部賣回現金,③ 三條件重新等","反1 19%・現金 81%",-4.6,-44.6],["01/11/19",4549,-25.5,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 33%・反1 13%・現金 54%",-4.1,-47.3],["01/11/28",4448,-27.1,"③ 條件二成立(轉出後 9 欄曾全 BUY)","股票 66%・反1 6%・現金 27%",-4.5,-48.5],["01/11/28",4448,-27.1,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",-4.5,-48.5],["02/10/30",4499,-30.4,"保險 B:全部買回後跌破 MA220−1% 且年線下彎 → 全部賣出","現金 100%",-3.4,-47.9],["03/06/05",4738,-15.4,"保險 B 買回:連 3 天站回年線 → 全部買回","股票 100%",-2.9,-45.2]],"end":null},{"x":"04/05/06","h":7034,"ev":[["04/05/06",5910,-16.0,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["04/05/07",6040,-14.1,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 17%・中華 18%・現金 53%",-0.3,2.2],["04/05/10",5825,-17.2,"跌破年線:中華電全部換成反1,再從現金加 1/5","股票 12%・反1 55%・現金 33%",-0.3,-1.4],["04/05/10",5825,-17.2,"反1 碰到跌幅 −15%:賣掉 1/3","股票 12%・反1 37%・現金 51%",-0.3,-1.4],["04/05/17",5483,-22.1,"② 第 2 批:跌到 −20%,買股票","股票 26%・反1 32%・現金 42%",1.2,-7.2],["04/05/19",5861,-16.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 28%・現金 72%",0.8,-0.8],["04/08/05",5428,-22.8,"② 第 3 批:跌到 −25%,買股票","股票 41%・現金 59%",-1.1,-8.2],["05/02/14",6112,-13.1,"③ 條件一成立(站上 MA220+2% 且費半在年線上):買 ③ 的 1/3,反1 全部平倉","股票 63%・現金 37%",4.3,3.4],["05/07/22",6381,-0.7,"③ 條件二成立(轉出後 9 欄曾全 BUY)","股票 82%・現金 18%",7.4,8.0],["05/07/22",6381,-0.7,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",7.4,8.0]],"end":null},{"x":"07/09/13","h":9744,"ev":[["07/09/13",8927,-8.4,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["07/09/14",9032,-7.3,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 17%・中華 18%・現金 53%",-0.2,1.2],["07/09/27",9414,-3.4,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","股票 13%・反1 37%・中華 18%・現金 33%",-0.2,5.4],["07/11/21",8484,-13.5,"跌破年線:中華電全部換成反1","股票 11%・反1 57%・現金 32%",2.1,-5.0],["07/11/28",8276,-15.6,"反1 碰到跌幅 −15%:賣掉 1/3","股票 11%・反1 38%・現金 51%",3.2,-7.3],["07/12/17",7831,-20.2,"② 第 2 批:跌到 −20%,買股票","股票 25%・反1 33%・現金 42%",4.7,-12.3],["07/12/24",8135,-17.1,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 26%・現金 74%",4.4,-8.9],["08/07/02",7354,-25.0,"② 第 3 批:跌到 −25%,買股票","股票 39%・現金 61%",2.1,-17.6],["08/07/02",7354,-25.0,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 57%・現金 43%",2.1,-17.6],["08/09/05",6307,-35.7,"④ 停損:買回的股票平均成本跌 15% → 全部賣回現金,③ 三條件重新等","現金 100%",-6.1,-29.3],["08/12/17",4648,-50.0,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 33%・現金 67%",-5.8,-47.9],["09/02/06",4471,-51.9,"③ 條件二成立(轉出後 9 欄曾全 BUY)","股票 66%・現金 34%",-6.9,-49.9],["09/02/06",4471,-51.9,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",-6.9,-49.9]],"end":null},{"x":"11/03/16","h":9145,"ev":[["11/03/16",8325,-9.0,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["11/04/06",8852,-3.2,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","反1 39%・中華 21%・現金 41%",-0.8,6.3],["11/06/20",8531,-6.7,"跌破年線:中華電全部換成反1","反1 60%・現金 40%",0.7,2.5],["11/08/08",7553,-17.4,"反1 碰到跌幅 −15%:賣掉 1/3","反1 42%・現金 58%",8.0,-9.3],["11/08/08",7553,-17.4,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 37%・現金 51%",8.0,-9.3],["11/08/09",7493,-18.1,"② 第 2 批:跌到 −20%,買股票","股票 27%・反1 31%・現金 42%",8.2,-10.0],["11/08/29",7578,-17.1,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 27%・現金 73%",8.1,-9.0],["11/10/13",7428,-18.8,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 51%・現金 49%",7.6,-10.8],["11/11/23",6806,-25.6,"② 第 3 批:跌到 −25%,買股票","股票 64%・現金 36%",3.0,-18.2],["11/11/23",6806,-25.6,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 82%・現金 18%",3.0,-18.2],["12/02/29",8121,-10.4,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 92%・現金 8%",19.4,-2.4],["12/02/29",8121,-10.4,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",19.4,-2.4],["12/04/05",7640,-15.7,"保險 B:全部買回後跌破 MA220−1% 且年線下彎 → 全部賣出","現金 100%",12.3,-8.2],["12/08/13",7436,-8.7,"保險 B 買回:連 3 天站回年線 → 全部買回","股票 100%",12.7,-10.7]],"end":null},{"x":"14/08/13","h":9569,"ev":[["14/08/13",9231,-3.5,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["14/10/13",8711,-9.0,"跌破年線:中華電全部換成反1,再從現金加 1/5","反1 61%・現金 39%",1.1,-5.6],["14/11/27",9165,-4.2,"③ 條件一成立(站上 MA220+2% 且費半在年線上):買 ③ 的 1/3,反1 全部平倉","股票 33%・現金 67%",-2.0,-0.7],["15/02/09",9422,-1.5,"③ 條件二成立(轉出後 9 欄曾全 BUY)","股票 67%・現金 33%",-0.9,2.1],["15/02/09",9422,-1.5,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",-0.9,2.1]],"end":null},{"x":"15/06/08","h":9973,"ev":[["15/06/08",9368,-6.1,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["15/06/09",9192,-7.8,"跌破年線:中華電全部換成反1,再從現金加 1/5","反1 60%・現金 40%",0.3,-1.9],["15/08/04",8511,-14.7,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 54%・現金 34%",4.9,-9.2],["15/08/06",8450,-15.3,"反1 碰到跌幅 −15%:賣掉 1/3","股票 12%・反1 36%・現金 52%",5.3,-9.8],["15/08/20",8030,-19.5,"② 第 2 批:跌到 −20%,買股票","股票 26%・反1 31%・現金 42%",6.6,-14.3],["15/08/24",7410,-25.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 24%・現金 76%",7.2,-20.9],["15/08/24",7410,-25.7,"② 第 3 批:跌到 −25%,買股票","股票 39%・現金 61%",7.2,-20.9],["15/08/24",7410,-25.7,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 57%・現金 43%",7.2,-20.9],["15/08/31",8175,-18.0,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 73%・現金 27%",13.5,-12.7],["16/03/18",8811,-11.7,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 87%・現金 13%",20.1,-6.0],["16/03/18",8811,-11.7,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",20.1,-6.0],["16/04/29",8378,-16.0,"保險 B:全部買回後跌破 MA220−1% 且年線下彎 → 全部賣出","現金 100%",14.2,-10.6],["16/05/27",8464,-12.9,"保險 B 買回:連 3 天站回年線 → 全部買回","股票 100%",14.3,-9.7]],"end":null},{"x":"17/08/17","h":10579,"ev":[["17/08/17",10369,-2.0,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["18/01/08",10916,0.0,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","反1 39%・中華 21%・現金 40%",-0.1,5.3],["18/02/06",10404,-7.5,"跌破年線:中華電全部換成反1","反1 60%・現金 40%",1.6,0.3],["18/10/25",9521,-15.4,"反1 碰到跌幅 −15%:賣掉 1/3","反1 41%・現金 59%",6.5,-8.2],["18/10/25",9521,-15.4,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 36%・現金 52%",6.5,-8.2],["19/01/08",9564,-15.0,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 12%・現金 88%",6.3,-7.8],["19/03/22",10639,-5.4,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 42%・現金 58%",7.9,2.6],["19/03/22",10639,-5.4,"③ 條件二成立(轉出後 9 欄曾全 BUY)","股票 71%・現金 29%",7.9,2.6],["19/03/22",10639,-5.4,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",7.9,2.6]],"end":null},{"x":"20/02/27","h":12180,"ev":[["20/02/27",11292,-7.3,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["20/03/09",10978,-9.9,"跌破年線:中華電全部換成反1,再從現金加 1/5","反1 60%・現金 40%",0.4,-2.8],["20/03/13",10129,-16.8,"反1 碰到跌幅 −15%:賣掉 1/3","反1 41%・現金 59%",5.3,-10.3],["20/03/13",10129,-16.8,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 36%・現金 52%",5.3,-10.3],["20/03/13",10129,-16.8,"② 第 2 批:跌到 −20%,買股票","股票 27%・反1 30%・現金 43%",5.3,-10.3],["20/03/19",8681,-28.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 23%・現金 77%",6.4,-23.1],["20/03/19",8681,-28.7,"② 第 3 批:跌到 −25%,買股票","股票 38%・現金 62%",6.4,-23.1],["20/03/19",8681,-28.7,"② 第 4 批:跌到 −30%,買股票","股票 56%・現金 44%",6.4,-23.1],["20/04/07",9996,-17.9,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 73%・現金 27%",15.4,-11.5],["20/06/03",11320,-7.1,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 88%・現金 12%",26.6,0.2],["20/06/03",11320,-7.1,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",26.6,0.2]],"end":null},{"x":"21/05/04","h":17596,"ev":[["21/05/04",16934,-3.8,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["21/07/05",17919,0.0,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","反1 39%・中華 21%・現金 41%",-0.7,5.8],["21/10/13",16348,-9.4,"跌破年線:中華電全部換成反1","反1 61%・現金 39%",2.8,-3.5],["22/05/10",16062,-13.3,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 53%・現金 35%",3.3,-5.1],["22/05/12",15617,-15.7,"反1 碰到跌幅 −15%:賣掉 1/3","股票 12%・反1 36%・現金 52%",4.5,-7.8],["22/07/01",14343,-22.6,"② 第 2 批:跌到 −20%,買股票","股票 25%・反1 32%・現金 43%",6.6,-15.3],["22/07/13",14325,-22.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 25%・現金 75%",6.5,-15.4],["22/07/29",15000,-19.0,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 51%・現金 49%",7.9,-11.4],["22/09/26",13778,-25.6,"② 第 3 批:跌到 −25%,買股票","股票 64%・現金 36%",3.5,-18.6],["22/09/26",13778,-25.6,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 82%・現金 18%",3.5,-18.6],["23/01/30",15494,-16.4,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 92%・現金 8%",14.1,-8.5],["23/01/30",15494,-16.4,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",14.1,-8.5]],"end":null},{"x":"24/07/26","h":24390,"ev":[["24/07/26",22119,-9.3,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["24/08/05",19831,-18.7,"反1 碰到跌幅 −15%:賣掉 1/3","反1 14%・中華 19%・現金 66%",1.6,-10.3],["24/08/05",19831,-18.7,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 13%・中華 17%・現金 58%",1.6,-10.3],["24/10/15",23292,-4.5,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","股票 14%・反1 31%・中華 18%・現金 38%",2.7,5.3],["25/03/11",22071,-9.5,"跌破年線:中華電全部換成反1","股票 13%・反1 49%・現金 38%",3.7,-0.2],["25/04/07",19232,-21.1,"② 第 2 批:跌到 −20%,買股票","股票 26%・反1 44%・現金 30%",8.7,-13.1],["25/04/08",18460,-24.3,"② 第 3 批:跌到 −25%,買股票","股票 40%・反1 37%・現金 24%",9.5,-16.5],["25/04/09",17392,-28.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 37%・現金 63%",9.4,-21.4],["25/04/09",17392,-28.7,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 55%・現金 45%",9.4,-21.4],["25/04/25",19873,-18.5,"③ 條件三成立(止跌燈 ≥3 盞):買 ③ 的 1/3","股票 72%・現金 28%",18.0,-10.2],["25/07/03",22713,-6.9,"③ 條件一成立(站上 MA220+2% 且費半在年線上):反1 全部平倉","股票 88%・現金 12%",30.3,2.7],["25/07/03",22713,-6.9,"③ 任兩個條件成立:全部買回(② 沒買完的一起補)","股票 100%",30.3,2.7]],"end":null},{"x":"26/07/09","h":47742,"ev":[["26/07/09",45355,-5.0,"① 6/6 轉出:股票全賣,換成反1 1/5、中華電 1/5、現金 3/5","反1 20%・中華 20%・現金 60%",0.0,0.0],["26/07/29",40039,-16.1,"反1 碰到跌幅 −15%:賣掉 1/3","反1 15%・中華 19%・現金 66%",1.9,-11.7],["26/07/29",40039,-16.1,"② 第 1 批:跌到 −15%,買股票","股票 12%・反1 13%・中華 17%・現金 58%",1.9,-11.7],["26/09/21",47719,0.0,"從轉出價續漲 +5%:反1 加碼 1/5(用現金)","股票 14%・反1 31%・中華 18%・現金 38%",3.1,5.2],["26/11/06",39702,-20.3,"跌破年線:中華電全部換成反1","股票 11%・反1 52%・現金 37%",6.0,-12.5],["26/11/06",39702,-20.3,"② 第 2 批:跌到 −20%,買股票","股票 26%・反1 43%・現金 31%",6.0,-12.5],["26/11/20",36033,-27.7,"反1 剩下全部賣掉(跌超過 −25%,或 −15~−25% 間站上 MA10)","股票 24%・現金 76%",7.3,-20.6],["26/11/20",36033,-27.7,"② 第 3 批:跌到 −25%,買股票","股票 39%・現金 61%",7.3,-20.6],["26/11/20",36033,-27.7,"② 第 4 批:跌幅超過 25% 且融資比值 ≥1.0,−30% 那批提早買","股票 57%・現金 43%",7.3,-20.6],["26/12/16",36867,-26.0,"目前(進行中)","—",8.7,-18.7]],"end":"26/12/16"}]'''   # 每次 6/6 出場後的逐步過程(2026-12 回測):[日期, 指數, 距一年高點%, 動作, 之後配置, 照規則累計%, 持有累計%]


CYC_JS = '<style>.cyx{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:5px;padding:1px 6px;font:inherit;font-weight:700;cursor:pointer}.cyx:hover{background:#1a5fb4;color:#fff}#cyzm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:none;align-items:center;justify-content:center}#cyzm .cyzb{background:var(--bg);color:var(--txt);width:min(980px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:14px;line-height:1.45}#cyzm table{border-collapse:collapse;width:100%;margin-top:6px}#cyzm th,#cyzm td{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}#cyzm th{font-size:12px;color:var(--mut)}#cyzm td.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}#cyzm tr.k td{background:var(--yl)}#cyzm .cyzx{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}#cyzm .cyl{display:none}#cyzm .cyi{border-bottom:1px solid var(--line);padding:6px 2px}#cyzm .cyi.k{background:var(--yl)}@media(max-width:640px){#cyzm .cyzb{font-size:13px;padding:10px}#cyzm table{display:none}#cyzm .cyl{display:block}}</style><script>(function(){if(window.CYinit)return;window.CYinit=1;\nfunction D(){try{return JSON.parse(document.getElementById(\'cylog\').textContent)}catch(e){return []}}\nfunction p(v){return \'<span style="color:\'+(v>0.05?\'#d9534f\':(v<-0.05?\'#2e9e5b\':\'var(--txt)\'))+\'">\'+(v>0?\'+\':\'\')+v.toFixed(1)+\'%</span>\'}\nfunction y(t){return \'20\'+t}\nfunction open_(x){var c=D().filter(function(q){return q.x===x})[0];if(!c)return;var m=document.getElementById(\'cyzm\');\nif(!m){m=document.createElement(\'div\');m.id=\'cyzm\';document.body.appendChild(m);m.addEventListener(\'click\',function(e){if(e.target===m||e.target.classList.contains(\'cyzx\'))m.style.display=\'none\'});document.addEventListener(\'keydown\',function(e){if(e.key===\'Escape\')m.style.display=\'none\'})}\nvar h=\'<div class=cyzb><button class=cyzx>✕</button><b style="font-size:16px">📋 \'+y(c.x)+\' 6/6 出場後的過程</b>\'\n+\'<div style="color:var(--mut);font-size:12px;margin-top:3px">轉出前一年最高收盤 \'+c.h.toLocaleString()+\';照規則 / 一直持有 = 從出場日起算的累計報酬\'+(c.end?\';進行中,算到 \'+y(c.end):\';列到下一次 6/6 出場前(含保險 B)\')+\'</div>\'\n+\'<table><tr><th>日期</th><th style="text-align:right">指數<br>(距高點)</th><th>動作</th><th>之後的配置</th><th style="text-align:right">照規則</th><th style="text-align:right">一直<br>持有</th></tr>\';\nc.ev.forEach(function(r){var k=/^①|全部買回|停損|保險 B|目前/.test(r[3]);h+=\'<tr\'+(k?\' class=k\':\'\')+\'><td class=n>\'+y(r[0])+\'</td><td class=n>\'+r[1].toLocaleString()+\'<br><small>\'+(r[2]>0?\'+\':\'\')+r[2].toFixed(1)+\'%</small></td><td>\'+r[3]+\'</td><td style="font-size:12px">\'+r[4]+\'</td><td class=n>\'+p(r[5])+\'</td><td class=n>\'+p(r[6])+\'</td></tr>\'});\nh+=\'</table><div class=cyl>\';c.ev.forEach(function(r){var k=/^①|全部買回|停損|保險 B|目前/.test(r[3]);h+=\'<div class="cyi\'+(k?\' k\':\'\')+\'"><div><b>\'+y(r[0])+\'</b> \'+r[1].toLocaleString()+\' <small>(\'+(r[2]>0?\'+\':\'\')+r[2].toFixed(1)+\'%)</small><span style="float:right">照規則 \'+p(r[5])+\'・持有 \'+p(r[6])+\'</span></div><div>\'+r[3]+\'</div><div style="font-size:11.5px;color:var(--mut)">\'+r[4]+\'</div></div>\'});h+=\'</div><div style="font-size:11.5px;color:var(--mut);margin-top:6px">依目前規則回測(反1 1/5、中華電 1/5、現金 3/5;② 用 6 成;③ 兩條件各買一半;④ 停損 15%;保險 B)。反1 以每日 −1 倍、中華電以 0.25 倍大盤 +6%/年模擬,不含股息、手續費;配置為當天收盤後的比例;日期為回測訊號,可能與實際差 1~2 天。以上是歷史回測,不是投資建議。</div></div>\';\nm.innerHTML=h;m.style.display=\'flex\';m.querySelector(\'.cyzb\').scrollTop=0}\ndocument.addEventListener(\'click\',function(e){var b=e.target.closest&&e.target.closest(\'.cyx\');if(b)open_(b.dataset.x)})})();</script>\n'


def cyc_full_html():
    def cl(v): return "#d9534f" if v > 0.05 else ("#2e9e5b" if v < -0.05 else "var(--txt)")
    def pc(v, b=False): return f"<td style='color:{cl(v)}{';font-weight:700' if b else ''}'>{v:+.1f}%</td>"
    rows = "".join(f"<tr{' class=now' if b_ == '進行中' else ''}><td><button type=button class=cyx data-x='{a}' title='看這次 6/6 的完整過程'>{a}</button></td><td>{b_}<br><small style='color:var(--mut)'>{n} 天{'・停損 ' + str(st) + ' 次' if st else ''}</small></td>"
                   f"{pc(x)}{pc(h)}{pc(e, True)}{pc(c)}</tr>" for a, b_, n, x, h, e, c, st in CYC_FULL)
    done = [r for r in CYC_FULL if r[1] != "進行中"]; n = len(done); m = lambda k: sum(r[k] for r in done) / n
    win = sum(r[5] > 0 for r in done)
    rows += f"<tr class=sxs><td colspan=2>平均(已結束 {n} 次)</td>{pc(m(3))}{pc(m(4))}{pc(m(5), True)}{pc(m(6))}</tr>"
    return (f"<details class=sxd><summary><span class=sxo>▼ 整體績效</span><span class=sxc>▲ 收合整體</span>(vs 持有)</summary>"
            + eq_curve_html() + "<!--YRV-->" +
            "<script type=application/json id=cylog>" + CYC_LOG.replace("</", "<\\/") + "</script>"
            "<div style='overflow-x:auto'><table class=rt style='width:100%;margin-top:4px'><tr><th>出場 <small style='font-weight:400'>(點日期)</small></th><th>全部買回</th><th>照規則</th><th>一直<br>持有</th><th>超額</th><th>反1+<br>中華電</th></tr>"
            + rows + "</table></div>" + CYC_JS +
            f"<small style='color:var(--mut);display:block;margin-top:4px'>{win}/{n} 次贏過一直持有。照規則 = 從 6/6 出場到 ③ 全部買回,整體資產(① 反1、中華電、現金 + ② 跌幅分批買回的股票 + ③ + ④ 停損)的漲跌;"
            "一直持有 = 同期加權指數;超額 = 兩者相減;反1+中華電 = 和「轉出時全放現金、不買反1 與中華電」相比多賺的部分。"
            "2026/12 版配置(反1 1/5、中華電 1/5、現金 3/5、加碼 1/5,破年線補到 3/5)、② 用 6 成、出場日為回測訊號(與上表可能差 1～2 天);反1 以加權每日 −1 倍模擬、中華電以 0.25 倍大盤 +6%/年模擬;不含股息、手續費、稅。"
            "進行中那列算到 2026-12-16。點出場日期可看那一次的完整過程。2026-12 回測。</small></details>")


CZ_JS = ("<style>.czbtn{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;margin-left:4px}.czbtn:hover{background:#1a5fb4;color:#fff}"
         "#czm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
         "#czm .czb{background:var(--bg);color:var(--txt);width:min(1400px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35)}"
         "#czm .czh{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px}#czm .czx{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
         "#czm .czw{position:relative}.sxb .sxr{display:none}#czm svg{width:100%!important;max-width:none!important;height:auto;max-height:82vh;display:block}</style>"
         "<script>(function(){if(window.CZinit)return;window.CZinit=1;"
         "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.czbtn');if(!b)return;var eqc=b.closest('.eqzc');var card=eqc||b.closest('.altc,.pyb,.altb');var sv=card&&(eqc?(eqc.querySelector('svg.czbig[data-hv]')||eqc.querySelector('svg[data-hv]')):card.querySelector('svg[data-hv]:not(.czbig)'));if(!sv)return;"
         "var m=document.getElementById('czm');if(!m){m=document.createElement('div');m.id='czm';document.body.appendChild(m);m.addEventListener('click',function(ev){if(ev.target===m||ev.target.classList.contains('czx'))m.style.display='none'});document.addEventListener('keydown',function(ev){if(ev.key==='Escape')m.style.display='none'})}"
         "var t=b.dataset.t?{textContent:b.dataset.t}:(card.querySelector('.pyh b')||card.querySelector('b'));var leg=card.querySelector('.pyh small,.czleg');"
         "m.innerHTML='<div class=czb><div class=czh><div><b style=\\'font-size:16px\\'>'+(t?t.textContent:'')+'</b> <small>'+(leg?leg.innerHTML.replace(/<button[^>]*>.*?<\\/button>/,''):'')+'</small></div><button class=czx>✕</button></div><div class=czw></div><div style=\\'font-size:11.5px;color:var(--mut);margin-top:4px\\'>滑鼠移到圖上(手機用手指點)看數值;按 ✕、空白處或 Esc 關閉</div></div>';"
         "var c=sv.cloneNode(true);c.removeAttribute('style');"
         "m.querySelector('.czw').appendChild(c);m.style.display='flex';if(window.hvBind)window.hvBind(c)})})();</script>")


SIX_WHY = {"00/05": "科技泡沫破裂・911", "04/05": "319 槍擊後政局動盪・中國宏觀調控", "07/09": "次貸風暴・金融海嘯",
           "11/03": "日本 311・歐債危機・美債降評", "14/08": "美 QE 退場・油價崩跌", "15/06": "中國股災・人民幣貶值",
           "17/08": "美中貿易戰", "20/02": "新冠疫情", "21/05": "本土疫情・Fed 升息・俄烏戰爭",
           "24/07": "日圓套利平倉・川普對等關稅", "26/07": "AI 信心潰散・輝達人事風暴・外資大賣"}     # 每次 6/6 出場後下跌的主因(簡述)


def six_why(d):
    """依出場年月找下跌原因;網站實際出場日和回測可能差幾天(例如 20/02 vs 20/03),前後 1 個月內都算"""
    d = pd.Timestamp(d)
    for k in (0, -1, 1):
        w = SIX_WHY.get(f"{d + pd.DateOffset(months=k):%y/%m}")
        if w: return w
    return ""


def six_exit_html(m, exits, years=20, W=320, H=225):
    """近 20 年 6/6 出場點 + 台股走勢(對數刻度):每次出場標在圖上方,並算出場收盤 → 之後最低點(盤中最低,到下次 6/6 出場或今天)的跌幅"""
    c = m["台股收盤價"].astype(float); lw = m["最低價"].astype(float); hh_all = m["最高價"].astype(float)
    c.index = lw.index = hh_all.index = pd.to_datetime(m.index)
    try:   # 2003-12 以前的加權指數(Yahoo,整數點)接在前面,讓 2000 年股災起的出場也能畫、能算
        pre = pd.read_csv(PRE_CSV, parse_dates=["Date"]).set_index("Date").sort_index()
        pre = pre[pre.index < c.index[0]]
        if len(pre):
            c = pd.concat([pre["Close"].astype(float), c]); lw = pd.concat([pre["Low"].astype(float), lw]); hh_all = pd.concat([pre["High"].astype(float), hh_all])
    except Exception as e:
        print("2003 年前指數讀取失敗", e)
    t0 = min(c.index[-1] - pd.DateOffset(years=years), min(pd.Timestamp(d) for d in exits) - pd.DateOffset(years=1))
    c, lw = c[c.index >= t0].dropna(), lw[lw.index >= t0]
    ex = sorted(pd.Timestamp(d) for d in exits if pd.Timestamp(d) >= c.index[0])
    if len(c) < 500 or not ex:
        return ""
    ev = []
    for k, d in enumerate(ex):
        end = ex[k + 1] if k + 1 < len(ex) else c.index[-1] + pd.Timedelta(days=1)
        w = lw[(lw.index >= d) & (lw.index < end)].dropna()
        if w.empty: continue
        ld = w.idxmin(); p0 = float(c[c.index >= d].iloc[0]); d = c.index[c.index >= d][0]
        # 這一波的盤中最高點:上一波最低點之後(第一波往前看一年)到這一波最低點之間的最高價 → 波段高點到低點的跌幅
        st_ = ev[-1]["ld"] if ev else d - pd.DateOffset(years=1)
        hw = hh_all[(hh_all.index > st_) & (hh_all.index <= ld)].dropna()
        hd_, hv_ = (hw.idxmax(), float(hw.max())) if len(hw) else (d, p0)
        ev.append(dict(d=d, p0=p0, ld=ld, lo=float(w.min()), dd=float(w.min()) / p0 - 1, n=int(c.index.get_indexer([ld])[0] - c.index.get_indexer([d])[0]),
                       live=k + 1 == len(ex), hd=hd_, hv=hv_, ddh=float(w.min()) / hv_ - 1))
    for e in ev:                                           # 這一段 6/6 的績效(CYC_FULL:出場 → ③ 全部買回,照規則 / 一直持有 / 超額)
        _cf = [r for r in CYC_FULL if abs((pd.Timestamp("20" + r[0].replace("/", "-")) - e["d"]).days) <= 25]
        e["cf"] = _cf[0] if _cf else None
    try:                                                   # 大盤本益比(月底,2005/9 起):每一波「上一波低點 → 這次出場」期間的最高值
        _pe = pd.read_csv("data/mkt_pe.csv", parse_dates=["date"]).set_index("date")["pe"].astype(float)
    except Exception as _e:
        print("大盤本益比讀取失敗", _e); _pe = pd.Series(dtype=float)
    for k, e in enumerate(ev):
        st_ = ev[k - 1]["ld"] if k else e["d"] - pd.DateOffset(years=1)
        w = _pe[(_pe.index > st_) & (_pe.index <= e["d"] + pd.offsets.MonthEnd(0))] if len(_pe) and st_ >= _pe.index[0] - pd.DateOffset(months=3) else pd.Series(dtype=float)
        e["pe"], e["ped"] = (float(w.max()), w.idxmax()) if len(w) else (None, None)
    wk = c.resample("W").last().dropna()
    L, R, T, B = 34, 8, 54, 18
    pw, ph = W - L - R, H - T - B
    lo, hi = np.log(float(lw.min()) * .95), np.log(float(c.max()) * 1.04)
    t_a, t_b = c.index[0].value, c.index[-1].value
    x = lambda d: L + (pd.Timestamp(d).value - t_a) / (t_b - t_a) * pw
    y = lambda v: T + (hi - np.log(v)) / (hi - lo) * ph
    _lab = []
    _pk = wk.cummax()
    for k_, (d_, v_) in enumerate(wk.items()):
        t_ = f"{d_:%Y/%m/%d} 週\n收盤 {v_:,.0f}(距前高 {v_ / float(_pk.iloc[k_]) - 1:+.1%})"
        w0 = d_ - pd.Timedelta(days=6)
        for e in ev:
            if w0 <= e["d"] <= d_: t_ += f"\n▼ 6/6 出場 {e['d']:%m/%d} 收 {e['p0']:,.0f}"
            if w0 <= e["ld"] <= d_: t_ += f"\n● 之後最低 {e['ld']:%m/%d} {e['lo']:,.0f}({e['dd']:+.1%})"
            if e.get("cf") and w0 <= e["d"] <= d_:
                _r = e["cf"]; t_ += f"\n這段 6/6 → {'買回 ' + _r[1] if _r[1] != '進行中' else '進行中'}:照規則 {_r[3]:+.1f}%・一直持有 {_r[4]:+.1f}%・超額 {_r[5]:+.1f}%"
        _lab.append(t_)
    o = [f"<svg{hv(x(wk.index[0]), x(wk.index[-1]), W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px' font-size='9'>"]
    for v in (5000, 10000, 20000, 30000, 40000, 50000):
        if lo < np.log(v) < hi:
            o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line,#e5e5e5)' stroke-width='.6'/>"
                     f"<text x='{L - 3}' y='{y(v) + 3:.1f}' text-anchor='end' fill='#999'>{v // 1000}k</text>")
    for yr in range(c.index[0].year + 1, c.index[-1].year + 1):
        if yr % 5 == 0:
            xx = x(pd.Timestamp(yr, 1, 1))
            o.append(f"<text x='{xx:.1f}' y='{H - 4}' text-anchor='middle' fill='#999'>{yr}</text>")
    o.append("<polyline points='" + " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in wk.items()) + "' fill='none' stroke='#1565c0' stroke-width='1.1'/>")
    _pf = []
    _OFF = sorted(((dx_, dy_) for dx_ in range(-66, 67, 6) for dy_ in range(-22, 96, 4) if abs(dx_) >= 18 or dy_ >= 7),
                  key=lambda t: (t[0] ** 2 + (t[1] - 8) ** 2 * .7) ** .5 + (25 if t[1] < 0 else 0))   # 績效標籤候選位置:由近到遠,優先放綠點下方
    _wcol = [(x(e_["d"]) + 1, 47 + len(six_why(e_["d"]).replace(' ', '')) * 5.7) for e_ in ev if six_why(e_["d"])]
    for k, e in enumerate(ev):
        xe, ye, xl, yl = x(e["d"]), y(e["p0"]), x(e["ld"]), y(e["lo"])
        ty = 19 if k % 2 == 0 else 33                     # 標籤上下兩排交錯,避免相鄰重疊
        col = "#e67e22" if e["live"] else "#d9534f"
        o.append(f"<line x1='{xe:.1f}' x2='{xe:.1f}' y1='{ty + 3 + (0 if k % 2 == 0 else 9)}' y2='{ye - 7:.1f}' stroke='{col}' stroke-width='.7' stroke-dasharray='2 2'/>"
                 f"<line x1='{xe:.1f}' y1='{ye:.1f}' x2='{xl:.1f}' y2='{yl:.1f}' stroke='#2e9e5b' stroke-width='.9' opacity='.8'/>"
                 f"<path d='M{xe - 3.5:.1f},{ye - 6:.1f} L{xe + 3.5:.1f},{ye - 6:.1f} L{xe:.1f},{ye - .5:.1f}Z' fill='{col}'><title>6/6 出場 {e['d']:%Y/%m/%d} 收盤 {e['p0']:,.0f}</title></path>"
                 f"<circle cx='{xl:.1f}' cy='{yl:.1f}' r='2.3' fill='#2e9e5b'><title>最低 {e['ld']:%Y/%m/%d} {e['lo']:,.0f}({e['dd']:+.1%})</title></circle>"
                 f"<text x='{min(max(xe, L + 12), W - 14):.1f}' y='{ty}' text-anchor='middle' fill='{col}' font-weight='700'>{e['dd']:.0%}</text>"
                 f"<text x='{min(max(xe, L + 12), W - 14):.1f}' y='{ty - 10 if k % 2 == 0 else ty + 9}' text-anchor='middle' fill='#888' font-size='7.5'>{e['d']:%y/%m}</text>")
        if e.get("pe"):                                   # 這一波最高本益比:標在波段高點上方
            xh, yh = x(e["hd"]), y(e["hv"])                  # 本益比標在圖底部一排(避開 K 線與直寫原因),細虛線連到波段高點;太近的上下錯開
            _alt = bool(k and ev[k - 1].get("pe") and abs(xh - x(ev[k - 1]["hd"])) < 24 and not ev[k - 1].get("_lo"))
            e["_lo"] = _alt
            yb = T + ph - 3 - (9 if _alt else 0)
            o.append(f"<line x1='{xh:.1f}' x2='{xh:.1f}' y1='{yh + 2:.1f}' y2='{yb - 7:.1f}' stroke='#6c3fb0' stroke-width='.5' stroke-dasharray='1 2' opacity='.55'/>"
                     f"<text x='{min(max(xh, L + 10), W - 12):.1f}' y='{yb:.1f}' text-anchor='middle' font-size='6.8' font-weight='700' fill='#6c3fb0' "
                     f"stroke='var(--bg,#fff)' stroke-width='1.8' paint-order='stroke'>{e['pe']:.1f}倍<title>這一波最高本益比 {e['pe']:.1f} 倍({e['ped']:%Y/%m} 月底)</title></text>")
        if e.get("cf"):                                   # 這段績效:標在之後最低點旁(小卡片隱藏,放大圖才顯示);和其他績效標籤、本益比列避開
            _r = e["cf"]; _c1 = "#c0392b" if _r[3] >= 0 else "#1e8449"
            _bw, _bh = 30, 12
            _cands = [(xl + dx_, yl + dy_) for dx_, dy_ in _OFF]
            _pos = None
            for _cx, _cy in _cands:
                _cx = min(max(_cx, L + 16), W - 16)
                if _cy + _bh - 7 > T + ph - 12 or _cy - 6 < T: continue          # 不壓到底部本益比列、年份
                if any(abs(_cx - a_) < _bw and abs(_cy - b_) < _bh + 1 for a_, b_ in _pf): continue
                if any(x0_ - _bw / 2 - 1 < _cx < x0_ + 7 + _bw / 2 and _cy - 6 < y1_ for x0_, y1_ in _wcol): continue   # 避開直寫的下跌原因
                _pos = (_cx, _cy); break
            if _pos is None: _pos = (min(max(xl + 19, L + 16), W - 16), yl - 10)
            _pf.append(_pos); _xx, _yy = _pos
            if abs(_xx - xl) > 4 or _yy - yl > 9:                # 標籤離綠點較遠時拉一條細線,看得出是哪一段
                o.append(f"<line class=sxr x1='{xl:.1f}' y1='{yl:.1f}' x2='{_xx:.1f}' y2='{_yy - 5.5 if _yy > yl else _yy + 7:.1f}' stroke='{_c1}' stroke-width='.4' stroke-dasharray='1 1' opacity='.8'/>")
            o.append(f"<text class=sxr x='{_xx:.1f}' y='{_yy:.1f}' text-anchor='middle' font-size='5.4' font-weight='700' fill='{_c1}' stroke='var(--bg,#fff)' stroke-width='1.8' paint-order='stroke'>規則 {_r[3]:+.0f}%</text>"
                     f"<text class=sxr x='{_xx:.1f}' y='{_yy + 6:.1f}' text-anchor='middle' font-size='5' fill='#555' stroke='var(--bg,#fff)' stroke-width='1.8' paint-order='stroke'>"
                     + (f"持有 {_r[4]:+.0f}%・進行中" if _r[1] == "進行中" else f"持有 {_r[4]:+.0f}%") + "</text>")
        _why = six_why(e['d'])
        if _why:                                          # 下跌原因:沿出場虛線直寫(小卡片隱藏,放大圖才顯示)
            _ys = 47                                        # 從第二排標籤下方開始寫,避免壓到相鄰標籤
            o.append(f"<text class=sxr x='{xe + 3.6:.1f}' y='{_ys:.1f}' style='writing-mode:vertical-rl;text-orientation:upright' font-size='5.6' fill='{col}' "
                     f"stroke='var(--bg)' stroke-width='1.6' paint-order='stroke' font-weight='700'>{_why.replace(' ', '')}</text>")
    o.append("</svg>")
    rows = "".join(f"<tr{' class=now' if e['live'] else ''}><td>{e['d']:%y/%m/%d}<br><small style='color:var(--mut)'>{six_why(e['d'])}</small></td><td>{e['p0']:,.0f}</td><td>{e['ld']:%y/%m/%d}<br><small>{e['lo']:,.0f}・{e['n']} 日</small></td>"
                   f"<td style='color:#2e9e5b;font-weight:700'>{e['dd']:+.1%}{'<br><small>進行中</small>' if e['live'] else ''}</td>"
                   f"<td style='color:#c0392b;font-weight:700'>{e['ddh']:+.1%}<br><small style='font-weight:400;color:var(--mut)'>高 {e['hv']:,.0f}<br>{e['hd']:%y/%m/%d}</small></td>"
                   f"<td style='color:#6c3fb0;font-weight:700'>{(e['ddh'] - e['dd']) * 100:+.1f}%</td>"
                   + (f"<td style='color:#6c3fb0;font-weight:700'>{e['pe']:.1f}<br><small style='font-weight:400;color:var(--mut)'>{e['ped']:%y/%m}</small></td>" if e.get("pe") else "<td style='color:var(--mut)'>—</td>")
                   + (f"<td style='font-weight:700;color:{'#c0392b' if e['cf'][3] >= 0 else '#1e8449'}'>{e['cf'][3]:+.1f}%<br><small style='font-weight:400;color:var(--mut)'>持有 {e['cf'][4]:+.1f}%</small></td>" if e.get("cf") else "<td style='color:var(--mut)'>—</td>")
                   + "</tr>" for e in ev)
    done = [e["dd"] for e in ev if not e["live"]]
    _fin = [e for e in ev if not e["live"]]
    if len(_fin) >= 2:
        _cols = [np.array([e["dd"] for e in _fin]) * 100, np.array([e["ddh"] for e in _fin]) * 100,
                 np.array([e["ddh"] - e["dd"] for e in _fin]) * 100]
        def _st(nm, f, sign=True):
            cells = "".join(f"<td>{f(c):+.1f}%</td>" if sign else f"<td>{f(c):.1f}%</td>" for c in _cols)
            _p = [e["pe"] for e in _fin if e.get("pe")]
            pc = (f"<td>{f(np.array(_p)):.1f}</td>" if len(_p) >= 2 else "<td>—</td>")
            _q = [e["cf"][3] for e in _fin if e.get("cf")]
            qc = (f"<td>{f(np.array(_q)):+.1f}%</td>" if len(_q) >= 2 and sign else f"<td>{f(np.array(_q)):.1f}%</td>" if len(_q) >= 2 else "<td>—</td>")
            return f"<tr class=sxs><td colspan=3>{nm}{f'<small>(已結束 {len(_fin)} 次)</small>' if nm == '平均值' else ''}</td>{cells}{pc}{qc}</tr>"
        rows += (_st("平均值", np.mean) + _st("中位數", np.median) + _st("標準差", lambda c: np.std(c, ddof=1), False))
    doneh = [e["ddh"] for e in ev if not e["live"]]
    avg = (f"已結束 {len(done)} 次平均 {sum(done) / len(done):+.1%}、最深 {min(done):+.1%}、最淺 {max(done):+.1%};"
           f"波段高→低平均 {sum(doneh) / len(doneh):+.1%}、最深 {min(doneh):+.1%}、最淺 {max(doneh):+.1%}。") if done else ""
    return ("<div class='pyb sxb' style='position:relative'><button type=button class=czbtn title='放大走勢圖' style='position:absolute;top:5px;right:6px;margin:0'>🔍 放大</button><div class=pyh style='padding-right:66px'><b>📉 2000 年以來 6/6 出場點</b><small><span style='color:#d9534f'>▼ 出場</span> <span style='color:#2e9e5b'>● 之後最低</span> <span style='color:#6c3fb0'>倍 = 該波最高本益比</span></small></div>"
            + "".join(o)
            + f"<details class=sxd><summary><span class=sxo>▼ 展開明細</span><span class=sxc>▲ 收合明細</span>({len(ev)} 次)</summary>"
            + "<div style='overflow-x:auto'><table class=rt style='width:100%;margin-top:4px'><tr><th>出場日</th><th>出場<br>收盤</th><th>之後最低點</th><th>跌幅</th><th title='這一波盤中最高點 → 之後盤中最低點'>波段<br>高→低</th><th title='波段高→低 − 跌幅(百分點):出場前已從高點回落、或出場後續漲的部分'>相差</th><th title='上一波低點 → 這次 6/6 出場期間,大盤月底本益比最高值(2005/9 起)'>最高<br>本益比</th><th title='這段 6/6 從出場到 ③ 全部買回:照規則整體資產漲跌 vs 同期一直持有加權(和上方「規則 vs 一直持有」明細表相同)'>這段<br>績效</th></tr>" + rows + "</table></div>"
            + f"<small style='color:var(--mut);display:block;margin-top:4px'>跌幅 = 出場日收盤 → 之後盤中最低價(算到下一次 6/6 出場;最近一次算到今天)。波段高→低 = 上一波低點之後的盤中最高價 → 這一波盤中最低價(整個循環的最大跌幅)。相差 = 波段高→低 − 跌幅(百分點),代表 6/6 出場時離波段高點、或出場後續漲多出來的跌幅。這段績效 = 出場 → ③ 全部買回期間,照規則整體資產漲跌(下方小字 = 同期一直持有加權);放大圖標在綠點下方。{avg}"
            "圖為週收盤、對數刻度,上方數字為該次出場後最大跌幅。紫色「倍」= 這一波(上一波低點 → 這次出場)大盤月底本益比最高值,標在圖下方、虛線連到波段高點;本益比為自算(Σ市值 ÷ Σ盈餘,只含有本益比的上市股),比證交所公布值約低一成,2005/9 以前無資料。</small></details>" + r1_hist_html() + cyc_full_html() + CZ_JS + "</div>")


def r1_est(sr, cy):
    """① 轉出這一段依規則試算:用 00632R、2412 實際收盤價,照表上日期成交,算目前報酬(以投入 1 為單位)"""
    try:
        iv = sr["inv"]; ex = cy.get("exit")
        if not sr["out"] or ex is None or not iv.get("px0"): return "", ""
        st_ = int((pd.Timestamp(ex) - pd.DateOffset(days=15)).timestamp())
        R = yahoo_hl("00632R.TW", retries=1, start=st_, min_len=3); T = yahoo_hl("2412.TW", retries=1, start=st_, min_len=3)
        B = yahoo_hl("0050.TW", retries=1, start=st_, min_len=3)
        if R is None or T is None: return "", ""
        px = lambda d_, dt: float(d_.Close[d_.index <= pd.Timestamp(dt)].iloc[-1])
        ev = sorted((pd.Timestamp(d), k) for d, k in ((ex, "exit"), (iv.get("s1"), "s1"), (iv.get("add"), "add"), (iv.get("dv"), "dv"), (iv.get("brk") if r1w(ex).get("dv") else cy.get("inv2"), "brk"), (iv.get("s2"), "s2")) if d is not None)
        order = {"exit": 0, "add": 1, "dv": 1.5, "brk": 2, "s1": 3, "s2": 4}
        ev.sort(key=lambda t: (t[0], order[t[1]]))
        cash = inv = cht = 0.0; W_ = r1w(ex)
        for d, k in ev:
            r = px(R, d)
            if k == "exit": inv, cht, cash = W_["i0"] / r, W_["t0"] / px(T, d), W_["c0"]
            elif k == "s1": s_ = inv / 3; cash += s_ * r; inv -= s_
            elif k == "add": cash -= W_["add"]; inv += W_["add"] / r
            elif k == "dv": cash -= W_["dv"]; inv += W_["dv"] / r
            elif k == "brk" and W_.get("dv"): inv += (cht * px(T, d) + cash) / r; cht = cash = 0.0
            elif k == "brk":
                inv += cht * px(T, d) / r; cht = 0.0
                if iv.get("add") is None: cash -= W_["add"]; inv += W_["add"] / r
            elif k == "s2": cash += inv * r; inv = 0.0
        rl, tl = float(R.Close.iloc[-1]), float(T.Close.iloc[-1]); ld = max(R.index[-1], T.index[-1])
        vi, vt = inv * rl, cht * tl; V = cash + vi + vt
        b = (float(B.Close.iloc[-1]) / px(B, ex)) if B is not None else float("nan")
        t = sr["close"] / iv["px0"]
        hold = "、".join(x for x in ((f"反1 {vi / V:.0%}" if vi > 1e-9 else ""), (f"中華電 {vt / V:.0%}" if vt > 1e-9 else ""), (f"現金 {cash / V:.0%}" if cash > 1e-9 else "")) if x)
        cc = "#d9534f" if V >= 1 else "#2e9e5b"
        row = (f"<tr class=r1now data-i='{vi:.6f}' data-t='{vt:.6f}' data-c='{cash:.6f}' data-ri='{rl}' data-rt='{tl}' data-h='{hold}'>"
               f"<td style='color:#1a5fb4;font-weight:700'>目前配置</td><td>{ld:%m/%d} 收盤<br><small>反1 {rl:.2f}<br>中華電 {tl:.1f}</small></td>"
               f"<td class=r1nv style='color:#1a5fb4'>{hold}<br><small style='color:var(--mut)'>(填上面的獲利金額就會顯示金額)</small></td><td></td></tr>")
        return row, (f"<div class=r1e data-v='{V:.6f}'>📊 <span class=r1t>依規則試算</span>({pd.Timestamp(ex):%m/%d} 轉出 → {ld:%m/%d}):"
                f"報酬 <span class=r1p style='color:{cc}'>{V - 1:+.1%}</span> <span class=r1ev></span>"
                f"同期 0050 " + (f"{b - 1:+.1%}" if b == b else "—") + f"・加權 {t - 1:+.1%}|目前 {hold}"
                f"<small>用反1(00632R)、中華電(2412)實際收盤價,照上表日期成交,配置 反1 {fr_(W_['i0'])}、中華電 {fr_(W_['t0'])}、現金 {fr_(W_['c0'])}"
                + ("(本次照舊配置執行)" if W_ is R1_OLD else "") + ";不含手續費、稅、股息;只算 ① 這段,② 買回另計</small></div>")
    except Exception as e:
        print("① 試算失敗", e)
        return "", ""


def rules_simple(sr, cy):
    """簡化版買賣規則框;輸入總金額自動算每一階金額(存在這台瀏覽器)"""
    ck = lambda o: '<b style="color:#1a7f37;font-size:19px;line-height:1;vertical-align:-2px">☑</b>' if o else '<b style="color:#aaa;font-weight:400;font-size:19px;line-height:1;vertical-align:-2px">☐</b>'
    out = sr["out"]
    iv = sr["inv"]
    W_ = r1w(cy.get("exit") if out else None)
    def a1(w):
        from fractions import Fraction
        fr = Fraction(w).limit_denominator(48)
        if abs(w - 1) < 1e-6: return f"<b class=a1 data-w='{w:.6f}'>全部</b>"
        return f"<b class=a1 data-w='{w:.6f}'>{fr.numerator}/{fr.denominator}</b>" if fr.denominator <= 8 and abs(float(fr) - w) < 1e-6 else f"<b class=a1 data-w='{w:.6f}'>—</b>"
    q3lab = "、".join(f"−{st['x']:.0%}" for st in sr["steps"] if not st["ok"])
    sd = f"{sr['stop_d']:%m/%d}" if sr.get("stop_d") is not None else ""
    _sl = getattr(mgdd, "STOP", None)
    if _sl:
        _slh = ((f"<br><small class=slamp style='color:#d9534f;font-weight:700'>🔴 止跌燈 亮 {_sl['since'][5:].replace('-', '/')} 起</small>") if _sl["on"] else
                (f"<br><small class=slamp style='color:var(--mut)'>⚪ 止跌燈 未亮(融資多跌 {_sl['gap']:+.1%})</small>"))
        _slh = _slh.replace("<small class=slamp", "<small class=slamp title='止跌燈:大盤跌 ≥20% 且融資跌幅比大盤多 ≥3%(回測 2001 起 9 次,120 日平均 +17.6%,只看跌幅 +8.8%;不保證見底)。"
                            f"目前大盤 {_sl['idd']:+.1%}、融資 {_sl['mdd']:+.1%}'", 1)
    else:
        _slh = ""
    r2 = "".join(f"<tr><td>−{st['x']:.0%}" + ("<br><small>或跌 &gt;25% 且<br>融資比值 ≥1.0</small>" + _slh if st['x'] == DD_STEPS[-1][0] else "")
                 + (f"<br><small style='color:#1a5fb4'>{st['d']:%m/%d} " + (f"比值 {st['rat']:.2f} 提早成立" if st.get('early') else "成立") + "</small>" if st.get('d') is not None else "")
                 + f"</td><td>{st['px']:,.0f}" + ("<br><small>(收盤)</small>" if st.get('early') else "") + f"</td><td>{st['w']:.0%}</td><td class=amt data-k=q2 data-w='{st['w']}'>—</td><td class=fl data-k=q2 data-w='{st['w']}' data-px='{st['px']:.2f}' data-ok='{int(bool(out and st['ok']))}'>{ck(st['ok'])}</td></tr>"
                 for st in sr["steps"])
    r3 = "".join(f"<tr><td>{c_['nm']}</td><td class=det>{c_['det']}</td><td>{'全部' if len(sr['conds']) == 1 else f"1/{len(sr['conds'])}"}</td><td class=amt data-k=q3 data-w='{1 / len(sr["conds"])}'>—</td><td class=fl data-k=q3 data-w='{1 / len(sr["conds"])}' data-px='{(c_['px'] or 0):.2f}' data-ok='{int(bool(out and c_['px']))}'>{ck(c_['ok'])}</td></tr>" for c_ in sr["conds"])
    bt = ("<div class=rbt title='回測 1999/06~2026/12(2026-12 依目前規則重算,③ 改任兩項後再算一次,不含股息):① 6/6 轉出(反1 1/5、中華電 1/5、現金 3/5;續漲 5% 加碼反1 1/5、破年線中華電轉反1、反1 補到 3/5〔2027 年起的轉出改成背離也加碼 1/5、破年線全部買反1:整筆轉出近 20 年 18.8%→20.8%、只用獲利買反1 17.9%→19.4%;這張表仍是舊買法的數字〕、反1 跌 15% 賣 1/3、跌 25% 或站上 MA10 或 ③ 條件一成立 賣剩下)→ ② 跌幅轉換(6 成;−30% 那批在跌幅超過 25% 且融資跌幅÷大盤跌幅 ≥1.0 時提早買,融資資料 2001 起)→ ③ 買回(站上 MA220+2% 且費半在年線上、9 欄全 BUY、止跌燈 6 盞版 ≥3(2027 年起的轉出改用落底組合第 1~7 名,2007 起重算年化 19.4%→19.6%、回撤相同;這張表仍是舊條件的數字),各 1/3,任兩個成立就全部買回)→ ④ 停損(大盤 15%、00631L 20%)→ 保險 B;00631L 以加權指數日報酬 2 倍扣 1%/年模擬,2002 年前 5 年線乖離資料不足視為成立;"
          "中華電以 0.25×大盤+年息 6%、反1 以 −1×大盤、現金年息 1% 模擬。歷史回測不代表未來'>"
          "<table class=rt><tr><th>回測<small style='color:var(--mut)'> 年化/MDD</small></th><th>1999起</th><th>近20年</th><th>近15年</th><th>近10年</th></tr>"
          + "".join(f"<tr><td>{nm}</td>" + "".join(f"<td>{r_:.1f}%<br><small>{d_}%</small></td>" for r_, d_ in v) + "</tr>"
                    for nm, v in (("大盤", ((16.7, -40), (20.1, -17), (21.4, -12), (27.1, -12))),
                                  ("00631L", ((27.9, -66), (35.5, -40), (39.1, -22), (50.7, -22))),
                                  ("<span>買進持有</span>", ((6.2, -66), (8.5, -58), (12.2, -32), (15.3, -32)))))
          + "</table></div>")
    return (f"<div class=rules><div><b class=t>📋 買賣規則(簡化版)</b> <span>容易執行優先</span> <span class=rbw tabindex=0>📈 回測績效{bt}</span><!--YRB--></div>"
            f"<div class=rr>{ck(out)} <b>① 轉出</b>:6/6 全成立 → 獲利金額 <b>反1(00632R)1/5、中華電 1/5、現金 3/5</b>"
            + ("<small style='color:var(--mut)'>(本次 07/09 轉出照舊配置 1/8、1/4、5/8,下表依舊配置;下次轉出起用新配置)</small>" if W_ is R1_OLD else "")
            + f"<small style='display:block;color:#1a5fb4'><b>{'下次轉出起' if W_ is not R1_27 else '加碼'}</b>:{r1rule(R1_27)}。只用獲利的錢,本金放現金等 ②③ 買回</small>"
            + "<small style='display:block;color:#1a5fb4'><b>🛟 備援</b>:抱著股票時 6/6 沒出現,但週收盤跌破樂活下緣 → 也照這套規則轉出,兩個只做一次</small>"
            + (f" <small>({cy['exit']:%m/%d} 轉出)</small>" if out and cy.get("exit") is not None else "")
            + r6_html(iv)
            + "<div class=r1in><label class=rin style='margin-left:0'>獲利金額(投入) <input id=q1 inputmode=numeric placeholder='輸入獲利金額'></label>"
              "<small>輸入後自動算每一步金額(以投入金額計,反1 賣出以張數比例為準)</small></div>"
            + "<table class='rt r1t'><tr><th>步驟</th><th>條件</th><th>動作</th><th></th></tr>"
            + f"<tr><td>轉出</td><td>6/6 全成立" + (f"<br><small>{cy['exit']:%m/%d} 收 {iv['px0']:,.0f}</small>" if iv.get('px0') else "") + "</td>"
              f"<td>反1 {a1(W_['i0'])}<br>中華電 {a1(W_['t0'])}<br>現金 {a1(W_['c0'])}" + (f" <small style='color:#1a5fb4'>({cy['exit']:%m/%d})</small>" if out and cy.get('exit') is not None else "") + f"</td><td>{ck(out)}</td></tr>"
            + f"<tr><td>續漲加碼</td><td>收盤 ≥ 轉出日 +5%" + (f"<br><small>{iv['padd']:,.0f}</small>" if iv.get('px0') else "") + "</td>"
              f"<td>用現金加碼反1 {a1(W_['add'])}" + (f" <small style='color:#1a5fb4'>({iv['add']:%m/%d})</small>" if iv.get('add') is not None else " <small>(破年線前才做)</small>" if not iv.get('brk') else " <small>(已破年線,不做)</small>") + f"</td><td>{ck(iv.get('add') is not None)}</td></tr>"
            + ((f"<tr><td>背離加碼</td><td>出場後第一次廣度背離<br><small>創 60 日新高,但站上年線的股票比 120 日高點少 ≥15 點</small></td><td>用現金加碼反1 {a1(W_['dv'])}"
                + (f" <small style='color:#1a5fb4'>({iv['dv']:%m/%d})</small>" if iv.get('dv') is not None else " <small>(破年線前才做)</small>" if not iv.get('brk') else " <small>(已破年線,不做)</small>")
                + f"</td><td>{ck(iv.get('dv') is not None)}</td></tr>") if W_.get("dv") else "")
            + f"<tr><td>破年線</td><td>收盤 &lt; MA220<br><small>{cy.get('ma_px', 0):,.0f}</small></td>"
              f"<td>" + (f"剩下的中華電和現金<b>全部</b>買反1<br>→ 反1 合計 {a1(W_['full'])}" + (" <small>(反1 已先賣完,不再買)</small>" if out and cy.get("inv2") and not iv.get("brk") else "") if W_.get("dv") else f"中華電 {a1(W_['t0'])} 全轉反1" + (" <small>(已加碼,不用再買)</small>" if iv.get('add') is not None else f" + 現金再買 {a1(W_['add'])} <small>(已加碼就不用)</small>") + f"<br>→ 反1 合計 {a1(W_['full'])}・現金 {a1(1 - W_['full'])}")
              + (f" <small style='color:#1a5fb4'>({cy['inv2']:%m/%d})</small>" if out and cy.get("inv2") else "") + f"</td><td>{ck(out and bool(cy.get('inv2')))}</td></tr>"
            + f"<tr><td>反1 賣 1/3</td><td>收盤跌 15%<br><small>{iv['px1']:,.0f}</small></td><td>賣反1 1/3 ≈ {a1(iv['h1'] / 3)} 轉現金(不管賺賠)"
              + (f" <small style='color:#1a5fb4'>({iv['s1']:%m/%d} 收 {iv['s1_c']:,.0f},距當時高點跌 15%)</small>" if iv['s1'] is not None else "") + f"</td><td>{ck(bool(iv['s1']))}</td></tr>"
            + f"<tr><td>反1 賣剩下</td><td>跌 25%<br><small>{iv['px2']:,.0f}</small><br>或 −15~−25% 站上 MA10<br><small>{iv['ma10']:,.0f}</small><br>或 ③ 條件一成立</td><td>賣剩下反1 ≈ {a1(iv['rem'])} 轉現金"
              + (f" <small style='color:#1a5fb4'>({iv['s2']:%m/%d} 收 {iv['s2_c']:,.0f},{iv['why']})</small>" if iv['s2'] is not None else "") + f"</td><td>{ck(bool(iv['s2']))}</td></tr>"
            + (lambda z: z[0] + "</table>" + z[1])(r1_est(sr, cy)) + "</div>"
            f"<div class='rr rq'><label class=rin style='margin-left:0'>總資金 <input id=q0 inputmode=numeric placeholder='輸入總資金'></label>"
            f"<label class=rin>② 用 <input id=qr inputmode=decimal value='6' style='width:34px;text-align:right'> 成</label>"
            f"<div class=rqs>② 跌幅轉換 <b id=q2v>—</b>・③ 買回 <b id=q3v>—</b> <small>(③ = 總資金 − ②)</small></div></div>"
            f"<div class=rr><b>② 跌幅轉換</b> <small>最高收盤 {sr['hi']:,.0f}({sr['hi_i']:%m/%d})→ 最低價 {sr['lo']:,.0f},跌幅 <b>{sr['dd']:+.1%}</b>;賣反1、中華電,連同現金換回股票</small>"
            f"<table class=rt><tr><th>跌幅</th><th>價位</th><th>比例</th><th>金額</th><th></th></tr>{r2}</table></div>"
            f"<div class=rr><b>③ 買回</b> <small>三個條件各買 1/3,<b>任兩個成立就全部買回</b>(停損後要重新成立)</small>"
            f"<table class=rt><tr><th>條件</th><th>目前</th><th>比例</th><th>金額</th><th></th></tr>{r3}</table>"
            + (f"<div id=q3x class=q3x data-lab='{q3lab}'>—</div>" if out else "")
            + "</div>"
            f"<div class='rr rs' data-cl='{sr['close']:.2f}' data-sd='{sd}'>"
            f"<b style='color:#c0392b'>④ 停損</b> <small>轉出期間買回的股票(②+③)平均成本跌 <b>15%</b>(00631L 用 20%)→ 全部賣回現金,重新等 ③(任兩項成立才全部買回)</small>"
            f"<div id=q5 class=q5>—</div></div></div>")


RULES_JS = """<script>(function(){
function num(v){return parseFloat(String(v).replace(/[^0-9.]/g,''))||0}
function f0(x){return Math.round(x).toLocaleString('en-US')}
var q1=document.getElementById('q1');if(q1){try{var a1=localStorage.getItem('rule_q1');if(a1)q1.value=a1}catch(e){}
 var u1=function(){var t=num(q1.value);document.querySelectorAll('.a1').forEach(function(b){var w=parseFloat(b.dataset.w);if(!b.dataset.l)b.dataset.l=b.textContent;b.textContent=t?f0(t*w):b.dataset.l});try{localStorage.setItem('rule_q1',q1.value)}catch(e){}};
 q1.addEventListener('input',u1);q1.addEventListener('blur',function(){var t=num(q1.value);if(t)q1.value=f0(t);u1()});u1()
 var rn=document.querySelector('.r1now');if(rn){var c0=rn.querySelector('.r1nv').innerHTML;var un=function(){var t=num(q1.value),c=rn.querySelector('.r1nv');if(!t){c.innerHTML=c0;return}
  var L=[],a=t*parseFloat(rn.dataset.i),b=t*parseFloat(rn.dataset.t),k=t*parseFloat(rn.dataset.c);
  if(a>0.5)L.push('反1 <b>'+f0(a)+'</b> <small>(約 '+f0(a/parseFloat(rn.dataset.ri))+' 股)</small>');
  if(b>0.5)L.push('中華電 <b>'+f0(b)+'</b> <small>(約 '+f0(b/parseFloat(rn.dataset.rt))+' 股)</small>');
  if(k>0.5)L.push('現金 <b>'+f0(k)+'</b>');
  c.innerHTML=L.join('<br>')+'<br><small style="color:var(--mut)">合計 '+f0(a+b+k)+'('+rn.dataset.h+')</small>'};q1.addEventListener('input',un);q1.addEventListener('blur',un);un()}
 var re=document.querySelector('.r1e');if(re){var ur=function(){var t=num(q1.value),v=parseFloat(re.dataset.v),e=re.querySelector('.r1ev');e.textContent=t?('投入 '+f0(t)+' → 目前 '+f0(t*v)+',損益 '+(v>=1?'+':'−')+f0(Math.abs(t*(v-1)))):'';e.style.color=v>=1?'#d9534f':'#2e9e5b'};q1.addEventListener('input',ur);q1.addEventListener('blur',ur);ur()}}
var q0=document.getElementById('q0'),qr=document.getElementById('qr');if(!q0)return;
try{var a=localStorage.getItem('rule_q0');if(a)q0.value=a;var b=localStorage.getItem('rule_qr');if(b)qr.value=b}catch(e){}
function upd(){var t=num(q0.value),r=Math.min(10,num(qr.value))/10,a2=t*r,a3=t-a2;
 document.getElementById('q2v').textContent=t?f0(a2)+'('+(r*10)+' 成)':'—';document.getElementById('q3v').textContent=t?f0(a3):'—';
 document.querySelectorAll('.amt').forEach(function(td){var base=td.dataset.k=='q2'?a2:a3;td.textContent=t?f0(base*parseFloat(td.dataset.w)):'—'});
 var qx=document.getElementById('q3x');if(qx){var uw=0;document.querySelectorAll('.fl[data-k=q2]').forEach(function(td){if(td.dataset.ok!='1')uw+=parseFloat(td.dataset.w)});
  var ua=a2*uw;qx.innerHTML=!t?'③ 任兩個成立時(全部買回),另補 ② 沒買完的部分(輸入總資金後自動計算)':(uw<=0?'② 已全部買完,③ 任兩個成立時買 ③ 剩下的部分':
   '③ 任兩個成立時(全部買回),另補 ② 沒買完的 <b>'+f0(ua)+'</b>('+qx.dataset.lab+' 那批)→ 當次合計買 ③ 剩下 2/3 + 這批 = <b style="color:#c0392b">'+f0(a3*2/3+ua)+'</b>')}
 var w=0,u=0;document.querySelectorAll('.fl').forEach(function(td){if(td.dataset.ok!='1')return;var ww=(td.dataset.k=='q2'?r:1-r)*parseFloat(td.dataset.w);w+=ww;u+=ww/parseFloat(td.dataset.px)});
 var q5=document.getElementById('q5'),rs=document.querySelector('.rs');if(q5&&rs){var cl=parseFloat(rs.dataset.cl);
  if(!u){q5.innerHTML='尚未買回任何股票,買進後自動算平均成本與停損價'}else{var av=w/u,s15=av*0.85,s20=av*0.8,amt=t?' (已買 '+f0(t*w)+')':'';
   q5.innerHTML='已買 '+Math.round(w*100)+'% 平均成本 <b>'+f0(av)+'</b>'+amt+'<br>停損價 大盤 <b style="color:#c0392b">'+f0(s15)+'</b>・00631L <b style="color:#c0392b">'+f0(s20)+'</b>(現 '+f0(cl)+','+(cl/av*100-100).toFixed(1)+'%)'
    +(rs.dataset.sd?'<br><b style="color:#c0392b">⚠ '+rs.dataset.sd+' 已跌破停損(以 6 成計算),應全部賣回現金</b>':cl<=s15?'<br><b style="color:#c0392b">⚠ 已跌破停損,請全部賣回現金</b>':'')}}
 try{localStorage.setItem('rule_q0',q0.value);localStorage.setItem('rule_qr',qr.value)}catch(e){}}
q0.addEventListener('input',upd);qr.addEventListener('input',upd);
q0.addEventListener('blur',function(){var t=num(q0.value);if(t)q0.value=f0(t);upd()});upd();
})();</script>"""


def rule_checks(cy):
    """買賣規則框:本次轉出循環中已發生的步驟打勾"""
    ck = lambda o: '<b style="color:#1a7f37;font-size:19px;line-height:1;vertical-align:-2px">☑</b>' if o else '<b style="color:#aaa;font-weight:400;font-size:19px;line-height:1;vertical-align:-2px">☐</b>'
    out = cy["state"] != "持有" and cy["why"] == "6/6"
    pos = cy["pos"] if out else 0
    lo = out and cy["leftoff"]
    lab = "MA220乖離−15/20/30%"
    left = (f"{lab},已停損賣出" if lo else f"{lab},已{_p(pos)}/50%" if 0 < pos < 0.5 else
            f"{lab},已滿 50%" if pos >= 0.5 else f"{lab},共 50%")
    stop = (f"{cy['lstop'][0]:%m/%d} 左側部位已全賣,本輪停止左側,只等右側" if lo else
            f"跌破{cy['left_avg'] * (1 - LEFT_STOP):,.0f}(均價−15%)→左側部位全賣,本輪停止左側" if out and cy["left_avg"] else "跌破左側均價15%→左側部位全賣,本輪停止左側")
    inv = (f"{cy['invoff']:%m/%d} 已賣反1" if out and cy.get("invoff") else f"乖離−15%({cy['inv_px']:,.0f})賣反1")
    inv2 = (f"{cy['inv2']:%m/%d} 已破年線" if out and cy.get("inv2") else f"破年線({cy['ma_px']:,.0f})")
    return [ck(out), ck(pos > 0 or lo), left, ck(out and bool(cy["arm"])), ck(False), ck(lo), stop, ck(out and bool(cy.get('invoff'))), inv,
            ck(out and bool(cy.get('inv2'))), inv2]


def ins_checks(cy):
    """買回後保險(A 高點 −20% 移動停損、B MA220)各條件是否成立"""
    i_ = cy["ins"]; held = cy["state"] == "持有" and cy["avg"] is not None
    a = [held, False]
    b = [held, held and cy["seen"], i_["dn"] >= INS_SELL_DAYS, i_["slope"] < INS_SLOPE]
    return held, a, b, cy["maout"] and i_["up"] >= INS_DAYS      # 只有保險 A/B 賣出後才判斷站回


def ins_status(cy):
    held, a, b, _ = ins_checks(cy)
    if cy["state"] != "持有":
        if cy["maout"]:
            return (f"⚠ 保險 {cy['why']} 成立:今天轉出!" if cy["n"] == 0 else f"保險 {cy['why']} 轉出中({cy['exit']:%m/%d} 起 {cy['n']} 日),等站回 MA220"), "#c1121f"
        _fd = (cy.get("sr") or {}).get("full_d")
        if _fd is not None:                                  # ③ 任兩項成立 = 已全部買回
            return f"③ 已全部買回({pd.Timestamp(_fd[0]):%m/%d} 在 {_fd[1]:,.0f}),保險啟動:B 要先站上過 MA220 才開始判斷", "#1a7f37"
        return "目前空手(6/6 轉出中),全部買回後才啟動", "#c1121f"
    if not held:
        return "持有中(資料內尚未有全部買回),保險未啟動", "#888"
    return f"持有中,保險啟動中(B 已 {sum(b)}/4)", "#1a7f37"


def ins_lines(cy):
    """LINE 用:保險 A / B 狀態"""
    held, a, b, up = ins_checks(cy); i_ = cy["ins"]; ck = lambda o: "☑" if o else "☐"
    if cy["maout"]:
        return []                       # 已在 cycle_lines 說明
    if not held:
        if cy["state"] != "持有" and (cy.get("sr") or {}).get("full_d") is not None:
            return ["保險 B(MA220):③ 已全部買回,站上過年線後才開始判斷"]
        return ["保險 B(MA220):全部買回後才啟動"] if cy["state"] != "持有" else []
    return [f"保險B(MA220){sum(b)}/4:{ck(b[1])}站上過年線 {ck(b[2])}收盤<{i_['ma99']:,.0f} "
            f"{ck(b[3])}年線下彎({i_['slope'] * 100:+.2f}%)→ 全打勾就轉出"]


def ins_html(cy):
    held, a, b, up = ins_checks(cy); i_ = cy["ins"]
    ck = lambda o: "<b class=ok>☑</b>" if o else "<b class=no>☐</b>"
    msg, col = ins_status(cy)
    if (cy.get("sr") or {}).get("full_d") is not None and not b[0]: b = [True] + list(b[1:])
    upt = f"{min(i_['up'], INS_DAYS)}/{INS_DAYS}" if cy["maout"] else "(賣出後才判斷)"
    return f"""<div class=ins><div><b class=it>🛡 買回後保險</b><br><span class=mu>全部買回後啟動;A(高點−20%)回測無幫助已停用</span><br><b style="color:{col}">{msg}</b></div>
<div class=ic><b>B MA220</b> <span class=mu>4 格全打 V → 轉出</span><br>{ck(b[0])} 已全部買回　{ck(b[1])} 買回後站上過 MA220<br>
{ck(b[2])} 收盤 &lt; MA220−1%({i_['ma99']:,.0f})<br>{ck(b[3])} 年線下彎(20日 {i_['slope'] * 100:+.2f}%)</div>
<div class=ib><span class=mu>↳ B 賣出後:</span>{ck(up)} 連 {INS_DAYS} 天站回 MA220({i_['ma']:,.0f}){upt} → 全部買回(不等 KD)</div></div>"""


CSS_INS = """
.ins{display:grid;grid-template-columns:minmax(170px,.8fr) 2fr;gap:4px 18px;border:2px solid #2f6fb5;border-radius:8px;padding:6px 12px;margin:0 0 10px;font-size:12.5px;line-height:1.55;background:var(--card)}
.ins .ic{border-left:1px solid #ccd;padding-left:12px}.ins .ib{grid-column:2/3;border-top:1px dashed #ccd;padding-top:2px}.ins .it{font-size:13.5px}.ins .mu{color:var(--mut)}
.ins b.ok{color:#1a7f37;font-size:14px}.ins b.no{color:#aaa;font-weight:400;font-size:14px}
@media(max-width:760px){.ins{grid-template-columns:1fr}.ins .ic{border-left:0;padding-left:0;border-top:1px solid #ccd;padding-top:4px}.ins .ib{grid-column:1}}
"""

CSS_TREND = """
.trend{display:grid;grid-template-columns:auto 1fr;gap:6px 16px;align-items:center;border-radius:8px;padding:10px 14px;margin-bottom:10px}
.trend.s_bull{background:#fdecea;box-shadow:inset 0 0 0 2px #e0857c}.trend.s_pull{background:#fff4d6;box-shadow:inset 0 0 0 2px #e3bd52}
.trend.s_bounce{background:#e8f0fb;box-shadow:inset 0 0 0 2px #9db9e3}.trend.s_bear{background:#e5f4ea;box-shadow:inset 0 0 0 2px #8fcba5}
@media (prefers-color-scheme:dark){.trend.s_bull{background:#4a2326}.trend.s_pull{background:#4a3d1c}.trend.s_bounce{background:#1f2f4a}.trend.s_bear{background:#1f3b2a}.trend .chips span{background:#22262d!important;border-color:#333!important}}
.trend .lab{font-size:12px;font-weight:800;color:var(--mut)}.trend .st{font-size:24px;font-weight:800;line-height:1.15}.trend .sub{font-size:12px;color:var(--mut)}
.trend .steps{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:6px}.trend .steps i{font-style:normal;font-size:12px;font-weight:700;padding:2px 10px;border-radius:12px;background:#ececec;color:#999}
.trend .steps i.on{color:#fff}.trend .chips{display:flex;gap:6px;flex-wrap:wrap}.trend .chips span{font-size:12px;padding:2px 8px;border-radius:6px;background:#fff;border:1px solid #e3e3e3}
.trend .ok{color:#d9534f}.trend .ng{color:#2e9e5b}.trend .nt{color:#c77700}.trend .foot{grid-column:1/3;font-size:11.5px;color:var(--mut);border-top:1px dashed rgba(0,0,0,.18);padding-top:4px}
@media (max-width:640px){.trend{grid-template-columns:1fr}.trend .foot{grid-column:1}}
"""


TREND_STYLE = {   # 狀態 → (class, 文字色, 說明)
    "多頭": ("s_bull", "#c62828", "年線上彎、月KD金叉,趨勢向上"),
    "多頭修正": ("s_pull", "#c77700", "長期多頭架構仍在｜高檔轉弱,尚未轉空"),
    "空頭反彈": ("s_bounce", "#1f5fbf", "長期趨勢偏弱｜月KD金叉多為反彈,留意年線壓力"),
    "空頭": ("s_bear", "#2e7d4f", "跌破年線或深度回檔,趨勢向下"),
}


def trend_state(m, dd, mc, wk_state, wk_run):
    """多空狀態:看 MA220 位置與方向、已收完月 KD、距一年高點跌幅。
    空頭結構 = 連 3 天收在 MA220×0.99 以下且年線不再上彎;深度回檔 = 距一年高點跌逾 20% 且月KD死叉。"""
    c, ma = m["台股收盤價"], m[f"{model.SEG_MA}日均線"]
    px, mav = c.iloc[-1], ma.iloc[-1]
    s_ = ma.dropna()
    slope = s_.iloc[-1] / s_.iloc[-1 - SLOPE_DAYS] - 1 if len(s_) > SLOPE_DAYS else 0.0
    brk = bool((c.iloc[-3:] < ma.iloc[-3:] * 0.99).all())
    up, down = slope > FLAT, slope < -FLAT
    gold = mc["state"] == "黃金交叉"
    deep = dd <= -0.20 and not gold
    if up and not brk and not deep:
        st = "多頭" if gold else "多頭修正"
    else:
        st = "空頭反彈" if gold else "空頭"
    ok, ng, nt = "<b class=ok>✔</b>", "<b class=ng>✘</b>", "<b class=nt>▲</b>"
    chips = [f"{ok if px > mav else ng} 年線{'上方' if px > mav else '下方'} {px / mav - 1:+.1%}(MA{model.SEG_MA} {mav:,.0f})",
             f"{ok if up else ng if down else nt} 年線{'上彎' if up else '下彎' if down else '走平'} {slope:+.2%}/20日",
             f"{ok if gold else ng} 已收完月KD {'金叉' if gold else '死叉'} {mc['K']:.1f} / {mc['D']:.1f}",
             f"{ok if wk_state == '黃金交叉' else ng} 週KD {'金叉' if wk_state == '黃金交叉' else '死叉'}{(' ' + wk_run) if wk_run else ''}",
             f"{nt} 距一年高點 {dd:+.1%}({'已逾' if dd <= -0.20 else '未達'} −20%)"]
    reason = (f"年線{'上' if px > mav else '下'}方{px / mav - 1:+.1%}、年線{'上彎' if up else '下彎' if down else '走平'}、"
              f"月KD{'金叉' if gold else '死叉'}、距高點{dd:+.1%}")
    return dict(state=st, chips=chips, reason=reason, ma=mav)


def trend_html(t, asof):
    cls, col, sub = TREND_STYLE[t["state"]]
    steps = "".join(f"<i class=on style='background:{col}'>● {n}</i>" if n == t["state"] else f"<i>{n}</i>" for n in TREND_STYLE)
    return (f"<div class='trend {cls}'><div><div class=lab>📈 多空狀態({asof:%Y-%m-%d})</div>"
            f"<div class=st style='color:{col}'>{t['state']}</div><div class=sub>{sub}</div></div>"
            f"<div><div class=steps>{steps}</div><div class=chips>{''.join(f'<span>{x}</span>' for x in t['chips'])}</div></div>"
            f"<div class=foot>轉空確認:連 3 天收在 MA{model.SEG_MA}×0.99(約 {t['ma'] * 0.99:,.0f})以下且年線轉下彎,或距一年高點跌逾 20% 且月KD死叉"
            f"｜回到多頭:年線上彎且已收完月K KD 金叉</div></div>")


def ma_channel(m):
    d = pd.DataFrame({"close": m["台股收盤價"], "ma": m["220日均線"]})
    d["up"], d["dn"] = d.ma * (1 + UP_BAND), d.ma * (1 - DN_BAND)
    d["ua"], d["ub"] = streak(d.close > d.up), streak(d.close < d.dn)
    d["signal"] = ""
    d.loc[d.ua == DAYS, "signal"] = "買進"      # 收盤站上 MA220+2% 的第一天
    d.loc[d.ub == DAYS, "signal"] = "賣出"      # 收盤跌破 MA220-1.5% 的第一天
    d = d[d.index >= d.index[-1] - pd.DateOffset(years=YEARS)]
    last = d.iloc[-1]
    state = (f"已連續 {int(last.ua)} 天站上 MA+{UP_BAND * 100:g}%" if last.ua > 0 else
             f"已連續 {int(last.ub)} 天跌破 MA-{DN_BAND * 100:g}%" if last.ub > 0 else
             f"位於 MA-{DN_BAND * 100:g}% ~ MA+{UP_BAND * 100:g}% 通道內")
    f = go.Figure()
    f.add_scatter(x=d.index, y=d.up, name=f"MA220+{UP_BAND * 100:g}%", line=dict(color="#d9534f", width=1, dash="dot"))
    f.add_scatter(x=d.index, y=d.dn, name=f"MA220-{DN_BAND * 100:g}%", line=dict(color="#2e9e5b", width=1, dash="dot"),
                  fill="tonexty", fillcolor="rgba(150,150,150,0.10)")
    f.add_scatter(x=d.index, y=d.ma, name="MA220", line=dict(color="#f0ad4e", width=1.6))
    f.add_scatter(x=d.index, y=d.close, name="收盤", line=dict(color="#1f77b4", width=1.6))
    f.update_layout(title=f"台股加權指數 TAIEX(MA220 +{UP_BAND * 100:g}% / -{DN_BAND * 100:g}%)", height=460, template="plotly_white",
                    hovermode="x unified", margin=dict(l=50, r=20, t=50, b=30), legend=dict(orientation="h", y=-0.12))
    sigs = d[d.signal != ""].iloc[::-1]
    rows = "".join(f"<tr class='{'buy' if r.signal == '買進' else 'sell'}'><td>{i:%Y-%m-%d}</td><td>{r.signal}</td>"
                   f"<td>{r.close:,.2f}</td><td>{r.ma:,.2f}</td></tr>" for i, r in sigs.iterrows()) or "<tr><td colspan=4>近三年無訊號</td></tr>"
    return f"""<h2>台股加權指數 MA220 通道與買賣訊號</h2>
<div class=status>{d.index[-1]:%Y-%m-%d} 收盤 {last.close:,.2f}|MA220 {last.ma:,.2f}|乖離 {(last.close / last.ma - 1) * 100:+.2f}%|<b>{state}</b></div>
<p class=n><span style="display:inline-block;background:#fff3c4;border-left:5px solid #f0a500;border-radius:6px;padding:6px 12px;font-weight:700;color:#5a3d00">📌 規則:收盤高於 MA220×{1 + UP_BAND:.4g} → 買進;收盤低於 MA220×{1 - DN_BAND:.4g} → 賣出(收盤確認當天即為訊號,隔天收盤下單;每次跨越觸發一次)。</span></p>
{f.to_html(full_html=False, include_plotlyjs="cdn")}
<details open><summary>買賣訊號(共 {len(sigs)} 筆,新到舊)</summary><div class=wrap><table><tr><th>日期</th><th>訊號</th><th>收盤</th><th>MA220</th></tr>{rows}</table></div></details>""", sigs


ZHOT = 1.5                                                      # Z-SCORE 高於此值 → 粉紅底
WINS = [5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 120, 150, 180]
ZCOLS = [f"{w}天 Z-SCORE" for w in WINS]                        # Excel AH~AT
XCOLS = [f"{a}>{b}天Z" for a, b in zip(WINS[:-1], WINS[1:])]    # Excel AU~BF
MACOLS = {"20日均線", "60日均線", "220日均線", "240日均線"}      # 收盤>均線 粉紅底、<均線 淡綠底
TEXT = {"生命線60*3%", "BUY(220日)2%", "SELL(220日)1%", "Z方向"} | set(XCOLS)
PCT1 = {"5-AVG", "5-STD", "10-AVG", "10-STD"}


def cell(c, r):
    v = r[c]
    if c in ("週KD", "月KD"):
        v = v if isinstance(v, str) else ""
        return f"<td class='{'gold' if v == '黃金交叉' else 'dead' if v == '死亡交叉' else ''}'>{v}</td>"
    if c == "Z方向" and isinstance(v, str):                      # 往上紅、往下綠
        col = "#d9534f" if "↑" in v else "#2e9e5b" if "↓" in v else ""
        return f"<td style='color:{col};font-weight:700'>{v}</td>" if col else f"<td>{v}</td>"
    if c in TEXT:
        return f"<td{' class=xc' if c in XCOLS else ''}>{v if isinstance(v, str) else ''}</td>"
    if pd.isna(v):
        return "<td></td>"
    if c in MACOLS:
        return f"<td class='{'pk' if r['台股收盤價'] > v else 'gr' if r['台股收盤價'] < v else ''}'>{v:,.2f}</td>"
    if c == "Z-SCORE":
        return f"<td class='{'pk' if v > ZHOT else ''} {'neg' if v < 0 else ''}'>{v:.2f}</td>"
    if c in ZCOLS:                                              # 當天 Z-SCORE 大於該格(N天 Z-SCORE)→ 淡粉底
        return f"<td class='{'pk' if r['Z-SCORE'] > v else ''}'>{v:.2f}</td>"
    if "乖離" in c:
        return f"<td>{pct(v)}</td>"
    if c in PCT1:
        return f"<td>{v:.1%}</td>"
    return f"<td>{num(v, 2)}</td>"


def zchart(m):
    """對應 Excel 的「台股 Z-SCORE」圖:左軸收盤價、右軸 Z-SCORE(-5~5)"""
    f = go.Figure()
    f.add_scatter(x=m.index, y=m["台股收盤價"], name="台股收盤價", line=dict(color="#1f77b4", width=1.4))
    f.add_scatter(x=m.index, y=m["Z-SCORE"], name="Z-SCORE", yaxis="y2", line=dict(color="#c0392b", width=1.4))
    last = m.index[-1]
    f.add_scatter(x=[last], y=[m["台股收盤價"].iloc[-1]], name="台股收盤價", mode="markers+text", text=[fmt(m["台股收盤價"].iloc[-1])],
                  textposition="middle left", marker=dict(color="#1f77b4", size=7), showlegend=False, hoverinfo="skip")
    f.add_scatter(x=[last], y=[m["Z-SCORE"].iloc[-1]], name="Z-SCORE", yaxis="y2", mode="markers+text", text=[fmt(m["Z-SCORE"].iloc[-1])],
                  textposition="top left", marker=dict(color="#c0392b", size=7), showlegend=False, hoverinfo="skip")
    f.update_layout(**today_marks(last))
    f.update_layout(title="台股 Z-SCORE(全部歷史:左軸收盤價、右軸 Z-SCORE)", height=440, template="plotly_white", hovermode="x unified",
                    margin=dict(l=50, r=50, t=50, b=30), legend=dict(orientation="h", y=-0.12),
                    yaxis=dict(title="收盤價"), yaxis2=dict(title="Z-SCORE", overlaying="y", side="right", range=[-5, 5], showgrid=False))
    return f.to_html(full_html=False, include_plotlyjs=False)


JS = """
(function(){
var tbl=document.getElementById('bigtbl'),rows=tbl.querySelectorAll('tr.r'),cx=tbl.querySelectorAll('.xc'),
    btns=document.querySelectorAll('.ctl button[data-n]'),xt=document.getElementById('xt');
function setRows(n){rows.forEach(function(t,i){t.style.display=i<n?'':'none'});
  btns.forEach(function(b){b.classList.toggle('on',+b.dataset.n===n)});}
function setX(show){cx.forEach(function(e){e.style.display=show?'':'none'});
  xt.textContent=show?'隱藏':'顯示';xt.dataset.s=show?'1':'0';}
btns.forEach(function(b){b.onclick=function(){setRows(+b.dataset.n)}});
xt.onclick=function(){setX(xt.dataset.s!=='1')};
var wide=window.innerWidth>=700;
setRows(wide?200:60);setX(wide);
})();
"""
CSS2 = """
.ctl{margin:6px 0;font-size:13px}.ctl button{margin-left:6px;padding:3px 10px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer}
.ctl button.on{background:#1f77b4;color:#fff;border-color:#1f77b4}
.big{max-height:72vh;overflow:auto}.big th{position:sticky;top:0;z-index:2;background:var(--bg)}
.big th:first-child{left:0;z-index:3}.big th.xh{background:#ffe3a3;color:#222}
"""


LINE_SENT = "data/line_sent.txt"                             # 最後一次發 LINE 日報的資料日


def line_due(day, now=None):
    """這個資料日的 LINE 日報還沒發、而且三大法人已經公布(當天 16:30 以後,或已經隔天)"""
    now = now or datetime.now(TPE); last = open(LINE_SENT).read().strip() if os.path.exists(LINE_SENT) else ""; d = f"{pd.Timestamp(day):%Y-%m-%d}"
    return d > last and (now.strftime("%Y-%m-%d") > d or now.hour * 60 + now.minute >= 990)


def main():
    force = os.environ.get("FORCE") == "1"
    df, added = update_data(CSV, retries=int(os.environ.get("RETRIES", "0")))
    inst_data = inst.fetch()                              # 三大法人 + 外資期貨 + 散戶多空比(網頁與 LINE 共用)
    inst_only = False
    if not added and not force and os.path.exists(OUT_HTML) and not line_due(df.index[-1]):
        # 證交所沒有新資料時,檢查期交所(外資台指期、散戶多空比)是否出了新資料日;有就只重建網頁、不再發 LINE
        old = open(OUT_HTML, encoding="utf-8").read()
        def _old(pat):
            mm = re.search(pat, old); return mm.group(1) if mm else ""
        _, fut, ret = inst_data
        newer = [(inst.fmt_date(x[0]) if x else "") for x in (fut, ret)]
        olds = [_old(r"淨未平倉\(多−空\)\|資料日 ([0-9-]+)"), _old(r"散戶偏空\|資料日 ([0-9-]+)")]
        _morning = 5 <= (time.gmtime().tm_hour + 8) % 24 < 12      # 台北早上(05:10 那次):美股 VIX/VXN、匯率剛收盤,一律重建網頁
        _newmg = False                                    # 融資餘額(證交所約 21:00 才公布):有新的一天也要重建網頁(2026-12 補)
        try:
            _mgp = os.path.join("data", "margin_bal.csv")
            _mg0 = pd.read_csv(_mgp)["date"].max() if os.path.exists(_mgp) else ""
            _mgs1 = mgdd.update(datetime.now(TPE))
            _mg1 = f"{_mgs1.index.max():%Y-%m-%d}" if _mgs1 is not None and len(_mgs1) else ""
            _newmg = bool(_mg1) and str(_mg1) > str(_mg0)[:10]
            if _newmg: print(f"融資餘額有新資料 {str(_mg0)[:10]} → {_mg1},重建網頁")
        except Exception as e:
            print("融資餘額檢查失敗", e)
        try: import fundcard as _fc; _oldetf = _fc.stale()          # ETF 價格比大盤舊(Yahoo 晚補)→ 也要重建
        except Exception as e: print("ETF 新舊檢查失敗", e); _oldetf = False
        if _oldetf: print("ETF 價格比大盤舊,重建網頁")
        if not any(n and n > o for n, o in zip(newer, olds)) and not _morning and not _newmg and not _oldetf:
            print(f"沒有新資料,不重建頁面(期交所資料日 {newer},頁面上 {olds})")
            return
        if _morning: print("台北早上:更新美股 VIX/VXN、匯率等隔夜資料,只重建網頁,不發 LINE")
        inst_only = True
        print(f"期交所資料更新 {olds} → {newer},只重建網頁,不發 LINE")
    m = model.zscore_model(df)
    _zr = m["Z-SCORE"].rolling(200)                     # Z超低/超高檔:200 日均值 ∓ 2 個標準差(低/高檔是 ∓1.2)
    m["Z超低檔"] = _zr.mean() - 2 * _zr.std(); m["Z超高檔"] = _zr.mean() + 2 * _zr.std()
    kd = model.kd_log(df, max(CSV_DAYS, CHART_DAYS))
    m = m.join(kd)
    now = m.iloc[-1]
    k = model.kd_now(df)
    mc = model.closed_month_kd(df)                      # 已收完月 K(日曆月)

    z, lo, hi = now["Z-SCORE"], now["Z低檔"], now["Z高檔"]
    zread = ("高於 Z超高檔(極熱)" if z > now["Z超高檔"] else "高於 Z高檔(偏熱)" if z > hi else
             "低於 Z超低檔(極冷)" if z < now["Z超低檔"] else "低於 Z低檔(偏冷)" if z < lo else "在 Z低檔~Z高檔之間")
    prev = m["台股收盤價"].iloc[-2]
    chg = now["台股收盤價"] - prev
    chg_pct = chg / prev
    chg_col = "#d9534f" if chg > 0 else "#2e9e5b" if chg < 0 else "inherit"        # 台股慣例:漲紅、跌綠
    arrow = "▲" if chg > 0 else "▼" if chg < 0 else "－"
    chg_html = f"<small style='color:{chg_col};font-size:15px;font-weight:600'>{arrow} {abs(chg):,.2f}　({chg_pct:+.2%})</small>"
    ma_lab, ma_n, ma_note, ma_today = ma200_state(m)
    top5 = ""                                          # 五大權值股已改為週線圖(2026-11-24)
    alt = alt_html()
    try:
        _q = df.iloc[-1]; _pc = float(df.Close.iloc[-2]); _ch = float(_q.Close) - _pc; _cc = "#d9534f" if _ch >= 0 else "#2e9e5b"
        quote_strip = (f"<span class=qstrip>📈 加權指數 <b>{df.index[-1]:%Y/%m/%d}</b>"
                       f"　開 <b>{float(_q.Open):,.2f}</b>　高 <b style='color:#d9534f'>{float(_q.High):,.2f}</b>　低 <b style='color:#2e9e5b'>{float(_q.Low):,.2f}</b>"
                       f"　收 <b style='color:{_cc};font-size:16px'>{float(_q.Close):,.2f}</b>"
                       f"　<b style='color:{_cc}'>{'▲' if _ch >= 0 else '▼'} {abs(_ch):,.2f}({_ch / _pc:+.2%})</b></span>")
    except Exception as e:
        print("行情列失敗", e); quote_strip = ""
    try:
        import futmargin; MG_HTML = futmargin.html(futmargin.update(), float(now["台股收盤價"]))     # 行情列右側:台指期保證金(期交所,每次更新都抓)
    except Exception as e:
        print("保證金失敗", e); MG_HTML = ""
    try:                                                 # 期貨・選擇權專區(期交所每日行情;保證金收在裡面)
        import deriv; deriv.update(); DRV_HTML = deriv.html(deriv.build(json.load(open(QUOTE_JSON, encoding="utf-8")), float(now["台股收盤價"])), MG_HTML)
    except Exception as e:
        print("期貨選擇權專區失敗", repr(e)[:300]); DRV_HTML = f"<div class='gbx g4' id=drvz>{MG_HTML}</div>" if MG_HTML else ""
    TV_HTML = ""                                         # 加權估值燈(年線乖離法:週收盤距 48 週均線,近 5 年平均 ± 1σ / 2σ;和 ETF 同一套)+ 右側 5 年走勢含估值帶
    try:
        _tw = m["台股收盤價"].dropna().resample("W-FRI").last().dropna(); _tma = _tw.rolling(48).mean(); _tdv = (_tw / _tma - 1)
        _rmu, _rsd = _tdv.rolling(260, min_periods=152).mean(), _tdv.rolling(260, min_periods=152).std()
        _tmu, _tsd = float(_rmu.iloc[-1]), float(_rsd.iloc[-1]); _tm = float(_tma.iloc[-1]); _tpx = float(m["台股收盤價"].iloc[-1])
        _TP = [_tm * (1 + _tmu + k * _tsd) for k in (-2, -1, 0, 1, 2)]
        _tlv = 0 if _tpx <= _TP[0] else 1 if _tpx <= _TP[1] else 2 if _tpx <= _TP[3] else 3 if _tpx <= _TP[4] else 4
        _TL = [("很便宜", "#0a7d32", "#fff"), ("便宜", "#d9f2df", "#0a6b2c"), ("合理", "#eef0f3", "#555"), ("偏高", "#fff0dd", "#b35300"), ("非常高", "#ffd9b3", "#a04500")]
        _lo, _hi = _TP[0] * 0.95, _TP[4] * 1.03
        _pos = lambda v: max(0.0, min(100.0, (v - _lo) / (_hi - _lo) * 100))
        _segs = "".join(f"<i style='left:{_pos(a):.2f}%;width:{_pos(b) - _pos(a):.2f}%;background:{c}'></i>" for a, b, c in
                        [(_lo, _TP[0], "#0a7d32"), (_TP[0], _TP[1], "#8fd3a5"), (_TP[1], _TP[3], "#e3e6ea"), (_TP[3], _TP[4], "#f7c48c"), (_TP[4], _hi, "#f08c3c")])
        _tks = "".join(f"<span class=tvk style='left:{_pos(p):.2f}%'>{n}<br><b>{p:,.0f}</b></span>" for (n, _, _), p in zip(_TL, _TP))
        _t, _bg, _fg = _TL[_tlv]; _adv = "適合分批加碼" if _tlv <= 1 else "照常持有" if _tlv == 2 else "不追、不加碼"
        # ── 右側走勢圖:近 5 年週收盤 + 當時的 5 條估值帶(每週只用當時已知的 5 年資料)
        _B = pd.DataFrame({"c": _tw, **{f"b{k}": _tma * (1 + _rmu + k * _rsd) for k in (-2, -1, 0, 1, 2)}}).dropna().iloc[-260:]
        _W, _H, _L, _R, _T, _Bt = 640, 190, 46, 8, 8, 20
        _ymin, _ymax = float(_B.min().min()) * 0.97, float(_B.max().max()) * 1.02
        _n = len(_B); _X = lambda i: _L + i * (_W - _L - _R) / max(_n - 1, 1); _Y = lambda v: _T + (_ymax - v) / (_ymax - _ymin) * (_H - _T - _Bt)
        _pl = lambda col: " ".join(f"{_X(i):.1f},{_Y(v):.1f}" for i, v in enumerate(_B[col]))
        _zone = lambda a, b, c: (f"<polygon fill='{c}' points='" + " ".join(f"{_X(i):.1f},{_Y(v):.1f}" for i, v in enumerate(_B[a]))
                                 + " " + " ".join(f"{_X(i):.1f},{_Y(v):.1f}" for i, v in reversed(list(enumerate(_B[b])))) + "'/>")
        _g = (_zone("b-2", "b-1", "rgba(46,158,91,.16)") + _zone("b1", "b2", "rgba(240,140,60,.16)"))
        _step = (_ymax - _ymin) / 4; _mag = 10 ** int(np.floor(np.log10(_step))); _step = round(_step / _mag) * _mag
        _v = np.ceil(_ymin / _step) * _step
        while _v < _ymax:
            _g += f"<line x1={_L} x2={_W - _R} y1='{_Y(_v):.1f}' y2='{_Y(_v):.1f}' stroke='#eee'/><text x={_L - 4} y='{_Y(_v) + 3:.1f}' font-size=10 fill='#999' text-anchor=end>{_v / 1000:,.0f}k</text>"; _v += _step
        _yrs = sorted({d.year for d in _B.index})[1:]
        for _yy in _yrs:
            _i = int(np.searchsorted(_B.index, pd.Timestamp(_yy, 1, 1)))
            _g += f"<line x1='{_X(_i):.1f}' x2='{_X(_i):.1f}' y1={_T} y2={_H - _Bt} stroke='#f2f2f2'/><text x='{_X(_i):.1f}' y={_H - 6} font-size=10 fill='#999' text-anchor={'end' if _X(_i) > _W - _R - 14 else 'middle'}>{_yy}</text>"
        for _k, _c, _d in (("b-2", "#0a7d32", ""), ("b-1", "#5bbf7f", "4 3"), ("b0", "#888", "4 3"), ("b1", "#e8963c", "4 3"), ("b2", "#c0571b", "")):
            _g += f"<polyline fill=none stroke='{_c}' stroke-width=1.2 stroke-dasharray='{_d}' points='{_pl(_k)}'/>"
        _g += f"<polyline fill=none stroke='#1a5fb4' stroke-width=2 points='{_pl('c')}'/><circle cx='{_X(_n - 1):.1f}' cy='{_Y(_B.c.iloc[-1]):.1f}' r=3.5 fill='#1a5fb4'/>"
        _js = json.dumps({"d": [f"{d:%y/%m/%d}" for d in _B.index], "v": [[round(float(x)) for x in row] for row in _B[["c", "b-2", "b-1", "b0", "b1", "b2"]].to_numpy()]}, separators=(",", ":"))
        TV_HTML = ("<style>.tvrow{display:flex;gap:10px;align-items:stretch;margin:0 0 8px;flex-wrap:wrap}.tvv{flex:0 0 auto;width:470px;max-width:100%;box-sizing:border-box;border:1.5px solid #c9b8ec;border-radius:14px;padding:6px 14px 4px;background:#fcfaff;font-size:13px}"
                   ".tvc{flex:1 1 360px;min-width:0;box-sizing:border-box;border:1.5px solid #c9b8ec;border-radius:14px;padding:4px 10px 2px;background:#fff;position:relative;font-size:12px}.tvc svg{width:100%;height:auto;display:block}"
                   ".tvc .tvtp{display:none;position:absolute;top:22px;z-index:5;background:rgba(255,255,255,.96);border:1px solid #bbb;border-radius:6px;padding:2px 7px;font-size:11.5px;line-height:1.45;pointer-events:none;white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,.15)}"
                   ".tvh{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;cursor:pointer}"
                   ".tvl{display:inline-block;padding:1px 12px;border-radius:999px;font-weight:900;font-size:15px}.tvb{position:relative;height:74px}.tvb .bar{position:absolute;left:0;right:0;top:24px;height:10px;border-radius:5px;overflow:hidden}.tvb .bar i{position:absolute;top:0;bottom:0}"
                   ".tvk{position:absolute;top:38px;transform:translateX(-50%);text-align:center;font-size:11px;color:#666;white-space:nowrap;line-height:1.25}.tvk b{color:#333}.tvk:first-of-type{transform:none}.tvk:last-of-type{transform:translateX(-100%)}"
                   ".tvn{position:absolute;top:0;transform:translateX(-50%);font-size:11.5px;font-weight:900;color:#1a5fb4;white-space:nowrap}.tvn:after{content:'';display:block;width:0;border:6px solid transparent;border-top-color:#1a5fb4;margin:0 auto}"
                   ".tvd{display:none;font-size:12px;color:#555;border-top:1px dashed #d8cdee;padding:6px 0}.tvv.op .tvd{display:block}.tvd table{border-collapse:collapse}.tvd td,.tvd th{padding:1px 8px;text-align:right!important;white-space:nowrap}.tvd td:first-child,.tvd th:first-child{text-align:left!important}"
                   ".tvlg{display:flex;flex-wrap:wrap;gap:2px 10px;color:#666;font-size:11px}.tvlg i{display:inline-block;width:14px;height:0;border-top:2px solid;vertical-align:3px;margin-right:3px}</style>"
                   f"<div class=tvrow><div class=tvv id=tvv><div class=tvh onclick=\"document.getElementById('tvv').classList.toggle('op')\">💰 <b>加權估值燈</b> <span class=tvl style='background:{_bg};color:{_fg}'>{_t}</span>"
                   f"<b style='color:{_fg if _tlv != 2 else '#555'}'>{_adv}</b><small style='color:#888'>距合理價 {(_tpx / _TP[2] - 1) * 100:+.1f}%・點我看回測 ▾</small></div>"
                   f"<div class=tvb><span class=tvn style='left:{_pos(_tpx):.2f}%'>現在 {_tpx:,.0f}</span><div class=bar>{_segs}</div>{_tks}</div>"
                   "<div class=tvd><b>回測(加權指數 2006~2026 每週,只用當時已知資料)</b><table><tr><th>燈號</th><th>3 個月後</th><th>1 年後</th><th>1 年內再跌</th></tr>"
                   "<tr><td>很便宜</td><td>+2.3%(59%)</td><td><b>+29.4%(78%)</b></td><td>−16.8%</td></tr><tr><td>便宜</td><td>+3.1%(59%)</td><td><b>+15.1%(83%)</b></td><td>−11.8%</td></tr>"
                   "<tr><td>合理</td><td>+1.9%(66%)</td><td>+9.5%(64%)</td><td>−10.1%</td></tr><tr><td>偏高</td><td>+3.8%(71%)</td><td>+10.6%(81%)</td><td>−8.3%</td></tr>"
                   "<tr><td>非常高</td><td>+9.0%(95%)</td><td>+5.7%(70%)</td><td>−6.2%</td></tr><tr><td>全部</td><td>+2.7%(67%)</td><td>+11.4%(70%)</td><td>−10.2%</td></tr></table>"
                   "方法:週收盤距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ 換算價格(和 ETF 估值燈同一套)。便宜 1 年後較好,但短期不準、常再跌 1~2 成,分批不要一次買滿;偏高不是賣點;抓買點看 6/6 與落底組合。括號 = 上漲機率。歷史統計/回測,不是投資建議。</div></div>"
                   "<div class=tvc id=tvc><div class=tvlg><b style='color:#333'>📈 加權 5 年週線+估值帶</b><span><i style='border-color:#1a5fb4'></i>收盤</span><span><i style='border-color:#0a7d32'></i>很便宜</span><span><i style='border-color:#5bbf7f;border-top-style:dashed'></i>便宜</span>"
                   "<span><i style='border-color:#888;border-top-style:dashed'></i>合理</span><span><i style='border-color:#e8963c;border-top-style:dashed'></i>偏高</span><span><i style='border-color:#c0571b'></i>非常高</span></div>"
                   f"<svg id=tvsv viewBox='0 0 {_W} {_H}'>{_g}<line id=tvcl y1={_T} y2={_H - _Bt} stroke='#999' stroke-dasharray='2 2' style='display:none'/></svg><div class=tvtp id=tvtp></div></div></div>"
                   "<script>(function(){var D=" + _js.replace("<", "\\u003c") + f",L={_L},R={_R},W={_W},sv=document.getElementById('tvsv'),tp=document.getElementById('tvtp'),cl=document.getElementById('tvcl'),"
                   "N=['很便宜','便宜','合理','偏高','非常高'];function lv(a){var c=a[0];return c<=a[1]?0:c<=a[2]?1:c<=a[4]?2:c<=a[5]?3:4}"
                   "function mv(e){var r=sv.getBoundingClientRect(),x=(e.touches?e.touches[0].clientX:e.clientX)-r.left,s=r.width/W,i=Math.round((x/s-L)/((W-L-R)/(D.d.length-1)));i=Math.max(0,Math.min(D.d.length-1,i));var a=D.v[i],px=(L+i*(W-L-R)/(D.d.length-1));"
                   "cl.setAttribute('x1',px);cl.setAttribute('x2',px);cl.style.display='';tp.innerHTML='<b>'+D.d[i]+'</b> 收 <b style=\"color:#1a5fb4\">'+a[0].toLocaleString()+'</b> → '+N[lv(a)]+'<br><small>便宜 '+a[2].toLocaleString()+'・合理 '+a[3].toLocaleString()+'・偏高 '+a[4].toLocaleString()+'</small>';"
                   "tp.style.display='block';var l=px*s+10;if(l+tp.offsetWidth>r.width)l=px*s-tp.offsetWidth-10;tp.style.left=Math.max(0,l)+'px'}"
                   "sv.addEventListener('mousemove',mv);sv.addEventListener('touchstart',mv,{passive:true});sv.addEventListener('touchmove',mv,{passive:true});sv.addEventListener('mouseleave',function(){tp.style.display='none';cl.style.display='none'});"
                   "function fit(){var k=document.querySelector('.kdchip'),v=document.getElementById('tvv');if(!k||!v)return;var w=k.getBoundingClientRect().width;v.style.width=(innerWidth<720?'100%':Math.max(380,Math.round(w))+'px');var q=document.querySelector('.qstrip'),rw=v.parentNode;if(!q)return;rw.style.maxWidth='';if(innerWidth<720)return;var t=q.getBoundingClientRect().top,rt=0;[].forEach.call(q.parentNode.children,function(c){var r=c.getBoundingClientRect();if(Math.abs(r.top-t)<8)rt=Math.max(rt,r.right)});var mg=document.getElementById('mgc');if(mg&&Math.abs(mg.getBoundingClientRect().top-t)<12)rt=Math.max(rt,mg.getBoundingClientRect().right);if(rt)rw.style.maxWidth=Math.max(Math.round(rt-rw.getBoundingClientRect().left),Math.round(w)+400)+'px'}"
                   "fit();addEventListener('resize',fit);addEventListener('load',fit)})()</script>")
        # ── 🔮 未來 3/6/12 個月可能範圍:歷史上估值燈同一燈號的週,之後 1 年走勢疊起來(歷史推算,不是預測)
        try:
            _zz = (_tdv - _rmu) / _rsd; _lvs = pd.cut(_zz, [-99, -2, -1, 1, 2, 99], labels=False)
            _cur = _lvs.iloc[-1]; _twv = _tw.to_numpy()
            _ix = [i for i in range(len(_tw) - 52) if _lvs.iloc[i] == _cur]
            if len(_ix) >= 20:
                _ep = 1 + sum(1 for a, b in zip(_ix, _ix[1:]) if b - a > 8)
                _PP = np.array([_twv[i:i + 53] / _twv[i] for i in _ix]); _Q = np.percentile(_PP, [10, 25, 50, 75, 90], axis=0)
                _d0 = m.index[-1]; _hs = _tw.iloc[-53:].copy(); _hs.iloc[-1] = _tpx
                _fu = [_d0 + pd.Timedelta(weeks=k) for k in range(53)]
                FW, FH, FL, FR, FT, FB = 760, 300, 52, 92, 14, 26
                _x0, _x1 = _hs.index[0], _fu[-1]
                _FX = lambda d: FL + (d - _x0) / (_x1 - _x0) * (FW - FL - FR)
                _fmin = min(float(_hs.min()), _tpx * _Q[0].min()) * 0.97; _fmax = max(float(_hs.max()), _tpx * _Q[4].max()) * 1.02
                _FY = lambda v: FT + (_fmax - v) / (_fmax - _fmin) * (FH - FT - FB)
                _fp = lambda vs, ds: " ".join(f"{_FX(d):.1f},{_FY(v):.1f}" for d, v in zip(ds, vs))
                _fb = lambda lo, hi, c: f"<polygon fill='{c}' points='{_fp(_tpx * _Q[lo], _fu)} {_fp((_tpx * _Q[hi])[::-1], _fu[::-1])}'/>"
                _fg = ""; _st = 5000 if _fmax - _fmin > 15000 else 2000; _v = np.ceil(_fmin / _st) * _st
                while _v < _fmax:
                    _fg += f"<line x1='{FL}' x2='{FW - FR}' y1='{_FY(_v):.1f}' y2='{_FY(_v):.1f}' stroke='#eee'/><text x='{FL - 4}' y='{_FY(_v) + 3:.1f}' font-size='10.5' fill='#999' text-anchor='end'>{_v / 1000:.0f}k</text>"; _v += _st
                _fg += _fb(0, 4, "rgba(26,95,180,.12)") + _fb(1, 3, "rgba(26,95,180,.22)")
                _fg += f"<line x1='{_FX(_d0):.1f}' x2='{_FX(_d0):.1f}' y1='{FT}' y2='{FH - FB}' stroke='#999' stroke-dasharray='3 3'/><text x='{_FX(_d0) + 4:.1f}' y='{FT + 10}' font-size='10.5' fill='#888'>今天 {_d0:%m/%d}</text>"
                _fg += f"<polyline fill='none' stroke='#1a5fb4' stroke-width='2' points='{_fp(_hs.values, _hs.index)}'/><polyline fill='none' stroke='#1a5fb4' stroke-width='1.6' stroke-dasharray='5 4' points='{_fp(_tpx * _Q[2], _fu)}'/>"
                _frow = ""; _fsum = []
                for _h, _nm in ((13, "3 個月"), (26, "6 個月"), (52, "12 個月")):
                    _xx = _FX(_fu[_h]); _up = float((_PP[:, _h] > 1).mean() * 100)
                    _fg += (f"<line x1='{_xx:.1f}' x2='{_xx:.1f}' y1='{_FY(_tpx * _Q[4][_h]):.1f}' y2='{_FY(_tpx * _Q[0][_h]):.1f}' stroke='#1a5fb4' stroke-width='1'/>"
                            f"<circle cx='{_xx:.1f}' cy='{_FY(_tpx * _Q[2][_h]):.1f}' r='3.5' fill='#1a5fb4'/><text x='{_xx:.1f}' y='{FH - 8}' font-size='10.5' fill='#555' text-anchor='middle'>{_nm}</text>")
                    _pc = lambda k: f"{_tpx * _Q[k][_h]:,.0f}"; _pr = lambda k: f"{(_Q[k][_h] - 1) * 100:+.0f}%"
                    _frow += (f"<tr><td class=fcn>{_nm}後<small>{_fu[_h]:%Y/%m}</small></td><td data-l='悲觀 10%'>{_pc(0)}<small>{_pr(0)}</small></td>"
                              f"<td data-l='一半落在'>{_pc(1)}~{_pc(3)}<small>{_pr(1)} ~ {_pr(3)}</small></td><td data-l='中位數'><b>{_pc(2)}</b><small>{(_Q[2][_h] - 1) * 100:+.1f}%</small></td>"
                              f"<td data-l='樂觀 10%'>{_pc(4)}<small>{_pr(4)}</small></td><td data-l='上漲機率'><b>{_up:.0f}%</b></td></tr>")
                    _fsum.append(f"{_nm} <b>{_pc(2)}</b>")
                for _k, _lb in ((4, "樂觀 10%"), (2, "中位數"), (0, "悲觀 10%")):
                    _fg += f"<text x='{FW - FR + 6}' y='{_FY(_tpx * _Q[_k][-1]) + 4:.1f}' font-size='11' fill='#1a5fb4' font-weight='{700 if _k == 2 else 400}'>{_lb} {_tpx * _Q[_k][-1] / 1000:.1f}k</text>"
                _NM = _TL[int(_cur)][0]
                _fhv = [f"{d:%Y/%m/%d}\n收盤 {v:,.0f}" for d, v in zip(_hs.index[:-1], _hs.values[:-1])] + [f"{_d0:%Y/%m/%d}(今天)\n收盤 {_tpx:,.0f}"]
                _fhv += [f"{_fu[k]:%Y/%m/%d}(第 {k} 週・推算)\n樂觀 10% {_tpx * _Q[4][k]:,.0f}({(_Q[4][k] - 1) * 100:+.0f}%)\n中位數 {_tpx * _Q[2][k]:,.0f}({(_Q[2][k] - 1) * 100:+.1f}%)\n一半落在 {_tpx * _Q[1][k]:,.0f}~{_tpx * _Q[3][k]:,.0f}\n悲觀 10% {_tpx * _Q[0][k]:,.0f}({(_Q[0][k] - 1) * 100:+.0f}%)" for k in range(1, 53)]
                _fhv = hv(_FX(_x0), _FX(_x1), FW, _fhv)
                TV_HTML = TV_HTML.replace("</div></div><script>(function(){var D=", "</div>"
                    "<style>.fcb{flex:1 1 100%;min-width:0;box-sizing:border-box;border:1.5px solid #1a5fb4;border-radius:14px;background:#fff;padding:5px 14px;font-size:13px}.fcb>summary{cursor:pointer;list-style:none;display:flex;flex-wrap:wrap;gap:2px 10px;align-items:center}.fcb>summary::-webkit-details-marker{display:none}"
                    ".fcb>summary small{color:#888}.fcb[open]>summary .fca{transform:rotate(180deg)}.fca{display:inline-block;color:#1a5fb4;font-weight:900}.fcb svg{width:100%;height:auto;display:block}.fclg{color:#666;font-size:11.5px;display:flex;gap:2px 12px;flex-wrap:wrap;margin-top:4px}.fclg i{display:inline-block;width:16px;height:9px;vertical-align:-1px;margin-right:3px}"
                    ".fct{border-collapse:collapse;width:100%;font-size:12.5px;margin-top:4px}.fct td,.fct th{padding:3px 6px;border-bottom:1px solid #eee;text-align:right;white-space:nowrap}.fct td:first-child,.fct th:first-child{text-align:left}.fct small{display:block;color:#888;font-size:10.5px}"
                    ".fcnt{background:#fff8e1;border:1px solid #f0d48a;border-radius:8px;padding:5px 9px;margin:6px 0 4px;font-size:12px;color:#6b4e00;line-height:1.55}"
                    "@media(max-width:640px){.fct tr:first-child{display:none}.fct,.fct tbody,.fct tr,.fct td{display:block;width:auto}.fct tr{display:grid;grid-template-columns:1fr 1fr;gap:2px 10px;border:1px solid #dde5f2;border-radius:10px;padding:6px 10px;margin:6px 0}"
                    ".fct td{border:0;padding:1px 0;text-align:left!important;white-space:normal}.fct td.fcn{grid-column:1/-1;font-weight:800;font-size:14px;color:#1a5fb4}.fct td.fcn small{display:inline;margin-left:6px}.fct td[data-l]:before{content:attr(data-l);display:block;font-size:10.5px;color:#888}}</style>"
                    f"<details class=fcb><summary>🔮 <b>未來 3 / 6 / 12 個月可能範圍</b><small>(歷史推算,不是預測)</small><span>中位數:{'・'.join(_fsum)}</span><span class=fca>▾</span></summary>"
                    f"<div class=fclg><span><i style='background:#1a5fb4;height:2px'></i>過去 1 年</span><span><i style='border-top:2px dashed #1a5fb4;height:0'></i>歷史中位數</span><span><i style='background:rgba(26,95,180,.3)'></i>一半的情況(25~75%)</span><span><i style='background:rgba(26,95,180,.12)'></i>八成的情況(10~90%)</span></div>"
                    f"<svg viewBox='0 0 {FW} {FH}'{_fhv}>{_fg}</svg><table class=fct><tr><th>從今天 {_tpx:,.0f} 起</th><th>悲觀 10%</th><th>一半落在</th><th>中位數</th><th>樂觀 10%</th><th>上漲機率</th></tr>{_frow}</table>"
                    f"<div class=fcnt><b>怎麼算的</b>:找出歷史上估值燈也是「{_NM}」的 {len(_ix)} 週(約 {_ep} 段行情),把每一次之後 1 年的走勢疊起來,換算成從今天 {_tpx:,.0f} 出發的價格範圍。"
                    f"<br><b>要注意</b>:只有 {_ep} 段行情,樣本很少;範圍很寬代表結果差很多;沒有考慮新聞、利率、政策。這是「歷史上類似位置之後發生過什麼」,<b>不是 AI 預測,也不保證會照這樣走</b>,進出場還是看 6/6 與落底組合。歷史統計/回測,不是投資建議。</div></details>"
                    "</div><script>(function(){var D=", 1)
        except Exception as e:
            print("未來範圍失敗", e)
    except Exception as e:
        print("加權估值燈失敗", e)
    # ── 📐 大盤本益比位置(月底,2005/9 起):當月本益比在「當時以前」歷史的百分位;最高 20% 回測之後 12 個月 +23.9%、勝率 91%(2026-12-26)
    PE_CHIP = PE_HTML = ""; PEV = {}
    try:
        pe_mkt.run(daily=True, budget=150)                   # 每天補最新一天的大盤本益比、淨值比(抓不到就沿用舊的)
    except Exception as e:
        print("大盤本益比更新失敗", e)
    try:
        _pe = pd.read_csv("data/mkt_pe.csv", parse_dates=["date"]).set_index("date")["pe"].astype(float).dropna()
        _pp = pd.Series([(_pe.iloc[:i + 1] <= _pe.iloc[i]).mean() if i >= 59 else np.nan for i in range(len(_pe))], index=_pe.index)
        _pn, _pq = float(_pe.iloc[-1]), float(_pp.iloc[-1]); _thr = float(np.percentile(_pe, 80)); _hi = _pq >= 0.8
        _run = 0
        for _v in _pp.iloc[::-1]:
            if _v == _v and _v >= 0.8: _run += 1
            else: break
        _W, _H, _L, _R, _T, _B = 760, 190, 40, 70, 8, 20; _n = len(_pe)
        _X = lambda i: _L + i * (_W - _L - _R) / (_n - 1); _Y = lambda v: _T + (32 - v) / (32 - 5) * (_H - _T - _B)
        _g = "".join(f"<line x1='{_L}' x2='{_W - _R}' y1='{_Y(v):.1f}' y2='{_Y(v):.1f}' stroke='#eee'/><text x='{_L - 4}' y='{_Y(v) + 3:.1f}' font-size='10' fill='#999' text-anchor='end'>{v}倍</text>" for v in (10, 15, 20, 25, 30))
        _bw = (_W - _L - _R) / (_n - 1)
        for i, v in enumerate(_pp):
            if v == v and v >= 0.8:
                _g += f"<rect x='{_X(i) - _bw / 2:.1f}' y='{_T}' width='{_bw + .3:.1f}' height='{_H - _T - _B}' fill='rgba(192,57,43,.06)'/><rect x='{_X(i) - _bw / 2:.1f}' y='{_H - _B - 4}' width='{_bw + .3:.1f}' height='4' fill='rgba(192,57,43,.55)'/>"
        for i, d in enumerate(_pe.index):
            if d.month == 1 and d.year % 3 == 0: _g += f"<text x='{_X(i):.1f}' y='{_H - 6}' font-size='10' fill='#999' text-anchor='middle'>{d.year}</text>"
        for q, c in ((50, "#888"), (80, "#c0392b")):
            _v = float(np.percentile(_pe, q)); _g += f"<line x1='{_L}' x2='{_W - _R}' y1='{_Y(_v):.1f}' y2='{_Y(_v):.1f}' stroke='{c}' stroke-dasharray='4 3'/><text x='{_W - _R + 4}' y='{_Y(_v) + 3:.1f}' font-size='10.5' fill='{c}' font-weight='700'>{'中位' if q == 50 else '80%'} {_v:.1f}倍</text>"
        _g += "<polyline fill='none' stroke='#6a3fb5' stroke-width='1.6' points='" + " ".join(f"{_X(i):.1f},{_Y(v):.1f}" for i, v in enumerate(_pe)) + f"'/><circle cx='{_X(_n - 1):.1f}' cy='{_Y(_pn):.1f}' r='3.5' fill='#6a3fb5'/>"
        _phv = "" and hv(_X(0), _X(_n - 1), _W, [f"{d:%Y/%m}\n本益比 {v:.1f} 倍" + (f"\n當時歷史位置 {q:.0%}" + ("・最高 20%" if q >= 0.8 else "・最低 20%" if q <= 0.2 else "") if q == q else "\n(資料未滿 5 年,不算位置)") for d, v, q in zip(_pe.index, _pe, _pp)])
        PEV = dict(pe=_pn, q=_pq, thr=_thr, run=_run, pp=_pp)
        _tag = f"最高 20%・連 {_run} 個月" if _hi else ("偏高" if _pq >= 0.6 else "中間" if _pq >= 0.4 else "偏低" if _pq >= 0.2 else "最低 20%")
        PE_CHIP = (f"<a href='#pecard' onclick=\"var e=document.getElementById('pecard');if(e){{event.preventDefault();e.open=true;e.scrollIntoView({{behavior:'smooth',block:'center'}})}}\" "
                   f"title='大盤本益比(月底){_pn:.1f} 倍,在 2005 年以來 {_pq:.0%} 位置;最高 20% 門檻約 {_thr:.1f} 倍。回測:最高 20% 之後 12 個月平均 +23.9%、勝率 91%、賺賠比 3.6(本益比高常是獲利谷底,不是該賣);點一下看圖與回測' "
                   f"style='display:block;padding:5px 12px;border-radius:999px;background:#f3eefb;border:1px solid #c9b8ec;color:#5a32a3;font-size:13px;font-weight:700;text-decoration:none'>📐 大盤本益比 {_pn:.1f} 倍・歷史 {_pq:.0%}<small style='font-weight:400'>({_tag})</small></a>")
        PE_HTML = pe_mkt.card(m["台股收盤價"].astype(float), hv)     # 本益比 / 淨值比 位置圖 + 河流圖(2026-12-28)
    except Exception as e:
        print("大盤本益比位置失敗", e)
    TV_HTML += PE_HTML
    # ── 🎼 五線譜 + 🛤 樂活通道(2026-12-26):五線 = 近 3.5 年每日收盤線性回歸 ± 1σ/2σ;樂活 = 週收盤 20 週均線 ± 2σ
    FL_HTML = ""; FLV = {}
    try:
        _c = m["台股收盤價"].dropna().astype(float); _N = int(252 * 3.5); _y = _c.iloc[-_N:].to_numpy(); _x = np.arange(len(_y))
        _a, _b = np.polyfit(_x, _y, 1); _tr = _a * _x + _b; _sd = float(np.std(_y - _tr)); _z = float((_y[-1] - _tr[-1]) / _sd)
        _wk = _c.resample("W-FRI").last().dropna(); _wma = _wk.rolling(20).mean(); _wsd = _wk.rolling(20).std()
        _up, _mid, _lo = float(_wma.iloc[-1] + 2 * _wsd.iloc[-1]), float(_wma.iloc[-1]), float(_wma.iloc[-1] - 2 * _wsd.iloc[-1]); _ch = (float(_wk.iloc[-1]) - _lo) / (_up - _lo)
        FLV = dict(z=_z, ch=_ch, px=float(_y[-1]), L={k: float(_tr[-1] + k * _sd) for k in (-2, -1, 0, 1, 2)}, up=_up, mid=_mid, lo=_lo)
        def _svg(series, labels, fills, n, tips, w=760, h=200, step=5000):
            L, R, T, B = 44, 96, 8, 20; allv = [v for s in series for v in s[0]]; mn, mx = min(allv) * 0.97, max(allv) * 1.02
            X = lambda i: L + i * (w - L - R) / (n - 1); Y = lambda v: T + (mx - v) / (mx - mn) * (h - T - B)
            g = ""; v = np.ceil(mn / step) * step
            while v < mx: g += f"<line x1='{L}' x2='{w - R}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='#eee'/><text x='{L - 4}' y='{Y(v) + 3:.1f}' font-size='10' fill='#999' text-anchor='end'>{v / 1000:.0f}k</text>"; v += step
            for (a, b, c) in fills:
                g += f"<polygon fill='{c}' points='" + " ".join(f"{X(i):.1f},{Y(q):.1f}" for i, q in enumerate(a)) + " " + " ".join(f"{X(i):.1f},{Y(q):.1f}" for i, q in reversed(list(enumerate(b)))) + "'/>"
            for (vals, col, dash, wd), lab in zip(series, labels):
                g += f"<polyline fill='none' stroke='{col}' stroke-width='{wd}' stroke-dasharray='{dash}' points='" + " ".join(f"{X(i):.1f},{Y(q):.1f}" for i, q in enumerate(vals)) + "'/>"
                if lab: g += f"<text x='{w - R + 4}' y='{Y(vals[-1]) + 3:.1f}' font-size='10.5' fill='{col}' font-weight='700'>{lab}</text>"
            g += f"<circle cx='{X(n - 1):.1f}' cy='{Y(series[-1][0][-1]):.1f}' r='3.5' fill='#1a5fb4'/>"
            return f"<svg viewBox='0 0 {w} {h}' style='width:100%;height:auto;display:block'{hv(L, w - R, w, tips)}>{g}</svg>"
        _ix = list(range(0, len(_y), 3)) + ([len(_y) - 1] if (len(_y) - 1) % 3 else [])   # 畫圖每 3 天取一點(檔案小一點)
        _Ls = {k: [float(_tr[i] + k * _sd) for i in _ix] for k in (2, 1, 0, -1, -2)}; _yd = [float(_y[i]) for i in _ix]
        _s1 = _svg([(_Ls[2], "#c0392b", "", 1.2), (_Ls[1], "#e8963c", "4 3", 1.2), (_Ls[0], "#666", "", 1.2), (_Ls[-1], "#5bbf7f", "4 3", 1.2), (_Ls[-2], "#0a7d32", "", 1.2), (_yd, "#1a5fb4", "", 1.6)],
                   [f"極度樂觀 {_Ls[2][-1]:,.0f}", f"樂觀 {_Ls[1][-1]:,.0f}", f"趨勢 {_Ls[0][-1]:,.0f}", f"悲觀 {_Ls[-1][-1]:,.0f}", f"極度悲觀 {_Ls[-2][-1]:,.0f}", ""],
                   [(_Ls[-1], _Ls[-2], "rgba(46,158,91,.12)"), (_Ls[2], _Ls[1], "rgba(232,150,60,.12)")], len(_yd),
                   [f"{_c.index[len(_c) - len(_y) + i]:%Y/%m/%d}\n收盤 {_yd[j]:,.0f}(趨勢線 {(_y[i] - _tr[i]) / _sd:+.1f}σ)\n極度樂觀 {_Ls[2][j]:,.0f}\n樂觀 {_Ls[1][j]:,.0f}\n趨勢 {_Ls[0][j]:,.0f}\n悲觀 {_Ls[-1][j]:,.0f}\n極度悲觀 {_Ls[-2][j]:,.0f}" for j, i in enumerate(_ix)])
        _ws = _wk.iloc[-182:]; _u = list((_wma + 2 * _wsd).iloc[-182:]); _md = list(_wma.iloc[-182:]); _lw = list((_wma - 2 * _wsd).iloc[-182:])
        _s2 = _svg([(_u, "#c0392b", "", 1.2), (_md, "#666", "", 1.2), (_lw, "#0a7d32", "", 1.2), (list(_ws), "#1a5fb4", "", 1.6)],
                   [f"上軌 {_u[-1]:,.0f}", f"中軌 {_md[-1]:,.0f}", f"下軌 {_lw[-1]:,.0f}", ""], [(_u, _lw, "rgba(106,63,181,.07)")], len(_ws),
                   [f"{min(d, _c.index[-1]):%Y/%m/%d} 當週\n收盤 {c:,.0f}(通道位置 {(c - b) / (a - b):.0%})\n上軌 {a:,.0f}\n中軌 {q:,.0f}\n下軌 {b:,.0f}" for d, c, a, q, b in zip(_ws.index, _ws, _u, _md, _lw)])
        _R = [("全部", "+2.2%(64%)", "+11.4%(69%)", "1.6", "−16%"), ("五線 ≤ −2σ 極度悲觀", "+0.5%(55%)", "<b>+23.7%(89%)</b>", "2.3", "−0%"), ("五線 −2~−1σ 悲觀", "+4.7%(68%)", "+11.1%(80%)", "0.9", "−8%"),
              ("五線 ≥ +2σ 極度樂觀", "+6.4%(72%)", "+2.9%(56%)", "1.1", "<b>−24%</b>"), ("樂活 下軌附近(≤20%)", "<b>−0.8%(52%)</b>", "+16.0%(71%)", "2.0", "−10%"),
              ("兩個都低(五線 ≤ −1σ 且樂活 ≤ 20%)", "−1.3%(49%)", "+17.2%(78%)", "1.5", "−8%"), ("<b>🟢 五線 ≤ −1σ + 樂活回中間以上</b>", "<b>+5.2%(69%)</b>", "<b>+17.6%(89%)</b>", "1.3", "<b>−3%</b>"),
              ("兩個都高(五線 ≥ +1σ 且樂活 ≥ 80%)", "+3.6%(65%)", "+7.2%(66%)", "1.3", "−17%"), ("五線 ≤ −1σ + 6/6 持有中(26 筆)", "+16.0%(92%)", "+29.9%(96%)", "11.4", "+9%")]
        FL_HTML = ("<details id=flcard class=fcb open style='margin:0 0 8px;border-color:#1a5fb4'><summary>🎼 <b>五線譜 + 🛤 樂活通道</b><small>(五線看長線便宜、樂活看跌勢停了沒)</small>"
                   f"<span>五線 <b>{_z:+.2f}σ</b>・樂活 <b>{_ch:.0%}</b></span><span class=fca>▾</span></summary>"
                   "<div style='font-size:12.5px;margin:4px 0 0'><b>🎼 五線譜</b><small style='color:#888'>(近 3.5 年每日收盤的線性回歸 ± 1σ / 2σ)</small></div>" + _s1 +
                   "<div style='font-size:12.5px;margin:6px 0 0'><b>🛤 樂活通道</b><small style='color:#888'>(週收盤,20 週均線 ± 2σ)</small></div>" + _s2 +
                   "<details style='margin-top:6px;border:1px solid #c9d6ea;border-radius:10px;padding:3px 10px;background:#f7f9fd'><summary style='cursor:pointer;color:#1a5fb4;font-weight:700;font-size:13px'>📖 怎麼搭配・回測表(含賺賠比)▾</summary>"
                   "<table class=fct><tr><th>條件(每週一筆)</th><th>3 個月後</th><th>12 個月後</th><th>12 個月<br>賺賠比</th><th>12 個月<br>最差一成</th></tr>"
                   + "".join(f"<tr><td class=fcn>{r[0]}</td><td data-l='3 個月後'>{r[1]}</td><td data-l='12 個月後'>{r[2]}</td><td data-l='12 個月賺賠比'>{r[3]}</td><td data-l='12 個月最差一成'>{r[4]}</td></tr>" for r in _R) + "</table>"
                   + "<div class=fcnt><b>怎麼搭配</b>:① 先看五線譜跌到「悲觀」(−1σ)以下 = 長線夠便宜,開始準備;② 再看樂活通道:還貼著下軌 = 跌勢沒停,先等;回到通道 20% 以上再分批買(3 個月內較不會再被套,1 年勝率 89%);"
                     "③ 兩個都在高檔不追(不是賣點,但最差一成 −17%);④ 搭配 6/6,6/6 出場中仍以 6/6 為準。括號 = 勝率。"
                     "<b>回測</b>:2007~2026 每週一筆(988 筆),五線譜每次只用當時以前 3.5 年重畫,扣成本 0.47%;前後兩段(2007~16、2017~26)結論相同,後段報酬較高(多頭)。每週一筆、看 12 個月,相鄰筆數高度重疊;"
                     "12 個月賺賠比只有 1.3~2.3,好組合主要靠勝率高。歷史統計/回測,不是投資建議。</div></details></details>")
    except Exception as e:
        print("五線譜/樂活通道失敗", e)
    TV_HTML += FL_HTML
    # ── 籌碼・均線區三顆按鈕旁的重點數字(2026-12-26)
    GX = {"ma": "", "inst": "", "mg": ""}
    _gxs = lambda t, c="#555": f"<span style='display:inline-block;margin-left:8px;padding:1px 8px;border-radius:999px;background:#fff;border:1px solid #d6dbe3;color:{c};font-size:12px;font-weight:700;white-space:nowrap'>{t}</span>"
    _pc = lambda v: "#d9534f" if v > 0 else "#2e9e5b" if v < 0 else "#555"
    try:
        _m220 = m["220日均線"].dropna(); _c0 = float(m["台股收盤價"].iloc[-1]); _d = _c0 / float(_m220.iloc[-1]) - 1
        _dif = _m220.diff().dropna().to_numpy(); _u = _dif[-1] > 0; _n = 0
        for _x in _dif[::-1]:
            if (_x > 0) == _u and _x != 0: _n += 1
            else: break
        GX["ma"] = _gxs(f"{'站上' if _d >= 0 else '跌破'}年線 {_d:+.1%}・年線{'上揚' if _u else '下彎'} {_n} 日", _pc(_d))
    except Exception as e:
        print("籌碼區:年線摘要失敗", e)
    try:
        _ih = pd.read_csv("data/inst_hist.csv", dtype={"date": str}).dropna()
        _il = _ih.iloc[-1]; _f = _ih["外資"].astype(float).to_numpy(); _s = np.sign(_f[-1]); _k = 0
        for _x in _f[::-1]:
            if np.sign(_x) == _s and _x != 0: _k += 1
            else: break
        GX["inst"] = _gxs(f"{_il.date[4:6]}/{_il.date[6:]} 合計 {float(_il['合計']):+,.0f} 億・外資 {float(_il['外資']):+,.0f}(連{'買' if _s > 0 else '賣'} {_k} 天)・投信 {float(_il['投信']):+,.0f}・自營商 {float(_il['自營商']):+,.0f}", _pc(float(_il["合計"])))
    except Exception as e:
        print("籌碼區:法人摘要失敗", e)
    try:
        _mb = pd.read_csv("data/margin_bal.csv", parse_dates=["date"]).set_index("date").iloc[:, 0].dropna()
        _mr = pd.read_csv("data/margin_ratio.csv", parse_dates=["date"]).set_index("date")["ex_etf"].dropna()
        _b0, _b1 = float(_mb.iloc[-1]), float(_mb.iloc[-2])
        GX["mg"] = _gxs(f"{_mb.index[-1]:%m/%d} 餘額 {_b0:,.0f} 億・比前一日 {_b0 - _b1:+,.1f} 億・維持率 {float(_mr.iloc[-1]):.0f}%", _pc(_b0 - _b1))
    except Exception as e:
        print("籌碼區:融資摘要失敗", e)
    crash = crash_html(pd.DataFrame({"Low": m["最低價"], "Close": m["台股收盤價"], "MA": m["220日均線"]}))
    # 標題旁:MA220 負乖離 −10%~−45% 對應指數(歷史:一般股災底約 −20~−23%,2000/2008 大空頭 −41~−45%)
    _ma, _cl = float(now["220日均線"]), float(m["台股收盤價"].iloc[-1])
    _tip = {-0.10: "止跌訊號的乖離門檻(≤−10%);2018 年最深約 −12%", -0.20: "2015/2020/2022/2025 股災底約 −20~−23%", -0.40: "2000 年最大 −40.9%", -0.45: "2008 年最大 −44.5%"}
    _mad = m["220日均線"].diff().dropna().to_numpy(); _up = _mad[-1] > 0; _mr = 0
    for _x in _mad[::-1]:
        if (_x > 0) == _up and _x != 0: _mr += 1
        else: break
    _ma20 = float(m["220日均線"].iloc[-1] / m["220日均線"].iloc[-21] - 1)
    _out, _cl = float(m["台股收盤價"].iloc[-220]), float(m["台股收盤價"].iloc[-1])      # 明天會被移出均線的那一天收盤
    # 扣抵值:第 k 天(k=1 明日、2 後天、3 大後天)MA220 會移出 220 天前那天的收盤;當天收盤低於扣抵值 → 均線下降,高於 → 上升
    #   台股單日漲跌幅上限 10%,第 k 天最低只能到 收盤×0.9^k、最高到 收盤×1.1^k,據此判斷最快哪一天可能轉向
    _cs = m["台股收盤價"].to_numpy()
    _ded = [float(_cs[-220 + k - 1]) for k in (1, 2, 3)]
    _lim = [_cl * (0.9 ** k if _up else 1.1 ** k) for k in (1, 2, 3)]
    _can = [(_lim[k] < _ded[k]) if _up else (_lim[k] > _ded[k]) for k in range(3)]
    _first = next((k + 1 for k in range(3) if _can[k]), None)
    _nm = ["明日", "後天", "大後天"]; _sym = "&lt;" if _up else "&gt;"; _act = "轉跌" if _up else "轉升"
    _wc = "#2e9e5b" if _up else "#d9534f"
    # 往後第幾個交易日起,扣抵值開始高於(年線上升時)/低於(下降時)今天收盤:指數不動的話,年線從那天起轉向
    _di = m.index
    _pk = next((k for k in range(1, 220) if ((_cs[-220 + k - 1] > _cl) if _up else (_cs[-220 + k - 1] < _cl))), None)
    if _pk:
        _press = (f"<div class=prs title='扣抵值=第 k 天要被移出 MA220 的那天收盤。指數若停在今天的收盤,從這天起年線開始{_act}'>"
                  f"📅 第 <b>{_pk}</b> 個交易日起扣抵值{'高' if _up else '低'}於今收"
                  f"(扣 {_di[-220 + _pk - 1]:%Y/%m/%d} 的 {_cs[-220 + _pk - 1]:,.0f})→ 年線開始有{'下彎' if _up else '上彎'}壓力</div>")
    else:
        _press = f"<div class=prs>📅 未來 220 天扣抵值都{'低' if _up else '高'}於今收,指數不動年線也會持續{'上升' if _up else '下降'}</div>"
    mk_deduct = (f"<div class=ded title='扣抵值=第 k 天會被移出 MA220 的那一天收盤。當天收盤{'低' if _up else '高'}於扣抵值,MA220 就{_act};"
                 f"台股單日漲跌幅上限 10%,所以第 k 天最{'低' if _up else '高'}只能到 今收×{'0.9' if _up else '1.1'}^k'>"
                 "<table><tr><th></th>" + "".join(f"<th>{n}</th>" for n in _nm) + "</tr>"
                 f"<tr><td>收盤{_sym}扣抵 → {_act}</td>" + "".join(f"<td><b style='color:{_wc}'>{d:,.0f}</b><br><small>{d / _cl - 1:+.1%}</small></td>" for d in _ded) + "</tr>"
                 f"<tr><td>{'跌' if _up else '漲'}停極限</td>" + "".join(f"<td>{l:,.0f}</td>" for l in _lim) + "</tr></table>"
                 + (f"<b style='color:{_wc}'>⚠ 最快{_nm[_first - 1]}可能{_act}</b>" if _first else
                    f"<span style='color:var(--mut)'>3 天內即使連續{'跌' if _up else '漲'}停,MA220 也不會{_act}</span>") + _press + "</div>")
    ma_run = (f"<div class=mar title='MA220 每天跟前一天比:上升紅字、下降綠字;20 日斜率 {_ma20:+.2%}'>MA220 "
              f"<b style='color:{'#d9534f' if _up else '#2e9e5b'}'>{'↑ 連升' if _up else '↓ 連跌'} {_mr} 日</b>"
              f"・20日 <b style='color:{'#d9534f' if _ma20 > 0 else '#2e9e5b'}'>{_ma20:+.2%}</b>"
              # 明天 MA220 = 今天 MA220 + (明日收盤 − 220 天前那天收盤)/220 → 明日收盤高於「被移出的那天收盤」均線就上升
              + mk_deduct + "</div>")
    # 高檔區:六次一般股災前最高收盤日的 MA220 正乖離(平均 ±1σ)
    try:
        _pv = []
        for _a, _b in CRASH_WIN:
            _w = m.loc[_a:_b]; _t = _w["最低價"].idxmin()
            _p = m["台股收盤價"].loc[pd.Timestamp(_a) - pd.DateOffset(years=1):_t].idxmax()
            _pv.append(float(m["台股收盤價"][_p] / m["220日均線"][_p] - 1))
        _hm, _hs = float(np.mean(_pv)), float(np.std(_pv, ddof=1))
        hi_zone = (f"<div class=hiz title='股災前高點的 MA220 正乖離:2011、2015、2018、2020、2022、2025 各為 "
                   + "、".join(f"{x:+.1%}" for x in _pv) + f";平均 {_hm:+.1%}、±1σ'>"
                   f"<i>高檔區</i> <b>{_hm - _hs:+.0%}~{_hm + _hs:+.0%}</b>(平均 {_hm:+.0%})"
                   f" ≈ <b>{_ma * (1 + _hm - _hs):,.0f}~{_ma * (1 + _hm + _hs):,.0f}</b></div>")
    except Exception as e:
        print("高檔區計算失敗", e); hi_zone = ""
    # 乖離走勢圖(近 1 個月):平均高檔(股災前高點)、平均低檔(股災期間最低收盤乖離)、MA220、目前位置
    try:
        _dv = (m["台股收盤價"] / m["220日均線"] - 1)
        _lv = []
        for _a, _b in CRASH_WIN:
            _lv.append(float(_dv.loc[_a:_b].min()))
        _lm, _ls = float(np.mean(_lv)), float(np.std(_lv, ddof=1))
        _ser = _dv.iloc[-22:]; _vals = [float(x) for x in _ser]
        _ymax = max(_hm + _hs, max(_vals)) + 0.02; _ymin = min(_lm - _ls, min(_vals)) - 0.02
        W_, H_, L_, R_, T_, B_ = 300, 120, 30, 46, 6, 14
        _x = lambda i: L_ + (W_ - L_ - R_) * i / (len(_vals) - 1)
        _y = lambda v: T_ + (H_ - T_ - B_) * (_ymax - v) / (_ymax - _ymin)
        _band = lambda lo, hi, col: f"<rect x='{L_}' y='{_y(hi):.1f}' width='{W_ - L_ - R_}' height='{_y(lo) - _y(hi):.1f}' fill='{col}' opacity='.13'/>"
        _hl = lambda v, col, lab, dash="4 3": (f"<line x1='{L_}' x2='{W_ - R_}' y1='{_y(v):.1f}' y2='{_y(v):.1f}' stroke='{col}' stroke-width='1.2' stroke-dasharray='{dash}'/>"
                                               f"<text x='{W_ - R_ + 3}' y='{_y(v) + 3.5:.1f}' font-size='9.5' fill='{col}'>{lab}</text>")
        _pts = " ".join(f"{_x(i):.1f},{_y(v):.1f}" for i, v in enumerate(_vals))
        _cv = _vals[-1]
        _ccol = "#d9534f" if _cv >= _hm else "#2e9e5b" if _cv <= _lm else "#e67e22"
        _ticks = "".join(f"<text x='{L_ - 3}' y='{_y(t) + 3:.1f}' font-size='9' fill='var(--mut)' text-anchor='end'>{t:+.0%}</text>"
                         for t in (0.2, 0.1, 0.0, -0.1, -0.2) if _ymin <= t <= _ymax)
        _cl22 = m["台股收盤價"].iloc[-22:]; _ma22 = m["220日均線"].iloc[-22:]
        _lab = [f"{d:%Y/%m/%d}\n收盤 {_cl22[d]:,.0f}\n年線 {_ma22[d]:,.0f}\n乖離 {v:+.1%}" for d, v in zip(_ser.index, _vals)]
        spark = (f"<div class=spk data-note='近 22 個交易日收盤對 MA220 的乖離。紅色=股災前高點平均 {_hm:+.1%}(淡紅帶 ±1σ);綠色=股災期間最低乖離平均 {_lm:+.1%}(淡綠帶 ±1σ);灰線=MA220;橘點=目前'>"
                 f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block;max-width:{W_}px'>"
                 + _band(_hm - _hs, _hm + _hs, "#d9534f") + _band(_lm - _ls, _lm + _ls, "#2e9e5b") + _ticks
                 + _hl(_hm, "#d9534f", f"高檔{_hm:+.0%}") + _hl(_lm, "#2e9e5b", f"低檔{_lm:+.0%}") + _hl(0.0, "#888", "MA220", "2 2")
                 + f"<polyline points='{_pts}' fill='none' stroke='#1a5fb4' stroke-width='1.8'/>"
                 + f"<circle cx='{_x(len(_vals) - 1):.1f}' cy='{_y(_cv):.1f}' r='3.6' fill='{_ccol}' stroke='#fff' stroke-width='1'/>"
                 + f"<text x='{_x(len(_vals) - 1) - 4:.1f}' y='{_y(_cv) - 6:.1f}' font-size='10' font-weight='700' fill='{_ccol}' text-anchor='end'>現在 {_cv:+.1%}</text>"
                 + f"<text x='{L_}' y='{H_ - 2}' font-size='9' fill='var(--mut)'>{_ser.index[0]:%m/%d}</text>"
                 + f"<text x='{W_ - R_}' y='{H_ - 2}' font-size='9' fill='var(--mut)' text-anchor='end'>{_ser.index[-1]:%m/%d}</text>"
                 + "</svg></div>")
    except Exception as e:
        print("乖離走勢圖失敗", e); spark = ""
    dev_html = ("<div class=devb title='乖離率 = (當日收盤價 − MA220) ÷ MA220 × 100%;價位 = MA220 × (1 + 乖離率);歷史最大負乖離:2015 −19.5%、2022 −21.6%、2020 −21.7%、2025 −22.7%、2000 −40.9%、2008 −44.5%'>"
                f"<b class=t>📉 MA220 乖離</b> <span class=x>現在 {_cl / _ma - 1:+.1%}</span><div class=g>"
                + "".join(f"<div title='{_tip.get(x, '')}'><i>{x:.0%}</i><b{' class=x' if _cl <= _ma * (1 + x) else ''}>{_ma * (1 + x):,.0f}</b></div>"
                          for x in (-0.10, -0.15, -0.20, -0.25, -0.30, -0.35, -0.40, -0.45))
                + "<div><i>股災底</i><i>−20~23%</i></div></div>" + hi_zone + spark + ma_run + "</div>")
    # 明日收盤關鍵點位:明天 MA220 = (近 219 天 + 明日收盤)/220,解出剛好等於 MA220×(1+UP)/(1−DN) 的收盤價
    _c = m["台股收盤價"]
    _base = float(_c.iloc[-219:].sum())
    nx_up = (1 + UP_BAND) * _base / (220 - (1 + UP_BAND))
    nx_dn = (1 - DN_BAND) * _base / (220 - (1 - DN_BAND))
    _px = float(_c.iloc[-1])
    _below, _above = _px < now["220日均線"] * (1 - DN_BAND), _px > now["220日均線"] * (1 + UP_BAND)
    _ln = lambda tip, inner: (f"<div title='{tip}' style='margin-top:5px;padding:2px 7px;background:#fff3c4;border-left:4px solid #f0a500;border-radius:4px;"
                              f"font-size:13px;font-weight:800;line-height:1.45'>{inner}</div>")
    nx_up_t = f"▶ 明日收盤 ≥ {nx_up:,.0f}({nx_up / _px - 1:+.1%})即站上 MA220+{UP_BAND * 100:g}%" + (",不必賣" if _below else "")
    nx_dn_t = f"▶ 明日收盤 < {nx_dn:,.0f}({nx_dn / _px - 1:+.1%})即跌破 MA220−{DN_BAND * 100:g}%"
    _r = lambda t: f"<span style='display:inline;font-size:13px;color:#c62828'>{t}</span>"
    _g = lambda t: f"<span style='display:inline;font-size:13px;color:#2e7d32'>{t}</span>"
    nx_html = (_ln(nx_up_t, _r(f"▶ 明日≥{nx_up:,.0f} 站上+{UP_BAND * 100:g}%")) if _below else
               _ln(nx_dn_t, _g(f"▶ 明日<{nx_dn:,.0f} 跌破−{DN_BAND * 100:g}%")) if _above else
               _ln(nx_up_t + "|" + nx_dn_t, "▶ 明日" + _r(f"≥{nx_up:,.0f}買") + "｜" + _g(f"<{nx_dn:,.0f}賣")))
    nx_line = ("\n    " + nx_up_t.replace("▶ ", "") if _below else "\n    " + nx_dn_t.replace("▶ ", "") if _above
               else "\n    " + nx_up_t.replace("▶ ", "") + "\n    " + nx_dn_t.replace("▶ ", ""))
    tr_txt, tr_col, tr_note = ma_trend(m["220日均線"])
    tr_html = (f"<span title='{tr_note}' style='display:inline;font-size:15px;font-weight:700;margin-left:8px;color:{tr_col}'>年線{tr_txt}</span>" if tr_txt else "")
    _dk, _dd = model._kd(df.High.to_numpy(), df.Low.to_numpy(), df.Close.to_numpy())
    _dst = ["黃金交叉" if a > b else "死亡交叉" if a < b else "" for a, b in zip(_dk, _dd)]
    runs = {"日": cross_run(_dst), "週": cross_run(m["週KD"]), "月": cross_run(m["月KD"])}
    run_txt = lambda n: ("" if not runs[n][0] else f"連{'≥' if runs[n][1] else ''}{runs[n][0]}日")
    kd_run_html = {n: (f' <small style="display:inline;font-size:12px">{run_txt(n)}</small>' if run_txt(n) else "") for n in runs}
    fx_card, fx_rows = fx.card(20)                         # 美元兌台幣 + 近 20 日小走勢圖(整合進收盤卡片);抓不到時顯示『暫無資料』
    fx_html = ("<div style='margin-top:10px;font-size:12px;color:var(--mut);font-weight:400'>美元兌台幣 USD/TWD</div>"
               "<div style='font-size:18px;font-weight:700'>" + fx_card[1].replace("<small>數字上升 = 台幣貶值</small>", "") + "</div>")
    cards = [(f"收盤(收盤日 {m.index[-1]:%Y-%m-%d})", f"<div>{inst.html(inst_data, px=m['台股收盤價'])}</div>"), ("Z-SCORE(480天)", f"{z:.2f}<small>{zread}</small><small>Z低檔 {lo:.2f}｜Z高檔 {hi:.2f}</small><small style='margin-top:8px'>MAD ZSCORE <i style='font-style:normal;font-weight:700;font-size:16px'>{now['MAD ZSCORE']:.2f}</i></small><small>MAD 低檔 {now['MAD 低檔']:.2f}｜高檔 {now['MAD 高檔']:.2f}</small>"),
             ("MAD ZSCORE", f"{now['MAD ZSCORE']:.2f}<small>低 {now['MAD 低檔']:.2f}|高 {now['MAD 高檔']:.2f}</small>"),
             ("220日線 ±", f"{ma_lab}{tr_html}<small>{ma_note.replace('|', '<br>')}</small>{nx_html}<small>MA220 {num(now['220日均線'])}</small><small>生命線 60×3%:{now['生命線60*3%'] or '—'}</small>"),
             ("季線 / 年線乖離", f"{pct(now['季線乖離'])} / {pct(now['年線乖離'])}"),
             ("5年 / 10年線乖離", f"{pct(now['5年線乖離%'])} / {pct(now['10年線乖離%'])}<small>歷史均值 5年 {pct(now['5-AVG'])}|10年 {pct(now['10-AVG'])}</small>")]
    buy9 = [c for c in XCOLS[:9] if now[c] == "BUY"]
    cards.append(("5>10 ~ 80>90天Z 的 BUY 數", f"{len(buy9)} / 9<small>{'、'.join(c.replace('天Z', '') for c in buy9) or '目前沒有 BUY'}|全部 12 欄:{sum(now[c] == 'BUY' for c in XCOLS)} 個</small>"))
    yr = df[df.index > df.index[-1] - pd.DateOffset(years=1)]                       # 近一年(含最新一天)
    hi_px, hi_dt = yr["High"].max(), yr["High"].idxmax()
    dd = now["台股收盤價"] / hi_px - 1
    _aft = df.loc[hi_dt:]                                                           # 高點以來(含當天)的最低點
    lo_px, lo_dt = _aft["Low"].min(), _aft["Low"].idxmin()
    lo_dd = lo_px / hi_px - 1
    trend = trend_state(m, dd, mc, k["週"]["state"], run_txt("週"))
    # 落底指標:台股 6 次一般股災(2011/2015/2018/2020/2022/2025,剔除 2000/2008)的平均底部 vs 目前
    #   達成=到平均;接近=到平均的 85%(跌幅/乖離為平均×0.85;月 K 越低越接近底,門檻為平均÷0.85)
    _cl_now = float(m["台股收盤價"].iloc[-1]); _c250 = m["台股收盤價"].iloc[-250:]; _hi1 = float(_c250.max())
    _wave_low = float(m["最低價"].loc[_c250.idxmax():].min())        # 一年高點之後的最低價(盤中)
    _wave_dev = float((m["最低價"] / m["220日均線"] - 1).loc[_c250.idxmax():].min())   # 一年高點之後,最低價對 MA220 的最大負乖離
    _ma_now = float(now["220日均線"])
    # (名稱, 目前, 平均, 標準差, 種類);寬鬆=平均往「較淺」方向退 1 個標準差
    BOTTOM = [("最低價跌幅", _wave_low / _hi1 - 1, -CRASH_AVG["台股"][0], CRASH_AVG["台股"][1], "pct"), ("最低價乖離", _wave_dev, -0.204, 0.039, "pct"),
              ("動態週K", float(k["週"]["K"]), 12.4, 4.5, "k"), ("動態月K", float(k["月"]["K"]), 32.6, 16.0, "k"), ("已收完月K", float(mc["K"]), 37.8, 16.7, "k"),
              ("Z-SCORE<0", float(z), 0.0, 0.0, "z"),
              ("MA220下彎", float(m["220日均線"].iloc[-1] / m["220日均線"].iloc[-21] - 1), 0.0,
               float(m["220日均線"].iloc[-1] - m["220日均線"].iloc[-2]), "bend")]
    for nm in ("那斯達克", "費半"):                            # 美股科技:本波跌幅 vs 一般股災平均
        if nm in CRASH_DD: BOTTOM.append((f"{nm}跌幅", CRASH_DD[nm], -CRASH_AVG[nm][0], CRASH_AVG[nm][1], "pct"))
    # 急跌(2015/2020/2025)與緩跌(2011/2018/2022)股災的 K 值低點平均與範圍
    KNOTE = {"動態週K": ("急跌≈11・緩跌≈13", "股災期間動態週K最低:急跌 2015 6.4、2020 15.9、2025 11.8(平均 11);緩跌 2011 13.2、2018 18.3、2022 8.5(平均 13)。週K兩種股災差不多"),
             "動態月K": ("急跌≈46・緩跌≈19", "股災期間動態月K最低:急跌 2015 37.0、2020 53.7、2025 47.1(平均 46,約 37~54);緩跌 2011 19.8、2018 25.0、2022 13.1(平均 19,約 13~25)"),
             "已收完月K": ("急跌≈51・緩跌≈25", "股災期間已收完月K最低:急跌 2015 42.0、2020 58.7、2025 52.3(平均 51,約 42~59);緩跌 2011 24.2、2018 35.0、2022 14.8(平均 25,約 15~35)")}
    _rows, _n1, _n2 = [], 0, 0
    for nm, v, avg, sd, kind in BOTTOM:
        if kind == "pct":
            th = avg + sd; hit, near = v <= avg, v <= th; f = lambda x: f"{x:.1%}"
        elif kind == "z":
            th = None; hit = near = v < 0; f = lambda x: f"{x:.2f}"
        elif kind == "bend":                                # 平均=20 日斜率 < 0(已下彎);寬鬆=今天 MA220 比昨天低(開始下彎)
            th = None; hit, near = v < 0, sd < 0; f = lambda x: f"{x:+.2%}"
        else:
            th = avg + sd; hit, near = v <= avg, v <= th; f = lambda x: f"{x:.1f}"
        _n1 += hit; _n2 += near
        _kn = KNOTE.get(nm)
        _rows.append(f"<tr><td{' title=' + chr(39) + _kn[1] + chr(39) if _kn else ''}>{nm}{'<br><small class=kn>(' + _kn[0] + ')</small>' if _kn else ''}</td><td style='font-weight:700'>{f(v)}</td><td>{'&lt;0' if kind in ('z', 'bend') else f(avg)}</td><td>{'日降' if kind == 'bend' else '—' if th is None else f(th)}</td>"
                     f"<td class={'y' if hit else 'n'}>{'✔' if hit else '—'}</td><td class={'y' if near else 'n'}>{'✔' if near else '—'}</td></tr>")
    def _rise(col):                                        # K 值比前一日高/低,連續幾日
        d = m[col].diff().dropna().to_numpy(); up = d[-1] > 0; n = 0
        for x in d[::-1]:
            if (x > 0) == up and x != 0: n += 1
            else: break
        return ("<b style='color:#d9534f'>↑上升</b>" if up else "<b style='color:#2e9e5b'>↓下降</b>") + f" 連{n}日"
    _kdr, _ng, _kdc = [], 0, []
    for n in ("週", "月"):
        v = k[n]; g = "黃金" in v["state"] or "金叉" in v["state"]; _ng += g
        _kdr.append(f"<tr><td>動態{n}KD</td><td>{v['K']:.1f} / {v['D']:.1f}</td><td style='color:{'#d9534f' if g else 'var(--mut)'};font-weight:700'>{'金叉' if g else '死叉'}</td>"
                    f"<td>{run_txt(n) or '—'}</td><td>{_rise(n + 'K')}</td><td class={'y' if g else 'n'}>{'✔' if g else '—'}</td></tr>")
        _rs = _rise(n + "K").replace("上升</b>", "</b>").replace("下降</b>", "</b>").replace(" 連", "")   # 精簡版:↑3日
        _kdc.append(f"<span style='white-space:nowrap'><b>動態{n}KD</b> {v['K']:.1f}/{v['D']:.1f} <b style='color:{'#d9534f' if g else '#2e9e5b'}'>{'金叉' if g else '死叉'}{(run_txt(n) or '').replace('連', '')}</b>"
                    f" <span title='K 值比前一日'>{_rs}</span></span>")
    # 止跌訊號(2009~2026 回測):動態週K連續上升 3 日 + 距高點跌幅 ≤ −20% + MA220 乖離 ≤ −10%
    #   嚴格=三項同一天成立(5 次,4 次之後 60 日沒再跌超過 3%);寬鬆=跌幅/乖離近 5 日內曾達標(9 次,含 2025/04/25)
    def kd_spark(nm, low_m, low_s, note):
        """近 22 個交易日動態 K/D:只標股災期間 K 最低值的平均與寬鬆(平均+1σ),加上目前 K"""
        try:
            K_ = [float(x) for x in m[nm + "K"].iloc[-22:]]; D_ = [float(x) for x in m[nm + "D"].iloc[-22:]]; ix = m.index[-22:]
            W_, H_, L_, R_, T_, B_ = 300, 104, 24, 50, 5, 13
            x_ = lambda i: L_ + (W_ - L_ - R_) * i / (len(K_) - 1)
            y_ = lambda v: T_ + (H_ - T_ - B_) * (100 - v) / 100
            band = lambda lo, hi, col: f"<rect x='{L_}' y='{y_(hi):.1f}' width='{W_ - L_ - R_}' height='{y_(lo) - y_(hi):.1f}' fill='{col}' opacity='.13'/>"
            hl = lambda v, col, lab, dash="4 3", ly=None: (f"<line x1='{L_}' x2='{W_ - R_}' y1='{y_(v):.1f}' y2='{y_(v):.1f}' stroke='{col}' stroke-width='1.1' stroke-dasharray='{dash}'/>"
                                                  + (f"<text x='{W_ - R_ + 3}' y='{(y_(v) if ly is None else ly) + 3.5:.1f}' font-size='9.5' fill='{col}'>{lab}</text>" if lab else ""))
            def apart(va, vb, gap=10.5):              # 兩條線太近時把標籤上下錯開,避免文字重疊
                ya, yb = y_(va), y_(vb)
                if yb - ya >= gap: return ya, yb
                mid = (ya + yb) / 2; return mid - gap / 2, mid + gap / 2
            pl = lambda arr, col, w: f"<polyline points='{' '.join(f'{x_(i):.1f},{y_(v):.1f}' for i, v in enumerate(arr))}' fill='none' stroke='{col}' stroke-width='{w}'/>"
            lw = low_m + low_s; la, lb = apart(lw, low_m)
            cv = K_[-1]
            cc, st = ("#1e7d46", "達平均") if cv <= low_m else ("#2e9e5b", "達寬鬆") if cv <= lw else ("#e67e22", f"距寬鬆 {cv - lw:.1f}")
            tk = "".join(f"<text x='{L_ - 3}' y='{y_(t) + 3:.1f}' font-size='9' fill='var(--mut)' text-anchor='end'>{t}</text>" for t in (100, 80, 50, 20, 0))
            cx, cy = x_(len(K_) - 1), y_(cv)
            ty = cy - 6 if cy > 16 else cy + 13
            _lab = [f"{d:%Y/%m/%d}\n動態{nm}K {k:.1f}\nD {dd_:.1f}({'金叉' if k > dd_ else '死叉'})" for d, k, dd_ in zip(ix, K_, D_)]
            return (f"<div class=kspk data-note='動態{nm}KD 近 22 個交易日:藍=K、灰=D;綠實線=股災期間 K 最低值平均 {low_m:.1f}、淡綠虛線=寬鬆 {lw:.1f}(平均+1σ;{note});淡綠帶=寬鬆以下;點=目前 K'>"
                    f"<b>動態{nm}K</b> <span style='color:{cc};font-weight:700'>{cv:.1f}</span> <small>({st}・D {D_[-1]:.1f}・{'金叉' if cv > D_[-1] else '死叉'})</small>"
                    f"<svg{hv(L_, W_ - R_, W_, _lab)} viewBox='0 0 {W_} {H_}' width='100%' style='display:block;max-width:{W_}px'>"
                    + band(0, lw, "#2e9e5b") + tk
                    + hl(lw, "#7cc49a", f"寬鬆{lw:.0f}", "2 3", la) + hl(low_m, "#2e9e5b", f"平均{low_m:.0f}", "4 3", lb) + hl(50, "#888", "", "2 2")
                    + pl(D_, "#999", 1.2) + pl(K_, "#1a5fb4", 1.8)
                    + f"<circle cx='{cx:.1f}' cy='{cy:.1f}' r='3.4' fill='{cc}' stroke='#fff' stroke-width='1'/>"
                    + f"<text x='{cx - 4:.1f}' y='{ty:.1f}' font-size='10' font-weight='700' fill='{cc}' stroke='var(--bg)' stroke-width='3' paint-order='stroke' text-anchor='end'>現在 {cv:.1f}</text>"
                    + f"<text x='{L_}' y='{H_ - 2}' font-size='9' fill='var(--mut)'>{ix[0]:%m/%d}</text>"
                    + f"<text x='{W_ - R_}' y='{H_ - 2}' font-size='9' fill='var(--mut)' text-anchor='end'>{ix[-1]:%m/%d}</text></svg></div>")
        except Exception as e:
            print("KD 走勢圖失敗", nm, e); return ""
    kd_charts = ("<div class=kchs>" + kd_spark("週", 12.4, 4.5, "急跌≈11、緩跌≈13")
                 + kd_spark("月", 32.6, 16.0, "急跌≈46、緩跌≈19") + "</div>")
    _wk = m["週K"].to_numpy(); _wr = 0
    for _i in range(len(_wk) - 1, 0, -1):
        if _wk[_i] > _wk[_i - 1]: _wr += 1
        else: break
    _cs = m["台股收盤價"]; _dvS = _cs / m["220日均線"] - 1; _dvL = m["最低價"] / m["220日均線"] - 1; _wdd = _wave_low / _hi1 - 1      # 跌幅=一年高點後最低價;乖離改用盤中最低價(2026-12;2009~2026 訊號與收盤版相同)
    _dv5 = float(_dvL.iloc[-21:].min())     # 2026-12 改近 20 日(回測 5 次,20 日後 +5.0%、勝率 80%)
    _s1 = _wr >= 3 and _wdd <= -0.20 and _dvL.iloc[-1] <= -0.10
    _s2 = _wr >= 3 and _wdd <= -0.20 and _dv5 <= -0.10
    _ok = lambda b: "<b style='color:#d9534f'>✔</b>" if b else "<span style='color:var(--mut)'>—</span>"
    # 守低:一年高點後的最低點 → 之後幾天沒再破、收盤離低點多遠(回測:新低後撐 5~20 天不破,60 日內再破底機率約 50%;沒撐住前約 80%)
    _lwS = m["最低價"].loc[_c250.idxmax():]; _wld = _lwS.idxmin(); _wlv = float(_lwS.min())
    _nh = int(len(m.loc[_wld:]) - 1); _gap = float(_cs.iloc[-1]) / _wlv - 1
    _vol = tw_volume(df, months=38)                       # 放大 K 線看近 3 年,成交金額留 38 個月
    try: pvdiv.load(_vol, df.index)                       # 量價背離提示(廣度背離那天量有沒有縮)
    except Exception as e: print("量價背離失敗", e)
    VL_CHIP = VL_HTML = ""; VLQ = None
    try: import mvdiv; mvdiv.calc(df, _vol)                  # ▽ 月線價高量縮(月 K 圖的註記)
    except Exception as e: print("月線價高量縮失敗", e)
    try: import volamp; VLQ = volamp.calc(df.Close, _vol)      # 🌊 量縮後放量(止跌輔助提示);圖上註記用,燈的文字等組合燈更新後再寫
    except Exception as e: print("量縮後放量燈失敗", e)
    _ok2, _wk_txt, _okAll, _strong = False, "", False, False
    _US_OHLC = {}
    def _usf(sym):                                       # 美股日線只抓一次(守低與 MA 通道卡共用)
        if sym not in _US_OHLC:
            _US_OHLC[sym] = usma.fetch_ohlc(sym)
        return _US_OHLC[sym]

    def _us_hold(d_, n):
        """美股:近 13 週最低點後撐幾週沒破、最近一根完成的週 K 是否收紅、是否在年線上"""
        w = pd.DataFrame({"Low": d_["Low"].resample("W-FRI").min(), "Close": d_["Close"].resample("W-FRI").last()}).dropna()
        if pd.Timestamp(d_.index[-1]).weekday() < 4: w = w.iloc[:-1]          # 只看已收完的週
        t = w.iloc[-13:]; held = len(t) - 1 - int(np.argmin(t["Low"].values)); up = float(w["Close"].iloc[-1]) > float(w["Close"].iloc[-2])
        ma = float(d_["Close"].rolling(n).mean().iloc[-1]); dev = float(d_["Close"].iloc[-1]) / ma - 1
        return dict(held=held, up=up, ok=held >= 2 and up, above=dev >= 0, dev=dev, wk=w.index[-1])
    # 週線守低:最低點那一週之後撐幾週沒破、週 K 收紅 → 週線確認(回測 2003~2026:撐 2 週不破+週收漲,13 週內再破底 24%;未確認的週新低約 7 成會再破)
    try:
        _wl = m["最低價"].resample("W-FRI").min().dropna(); _wc = _cs.resample("W-FRI").last().dropna()
        _lw = _wl.index[_wl.index >= _wld][0]; _aft = _wc.index[_wc.index > _lw]
        _done = pd.Timestamp(m.index[-1]).weekday() >= 4
        _nfull = len(_aft) if _done else max(len(_aft) - 1, 0)
        _vr = float("nan")
        if len(_vol):
            _va = (_vol.resample("W-FRI").sum() / _vol.resample("W-FRI").count().replace(0, np.nan)).dropna()
            if _lw in _va.index:
                _pv = _va[_va.index < _lw].iloc[-26:]
                _vr = float(_va[_lw] / _pv.mean()) if len(_pv) >= 8 else float("nan")
        _vt = ("" if _vr != _vr else f"量比 {_vr:.2f}・" + ("<b style='color:#c0392b'>爆量</b>" if _vr >= 1.1 else "<b style='color:#2e9e5b'>量縮</b>" if _vr <= 0.85 else "普通"))
        _ok2 = _nfull >= 2 and float(_wc.iloc[-1]) > float(_wc.iloc[-2]) and _done
        _ref = float(_wc.iloc[-1] if _done else _wc.iloc[-2]) if len(_wc) >= 2 else float("nan")
        _ush = {}
        for _nm, _sy, _n in (("S&P", "%5EGSPC", 220), ("NASDAQ", "%5EIXIC", 240), ("費半", "%5ESOX", 220)):
            try:
                _d = _usf(_sy)
                if _d is not None and len(_d) > 300: _ush[_nm] = _us_hold(_d, _n)
            except Exception as e:
                print("美股守低失敗", _nm, e)
        _okUS = len(_ush) == 3 and all(v["ok"] or v["above"] for v in _ush.values())
        _okAll = _ok2 and _okUS; _strong = _okAll and all(v["above"] for v in _ush.values())
        _chip = lambda nm, ok, held, up, above=None, dev=None: (f"<span style='white-space:nowrap;color:{'#d9534f' if ok else '#888'};font-weight:{700 if ok else 400}'>{'✔' if ok else '✘'}{nm} {'13週未破底' if held >= 12 else f'撐{held}週'}・{'週漲' if up else '週跌'}"
                                                              + ("" if above is None else f"・{'年線上' if above else '年線下'} {dev:+.1%}") + "</span>")
        _us_html = ("<div style='margin-top:3px'>🌏 <b>台美週線</b> " + _chip("台股", _ok2, _nfull, float(_wc.iloc[-1]) > float(_wc.iloc[-2])) + "・"
                    + "・".join(_chip(k, v["ok"] or v["above"], v["held"], v["up"], v["above"], v["dev"]) for k, v in _ush.items())
                    + (" → <span class=hok2>✔ 台美週線守低確認</span>" + (" <span class=hok3>★ 強確認:美股都在年線上</span>" if _strong else "") if _okAll else
                       f" → 還差 {4 - _ok2 - sum(v['ok'] or v['above'] for v in _ush.values())} 個(美股以「撐 2 週不破+週收漲」或「站上年線」算過關)" if len(_ush) == 3 else " → 美股資料暫缺")
                    + "<small>(回測 1998~2026:台股單獨撐 2 週+週收漲 13 週內再破底 36%;台美都過關 24%、半年後上漲 82%;再加美股都在年線上 11%)</small></div>")
        _wk_html = (f"<div style='margin-top:4px'>📅 <b>週線</b> 最低週 {_lw - pd.Timedelta(days=4):%m/%d}({_vt or '量比無資料'})・已撐 <b>{_nfull}</b> 週不破 → "
                    + ("<span class=hok1>✔ 台股週線守低</span> 撐 ≥2 週不破+週收漲,再看下行美股是否也過關" if _ok2 else
                       f"{'下週' if _done else '本週'}收盤 &gt; <b>{_ref:,.0f}</b> 且不破 <b>{_wlv:,.0f}</b>" + (" 即<b>台股週線守低</b>" if _nfull + (1 if _done else 1) >= 2 else f",再撐 {2 - _nfull} 週才確認"))
                    + "<small>(" + ("新低週量縮的歷史較弱,撐住後仍約一半再破底" if _vr == _vr and _vr <= 0.85 else "新低週爆量的歷史較好,13 週後平均 +6.9%" if _vr == _vr and _vr >= 1.1 else "日線是早期提醒、週線是正式確認")
                    + ")</small></div>" + _us_html)
        _wk_txt = (("✅ 台美週線守低確認" + ("★強確認(美股都在年線上,回測再破底 11%)" if _strong else "(回測 13 週內再破底 24%)")) if _okAll else
                   (f"台股週線已撐 {_nfull} 週" + ("✔" if _ok2 else f";{'下週' if _done else '本週'}收盤 > {_ref:,.0f} 且不破 {_wlv:,.0f}")
                    + ";美股 " + "、".join(f"{k}{'✔' if v['ok'] or v['above'] else '✘'}" for k, v in _ush.items())))
    except Exception as e:
        print("週線守低失敗", e); _wk_html = ""
    # 量能底部三階段(頂部膠囊):① 殺低週爆量 ② 守低 ≥2 週 ③ 低點後出現帶量紅 K;只在距一年高點跌 ≥10% 時顯示
    vol_chip = ""
    try:
        if _wdd <= -0.10:
            _v1 = locals().get("_vr", float("nan")); _nfw = locals().get("_nfull", 0)
            c1 = _v1 == _v1 and _v1 >= 1.1; c2 = _nfw >= 2
            c3, c3d, c3r = False, None, float("nan")
            if len(_vol):
                _vd = _vol.reindex(m.index).astype(float); _a60 = _vd.rolling(60, min_periods=40).mean().shift(1)
                _rt = (_vd / _a60).loc[_wld:]; _up = (_cs.diff() > 0).loc[_wld:]
                _hit = _rt[(_rt >= 1.2) & _up].iloc[1:] if len(_rt) > 1 else _rt.iloc[0:0]
                if len(_hit): c3, c3d, c3r = True, _hit.index[-1], float(_hit.iloc[-1])
                _rnow = float(_rt.iloc[-1]) if len(_rt) and _rt.iloc[-1] == _rt.iloc[-1] else float("nan")
            else:
                _rnow = float("nan")
            _ck = lambda ok, t: f"<b style='color:{'#d9534f' if ok else '#888'}'>{'✔' if ok else '✘'}{t}</b>"
            _n = c1 + c2 + c3
            _cls = "background:#e60000;color:#fff!important;border-color:#e60000" if _n == 3 else "background:#fff4e5;border-color:#e6a23c" if _n == 2 else "background:var(--bg)"
            vol_chip = (f"<a{' data-z=1' if _n == 3 else ''} href='#mkb' class=kdchip style='{_cls}' title='量能底部三階段(回測 2003~2026 台股):"
                        f"① 創新低那週爆量(週量比 ≥1.1):恐慌賣壓出清,之後平均再跌 −5.7%(量縮破底 −10.6%);"
                        f"② 守低 ≥2 週不破:週線撐 2 週+週收漲,13 週內再破底 24%;"
                        f"③ 低點後出現帶量紅 K(當天量 ≥ 前 60 日均量 1.2 倍且收紅):量增反彈再破底 33%、半年後平均 +12%,一直量縮反彈則 52%、+4%。"
                        f"地量(120 日最低量)本身不是底,之後 75~89% 再破前低'>"
                        f"📊 <b>量能底部 {_n}/3</b><i>|</i>"
                        + _ck(c1, f"①殺低爆量{'' if _v1 != _v1 else f' {_v1:.2f}'}") + "<i>|</i>"
                        + _ck(c2, f"②守低{_nfw}週") + "<i>|</i>"
                        + _ck(c3, f"③帶量紅K" + (f" {c3d:%m/%d}" if c3 else (f"(今量比 {_rnow:.2f})" if _rnow == _rnow else ""))) + "</a>")
    except Exception as e:
        print("量能底部膠囊失敗", e)
    _hold_html = ("" if _wdd > -0.10 else
                  f"<div class=hold style='margin-top:3px;padding-top:3px;border-top:1px dashed #e6c84f'>🛡 <b>守低</b>"
                  + (" <span class=hok1>✔ 初步守住</span>" if _nh >= 5 else "") + f" 本波最低 <b>{_wlv:,.0f}</b>({_wld:%m/%d})・已 <b>{_nh}</b> 個交易日沒破・收盤距低點 "
                  f"<b style='color:{'#d9534f' if _gap >= 0.03 else '#e67e22'}'>{_gap:+.1%}</b> → <b style='color:#2e9e5b'>收盤跌破 {_wlv:,.0f} 就作廢</b>,重新等止跌"
                  + ("<small>(已撐 ≥5 天:回測 60 日內再破底機率約 50%,未撐住前約 80%;先爆量再量縮守住低點的型態,60 日後上漲機率 80%)</small>" if _nh >= 5 else
                     f"<small>(還沒撐滿 5 天:剛創新低後 8 成還會再破底,再撐 {5 - _nh} 天才算初步守住)</small>") + _wk_html + "</div>")
    _stop_html = ("<div class='stp" + (" hokb" if _okAll else "") + "' style='border-color:" + ("#d9534f" if (_s1 or _s2 or _okAll) else "#e6c84f") + "' "
                  "title='跌幅=近一年最高收盤後的最低價(盤中);乖離=盤中最低價 ÷ MA220 − 1,寬鬆版看近 20 日最深(回測 2009~2026 共 5 次,20 日後平均 +5.0%、勝率 80%)。回測 2009~2026:嚴格版 8 次訊號(含 2025/04/25),62% 之後 60 日內沒再跌超過 3%,20 日後平均 +6.1%、勝率 88%;寬鬆版 9 次,67%。訊號通常比最低點晚 2 天~2 週'>"
                  + lamp("on" if (_s1 or _s2) else "wait" if (_wr >= 1 or _wdd <= -0.20 or _dv5 <= -0.10) else "off")
                  + f"<b>🚦 止跌訊號</b> 週K連升 <b>{min(_wr, 3)}/3</b> 日・跌幅≤−20% {_ok(_wdd <= -0.20)}・盤中乖離≤−10% {_ok(_dv5 <= -0.10)} <small>(今日 {_dvL.iloc[-1]:+.1%}・近20日最大 {_dv5:+.1%})</small>"
                  f"<br>嚴格(今日盤中乖離) {_ok(_s1)}　寬鬆(近20日盤中乖離) {_ok(_s2)}" + _hold_html + "</div>")
    # Z 超低站回燈(1999~2026 回測):Z 跌破超低檔(−2σ)後連 3 天站回 + 期間年線乖離曾 ≤ −15% + 收盤 > MA20
    _zz, _zx = m["Z-SCORE"], m["Z超低檔"]
    _zb = [i for i in range(max(0, len(m) - 120), len(m)) if pd.notna(_zx.iloc[i]) and _zz.iloc[i] < _zx.iloc[i]]
    _zab = 0
    for _i in range(len(m) - 1, -1, -1):
        if pd.notna(_zx.iloc[_i]) and _zz.iloc[_i] >= _zx.iloc[_i]: _zab += 1
        else: break
    _zbi = _zb[-1] if _zb else None
    _zc1 = _zbi is not None and _zab >= 3
    _zdv = float(_dvS.iloc[max(0, (_zbi if _zbi is not None else len(m) - 1) - 60):].min())
    _zc2 = _zbi is not None and _zdv <= -0.15
    _zc3 = bool(_cs.iloc[-1] > m["20日均線"].iloc[-1])
    _zall = _zc1 and _zc2 and _zc3
    _zst = (f"站回 <b>{min(_zab, 3)}/3</b> 日(最近跌破 {m.index[_zbi]:%m/%d})" if _zbi is not None and _zz.iloc[-1] >= _zx.iloc[-1]
            else f"<b style='color:#2e9e5b'>跌破中</b>(Z {_zz.iloc[-1]:.2f} &lt; {_zx.iloc[-1]:.2f})" if _zbi is not None and _zz.iloc[-1] < _zx.iloc[-1]
            else "近 120 日未跌破")
    _zx_html = ("<div class=stp style='margin-top:4px;border-color:" + ("#d9534f" if _zall else "#e6c84f") + ";background:" + ("#fde2e1" if _zall else "var(--yl)") + "' "
                "title='回測 1999~2026:Z 跌破超低檔(200 日均值 −2σ)後連 3 天站回,單獨使用 45 次、只有 20% 守住前低,1 年後平均 +2.7%(比隨便一天買的 +8.9% 還差)。"
                "加上「期間年線乖離曾 ≤ −15%」與「收盤 > MA20」後 10 次,40% 守住前低,1 年後平均 +27.7%、勝率 80%(成功:2002/10、2015/9、2020/4、2025/5;失敗:2008/7~8 之後又跌 45%)。"
                "訊號後平均仍會再跌約 17%,只當分批加碼的確認,不要一次買滿'>"
                + lamp("on" if _zall else "wait" if (_zbi is not None or _zc2 or _zc3) else "off")
                + f"<b>🧊 Z 超低站回</b> {_zst} {_ok(_zc1)}・年線乖離曾≤−15% {_ok(_zc2)}<small style='color:var(--mut)'>(最低 {_zdv:+.1%})</small>・收盤&gt;MA20 {_ok(_zc3)}"
                f"<br>三項 {int(_zc1) + int(_zc2) + int(_zc3)}/3 → " + ("<b style='color:#d9534f'>成立:落底機率較高,可照計畫分批加碼</b>" if _zall else "未成立") + "</div>")
    LAMPS.clear(); VOLH.clear(); _vol_html = vol_html()
    VTS.clear(); vts_html()                                  # VIX 期限結構(只觀察,不計燈)
    FI60.clear(); fi60_html(m["台股收盤價"])                 # 外資 60 日累計賣超佔成交(只觀察,不計燈)
    try:                                                     # 融資維持率(不含 ETF)燈
        _mgs = margin.update(datetime.now(TPE))
        _mg_st, _mg_txt, _mg_sig = margin.state(_mgs)
    except Exception as e:
        print("融資維持率失敗", e); _mg_st, _mg_txt, _mg_sig = "off", "暫無資料", None
    _mg_bc, _mg_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_mg_st, ("#ccd", "var(--bg)"))
    _mg_html = (f"<div class=stp style='margin-top:4px;border-color:{_mg_bc};background:{_mg_bg}' title='{margin.TIP}'>"
                f"{lamp(_mg_st)}<b>💳 融資維持率</b><small>(不含ETF)</small> {_mg_txt}</div>")
    LAMPS.append(_mg_st)
    try:                                                     # 融資跌幅 vs 大盤跌幅
        MGDD_HTML = mgdd.html(m["台股收盤價"], mgdd.update(datetime.now(TPE)))
    except Exception as e:
        print("融資跌幅卡失敗", e); MGDD_HTML = ""
    _mdl_html, _mdl_st = "", "off"                                            # 融資多跌止跌燈(大盤跌 ≥20% 且融資跌幅比大盤多 ≥3%;計入止跌燈)
    try:
        _sl = getattr(mgdd, "STOP", None)
        if _sl:
            _md = lambda t: t[5:].replace("-", "/")
            if _sl["on"]:
                _mdl_st = "on"
                _mdl_txt = (f"<b style='color:#d9534f'>✔ {_md(_sl['since'])} 止跌訊號成立</b>(大盤 {_sl['sig_i']:+.1%}、融資 {_sl['sig_m']:+.1%},多跌 {_sl['sig_i'] - _sl['sig_m']:.1%})"
                            f";目前大盤 {_sl['idd']:+.1%}、融資多跌 {_sl['gap']:.1%}({_md(_sl['mdate'])})")
            else:
                _mdl_st = "wait" if (_sl["idd"] <= -0.15 or (_sl["idd"] <= -0.10 and _sl["gap"] >= 0.03)) else "off"
                _need = ([f"大盤再跌 {_sl['idd'] + 0.20:.1%}"] if _sl["idd"] > -0.20 else []) + ([f"融資再多跌 {0.03 - _sl['gap']:.1%}"] if _sl["gap"] < 0.03 else [])
                _mdl_txt = (f"大盤 <b>{_sl['idd']:+.1%}</b>(需 ≤−20%)・融資多跌 <b>{_sl['gap']:+.1%}</b>(需 ≥3%)"
                            + (f" → 還差:{'、'.join(_need)}" if _need else "") + f"<small style='color:var(--mut)'>({_md(_sl['mdate'])})</small>")
            _mdl_bc, _mdl_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_mdl_st, ("#ccd", "var(--bg)"))
            _mdl_html = (f"<div class=stp style='margin-top:4px;border-color:{_mdl_bc};background:{_mdl_bg}' title='融資多跌:大盤從一年高點跌 ≥20%,且融資餘額跌幅比大盤多 ≥3%(以大盤高點日為基準),代表散戶槓桿出清。"
                         "回測 2001~2025 共 9 次(每段下跌第一次):3 個月 67%/+11.6%、6 個月 67%/+19.3%、12 個月 89%/+25.8%,6 個月內平均再跌 −7%;只看大盤跌 20% 6 個月約 +5%。"
                         "失敗:2002/7 之後再跌 23%、2008/1 之後金融海嘯。計入止跌燈'>"
                         f"{lamp(_mdl_st)}<b>📉 融資多跌</b> {_mdl_txt}</div>")
    except Exception as e:
        print("融資多跌燈失敗", e)
    try:                                                     # 季線廣度止跌燈(上市櫃普通股站上 MA60 比例;不計入 11 盞燈)
        if breadth.done():
            breadth.update(budget=150)                       # 歷史補完後,每天只補最新一兩天
        if breadth.done():
            _br_st, _br_txt = breadth.state(breadth.latest()[1])
        else:
            _br_l = breadth.latest()[0]
            _br_st, _br_txt = "off", f"歷史資料補齊中(已補到 {_br_l['Date'] if _br_l else '—'}),補完才開始判斷"
    except Exception as e:
        print("廣度失敗", e); _br_st, _br_txt = "off", "暫無資料"
    try:                                                     # 上市 / 上櫃 分開的 20/60/200 日廣度卡(左欄)
        if breadth.mk_done():
            breadth.update_mk(budget=150)                    # 和上面同一天的資料共用,不會重抓
        MKBR_HTML = mkbr.card_html()
    except Exception as e:
        print("上市櫃廣度卡失敗", e); MKBR_HTML = ""
    try:                                                     # 年線廣度回升止跌燈(上市;計入止跌燈)
        _yb_st, _yb_d, _yb_txt = mkbr.lamp_state()
    except Exception as e:
        print("年線廣度燈失敗", e); _yb_st, _yb_d, _yb_txt = "off", None, "暫無資料"
    _yb_bc, _yb_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_yb_st, ("#ccd", "var(--bg)"))
    _yb_html = (f"<div class=stp style='margin-top:4px;border-color:{_yb_bc};background:{_yb_bg}' title='上市普通股站上自己年線(200 日均線)的比例,近 60 個交易日曾跌破 11%,之後收盤回升站上 15%(成立後 20 個交易日內算亮燈)。"
                "回測 2004~2026 共 8 次:3 個月後 88% 上漲、平均 +9.8%;6 個月 75%/+14.8%;12 個月 88%/+30.2%;之後 6 個月內平均再跌 −4.4%。失敗:2007/12 亮燈後遇金融海嘯(12 個月 −45%)。門檻原為 10%,2022/10 最低 10.5% 差一點沒亮,放寬到 11% 後多抓到 2022/11/2(之後 120 日 +19%)。計入止跌燈'>"
                f"{lamp(_yb_st)}<b>📈 年線廣度回升</b><small>(上市)</small> {_yb_txt}</div>")
    try:                                                     # 漲跌停家數卡(右欄,過熱轉弱警示下方)
        try:
            _oi = limcard.otc_index()                         # 櫃買指數(櫃買中心月查詢,存 data/otc_index.csv)
        except Exception as e:
            print("櫃買指數失敗", e); _oi = {}
        LIM_HTML = limcard.card_html(otc_idx=_oi)
    except Exception as e:
        print("漲跌停家數卡失敗", e); LIM_HTML = ""
    try:                                                     # 跌停潮止跌燈(5 日跌停合計;計入止跌燈)
        _lc_st, _lc_d0, _lc_d1, _lc_txt = limcard.lamp_state()
    except Exception as e:
        print("跌停潮燈失敗", e); _lc_st, _lc_d0, _lc_d1, _lc_txt = "off", None, None, "暫無資料"
    _lc_bc, _lc_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_lc_st, ("#ccd", "var(--bg)"))
    _lc_html = (f"<div class=stp style='margin-top:4px;border-color:{_lc_bc};background:{_lc_bg}' title='上市 5 日跌停家次累積 ≥ 上市家數 40%,或上櫃 ≥ 上櫃家數 45%(用佔比是因為掛牌家數一直增加;漲跌停用前後兩天收盤推算)。"
                "回測 2015/6~2026(漲跌幅 10% 以後)共 6 次:3 個月後 83% 上漲、平均 +12.9%;6 個月 100%/+20.6%;12 個月 100%/+37.8%;之後 3 個月內平均再跌 −3.7%。"
                "2015 年後多為多頭,樣本少。最後符合日後 20 個交易日內算亮燈。計入止跌燈'>"
                f"{lamp(_lc_st)}<b>🚦 跌停潮</b><small>(5 日跌停佔家數)</small> {_lc_txt}</div>")
    _br_bc, _br_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_br_st, ("#ccd", "var(--bg)"))
    _br_html = (f"<div class=stp style='margin-top:4px;border-color:{_br_bc};background:{_br_bg}' title='上市櫃普通股中,收盤站上自己季線(60 日均線)的比例。"
                "全體上市櫃回測 2010~2026:季線廣度近 60 日曾跌破 10% 後回升到 25% 以上(8 次),60 日後 75% 上漲、平均 +7.4%,"
                "120 日後 8 次全部上漲、平均 +12.5%,60 日內沒有再跌 10% 以上;跌破 10% 當天就進場,60 日內再跌 ≥10% 的機率 25%。"
                "廣度過熱(>85%)次數太少,不拿來抓高點。不計入 11 盞燈'>"
                f"{lamp(_br_st)}<b>📊 季線廣度</b><small>(上市櫃)</small> {_br_txt}</div>")
    # MAD 低檔燈(1999~2026 回測):黃=MAD<−0.5 且跌幅≥20%(10 次,6M 90% 上漲);紅=MAD 近 20 日曾<0、回升≥0.5、站上 MA20、跌幅≥15%(10 次,6M 90%、之後平均再跌 7%)
    _md = m["MAD ZSCORE"]; _mc = m["台股收盤價"]; _mdd = m["最低價"] / m["最高價"].rolling(250, min_periods=1).max() - 1   # 跌幅=今日盤中最低 ÷ 近一年盤中最高(2026-12;回測與收盤版幾乎相同)
    _mmin = _md.rolling(20, min_periods=1).min()
    _m2 = (_mmin < 0) & (_md >= _mmin + 0.5) & (_mc > m["20日均線"]) & (_mdd <= -0.15)
    _m1 = (_md < -0.5) & (_mdd <= -0.20)
    _m2d = _m2[_m2].index[-1] if _m2.iloc[-60:].any() else None
    _mnow, _ddnow = float(_md.iloc[-1]), float(_mdd.iloc[-1])
    _h250 = m["最高價"].iloc[-250:]; _hd = _h250.idxmax(); _lw = m["最低價"].loc[_hd:]; _ld = _lw.idxmin()
    _wv = f"<small style='color:var(--mut)'>(本波最深 {float(_lw.min()) / float(_h250.max()) - 1:+.1%}:{_hd:%m/%d} 高 {float(_h250.max()):,.0f} → {_ld:%m/%d} 低 {float(_lw.min()):,.0f})</small>"
    if bool(_m2.iloc[-1]) or (_m2d is not None and (m.index[-1] - _m2d).days <= 30):
        _mst, _mtxt = "on", f"<b style='color:#d9534f'>回升確認成立</b>({_m2d:%m/%d}):MAD 從 {float(_mmin.loc[_m2d]):.2f} 回升到 {float(_md.loc[_m2d]):.2f}、站上 MA20 → ② 剩下批次可考慮提前買完"
    elif bool(_m1.iloc[-1]):
        _mst, _mtxt = "wait", f"<b>便宜區</b>:MAD {_mnow:.2f} &lt; −0.5、跌幅 {_ddnow:.1%} → 照 ② 繼續分批買,不要停;等 MAD 回升 0.5 且站上 MA20 轉紅燈"
    else:
        _mst, _mtxt = "off", f"MAD {_mnow:.2f}(便宜區要 &lt; −0.5 且跌幅 ≥20%,目前盤中跌幅 {_ddnow:.1%}){_wv}"
    _mad_html = (f"<div class=stp style='margin-top:4px;border-color:" + {"on": "#d9534f", "wait": "#e6c84f"}.get(_mst, "#ccd") + ";background:" + {"on": "#fde2e1", "wait": "var(--yl)"}.get(_mst, "var(--bg)") + "' "
                 "title='MAD ZSCORE 以中位數計算,較不受極端值影響,低檔判斷比 Z-SCORE 準(MAD<−0.5 之後 12 個月 91% 上漲,Z<−0.5 只有 75%)。"
                 "黃燈:MAD<−0.5 且跌幅≥20%(10 次,6 個月後 90% 上漲、平均 +10.7%,之後平均仍再跌 12%,不要一次買滿)。"
                 "紅燈:近 20 日 MAD 曾<0、回升≥0.5、收盤站上 MA20、跌幅≥15%(10 次,6 個月後 90% 上漲、平均 +14.7%,之後平均再跌 7%;失敗例 2008/2)'>"
                 + lamp(_mst) + f"<b>📉 MAD 低檔</b> {_mtxt}</div>")
    LAMPS.append(_mst)
    # 週月 KD 同時金叉燈(1999~2026 回測:跌幅≥20% 時週 KD 金叉且月 KD 也金叉,5 次,3/6/12 個月後全部上漲,6 個月平均 +25%,之後平均只再跌 3%)
    _wk_, _wd_, _mk_, _md_ = (float(m[k].iloc[-1]) for k in ("週K", "週D", "月K", "月D"))
    _wg, _mg = _wk_ > _wd_, _mk_ > _md_
    _wgs = (m["週K"] > m["週D"]) & (m["月K"] > m["月D"]) & (_mdd <= -0.20)
    _kd_d = _wgs[_wgs].index[0] if bool(_wgs.iloc[-1]) else None
    if _kd_d is not None:
        _i0 = len(_wgs) - 1
        while _i0 > 0 and bool(_wgs.iloc[_i0 - 1]): _i0 -= 1
        _kd_d = _wgs.index[_i0]
    _kst = "on" if _kd_d is not None else ("wait" if (_wg or _mg) and _ddnow <= -0.15 else "off")
    _ktxt = (f"<b style='color:#d9534f'>成立</b>({_kd_d:%m/%d} 起):週 KD {_wk_:.1f}/{_wd_:.1f} 金叉、月 KD {_mk_:.1f}/{_md_:.1f} 金叉、跌幅 {_ddnow:.1%}" if _kst == "on" else
             f"週 KD {_wk_:.1f}/{_wd_:.1f} " + ("<b style='color:#d9534f'>金叉</b>" if _wg else "死叉") + f"・月 KD {_mk_:.1f}/{_md_:.1f} " + ("<b style='color:#d9534f'>金叉</b>" if _mg else "死叉")
             + f"・盤中跌幅 {_ddnow:.1%}(需兩個都金叉且跌幅 ≥20%){_wv}")
    _kd_html = (f"<div class=stp style='margin-top:4px;border-color:" + {"on": "#d9534f", "wait": "#e6c84f"}.get(_kst, "#ccd") + ";background:" + {"on": "#fde2e1", "wait": "var(--yl)"}.get(_kst, "var(--bg)") + "' "
                "title='1999~2026 回測:大盤距一年高點跌 ≥20% 時,動態週 KD 黃金交叉且動態月 KD 也是黃金交叉:5 次(1999/2、2003/5、2009/4、2009/6、2023/1),"
                "&#10;勝率/平均報酬:1 個月 80% / +8.8%・3 個月 100% / +14.5%・6 個月 100% / +25.3%・12 個月 100% / +29.4%・之後平均再跌 −3.1%"
                "&#10;對照:單看週 KD 金叉 27 次,1~3 個月勝率只有 59~63%;隨便一天 6 個月 67% / +5.2%。月 KD 轉金叉較慢,買點常比最低點高一段;樣本少,僅供參考'>"
                + lamp(_kst) + f"<b>📊 動態週月 KD 金叉</b> {_ktxt}</div>")
    LAMPS.append(_kst)
    LAMPS.append(_yb_st)
    LAMPS.append(_mdl_st)
    LAMPS.append(_lc_st)
    _lon = int(_s1 or _s2) + int(_zall) + LAMPS.count("on")
    # 近 20 個交易日內亮過幾盞(回測用的算法):止跌訊號、Z 超低站回、MAD 紅燈、VIX、VXN
    _n20 = 20; _d20 = m.index[-_n20]
    _ccv, _lov, _mav, _wkv = m["台股收盤價"].to_numpy(), m["最低價"].to_numpy(), m["220日均線"].to_numpy(), m["週K"].to_numpy()
    _m20v, _zzv, _zxv = m["20日均線"].to_numpy(), _zz.to_numpy(), _zx.to_numpy()
    _dvv = _ccv / _mav - 1
    def _stop_at(i):
        r_ = 0
        for j in range(i, 0, -1):
            if _wkv[j] > _wkv[j - 1]: r_ += 1
            else: break
        a_ = max(0, i - 249); h_ = a_ + int(np.argmax(_ccv[a_:i + 1]))
        return r_ >= 3 and _lov[h_:i + 1].min() / _ccv[h_] - 1 <= -0.20 and _dvv[max(0, i - 5):i + 1].min() <= -0.10
    def _z_at(i):
        ab_ = 0
        for j in range(i, -1, -1):
            if _zxv[j] == _zxv[j] and _zzv[j] >= _zxv[j]: ab_ += 1
            else: break
        bi_ = i - ab_
        if ab_ < 3 or bi_ < i - 120 or _zxv[bi_] != _zxv[bi_]: return False
        return _dvv[max(0, bi_ - 60):i + 1].min() <= -0.15 and _ccv[i] > _m20v[i]
    _L20 = {"止跌訊號": any(_stop_at(i) for i in range(len(m) - _n20, len(m))),
            "Z 超低站回": any(_z_at(i) for i in range(len(m) - _n20, len(m))),
            "MAD 低檔": bool(_m2.iloc[-_n20:].any()),
            "VIX": VOLSIG.get("VIX") is not None and VOLSIG["VIX"] >= _d20,
            "VXN": VOLSIG.get("VXN") is not None and VOLSIG["VXN"] >= _d20,
            "台指VIX": VOLSIG.get("台指VIX") is not None and VOLSIG["台指VIX"] >= _d20,
            "融資維持率": _mg_sig is not None and _mg_sig >= _d20,
            "週月KD": bool(_wgs.iloc[-_n20:].any()),
            "年線廣度": _yb_d is not None and _yb_d >= f"{_d20:%Y-%m-%d}",
            "融資多跌": _mdl_st == "on",
            "跌停潮": _lc_d1 is not None and _lc_d1 >= f"{_d20:%Y-%m-%d}"}
    _n20on = sum(_L20.values())
    _n20txt = "、".join(k for k, v in _L20.items() if v) or "無"
    _B6 = ("止跌訊號", "Z 超低站回", "MAD 低檔", "VIX", "VXN", "週月KD")        # 有 1999~2026 長期回測的 6 盞(表格數字用這 6 盞算)
    _n6 = sum(bool(_L20[k]) for k in _B6)
    _mg9d = ((getattr(mgdd, "STOP", None) or {}).get("since") or "") if (getattr(mgdd, "STOP", None) or {}).get("on") else ""
    _mg9 = bool(_mg9d) and _mg9d >= f"{_d20:%Y-%m-%d}"                       # 9 盞版的融資多跌:訊號後 20 個交易日內(和回測一致)
    _n8 = _n6 + int(bool(_L20.get("年線廣度"))) + int(bool(_L20.get("跌停潮")))   # 8 盞版(2004 起回測):6 盞 + 年線廣度回升 + 跌停潮
    def _ld(v):                                                                 # 每盞燈的成立日(用來推算 ≥3 / 擴充版≥5 何時成立)
        try: return pd.Timestamp(v).normalize() if v is not None else None
        except Exception: return None
    def _first(f):
        for i_ in range(len(m) - _n20, len(m)):
            if f(i_): return m.index[i_]
    try: _LD = {"止跌訊號": _first(_stop_at) if _L20["止跌訊號"] else None,
           "Z 超低站回": _first(_z_at) if _L20["Z 超低站回"] else None,
           "MAD 低檔": _m2.iloc[-_n20:].idxmax() if _L20["MAD 低檔"] else None,
           "週月KD": _wgs.iloc[-_n20:].idxmax() if _L20["週月KD"] else None,
           "VIX": VOLSIG.get("VIX"), "VXN": VOLSIG.get("VXN"), "年線廣度": _yb_d, "跌停潮": _lc_d1}
    except Exception as e: print("成立日失敗", e); _LD = {}
    def _since(keys, k):
      try:
        ds_ = sorted(d for d in (_ld(_LD.get(x)) if _L20.get(x) else None for x in keys) if d is not None)
        return f"{ds_[k - 1]:%m/%d} 成立" if len(ds_) >= k else ""
      except Exception as e:
        print("成立日失敗", e); return ""
    _s6 = _since(_B6, 3) if _n6 >= 3 else ""
    _s8 = _since(_B6 + ("年線廣度", "跌停潮"), 5) if _n8 >= 5 else ""
    _n9 = _n8 + int(_mg9)
    _c4 = int(_n6 >= 3) + int(_n6 >= 4) + int(_n8 >= 5) + int(_n9 >= 5)     # 4 條件同時成立幾個(2004/11 起回測)
    try:
        _ds9 = sorted(d for d in [_ld(_LD.get(x)) if _L20.get(x) else None for x in _B6 + ("年線廣度", "跌停潮")] + [_ld(_mg9d) if _mg9 else None] if d is not None)
        _s9 = f"{_ds9[4]:%m/%d} 成立" if _n9 >= 5 and len(_ds9) >= 5 else ""
    except Exception as e:
        print("9盞成立日失敗", e); _s9 = ""
    _s4 = ""
    try:
        if _c4 >= 3:                                                          # 第 3 個條件湊齊那天 = 三個成立日裡第三早的
            _nm = m.index[-1].month
            _dd4 = sorted((x for x in (_s6, _s8, _s9, ("" if _n6 < 4 else _since(_B6, 4))) if x),
                          key=lambda x: (int(x[:2]) <= _nm, x))                # 跨年:月份比今天大的算去年
            _s4 = _dd4[2] if len(_dd4) >= 3 else ""
    except Exception as e:
        print("4條件成立日失敗", e)
    _n20cls = "hot" if _n6 >= 3 else "warm" if _n20on >= 3 else ""
    _n20msg = ("<b>回測版 ≥3 盞:落底機率高,照規則續抱,不要停損出場</b>" if _n6 >= 3 else
               (f"<b>11 盞版 ≥3,但回測版 6 盞只有 {_n6}/6</b>(多的來自 " + "、".join(k for k in ("台指VIX", "融資維持率", "年線廣度", "融資多跌", "跌停潮") if _L20.get(k)) + ",資料短、未含在回測)→ 接近落底區,照 ② 分批,還不算回測條件成立") if _n20on >= 3 else
               f"還差 {3 - _n6} 盞(回測版);照 ② 分批即可")
    calc = calc_html(df, mc["K"], {"up": UP_BAND, "dn": DN_BAND, "left": [x for x, _ in LEFT_MA],
                                   "a_dd": -CRASH_AVG["台股"][0], "a_dv": -0.204, "a_wk": 12.4, "a_mk": 32.6, "a_ck": 37.8,
                                   "s_dd": CRASH_AVG["台股"][1], "s_dv": 0.039, "s_wk": 4.5, "s_mk": 16.0, "s_ck": 16.7})
    _lit = [k for k, v in (('止跌訊號', _s1 or _s2), ('Z 超低', _zall)) if v] + [n for n, st in (('MAD', _mst), ('週月KD', _kst), ('VIX', VOLH.get('VIX', ('', ''))[1]), ('VXN', VOLH.get('VXN', ('', ''))[1]), ('台指VIX', VOLH.get('台指VIX', ('', ''))[1]), ('融資維持率', _mg_st), ('年線廣度', _yb_st), ('融資多跌', _mdl_st), ('跌停潮', _lc_st)) if st == 'on']
    lamp_chip = (f"<a{' data-z=1' if _n6 >= 3 else ''} href='#mkb' class='lchip{' hot' if _n6 >= 3 else (' on' if (_lon or _n20on >= 3) else '')}' title='台股落底指標:目前亮 " + ('、'.join(_lit) or '無') + f";近 20 日亮過 {_n20txt}。近 20 日亮過 ≥3 盞:6 個月後 89% 上漲、平均 +16%;12 個月 100% 上漲、平均 +35%(1999~2026 回測)'>"
                 + f"🚦 止跌燈 <b>{_lon}</b>/11 亮著・近 20 日新亮 <b>{_n20on}</b><small>(回測版 {_n6}/6・擴充版 {_n8}/8{"・台指VIX 暫無資料" if VIXTW_OLD else ""})</small>" + ("・<b>≥3 盞落底機率高</b>" if _n6 >= 3 else "") + ("・<b>擴充版 ≥5:歷史 4 次 12M 全漲</b>" if _n8 >= 5 else "") + ("・<b>🛡台美週線守低✔" + ("★" if _strong else "") + "</b>" if _okAll else "") + "</a>")
    _RKS = {"台指VIX": VOLH.get("台指VIX", ("", "off"))[1], "VXN": VOLH.get("VXN", ("", "off"))[1], "VIX": VOLH.get("VIX", ("", "off"))[1],
            "融資維持率": _mg_st, "週月KD": _kst, "年線廣度": _yb_st, "跌停潮": _lc_st, "季線廣度": _br_st, "MAD": _mst, "融資多跌": _mdl_st,
            "台美週線守低": "on" if _okAll else ("wait" if _ok2 else "off"), "台股週線守低": "on" if _ok2 else "off",
            "Z超低": "on" if _zall else ("wait" if (_zbi is not None or _zc2 or _zc3) else "off"),
            "止跌訊號": "on" if (_s1 or _s2) else ("wait" if (_wr >= 1 or _wdd <= -0.20 or _dv5 <= -0.10) else "off"), "日線守低": "on" if _nh >= 5 else ("wait" if _nh >= 1 else "off")}
    mk_html = ("<div id=mkb class=mkb title='平均=台股 2011、2015、2018、2020、2022、2025 六次一般股災的底部平均(不含 2000/2008 長空頭)。MA220下彎:目前=20 日斜率,達平均=斜率<0,達寬鬆=今天均線比昨天低。跌幅、乖離都以一年高點後的最低價計(會保留波段最深值);動態週K平均 12.4。"
               "寬鬆門檻=平均往較淺方向退 1 個標準差(跌幅/乖離=平均+1σ,K 值=平均+1σ)。僅供參考,長空頭會遠超過平均'>"
               f"<div class=mkh><div class=mkt><div><b>🎯 台股落底指標</b><br><span>達成平均 {_n1}/{len(BOTTOM)}・達成寬鬆 {_n2}/{len(BOTTOM)}・金叉 {_ng}/2</span>"
               f"<br><span class='lmpc{' hot' if _lon else ''}' title='亮著 = 更早亮起、到現在還沒熄的也算;近 20 日新亮 = 最近 20 個交易日才出現的訊號'>止跌燈號亮著 <b>{_lon}</b>/{2 + len(LAMPS)}</span>"
               f"<div class=l20row><div class='l20 {_n20cls}'>近 20 日新亮 <b>{_n20on}</b>/11({_n20txt})・<b>回測版 {_n6}/6</b><br>{_n20msg}"
               "<table class=l20t><tr><th>回測<small>勝率/獲利</small></th><th>次</th><th>3M</th><th>6M</th><th>12M</th></tr>"
               f"<tr class=g><td>" + ("<span class='lmp on' style='width:8px;height:8px;margin-right:2px;vertical-align:0'></span>" if _s6 else "") + "≥3 盞" + (f"<small style='display:block;color:#d9534f;font-weight:700'>{_s6}</small>" if _s6 else "") + "</td><td>8</td><td>62%/+7.9%</td><td>88%/+17.7%</td><td>100%/+37.4%</td></tr>"
               "<tr><td>≥4 盞</td><td>7</td><td>86%/+16.8%</td><td>86%/+26.1%</td><td>86%/+40.4%</td></tr>"
               f"<tr{' class=g' if _n8 >= 5 else ''} style='border-top:1px dashed #ccd'><td title='擴充版 = 6 盞 + 年線廣度回升 + 跌停潮(共 8 盞,2004 起)'>" + ("<span class='lmp on' style='width:8px;height:8px;margin-right:2px;vertical-align:0'></span>" if _s8 else "") + f"擴充版≥5<small style='display:block'>目前 {_n8}/8</small>" + (f"<small style='display:block;color:#d9534f;font-weight:700'>{_s8}</small>" if _s8 else "") + f"</td><td>4</td><td>100%/+14.2%</td><td>100%/+26.0%</td><td>100%/+59.6%</td></tr>"
               f"<tr{' class=g' if _n9 >= 5 else ''}><td title='9 盞版 = 擴充版 8 盞 + 融資多跌(2004/11 起;台指VIX、融資維持率歷史太短不列入)'>" + ("<span class='lmp on' style='width:8px;height:8px;margin-right:2px;vertical-align:0'></span>" if _s9 else "") + f"9盞版≥5<small style='display:block'>目前 {_n9}/9</small>" + (f"<small style='display:block;color:#d9534f;font-weight:700'>{_s9}</small>" if _s9 else "") + f"</td><td>4</td><td>100%/+13.8%</td><td>100%/+24.8%</td><td>100%/+60.1%</td></tr>"
               f"<tr{' class=g' if _c4 >= 3 else ''}><td title='上面 4 列(≥3 盞、≥4 盞、擴充版≥5、9 盞版≥5)同時成立 ≥3 個;2004/11 起回測。≥1、≥2 太早(2008/12、2011/10、2022/7 進場)'>" + ("<span class='lmp on' style='width:8px;height:8px;margin-right:2px;vertical-align:0'></span>" if _s4 else "") + f"<span style='letter-spacing:-.6px'>上面4顆燈</span><small style='display:block'>≥3・目前 {_c4}/4</small>" + (f"<small style='display:block;color:#d9534f;font-weight:700'>{_s4}</small>" if _s4 else "") + f"</td><td>4</td><td>100%/+14.2%</td><td>100%/+26.0%</td><td>100%/+59.6%</td></tr>"
               "<tr><td>1~2 盞</td><td>~20</td><td>63%/+4%</td><td>72%/+10%</td><td>79%/+19%</td></tr>"
               "<tr><td>隨便一天</td><td>—</td><td>64%/+2.5%</td><td>66%/+5.0%</td><td>68%/+9.5%</td></tr></table>"
               "<div class=l20n>回測為 1999~2026 的 6 盞燈(止跌訊號、Z 超低站回、MAD、VIX、VXN、週月 KD;台指VIX、融資維持率、年線廣度、融資多跌、跌停潮未含在表內),2026-12 依目前規則重算;≥3 盞後 12 個月內平均仍再跌 9%,不要一次買滿。擴充版 = 6 盞 + 年線廣度回升 + 跌停潮,共 8 盞(2004 起;跌停潮 2015 起);9 盞版再加融資多跌(訊號後 20 日內算亮),≥3 盞太早(2008/2 進場一年再跌 43%),≥5 才 4 次全漲、12 個月最差 +12%</div></div>" + crash + "</div></div></div>" + "<div class=mklp>" + VOLH.get("台指VIX", ("", ""))[0] + _mg_html + _lc_html + _yb_html + _br_html + VOLH.get("VXN", ("", ""))[0] + _kd_html + _mad_html + VOLH.get("VIX", ("", ""))[0] + VTS.get("html", "") + FI60.get("html", "") + _mdl_html + _zx_html + _stop_html + "</div></div>"   # 依單一燈號準確度排序(外資中華電訊號放在標題右側,不計燈數)
               "<div class=mkg><div><table><tr><th>指標</th><th>目前</th><th>平均</th><th>寬鬆</th><th>達平均</th><th>達寬鬆</th></tr>"
               + "".join(_rows) + "</table></div><div>"
               "<table style='margin-top:2px'><tr><th>動態KD</th><th>K / D</th><th>狀態</th><th>連續</th><th>K vs 前日</th><th>金叉</th></tr>"
               + "".join(_kdr) + "</table>" + rk_fill(RANK_HTML, _RKS) + "</div><div class=kchcol>" + kd_charts + "</div></div>" + rk_fill(RANK_FULL, _RKS) + "</div>")
    row = lambda p: f"<div class=lvr><span>-{p}%</span><i>→</i><em>{hi_px * (1 - p / 100):,.0f}</em></div>"
    _mg = closed_month_gold(df)
    def _cycle():
        _extra = []
        for _ in range(12):                             # 全部買回日會開新的一段 → 反覆計算到買回日期不再改變
            w_ = warn_state(m, _extra); y_ = exit_cycle(m, w_[3], w_[4], _mg, full_load())
            if y_["backs"] == _extra:
                break
            _extra = y_["backs"]
        return w_, y_
    (wok, wfirst, (wstart, wstart_ma), wall, wsid), cyc = _cycle()
    _l3 = dict(n=int(_n6), d=None)
    try:
        _b6d = sorted(d for d in (_ld(_LD.get(x)) if _L20.get(x) else None for x in _B6) if d is not None)
        _now3 = _b6d[2] if len(_b6d) >= 3 else None
        _p3 = "data/buyback3.json"
        _sv = json.load(open(_p3, encoding="utf-8")) if os.path.exists(_p3) else {}
        _ex = f"{cyc['exit']:%Y-%m-%d}" if cyc.get("exit") is not None and cyc["state"] != "持有" else None
        if _ex is None: _sv = {}
        elif _sv.get("exit") != _ex: _sv = {"exit": _ex}
        import cond3
        if _ex is None or pd.Timestamp(_ex) >= cond3.START:    # 新規則:落底組合第 1~7 名任一成立
            _ago3 = lambda d_: int((m.index > pd.Timestamp(d_)).sum())
            _on3 = {"止跌燈": _n6 >= 3, "共振": any(_ago3(x) < 20 for x in (VTS.get("bc") or [])),
                    "廣度回升": any(_ago3(x) < 20 for x in mkbr._sig_days(mkbr._rows(), "tw")),
                    "外資": FI60.get("ext") is not None and _ago3(FI60["ext"]) < 20}
            _l3.update(on=_on3, rkn=cond3.now(_on3))
            if _ex and not _sv.get("d"):
                _d7, _r7 = cond3.first(list(m.index), cond3.hist(), _on3, pd.Timestamp(_ex))
                if _d7 is not None: _sv.update(d=f"{_d7:%Y-%m-%d}", rk=_r7)
            _l3["rk"] = _sv.get("rk")
        elif _ex and _now3 is not None and _now3 >= pd.Timestamp(_ex) and not _sv.get("d"):
            _sv["d"] = f"{_now3:%Y-%m-%d}"
        json.dump(_sv, open(_p3, "w", encoding="utf-8"), ensure_ascii=False)
        _l3["d"] = _sv.get("d")
    except Exception as e:
        print("③ 止跌燈條件失敗", e)
    try:                                                     # 6/6 出場後第一次廣度背離(出場後先廣度回升就不算)→ ① 背離加碼
        if cyc.get("exit") is not None and cyc["state"] != "持有" and cyc.get("why") == "6/6":
            _u0, _v0, _ = br_marks(m); _v1 = next((d_ for d_, _ in _v0 if d_ > cyc["exit"]), None)
            cyc["dv1"] = _v1 if _v1 is not None and not any(cyc["exit"] < d_ <= _v1 for d_, _ in _u0) else None
    except Exception as e:
        print("① 背離加碼判斷失敗", e)
    cyc['sr'] = simple_state(m, df, cyc, mc, usf=_usf, lamp3=_l3)
    try:
        if full_save(cyc, m.index[-1]):                     # ③ 昨天以前已全部買回 → 今天起切回「持有」,重新判斷下一次 6/6 和樂活備援
            (wok, wfirst, (wstart, wstart_ma), wall, wsid), cyc = _cycle(); cyc['sr'] = simple_state(m, df, cyc, mc, usf=_usf, lamp3=_l3)
    except Exception as e: print("③ 全部買回切換失敗", e)
    try: import lhbak; LHB = lhbak.state(cyc, m["台股收盤價"])
    except Exception as e: print("樂活備援失敗", e); LHB = None
    try: import lhbt; LHBT = lhbt.html(m["台股收盤價"])
    except Exception as e: print("樂活備援回測圖失敗", e); LHBT = ""
    global EX66, VIAX
    VIAX = set(cyc.get("viax") or [])
    _eq = [pd.Timestamp("20" + seg[:6]) for seg in EQ_OUT.split(";") if len(seg) >= 6]     # 歷次回測出場(2000 年起)
    _live = sorted(set(list(cyc.get("exits6") or []) + ([cyc["exit"]] if cyc.get("exit") is not None and not cyc.get("maout") else [])))
    EX66 = sorted(_live + [d for d in _eq if all(abs((d - x).days) > 20 for x in _live)])   # 回測和網站差幾天的以網站為準
    global BRMK
    IV66 = ""; FX3 = fx3m_html(m["台股收盤價"])                 # 先算匯率卡,表頭匯率區才有數字
    try:                                                     # 年線廣度標記:回升(上市 <11% 後站上 15%)、背離(指數創 60 日高但廣度比 120 日高點低 ≥15pp,20 日內只標第一次)
        _bu, _bd, _j2 = br_marks(m)
        try:                                                 # 6/6 出場後第一次背離 → 反1 燈
            try: _sxa = _us_above(_usf, m.index)[0]
            except Exception as e: print("反1 站回年線:費半抓不到,只看台股", e); _sxa = None
            global IVQ; IVQ = inv66_state(m["台股收盤價"].astype(float), [d for d, _ in _bd], cyc["exit"] if cyc.get("why") == "6/6" else None, cyc["state"] == "持有", cyc.get("back"), [d for d, _ in _bu], _sxa)
            import inv6t; IV66 = inv66_html(IVQ, inv6t.html(m["台股收盤價"], IVQ))
            import putlamp; IV66 += putlamp.html(m["台股收盤價"], IVQ)       # 🛡 買 put 燈(和反1 同一個訊號)
        except Exception as e:
            print("反1 燈失敗", e)
        BRMK = sorted(_bu + _bd)
        try:
            global HICF; HICF = {}; _c3 = m["台股收盤價"]; _b220 = _c3.index[(_c3 < m["220日均線"]).to_numpy()]
            _z3 = [(pd.Timestamp("20" + z_[:6]), pd.Timestamp("20" + z_[7:13])) for z_ in EQ_OUT.split(";")[:-1]]
            _b3 = sorted(list(cyc.get("backs") or []) + ([cyc["back"]] if cyc.get("back") is not None else []))
            for n_, e_ in enumerate(EX66):
                b_ = next((v_ for k_, v_ in _z3 if abs((k_ - e_).days) <= 20), None) or next((x_ for x_ in _b3 if x_ > e_), None)
                nx_ = min([x_ for x_ in (b_, EX66[n_ + 1] if n_ + 1 < len(EX66) else None) if x_ is not None], default=None)
                v_ = [d_ for d_, _ in _bd if d_ > e_ and (nx_ is None or d_ <= nx_)]
                if v_ and not any(e_ < d_ <= v_[0] for d_, _ in _bu):
                    HICF[v_[0]] = (e_, float(_j2["p"][v_[0]]), float(_j2["p"].rolling(120).max()[v_[0]]), next((x_ for x_ in _b220 if e_ <= x_ < v_[0]), None))
            print("高檔確認(K 線):", [f"{x_:%Y-%m-%d}" for x_ in sorted(HICF)])
        except Exception as e:
            print("高檔確認標記失敗", e)
    except Exception as e:
        print("年線廣度標記失敗", e); BRMK = []
    BR_DV = ""                                               # 廣度背離放高檔區、廣度回升放低檔區
    BR_CHIP = ""                                             # 燈號列:年線廣度回升 / 背離(近 40 個交易日內)
    try:
        _ixb = m.index; _nowb = _ixb[-1]; _evb = {}
        for _d, _k in BRMK:
            _nb = int(_ixb.searchsorted(_nowb)) - int(_ixb.searchsorted(_d))
            if 0 <= _nb <= 40: _evb[_k] = (_d, _nb)
        try:
            _bmc = pd.read_csv("data/breadth_mk.csv", parse_dates=["Date"]).set_index("Date")
            _bqc = float((_bmc["tw200a"] / _bmc["tw200t"] * 100).dropna().iloc[-1])
        except Exception:
            _bqc = float("nan")
        _bqt = "" if _bqc != _bqc else f"・上市站上年線 {_bqc:.1f}%"
        if "up" not in _evb:
            BR_CHIP = (f"<span class=lchip title='年線廣度:回升 = 上市站上年線比例近 60 日曾 <11% 後站上 15%(止跌訊號);背離 = 指數創 60 日新高但站上年線比例比 120 日高點低 ≥15pp(高檔警示)。近 40 個交易日沒有訊號'>"
                       f"📈 年線廣度回升・無訊號{_bqt}</span>")
        for _k, (_d, _nb) in sorted(_evb.items(), key=lambda kv: kv[1][1]):
            _new = _nb <= 5
            if _k == "up":
                BR_CHIP += (f"<a{' data-z=1' if _nb <= 20 else ''} href='#kcard' onclick=\"var k=document.getElementById('kcard');if(k){{k.scrollIntoView({{behavior:'smooth',block:'center'}});k.classList.remove('kflash');void k.offsetWidth;k.classList.add('kflash')}}return false\" class='lchip brc up{' new' if _new else ''}' title='年線廣度回升(止跌訊號):上市站上年線比例近 60 日曾 <11%,{_d:%Y/%m/%d} 收盤回升站上 15%。"
                            f"回測 8 次:3 個月後 88% 上漲、平均 +9.8%;12 個月 88% / +30.2%。計入止跌燈{pvdiv.utxt(_d)}'>▲ 廣度回升 {_d:%m/%d}{"+量增" if pvdiv.uon(_d) else ""}{'(' + str(_nb) + ' 日前' + (',超過 20 日不算' if _nb > 20 else '') + ')' if _nb else '(今天)'}{_bqt}</a>")
            else:
                BR_DV += (f"<a{' data-z=1' if _nb <= 20 and cyc['state'] != '持有' else ''} href='#kcard' onclick=\"var k=document.getElementById('kcard');if(k){{k.scrollIntoView({{behavior:'smooth',block:'center'}});k.classList.remove('kflash');void k.offsetWidth;k.classList.add('kflash')}}return false\" class='lchip brc dv{' new' if _new else ''}' title='年線廣度背離(高檔警示):{_d:%Y/%m/%d} 指數創 60 日新高,但站上年線股票比例比 120 日高點低 ≥15pp。"
                            f"回測:之後 60 日平均 −0.6%、跌 ≥10% 機率 23%(平常 14%),假警報約一半'>▼ 廣度背離 {_d:%m/%d}{"+量縮" if pvdiv.on(_d) else ""}{'(' + str(_nb) + ' 日前)' if _nb else '(今天)'}{'・6/6 持有中,先不賣' if cyc['state'] == '持有' else ''}</a>")
    except Exception as e:
        print("廣度燈號失敗", e)
    ddc = dd_chart(df)
    try:                                                     # 全市場個股日K 每日更新(data/stk/)→ 裸K選股;一定要在第一次用到 fvlamp(今日漲跌、估值燈,整個 build 只算一次)之前,不然會用到前一天的
        stk.update(budget=300)
    except Exception as e:
        print("個股日K 更新失敗", e)
    _qs = all_quotes()
    try:                                                      # 曝險計算的市價下面加今日漲跌幅:個股用全市場日K,ETF 用基金/ETF 卡
        import fvlamp
        _fd = {r["code"]: (r["r"][0], r["d"]) for r in json.load(open("data/funds.json", encoding="utf-8")).get("rows", []) if r.get("kind") == "ETF" and r.get("r")}
        for _c, _q in list(_qs.items()):
            _d8 = str(_q[2]); _dq = f"{int(_d8[:3]) + 1911}-{_d8[3:5]}-{_d8[5:7]}" if len(_d8) == 7 and _d8.isdigit() else ""
            _v = next((v for v, d_ in ((fvlamp.day("T" + _c), fvlamp.day_date()), (fvlamp.day("O" + _c), fvlamp.day_date()), _fd.get(_c, (None, ""))) if v is not None and v == v and d_ == _dq), None)   # 日期一樣才顯示
            if _v is not None: _qs[_c] = [*_q[:3], round(_v * 100, 2)]
    except Exception as e:
        print("今日漲跌幅(曝險計算)失敗", e)
    quotes_js = json.dumps(_qs, ensure_ascii=False, separators=(',', ':'))
    _kbig = (week_chart(df, _vol, W_=4200, H_=560, freq="W", warn=False, years=20)         # 放大用(彈窗):日、週、月線都看近 20 年(內容延後載入,見 LAZY_IDS 的 kzbig)
             + week_chart(df, _vol, W_=14000, H_=560, freq="D", warn=False, years=20)
             + week_chart(df, _vol, W_=1400, H_=560, freq="M", warn=False, years=20))
    _kzr = {}                                                    # 放大圖 1/3/5/10 年:各自重畫(價格刻度只配合該期間),寫成 docs/lz/kr-*.html,按按鈕才下載
    try:
        import hashlib as _hl
        os.makedirs("docs/lz", exist_ok=True)
        _KW = {"D": {1: 1150, 3: 2300, 5: 3450, 10: 6900}, "W": {1: 1150, 3: 1150, 5: 1150, 10: 2300}, "M": {1: 1150, 3: 1150, 5: 1150, 10: 1150}}
        for _f, _ws in _KW.items():
            for _y, _wd in _ws.items():
                _h = week_chart(df, _vol, W_=_wd, H_=560, freq=_f, warn=False, years=_y)
                if not _h: continue
                _h = _h.replace(f"wkb kf{_f} on'", f"wkb kf{_f}'", 1).replace(" data-f=", f" data-r='{_y}' data-f=", 1)
                _fn = f"lz/kr-{_f}{_y}-{_hl.md5(_h.encode()).hexdigest()[:10]}.html"
                with open("docs/" + _fn, "w", encoding="utf-8") as _fo: _fo.write(_h)
                LZ_KEEP.add(_fn); _kzr[f"{_f}{_y}"] = _fn
    except Exception as e:
        print("放大圖分期間失敗", e); _kzr = {}
    wkc = ("<style>.kzm .ayz *{vector-effect:non-scaling-stroke}.kzm.nocmb .kcmb{display:none}.kcg,.kzm .kch{cursor:pointer}.kcg.on circle{stroke:#111;stroke-width:2}.kcd{display:none;position:absolute;left:10px;right:10px;z-index:5;background:#f5f8fd;color:#222;border:1.5px solid #9db9e0;border-radius:10px;padding:6px 36px 6px 11px;font-size:13.5px;line-height:1.6;max-height:46vh;overflow:auto;box-shadow:0 4px 16px rgba(0,0,0,.18)}.kcd.on{display:block}.kcr+.kcr{border-top:1px dashed #b9cbe4;margin-top:4px;padding-top:4px}.kcd .kcx{position:absolute;top:6px;right:6px;border:0;background:none;color:#1a5fb4;font-size:18px;font-weight:700;padding:4px 9px;cursor:pointer}.kzm .kzb .kzc{width:auto!important;font-size:14px!important;line-height:1.4;white-space:nowrap;padding:0 10px!important}.kzm.nocmb .kzb .kzc{opacity:.5}</style><div class=kwrap id=kcard><button class=kzbtn title='放大 K 線圖'>🔍 放大</button>" + week_chart(df, _vol, freq="W") + week_chart(df, _vol, freq="D") + week_chart(df, _vol, freq="M")
           + ("<div class=kzm><div class=kzb><span class=kzzb><span class=kzr><button type=button data-y=1>1 年</button><button type=button data-y=3>3 年</button><button type=button data-y=5>5 年</button><button type=button data-y=10>10 年</button><button type=button data-y=20 class=on>20 年</button><button type=button data-y=0 title='20 年整段縮進一個畫面'>全部</button></span><button type=button class=kzzo title='縮小(看更長期間)'>－</button><span class=kzzv>100%</span><button type=button class=kzzi title='放大(K 棒變大)'>＋</button><button type=button class=kzc title='顯示或隱藏落底組合第 1~7 名'>◎ 組合燈 開</button></span><button class=kzx>✕</button><div id=kzbig>" + _kbig + "</div><div class=kzrg></div><div class=kcd></div>"
              + "<div class=kzn>左右移動時,價格刻度會照畫面上那段的高低點自動調整・<b style=\'color:#ff00b4\'>▼6/6 出場</b>・<b style=\'color:#f08c00\'>▼廣度背離</b> = 指數創 60 日新高,但站上年線的股票比例比 120 日高點低 ≥15pp(高檔警示,假警報約一半)・<b style=\'color:#c0392b\'>+量縮</b> = 量價也背離:20 日均量比近 120 日最高時少 20% 以上,可信度較高・<b style=\'background:#00c853;color:#04331a;border-radius:3px;padding:0 5px\'>高檔確認</b> = 下面都成立:① 6/6 已出場 ② 出場後第一次廣度背離(收盤創 60 日新高,但站上年線的股票比近 120 日最高時少 15 個百分點以上) ③ 之前還沒出現 ▲廣度回升 → 隔天買反1(先跌破年線的話,那時就買了)。點標籤看當天數字・<b style=\'color:#13a05a\'>▲廣度回升</b> = 上市站上年線比例曾 <11%,回升站上 15%(止跌燈之一)・<b style=\'color:#c0392b\'>+量增</b> = 量也增加:20 日均量比近 60 日最低時多 20% 以上,加分但只有 3 次、樣本少・<b style=\'color:#7b1fa2\'>▽價高量縮</b>(月K 的成交量柱上方,K 棒下方的紫色圓圈「量」是同一個月,提醒往下看成交量) = 當月創一年新高,月量卻比一年最大量少 25% 以上,而且最近 12 個月內發生過月 KD 死叉(" + __import__('mvdiv').stat() + "),點標籤看日期;<b style=\'color:#00838f\'>◆量縮放量</b> = 跌深 15% 後,20 日均量縮到一年最高的一半以下,再回升 10% 且站上月線(歷史 11 次,60 天內又破底 18%;×3 = 靠很近的 3 次排成一排),點標籤看日期;<b style=\'color:#00838f\'>◇量縮到位</b> = 還在等放量・<b>K 棒下方圓圈</b> = 落底組合成立那天的名次(<b style=\'color:#d62828\'>1~4 名</b>、<b style=\'color:#e07b00\'>5~7 名</b>),按「組合燈」可隱藏;<b>點圓圈看細項</b>。<b style=\'color:#d99a00\'>★</b> = 同時 4 種以上組合成立(3 個燈一起亮)、<b style=\'color:#d99a00\'>★★</b> = 11 種全部(4 個燈)。★ 以上歷史 8 次(2008~2025)半年後都上漲、平均 +23.0%;只有 2 個燈、後來也沒變多的 4 次是 2 漲 2 跌、平均 −6.5%(已扣成本;次數很少,歷史統計,不是投資建議)。滑鼠移到 K 棒(手機點一下)看開高低收;上方可切換日/週/月線;按 ✕、空白處或 Esc 關閉</div></div></div>" if _kbig else "")
           + "<script>(function(){var w=document.currentScript.parentNode,m=w.querySelector('.kzm'),cur='W',R=0,KR=" + json.dumps(_kzr) + ";"
             "function A(q){var a=[].slice.call(w.querySelectorAll(q));if(m&&!w.contains(m))a=a.concat([].slice.call(m.querySelectorAll(q)));return a}"
             "var Z=1;function sz(keep){if(!m)return;m.querySelectorAll('.wkb').forEach(function(b){var sv=b.querySelector('svg'),ww=b.querySelector('.wkw'),sc=b.querySelector('.wks');if(!sv||!ww)return;"
             "var vb=sv.viewBox&&sv.viewBox.baseVal?sv.viewBox.baseVal.width:0;if(!vb)return;var fr=sc&&sc.scrollWidth>sc.clientWidth?(sc.scrollLeft+sc.clientWidth/2)/sc.scrollWidth:1;"
             "ww.style.minWidth='0';ww.style.width=Math.max(Math.round(vb*Z),(sc?sc.clientWidth:600))+'px';if(keep&&sc&&b.classList.contains('on'))sc.scrollLeft=fr*sc.scrollWidth-sc.clientWidth/2});"
             "var zv=m.querySelector('.kzzv');if(zv)zv.textContent=Math.round(Z*100)+'%';ax()}"
             # 只看畫面上那段的最高、最低來定價格刻度;K 棒、均線整層拉伸(線寬不變),文字和三角形只移動位置
             "var AR=0,AT=0;function ay(){if(AR)return;AR=1;var w=Math.max(0,90-(Date.now()-AT));setTimeout(function(){requestAnimationFrame(function(){AR=0;AT=Date.now();ayn()})},w)}"
             "function ayn(){if(!m)return;m.querySelectorAll('.wkb.on').forEach(function(b){var sv=b.querySelector('svg'),sc=b.querySelector('.wks');if(!sv||!sc||!sv.dataset.ay)return;"
             "var o=sv._ay||(sv._ay=JSON.parse(sv.dataset.ay)),k=sv.getBoundingClientRect().width/sv.viewBox.baseVal.width;if(!k)return;"
             "var n=o.H.length,x0=sc.scrollLeft/k,x1=Math.min(o.r,(sc.scrollLeft+sc.clientWidth)/k),i0=Math.max(0,Math.min(n-1,Math.floor((x0-o.x)/o.w))),i1=Math.max(i0,Math.min(n-1,Math.floor((x1-o.x)/o.w))),lo=1e9,hi=0,vm=0;"
             "for(var i=i0;i<=i1;i++){if(o.H[i]>hi)hi=o.H[i];if(o.L[i]<lo)lo=o.L[i];if(o.V[i]>vm)vm=o.V[i]}if(!(hi>lo))return;"
             "sv.querySelectorAll('.ayc').forEach(function(g){var i=+g.dataset.i,h=i+200<i0||i>i1;if(g._h!==h){g._h=h;g.style.display=h?'none':''}});"
             "var ph=o.b-o.t,p=hi-lo;hi+=p*Math.min(.2,62/ph*1.2);var ck=m.classList.contains('nocmb')?[]:[].filter.call(sv.querySelectorAll('.kcg'),function(g){return +g.dataset.i>=i0&&+g.dataset.i<=i1}),l0=lo,mg=.08;for(;mg<.4;mg+=.03){lo=l0-p*mg;var ta=(o.hi-o.lo)/(hi-lo),tc=o.t*(1-ta)+ph*(hi-o.hi)/(hi-lo);if(ck.every(function(g){return ta*g.dataset.y+tc<=+g.dataset.mx}))break}var key=[lo,hi,vm,k.toFixed(3)].join();if(sv._k===key)return;sv._k=key;"
             "var a=(o.hi-o.lo)/(hi-lo),c=o.t*(1-a)+ph*(hi-o.hi)/(hi-lo),Y=function(y){return a*y+c};"
             "sv.querySelector('.ayz').setAttribute('transform','matrix(1 0 0 '+a+' 0 '+c+')');"
             "sv.querySelectorAll('.aym').forEach(function(g){var y=+g.dataset.y,z=Y(y);if(g.dataset.mx)z=Math.min(z,+g.dataset.mx);g.setAttribute('transform','translate(0 '+(z-y).toFixed(2)+')')});"
             "var q=vm?o.vm/vm:1,e=o.vb*(1-q),gv=sv.querySelector('.ayv');if(gv)gv.setAttribute('transform','matrix(1 0 0 '+q+' 0 '+e+')');"
             "sv.querySelectorAll('.ayq').forEach(function(g){var y=+g.dataset.y,z=Math.max(o.vb-o.vh,q*y+e);g.setAttribute('transform','translate(0 '+(z-y).toFixed(2)+')')});"
             "sv.querySelectorAll('.ayl').forEach(function(g){var a=Y(+g.dataset.y)+ +g.dataset.p;g.setAttribute('y1',a.toFixed(1));g.setAttribute('y2',Math.max(a,Math.max(o.vb-o.vh,q*g.dataset.b+e)+ +g.dataset.o).toFixed(1))});"
             "sv.querySelectorAll('.ays').forEach(function(g){g.remove()});var u=(hi-lo)/6,t=Math.pow(10,Math.floor(Math.log(u)/Math.LN10));t*=u/t<=1?1:u/t<=2?2:u/t<=5?5:10;"
             "var h='';for(var v=Math.ceil(lo/t)*t;v<=hi;v+=t){var y=(o.t+ph*(hi-v)/(hi-lo)).toFixed(1);h+='<line class=ays x1=\"'+o.x+'\" x2=\"'+o.r+'\" y1=\"'+y+'\" y2=\"'+y+'\" stroke=\"var(--line)\" stroke-width=\".6\"/><text class=\"yax ays\" x=\"'+(o.r+3)+'\" y=\"'+(+y+3)+'\" font-size=\"9.5\" fill=\"var(--mut)\">'+(Math.round(v)||0).toLocaleString()+'</text>'}"
             "var bg=sv._g;if(!bg){bg=sv._g=document.createElementNS('http://www.w3.org/2000/svg','g');sv.insertBefore(bg,sv.firstChild);sv._t=document.createElementNS('http://www.w3.org/2000/svg','g');sv.insertBefore(sv._t,sv.querySelector('.wkx'))}"
             "sv._t.innerHTML=h;bg.innerHTML='';[].slice.call(sv._t.querySelectorAll('line')).forEach(function(z){bg.appendChild(z)});ax()})}"
             "function ax(){if(!m)return;ay();m.querySelectorAll('.wkb.on').forEach(function(b){var sv=b.querySelector('svg'),sc=b.querySelector('.wks');if(!sv||!sc)return;var vb=sv.viewBox.baseVal.width,k=sv.getBoundingClientRect().width/vb;if(!k)return;"
             "var rx=(sc.scrollLeft+sc.clientWidth)/k-46/k;b.querySelectorAll('.yax').forEach(function(t){if(!t.dataset.x0)t.dataset.x0=t.getAttribute('x');var x0=+t.dataset.x0;t.setAttribute('x',Math.min(x0,rx));t.classList.toggle('yfl',rx<x0-1)})})}"
             "if(m)m.addEventListener('scroll',function(){ax()},true);window.addEventListener('resize',function(){ax()});"
             "function sr(){if(m){sz(false);m.querySelectorAll('.wks').forEach(function(x){x.scrollLeft=x.scrollWidth});ax()}}"
             "function go(f){cur=f;A('.wkb').forEach(function(x){var inm=m&&m.contains(x);x.classList.toggle('on',x.dataset.f==f&&(!inm||String(x.dataset.r||0)==String(R)))});A('.ksel').forEach(function(s){s.value=f});sr();"
             "try{localStorage.setItem('kfreq',f)}catch(e){}}"
             "document.addEventListener('change',function(e){var s=e.target;if(s.classList&&s.classList.contains('ksel')&&(w.contains(s)||(m&&m.contains(s)))){var v=s.value;if(R&&m)ld(v,R,function(){go(v)});else go(v)}});"
             "function kc(g){var p=m.querySelector('.kcd');m.querySelectorAll('.kcg.on').forEach(function(z){z.classList.remove('on')});p.classList.toggle('on',!!g);m.querySelectorAll('.kcl,.wkx').forEach(function(z){z.style.display='none'});if(!g)return;g.classList.add('on');"
             "p.innerHTML='<button type=button class=kcx aria-label=關閉>✕</button>'+g.dataset.t;"
             "var b=g.closest('.wkb'),l=b.querySelector('.kcl'),x=b.querySelector('.wkinfo');if(x)x.style.display='none';var h=b.querySelector('.wkt'),kb=p.parentNode;if(h)p.style.top=(h.getBoundingClientRect().top-kb.getBoundingClientRect().top+kb.scrollTop-4)+'px';if(g.classList.contains('kch'))p.style.top=(kb.scrollTop+kb.clientHeight-p.offsetHeight-6)+'px';if(l){l.setAttribute('x1',g.dataset.x);l.setAttribute('x2',g.dataset.x);l.setAttribute('stroke',g.dataset.c);l.style.display=''}}"
             "if(m)m.addEventListener('click',function(e){var t=e.target,g=t.closest&&t.closest('.kcg,.kch');if(g){e.stopPropagation();kc(g)}else if(!(t.closest&&t.closest('.kcd'))||t.closest('.kcx'))kc(null)},true);"
             "if(m){var cb=m.querySelector('.kzc'),cs=function(h){m.classList.toggle('nocmb',h);cb.textContent='◎ 組合燈 '+(h?'關':'開');kc(null);ax()},ch=false;try{ch=localStorage.getItem('kcmb')==='0'}catch(e){}cs(ch);cb.onclick=function(){ch=!ch;cs(ch);try{localStorage.setItem('kcmb',ch?'0':'1')}catch(e){}}}"
             "if(m){var kb=m.querySelector('#kzbig');if(kb&&window.MutationObserver)new MutationObserver(function(){go(cur)}).observe(kb,{childList:true})}"
             "var f0='W';try{f0=localStorage.getItem('kfreq')||'W'}catch(e){}if(w.querySelector('.kf'+f0))go(f0);"
             "var zb=w.querySelector('.kzbtn');if(!m){zb.style.display='none';return}"
             "zb.addEventListener('click',function(){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex';go(cur)});"
             "function ld(f,r,cb){if(!r||m.querySelector('.wkb[data-f=\"'+f+'\"][data-r=\"'+r+'\"]')||!KR[f+r]){cb();return}"
             "fetch(KR[f+r]).then(function(x){if(!x.ok)throw 0;return x.text()}).then(function(t){var g=m.querySelector('.kzrg'),d=document.createElement('div');d.innerHTML=t;var el=d.firstElementChild;if(!el){cb();return}g.appendChild(el);"
             "[].slice.call(el.querySelectorAll('script')).forEach(function(o){var n=document.createElement('script');n.text=o.text;o.parentNode.replaceChild(n,o)});cb()}).catch(function(){cb()})}"
             "function yr(n){m.querySelectorAll('.kzr button').forEach(function(x){x.classList.toggle('on',x.dataset.y==String(n))});"
             "if(n==0||n==20){R=0;go(cur);var b=m.querySelector('.wkb.on'),sv=b&&b.querySelector('svg'),sc=b&&b.querySelector('.wks');Z=(n==0&&sv&&sc)?Math.max(.05,sc.clientWidth/sv.viewBox.baseVal.width):1;sz(false);if(sc)sc.scrollLeft=sc.scrollWidth;return}"
             "var c0=document.body.style.cursor;document.body.style.cursor='progress';ld(cur,n,function(){document.body.style.cursor=c0;R=KR[cur+n]?n:0;Z=1;go(cur);ax()})}"
             "m.addEventListener('click',function(e){var r=e.target.closest&&e.target.closest('.kzr button');if(r){yr(+r.dataset.y);return}var t=e.target.closest&&e.target.closest('.kzzi,.kzzo');if(t){Z=Math.max(.05,Math.min(4,Z*(t.classList.contains('kzzi')?1.5:1/1.5)));if(Math.abs(Z-1)<.05)Z=1;sz(true);m.querySelectorAll('.kzr button').forEach(function(x){x.classList.remove('on')});return}"
             "if(e.target===m||(e.target.closest&&e.target.closest('.kzx')))m.style.display='none'});"
             "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.style.display='none'})})();</script></div>")
    cyl = cycle_lines(cyc, z)
    insl = ins_lines(cyc) + (lhbak.lines(LHB) if LHB else [])
    _tip = "\n".join(cyl).replace("'", "")
    _w6c, _w6n = w66_conf()
    _w6wait = all(wok) and not _w6c                                  # 6/6 成立但還沒滿 3 天
    cyl_html = (f"<br><span title='{_tip}' style='display:inline;font-size:11px;font-weight:700;color:#ffd60a'>{cycle_short(cyc)}</span>" if cyl and (cyc["state"] != "持有" or not all(wok))
                else f"<br>(6/6 連續第 {_w6n}/{W66_DAYS} 天,滿 {W66_DAYS} 天收盤才執行)" if _w6wait else "<br>(目前已達 6/6,請開始執行)" if all(wok) else "")
    mk = lambda ok: "✔" if ok else "✖"
    _wd = warn_dates()
    _dt = lambda k: (f"<i style='font-style:normal;color:var(--mut);font-size:.92em'>({_wd[k]:%m/%d}{' 起' if k in (2, 3) else ''})</i>" if _wd[k] is not None else "")
    wlines = (f"{mk(wok[0])} 本段曾 Z>1.5{_dt(0)}　{mk(wok[1])} 9 欄曾全 BUY{_dt(1)}<br>{mk(wok[2])} BUY 數≤3(現 {int(sum(now[c] == 'BUY' for c in XCOLS[:9]))}){_dt(2)}　{mk(wok[3])} 週月 KD 雙死叉{_dt(3)}"
              f"<br>{mk(wok[4])} 本段 5 年乖離曾>15%(現 {pct(now['5年線乖離%'])}){_dt(4)}<br>{mk(wok[5])} 本段 90>120、120>150、150>180 曾同時全 BUY{_dt(5)}")
    wnote = ((f"本段自 {wstart:%Y-%m-%d} 全部買回重算" if wstart_ma == "buy" else
              f"本段自 {wstart:%Y-%m-%d} 站回 MA{model.SEG_MA}" if wstart_ma == "ma" else f"本段自 {wstart:%Y-%m-%d} Z 上穿 {model.SEG_RESET_Z:g}")
             if wstart is not None else "Z 目前在 0 以下") + (f"|首次 6/6:{wfirst:%Y-%m-%d}" if wfirst is not None and all(wok) else "")
    if all(wok): wlines += (f"<br><b style='color:#c0392b'>6/6 連續第 {_w6n}/{W66_DAYS} 天" + ("(已確認,照規則轉出)" if _w6c else f",滿 {W66_DAYS} 天收盤才轉出") + "</b>")
    cards.append(("過熱轉弱警示", f"{sum(wok)} / 6{'　⚠' if all(wok) else ''}<small>{wlines}</small><small>{wnote}</small><div class='ptip{' hot' if all(wok) else ''}'>⚠ 6/6 成立須轉出：獲利金額 反1(00632R)1/5、中華電 1/5、現金 3/5!!(續漲 +5%、第一次廣度背離:各用現金再買反1 1/5;破年線:中華電和現金全部買反1;反1 跌 15% 賣 1/3,跌 25% 或 −15~−25% 站上 MA10 或 ③ 條件一成立 賣剩下;之後跌 15/20/25/30% 分批轉回股票){cyl_html}</div>"))
    cards.append(("近一年最高價", f"{hi_px:,.2f}<small>{hi_dt:%Y-%m-%d}|目前收盤距高點 <b style='color:{'#d9534f' if dd < 0 else 'inherit'}'>{dd:+.1%}</b></small>" + (f"<small>高點後最低 {lo_px:,.2f}({lo_dt:%Y-%m-%d})|最大跌幅 <b style='color:#d9534f'>{lo_dd:+.1%}</b></small>" if lo_dd < 0 else "")))
    cards.append(("距高點下跌 10~25% 對應指數", "".join(row(p) for p in (10, 15, 20, 25))))
    cards.append(("距高點下跌 30~40% 對應指數", "".join(row(p) for p in (30, 35, 40))))
    # 卡片排序(依你的箭頭):第一排 收盤、Z-SCORE、220日線、BUY 數、近一年最高價;第二排 季年線乖離、5/10年乖離、下跌對應指數 兩格、MAD
    assert len(cards) == 11
    cards = [cards[i] for i in (0, 7, 3, 1, 6, 8, 4, 5, 9, 10, 2)]     # 第一排:收盤、過熱轉弱警示、220日線、Z-SCORE、BUY 數
    # Z-SCORE 卡片整合三組數字(Z-SCORE / MAD ZSCORE / BUY 數),各用不同顏色與編號分區,避免看錯
    def zsec(color, label, big, lines):
        return (f"<div class=zsec style='border-left-color:{color}'><i class=zlab style='color:{color}'>{label}</i>"
                f"<i class=zbig>{big}</i>{''.join(f'<small>{x}</small>' for x in lines)}</div>")
    _cl = m["台股收盤價"].tolist(); _px = now["台股收盤價"]
    zlv = [(t, z_level(_cl, t)) for t in (0.0, 0.5)]
    zlv_html = ("<span style='display:inline-block;margin-left:10px;vertical-align:middle;font-size:11px;line-height:1.35;font-weight:700;color:#1f6feb' "
                "title='收盤要到約這個價位,480 日 Z-SCORE 才會等於 0(右側先決條件)或 0.5(本段重算門檻);每天重算'>"
                + "<br>".join(f"{'Z≤0' if t == 0 else 'Z=0.5'} ≈ {v:,.0f} <span style='display:inline;font-size:11px;color:#d9534f'>{v / _px - 1:+.1%}</span>" for t, v in zlv)
                + "</span>")
    zhtml = (zsec("#1f6feb", "① Z-SCORE(480天)", f"{z:.2f}{zlv_html}", [zread, f"Z低檔 {lo:.2f}｜Z高檔 {hi:.2f}", f"Z超低 {now['Z超低檔']:.2f}｜Z超高 {now['Z超高檔']:.2f}<span style='display:inline;font-size:10px;color:var(--mut)'>(±2σ)</span>"])
             + zsec("#8250df", "② MAD ZSCORE", f"{now['MAD ZSCORE']:.2f}", [f"MAD 低檔 {now['MAD 低檔']:.2f}｜高檔 {now['MAD 高檔']:.2f}"])
             + zsec("#d97706", "③ BUY 數(5>10 ~ 80>90 共 9 欄)", f"{len(buy9)} / 9",
                    ['、'.join(c.replace('天Z', '') for c in buy9) or '目前沒有 BUY', f"全部 12 欄:{sum(now[c] == 'BUY' for c in XCOLS)} 個"]))
    # ④ 動態 KD 摘要(與下方「日 / 週 / 月 動態 KD」表同一份資料,只是複製一份到上方)
    def kdline(n, v):
        col = "#d9534f" if v["state"] == "黃金交叉" else "#2e9e5b" if v["state"] == "死亡交叉" else "var(--mut)"
        tip = f"{n}KD K {v['K']:.1f}|D {v['D']:.1f}|K 合理低檔~高檔 {v['low']:.1f}~{v['high']:.1f}" + (f"|{v['zone']}" if v["zone"] else "")
        return (f"<div title='{tip}' style='display:flex;justify-content:space-between;flex-wrap:wrap;gap:0 4px;letter-spacing:-.35px;font-size:12px;font-weight:700;line-height:1.55;white-space:nowrap'>"
                f"<span style='display:inline;font-size:12px;color:var(--fg)'>{n}KD {v['K']:.1f}/{v['D']:.1f}</span>"
                f"<span style='display:inline;font-size:12px;color:{col}'>{v['state']}{(' ' + run_txt(n)) if run_txt(n) else ''}</span></div>")
    zhtml += ("<div class=zsec style='border-left-color:#00897b'><i class=zlab style='color:#00897b'>④ 日 / 週 / 月 動態KD</i>"
              + "".join(kdline(n, v) for n, v in k.items()) + "</div>")
    zi = next(k for k, c in enumerate(cards) if c[0] == "Z-SCORE(480天)")
    cards[zi] = ("Z-SCORE 區(①藍 ②紫 ③橘 ④綠)", zhtml)
    cards = [c for c in cards if not c[0].startswith("5>10 ~ 80>90天Z")]
    # 220日線卡片整合四組數字(220日線訊號 / 近一年最高價 / 季年線乖離 / 5·10年線乖離),各用不同顏色與編號分區
    def wrapsec(color, label, html):
        return f"<div class=zsec style='border-left-color:{color}'><i class=zlab style='color:{color}'>{label}</i>{html}</div>"
    byt = {c[0]: c[1] for c in cards}
    ma_color = {"BUY": "#c62828", "SELL": "#2e7d32"}.get(ma_lab, "#1565c0")
    mhtml = (wrapsec(ma_color, "① 220日線 訊號", byt["220日線 ±"])
             + wrapsec("#0f9d8f", "② 近一年最高價", byt["近一年最高價"])
             + wrapsec("#c2185b", "③ 季線 / 年線乖離", byt["季線 / 年線乖離"])
             + wrapsec("#6d4c41", "④ 5年 / 10年線乖離", byt["5年 / 10年線乖離"]))
    mi = next(k for k, c in enumerate(cards) if c[0] == "220日線 ±")
    cards[mi] = ("220日線區(①~④ 分區顯示)", mhtml)
    cards = [c for c in cards if c[0] not in ("近一年最高價", "季線 / 年線乖離", "5年 / 10年線乖離")]
    # 美元兌台幣(含小走勢圖)移到「過熱轉弱警示」卡片下方,讓收盤卡片不要太長
    _w = next(k for k, c in enumerate(cards) if c[0] == "過熱轉弱警示")
    # 已收完月 K(日曆月,當月未過完不算):放在警示紅框下方、美元兌台幣上方
    _mc_col = "#d9534f" if mc["state"] == "黃金交叉" else "#2e9e5b" if mc["state"] == "死亡交叉" else "inherit"
    # 注意:卡片 CSS 有 .card span{display:block},所以這裡的 span 都要寫 display:inline
    # 寫成一行,並把美元兌台幣小走勢圖從 44px 壓到 26px,讓這張卡片總高度幾乎不變(不撐高第一排)
    # 一行顯示日期、交叉、K、D;12px 會超出卡片 232px 的內寬(208px),所以用 11px(實測約 201px)
    _s = "display:inline;font-size:11px"
    mc_html = (f"<div style='margin-top:6px;font-size:11px;font-weight:700;white-space:nowrap'>"
               f"<span style='{_s};font-weight:400;color:var(--mut)'>已收完月K {mc['date']:%m/%d}</span> "
               f"<span style='{_s};color:{_mc_col}'>{mc['state'] or '—'}</span> K {mc['K']:.1f} "
               f"<span style='{_s};font-weight:400;color:var(--mut)'>D {mc['D']:.1f}</span></div>")
    fx_html = re.sub(r"height:\s*44px", "height:26px", fx_html)                 # fx.py 小走勢圖原本 44px
    cards[_w] = (cards[_w][0], cards[_w][1] + mc_html)   # 美元兌台幣小卡已移除(右欄有近 3 個月匯率)
    # 距高點下跌 10~25% 與 30~40% 合併成一張(-10% ~ -40%)
    _i1 = next(k for k, c in enumerate(cards) if c[0].startswith("距高點下跌 10~25%"))
    _i2 = next(k for k, c in enumerate(cards) if c[0].startswith("距高點下跌 30~40%"))
    cards[_i1] = ("距高點下跌 10~70% 對應指數", cards[_i1][1] + cards[_i2][1] + "".join(row(p) for p in (45, 50, 55, 60, 65, 70)))
    del cards[_i2]
    _tw_ohlc = pd.DataFrame({"High": m["最高價"], "Low": m["最低價"], "Close": m["台股收盤價"]}).astype(float).dropna()
    _tw_ohlc.index = pd.to_datetime(_tw_ohlc.index)
    try:                                                   # 成交金額(億)給 MA 通道卡算「半年最大量週低點」
        _vv = _vol.copy(); _vv.index = pd.to_datetime(_vv.index)
        _tw_ohlc["Volume"] = _vv.reindex(_tw_ohlc.index)
    except Exception as e:
        print("台股量併入失敗", e)
    # 台股改用本站證交所資料(Yahoo ^TWII 有時少最後一天,會讓訊號晚一天);美股仍用 Yahoo
    try:
        EM_HTML = etfmargin.html()                         # 熱門 ETF 融資餘額(近 3 個月)
    except Exception as e:
        print("ETF 融資失敗", e); EM_HTML = ""
    try:
        EC_HTML = etfchip.html()                           # 0050/00631L/00685L/00632R 主力、三大法人買賣超(簡表 + 全圖彈窗)
    except Exception as e:
        print("ETF 籌碼失敗", e); EC_HTML = ""
    try:
        FD_CHIP, FD_HTML = fundcard.page_html()            # 標頭「ETF / 基金」按鈕 + 大表彈窗(每天抓一次,走勢資料另存 docs/funds_ch.json)
    except Exception as e:
        print("基金/ETF 卡片失敗", e); FD_CHIP = FD_HTML = ""
    for _nm, _f in (("景氣循環報價", cycq.update), ("月營收", lambda: rev.run(update=True, budget=120))):
        try: _f()                                            # DRAM 現貨價、SCFI、BDI 每天累積;月營收補最近 3 個月
        except Exception as e: print(_nm, "失敗", e)
    try:
        NK_CHIP, NK_HTML = nkcard.page_html(paused=cyc["state"] != "持有", eq_out=EQ_OUT, live_exit=cyc.get("exit"), tx=m["台股收盤價"].astype(float))
    except Exception as e:
        print("裸K選股失敗", e); NK_CHIP = NK_HTML = ""
    try:
        FY_CHIP, FY_HTML = flyer.page_html(paused=cyc["state"] != "持有")   # 要在裸K之後(用裸K 三條件);6/6 出場中暫停進場
    except Exception as e:
        print("飆股候選失敗", e); FY_CHIP = FY_HTML = ""
    # ── 📐 本益比燈號(放在 6/6 買賣規則上方):只看本益比位置的歷史傾向 + 搭配 6/6 的提醒
    PE_LAMP = ""
    if PEV:
        _q = PEV["q"]
        _A = (("🟢", "可分批買進", "#1e8e3e", "#e8f6ec", "歷史最便宜 20%:12 個月後 +14.5%、勝率 93%、賺賠比 3.8") if _q < 0.2 else
              ("⚪", "觀望・不加碼", "#666", "#f3f3f3", "歷史 20~60%:12 個月後約 −0.5%、勝率 35~38%、賺賠比 1.6,表現最弱") if _q < 0.6 else
              ("🟡", "續抱", "#b35300", "#fff4e0", "歷史 60~80%:12 個月後 +13.9%、勝率 69%、賺賠比 2.6") if _q < 0.8 else
              ("🟡", "續抱・偏多", "#b35300", "#fff4e0", "歷史最高 20%:12 個月後 +23.9%、勝率 91%、賺賠比 3.6(本益比高常是獲利谷底,不是該賣)"))
        _hold = cyc["state"] == "持有"
        _six = ("6/6 持有中:照本益比燈號操作即可" if _hold else
                "6/6 出場中:以 6/6 為準,先不加碼;本益比燈號只當參考" if _A[1] != "可分批買進" else
                "6/6 出場中但本益比最便宜:可小量分批,主力資金仍照 6/6")
        PE_LAMP = (f"<a{' data-z=1' if _A[1] == '可分批買進' else ''} href='#pecard' onclick=\"var e=document.getElementById('pecard');if(e){{event.preventDefault();e.open=true;e.scrollIntoView({{behavior:'smooth',block:'center'}})}}\" "
                   f"title='{_A[4]}。點一下看本益比圖與回測' style='display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;margin:0 0 6px;padding:6px 12px;border-radius:12px;border:2px solid {_A[2]};background:{_A[3]};"
                   f"color:#333;font-size:13px;text-decoration:none'><b style='color:#5a32a3'>📐 本益比燈號</b> <span>{PEV['pe']:.1f} 倍・歷史 {_q:.0%}</span>"
                   f"&nbsp;<span style='padding:1px 10px;border-radius:999px;background:{_A[2]};color:#fff;font-weight:900'>{_A[1]}</span>"
                   f"<small style='flex-basis:100%;color:#555'>{_A[4]}</small><small style='flex-basis:100%;color:{'#1e8e3e' if _hold else '#c0392b'};font-weight:700'>↳ {_six}</small></a>")
    # ── 🎼 五線 + 🛤 樂活 燈號(放在本益比燈號下面)
    if FLV:
        _z, _ch = FLV["z"], FLV["ch"]; _hold = cyc["state"] == "持有"
        _B = (("🟢", "可分批買", "#1e8e3e", "#e8f6ec", f"五線悲觀以下({_z:+.2f}σ)+ 樂活已回中間({_ch:.0%}):回測 3 個月 +5.2%(69%)、1 年 +17.6%(89%)、賺賠比 1.3") if _z <= -1 and _ch > 0.2 else
              ("🟡", "準備・等止跌", "#b35300", "#fff4e0", f"五線已到悲觀以下({_z:+.2f}σ),但樂活還貼著下軌({_ch:.0%}):3 個月 −1.3%(49%),等回到 20% 以上再買") if _z <= -1 else
              ("🟠", "兩個都高・不追", "#c0392b", "#fdecea", f"五線 {_z:+.2f}σ、樂活 {_ch:.0%}:1 年 +7.2%(66%)、最差一成 −17%,新資金先不加碼") if _z >= 1 and _ch >= 0.8 else
              ("⚪", "觀望", "#666", "#f3f3f3", f"五線 {_z:+.2f}σ(悲觀線 {FLV['L'][-1]:,.0f},還差 {FLV['px'] / FLV['L'][-1] * 100 - 100:+.1f}%)・樂活 {_ch:.0%}(下軌 {FLV['lo']:,.0f})"))
        _six2 = "6/6 持有中:可照這個燈號操作" if _hold else ("6/6 出場中:以 6/6 為準;這個燈號只當參考" if _B[1] != "可分批買" else "6/6 出場中:可小量分批,主力資金仍照 6/6")
        PE_LAMP += (f"<a{' data-z=1' if _B[1] == '可分批買' else ''} href='#flcard' onclick=\"var e=document.getElementById('flcard');if(e){{event.preventDefault();e.open=true;e.scrollIntoView({{behavior:'smooth',block:'center'}})}}\" "
                    f"title='點一下看五線譜、樂活通道圖與回測' style='display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;margin:0 0 6px;padding:6px 12px;border-radius:12px;border:2px solid {_B[2]};background:{_B[3]};"
                    f"color:#333;font-size:13px;text-decoration:none'><b style='color:#1a5fb4'>🎼 五線 + 🛤 樂活</b> <span>五線 {_z:+.2f}σ・樂活 {_ch:.0%}</span>"
                    f"&nbsp;<span style='padding:1px 10px;border-radius:999px;background:{_B[2]};color:#fff;font-weight:900'>{_B[1]}</span>"
                    f"<small style='flex-basis:100%;color:#555'>{_B[4]}</small><small style='flex-basis:100%;color:{'#1e8e3e' if _hold else '#c0392b'};font-weight:700'>↳ {_six2}</small></a>")
    try:
        SP_CHIP, SP_HTML = spcard.page_html()            # 美股產業預估本益比(FactSet 每週五)
    except Exception as e:
        print("美股產業本益比失敗", e); SP_CHIP = SP_HTML = ""
    try:
        NEWS_CHIP, NEWS_HTML = news.page_html()
    except Exception as e:
        print("新聞失敗", e); NEWS_CHIP, NEWS_HTML = "", ""
    try:
        SG_CHIP, SG_HTML = sector.page_html(tx=m["台股收盤價"].astype(float), paused=cyc["state"] != "持有")   # 族群熱度(產業成交佔比、相對強度)
    except Exception as e:
        print("族群熱度失敗", e); SG_CHIP = SG_HTML = ""
    try:
        CB_CHIP, CB_HTML = cycboard.page_html(paused=cyc["state"] != "持有", cyc_txt=str(cyc.get("state", "")))          # 景氣循環看板(營收谷底翻正)
    except Exception as e:
        print("景氣循環看板失敗", e); CB_CHIP = CB_HTML = ""
    try:
        import cmdty
        CM_CHIP, CM_HTML = cmdty.page_html()             # 商品・航運位階(原油、黃金、白銀、BDI、航運股)
    except Exception as e:
        print("商品航運位階失敗", e); CM_CHIP = CM_HTML = ""
    try: VL_CHIP, VL_HTML = volamp.html(VLQ)
    except Exception as e: print("量縮後放量燈失敗", e)
    MC_HTML = ""                                          # 🇺🇸 CPI・PPI・原油 年增率與基期(原油用上面剛更新的 data/cmdty.csv)
    try:
        import macro
        macro.update()
    except Exception as e: print("CPI/PPI 更新失敗", e)
    try: MC_HTML = macro.html()
    except Exception as e: print("CPI/PPI 卡片失敗", e)
    try:
        _sx = [pd.Timestamp(d.replace("/", "-")) for d, *_ in SIX_HIST]          # 歷史出場日(回測表)+ 之後網站實際追蹤到的 6/6 出場
        _sx += [pd.Timestamp(d) for d in (cyc.get("exits6") or []) if pd.Timestamp(d) > _sx[-1] + pd.Timedelta(days=60)]
        SX_HTML = six_exit_html(m, _sx)     # 2000 年以來 6/6 出場點與之後最低點跌幅
    except Exception as e:
        print("6/6 出場點圖失敗", e); SX_HTML = ""
    _us_t, _us_b = usma.card(fetcher=lambda sym: _tw_ohlc.iloc[-2500:] if sym == "%5ETWII" else _usf(sym))
    try: GX["ma"] += usma.sig_chips()                        # 台股、美股目前的均線買賣訊號
    except Exception as e: print("均線訊號列失敗", e)
    US_HTML = (f"<div class='pyb usb' id=usb><div class=pyh><b>📈 {_us_t}</b><button class=usxb title='展開/收起各指數明細'>展開 ▾</button></div>{_us_b}</div>"
               "<script>(function(){var c=document.getElementById('usb'),b=c.querySelector('.usxb');"
               "function set(o){c.classList.toggle('open',o);b.textContent=o?'收起 ▴':'展開 ▾';try{localStorage.setItem('usopen',o?'1':'')}catch(e){}}"
               "b.addEventListener('click',function(){set(!c.classList.contains('open'))});"
               "var o0=false;try{o0=localStorage.getItem('usopen')==='1'}catch(e){}set(o0)})();</script>")
    try:                                                   # 頂部膠囊:四指數站上年線 X/4
        _f4 = getattr(usma, "LAST_FOUR", {}) or {}; _k4 = sum(v >= 0 for v in _f4.values())
        _ab = {"台股加權": "台", "S&P 500": "S&P", "那斯達克": "NAS", "費半 SOX": "費半"}
        four_chip = ("" if len(_f4) < 4 else
                     f"<a{' data-z=1' if _k4 == 4 else ''} href='#usb' class=tchip style='background:{'#e60000' if _k4 == 4 else '#fff8d6' if _k4 >= 2 else '#e6f4ea'};color:{'#fff' if _k4 == 4 else '#8a6d00' if _k4 >= 2 else '#1e7d45'}{';font-weight:800;box-shadow:0 0 0 3px #f6b3b1' if _k4 == 4 else ''}' "
                     f"title='四指數站上年線:{'、'.join(f'{k} {v:+.1%}' for k, v in _f4.items())}'>📈 四指數站上年線 <b>{_k4}/4</b> "
                     + "".join(f"<small style='color:{'#fff' if _k4 == 4 else '#d9534f' if _f4[k] >= 0 else '#2e9e5b'}'>{'✔' if _f4[k] >= 0 else '✘'}{_ab.get(k, k)}</small>" for k in _f4) + "</a>")
    except Exception as e:
        print("四指數膠囊失敗", e); four_chip = ""
    cards = [c for c in cards if c[0] != "MAD ZSCORE"]            # MAD 已整合進 Z-SCORE 卡片
    cards.append(("最高價回檔對應價(輸入最高價)", "<div class=cin><label>最高價<input id=cph type=number inputmode=decimal step=any value='" + f"{hi_px:.2f}" + "' aria-label='最高價'></label></div>" + "".join(f"<div class=lvr2 style='grid-template-columns:3em 1fr'><span>-{p}%</span><em id=ch{p}>—</em></div>" for p in range(10, 90, 10))))
    cards.append(("跌 2~20% 對應價(輸入股價)", "<div class=cin><label>股價<input id=cpy type=number inputmode=decimal step=any value='" + f"{now['台股收盤價']:.2f}" + "' aria-label='股價'></label></div>" + "".join(f"<div class=lvr2 style='grid-template-columns:3em 1fr'><span>-{p}%</span><em id=cy{p}>—</em></div>" for p in range(2, 22, 2))))
    crow = lambda p: f"<div class=lvr2><span>-{p}%</span><em id=cx{p}>—</em><u id=cs{p}>—</u></div>"
    chead = "<div class=lvr2 style='font-size:11px;color:var(--mut)'><span>跌幅</span><em>價格</em><u>可買股數</u></div>"
    cards.append(("跌幅對應價與可買股數", f"<div class=cin><label>可用資金<input id=ccap type=number inputmode=decimal step=any placeholder='例:1000000' aria-label='可用資金'></label><label>股價<input id=cpx type=number inputmode=decimal step=any value='{now['台股收盤價']:.2f}' aria-label='股價'></label></div>{chead}{''.join(crow(p) for p in range(5, 45, 5))}"))
    cards.append(("跌幅對應價與可買股數(續)", chead + "".join(crow(p) for p in range(45, 65, 5)) + "<small>股數 = 可用資金 ÷ 對應價(無條件捨去,不含手續費)</small>"))
    wcls = "w3" if all(wok) else "w2" if sum(wok) >= 4 else "w1"                   # 警示卡底色:全中=紅、4~5 項=黃、其餘=綠
    mcls = {"BUY": "m_buy", "SELL": "m_sell"}.get(ma_lab, "m_mid")                  # 220日線底色:BUY=紅(台股慣例)、SELL=綠、其餘=藍灰
    _pal = ["#1565c0", "#0f9d8f", "#c2185b", "#e08a00", "#7b3fc9"]
    _wk = next(k for k, c in enumerate(cards) if c[0] == "過熱轉弱警示")    # 過熱轉弱警示 → 移到右欄曝險計算下方
    warn_chip = (f"<a{' data-z=1' if all(wok) else ''} href='#wrn' class=tchip style='background:{'#0a8f3c' if all(wok) else '#fff8d6' if sum(wok) >= 4 else '#e6f4ea'};color:{'#fff' if all(wok) else '#8a6d00' if sum(wok) >= 4 else '#1e7d45'}{';font-weight:800;box-shadow:0 0 0 3px #a9e0bd' if all(wok) else ''}' "
                 f"title='過熱轉弱警示:6/6 成立就照規則轉出'>🔥 過熱轉弱 <b>{sum(wok)}/6</b>{(' ⚠轉出' if _w6c else f' 第{_w6n}/{W66_DAYS}天') if all(wok) else ''}</a>")
    try:
        _w6 = warn_detail_html(m, wok, wstart, wstart_ma, wfirst)
    except Exception as e:
        print("6/6 條件說明失敗", e); _w6 = ""
    _bd_html = ""
    try:                                                     # 年線廣度背離:高檔警示(2026-12 新增;不計入 6/6)
        _bm = pd.read_csv("data/breadth_mk.csv", parse_dates=["Date"]).set_index("Date")
        _tt = _bm["tw200t"] + _bm["otc200t"]; _p2 = (_bm["tw200a"] + _bm["otc200a"]) / _tt.where(_tt > 300) * 100
        _bj = pd.DataFrame({"c": m["台股收盤價"], "p": _p2}).dropna()
        _nhi = _bj["c"] >= _bj["c"].rolling(60).max(); _pm = _bj["p"].rolling(120).max(); _gp = _pm - _bj["p"]
        _hit = _bj.index[_nhi & (_gp >= 15)]
        _k = len(_bj) - 1 - _bj.index.get_loc(_hit[-1]) if len(_hit) else 999
        _c60 = float(_bj["c"].iloc[-1] / _bj["c"].iloc[-60:].max() - 1); _pn, _pmn = float(_bj["p"].iloc[-1]), float(_pm.iloc[-1])
        if _k < 20:
            _hd = _hit[-1]; _g = float(_gp.loc[_hd])
            _bd_st, _bd_t = "on", (f"<span style='color:#c0392b;font-weight:700'>⚠ {_hd:%m/%d} 指數創 60 日新高,但年線廣度 {float(_bj['p'].loc[_hd]):.0f}%,比 120 日高點低 {_g:.0f}pp</span>"
                                    + ("(≥20pp,較強)" if _g >= 20 else "") + f"・亮到 {20 - _k} 個交易日後")
        else:
            _bd_st, _bd_t = ("wait" if _c60 > -0.02 and _pmn - _pn >= 10 else "off"), f"指數距 60 日高點 {_c60:+.1%}・年線廣度 {_pn:.0f}%(120 日高點 {_pmn:.0f}%,差 {_pmn - _pn:.0f}pp)"
        _bd_bc, _bd_bg = {"on": ("#d9534f", "#fde2e1"), "wait": ("#e6c84f", "var(--yl)")}.get(_bd_st, ("#ccd", "var(--bg)"))
        _bd_html = (f"<div class=stp style='margin-top:6px;border-color:{_bd_bc};background:{_bd_bg};font-size:12px;font-weight:400;line-height:1.45' title='指數收盤創 60 日新高,但上市櫃股票站上年線(200 日線)的比例,比自己近 120 日高點低 15 個百分點以上 → 大盤靠少數股撐、多數股票已跌破年線。"
                    "回測 2006~2026 共 23 次:之後 60 日平均 −0.6%(平常 +2.8%)、120 日 +1.4%(平常 +6.4%)、60 日內跌 ≥10% 機率 23%(平常 14%);低 ≥20pp 共 12 次:60 日 −1.7%、跌 ≥10% 25%。"
                    "抓到 2007/10、2011/6、2015/10、2025/1、2026/9,但也有 13 次之後仍上漲,只當警示、不單獨出場。不計入 6/6'>"
                    f"{lamp(_bd_st)}<span style='font-weight:700'>🌡 年線廣度背離</span><small>(高檔警示)</small> {_bd_t}"
                    "<small style='display:block;color:var(--mut)'>回測 2006~2026:亮燈後 60 日平均 −0.6%、跌 ≥10% 機率 23%(平常 +2.8%、14%);假警報約一半,只當警示</small></div>")
    except Exception as e:
        print("年線廣度背離失敗", e)
    WARN_HTML = (f"<div class='card ovc {wcls}' id=wrn><span class=ct style='color:{_pal[_wk % 5]};border-bottom-color:{_pal[_wk % 5]}'>過熱轉弱警示"
                 + ("<button type=button class=w6btn title='6/6 條件、目前符合哪些、何時符合、什麼時候重新計算'>ℹ 條件說明</button>" if _w6 else "") + "</span>"
                 f"<b>{cards[_wk][1]}</b>{_w6}{_bd_html}</div>")
    cards = [c for c in cards if c[0] != "過熱轉弱警示"]
    cards_html = "".join(
        (f"<div class='card pyc'>{b}</div>" if a == "金字塔加碼" else
         f"<div class='card{' ' + wcls if a == '過熱轉弱警示' else ' ' + mcls if a.startswith('220日線') else ''}'>"
         + ("" if a.startswith("收盤(") else f"<span class=ct style='color:{_pal[k % 5]};border-bottom-color:{_pal[k % 5]}'>{a}</span>") + f"<b>{b}</b></div>")
        for k, (a, b) in enumerate(cards))
    kd_rows = "".join(
        f"<tr><td>{n}KD</td><td>{v['K']:.1f}</td><td>{v['D']:.1f}</td><td>{v['low']:.1f} ~ {v['high']:.1f}</td>"
        f"<td class='{'hi' if v['zone'] == 'K值高檔' else 'lo' if v['zone'] == 'K值低檔' else ''}'>{v['zone'] or '—'}</td><td class='{'gold' if v['state'] == '黃金交叉' else 'dead' if v['state'] == '死亡交叉' else ''}'>{v['state']}{kd_run_html[n]}</td></tr>"
        for n, v in k.items())

    cols = ["開盤價", "最高價", "最低價", "台股收盤價", "20日均線", "60日均線", "220日均線", "240日均線",
            "生命線60*3%", "BUY(220日)2%", "SELL(220日)1%", "季線乖離", "年線乖離", "5年線乖離%", "10年線乖離%",
            "Z-SCORE", "Z超低檔", "Z低檔", "Z高檔", "Z超高檔", "Z方向", "MAD ZSCORE"] + ZCOLS + XCOLS + ["週KD", "月KD"]
    head = "".join(f"<th class='{'xh xc' if c in XCOLS else ''}'>{c.replace('台股', '')}</th>" for c in ["日期"] + cols)
    body = ""
    for d, r in m.iloc[::-1].head(TABLE_DAYS).iterrows():
        body += f"<tr class=r><td>{d:%Y-%m-%d}</td>{''.join(cell(c, r) for c in cols)}</tr>"

    c1 = chart(m.tail(CHART_DAYS), [("台股收盤價", "#1f77b4", 1.5, None), ("20日均線", "#f0ad4e", 1, None), ("60日均線", "#8e44ad", 1, None),
                                   ("220日均線", "#d9534f", 1.4, None), ("240日均線", "#2e9e5b", 1.4, None)], "台股加權指數 與均線")
    c2 = chart(m.tail(CHART_DAYS), [("Z-SCORE", "#1f77b4", 1.6, None), ("Z超高檔", "#8b0000", 1.3, "dash"), ("Z高檔", "#d9534f", 1, "dot"), ("Z低檔", "#2e9e5b", 1, "dot"), ("Z超低檔", "#0b5d2a", 1.3, "dash")], "480天 Z-SCORE 與動態高低檔(超高/超低 = ±2σ)")
    c3 = chart(m.tail(CHART_DAYS), [("MAD ZSCORE", "#1f77b4", 1.6, None), ("MAD 高檔", "#d9534f", 1, "dot"), ("MAD 低檔", "#2e9e5b", 1, "dot")], "MAD ZSCORE 與動態高低檔")
    c4 = zchart(m)
    c5 = chart(m.tail(CHART_DAYS), [("週K", "#1f77b4", 1.5, None), ("週D", "#f0ad4e", 1.5, None), ("週K高檔", "#d9534f", 1, "dot"), ("週K低檔", "#2e9e5b", 1, "dot")], "動態週 KD(K、D 與 K 合理高低檔)", 360)
    c6 = chart(m.tail(CHART_DAYS), [("月K", "#1f77b4", 1.5, None), ("月D", "#f0ad4e", 1.5, None), ("月K高檔", "#d9534f", 1, "dot"), ("月K低檔", "#2e9e5b", 1, "dot")], "動態月 KD(K、D 與 K 合理高低檔)", 360)
    ma_html, _ = ma_channel(m)
    stamp = datetime.now(TPE)
    rk = rule_checks(cyc)
    rules_html = rules_simple(cyc['sr'], cyc)
    TRI_CHIP = ""                                            # 燈號列:落底組合燈(止跌燈 / 台美共振 / 廣度回升 / 外資賣到極端,任 2~4 個同時成立;依歷史排名上色)
    try:
        _ixd = m.index
        _tdago = lambda d_: int((_ixd > pd.Timestamp(d_)).sum())
        try:
            _ta = _n6 >= 3
        except NameError:
            _ta = False
        _tb = any(_tdago(x) < 20 for x in (VTS.get("bc") or []))
        _tc = any(k_ == "up" and _tdago(d_) < 20 for d_, k_ in (BRMK or []))
        _te = FI60.get("ext") is not None and _tdago(FI60["ext"]) < 20
        _on = {"止跌燈": bool(_ta), "共振": bool(_tb), "廣度回升": bool(_tc), "外資": bool(_te)}
        # 排名(2007~2026 回測;依 3/6/12 個月平均上漲機率 → 再跌 <5% → 最深再跌 排序)
        _RK = [("止跌燈+廣度回升+外資", "3(2)", "+16.8%(100%)", "+31.7%(100%)", "+84.5%(100%)", "−0.8%", "−1%", "100%", "20/04、25/05、26/12"),
               ("止跌燈+共振+廣度回升+外資", "3(2)", "+17.5%(100%)", "+30.4%(100%)", "+82.6%(100%)", "−0.6%", "−1%", "100%", "20/04、25/05、26/12"),
               ("廣度回升+外資", "4(3)", "+17.5%(100%)", "+28.8%(100%)", "+67.3%(100%)", "−0.8%", "−1%", "100%", "20/04、22/11、25/05、26/11"),
               ("共振+廣度回升+外資", "4(3)", "+18.4%(100%)", "+28.3%(100%)", "+66.0%(100%)", "−0.4%", "−1%", "100%", "20/04、22/11、25/05、26/11"),
               ("共振+廣度回升", "7(6)", "+13.3%(83%)", "+21.6%(100%)", "+46.0%(100%)", "−2.7%", "−8%", "83%", "09/03、15/10、18/11、20/04、22/11、25/05、26/11"),
               ("止跌燈+外資", "7(6)", "+9.1%(83%)", "+20.2%(100%)", "+46.7%(100%)", "−4.8%", "−11%", "50%", "08/12、11/10、15/08、16/02、20/04、25/04、26/12"),
               ("止跌燈+共振+廣度回升", "5(4)", "+13.7%(75%)", "+25.0%(100%)", "+56.0%(100%)", "−3.1%", "−8%", "75%", "09/03、15/10、20/04、25/05、26/12"),
               ("止跌燈+廣度回升", "6(5)", "+11.1%(80%)", "+21.9%(80%)", "+47.3%(100%)", "−4.1%", "−10%", "60%", "09/03、12/02、15/10、20/04、25/05、26/12"),
               ("止跌燈+共振", "8(7)", "+9.6%(57%)", "+22.1%(100%)", "+45.6%(100%)", "−4.8%", "−11%", "57%", "08/12、09/03、11/10、15/09、16/02、20/04、25/04、26/12"),
               ("止跌燈+共振+外資", "7(6)", "+7.9%(50%)", "+19.8%(100%)", "+45.3%(100%)", "−5.1%", "−11%", "50%", "08/12、11/10、15/09、16/02、20/04、25/04、26/12"),
               ("共振+外資", "10(9)", "+4.7%(67%)", "+14.7%(89%)", "+38.7%(89%)", "−7.7%", "−43%", "56%", "08/07、08/12、11/09、15/09、16/01、19/01、20/04、22/11、25/04、26/11")]
        _DET = {'止跌燈+廣度回升+外資': [('2020/04/08', '新冠疫情底', '+20%', '+27%', '+71%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/12/17', '這次', None, None, None, None)], '止跌燈+共振+廣度回升+外資': [('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/12/18', '這次', None, None, None, None)], '廣度回升+外資': [('2020/04/08', '新冠疫情底', '+20%', '+27%', '+71%', '0%'), ('2022/11/02', '2022 升息空頭底', '+19%', '+23%', '+33%', '-1%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/11/24', '這次', None, None, None, None)], '共振+廣度回升+外資': [('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2022/11/04', '2022 升息空頭底', '+20%', '+24%', '+33%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/11/24', '這次', None, None, None, None)], '共振+廣度回升': [('2009/03/27', '金融海嘯底', '+20%', '+36%', '+48%', '-3%'), ('2015/10/01', '2015~16 股災', '0%', '+3%', '+11%', '-8%'), ('2018/11/13', '中美貿易戰', '+5%', '+6%', '+19%', '-4%'), ('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2022/11/04', '2022 升息空頭底', '+20%', '+24%', '+33%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/11/24', '這次', None, None, None, None)], '止跌燈+外資': [('2008/12/17', '金融海嘯底', '+15%', '+37%', '+67%', '-9%'), ('2011/10/13', '歐債危機', '-3%', '+2%', '+1%', '-11%'), ('2015/08/31', '2015~16 股災', '+4%', '+6%', '+13%', '-6%'), ('2016/02/18', '2015~16 股災', '0%', '+8%', '+17%', '-3%'), ('2020/04/07', '新冠疫情底', '+22%', '+28%', '+73%', '0%'), ('2025/04/25', '關稅股災底', '+18%', '+41%', '+110%', '0%'), ('2026/12/17', '這次', None, None, None, None)], '止跌燈+共振+廣度回升': [('2009/03/27', '金融海嘯底', '+20%', '+36%', '+48%', '-3%'), ('2015/10/01', '2015~16 股災', '0%', '+3%', '+11%', '-8%'), ('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/12/18', '這次', None, None, None, None)]}
        _DET.update({'止跌燈+廣度回升': [('2009/03/19', '金融海嘯底', '+22%', '+48%', '+56%', '-1%'), ('2012/02/02', '歐債危機後', '0%', '-5%', '+1%', '-10%'), ('2015/10/01', '2015~16 股災', '0%', '+3%', '+11%', '-8%'), ('2020/04/08', '新冠疫情底', '+20%', '+27%', '+71%', '0%'), ('2025/05/02', '關稅股災底', '+13%', '+36%', '+98%', '-1%'), ('2026/12/17', '這次', None, None, None, None)], '止跌燈+共振': [('2008/12/17', '金融海嘯底', '+15%', '+37%', '+67%', '-9%'), ('2009/03/27', '金融海嘯底', '+20%', '+36%', '+48%', '-3%'), ('2011/10/13', '歐債危機', '-3%', '+2%', '+1%', '-11%'), ('2015/09/11', '2015~16 股災', '-3%', '+6%', '+11%', '-8%'), ('2016/02/19', '2015~16 股災', '0%', '+8%', '+16%', '-3%'), ('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2025/04/25', '關稅股災底', '+18%', '+41%', '+110%', '0%'), ('2026/12/18', '這次', None, None, None, None)], '止跌燈+共振+外資': [('2008/12/17', '金融海嘯底', '+15%', '+37%', '+67%', '-9%'), ('2011/10/13', '歐債危機', '-3%', '+2%', '+1%', '-11%'), ('2015/09/11', '2015~16 股災', '-3%', '+6%', '+11%', '-8%'), ('2016/02/19', '2015~16 股災', '0%', '+8%', '+16%', '-3%'), ('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2025/04/25', '關稅股災底', '+18%', '+41%', '+110%', '0%'), ('2026/12/18', '這次', None, None, None, None)], '共振+外資': [('2008/07/25', '金融海嘯(還沒到底)', '-40%', '-41%', '-3%', '-43%'), ('2008/12/12', '金融海嘯底', '+11%', '+39%', '+74%', '-5%'), ('2011/09/16', '歐債危機', '-11%', '+6%', '+3%', '-12%'), ('2015/09/11', '2015~16 股災', '-3%', '+6%', '+11%', '-8%'), ('2016/01/20', '2015~16 股災', '+9%', '+18%', '+24%', '0%'), ('2019/01/04', '中美貿易戰', '+17%', '+15%', '+29%', '0%'), ('2020/04/24', '新冠疫情底', '+22%', '+24%', '+67%', '0%'), ('2022/11/04', '2022 升息空頭底', '+20%', '+24%', '+33%', '0%'), ('2025/04/25', '關稅股災底', '+18%', '+41%', '+110%', '0%'), ('2026/11/18', '這次', None, None, None, None)]})
        def _dst(ev_, rk_):                                       # 細項統計:賺賠比、最差、前後兩段(用下表整數 % 算)
            o_ = ""
            for j_, n_ in ((2, "3 個月"), (3, "6 個月"), (4, "12 個月")):
                v_ = [(int(e_[0][:4]), float(e_[j_].rstrip("%"))) for e_ in ev_ if e_[j_] is not None]
                a_ = [x for _, x in v_]; g_ = [x for x in a_ if x > 0]; l_ = [x for x in a_ if x < 0]
                f_ = lambda q_: f"{sum(q_) / len(q_):+.1f}%({len(q_)} 次)" if q_ else "無"
                o_ += (f"<tr><td>{n_}</td><td>{len(a_)}</td><td>{rk_[j_].split('(')[0]}</td><td>{len(g_) / len(a_):.0%}</td><td>{'沒虧過' if not l_ else f'{(sum(g_) / len(g_)) / (-sum(l_) / len(l_)):.1f}'}</td>"
                       f"<td>{np.percentile(a_, 10):+.0f}%</td><td>{f_([x for y_, x in v_ if y_ <= 2018])}</td><td>{f_([x for y_, x in v_ if y_ >= 2019])}</td></tr>")
            return ("<table class='cmet cmst' style='margin-top:10px'><tr><th>抱多久</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>2018 以前</th><th>2019 起</th></tr>" + o_ + "</table>"
                    "<div style='font-size:12px;color:#777;margin-top:4px'>次數很少,只能參考;加權指數計算,未扣成本。歷史統計/回測,不是投資建議。</div>")
        _tp = "data/tri3.json"
        _tv = json.load(open(_tp, encoding="utf-8")) if os.path.exists(_tp) else {}
        _cm = _tv.get("cmb")
        if _cm is None:                                      # 第一次:用回測算出的最近成立日
            _cm = {"止跌燈+廣度回升+外資": "2026-12-17", "止跌燈+共振+廣度回升+外資": "2026-12-18", "止跌燈+外資": "2026-12-17",
                   "止跌燈+共振+廣度回升": "2026-12-18", "止跌燈+廣度回升": "2026-12-17", "止跌燈+共振": "2026-12-18", "止跌燈+共振+外資": "2026-12-18",
                   "廣度回升+外資": "2026-11-24", "共振+廣度回升+外資": "2026-11-24", "共振+廣度回升": "2026-11-24", "共振+外資": "2026-11-18"}
        _hit = {}
        for _k in [r_[0] for r_ in _RK]:
            _all = all(_on[p_] for p_ in _k.split("+"))
            if _all and (not _cm.get(_k) or _tdago(_cm[_k]) >= 20):
                _cm[_k] = f"{_ixd[-1]:%Y-%m-%d}"            # 第一次同時成立那天
            if _cm.get(_k) and _tdago(_cm[_k]) < 20:          # 成立後亮 20 個交易日
                _hit[_k] = pd.Timestamp(_cm[_k])
        _tv["cmb"] = _cm
        # --- 走勢圖資料:各燈亮的區間 + 各組合成立日(種子 = 2021/12~2026/12/18 回測)
        _hv = _tv.get("hist") or {'止跌燈': [['2022-07-29', '2022-08-17'], ['2025-04-25', '2025-06-02'], ['2026-12-17', '2026-12-18']], '共振': [['2022-11-04', '2022-12-01'], ['2025-04-25', '2025-05-23'], ['2026-11-13', '2026-12-10'], ['2026-12-18', '2026-12-24']], '廣度回升': [['2022-11-02', '2022-11-29'], ['2025-05-02', '2025-05-29'], ['2026-11-24', '2026-12-21']], '外資': [['2022-04-11', '2022-07-28'], ['2022-10-21', '2022-12-05'], ['2025-03-31', '2025-05-28'], ['2026-11-18', '2026-12-24']]}
        _today = f"{_ixd[-1]:%Y-%m-%d}"
        for k_, v_ in _on.items():
            if not v_:
                continue
            L_ = _hv.setdefault(k_, [])
            if L_ and L_[-1][1] >= _today:
                continue
            if L_ and _tdago(L_[-1][1]) <= 6:
                L_[-1][1] = _today
            else:
                L_.append([_today, _today])
        _tv["hist"] = _hv
        _hit, _lst = {}, {}                                  # _hit = 今天同時成立(起始日);_lst = 最近一段(起, 迄)
        _iv = {k_: [(pd.Timestamp(a_), pd.Timestamp(b_)) for a_, b_ in v_] for k_, v_ in _hv.items()}
        _d9 = [x for x in _ixd if x >= pd.Timestamp("2021-12-01")]
        _o9 = {k_: [any(a_ <= x <= b_ for a_, b_ in _iv.get(k_, [])) for x in _d9[:-1]] + [_on[k_]] for k_ in _on}
        for _k in [r_[0] for r_ in _RK]:
            _z = [all(_o9[p_][i_] for p_ in _k.split("+")) for i_ in range(len(_d9))]
            _e9 = next((i_ for i_ in range(len(_z) - 1, -1, -1) if _z[i_]), None)
            if _e9 is None: continue
            _s9 = _e9
            while _s9 > 0 and _z[_s9 - 1]: _s9 -= 1
            _lst[_k] = (_d9[_s9], _d9[_e9], _e9 - _s9 + 1)
            if _e9 == len(_z) - 1: _hit[_k] = _d9[_s9]
        _ev5 = _tv.get("ev5") or {'2025-05-02': [1, 2, 3, 4, 5, 7, 8], '2026-12-17': [1, 6, 8], '2026-12-18': [2, 7, 9, 10], '2022-11-02': [3], '2026-11-24': [3, 4, 5], '2022-11-04': [4, 5, 11], '2025-04-25': [6, 9, 10, 11], '2026-11-18': [11]}
        for i_, r_ in enumerate(_RK):
            dd_ = _cm.get(r_[0])
            if dd_ and dd_ > "2026-12-18" and (i_ + 1) not in _ev5.get(dd_, []):
                _ev5.setdefault(dd_, []).append(i_ + 1)
        _tv["ev5"] = _ev5
        json.dump(_tv, open(_tp, "w", encoding="utf-8"), ensure_ascii=False)
        _best = min([i_ for i_, r_ in enumerate(_RK) if r_[0] in _hit], default=None)
        _tr = ""
        for i_, r_ in enumerate(_RK):
            _h = r_[0] in _hit
            _cl = ((["cmr"] if i_ < 4 else ["cmo"] if i_ < 7 else ["cmg"]) if _h else []) + ["cmx"]
            _cls = (" class='" + " ".join(_cl) + "'") if _cl else ""
            _tr += (f"<tr{_cls}><td>{i_ + 1}</td><td>{len(r_[0].split('+'))}</td><td class=cmn>{r_[0].replace('+', '＋')}</td><td>{r_[1]}</td>"
                    f"<td>{r_[2]}</td><td>{r_[3]}</td><td>{r_[4]}</td><td>{r_[5]}</td><td>{r_[6]}</td><td>{r_[7]}</td>"
                    f"<td class=cmd>{(f"✔ 今天成立<small style='display:block;font-weight:600'>{_hit[r_[0]]:%m/%d} 起・第 {_lst[r_[0]][2]} 天</small>") if _h else (f"<span style='color:#888!important;font-weight:600'>{_lst[r_[0]][0]:%m/%d}~{_lst[r_[0]][1]:%m/%d} 成立過<small style='display:block'>已結束</small></span>" if r_[0] in _lst and _tdago(_lst[r_[0]][1]) < 20 else '')}<span class=cmar>▼ 細項</span></td><td class=cmt>{r_[8]}</td></tr>")
            if r_[0] in _DET:
                _pxs = m["台股收盤價"]; _er = ""
                for e_ in _DET[r_[0]]:
                    if e_[2] is None:
                        _t0 = pd.Timestamp(e_[0]); _p0 = float(_pxs.asof(_t0))
                        _now_r = float(_pxs.iloc[-1]) / _p0 - 1; _low = float(_pxs[_pxs.index >= _t0].min()) / _p0 - 1
                        _er += f"<tr class=cmnow><td>{e_[0]}</td><td>這次</td><td colspan=3 style='text-align:center!important'>進行中・迄今 {_now_r * 100:+.1f}%</td><td>{_low * 100:+.1f}%(至今)</td></tr>"
                    else:
                        _er += "<tr>" + "".join(f"<td>{x_}</td>" for x_ in e_) + "</tr>"
                _tr += (f"<tr class=cmdet style='display:none'><td colspan=12><div class=cmbx>"
                        f"<b class=trt style='font-size:15px'>第 {i_ + 1} 名:{r_[0].replace('+', ' + ')}(皆在近 20 個交易日內)</b>"
                        f"<div class=trst><div><b>{r_[1].split('(')[0]} 次</b><span>2007 年至今</span></div><div><b>{r_[2].split('(')[0]}</b><span>3 個月平均({r_[2].split('(')[1].rstrip(')')} 上漲)</span></div>"
                        f"<div><b>{r_[3].split('(')[0]}</b><span>6 個月平均({r_[3].split('(')[1].rstrip(')')} 上漲)</span></div><div><b>{r_[4].split('(')[0]}</b><span>12 個月平均({r_[4].split('(')[1].rstrip(')')} 上漲)</span></div>"
                        f"<div><b>{r_[5]}</b><span>之後平均再跌(最深 {r_[6]})</span></div></div>"
                        f"<table class=cmet><tr><th>日期</th><th>當時</th><th>3 個月</th><th>6 個月</th><th>12 個月</th><th>之後再跌</th></tr>{_er}</table>{_dst(_DET[r_[0]], r_)}</div></td></tr>")
        _tr += "<tr class=cmz><td>—</td><td>—</td><td class=cmn>隨便一天(對照)</td><td>82(78)</td><td>+2.5%(68%)</td><td>+5.8%(72%)</td><td>+11.6%(71%)</td><td>−8.4%</td><td>−47%</td><td>49%</td><td></td><td class=cmt></td></tr>"
        _st = "　".join(("✔" if v_ else "✘") + k_ for k_, v_ in _on.items())
        def _chart5():
            """近 20 年加權走勢 + 四個燈亮的期間 + 各組合成立日。2021/11 以前 = 回測重算(和下表同一套規則);之後 = data/tri3.json 每天累加"""
            try:
                import cond3; _H20 = cond3.H20
                _E20 = dict(cond3.E20)
                _pz = m["台股收盤價"].dropna(); _pz = _pz[_pz.index >= _pz.index[-1] - pd.DateOffset(years=20)]
                _ix = _pz.index; _n0 = len(_ix)
                _36 = "0123456789abcdefghijklmnopqrstuvwxyz"
                _gap = "".join(_36[min(35, (y_ - x_).days)] for x_, y_ in zip(_ix[:-1], _ix[1:]))      # 相鄰交易日相差幾天(省檔案大小)
                _nr = lambda ds: int(min(_ix.searchsorted(pd.Timestamp(ds)), _n0 - 1))
                _iv2 = [[[_nr(a_), max(_nr(a_), int(_ix.searchsorted(pd.Timestamp(b_), side="right")) - 1)] for a_, b_ in _H20[k_] + _hv.get(k_, []) if pd.Timestamp(b_) >= _ix[0]]
                        for k_ in ("止跌燈", "共振", "廣度回升", "外資")]
                _e2 = {}; _lr = {}
                for k_, v_ in sorted({**_E20, **_ev5}.items()):
                    if pd.Timestamp(k_) < _ix[0]: continue
                    i_ = _nr(k_)
                    for r_ in sorted(v_):                             # 同一組合 60 個交易日內只算第一次(和下表一致)
                        if r_ in _lr and i_ - _lr[r_] < 60: continue
                        _lr[r_] = i_; _e2.setdefault(i_, []).append(r_)
                # 6/6 出場(EX66 = 歷次回測 + 網站實際)與「出場後第一次廣度背離」(先出現 ▲廣度回升的不算,和反1 燈同一套規則)
                _end = {pd.Timestamp("20" + z_[:6]): pd.Timestamp("20" + z_[7:13]) for z_ in EQ_OUT.split(";")[:-1]}
                _bks = sorted(list(cyc.get("backs") or []) + ([cyc["back"]] if cyc.get("back") is not None else []))
                _x6, _w6 = [], []
                _ret = dict(re.findall(r"(\d{4}/\d\d/\d\d) ([+−][\d.]+%)", INV66_EACH))
                for n_, e_ in enumerate(EX66):
                    b_ = next((v_ for k_, v_ in _end.items() if abs((k_ - e_).days) <= 20), None) or next((x_ for x_ in _bks if x_ > e_), None)
                    nx_ = min([x_ for x_ in (b_, EX66[n_ + 1] if n_ + 1 < len(EX66) else None) if x_ is not None], default=None)
                    if e_ >= _ix[0]: _x6.append([_nr(e_), None if b_ is None else _nr(b_)])
                    v_ = [d_ for d_, t_ in (BRMK or []) if t_ == "dv" and d_ > e_ and (nx_ is None or d_ <= nx_)]
                    if v_ and v_[0] >= _ix[0] and not any(t_ == "up" and e_ < d_ <= v_[0] for d_, t_ in BRMK):
                        _h6 = HICF.get(v_[0]); _w6.append([_nr(v_[0]), _ret.get(f"{v_[0]:%Y/%m/%d}", ""), f"{_h6[3]:%Y/%m/%d}" if _h6 and _h6[3] is not None else ""])
                _dat = json.dumps({"x": _x6, "w": _w6, "s": f"{_ix[0]:%Y-%m-%d}", "g": _gap, "c": [int(round(float(x))) for x in _pz.values], "v": _iv2, "e": sorted(_e2.items()),
                                   "k": [["止跌燈 共振 廣度回升 外資".split().index(p_) for p_ in r_[0].split("+")] for r_ in _RK]}, separators=(",", ":"))
                _nv = ""
                try:
                    import nav20
                    _ipx = None
                    try:
                        _fc = json.load(open("docs/funds_ch.json", encoding="utf-8")); _q = _fc["ds"]["00632R"]
                        _ipx = pd.Series(_q[1], index=pd.to_datetime(_fc["dt"][_q[0]:_q[0] + len(_q[1])]), dtype=float).dropna()
                    except Exception as e:
                        print("淨值走勢:反1 價格讀不到,用指數反向", e)
                    _J = nav20.update(m, set(EX66), {_ix[x_[0]] for x_ in _w6}, {_ix[i_]: min(v_) for i_, v_ in _e2.items() if min(v_) <= 7}, cyc.get("sr"), DD_STEPS, SIMPLE_R2, R1_27 if EX66 and EX66[-1] >= R1_27S else R1_NEW, _ipx)
                    _nv = NAV_HTML.replace("@DATA@", nav20.data(_J, m["台股收盤價"].astype(float)))
                    print(f"淨值走勢:到 {_J['e']},{len(_J['a'])} 天")
                except Exception as e:
                    print("淨值走勢失敗", e)
                return C20_HTML.replace("@NAVB@", "<button class='c1b' id=n2o style='margin-left:8px'>💰 照訊號操作的淨值走勢 ▼</button>" if _nv else "").replace("@DATA@", _dat) + _nv
            except Exception as e:
                print("落底組合走勢圖失敗", e)
            return ""
        _cx = _chart5()
        _box = ("<div id=trim onclick=\"if(event.target===this)this.style.display='none'\"><div class=trb><button class=trx onclick=\"document.getElementById('trim').style.display='none'\">✕</button>"
                "<b class=trt>🎯 落底組合燈:任 2~4 個訊號今天同時成立</b>"
                f"<div class=trn style='font-size:13.5px'><b>今天:{_st}</b><br><b>怎麼看</b>:組合裡的每個燈今天都是 ✔,那一列才會上色。所以三個燈的組合成立時,裡面兩個燈的組合一定也成立。少一個就結束,結束後不再當買點。</div><!--BYN-->" + _cx + f"<div class=trn style='font-size:13.5px'><br><span class=cmk style='background:#ffd9d9'>1~4 名今天成立</span> <span class=cmk style='background:#ffe6c7'>5~7 名今天成立</span> <span class=cmk style='background:#eef1f5'>8~11 名今天成立</span>"
                "　<b>點任一列看每次細項和賺賠比</b>;依 3 / 6 / 12 個月平均上漲機率排序(同分比再跌 &lt;5% 機率、最深再跌)</div>"
                "<div style='overflow-x:auto'><table class=trtb onclick=\"var r=event.target.closest('tr.cmx');if(r){var n=r.nextElementSibling;if(n&&n.classList.contains('cmdet')){var o=n.style.display!=='none';n.style.display=o?'none':'table-row';r.classList.toggle('cmop',!o)}}\"><tr><th>排名</th><th>燈數</th><th>組合</th><th>次數<br><small>(完整)</small></th><th>3 個月</th><th>6 個月</th><th>12 個月</th>"
                "<th>平均<br>再跌</th><th>最深<br>再跌</th><th>再跌<br>&lt;5%</th><th>目前</th><th>出現時間</th></tr>" + _tr + "</table></div>"
                "<div class=trn>止跌燈 = 回測版近 20 日 ≥ 3 盞;共振 = 台美共振買點;廣度回升 = 上市站上年線比例 &lt;11% 後回升;外資 = 外資 60 日累計 ≤ −3%(<b>賣到極端</b>,不必等連買 5 天)。"
                "括號 = 上漲機率;次數括號 = 已走完 12 個月的次數;再跌 = 之後 6 個月內最多再跌多少。同一波 60 個交易日只算第一天。單一個燈亮起後算 20 個交易日有效。"
                "<br><b>為什麼結束就不算</b>(前 7 名任一;成立期間每一天各算一筆,看哪天進場都有效嗎,不是叫你天天買;抱 3 個月):今天真的成立 176 天,平均 +10.4%、勝率 85%、賺賠比 4.1、最差一成 −1%(2018 以前 +8.3%、2019 起 +13.7%);條件已不全、但離成立不到 20 天的 54 天,平均 +3.3%、勝率 52%、賺賠比 2.1、最差一成 −10%(+0.3%、+14.0%);隨便一天 +2.3%、65%、1.0、−11%。相鄰的日子高度重疊,扣成本 0.47%。"
                "<br><b>前 4 名都是「廣度回升 + 外資」這個核心,但每組只有 2~3 次完整紀錄;第 5 名「共振 + 廣度回升」有 6 次紀錄,最可靠。仍照紀律 ② 分批買進。</b>"
                "<br>以上是歷史統計/回測,不是投資建議</div></div></div>")
        _BD = [("第 1 天一次買完", 9, "<b>+10.9%</b>", "78%", "8.2", "−1%", "+7.2%", "+18.5%"), ("分 3 天", 9, "+10.6%", "78%", "5.7", "−1%", "+6.9%", "+17.9%"),
               ("<b>分 5 天</b>", 9, "+10.2%", "78%", "4.9", "−2%", "+6.9%", "+17.0%"), ("分 10 天", 9, "+9.0%", "78%", "3.5", "−3%", "+6.1%", "+14.8%"), ("分 20 天", 9, "+7.8%", "78%", "3.7", "−3%", "+5.6%", "+12.0%")]
        _BDH = ("買法", "筆數", "3 個月平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起")
        _byn = ("<details class=byn><summary>🛒 <b>亮燈後要分幾天買?</b> 建議第 1 天起分 3~5 天買完 <span>回測 ▾</span></summary><div style='overflow-x:auto'><table><tr>" + "".join(f"<th>{x_}</th>" for x_ in _BDH) + "</tr>"
                + "".join("<tr>" + "".join(f"<td>{x_}</td>" for x_ in r9) + "</tr>" for r9 in _BD) + "</table></div>"
                "<div>① 1~5 天差很少,分批主要是心裡踏實,不會賺更多;② 拖到 10 天以上變差,因為指數通常已經先漲;③ 中途少一個燈、組合結束就停買,已買的續抱,賣出看下面;④ 6/6 出場中時,主力資金仍以 6/6 為準。<br>"
                "2006 年起前 7 名成立過 10 段(每段約 13~27 個交易日),9 段已滿 3 個月,樣本很少;用加權指數算、從第 1 天起抱 3 個月、扣成本 0.47%。歷史統計/回測,不是投資建議。</div></details>"
                "<style>.byn{border:1.5px solid #1e8e3e;border-radius:10px;margin:8px 0;background:#f3fbf5;font-size:13.5px}.byn>summary{list-style:none;cursor:pointer;padding:6px 12px;color:#14632b}.byn>summary::-webkit-details-marker{display:none}.byn>summary span{color:#1a5fb4;font-weight:700;margin-left:6px;white-space:nowrap}"
                ".byn>div{padding:2px 12px 8px;color:#444}.byn table{border-collapse:collapse;width:100%}.byn th,.byn td{padding:4px 8px;border-bottom:1px solid #dcebe0;text-align:right;white-space:nowrap;color:#222}.byn th:first-child,.byn td:first-child{text-align:left}</style>")
        _slh, _slc = tri_sell(m["台股收盤價"].dropna(), _d9, [any(all(_o9[p_][i_] for p_ in r_[0].split("+")) for r_ in _RK[:7]) for i_ in range(len(_d9))], EX66, cyc["state"] == "持有")
        _box = _box.replace("<!--BYN-->", _byn + _slh)
        _css = ("<style>.lchip.tri{background:#e60000!important;color:#fff!important;font-weight:800;border:2px solid #ffd400;cursor:pointer;animation:trib 1.6s ease-in-out infinite}"
                ".lchip.tri small,.lchip.trio2 small{font-weight:600;opacity:.95;color:#fff!important}@keyframes trib{50%{box-shadow:0 0 0 6px rgba(230,0,0,.22)}}"
                ".lchip.trio2{background:#f08c00!important;color:#fff!important;font-weight:800;border:2px solid #f08c00;cursor:pointer}.lchip.trio{cursor:pointer}"
                "#trim{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;display:none;align-items:center;justify-content:center;white-space:normal}"
                ".trb{position:relative;background:#fff;color:#222;width:min(1180px,96vw);max-height:92vh;overflow:auto;border:2px solid #e60000;border-radius:12px;padding:12px 16px;box-sizing:border-box;font-size:14px;line-height:1.6}"
                ".trx{position:absolute;top:8px;right:10px;border:1.5px solid #c00;color:#c00;background:#fff;border-radius:6px;padding:1px 9px;font-weight:700;cursor:pointer}"
                ".trt{display:block;font-size:16px;color:#c00;margin-right:40px}"
                ".trtb{border-collapse:collapse;width:100%;font-size:13.5px;margin-top:6px}.trtb th,.trtb td{border-bottom:1px solid #e6e6e6;padding:5px 7px;text-align:right!important;white-space:nowrap;color:#222!important}"
                ".trtb th{background:#f3f4f6;color:#333!important;vertical-align:bottom}.trtb td.cmn,.trtb td.cmt,.trtb td.cmd,.trtb th:nth-child(3),.trtb th:nth-child(11),.trtb th:nth-child(12){text-align:left!important}.trtb td.cmn{font-weight:700}"
                ".trtb td.cmt{white-space:normal;font-size:12px;color:#555!important;min-width:160px}"
                ".trtb tr.cmr td{background:#ffd9d9}.trtb tr.cmo td{background:#ffe6c7}.trtb tr.cmg td{background:#eef1f5}.trtb tr.cmz td{color:#777!important;font-style:italic}"
                ".trtb td.cmd{font-weight:800;color:#b00000!important}.trtb tr.cmo td.cmd{color:#a35200!important}"
                ".trtb tr.cmx{cursor:pointer}.trtb tr.cmx:hover td{filter:brightness(.96)}.cmar{display:inline-block;margin-left:6px;font-size:11.5px;font-weight:700;color:#1a5fb4!important;border:1px solid #9cc0ea;border-radius:999px;padding:0 6px;background:#fff}"
                ".trtb tr.cmop .cmar{background:#1a5fb4;color:#fff!important}.trtb tr.cmdet>td{background:#fff8f8!important;padding:8px 10px;white-space:normal;text-align:left!important}"
                ".cmbx{border:2px solid #e60000;border-radius:12px;padding:10px 14px;background:#fff}.trst{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}"
                ".trst div{flex:1;min-width:110px;background:#fff;border:1px solid #f0caca;border-radius:10px;padding:6px;text-align:center}"
                ".trst div b{display:block;font-size:19px;color:#c00!important}.trst div span{display:block;font-size:12px;color:#777!important}"
                ".cmet{border-collapse:collapse;width:100%;font-size:13.5px}.cmet th{background:#fde3e3!important;color:#900!important}.cmet th,.cmet td{border-bottom:1px solid #eadada;padding:4px 8px;text-align:right!important;white-space:nowrap}"
                ".cmet td:nth-child(-n+2),.cmet th:nth-child(-n+2){text-align:left!important}.cmet tr.cmnow td{background:#e60000!important;color:#fff!important;font-weight:700}"
                ".c1b{display:inline-flex;align-items:center;gap:6px;margin:8px 0 4px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:999px;padding:4px 14px;font-weight:800;font-size:14px;cursor:pointer}.c1b.on{background:#1a5fb4;color:#fff}"
                "#c1p{border:1px solid #e3e6ea;border-radius:10px;padding:8px 10px;margin:6px 0 10px;background:#fff;position:relative}.c1w{display:flex}"
                ".c1sc{overflow-x:auto;flex:1;cursor:grab}.c1sc::-webkit-scrollbar{height:12px}.c1sc::-webkit-scrollbar-thumb{background:#9aa5b1;border-radius:6px}.c1sc::-webkit-scrollbar-track{background:#eef0f3;border-radius:6px}"
                ".c1lg{font-size:12.5px;color:#555;margin:2px 0 6px}.c1lg i{display:inline-block;width:14px;height:14px;border-radius:50%;vertical-align:-2px;margin:0 3px 0 8px}"
                "#c1t{position:absolute;pointer-events:none;background:#222;color:#fff;font-size:12px;padding:3px 8px;border-radius:6px;display:none;white-space:nowrap;top:44px}"
                ".trtb table.cmet th,.trtb table.cmet td{text-align:right!important}.trtb table.cmet th:first-child,.trtb table.cmet td:first-child,.trtb table.cmet:not(.cmst) td:nth-child(2),.trtb table.cmet:not(.cmst) th:nth-child(2){text-align:left!important}"
                "@media(max-width:700px){.cmbx{position:sticky;left:0;width:calc(96vw - 62px);box-sizing:border-box;padding:8px;overflow-x:auto}.trst div{min-width:84px;padding:4px}.trst div b{font-size:16px}.trtb table.cmet th,.trtb table.cmet td{padding:4px 3px;font-size:11.5px;white-space:normal}.trtb table.cmst td:first-child{white-space:nowrap!important}}"
                ".cmk{display:inline-block;padding:0 8px;border-radius:6px;color:#222;font-size:12.5px}.trn{font-size:12.5px;color:#555;margin-top:8px}</style>")
        _op = "onclick=\"var t=document.getElementById('trim');if(t){t.style.display='flex'}return false\""
        if _best is not None and _best < 7:
            _k = _RK[_best][0]; _n = sum(1 for k_ in _hit if [r_[0] for r_ in _RK].index(k_) < 7)
            TRI_CHIP = (_css + f"<a data-z=1 href='#' {_op} class='lchip {'tri' if _best < 4 else 'trio2'}' title='落底組合燈:點我看全部組合排名與目前符合的組合'>"
                        f"🎯 落底組合 第 {_best + 1} 名 {_k.replace('+', '＋').replace('外資', '外資賣到極端')} 今天成立 <small>({_hit[_k]:%m/%d} 起第 {_lst[_k][2]} 天・{'6/6 出場中,最多小量' if cyc['state'] != '持有' else '分 3~5 天買完' if _lst[_k][2] <= 5 else '已過前 5 天,不要再拖'}・前 7 名成立 {_n} 組・點我看)</small></a>" + _box)
        else:
            _l7 = sorted(((_lst[r_[0]][1], -i_) for i_, r_ in enumerate(_RK[:7]) if r_[0] in _lst and _tdago(_lst[r_[0]][1]) < 20), reverse=True)
            _ls = f"<small>・前 7 名今天都沒成立(第 {-_l7[0][1] + 1} 名 {_lst[_RK[-_l7[0][1]][0]][0]:%m/%d}~{_l7[0][0]:%m/%d} 成立過,已結束)</small>" if _l7 else ""
            TRI_CHIP = (_css + f"<a href='#' {_op} class='lchip trio' title='落底組合燈:前 7 名組合成立時亮紅燈。點我看排名'>"
                        f"🎯 落底組合 <small>" + "今天 " + " ".join(("✔" if v_ else "✘") + k_.replace("外資", "外資賣到極端") for k_, v_ in _on.items()) + "</small>" + _ls + "</a>" + _box)
        if _slc:                                             # 落底那批到了賣出條件 → 橘燈提醒(優先於買進燈)
            TRI_CHIP = re.sub(r"<a( data-z=1)? href='#'", "<a data-z=s href='#'", TRI_CHIP, count=1).replace("🎯 落底組合", f"⚠ {_slc}・🎯 落底組合", 1)
    except Exception as e:
        print("落底組合燈失敗", e)
    VTS_CHIP = VTS.get("chip", "")
    LAMP_CSS = ("<style>.hdrw{display:flex;gap:14px;align-items:flex-start}.lampp{width:430px;flex:none;border:1.5px solid #e3e6ea;border-radius:12px;padding:6px 10px 8px;background:#fafbfc;box-sizing:border-box;margin:0 0 8px}"
                ".lph{font-size:13.5px;font-weight:700;color:#555;margin:0 0 4px;display:flex;justify-content:space-between;align-items:center}.lph small{font-weight:400;color:#999;font-size:11.5px}"
                ".lampp>a,.lampp>span,.lampp>div:not(.lph):not(#trim){display:block!important;width:100%!important;box-sizing:border-box;white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important;"
                "margin:4px 0!important;font-size:13.5px!important;padding:5px 10px!important;border-radius:9px!important;text-align:left!important}"
                ".lampp>a *,.lampp>span *,.lampp>div:not(.lph):not(#trim) *{white-space:nowrap!important}"
                "b.brdv{float:right;margin:0 0 0 8px;padding:0 9px;border-radius:999px;background:#fff;color:#0a8f3c!important;border:2px solid #0a8f3c;font-weight:900;font-size:13px;line-height:1.45;animation:brdvb 1.4s ease-in-out infinite}"
                "@keyframes brdvb{50%{background:#e3f7ea}}"
                ".hnav{display:flex;flex-direction:column;flex:1;min-width:0;margin:0 0 8px}.hnav h1{margin:0 0 6px!important}"
                ".trow{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px;align-items:center}.grp{display:flex;gap:10px;flex:1}"
                ".gbx{flex:1;min-width:0;border-radius:12px;padding:6px 10px 8px;display:flex;flex-direction:column;gap:5px}"
                ".gbx>a,.gbx>span{display:flex!important;flex-wrap:wrap;align-items:center;gap:3px 8px;margin:0!important;box-sizing:border-box;border-radius:16px!important;overflow-wrap:anywhere}.gbx>a>span{margin-left:0!important;max-width:100%;box-sizing:border-box;white-space:normal!important}"
                ".g1{border:1.5px solid #9fd3b2;background:#f5fbf7}.g2{border:1.5px solid #f2c27a;background:#fffaf2}"
                ".gh{font-size:13px;font-weight:800;margin:0 0 1px}.g1 .gh{color:#1f7a4d}.g2 .gh{color:#b45f00}"
                ".pyb.ecb .pyh{flex-wrap:wrap}@media(max-width:1000px){.hdrw{flex-direction:column}.hnav,.lampp{width:100%}.grp{flex-direction:column}}.lampp>a,.lampp>span,.lampp>div:not(.lph):not(#trim),.lampp>a *,.lampp>span *,.lampp>div:not(.lph):not(#trim) *{white-space:normal!important}.lampp>a,.lampp>span{line-height:1.6}.mgdd small>b{white-space:nowrap}.ecb .ect{letter-spacing:-.45px}.ecb .ect th,.ecb .ect td{padding-left:1px!important;padding-right:1px!important}#instcard>div{letter-spacing:-.3px}#instcard>div:not(:first-of-type){font-size:12.5px!important;column-gap:2px!important;white-space:nowrap}.lampp>a[href='#pecard']>small,.lampp>a[href='#flcard']>small{display:none!important}.mkg .rkb{width:auto;overflow-x:auto}.mkg>div:has(>.rkb){flex:0 0 auto;max-width:100%}.rkb>small{display:block;width:0;min-width:100%}.trend{margin-top:12px!important}.altr b,.altr span{white-space:nowrap}@media(max-width:620px){.hrow>*,.mkrow>*,.mid>*,.midl>*,.midr>*,.mkb>*,.mkg>*,.mkh>*,.mklp>*,.l20row>*,.rules>*,.rr>table,.exb>*,.altb>*{min-width:0}.hnav h1{white-space:normal!important;font-size:18px!important}.rkb>small,.prs{width:auto!important}.vtact,.vtact tbody,.vtact tr,.vtact td{display:block!important;width:auto!important}.vtact tr:first-child{display:none!important}.vtact td{border-bottom:0!important;padding:3px 8px!important}.vtact tr{border-bottom:1px solid #ddd;padding:4px 0}.hrow>*,.mkrow>*,.mkb,.mkb>div,.mkg>div,.rules,.pyb,.altb,.exb,.devb,.stp,.l20{max-width:100%!important;box-sizing:border-box}.mkb{width:100%}.pyh,.ecb .pyh{flex-wrap:wrap}.ecb .pyh small{white-space:normal!important}.hl svg,.memo svg{max-width:100%}.mkb .stp,.mkb .stp *,.mkb .l20,.mkb .l20 *{overflow-wrap:break-word}.mkb .stp span,.mkb .stp b,.mkb .stp small,.mkb .stp div,.mkb .l20>div,.mkb .l20>small,.mkb .l20>b{white-space:normal!important}.crash{display:block!important}.crash>*{width:auto!important;max-width:100%}.kwrap{padding-top:4px}#kcard .kzbtn{position:static!important;float:right}.ext input{min-width:0;max-width:100%}.tvb .tvk{font-size:10px}.rkb{overflow-x:visible!important}.mkb .stp span,.mkb .stp a{-webkit-box-decoration-break:clone;box-decoration-break:clone}}</style>"
                "<script>(function(){function fit(){var a=[].slice.call(document.querySelectorAll('.hl table,.memo table,.hrow table'));a.forEach(function(t){t.style.zoom='';var p=t.parentElement;if(p.dataset.fx){p.style.overflowX='';delete p.dataset.fx}});if(innerWidth>620)return;a.forEach(function(t){if(!t.offsetWidth||t.parentElement.closest('table'))return;for(var x=t.parentElement;x&&x!==document.body;x=x.parentElement)if(getComputedStyle(x).position=='fixed')return;var p=t.parentElement,c=getComputedStyle(p);if(t.closest('#vttb'))return;var w=p.clientWidth-parseFloat(c.paddingLeft)-parseFloat(c.paddingRight),n=t.offsetWidth;if(w>60&&n>w+1){var z=Math.floor(w/n*100-1)/100;if(z<.62){z=.62;p.style.overflowX='auto';p.dataset.fx=1}t.style.zoom=z}})}var k,go=function(){clearTimeout(k);k=setTimeout(function(){try{fit()}catch(e){}},60)};if(document.readyState!='loading')go();document.addEventListener('DOMContentLoaded',go);addEventListener('load',go);var lw=innerWidth;addEventListener('resize',function(){if(innerWidth!=lw){lw=innerWidth;go()}});document.addEventListener('toggle',go,true);document.addEventListener('click',go)})();</script>")                           # 燈號列:台美共振買點(VIX 恐慌退燒 + 台股廣度 < 20%),成立 = 紅底白字
    try:
        import feargreed
        FG_CHIP, FG_HTML = feargreed.page_html()         # 台股恐懼燈(11 個情緒指標加權)
    except Exception as e:
        print("恐懼燈失敗", e); FG_CHIP = FG_HTML = ""
    try:
        import exitwatch
        XW_HTML = exitwatch.mine_html()                      # 曝險計算裡的持股碰到出場條件 → 提醒
    except Exception as e:
        print("持股出場提醒失敗", e); XW_HTML = ""
    GB_CHIP = GB_HTML = ""
    try:
        import goodbad
        GB_CHIP, GB_HTML = goodbad.page_html()               # 利空不跌
    except Exception as e:
        print("利空不跌失敗", e)
    TP_CHIP = TP_HTML = ""
    try:                                                     # 台股高檔燈(過熱 → 6/6 出場 → 第一次背離;狀態和反1 燈同一份)
        _z = [(pd.Timestamp("20" + z_[:6]), pd.Timestamp("20" + z_[7:13])) for z_ in EQ_OUT.split(";")[:-1]]
        _bk = sorted(list(cyc.get("backs") or []) + ([cyc["back"]] if cyc.get("back") is not None else []))
        _pr = [(e_, next((b_ for a_, b_ in _z if abs((a_ - e_).days) <= 20), None) or next((x_ for x_ in _bk if x_ > e_), None)) for e_ in EX66]
        if IVQ: TP_CHIP, TP_HTML = feargreed.top_html(_pr, [d_ for d_, k_ in BRMK if k_ == "dv"], [d_ for d_, k_ in BRMK if k_ == "up"], IVQ, cyc["state"] == "持有", W66_DAYS)
    except Exception as e:
        print("高檔燈失敗", e)
    FI_CHIP = FI60.get("chip", "")                           # 標題上方:外資 60 日累計賣超(止跌確認時亮燈)
    LDAY = LNOTE = ""; L_WARN = warn_chip                   # 🕐 每盞燈寫「何時亮、第幾天」+ 近 20 天亮度軌跡(只是顯示)
    def _lday():
        import lampday as LD, goodbad as _gb
        LD.load(); ix = m.index; f = ix[-60:]; n_ = len(ix) - 1; r = {}
        def t_(fn):                                          # 某一盞的歷史算不出來 → 只記今天,不影響其他燈
            try: return fn()
            except Exception as e: print("亮度軌跡算不出來", e); return None
        H = {k: [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in v] for k, v in (json.load(open("data/tri3.json", encoding="utf-8")).get("hist") or {}).items()}
        on = lambda d, k: any(a <= d <= b for a, b in H.get(k, []))
        q = IVQ or {}; d0 = q.get("d") if "d" in q else None; e0 = (q["ev"][-1][0] if "out" in q else None) if d0 is not None else None
        run = lambda end, pre: pd.Series([1. if d0 is not None and d >= d0 and (end is None or d < end) else pre if q.get("ex") is not None and d >= q["ex"] and (d0 is None or d < d0) else 0. for d in f], f)
        ups = [d for d, k in BRMK if k == "up"]; dvs = [d for d, k in BRMK if k == "dv"]; w20 = lambda L, d: any(0 <= int(ix.searchsorted(d)) - int(ix.searchsorted(x)) <= 20 for x in L)
        out = lambda d: any(a <= d and (b is None or d < b) for a, b in _pr)
        r["warn"] = LD.put("過熱轉弱", warn_chip, ix, t_(lambda: sum(x.astype(float) for x in WARN_DET["c"]) / 6))
        r["tp"] = LD.put("高檔", TP_CHIP, ix, t_(lambda: run(e0, 2 / 3)))
        r["iv"] = LD.many(("反1", "put"), IV66, r"<summary\b.*?</summary>", ix, (t_(lambda: run(e0, .5)), t_(lambda: run(min((x for x in (e0, q.get("pu")) if x is not None), default=None), .5))))
        r["dv"] = LD.put("廣度背離", BR_DV, ix, t_(lambda: pd.Series([(1. if out(d) else .5) if w20(dvs, d) else 0. for d in f], f)), badge=False)
        r["tri"] = LD.put("落底組合", TRI_CHIP, ix, t_(lambda: pd.Series([max(sum(on(d, p) for p in k.split("+")) / len(k.split("+")) for k in cond3.RK7) for d in f], f)))
        r["fg"] = LD.put("恐懼止跌", FG_CHIP, ix, t_(lambda: feargreed.CF["lv"]), badge=False)
        r["lamp"] = LD.put("止跌燈", lamp_chip, ix, t_(lambda: LD.ser(f, H["止跌燈"]))); r["vts"] = LD.put("台美共振", VTS_CHIP, ix, t_(lambda: LD.ser(f, H["共振"])))
        r["up"] = LD.put("廣度回升", BR_CHIP, ix, t_(lambda: pd.Series([float(w20(ups, d)) for d in f], f)), badge=False)
        r["fi"] = LD.put("外資60日", FI_CHIP, ix, t_(lambda: LD.ser(ix[-255:], [(FI60["c1"], ix[-1])] if FI60.get("c1") is not None else [])))
        def gb():
            z = _gb.market(); return (z[5].clip(upper=2) + (z[7] <= -.15)) / 3
        r["gb"] = LD.put("利空不跌", GB_CHIP, ix, t_(gb)); r["vol"] = LD.put("量能底部", vol_chip, ix)
        r["vl"] = LD.put("量縮放量", VL_CHIP, ix, t_(lambda: VLQ["lv"]), badge=False)
        r["four"] = LD.put("四指數", four_chip, ix, t_(lambda: sum((s_ >= 0).astype(float).reindex(s_.index.union(ix)).ffill().reindex(ix) for s_ in usma.FOUR_S.values()) / 4))
        r["pe"] = LD.many(("本益比", "五線樂活"), PE_LAMP, r"<a\b.*?</a>", ix, (t_(lambda: (lambda p: (p < .2).astype(float).reindex(p.index.union(ix)).ffill().reindex(ix))(PEV["pp"].dropna())), t_(lambda: LD.five(m["台股收盤價"]))))
        LD.save(); return LD.CSS, LD.NOTE, r
    try:
        LDAY, LNOTE, _lr = _lday()
        L_WARN, TP_CHIP, IV66, BR_DV, TRI_CHIP, FG_CHIP, lamp_chip, VTS_CHIP, BR_CHIP, FI_CHIP, GB_CHIP, vol_chip, VL_CHIP, four_chip, PE_LAMP = (_lr[k] for k in "warn tp iv dv tri fg lamp vts up fi gb vol vl four pe".split())
    except Exception as e: print("亮燈日失敗", e)
    page = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><script>(function(){{try{{var w=window.innerWidth,t=(window.matchMedia&&matchMedia('(pointer:coarse)').matches)||navigator.maxTouchPoints>0;if(t&&w>=800&&w<1440){{document.documentElement.classList.add('dk');var m=document.querySelector('meta[name=viewport]');if(m)m.setAttribute('content','width=1472')}}}}catch(e){{}}}})()</script>
<title>480天 Z-SCORE 與日週月動態 KD</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=LXGW+WenKai+TC:wght@400;700&display=swap&text=%20%21%28%29%2C%E2%91%A0%E2%91%A1%E2%91%A2%E2%91%A3%E2%91%A4%E2%91%A5%E2%91%A6%E2%91%A7%E2%91%A8%E2%91%A9%E3%80%81%E3%80%82%E3%80%8C%E3%80%8D%E4%B8%80%E4%B8%8A%E4%B8%8B%E4%B8%8D%E4%BA%BA%E4%BB%8A%E4%BB%A5%E4%BB%BB%E4%BD%8D%E4%BD%95%E4%BD%A0%E4%BD%BF%E5%81%9C%E5%83%B9%E5%85%A5%E5%88%86%E5%89%87%E5%89%8D%E5%8B%87%E5%8D%B3%E5%8D%BB%E5%8E%BB%E5%8F%AA%E5%8F%AF%E5%90%91%E5%90%A6%E5%93%80%E5%96%AE%E5%9C%A8%E5%A0%B4%E5%A4%9C%E5%A4%A7%E5%A4%A9%E5%A5%BD%E5%AF%8C%E5%B0%8F%E5%B0%B1%E5%B7%AE%E5%B7%B1%E5%B7%B2%E5%B8%82%E5%B8%AD%E5%B8%B8%E5%BE%8B%E5%BE%8C%E6%85%8C%E6%85%A7%E6%88%96%E6%89%8B%E6%89%B9%E6%8A%8A%E6%8C%87%E6%8C%89%E6%8E%9B%E6%8F%A1%E6%90%8D%E6%94%B6%E6%95%B8%E6%96%B0%E6%96%BC%E6%97%A5%E6%98%AF%E6%99%82%E6%99%9A%E6%99%BA%E6%9B%B8%E6%9C%80%E6%9C%83%E6%9C%9F%E6%A9%9F%E6%AA%94%E6%AD%8C%E6%AD%A2%E6%AE%B5%E6%B2%92%E6%B8%9B%E6%B8%AC%E6%BC%B2%E6%BF%BA%E7%81%AB%E7%81%BD%E7%85%99%E7%85%A7%E7%87%A6%E7%88%9B%E7%94%A8%E7%9A%84%E7%9B%8A%E7%9B%A4%E7%9C%8B%E7%A2%BC%E7%A9%BA%E7%B4%80%E7%B4%85%E7%B4%99%E7%B6%93%E7%B6%B2%E8%81%9E%E8%82%A1%E8%83%BD%E8%87%AA%E8%99%9F%E8%A1%80%E8%A6%81%E8%A8%8A%E8%AE%80%E8%B2%A1%E8%B2%B4%E8%B2%B7%E8%B3%BA%E8%B7%8C%E8%BF%BD%E9%80%B2%E9%81%8D%E9%87%8E%E9%95%B7%E9%96%B1%E9%9A%94%E9%9B%A2%E9%A0%90%E9%AB%98%E9%B4%BB"><style>
:root{{--bg:#fff;--fg:#222;--mut:#666;--card:#f4f6f8;--line:#e3e3e3;--hi:#fde8e8;--pk:#fde0ec;--gr:#dcf3e4;--yl:#fff5cc}}
@media(prefers-color-scheme:dark){{:root{{--bg:#14161a;--fg:#e6e6e6;--mut:#999;--card:#22262d;--line:#333;--hi:#4a2326;--pk:#5a2a3f;--gr:#1f3b2a;--yl:#3d3618}}}}
body{{font-family:system-ui,"Noto Sans TC",sans-serif;max-width:1400px;margin:0 auto;padding:16px;background:var(--bg);color:var(--fg)}}
.cards{{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}}.card{{background:var(--card);border-radius:8px;padding:10px 12px}}
.card.m_buy{{background:#fdecea;box-shadow:inset 0 0 0 2px #e0857c}}.card.m_sell{{background:#e5f4ea;box-shadow:inset 0 0 0 2px #8fcba5}}.card.m_mid{{background:#e8f0fb;box-shadow:inset 0 0 0 2px #9db9e3}}
.card.w3{{background:#fdecea;box-shadow:inset 0 0 0 2px #e0857c}}.card.w2{{background:#fff4d6;box-shadow:inset 0 0 0 2px #e3bd52}}.card.w1{{background:#e5f4ea;box-shadow:inset 0 0 0 2px #8fcba5}}
@media(prefers-color-scheme:dark){{.card.m_buy{{background:#4a2326;box-shadow:inset 0 0 0 2px #b9534b}}.card.m_sell{{background:#1f3b2a;box-shadow:inset 0 0 0 2px #3f8a5c}}.card.m_mid{{background:#1f2f4a;box-shadow:inset 0 0 0 2px #4a6fa5}}.card.w3{{background:#4a2326;box-shadow:inset 0 0 0 2px #b9534b}}.card.w2{{background:#4a3d1c;box-shadow:inset 0 0 0 2px #a98a2e}}.card.w1{{background:#1f3b2a;box-shadow:inset 0 0 0 2px #3f8a5c}}}}
.card .usr{{display:grid;grid-template-columns:1fr auto;column-gap:6px;margin:4px 0 14px;font-weight:400}}.card .usr b{{font-size:17px}}.card .usr b span{{font-size:13px!important}}.card .usr em{{font-style:normal;font-weight:700;font-size:17px;text-align:right}}.card .usr small{{grid-column:1/3;font-size:13.5px;color:var(--mut);line-height:1.45}}
.card .ptip{{margin-top:8px;padding:6px 8px;border-radius:6px;background:#c1121f;color:#fff;font-size:13px;font-weight:800;line-height:1.4;border:2px solid #ffd60a}}.card .ptip.hot{{}}@keyframes ptipb{{50%{{background:#ff6b00}}}}@media(prefers-reduced-motion:reduce){{.card .ptip.hot{{animation:none}}}}
.card .zsec{{border-left:5px solid;padding:2px 0 3px 8px;margin:8px 0 6px;border-radius:2px}}.card .zlab{{display:block;font-style:normal;font-size:12px;font-weight:800}}.card .zbig{{display:block;font-style:normal;font-size:22px;font-weight:700;line-height:1.25}}
.cin{{display:flex;gap:6px;margin:4px 0 6px}}.cin label{{flex:1;min-width:0;font-size:11px;font-weight:400;color:var(--mut)}}.cin input{{width:100%;box-sizing:border-box;font-size:16px;font-weight:700;padding:4px 6px;border:1px solid var(--mut);border-radius:6px;background:transparent;color:inherit}}
.lvr2{{display:grid;grid-template-columns:3em 1fr 1fr;gap:4px;font-size:14px;font-weight:400;line-height:1.6;font-variant-numeric:tabular-nums}}.lvr2 em{{font-style:normal;font-weight:700;text-align:right}}.lvr2 u{{text-decoration:none;text-align:right;color:var(--mut)}}
.card span{{display:block;font-size:12px;color:var(--mut)}}.card>span.ct{{font-size:15px;font-weight:800;padding-bottom:4px;margin-bottom:6px;border-bottom:2px solid;line-height:1.3}}.card b{{font-size:20px}}.lvr{{display:grid;grid-template-columns:3.4em 1.6em 1fr;font-size:14px;font-weight:400;line-height:1.55;font-variant-numeric:tabular-nums}}.lvr span{{color:var(--mut)}}.lvr i{{font-style:normal;color:var(--mut)}}.lvr em{{font-style:normal;font-weight:700;text-align:right;padding-right:30%}}.card small{{display:block;font-size:12px;font-weight:400;color:var(--mut)}}
.hd{{display:flex;gap:16px;align-items:flex-start;flex-wrap:wrap}}.hl{{flex:1 1 520px;min-width:0}}.memo{{flex:0 1 330px;min-width:240px;margin-top:2px}}.memo .mh{{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;font-size:14px}}.memo textarea{{width:100%;box-sizing:border-box;height:122px;resize:vertical;font:inherit;font-size:14px;line-height:1.6;padding:8px 10px;border:2px solid #f2b705;border-radius:8px;background:var(--card);color:var(--fg)}}.memo button{{font:inherit;font-size:12px;padding:3px 10px;border:1px solid var(--mut);border-radius:6px;background:transparent;color:var(--fg);cursor:pointer}}.kchs{{display:flex;flex-wrap:wrap;gap:6px 12px;margin-top:6px;width:0;min-width:100%}}.mkg>.kchcol{{flex:1 1 300px}}.kchcol>.kchs{{display:block;width:auto;min-width:0;margin-top:0}}.kchcol>.kchs>*{{margin-bottom:6px}}.kspk{{flex:1 1 260px;max-width:300px;font-size:11.5px}}.kspk small{{color:var(--mut);font-size:10.5px}}.mkh{{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px}}.mkh span{{margin-left:0}}.stp .hold small{{display:block;color:var(--mut);font-size:10.5px}}.hok1{{display:inline-block;padding:0 6px;border-radius:999px;background:#fff0d9;color:#c25e00;border:1px solid #f0a040;font-size:11px;font-weight:700}}.hok2{{display:inline-block;padding:2px 10px;border-radius:6px;background:#c40000;color:#fff;font-size:13px;font-weight:800;letter-spacing:.5px;line-height:1.4;text-shadow:none;box-shadow:none;-webkit-font-smoothing:antialiased}}.stp.hokb{{background:#fde2e1!important;border-width:2px!important}}.mkb .stp span.hok2{{color:#fff!important;font-size:13px!important;font-weight:800!important}}.kdchip{{display:inline-flex;flex-wrap:wrap;gap:2px 8px;align-items:center;padding:6px 12px;border:1.5px solid #1a5fb4;border-radius:999px;font-size:13px;color:var(--fg);text-decoration:none;background:var(--bg)}}.kdchip i{{font-style:normal;color:#bbb}}.kdchip b{{font-weight:700}}.tchip{{padding:7px 12px;border-radius:999px;font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap;border:1px solid rgba(0,0,0,.08)}}.tchip b{{font-size:14px}}.tchip small{{font-size:11px;margin-left:3px;font-weight:700}}.mkb .stp span.hok1{{color:#c25e00!important;font-size:11.5px!important}}.mkb .stp span.hok3{{display:inline-block;padding:2px 8px;border-radius:6px;background:#7a0000;color:#ffd84d!important;font-size:12.5px!important;font-weight:800!important}}.stp{{padding:3px 8px;border-radius:6px;border:1px solid #e6c84f;background:var(--yl);font-size:12px;line-height:1.45}}.mkg{{display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start}}.mkg>div{{flex:0 1 auto;min-width:0}}.mkb{{flex:0 1 auto;box-sizing:border-box;border:2px solid #1a5fb4;border-radius:8px;padding:3px 9px;background:var(--card);font-size:12px}}.mkb table{{font-size:11.5px;margin-top:2px;border-collapse:collapse}}.mkb th,.mkb td{{padding:2px 3px;white-space:nowrap;border-bottom:1px solid var(--line)}}.mkb small.kn{{font-size:10px;color:var(--mut);font-weight:400;white-space:nowrap}}.mkb span{{font-size:11px;color:#d9534f;font-weight:700}}.mkb td.y{{color:#d9534f;font-weight:800;text-align:center}}.mkb td.n{{text-align:center}}.mkb td.n{{color:var(--mut)}}.pkb{{margin-top:4px;padding-top:3px;border-top:1px dashed var(--line);font-size:11.5px;width:0;min-width:100%;line-height:1.5}}.calc{{margin-top:8px;box-sizing:border-box;border:2px solid #16a085;border-radius:8px;padding:4px 9px;background:var(--card);font-size:12px}}.calc span{{color:var(--mut);font-size:11px;margin-left:4px}}.calc .cin{{display:flex;gap:4px 10px;flex-wrap:wrap;margin:5px 0;align-items:center}}.calc label{{width:auto!important;flex:0 0 auto;display:inline-flex;align-items:center;gap:4px;margin:0;font-size:12px;white-space:nowrap}}.calc input{{box-sizing:border-box;width:76px!important;min-width:0;flex:0 0 76px;padding:3px 5px;font-size:13px;border:1px solid var(--line);border-radius:5px}}.calc button{{padding:4px 12px;border-radius:5px;border:1px solid #16a085;background:#16a085;color:#fff;font-weight:700}}.cres div{{margin:3px 0;line-height:1.45}}.cres table{{border-collapse:collapse;margin:3px 0;font-size:11.5px}}.cres th,.cres td{{padding:1px 5px;border-bottom:1px solid var(--line);white-space:nowrap}}.cres .s3{{padding:2px 5px;border-radius:5px}}.t5b{{margin-top:8px;box-sizing:border-box;overflow-x:auto;border:2px solid #c0392b;border-radius:8px;padding:3px 8px;background:var(--card);font-size:12px}}.t5b table{{font-size:11px;margin-top:2px;border-collapse:collapse}}.t5b th,.t5b td{{padding:2px 3px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:right}}.t5b td:first-child,.t5b th:first-child{{text-align:left}}.t5b small{{color:var(--mut);margin-left:3px;font-size:10px}}.crash{{flex:0 1 auto;max-width:100%;overflow-x:auto;box-sizing:border-box;border:2px solid #8e44ad;border-radius:8px;padding:3px 8px;background:var(--card);font-size:12px}}.crash span{{color:var(--mut);font-size:10.5px;margin-left:4px}}.crash table{{font-size:12px;margin-top:2px}}.crash th,.crash td{{padding:1px 4px;border-bottom:1px solid var(--line)}}.crash th.zg{{text-align:center;font-size:10.5px;color:var(--mut);font-weight:600;border-bottom:1px solid var(--line)}}.crash .zl{{border-left:1px dashed var(--line);padding-left:6px}}.crash .zw{{background:rgba(103,58,183,.06)}}.hrow{{display:grid;grid-template-columns:auto auto;justify-content:start;grid-template-areas:'dev mid' 'mk mk';gap:10px;align-items:start;margin:-6px 0 -4px}}.hrow>.devcol{{grid-area:dev;display:flex;flex-direction:column;gap:10px;min-width:0}}.devcol>.rules{{flex:1 1 auto;max-width:350px;min-width:0;display:block}}.mid>.devb{{grid-area:rules}}.rules{{position:relative}}.rbw{{display:inline-block;margin-left:4px;padding:0 6px;border:1px solid #d9534f;border-radius:999px;color:#c0392b!important;font-size:11px;cursor:pointer;outline:none}}.lmp{{display:inline-block;width:13px;height:13px;border-radius:50%;margin-right:6px;vertical-align:-1px;border:1px solid rgba(0,0,0,.15)}}.lmp.off{{background:#d5d8dc}}.lmp.wait{{background:#f4d03f;box-shadow:0 0 4px #f4d03f}}.lmp.on{{background:#e60000;box-shadow:0 0 8px 2px rgba(230,0,0,.7)}}@keyframes lmpb{{50%{{box-shadow:0 0 2px rgba(230,0,0,.3)}}}}.l20{{margin-top:6px;padding:5px 7px;border:1px dashed #ccd;border-radius:8px;font-size:11.5px;line-height:1.45;max-width:330px}}.rkb{{margin-top:8px;padding:6px 8px;border:1px dashed #ccd;border-radius:8px;font-size:12px}}.kchcol~.rkb,.mkg .rkb{{}}.mkg .rkb{{width:0;min-width:100%;box-sizing:border-box}}.rkt2{{border-collapse:collapse;margin-top:3px;font-size:11px;width:100%}}.rkt2 th,.rkt2 td{{padding:1px 3px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:right}}.rkt2 td:nth-child(2),.rkt2 th:nth-child(2){{text-align:left}}.rkt2 tr.g td{{color:#c0392b;font-weight:700}}.rkbtn{{margin-top:5px;width:100%;padding:4px;border:1px solid #1a5fb4;border-radius:6px;background:var(--card);color:#1a5fb4;font-size:12px;cursor:pointer}}.rkw{{overflow-x:auto;width:0;min-width:100%;-webkit-overflow-scrolling:touch;margin-top:4px}}.rkt{{border-collapse:collapse;font-size:12px;min-width:100%}}.rkt th,.rkt td{{padding:2px 8px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:right}}.rkt td:last-child,.rkt th:last-child{{text-align:left;color:var(--mut)}}.rkt tr.rkc td{{background:#fde2e1;font-weight:700}}.rkt td:nth-child(2),.rkt th:nth-child(2){{text-align:left}}.rkt tr.g td{{color:#c0392b;font-weight:700}}.l20t{{border-collapse:collapse;margin-top:3px;font-size:10.5px;width:100%}}.l20t th,.l20t td{{padding:1px 3px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:right}}.l20t th:first-child,.l20t td:first-child{{text-align:left}}.l20t tr.g td{{color:#c0392b;font-weight:700}}.l20t th small{{display:block;font-weight:400;font-size:9.5px;color:var(--mut)}}.l20t{{font-size:10px}}.l20t th,.l20t td{{padding:1px 1px}}.l20.hot{{border:2px solid #e60000;background:#fffaf0}}.l20.warm{{border:2px solid #e6a23c;background:#fff4e5}}.r1e{{margin-top:4px;padding:4px 7px;border:2px solid #1a5fb4;border-radius:6px;background:var(--bg);font-size:12px;line-height:1.5}}.r1e small{{display:block;color:var(--mut);font-size:10.5px}}.r1e .r1ev,.r1e .r1t{{font-weight:700;font-size:12px!important}}.r1e .r1ev{{display:block}}.r1e .r1p{{font-weight:700;font-size:14px!important}}.l20n{{margin-top:4px;color:var(--mut);font-size:10.5px;line-height:1.45}}.lmpc{{display:inline-block;margin-top:3px;padding:1px 8px;border-radius:999px;background:#eef1f5;font-size:12px}}.lmpc.hot{{background:#e60000;color:#fff!important}}.rbt{{display:none;position:absolute;left:6px;right:6px;top:24px;z-index:20;padding:3px 5px;border:1px solid #d9534f;border-radius:6px;background:var(--card);box-shadow:0 3px 10px rgba(0,0,0,.18);color:var(--fg);cursor:default}}.rbw:hover .rbt,.rbw:focus .rbt,.rbw:focus-within .rbt{{display:block}}.rbt .rt td,.rbt .rt th{{font-size:11px;padding:1px 3px;line-height:1.15}}.rbt .rt{{table-layout:fixed}}.rbt .rt td:first-child,.rbt .rt th:first-child{{width:62px}}.rbt .rt td:last-child{{width:auto}}.rbt small{{color:#c0392b;font-size:10px}}.rbt td span{{color:var(--mut)}}.rules>.ins{{display:block;margin:6px 0 0;padding:5px 0 0;border:0;border-top:2px solid #2f6fb5;border-radius:0;background:transparent;font-size:11.5px;line-height:1.45}}.rules>.ins .it{{font-size:12.5px}}.rules>.ins .ic{{border-left:0;padding-left:0;margin-top:3px}}.rules>.ins .ib{{border-top:1px dashed #ccd;margin-top:3px;padding-top:2px}}.rules>.ins b.ok,.rules>.ins b.no{{font-size:12.5px}}@media(max-width:980px){{.devcol>.rules{{max-width:none}}}}.hrow>.rules{{grid-area:rules;max-width:300px}}.hrow>.t5b{{grid-area:top5;margin-top:0;justify-self:start;max-width:100%}}.hrow>.t5b table{{width:auto}}.hrow>.crash{{grid-area:crash;justify-self:start}}.rr{{margin-top:5px}}.rin{{display:inline-block;margin-left:6px;font-size:11.5px}}.rin input{{width:96px;padding:1px 4px;font-size:12px;border:1px solid var(--line);border-radius:4px;background:var(--bg);color:var(--fg)}}.rt{{border-collapse:collapse;font-size:11.5px;margin-top:2px;width:100%}}.rt th,.rt td{{padding:1px 4px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}.rt td:first-child,.rt th:first-child{{text-align:left}}.rt td.amt{{font-weight:700;color:#1a5fb4}}.rt td.det{{white-space:normal;font-size:11px;line-height:1.25}}.rt td:last-child{{width:20px;padding-left:2px;text-align:center}}.rqs{{font-size:12px;margin-top:3px}}.r1in{{margin:4px 0 2px;padding:4px 6px;border:1px dashed #e0a3a3;border-radius:6px;background:var(--bg)}}.r1in small{{display:block;color:var(--mut);font-size:10.5px}}.r1t th,.r1t td{{vertical-align:top;text-align:left;white-space:normal}}.r1t td:first-child{{white-space:nowrap}}.r1t td:nth-child(2){{color:var(--mut);font-size:11px;min-width:64px}}.r1t td:last-child{{text-align:center}}.r1t b.a1{{color:#c0392b}}.q3x{{margin-top:3px;font-size:11.5px;line-height:1.45;padding:3px 6px;border:1px dashed #1a5fb4;border-radius:6px;background:var(--bg)}}.q5{{margin-top:2px;font-size:11.5px;line-height:1.45;padding:3px 6px;border:1px dashed #c0392b;border-radius:6px;background:var(--bg)}}.rr.rq{{padding:4px 6px;border:1px dashed #e0a3a3;border-radius:6px;background:var(--bg)}}.motto{{margin:0 0 10px;display:flex;flex-wrap:wrap;align-items:center;gap:2px 18px;padding:6px 14px;border:1px solid #e6c84f;border-radius:8px;background:var(--yl);font-family:'DFKai-SB','BiauKai','標楷體','Kaiti TC','STKaiti','LXGW WenKai TC',serif;font-size:17px;line-height:1.55}}.motto{{flex-wrap:nowrap;gap:14px}}.motto .mt{{font-size:44px;line-height:1;font-weight:900;color:#c0392b;letter-spacing:4px;padding-right:14px;border-right:3px solid #e6c84f;flex:none;text-shadow:0 1px 0 #fff}}.mi{{display:flex;flex-wrap:wrap;gap:2px 18px}}@media(max-width:640px){{.motto .mt{{font-size:34px}}}}.motto span{{white-space:nowrap}}@media(max-width:640px){{.motto span{{white-space:normal}}}}.pyb{{margin-top:10px;border:2px solid #4d98b8;border-radius:8px;padding:6px 10px;background:var(--card);font-size:13px}}.pyh{{display:flex;align-items:center;gap:8px}}.pyh select{{font:inherit;font-size:12.5px;padding:1px 4px;border:1px solid var(--line);border-radius:4px;background:var(--bg);color:var(--fg);max-width:130px}}.pyh a{{margin-left:auto;font-size:12px;color:#1a5fb4;text-decoration:none}}.pyl{{display:block;margin:5px 0 2px;font-size:12.5px}}.pyl input{{width:130px;padding:2px 6px;font-size:14px;border:1px solid var(--line);border-radius:4px;background:var(--bg);color:var(--fg)}}.pyt{{width:100%;border-collapse:collapse;font-size:13px}}.pyt th,.pyt td{{padding:3px 4px;border-bottom:1px solid var(--line);text-align:right}}.pyt th:first-child,.pyt td:first-child{{text-align:left;font-weight:700}}.pyt td:last-child,.pyt th:last-child{{text-align:center}}.pyv{{font-weight:700;color:#1a5fb4}}.pyv.demo{{color:var(--mut);font-weight:500}}.pyv.done{{color:#1f8a5b}}.pyf{{display:flex;justify-content:space-between;align-items:center;margin-top:4px;font-size:12px;color:var(--mut)}}.pyf button{{font:inherit;font-size:12px;padding:2px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);cursor:pointer}}.ddc{{margin-top:10px;border:2px solid #1a5fb4;border-radius:8px;padding:6px 8px;background:var(--card);font-size:13px}}.ddc span{{display:block;font-size:11.5px;color:var(--mut)}}.exb{{border:2px solid #f2b705;border-radius:8px;padding:6px 8px;background:var(--card);font-size:12.5px}}.exh{{display:flex;justify-content:space-between;align-items:center;gap:6px}}.exh span{{font-size:11px;color:var(--mut)}}.exh>b{{margin-right:auto}}#exmini{{display:none;font-size:12.5px!important;color:var(--fg)!important}}#exmini b{{font-size:15px}}.exb.exc #exmini{{display:inline}}.exb.exc #exdate{{display:none}}#extog{{font:inherit;font-size:11.5px;padding:1px 7px;border:1px solid #c79100;border-radius:6px;background:transparent;color:#a07400;cursor:pointer;white-space:nowrap}}.exg{{display:flex;flex-wrap:wrap;gap:4px 10px;margin:5px 0 2px}}.exb input{{font:inherit;font-size:12.5px;padding:1px 4px;border:1px solid var(--line);border-radius:4px;background:var(--bg);color:var(--fg);box-sizing:border-box}}.exg label input{{margin-left:4px;width:110px}}.exloop{{font-size:12px;align-self:center;border:1px solid #1a5fb4;border-radius:5px;padding:1px 6px;color:#1a5fb4}}#syncbtn{{font:inherit;font-size:11.5px;padding:1px 7px;border:1px solid #1a5fb4;border-radius:6px;background:transparent;color:#1a5fb4;cursor:pointer}}#syncbox{{margin:6px 0;padding:6px;border:1px dashed #1a5fb4;border-radius:6px;font-size:12px}}#syncqr{{margin:6px auto;width:200px}}#syncqr img,#syncqr canvas{{display:block;margin:auto}}#synclink{{width:100%;box-sizing:border-box;font-size:11px;margin:4px 0}}#syncbox button{{font:inherit;font-size:12px;margin-right:6px;padding:2px 8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);cursor:pointer}}.sbt{{color:var(--mut);font-size:11.5px;line-height:1.45}}.exs{{font-size:12px;margin:2px 0 2px}}.exnote{{font-size:11.5px;color:#c0392b;margin:0 0 4px;line-height:1.45}}.ext{{width:100%;border-collapse:collapse;font-size:12px}}.ext th,.ext td{{padding:2px 2px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}.ext th:nth-child(-n+2),.ext td:nth-child(-n+2){{text-align:left}}.ext td.nm{{max-width:34px;overflow:hidden;text-overflow:ellipsis;font-size:11.5px}}.ext input.c{{width:58px}}.ext input.s{{width:76px;text-align:right}}.ext input.k{{width:46px;text-align:right}}.ext{{table-layout:auto}}.ext td:last-child{{width:12px}}.ext button.x{{border:none;background:none;color:var(--mut);cursor:pointer;padding:0 2px}}#exadd{{font:inherit;font-size:12px;margin:4px 0;padding:2px 8px;border:1px dashed var(--mut);border-radius:6px;background:transparent;color:var(--fg);cursor:pointer}}.exsum{{font-size:12px;line-height:1.6;border-top:1px solid var(--line);padding-top:4px}}.exbig{{font-size:15px;margin-top:2px}}.exbig b{{font-size:22px}}.exadj{{margin-top:4px;padding-top:4px;border-top:1px solid var(--line);font-size:12.5px;line-height:1.6}}.mid>.wkb{{grid-area:top5;margin-top:0;min-width:0;display:flex;flex-direction:column}}.wkb svg{{flex:1 1 auto}}.wkw{{position:relative;flex:1 1 auto}}.wkinfo{{display:none;position:absolute;top:2px;z-index:5;background:rgba(255,255,255,.85);color:#222;border:1px solid #ccc;border-radius:5px;padding:1px 6px;font-size:11px;line-height:1.35;pointer-events:none;white-space:nowrap}}.vwarn{{margin-top:6px;padding:6px 9px;border:2px solid #e60000;border-radius:8px;background:#fff4e5;color:#7a1f00;font-size:12.5px;line-height:1.5}}.vwarn>b:first-child{{font-size:16px;color:#e60000}}.vwarn.on{{background:#fde2e1}}.vwarn.mid{{border-color:#e6a800;background:#fff8d6;color:#6b4e00}}.vwarn.mid>b:first-child{{color:#b07d00}}.vwarn small{{display:block;margin-top:3px;color:#8a6d5a;font-size:11px;line-height:1.4}}@keyframes vwb{{50%{{box-shadow:0 0 0 4px rgba(230,0,0,.25)}}}}.lchip.brc{{text-decoration:none;cursor:pointer;color:#fff!important;font-weight:800;background:#e60000!important}}.lchip.brc.up,.lchip.brc.dv{{background:#e60000!important}}.lchip.brc.new{{animation:bbdgb 1.2s ease-in-out infinite}}.kflash{{animation:kfl 1.6s ease-out 1}}@keyframes kfl{{0%,40%{{box-shadow:0 0 0 4px #e60000}}100%{{box-shadow:0 0 0 0 rgba(230,0,0,0)}}}}.bbdg{{display:inline-block;margin-left:6px;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:800;color:#fff;vertical-align:1px;cursor:help;white-space:nowrap}}.ddc .bbdg,.bbdg{{display:inline-block!important;width:auto!important;color:#fff!important;font-size:12.5px!important;font-weight:800!important;background:#e60000!important;margin-left:6px}}.bbdg.old{{background:#8a94a0!important}}@media(max-width:720px){{.memo{{flex:1 1 100%}}}}.bbdg.new{{animation:bbdgb 1.2s ease-in-out infinite}}@keyframes bbdgb{{50%{{box-shadow:0 0 0 5px rgba(230,0,0,.35)}}}}.vwarn.bw-up{{border-color:#13a05a;background:#eafaf1;color:#0b5a32}}.vwarn.bw-up>b:first-child{{color:#13a05a}}.vwarn.bw-dv{{border-color:#e67e22;background:#fff4e5;color:#7a3e00}}.vwarn.bw-dv>b:first-child{{color:#d35400}}.wkt{{font-size:12.5px;margin:2px 0 1px}}.wkt span{{display:inline!important;margin-left:8px;color:var(--mut)}}@media(max-width:1330px){{.mid>.wkb{{display:block}}}}.hvbox{{display:none;position:absolute;z-index:6;background:rgba(255,255,255,.96);color:#222;border:1px solid #bbb;border-radius:6px;padding:3px 7px;font-size:11.5px;line-height:1.45;pointer-events:none;white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,.15)}}.hrow>.mid{{grid-area:mid;display:grid;grid-template-columns:auto auto;grid-template-areas:'rules top5' 'crash crash';grid-template-rows:1fr auto;gap:10px;justify-self:start;align-self:stretch;align-items:stretch;min-width:0;max-width:100%}}.mid>.rules{{grid-area:rules;max-width:none;min-width:0;display:flex;flex-direction:column;justify-content:space-between}}.mid>.t5b{{grid-area:top5;margin-top:0;min-width:0;max-width:none;display:flex;flex-direction:column}}.mid>.t5b table{{width:100%;flex:1 1 auto}}.mid>.crash{{grid-area:crash;min-width:0;justify-self:stretch}}.mkh>.crash{{align-self:flex-end;flex:0 1 auto;min-width:0;max-width:100%}}.mkrow>.mkb{{min-width:0}}.mkh>.mklp{{flex:1 1 100%}}.mid>.crash table{{width:100%}}.hrow>.mkrow{{grid-area:mk;display:flex;gap:10px;flex-wrap:wrap;align-items:stretch;min-width:0;contain:inline-size}}.memo>.altb{{margin-top:10px;min-width:0!important}}.midl>.altb{{margin-top:0;min-width:0!important}}.midl>.lcb0{{margin-top:0}}.memsx{{margin-top:10px}}.memsx>.pyb{{margin:0}}.lchip{{padding:7px 12px;border-radius:999px;background:#eef1f5;color:#555!important;font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap}}.lchip.on{{background:#fff4e5;color:#c0392b!important;border:1.5px solid #e6c84f}}.lchip.hot{{background:#e60000;color:#fff!important}}.qstrip{{margin-left:0;padding:6px 14px;border-radius:999px;background:var(--card);border:1.5px solid #1a5fb4;font-size:13.5px;white-space:nowrap}}@media(max-width:980px){{.qstrip{{margin-left:0;white-space:normal}}}}.mkrow>.mkb{{flex:1 1 100%!important;max-width:none!important}}.altb{{flex:1 1 280px;max-width:none;min-width:270px;display:flex;flex-direction:column;justify-content:space-between;box-sizing:border-box;border:2px solid #f39c12;border-radius:8px;padding:3px 9px;background:var(--card);font-size:12px}}.altb span{{color:var(--mut);font-size:10.5px;margin-left:4px}}.altb table{{font-size:10.5px;margin:2px 0 4px;border-collapse:collapse;width:100%}}.altb th,.altb td{{padding:2px 1px;border-bottom:1px solid var(--line);white-space:nowrap;text-align:right}}.altb th{{font-size:10.5px}}.altb td:first-child{{text-align:left}}.altc{{margin-top:2px}}.altr{{margin:3px 0;padding:3px 6px;border-left:3px solid #f39c12;background:var(--bg);font-size:11.5px;line-height:1.45}}.altr small{{display:block;color:var(--mut);font-size:10.5px;margin:0!important}}.altn{{display:block;color:var(--mut);font-size:10px;margin:0 0 2px!important}}@media(max-width:1330px){{.hrow{{justify-content:normal;grid-template-columns:auto minmax(0,1fr);grid-template-rows:auto 1fr auto auto;grid-template-areas:'dev rules' 'dev top5' 'crash crash' 'mk mk'}}.hrow>.mid{{display:contents}}.mid>.rules{{display:block}}.mid>.t5b{{justify-self:start;max-width:100%;display:block}}.mid>.t5b table{{width:auto}}.altb{{max-width:480px}}}}@media(max-width:980px){{.hrow{{grid-template-columns:minmax(0,1fr);grid-template-rows:none;grid-template-areas:'dev' 'rules' 'top5' 'crash' 'mk'}}.hrow>.mid{{display:contents}}.mid>.crash{{display:block}}.hrow>.rules{{max-width:none}}}}.hrow h1{{margin:0}}.devb{{flex:0 0 auto;box-sizing:border-box;border:2px solid #1a5fb4;border-radius:8px;padding:3px 9px;font-size:11.5px;line-height:1.4;background:var(--card)}}.devb b.t{{font-size:12.5px}}.devb .g{{display:grid;grid-template-columns:auto auto;column-gap:14px}}.devb .g div{{display:flex;justify-content:space-between;gap:8px}}.devb i{{font-style:normal;color:var(--mut)}}.devb .spk{{margin-top:3px}}.devb .hiz{{margin-top:3px;color:#d9534f}}.devb .hiz i{{color:var(--mut)}}.devb .prs{{margin-top:2px;font-size:11.5px;width:0;min-width:100%;line-height:1.4}}.devb .ded{{margin-top:3px;font-size:11.5px}}.devb .ded table{{border-collapse:collapse;width:100%}}.devb .ded th,.devb .ded td{{padding:1px 3px;text-align:right;white-space:nowrap;line-height:1.25}}.devb .ded td:first-child{{text-align:left;color:var(--mut)}}.devb .ded small{{color:var(--mut);font-size:10px}}.devb .maw{{font-weight:700}}.devb .mar{{margin-top:4px;padding-top:3px;border-top:1px dashed var(--line);font-size:12.5px}}.devb .x{{color:#d9534f;font-weight:700}}.rules{{flex:0 1 290px;min-width:250px;max-width:300px;box-sizing:border-box;border:2px solid #d9534f;border-radius:8px;padding:3px 9px;font-size:11.5px;line-height:1.4;background:var(--card)}}.rules b.t{{font-size:12.5px}}.rules span{{color:var(--mut)}}
table{{border-collapse:collapse;font-size:13px;width:100%}}th,td{{padding:4px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}
th:first-child,td:first-child{{text-align:left}}.wrap{{overflow-x:auto}}.wrap td:first-child,.wrap th:first-child{{position:sticky;left:0;background:var(--bg)}}td.hi{{background:var(--hi)}}td.pk{{background:var(--pk)}}td.gr{{background:var(--gr)}}.neg{{color:#d9534f;font-weight:700}}th.xh{{background:#ffe3a3;color:#222}}
p.n{{color:var(--mut);font-size:13px}}.gold{{color:#d9534f;font-weight:700}}.dead{{color:#2e9e5b;font-weight:700}}
.status{{background:var(--card);padding:8px 12px;border-radius:6px;font-size:14px}}tr.buy td:nth-child(2){{color:#d9534f;font-weight:700}}
tr.sell td:nth-child(2){{color:#2e9e5b;font-weight:700}}summary{{cursor:pointer;margin:8px 0;font-weight:600}}{CSS2}{CSS_TREND}{CSS_INS}.card.pyc{{padding:0;background:transparent}}.memo>.ovc{{margin-top:10px}}.memo>.ovc>b{{display:block}}.card.pyc>.pyb{{margin-top:0;height:100%;box-sizing:border-box}}.usb{{border-color:#1565c0}}.usb .usr{{display:grid;grid-template-columns:1fr auto;column-gap:6px;margin:4px 0 8px;font-weight:400}}.usb .usr small{{grid-column:1/3;display:block;color:var(--mut)}}.usb .usr small.uskd{{color:var(--fg);font-size:11.5px;margin-top:1px;background:var(--bg);border-radius:4px;padding:1px 4px}}.usb .usr small.uskd span{{white-space:nowrap}}.usb .usr svg{{grid-column:1/3}}.emb{{border-color:#e67e22}}.sxb{{border-color:#d9534f}}.sxb td,.sxb th{{font-size:11.5px;padding:2px 3px}}.sxb tr.now td{{background:var(--yl)}}.sxb tr.sxs td{{background:#f3f0fa;font-weight:700;border-bottom:0}}.sxb tr.sxs td small{{font-weight:400;color:var(--mut);margin-left:3px}}.sxb tr.sxs:first-of-type td,.sxb tr.now+tr.sxs td{{border-top:2px solid #b9a6dc}}.sxd summary{{display:inline-block;list-style:none;cursor:pointer;margin-top:2px;padding:3px 10px;border:1.5px solid #1a5fb4;border-radius:6px;color:#1a5fb4;font-size:12px;font-weight:700;user-select:none}}.sxd summary::-webkit-details-marker{{display:none}}.sxd .sxc,.sxd[open] .sxo{{display:none}}.sxb>.sxd{{display:inline-block;vertical-align:top;margin-right:6px}}.sxb>.sxd[open]{{display:block;margin-right:0}}.sxd td.r1h{{font-weight:700}}.sxd[open] .sxc{{display:inline}}.emsum{{margin:4px 0 8px;padding-bottom:6px;border-bottom:1.5px solid #f0a040}}.emr{{margin:4px 0 8px}}.emr+.emr{{border-top:1.5px solid #f0a040;padding-top:6px}}.emt{{display:flex;justify-content:space-between;align-items:baseline}}.emt em{{font-style:normal;font-weight:700;color:#e67e22}}.emr small{{display:block;color:var(--mut);font-size:11.5px}}.usb .usr+.usr{{border-top:1.5px solid #f0a040;padding-top:8px;margin-top:8px}}.usb .usr small.ussig{{background:rgba(255,214,0,.18);border-radius:4px;padding:1px 4px;margin-top:1px}}.usb .usr em{{font-style:normal;font-weight:700;text-align:right}}.usb .usr b,.usb .usr em{{font-size:14px}}.usb .usr small{{font-size:11.5px;line-height:1.35}}.mkt{{display:flex;gap:14px;align-items:flex-start;flex-wrap:wrap}}.mkt{{min-width:0;flex:1 1 auto}}.mkt>div:first-child{{flex:1 1 auto!important;min-width:0!important}}@media(max-width:899px){{.lchip{{white-space:normal}}}}.l20row{{display:flex;gap:14px;align-items:flex-start}}.l20row>.l20{{flex:0 0 auto}}.l20row>.crash{{flex:1 1 auto;min-width:0;overflow-x:auto;margin:6px 0 0!important}}.l20row>.crash table{{font-size:11px}}@media(max-width:899px){{.l20row{{flex-wrap:wrap}}.l20row>.crash{{flex-basis:100%}}}}.mkt>div:first-child{{flex:0 0 auto}}.mkt>.cfl{{flex:1 1 420px;min-width:0;max-width:760px}}@media(max-width:520px){{.cfl .l20t th,.cfl .l20t td{{padding:1px 1px;font-size:9.5px;letter-spacing:-.2px}}}}.midl{{grid-area:rules;display:flex;flex-direction:column;gap:10px;min-width:0}}.midl>.devb{{flex:0 0 auto}}.midl>.ddc{{margin-top:0}}.midr{{grid-area:top5;display:flex;flex-direction:column;gap:10px;min-width:0}}.midr>.wkb{{display:block;flex:0 0 auto}}.midr>.kwrap{{flex:0 0 auto;min-width:0}}.kwrap>.wkb{{display:none!important}}.kwrap>.wkb.on{{display:block!important}}.kwrap{{position:relative}}.kzbtn{{position:absolute;top:17px;right:10px;z-index:3;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer}}.kzbtn:hover{{background:#1a5fb4;color:#fff}}.kzm{{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}}.kzb{{position:relative;background:var(--bg);color:var(--fg);width:min(1180px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:8px 12px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35)}}.kzm .wkb{{display:none;margin:0;border:0;background:transparent;padding:0}}.kzm .wkb.on{{display:block}}.kzm .wks{{overflow-x:auto}}.kzm .wkw{{min-width:760px}}.kzm .kfD .wkw{{min-width:2200px}}.kzm .wks{{padding-bottom:4px;scrollbar-width:auto}}.kzm .wks::-webkit-scrollbar{{height:14px}}.kzm .wks::-webkit-scrollbar-thumb{{background:#9bb3d6;border-radius:7px}}.kzm .wks::-webkit-scrollbar-track{{background:#eef2f7}}.kzzb{{position:absolute;top:8px;right:64px;z-index:4;display:flex;align-items:center;gap:4px}}.kzzb button{{border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;width:30px;height:28px;font-size:17px;font-weight:700;cursor:pointer;line-height:1}}.kzzb button:hover{{background:#1a5fb4;color:#fff}}.kzr{{display:flex;gap:3px;margin-right:6px}}.kzm text.yfl{{paint-order:stroke;stroke:var(--bg,#fff);stroke-width:3px;font-weight:700}}@media(max-width:760px){{.kzzb{{position:static;flex-wrap:wrap;margin:0 40px 6px 0}}}}.kzzb .kzr button{{width:auto;padding:0 8px;font-size:12.5px;height:28px}}.kzzb .kzr button.on{{background:#1a5fb4;color:#fff}}.kzzv{{font-size:12px;color:var(--mut);min-width:38px;text-align:center}}.kzx{{position:absolute;top:8px;right:12px;z-index:4;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}}.kzn{{font-size:11.5px;color:var(--mut);margin-top:4px}}.usb .pyh{{justify-content:space-between}}.usxb{{border:1.5px solid #1565c0;color:#1565c0;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}}.usxb:hover{{background:#1565c0;color:#fff}}.usb:not(.open) .usdt{{display:none}}.ksel{{margin-left:6px;font-size:12.5px;padding:1px 4px;border:1px solid #1a5fb4;border-radius:6px;background:var(--card);color:var(--fg);font-weight:700;cursor:pointer}}.midr>.altb{{margin-top:0;flex:0 0 auto;min-width:0;max-width:none}}.midl>.altb{{margin-top:0;flex:0 0 auto;min-width:0;max-width:none}}.midl>.pyb{{margin-top:0;flex:0 0 auto;min-width:0;max-width:none}}.r6h summary{{margin:3px 0 0;font-size:11.5px;font-weight:700;color:#1a5fb4}}.r6h table{{margin-top:3px}}.r6h td,.r6h th{{text-align:left}}.r6h tr.now td{{background:var(--yl);font-weight:700}}.r6h small{{display:block;color:var(--mut);font-size:10.5px;line-height:1.4}}html.dk body{{min-width:1440px}}html.dk .hrow{{justify-content:start!important;grid-template-columns:auto auto!important;grid-template-rows:none!important;grid-template-areas:'dev mid' 'mk mk'!important}}html.dk .hrow>.mid{{display:grid!important}}html.dk .devcol>.rules{{max-width:350px!important}}html.dk .altb{{max-width:none}}</style></head><body>
{NTC_TOP}<div class=hd><div class=hl>
<div class=hdrw>{LAMP_CSS}<nav class=hnav>
<div class=gsr><h1 style="margin:0 4px 0 0;font-size:20px;white-space:nowrap">480天 Z-SCORE 與日週月動態 KD</h1>{GS_HTML}<!--ZWB-->{ESC_JS}</div>
<div class=trow><span style="padding:6px 11px;border-radius:999px;background:#222;color:#fff;font-size:13px;font-weight:600">📈 Z-SCORE 與動態 KD</span><a href="trump.html" title="川普說了什麼、可能影響哪些產業,過去講完之後台股怎麼走" style="padding:6px 11px;border-radius:999px;background:#fff1e0;color:#a14a00;border:1.5px solid #e67e22;font-size:13px;font-weight:700;text-decoration:none">📣 川普發言雷達 →</a><a href="https://yopoyuan-star.github.io/Pyramid-Layout-Spreadsheet/" style="padding:6px 11px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none">🔺 金字塔加碼試算 →</a><a href="https://yopoyuan-star.github.io/Housing-/" style="padding:6px 11px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none">🏠 台灣房市 →</a>{SP_CHIP}<a href="https://www.macromicro.me/charts/21519/vxn" target="_blank" rel="noopener" title="財經M平方:那斯達克波動率指數 VXN" style="padding:7px 12px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none">😱 VXN ↗</a>{NEWS_CHIP}</div>
<div class=grp><div class="gbx g1"><div class=gh>📊 籌碼・均線區</div><a href="https://yopoyuan-star.github.io/MA200-240/" style="padding:6px 11px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none">📊 MA220/240 均線訊號(台股/美股) →{GX["ma"]}</a><a href="#instcard" title="跳到本頁「三大法人買賣超+期貨」卡片" onclick="var e=document.getElementById('instcard');if(e){{event.preventDefault();e.scrollIntoView({{behavior:'smooth',block:'center'}});e.style.transition='box-shadow .3s';e.style.boxShadow='0 0 0 3px #00838f';setTimeout(function(){{e.style.boxShadow=''}},1600)}}" style="padding:7px 12px;border-radius:999px;background:#e0f2f1;color:#00838f;font-size:13px;font-weight:600;text-decoration:none">🏦 三大法人買賣超{GX["inst"]}</a><a href="https://www.macromicro.me/collections/46/tw-stock-relative/53117/taiwan-taiex-maintenance-margin" target="_blank" rel="noopener" title="同時開啟:財經M平方 融資維持率 + 玩股網 融資融券" onclick="window.open('https://www.wantgoo.com/stock/margin-trading/exclude-etf/taiex','_blank')" style="padding:7px 12px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none">📊 大盤融資 ↗{GX["mg"]}</a></div><div class="gbx g2"><div class=gh>🎯 個股・ETF・基金區</div>{FY_CHIP}{NK_CHIP}{SG_CHIP}{CB_CHIP}{CM_CHIP}{FD_CHIP}</div></div>{DRV_HTML}{fx_zone_html()}</nav>{LDAY}{lamp_blocks([L_WARN, TP_CHIP, BR_DV, IV66], [TRI_CHIP, FG_CHIP, lamp_chip, VTS_CHIP, BR_CHIP, FI_CHIP, GB_CHIP, vol_chip, VL_CHIP], [four_chip, PE_LAMP], LNOTE)}</div><div class=motto><b class=mt>紀律</b><div class=mi><span>① 高檔時減碼或空手,否則只是紙上富貴</span><span style='color:#c0392b;font-weight:700'>② 股災時不用慌,不要看損益,按照紀律分批買入</span><span>③ 好好把握!指數長期向上</span><span>④ 漲時賺價差,跌時賺單位數</span><span>⑤ 不要看任何新聞或財經網紅,沒人可以預測漲跌</span><span>⑥ 已經大跌一段後,前一晚夜盤大跌、今天日盤卻只小跌或收紅,可能是止跌訊號!</span><span style='color:#c0392b;font-weight:700'>⑦ 智慧掛好單,閱讀看書去</span><span style='color:#1a5fb4;font-weight:700'>⑧「買進最好的時機就是在市場濺血時,即使血是你自己的。」</span><span style='color:#1f8a5b;font-weight:700'>⑨ 大盤大漲(漲停)不要追,隔天常會下跌</span><span style='color:#e67e22;font-weight:700'>⑩ 煙火燦爛時高歌離席,哀鴻遍野時勇於進場</span></div></div>
<div class=qrow><div class=ql>{quote_strip}<a href='#mkb' class=kdchip title='動態週/月KD(收盤即時計算):狀態、連續天數、K 值比前一日'>📊 {"<i>|</i>".join(_kdc)}</a></div></div>{TV_HTML}{MC_HTML}<div class=hrow><div class=devcol><style>.wrnrow .tchip{{display:block;padding:6px 12px;border-radius:12px;font-size:13px;text-decoration:none}}</style><div class=wrnrow style='margin:0 0 6px'>{warn_chip}</div>{rules_html[:-6]}{ins_html(cyc)}{lhbak.html(LHB) + LHBT if LHB else ""}</div></div><div class=mid><div class=midl>{MKBR_HTML}{LIM_HTML}{US_HTML}{EC_HTML}{dev_html}</div><div class=midr>{wkc}{MGDD_HTML}{ddc}</div></div><div class=mkrow>{mk_html}</div></div>
{trend_html(trend, m.index[-1])}
<div class=cards>{cards_html}</div>
<h2>日 / 週 / 月 動態 KD</h2><div class=wrap><table><tr><th>週期</th><th>K</th><th>D</th><th>K 合理低檔 ~ 高檔</th><th>位階</th><th>K 與 D</th></tr>{kd_rows}</table></div>
<p class=n>動態:以最新一天為終點,週 K=5 個交易日、月 K=22 個交易日,KD 取 9 根;黃金交叉 = K&gt;D、死亡交叉 = K&lt;D;「連 N 日」= 目前的交叉狀態已連續 N 個交易日。</p>
<p class=n>資料日期:<b>{m.index[-1]:%Y-%m-%d}</b>|頁面更新:{stamp:%Y-%m-%d %H:%M}(台北)|資料來源:臺灣證券交易所 加權指數歷史資料|
<a href="zscore_output.csv">下載最近 {CSV_DAYS} 天完整欄位 CSV</a></p>
</div><div class=memo>{EXPO_HTML}{WARN_HTML}{EM_HTML}{FX3}<div class=memsx>{SX_HTML}</div>{alt}</div></div>
{ma_html}
{c1}{c5}{c6}{c4}{c2}{c3}
<h2>最近 {TABLE_DAYS} 個交易日(Z-SCORE &gt; {ZHOT} 粉紅底、&lt; 0 紅字;當天 Z-SCORE 大於某天期 Z-SCORE → 該格粉紅底;收盤高於 20/60/220/240 日線 → 該均線格粉紅、低於 → 淡綠)</h2>
<div class=ctl>顯示列數:<button data-n=60>60</button><button data-n=120>120</button><button data-n=200>200</button>
<span style="margin-left:14px">Z 交叉欄(5&gt;10 … 150&gt;180):</span><button id=xt>隱藏</button></div>
<div class="wrap big"><table id=bigtbl><tr>{head}</tr>{body}</table></div><script>{JS}</script><script>{JS2}</script>
<p class=n>本頁欄位對應 Excel「480天Z-SCORE -2.0」工作表。僅供研究參考,非投資建議。</p>
{NTC_BOT}
<div id=tipbox style="display:none;position:fixed;left:8px;right:8px;bottom:12px;z-index:9999;background:#222;color:#fff;font-size:14px;line-height:1.55;padding:10px 34px 10px 12px;border-radius:10px;box-shadow:0 4px 16px rgba(0,0,0,.35);white-space:pre-line"></div>
<script>
(function(){{
  // 手機沒有滑鼠:點一下有說明的地方,就在畫面下方顯示說明;再點別處或點說明框關閉
  var box=document.getElementById('tipbox');
  var touch=('ontouchstart' in window)||navigator.maxTouchPoints>0;
  if(!touch) return;
  document.querySelectorAll('[title]').forEach(function(el){{
    if(el.closest('a,button,textarea,input,select')) return;
    el.setAttribute('data-tip',el.getAttribute('title')); el.removeAttribute('title');
    el.style.cursor='pointer';
    if(/^(B|SPAN|SMALL)$/.test(el.tagName)){{ el.style.textDecoration='underline dotted'; el.style.textUnderlineOffset='3px'; }}
  }});
  document.addEventListener('click',function(e){{
    var el=e.target.closest('[data-tip]');
    var act=e.target.closest('button,a,input,select,textarea,summary,.dxl');      // 按說明範圍裡面的按鈕、圖表時不跳說明(會蓋住彈窗)
    if(el && !e.target.closest('#tipbox') && !(act && act!==el && el.contains(act))){{
      box.textContent=el.getAttribute('data-tip').replace(/;/g,'\\n');
      box.style.display='block'; e.stopPropagation(); return;
    }}
    box.style.display='none';
  }});
}})();
</script>{RULES_JS}{PYR_JS}{HV_JS}{SYNC_JS}<script>var QUOTES={quotes_js};</script>{EXPO_JS}{FD_HTML}{NK_HTML}{FY_HTML}{SP_HTML}{SG_HTML}{CB_HTML}{CM_HTML}{NEWS_HTML}{FG_HTML}{TP_HTML}{GB_HTML}{XW_HTML}{VL_HTML}</body></html>"""
    import yrbt; page = yrbt.put(page, m["台股收盤價"])            # 買賣規則卡「📊 逐年報酬」
    import datelab, fvlamp as _fl; page = datelab.put(page, _fl.day_date(), f"{m['台股收盤價'].dropna().index[-1]:%Y-%m-%d}")     # 個股表頭「今日」→ 實際日期
    import yearbar; page = yearbar.put(page, EQ_CURVE, m["台股收盤價"])     # 「規則 vs 一直持有」下面的逐年直條圖
    import watchl; page = watchl.put(page)                   # ⭐ 自選股專區
    import navmenu; page = navmenu.put(page)                 # 左邊快速選單
    page = lazy_plotly(page)                                 # Plotly 圖表捲到附近才載入/畫(手機開網頁較快)
    page = lazy_frags(page)                                  # 大彈窗內容搬到 docs/lz/,載入後背景補回
    try:                                                     # 🔄 有新版提醒:開著沒關的分頁(手機最常見)回到畫面時,比對 docs/lz/ver.txt
        _pv = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        with open("docs/lz/ver.txt", "w") as f: f.write(_pv)
        page = page.replace("</body></html>", VER_JS.replace("__PV__", _pv) + "</body></html>", 1)
    except Exception as e: print("新版提醒失敗", e)
    os.makedirs("docs", exist_ok=True)
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(page)
    m.tail(CSV_DAYS).to_csv(OUT_CSV, encoding="utf-8-sig", float_format="%.4f")
    import notify
    fxd = fx.summary(fx_rows)
    insd = inst.summary(inst_data)
    kdl = "\n".join(f"{n}KD  K {v['K']:.1f}|D {v['D']:.1f}|{v['state']}{(' ' + run_txt(n)) if run_txt(n) else ''}\n    合理低~高檔 {v['low']:.1f}~{v['high']:.1f}|{v['zone'] or '—'}"
                    for n, v in k.items())
    try: _xl = exitwatch.line_txt(m.index[-1])               # 今天碰到出場條件的個股(只列照 6/6 規則會買的)
    except Exception as e: print("LINE 出場加註失敗", e); _xl = []
    summary = (f"📊 加權指數日報 {m.index[-1]:%Y-%m-%d}\n"
               f"收盤 {now['台股收盤價']:,.2f}  {arrow} {abs(chg):,.2f}({chg_pct:+.2%})\n"
               f"多空狀態:{trend['state']}\n    {trend['reason']}\n"
               f"Z-SCORE(480天) {z:.2f}({zread})\n    Z低檔 {lo:.2f}|Z高檔 {hi:.2f}\n"
               + "    " + "|".join(f"{'Z≤0' if t == 0 else 'Z=0.5'} 約當 {v:,.0f}({v / _px - 1:+.1%})" for t, v in zlv) + "\n"
               f"220日線 {ma_lab}|MA220 {num(now['220日均線'])}{('|年線' + tr_txt + '(' + tr_note.replace('MA220 ', '') + ')') if tr_txt else ''}\n    {ma_note.replace('|', '|')}{nx_line}\n"
               f"生命線 60×3%:{now['生命線60*3%'] or '—'}\n"
               f"BUY 數 {len(buy9)}/9|全部 12 欄 {sum(now[c] == 'BUY' for c in XCOLS)} 個\n"
               f"近一年最高 {hi_px:,.2f}({hi_dt:%Y-%m-%d})|距高點 {dd:+.1%}\n"
               + (f"高點後最低 {lo_px:,.2f}({lo_dt:%Y-%m-%d})|最大跌幅 {lo_dd:+.1%}\n" if lo_dd < 0 else "") +
               f"季線 / 年線乖離 {pct(now['季線乖離'])} / {pct(now['年線乖離'])}\n"
               f"5年 / 10年線乖離 {pct(now['5年線乖離%'])} / {pct(now['10年線乖離%'])}\n"
               f"MAD ZSCORE {now['MAD ZSCORE']:.2f}(低 {now['MAD 低檔']:.2f}|高 {now['MAD 高檔']:.2f})\n"
               f"{fxd['text'] if fxd else '美元兌台幣 暫無資料'}\n"
               f"{insd['text'] if insd else '三大法人/外資期貨 暫無資料'}\n"
               f"過熱轉弱警示 {sum(wok)}/6:曾Z>1.5 {mk(wok[0])}|9欄曾全BUY {mk(wok[1])}|BUY≤3 {mk(wok[2])}|週月KD雙死叉 {mk(wok[3])}|5年乖離曾>15% {mk(wok[4])}|90>120~150>180曾全BUY {mk(wok[5])}\n"
               + (f"⏳ 6/6 連續第 {_w6n}/{W66_DAYS} 天,滿 {W66_DAYS} 天收盤才轉出\n" if _w6wait else "") +
               f"⚠ 6/6 成立須轉出：獲利金額 反1(00632R)1/5、中華電 1/5、現金 3/5!!(續漲 +5%、第一次廣度背離:各用現金再買反1 1/5;破年線:中華電和現金全部買反1;反1 跌 15% 賣 1/3,跌 25% 或 −15~−25% 站上 MA10 或 ③ 條件一成立 賣剩下;之後跌 15/20/25/30% 分批轉回股票){'' if cyl else '(目前已達 6/6,請開始執行)' if all(wok) else ''}\n"
               + "".join(f"    {t}\n" for t in _xl + cyl + insl)
               + (f"🛡 守低:本波最低 {_wlv:,.0f}({_wld:%m/%d})已撐 {_nh} 天、距低點 {_gap:+.1%}(收盤跌破就作廢)\n    {_wk_txt}\n" if _wdd <= -0.10 else "") +
               f"{kdl}\n\n詳細頁面:{PAGE_URL}")
    import flexmsg
    fd = dict(date=f"{m.index[-1]:%Y-%m-%d}", close=now["台股收盤價"], chg=chg, chg_pct=chg_pct,
              ma200_sig=ma_lab, ma200_note=ma_note + "\n" + nx_line.strip().replace("\n    ", "\n"), ma200=now["220日均線"], ma200_trend=(f"年線{tr_txt}({tr_note.replace('MA220 ', '')})" if tr_txt else ""), life=now["生命線60*3%"] or "—",
              buy9=len(buy9), z=z, zread=zread, zlo=lo, zhi=hi, mad=now["MAD ZSCORE"], madlo=now["MAD 低檔"], madhi=now["MAD 高檔"],
              q_y=f"{pct(now['季線乖離'])} / {pct(now['年線乖離'])}", y5_10=f"{pct(now['5年線乖離%'])} / {pct(now['10年線乖離%'])}",
              hi_px=hi_px, hi_dt=f"{hi_dt:%Y-%m-%d}", dd=dd, trend=trend["state"], trend_reason=trend["reason"],
              kd=[(f"{n}KD", v["K"], v["D"], v["state"], v["zone"], v["low"], v["high"], run_txt(n)) for n, v in k.items()],
              warn=list(zip(["本段 Z 曾大於 1.5", "本段 9 欄曾同時全 BUY", "BUY 數剩 3 個以下", "週、月 KD 雙死叉", "本段 5 年乖離曾大於 15%", "本段 90>120、120>150、150>180 曾同時全 BUY"], wok)),
              warn_n=sum(wok), cycle=_xl + cyl + insl + ([f"🛡 守低 {_wlv:,.0f}({_wld:%m/%d})撐 {_nh} 天・{_wk_txt}"] if _wdd <= -0.10 else []), url=PAGE_URL, fx=fxd, inst=insd)
    if line_due(m.index[-1]):                             # LINE 有每月免費則數:一天最多一則;15:05 那次還沒有三大法人 → 等 16:30 以後那次才發
        open(LINE_SENT, "w").write(f"{m.index[-1]:%Y-%m-%d}")
        import lampline; fd["lamp"], _lk = lampline.pending(m["台股收盤價"], IVQ)      # 反1 燈、put 燈的買賣提醒,放最上面
        if fd["lamp"]: summary = "\n".join(fd["lamp"]) + "\n\n" + summary
        if notify.run(m, summary, flexmsg.bubble(fd), flexmsg.alt_text(fd)): lampline.done(_lk)                          # 每天發日報;連續第 3 天突破/跌破時,日報最上面加警示
    elif os.environ.get("NOTIFY_TEST") == "1":
        print("測試通知已發送:", notify.send("【測試】LINE 通道正常,收到這則代表設定成功。") or "(未設定任何通道)")
    else:
        print("LINE:今天的已經發過,或還沒到 16:30(等三大法人),這次只重建網頁")
    print(f"完成:資料至 {m.index[-1]:%Y-%m-%d},Z={z:.2f},週KD {k['週']['state']},月KD {k['月']['state']}")


if __name__ == "__main__":
    import sys
    import faulthandler
    sys.stdout.reconfigure(line_buffering=True)          # 紀錄即時寫出,卡住時才看得到停在哪
    faulthandler.dump_traceback_later(900, exit=False)   # 超過 9 分鐘還沒跑完 → 印出卡在哪一行(平常約 4~5 分鐘)
    main()
