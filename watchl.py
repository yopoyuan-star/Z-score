"""⭐ 自選股專區:搜尋結果、個股K線、基金/ETF 明細、排行與估值表、存股比較都有「＋」可以加;名單存在使用者自己的瀏覽器(localStorage),不會上傳。
點名單 → 個股開裸K的 K 線卡(日/週/月),ETF/基金開完整資料視窗(估值帶、淨值、含息報酬、配息、風險、成分股,可上一檔/下一檔);關掉就回到名單。"""
CSS = """<style>#zwb{border:1.5px solid #e0a100;background:#fff8e1;color:#7a5200;border-radius:999px;padding:6px 14px;font:inherit;font-size:14px;font-weight:800;cursor:pointer;white-space:nowrap;min-height:36px}#zwb i{font-style:normal;background:#e0a100;color:#fff;border-radius:999px;padding:0 7px;margin-left:4px;font-size:12px}
.zwp{border:1.5px solid #e0a100;background:#fff;color:#8a5d00;border-radius:999px;min-width:30px;height:30px;padding:0 7px;font:800 16px/1 sans-serif;cursor:pointer;vertical-align:middle;flex:none}.zwp.on{background:#e0a100;color:#fff}.zwp.t{font-size:13px;padding:0 12px}
#gsr .gi{align-items:center}#gsr .gi>span{flex:1;min-width:0}#gsr .gi .zwp{margin:-4px 0}
#zwm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:985;display:none;align-items:flex-start;justify-content:center;padding:2vh 0;overflow:auto}#zwm.on{display:flex}
.zwbx{background:var(--bg);color:var(--fg);width:min(760px,96vw);box-sizing:border-box;border-radius:12px;padding:12px 14px;box-shadow:0 8px 30px rgba(0,0,0,.3);font-size:14px;max-height:96vh;overflow:auto}
.zwh{display:flex;align-items:center;gap:8px;margin-bottom:8px}.zwh b{font-size:18px}.zwh .x{margin-left:auto;border:1.5px solid #1a5fb4;background:var(--bg);color:#1a5fb4;border-radius:8px;min-width:44px;min-height:40px;font-size:16px;cursor:pointer}
#zwq{width:100%;box-sizing:border-box;border:1.5px solid #e0a100;border-radius:10px;padding:9px 12px;font-size:16px;background:var(--bg);color:var(--fg)}#zwr{border:1px solid #ecd9a5;border-radius:10px;margin-top:4px;max-height:38vh;overflow:auto;display:none}#zwr div{display:flex;align-items:center;gap:8px;padding:7px 12px;border-bottom:1px solid var(--line,#eee)}#zwr div span{flex:1;min-width:0}#zwr small{color:var(--mut)}
.zws{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 6px}.zws button{border:1px solid #bbb;background:var(--bg);color:var(--fg);border-radius:999px;padding:5px 12px;min-height:36px;font:inherit;font-size:13px;cursor:pointer}.zws button.on{background:#7a5200;color:#fff;border-color:#7a5200}
.zwi{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:2px 12px;align-items:center;border:1px solid #e6dcc0;border-radius:10px;padding:8px 10px;margin:6px 0;cursor:pointer}.zwi:hover,.zwi:focus-visible{background:#fffaf0;color:#222}.zwi .n b{font-size:15px}.zwi small{color:var(--mut);display:block;font-size:12px}.zwi .p{text-align:right;font-variant-numeric:tabular-nums}.zwi .p b{font-size:16px}
.zwi .d{border:none;background:#f2f2f2;color:#666;border-radius:8px;width:38px;height:38px;font-size:16px;cursor:pointer}.zwk{display:flex;flex-wrap:wrap;gap:2px 14px;grid-column:1/-1;font-size:12.5px;color:var(--mut)}.znd{font-style:normal;font-size:11px;font-weight:800;background:#e3f2e8;color:#14663a;border-radius:5px;padding:1px 5px;white-space:nowrap}.zwe{padding:22px 10px;text-align:center;color:var(--mut);line-height:1.8}.zwn{font-size:12px;color:var(--mut);margin-top:8px;line-height:1.6}</style>"""
BTN = "<button type=button id=zwb title='看我的自選股、ETF、基金'>⭐ 自選股<i id=zwc>0</i></button>"
JS = r"""<div id=zwm role=dialog aria-modal=true aria-label=自選股專區><div class=zwbx><div class=zwh><b>⭐ 自選股專區</b><button type=button class=x aria-label=關閉>✕</button></div>
<input id=zwq type=search placeholder="＋ 加入:打代號或名稱(含基金)" autocomplete=off aria-label=加入自選><div id=zwr></div>
<div class=zws id=zws><button type=button data-s=0>加入順序</button><button type=button data-s=1>漲跌</button><button type=button data-s=2>類型</button></div><div id=zwl></div>
<div class=zwn>點名單看走勢圖,關掉圖就回到這裡。名單只存在這台裝置的這個瀏覽器,換手機或清除瀏覽資料就會不見。</div></div></div>
<script>(function(){var W=[],SO=0,B={},T=0,$=function(i){return document.getElementById(i)};
function rd(){try{var a=JSON.parse(localStorage.getItem('zwl')||'[]');W=Array.isArray(a)?a.filter(function(x){return typeof x==='string'}):[]}catch(e){}}rd();
function E(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return '&#'+c.charCodeAt(0)+';'})}function n(x){return String(x||'').toLowerCase().replace(/臺/g,'台')}
// 全部標的:個股(裸K 名單)+ ETF、基金(績效排名資料)
function base(){if(!T){var x=$('nklk');if(x)try{JSON.parse(x.textContent).forEach(function(r){B[r[0]]={c:r[0],n:r[1],k:'個股',a:r[2]+'・'+r[3],p:r[4],d:r[17]}});T=1}catch(e){}}(window.FD_DATA||[]).forEach(function(r){if(!B[r.code])B[r.code]={c:r.code,n:r.name,k:r.kind,a:[r.act,r.typ,r.area].filter(Boolean).join('・'),p:r.nav,d:r.r&&r.r[0]!=null?r.r[0]*100:null,y:r.r,t:r.d,nd:r.dv&&r.dv.s==='n'?(r.dv.p?'不配息':'近2年沒配'):''}});return B}
function pc(v){return v==null||v!==v?'—':'<span style="color:'+(v>0?'#d9534f':v<0?'#2e9e5b':'inherit')+'">'+(v>0?'+':'')+v.toFixed(1)+'%</span>'}
function has(c){return W.indexOf(c)>=0}function btn(c,t){var o=has(c);return '<button type=button class="zwp'+(t?' t':'')+(o?' on':'')+'" data-c="'+E(c)+'"'+(t?' data-t=1':'')+' aria-pressed='+o+' title="'+(o?'從自選移除':'加入自選')+'" aria-label="'+(o?'從自選移除':'加入自選')+'">'+(t?(o?'★ 已加入自選':'＋ 加入自選'):o?'★':'＋')+'</button>'}
function sync(){document.querySelectorAll('.zwp').forEach(function(b){var d=document.createElement('i');d.innerHTML=btn(b.dataset.c,b.dataset.t);var x=d.firstChild;if(b.outerHTML!==x.outerHTML){b.className=x.className;b.textContent=x.textContent;b.title=x.title;b.setAttribute('aria-label',x.title);b.setAttribute('aria-pressed',has(b.dataset.c))}});$('zwc').textContent=W.length}
function tog(c){rd();var i=W.indexOf(c);if(i<0)W.push(c);else W.splice(i,1);try{localStorage.setItem('zwl',JSON.stringify(W))}catch(e){}sync();if($('zwm').classList.contains('on'))list()}
window.ZWB=btn;
// 比其他點擊先處理,按＋不會順便打開那一列
window.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.zwp');if(b){e.preventDefault();e.stopImmediatePropagation();tog(b.dataset.c)}},true);
function list(){var b=base(),L=W.map(function(c){return b[c]||{c:c,n:'',k:'',a:T&&window.FD_DATA?'目前沒有資料(可能下市或停止交易)':'資料載入中…',x:1}});
 if(SO===1)L.sort(function(a,b){return (b.d==null?-999:b.d)-(a.d==null?-999:a.d)});if(SO===2){var o={'個股':0,'ETF':1,'基金':2};L=L.map(function(x,i){return [x,i]}).sort(function(a,b){return (a[0].k in o?o[a[0].k]:3)-(b[0].k in o?o[b[0].k]:3)||a[1]-b[1]}).map(function(x){return x[0]})}
 document.querySelectorAll('#zws button').forEach(function(x){x.classList.toggle('on',+x.dataset.s===SO)});$('zws').style.display=L.length>1?'':'none';
 $('zwl').innerHTML=L.length?L.map(function(r){var y=r.y,f=function(i){return pc(y[i]==null?null:y[i]*100)};
  return '<div class=zwi tabindex=0 role=button data-c="'+E(r.c)+'"><span class=n><b>'+(r.k==='基金'?'':E(r.c)+' ')+E(r.n)+'</b>'+(r.nd?' <em class=znd>'+r.nd+'</em>':'')+'<small>'+E(r.k+(r.a?(r.k?'・':'')+r.a:''))+'</small></span><span class=p>'+(r.x?'—':'<b>'+Number(r.p).toLocaleString(undefined,{maximumFractionDigits:2})+'</b><small>'+(r.t?String(r.t).slice(5).replace('-','/')+' ':'漲跌 ')+pc(r.d)+'</small>')+'</span><button type=button class=d aria-label="移除 '+E(r.n||r.c)+'">✕</button>'+(y?'<span class=zwk><span>1 月 '+f(1)+'</span><span>3 月 '+f(2)+'</span><span>1 年 '+f(5)+'</span><span>3 年 '+f(7)+'</span></span>':'')+'</div>'}).join(''):'<div class=zwe>還沒有自選。<br>在上面打代號加入,或在搜尋結果、排行、走勢圖按「＋」。</div>'}
function find(){var w=n($('zwq').value).split(/\s+/).filter(Boolean),R=$('zwr');if(!w.length){R.style.display='none';return}var b=base(),q=w.join(' '),L=Object.keys(b).map(function(k){return b[k]}).filter(function(r){var t=n(r.c+' '+r.n+' '+r.k+(r.nd?' 不配息':''));return w.every(function(x){return t.indexOf(x)>=0})});
 var k=function(r){var c=n(r.c),m=n(r.n);return c===q?0:m===q?1:c.indexOf(q)===0?2:m.indexOf(q)===0?3:4};L.sort(function(a,b){return k(a)-k(b)||(a.c<b.c?-1:1)});
 R.innerHTML=L.length?L.slice(0,30).map(function(r){return '<div><span><b>'+(r.k==='基金'?'':E(r.c)+' ')+E(r.n)+'</b> <small>'+E(r.k)+'</small>'+(r.nd?' <em class=znd>'+r.nd+'</em>':'')+'</span>'+btn(r.c)+'</div>'}).join('')+(L.length>30?'<div><small>還有 '+(L.length-30)+' 檔,再多打幾個字</small></div>':''):'<div><small>'+(T?'找不到,試試代號或短一點的名稱':'資料載入中,請等一下再試')+'</small></div>';R.style.display='block'}
function open_(){rd();var M=$('zwm');M.classList.add('on');document.body.style.overflow='hidden';sync();list();if(window.NAVPOP)NAVPOP();
 // 名單資料是開網頁後才下載的,還沒到就每秒再看一次
 var k=0,t=setInterval(function(){if(++k>20||!M.classList.contains('on')||T&&window.FD_DATA){clearInterval(t)}else{base();if(T)list()}},1000)}
function close_(){$('zwm').classList.remove('on');document.body.style.overflow=''}
function show(c){var r=base()[c];if(!r)return;if(r.k!=='個股'){if(window.FD_OPEN)FD_OPEN(c,[].map.call(document.querySelectorAll('#zwl .zwi'),function(x){return x.dataset.c}).filter(function(x){var q=base()[x];return q&&q.k!=='個股'}))}else{var o=document.querySelector('.nkopen'),x=$('nkq');if(o)o.click();if(x){x.value=c;x.dispatchEvent(new Event('input'));var b=x.closest('.nkb'),q=$('nkqr');if(b&&q){b.scrollTop=0;setTimeout(function(){b.scrollTop+=q.getBoundingClientRect().top-b.getBoundingClientRect().top-8},60)}}}if(window.NAVPOP)NAVPOP()}
$('zwb').onclick=open_;document.querySelector('#zwm .x').onclick=close_;$('zwm').addEventListener('click',function(e){if(e.target.id==='zwm')close_()});$('zwq').oninput=find;
$('zws').onclick=function(e){var b=e.target.closest('button');if(b){SO=+b.dataset.s;list()}};
$('zwl').onclick=function(e){var i=e.target.closest('.zwi');if(!i)return;if(e.target.closest('.d'))tog(i.dataset.c);else show(i.dataset.c)};$('zwl').onkeydown=function(e){if(e.key==='Enter'&&e.target.matches('.zwi'))show(e.target.dataset.c)};
window.addEventListener('storage',function(e){if(e.key==='zwl'){rd();sync();if($('zwm').classList.contains('on'))list()}});
// 估值表是直接寫在網頁裡的:第一次打開估值頁時補上＋
function rows(){document.querySelectorAll('#fvt tr.fvm td.fvnm:not([data-zw])').forEach(function(t){var d=t.parentElement.querySelector('.dvx');if(!d)return;t.dataset.zw=1;t.insertAdjacentHTML('afterbegin',btn(d.dataset.c)+' ')});document.querySelectorAll('tr.r[data-c]').forEach(function(r){var t=r.cells[1];if(t&&!t.querySelector('.zwp'))t.insertAdjacentHTML('afterbegin',btn(r.dataset.c)+' ')})}
document.addEventListener('click',function(e){if(e.target.closest('.fdopen,#fvview,#gsr'))setTimeout(function(){rows();sync()},50)});sync()})();</script>"""


def put(page):
    b = "</body></html>"
    if page.count(b) != 1 or page.count("<!--ZWB-->") != 1: print("自選股失敗:找不到位置"); return page
    css, js = CSS, JS
    try:
        import zwpk; css, js = zwpk.put(CSS, JS)               # 📊 績效評比(打勾選哪幾檔 PK)
    except Exception as e: print("績效評比失敗", e)
    return page.replace("<!--ZWB-->", css + BTN).replace(b, js + b)
