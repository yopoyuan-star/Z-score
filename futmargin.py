"""台指期保證金(大台 / 小台 / 微台):每次更新抓期交所「保證金一覽表」,放在行情列右側。
抓不到就沿用上次的數字並標出最後核對時間;金額有變會記下前一次,14 天內顯示「調高 / 調低」"""
import csv
import html as H
import io
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

F = "data/futmargin.json"; URL = "https://www.taifex.com.tw/cht/5/indexMarging"; CSV = "https://www.taifex.com.tw/cht/5/indexMargingDown"
P = [("tx", "大台", "臺股期貨", 200), ("mtx", "小台", "小型臺指", 50), ("tmf", "微台", "微型臺指期貨", 10)]
SEED = dict(d="2026/08/12", v=dict(tx=[701000, 538000, 519000], mtx=[175250, 134500, 129750], tmf=[35050, 26900, 25950]), p=dict(tx=636000, mtx=159000), ck="")
TPE = timezone(timedelta(hours=8))


def parse(rows, date):
    """rows = [[商品別, 結算, 維持, 原始]…] → 依序 [原始, 維持, 結算];數字不合理就當作沒抓到"""
    v = {}
    for r in rows:
        c = [re.sub(r"\s", "", x) for x in r]
        for k, _, n, _ in P:
            if k in v or not c or c[0].replace("台", "臺") not in (n, n + "期貨"): continue
            q = [int(x.replace(",", "")) for x in c[1:4] if re.fullmatch(r"[\d,]+", x)]
            if len(q) == 3 and 0 < q[0] <= q[1] <= q[2]: v[k] = q[::-1]
    if len(v) != 3 or not date: raise ValueError(f"表格格式不對:{v} {date}")
    if not all(abs(v["tx"][0] / v[k][0] / (200 / m) - 1) < .1 for k, _, _, m in P): raise ValueError(f"大小台比例不對:{v}")
    return date, v


ALL = {}                                                  # 同一頁的其他指數期貨:{商品名: [原始, 維持, 結算]}


def others(rows):
    for r in rows:
        c = [re.sub(r"\s", "", x) for x in r]; q = [int(x.replace(",", "")) for x in c[1:4] if re.fullmatch(r"[\d,]+", x)]
        if c and len(q) == 3 and 0 < q[0] <= q[1] <= q[2]: ALL.setdefault(c[0].replace("台", "臺"), q[::-1])


def fetch():
    import tfx; get = lambda u: tfx.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
    day = lambda s: (lambda m: f"{m[1]}/{int(m[2]):02d}/{int(m[3]):02d}" if m else "")(re.search(r"更新日期\D{0,12}(\d{4})[/-](\d{1,2})[/-](\d{1,2})", s))
    t = get(URL).decode("utf-8", "ignore")
    rows = [[H.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S)]
    dt = day(re.sub(r"<[^>]+>", " ", t)); others(rows)
    try: return parse(rows, dt)
    except Exception:
        b = get(CSV)
        try: s = b.decode("utf-8-sig")
        except UnicodeDecodeError: s = b.decode("cp950", "ignore")
        return parse(list(csv.reader(io.StringIO(s))), day(s) or dt)


def update():
    try: S = json.load(open(F, encoding="utf-8"))
    except Exception: S = json.loads(json.dumps(SEED))
    try:
        d, v = fetch()
        if v != S["v"]: S["p"] = {k: S["v"][k][0] for k in v}; print("保證金有調整", S["v"], "→", v)
        S.update(d=d, v=v, all=dict(ALL) or S.get("all", {}), ck=f"{datetime.now(TPE):%Y/%m/%d %H:%M}"); print("保證金", d, {k: x[0] for k, x in v.items()})
        os.makedirs("data", exist_ok=True); json.dump(S, open(F, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception as e:
        print("保證金抓取失敗,沿用上次", repr(e)[:200])
    return S


CSS = """<style>.qrow{display:flex;gap:10px;align-items:stretch;flex-wrap:wrap;margin:8px 0}.qrow .ql{display:flex;gap:6px;flex-wrap:wrap;align-items:center;min-width:0;flex:0 1 auto;max-width:100%}.mgc{position:relative;flex:1 1 270px;max-width:460px;min-width:0;border:1.5px solid #1a5fb4;border-radius:14px;background:var(--card);font-size:13px;line-height:1.5}
.mgc>summary{list-style:none;cursor:pointer;padding:7px 11px}.mgc>summary::-webkit-details-marker{display:none}.mgc .mh{display:flex;justify-content:space-between;gap:8px;white-space:nowrap}.mgc .mh small{color:#666}.mgc .mv{display:grid;grid-template-columns:repeat(3,auto);justify-content:space-between;gap:0 5px;margin-top:1px;white-space:nowrap}.mgc .mv b{font-size:13.5px;color:#1a5fb4;font-variant-numeric:tabular-nums}.mgc .mv small{display:block;color:#666;white-space:nowrap}
.mgp{position:absolute;right:-1.5px;top:calc(100% + 4px);z-index:60;width:min(520px,94vw);box-sizing:border-box;background:#fff;color:#222;border:1.5px solid #1a5fb4;border-radius:12px;padding:10px 13px;box-shadow:0 8px 24px rgba(0,0,0,.18)}.mgp table{border-collapse:collapse;width:100%;font-size:13px}.mgp th,.mgp td{padding:5px 4px;border-bottom:1px solid #e8ecf1;text-align:right;white-space:nowrap}.mgp th:first-child,.mgp td:first-child{text-align:left}.mgp th{color:#666;font-size:12px}.mgp p{margin:7px 0 0;font-size:12.5px;color:#555;line-height:1.65}
.mgq{background:#f5f8fd;border:1px solid #d5e2f3;border-radius:10px;padding:8px 11px;margin-top:9px;font-size:13px;line-height:1.6}.mgq .r{display:flex;flex-wrap:wrap;gap:5px 8px;align-items:center;margin:3px 0}.mgq input{font:inherit;font-weight:700;padding:3px 7px;border:1.5px solid #9db8dc;border-radius:7px;background:#fff;color:#222;box-sizing:border-box}.mgq button{font:inherit;font-weight:700;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:1px 10px;cursor:pointer}.mgq button.on{background:#1a5fb4;color:#fff}.mgq .big{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin:6px 0}.mgq .big div{background:#fff;border:1px solid #d5e2f3;border-radius:9px;text-align:center;padding:3px}.mgq .big b{font-size:20px;color:#1a5fb4}.mgq .ln{display:flex;justify-content:space-between;gap:10px;border-top:1px dashed #d5dce5;padding:2px 0}.mgq .ln b{text-align:right}.mgq .wn{border-radius:8px;padding:4px 9px;margin-top:5px;font-weight:700}@media(min-width:720px){.qrow .ql{flex-direction:column;align-items:flex-start;flex-wrap:nowrap}}@media(max-width:719px){.mgc{flex:1 1 100%;max-width:none}.mgp{position:static;width:auto;border:0;border-top:1px solid #d5e2f3;border-radius:0 0 12px 12px;box-shadow:none}.mgp th,.mgp td{padding:5px 2px;font-size:12px}}</style>"""


CALC = """<div class=mgq id=mgq><b>🧮 口數試算</b>
<div class=r><label>投入金額 <input id=mgm inputmode=numeric style='width:118px'></label> 元　<label>指數 <input id=mgx inputmode=numeric style='width:78px' value=@PX@></label></div>
<div class=r>槓桿 <span id=mgb style='display:inline-flex;gap:5px;flex-wrap:wrap'></span><label><input id=mgl inputmode=decimal style='width:54px'> 倍</label></div>
<div id=mgo></div></div>
<script>(function(){var V=@V@,$=function(i){return document.getElementById(i)},K='mgcalc',o={m:1000000,l:2};try{o=Object.assign(o,JSON.parse(localStorage.getItem(K)||'{}')||{})}catch(e){}
var n=function(x){return Math.round(x).toLocaleString('en')},num=function(e){return parseFloat(String(e.value).replace(/[^0-9.]/g,''))||0},w=function(x){return Math.abs(x)>=1e4?(x/1e4).toLocaleString('en',{maximumFractionDigits:1})+' 萬':n(x)+' 元'};
[1,1.5,2,3,5].forEach(function(k){var b=document.createElement('button');b.type='button';b.textContent=k+' 倍';b.onclick=function(){$('mgl').value=k;go()};b.dataset.k=k;$('mgb').appendChild(b)});
$('mgm').value=n(o.m);$('mgl').value=o.l;
function go(){var m=num($('mgm')),l=num($('mgl')),x=num($('mgx')),O=$('mgo');[].forEach.call($('mgb').children,function(b){b.className=+b.dataset.k==l?'on':''});try{localStorage.setItem(K,JSON.stringify({m:m,l:l}))}catch(e){}
if(!m||!l||!x){O.innerHTML='<div class=ln>請輸入投入金額、槓桿和指數</div>';return}
var ct=function(u){return [Math.floor(u/20),Math.floor(u%20/5),u%5]},mg=function(c,i){return c[0]*V.tx[i]+c[1]*V.mtx[i]+c[2]*V.tmf[i]},want=Math.floor(m*l/(x*10)+1e-9),u=want;while(u>0&&mg(ct(u),1)>m)u--;
if(!u){O.innerHTML='<div class=wn style="background:#fdeaea;color:#b3261e">'+(want?'錢不夠一口微台的原始保證金('+n(V.tmf[1])+' 元)':'照這個槓桿還不到一口微台;一口微台總值約 '+w(x*10)+',至少要投入 '+w(x*10/l))+'</div>';return}
var c=ct(u),val=u*10*x,lev=val/m,om=mg(c,1),mm=mg(c,2),pt=Math.max(0,(m-mm)/(u*10)),pc=pt/x*100,d=[10,20,30].map(function(k){return u*10*x*k/100});
O.innerHTML='<div class=big>'+['大台','小台','微台'].map(function(t,i){return '<div>'+t+' <b>'+c[i]+'</b> 口</div>'}).join('')+'</div>'
+(u<want?'<div class=wn style="background:#fff3cd;color:#7a5200">⚠️ 保證金不夠開到 '+l+' 倍,這是最多能開的口數</div>':'')
+'<div class=ln><span>合約總值(實際槓桿)</span><b>'+w(val)+'('+lev.toFixed(2)+' 倍)</b></div>'
+'<div class=ln><span>要付的原始保證金</span><b>'+n(om)+' 元</b></div><div class=ln><span>剩下當緩衝的錢</span><b>'+n(m-om)+' 元</b></div>'
+'<div class=ln><span>指數每動 100 點,賺賠</span><b>'+n(u*1000)+' 元</b></div>'
+'<div class=ln><span>看錯 10% / 20% / 30%,賠</span><b>'+d.map(function(z){return z>=m?'<span style="color:#b3261e">賠光</span>':w(z)}).join(' / ')+'</b></div>'
+'<div class=wn style="'+(pc<10?'background:#fdeaea;color:#b3261e':pc<30?'background:#fff3cd;color:#7a5200':'background:#e4f5e9;color:#1a6b34')+'">'+(pc<10?'🔴 ':pc<30?'🟡 ':'🟢 ')+(pc>=100?'錢比合約總值還多,幾乎不會被追繳':'看錯 '+n(pt)+' 點('+pc.toFixed(1)+'%)就會被追繳')+(pc<10?',一天跌停就撐不住':pc<30?',撐得過一天跌停,撐不過 30% 的大跌':pc<100?',撐得過 30% 的大跌':'')+'</div>'
+'<div style="font-size:12px;color:#666;margin-top:4px">只買單一種:'+[['大台',20],['小台',5],['微台',1]].map(function(t){var q=Math.floor(u/t[1]);return t[0]+' '+q+' 口'}).join('、或 ')+'。口數是照你選的槓桿換算,不是投資建議;沒算手續費、稅和換月價差。</div>'}
$('mgm').addEventListener('input',function(){var v=num(this);this.value=v?n(v):'';go()});$('mgl').addEventListener('input',go);$('mgx').addEventListener('input',go);go()})()</script>"""


def html(S, px):
    """px = 加權收盤(估一口合約值多少、離追繳幾點)。失敗回空字串"""
    try:
        v = S["v"]; n = lambda x: f"{x:,.0f}"; now = datetime.now(TPE); d = datetime.strptime(S["d"], "%Y/%m/%d").replace(tzinfo=TPE)
        up = (v["tx"][0] - S["p"]["tx"]) if S.get("p", {}).get("tx") else 0; new = (now - d).days <= 14 and up
        ck = S.get("ck") or ""; old = not ck or (now - datetime.strptime(ck, "%Y/%m/%d %H:%M").replace(tzinfo=TPE)).days >= 4
        tag = f"<b style='color:{'#c0392b' if up > 0 else '#1e7d45'}'>{'⬆ 調高' if up > 0 else '⬇ 調低'} {S['d'][5:]}</b>" if new else f"<small>{S['d'][5:]} 起 ▾</small>"
        cells = "".join(f"<span>{a} <b>{n(v[k][0])}</b><small>維持 {n(v[k][1])}</small></span>" for k, a, _, _ in P)
        pts = (v["tx"][0] - v["tx"][1]) / 200; day = lambda x: n(-(-x * .5 // 1000) * 1000)
        rows = "".join(f"<tr><td><b>{a}</b> {k.upper()}<td>{m} 元<td><b>{n(v[k][0])}</b><td>{n(v[k][1])}<td>{n(v[k][2])}<td>{day(v[k][0]) if k != 'tmf' else '—'}<td>{n(px * m / 1e4)} 萬" for k, a, _, m in P)
        prev = f"上次調整:{S['d']},大台 {n(S['p']['tx'])} → {n(v['tx'][0])}。" if up else ""
        warn = f"<p style='color:#c0392b'><b>⚠️ 最近沒抓到官網資料,下單前請自行確認。</b></p>" if old else ""
        return (CSS + f"<details class=mgc id=mgc><summary title='點一下看維持、結算、當沖保證金'><span class=mh><span>🧾 <b>台指期保證金</b> <small>原始・每口</small></span>{tag}</span><span class=mv>{cells}</span></summary>"
                f"<div class=mgp><div style='overflow-x:auto'><table><tr><th>商品<th>每點<th>原始<th>維持<th>結算<th>日盤當沖<th>一口總值</tr>{rows}</table></div>"
                + CALC.replace("@V@", json.dumps({k: [m, v[k][0], v[k][1]] for k, _, _, m in P})).replace("@PX@", f"{px:.0f}") +
                f"<p>・<b>原始</b> = 開倉要準備的錢;<b>維持</b> = 帳戶低於這個數字就會被追繳。<br>・只放剛好一口原始保證金時,<b>看錯方向 {n(pts)} 點(約 {pts / px:.1%})就會被追繳</b>,槓桿約 {px * 200 / v['tx'][0]:.0f} 倍。<br>・一口總值用加權指數 {n(px)} 估算。當沖是公告的五成、千元進位,只適用日盤和最近兩個月份。<br>・期貨商可能收得更高。{prev}</p>{warn}"
                + (lambda A: f"<details style='margin:4px 0'><summary style='cursor:pointer;color:#1a5fb4;font-weight:700'>其他指數期貨保證金({len(A)} 項)</summary><div style='overflow-x:auto'><table><tr><th>商品<th>原始<th>維持<th>結算</tr>" + "".join(f"<tr><td><b>{H.escape(k)}</b><td><b>{n(q[0])}</b><td>{n(q[1])}<td>{n(q[2])}</tr>" for k, q in A) + "</table></div></details>" if A else "")([(k, q) for k, q in S.get("all", {}).items() if q not in v.values()]) +
                f"<p>來源:<a href='{URL}' target=_blank rel=noopener>期交所保證金一覽表 ↗</a>{'・核對 ' + ck if ck else ''}</p></div></details>"
                "<script>(function(){var d=document.getElementById('mgc');window.addEventListener('keydown',function(e){if(e.key=='Escape'&&d.open)d.open=false})})()</script>")
    except Exception as e:
        print("保證金卡片失敗", e)
        return ""
