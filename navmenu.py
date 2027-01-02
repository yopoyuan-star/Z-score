"""左邊快速選單(和 Housing 同一套):點標題跳到那一區,往下滑會標出現在看到哪裡。
電腦寬螢幕(1484px 以上)固定在左邊,可以收起;手機和窄螢幕是左邊的「☰ 選單」按鈕,點了才滑出來。
手機放大畫面時,按鈕、選單和彈窗都跟著眼前看到的範圍走(visualViewport),大小也換算成手指好按的大小"""
NAV = [("n", ".gsw", "🔍", "搜尋個股・ETF"), ("n", "#zwb", "⭐", "自選股專區"), ("r", ".lb1", "▲", "高檔訊號燈"), ("r", ".lb2", "▼", "低檔訊號燈"), ("r", ".lb3", "📊", "其他訊號燈"), ("r", ".rules", "📋", "買賣規則"), ("r", "#wrn", "🔥", "過熱轉弱警示"),
       ("b", "#tvv", "💰", "加權估值燈"), ("b", "#pecard", "📐", "大盤本益比"), ("b", "#flcard", "🎼", "五線譜・樂活"), ("b", "#kcard", "📊", "台股日週月線"), ("b", "#mkb", "🎯", "落底指標"), ("b", "#usb", "📈", "台美股均線"), ("b", ".sxb", "📉", "6/6 出場點"),
       ("p", ".g1", "📊", "籌碼・均線區"), ("p", ".g2", "💼", "個股・ETF"), ("p", "#drvz", "🧮", "期貨・選擇權"), ("p", ".lcb0", "🚦", "漲跌停家數"), ("p", ".ecb", "🏦", "ETF 籌碼"), ("p", ".emb", "💳", "ETF 融資"), ("p", "#fi60card", "🌏", "外資 60 日"), ("p", "#instcard", "🏛", "三大法人+期貨"),
       ("g", ".fxz", "💱", "匯率區"), ("g", "#mcxcard", "🇺🇸", "CPI・原油基期"), ("g", ".ctl", "📅", "近 200 日表")]
CSS = """<style>#nv{position:fixed;z-index:800;left:8px;top:12px;width:142px;max-height:calc(100vh - 24px);box-sizing:border-box;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;background:#fff;border:1.5px solid #c9b8ec;border-radius:14px;padding:7px;display:none;flex-direction:column;gap:4px;box-shadow:0 3px 14px rgba(60,40,110,.13)}
html.nvp #nv,html.nvo #nv{display:flex}html.nvp body{margin-left:max(158px,calc((100vw - 1432px)/2))}html.nvo:not(.nvp) #nv{width:172px;box-shadow:0 6px 30px rgba(0,0,0,.35)}
#nv button{font:700 12.5px/1.3 inherit;font-family:inherit;text-align:left;white-space:nowrap;padding:4.5px 8px;border-radius:999px;border:1.5px solid;cursor:pointer;background:#fff;flex:none}#nv .gp{margin-top:5px}html.nvo:not(.nvp) #nv button{font-size:14.5px;padding:7px 11px}
#nv .r{color:#b3201a;border-color:#efb1ad;background:#fff6f5}#nv .b{color:#15569c;border-color:#aecbea;background:#f4f9ff}#nv .p{color:#5a32a3;border-color:#cdbdeb;background:#faf7ff}#nv .g{color:#1d6b3f;border-color:#a9d8ba;background:#f3fbf6}#nv .n{color:#555;border-color:#ccc}#nv .n[data-t]{color:#fff;background:#1a5fb4;border-color:#1a5fb4}#nv .n[data-t='#zwb']{background:#e0a100;border-color:#e0a100}#nv .ft .n{text-align:center;flex:1;padding-left:2px;padding-right:2px}
#nv .r.on{background:#c62828;border-color:#c62828;color:#fff}#nv .b.on{background:#1a5fb4;border-color:#1a5fb4;color:#fff}#nv .p.on{background:#5a32a3;border-color:#5a32a3;color:#fff}#nv .g.on{background:#1f7a4d;border-color:#1f7a4d;color:#fff}#nv .ft{display:flex;gap:4px;margin-top:5px;flex:none}
#nvm{position:fixed;z-index:799;left:0;top:42%;border:1.5px solid #5a32a3;border-left:0;border-radius:0 12px 12px 0;background:#5a32a3;color:#fff;font:700 13.5px/1.25 inherit;font-family:inherit;padding:9px 6px;width:30px;box-sizing:border-box;cursor:pointer;opacity:.88;box-shadow:0 2px 10px rgba(0,0,0,.25)}html.nvp #nvm,html.nvo #nvm{display:none}
#nvk{position:fixed;inset:0;z-index:798;background:rgba(0,0,0,.3);display:none}html.nvo:not(.nvp) #nvk{display:block}html.nvo:not(.nvp) #pvbar{display:none!important}.nvf{outline:3px solid #ffb300!important;outline-offset:2px}@media print{#nv,#nvm{display:none!important}}</style>"""
JS = r"""<script>(function(){var H=document.documentElement,N=document.getElementById('nv'),dk=H.classList.contains('dk'),cl=0,cur=null,hold=0,q=0;try{cl=localStorage.getItem('nvc')=='1'}catch(e){}
function at(t){var e=document.querySelector(t);if(t=='.ctl')while(e&&e.tagName!='H2')e=e.previousElementSibling;return e}
var L=[].map.call(N.querySelectorAll('[data-t]'),function(b){return [b,at(b.dataset.t)]}).filter(function(x){if(!x[1])x[0].style.display='none';return x[1]});
function wide(){return !dk&&innerWidth>=1484}
function lay(){var p=wide()&&!cl,o=H.classList.contains('nvp');H.classList.toggle('nvp',p);if(p)H.classList.remove('nvo');if(p!=o)setTimeout(function(){dispatchEvent(new Event('resize'))},30)}
function op(v){H.classList.toggle('nvo',v);pos()}
// 手機:按鈕和選單貼著「眼前看到的範圍」的左邊,放大多少都一樣大
var vv=window.visualViewport,tc=vv&&((window.matchMedia&&matchMedia('(pointer:coarse)').matches)||navigator.maxTouchPoints>0),M=document.getElementById('nvm');
function pos(){if(!tc)return;var p=H.classList.contains('nvp'),m=Math.min(vv.width,vv.height*.8),a=m*.082/30,k=m*.5/172,x=vv.offsetLeft,y=vv.offsetTop;M.style.cssText='left:0;top:0;transform-origin:0 0;transform:translate('+x+'px,'+(y+vv.height*.36)+'px) scale('+a+')';
N.style.cssText=p?'':'left:0;top:0;transform-origin:0 0;max-height:'+vv.height*.94/k+'px;transform:translate('+(x+6*k)+'px,'+(y+vv.height*.03)+'px) scale('+k+')'}
var pq=0;if(tc)['scroll','resize'].forEach(function(t){vv.addEventListener(t,function(){if(!pq)pq=requestAnimationFrame(function(){pq=0;pos()})})});
function save(v){cl=v;try{localStorage.setItem('nvc',v?'1':'0')}catch(e){}lay()}
function mark(x){if(cur==x)return;cur=x;L.forEach(function(z){z[0].classList.toggle('on',z==x)});if(x&&N.scrollHeight>N.clientHeight){var t=x[0].offsetTop;if(t<N.scrollTop+20||t>N.scrollTop+N.clientHeight-50)N.scrollTop=t-N.clientHeight/2}}
var tk=0;function zm(){var v=window.visualViewport;return v&&v.width<innerWidth*.97}
// 手機放大畫面時 scrollTo 只動網頁、不動眼前看到的範圍 → 改用 scrollIntoView,兩個一起動
function iv(e){var o=e.style.scrollMargin;e.style.scrollMargin='8px';e.scrollIntoView({block:'start',inline:'start',behavior:'instant'});e.style.scrollMargin=o}
function go(e){var k=++tk,end=Date.now()+3500;hold=end;
function f(){if(k!=tk)return;var r=e.getBoundingClientRect();if(zm()){if(Math.abs(r.top-visualViewport.offsetTop-8)>8)iv(e)}else{var m=H.classList.contains('nvp')?158:0,lx=r.left<m||r.right>innerWidth+2?Math.max(0,r.left+scrollX-m-12):scrollX;if(Math.abs(to(e)-scrollY)>3||Math.abs(lx-scrollX)>3)scrollTo({top:to(e),left:lx,behavior:'instant'})}
if(Date.now()<end)setTimeout(f,120)}f()}
function top0(){var k=++tk,n=0;hold=0;mark(null);(function f(){if(k!=tk)return;if(zm())iv(document.getElementById('nv0'));else scrollTo({top:0,left:0,behavior:'instant'});if(++n<4)setTimeout(f,150)})()}
function to(e){return Math.max(0,e.getBoundingClientRect().top+scrollY-10)}
L.forEach(function(x){x[0].onclick=function(){op(false);var e=x[1];if(e.id=='zwb'){e.click();return}if(e.matches('.gsw')){go(e);var g=document.getElementById('gsq');g.focus({preventScroll:true});g.select();return}for(var p=e.parentElement;p;p=p.parentElement)if(p.tagName=='DETAILS')p.open=true;if(e.tagName=='DETAILS'&&/card$/.test(e.id))e.open=true;mark(x);go(e);e.classList.add('nvf');setTimeout(function(){e.classList.remove('nvf')},2000)}});
document.getElementById('nvm').onclick=function(){if(wide())save(false);else op(true)};document.getElementById('nvk').onclick=function(){op(false)};document.getElementById('nvt').onclick=function(){op(false);top0()};document.getElementById('nvx').onclick=function(){if(H.classList.contains('nvp'))save(true);else op(false)};
addEventListener('keydown',function(e){if(e.key=='Escape')op(false)});['wheel','touchmove','keydown'].forEach(function(t){addEventListener(t,function(){if(N.contains(arguments[0].target))return;hold=0;tk++},{passive:true})});
function sc(){q=0;if(Date.now()<hold)return;var y=60,c=null,b=-1e9;if(scrollY>40)L.forEach(function(x){var r=x[1].getBoundingClientRect();if(x[1].matches('.gsw,#zwb'))return;if(r.height&&r.top<=y&&r.top>b){b=r.top;c=x}});mark(c)}
addEventListener('scroll',function(){if(!q)q=requestAnimationFrame(sc)},{passive:true});addEventListener('resize',function(){lay();sc()});lay();pos();sc();window.NAVGO=go;
// 放大畫面時開彈窗:彈窗固定在整頁上方,眼前可能看不到 → 移過去
function pop(){for(var e=document.elementFromPoint(innerWidth/2,innerHeight/2);e&&e!==document.body;e=e.parentElement)if(getComputedStyle(e).position=='fixed'&&!/^nv/.test(e.id))return e}
// 固定的彈窗 scrollIntoView 移不動眼前範圍 → 在同一個位置放一個看不見的點,移到那個點
function pv(e){var r=e.getBoundingClientRect(),d=document.getElementById('nv0');if(Math.abs(r.left-vv.offsetLeft)<12&&Math.abs(r.top-vv.offsetTop)<12)return;d.style.left=Math.max(0,r.left+scrollX)+'px';d.style.top=Math.max(0,r.top+scrollY)+'px';d.scrollIntoView({block:'start',inline:'start',behavior:'instant'});d.style.left=d.style.top='0'}
window.NAVPOP=function(old){if(!zm())return;var k=++tk;hold=0;[250,600,1000,1500,2200].forEach(function(ms){setTimeout(function(){if(k!=tk)return;var e=pop();if(e&&e!==old)pv([].filter.call(e.children,function(c){return c.offsetHeight&&c.querySelector('button')})[0]||e)},ms)})};
document.addEventListener('click',function(e){if(zm()&&!e.target.closest('#nv,#nvm,#nvk,.gsw'))NAVPOP(pop())},true)})();</script>"""


def put(page):
    """放到網頁最後"""
    btn = "".join(f"<button type=button class='{g}{' gp' if k and NAV[k - 1][0] != g else ''}' data-t='{t}'>{i} {n}</button>" for k, (g, t, i, n) in enumerate(NAV))
    b = "</body></html>"
    if page.count(b) != 1: print("左邊選單失敗:找不到網頁結尾"); return page
    return page.replace(b, CSS + "<i id=nv0 style='position:absolute;left:0;top:0;width:1px;height:1px'></i><div id=nvk></div><button type=button id=nvm aria-label=打開選單>☰選單</button><nav id=nv aria-label=快速選單>" + btn
                        + "<div class=ft><button type=button id=nvt class=n>⬆ 頂端</button><button type=button id=nvx class=n>« 收起</button></div></nav>" + JS + b)
