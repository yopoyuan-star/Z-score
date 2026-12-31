"""🚨 出場警示:飆股候選、平台突破、裸K A。照各自出場規則,把過去一年的訊號逐日算一遍,碰到出場條件就列出來。
都用收盤價判斷(還原價算、顯示實際股價),收盤後才知道 → 隔天開盤賣。90 天、60 天都是交易日(回測重跑確認:90 交易日 +9.8%,90 日曆天 +7.9%)。"""
import html as _h, json
import fvlamp
import numpy as np
import pandas as pd

R = []                                                                    # 今天要顯示的全部項目(run() 算一次,大家共用)
DAY = None
OUT = None                                                                # 每天是不是 6/6 出場中
KN = {"fly": "🚀 飆股", "plat": "📦 平台", "nk": "🎯 裸K", "cyc": "♻ 景氣循環"}
KEEP = 20                                                                 # 出場後保留幾個交易日
NEAR = .03                                                                # 離停損 3% 以內 = 快到了
BUY = {
    "fly": "大盤 <b>6/6 持有中</b> + 名單出現 🆕(今天新訊號)→ <b>隔天開盤買</b>。🏆 最佳組合(估值燈非常高)優先",
    "plat": "大盤 <b>6/6 持有中</b> + 突破後<b>站穩第 3 天</b>(狀態寫「✔ 今天可進場」)→ <b>隔天開盤買</b>。⭐、🏆 優先",
    "nk": "大盤 <b>6/6 持有中</b> + 名單出現<b>今天新訊號</b>(創 120 週新高、創 60 日新高、量縮,三個同時成立)→ <b>隔天開盤買</b>,最多 10 檔、每檔 1/10 資金",
}


EG = {                                                                    # (顏色, 情況, 怎麼做, 100 元例子)
    "fly": [("#c62828", "跌了 10%", "全部賣,停損", "收盤低於 90 元"), ("#1565c0", "曾經漲到 +15%", "停損價往上搬到 +8%,之後跌破就賣,大多能賺著走", "漲到 115 元後,收盤低於 108 元(遇到急跌,實際可能只賺 3~6%)"), ("#d95f00", "抱滿 90 個交易日(約 4 個半月)", "開始看 60 日線,收盤跌破就賣", "收盤低於表格裡的「60 日線」"), ("#1e8449", "以上都沒發生", "繼續抱,漲很多也不用先賣", "")],
    "plat": [("#c62828", "收盤跌破「平台低點」", "全部賣,停損", "平台低點 92 元,收盤低於 92 元"), ("#d95f00", "抱滿 60 個交易日(約 3 個月)", "不管賺賠都賣", ""), ("#1e8449", "以上都沒發生", "繼續抱(跌回突破價,但沒破平台低點,也繼續抱)", "")],
    "nk": [("#c62828", "連續 3 天收盤都在季線(60 日線)下面", "全部賣(剛買進的前 5 天不算)", ""), ("#d95f00", "抱滿 60 個交易日(約 3 個月)", "還很強 → 先賣一半;不強 → 全部賣", "很強 = 5 日線 > 10 日線 > 20 日線 > 60 日線,而且收盤在 20 日線上"), ("#d95f00", "賣了一半之後", "收盤跌破月線(20 日線),剩下的也賣掉", ""), ("#c62828", "大盤 6/6 出場", "不管賺賠,全部賣", ""), ("#1e8449", "以上都沒發生", "繼續抱", "")],
}


def rule_html(kind):
    r = "".join(f"<div class=xwe style='border-left-color:{c}'><b style='color:{c}'>{n}</b><span>→ {d}{f'<small>例:{e}</small>' if e and not e.startswith('很強') else f'<small>{e}</small>' if e else ''}</span></div>" for c, n, d, e in EG[kind])
    return ("" if kind != "nk" else "<div class=xwb><b>🛒 什麼時候買</b>　" + BUY[kind] + "</div>") + (f"<div class=xwr><b style='font-size:15px'>🚪 什麼時候賣</b>{'(假設 100 元買進)' if kind != 'nk' else ''}<div style='color:#333;margin:1px 0 4px'>每天<b>收盤後</b>看一次,碰到了就<b style='color:#c62828'>隔天開盤賣</b>;盤中跌破、收盤又站回去,不用賣。</div>{r}</div>")


def _rev_days(ix, cols):
    r = pd.read_csv("data/rev.csv.gz", dtype={"code": str}); V = r.pivot_table(index="ym", columns="code", values="rev", aggfunc="last").reindex(columns=cols)
    ok = V.notna(); hi = (V >= V.cummax()) & ok & (ok.cumsum() >= 24); h12 = (V >= V.rolling(12, min_periods=12).max()) & ok
    def day(M):
        D = np.zeros((len(ix), len(cols)), bool); st = [ix.searchsorted((pd.Period(y, "M") + 1).start_time + pd.Timedelta(days=10)) for y in M.index]      # 次月 11 日起才知道
        for n, a in enumerate(st): D[a:(st[n + 1] if n + 1 < len(st) else len(ix))] = M.iloc[n].to_numpy()
        return D
    return day(hi), day(h12)


def _fly(v, ma, i, j):
    """→ (出場列或 None, 原因, 現在停損, 是否已保本, 觸發保本的列)"""
    p = v[i, j]; t = None
    for k in range(i + 1, len(v)):
        x = v[k, j]
        if x != x: continue
        if t is None and x >= p * 1.15: t = k
        s = p * (1.08 if t is not None else .9)
        if x < s: return k, "跌破保本價(+8%)" if t is not None else "跌破停損價(−10%)", s, t is not None, t
        if k - i >= 90 and x < ma[k, j]: return k, "抱滿 90 天後跌破 60 日線", ma[k, j], t is not None, t
    return None, "", p * (1.08 if t is not None else .9), t is not None, t


def _plat(v, lo, i, j):
    for k in range(i + 1, len(v)):
        x = v[k, j]
        if x != x: continue
        if x < lo: return k, "跌破平台低點"
        if k - i >= 60: return k, "抱滿 60 天"
    return None, ""


def run(A, eq_out="", live_exit=None):
    """A = nkcard.load()。結果放進 R"""
    global R, DAY, OUT
    import nkcard
    R = []; C, raw, V = A["c"], A["raw"], A["v"]; ix = C.index; N = len(ix); L = N - 1; DAY = ix[-1]; cols = list(C.columns)
    out = np.zeros(N, bool)
    for seg in [s for s in (eq_out or "").split(";") if len(s) >= 13]: out |= (ix >= pd.Timestamp("20" + seg[:6])) & (ix < pd.Timestamp("20" + seg[7:13]))
    if live_exit is not None and live_exit == live_exit: out |= ix >= pd.Timestamp(live_exit)
    OUT = pd.Series(out, index=ix)
    try: nm = json.load(open("data/stk/names.json", encoding="utf-8"))
    except Exception: nm = {}
    f, _, bad = nkcard.signals(A); bd = bad.to_numpy()                      # bad = 單日跳動超過漲跌幅(股票分割、減資沒還原到)→ 這段期間的停損不能信
    v = C.to_numpy(); rw = raw.to_numpy(); ma = C.rolling(60, min_periods=54).mean().to_numpy(); lk = {}
    def adj(j):                                                            # 還原價 → 今天看得到的價位
        k = lk.setdefault(j, int(np.where(~np.isnan(v[:, j]))[0][-1])); return rw[k, j] / v[k, j], v[k, j]
    def add(kind, i, j, ent, k, why, stop, note="", st=None, half=False, part=1.0, ret=None):
        if bd[i + 1:(L if k is None else k) + 1, j].any(): return
        a, now = adj(j); sp = k is not None and bd[k + 1:, j].any(); d = L - i if k is None else k - i
        st = st or ("exit" if k is not None else "hold")
        ret = ((v[k, j] if k is not None else now) / ent - 1) if ret is None else ret
        R.append(dict(kind=kind, code=cols[j], name=nm.get(cols[j], ""), sig=ix[i], days=d, ent=ent * a, now=None if sp else now * a, stop=None if stop is None else stop * a, ret=ret, st=st, k=k, ago=None if k is None else L - k,
                      date=None if k is None else ix[k], why=why, note=note, paused=bool(out[i]), half=half))
    liq = (A["amt"].rolling(20, min_periods=15).mean() >= 2e7) & (raw >= 10); okA, ok12 = _rev_days(ix, cols); S0 = max(0, N - 260)
    # ── 飆股候選
    cond = ((C >= C.rolling(250, min_periods=200).max()) & (C / C.shift(20) - 1 > .2) & liq).to_numpy() & okA
    for j in np.where(cond[S0:].any(axis=0))[0]:
        l = -99; ev = []
        for i in np.where(cond[:, j])[0]:
            if i - l >= 20: ev.append(i); l = i
        for i in ev:
            if i < S0: continue
            k, why, s, t, tk = _fly(v, ma, i, j); p = v[i, j]
            if k is not None:
                if L - k < KEEP: add("fly", i, j, p, k, why, s)
                continue
            _, now = adj(j); g = now / s - 1; late = L - i >= 90
            note, st = "", "hold"
            if g <= NEAR: note, st = f"離{'保本' if t else '停損'}價只剩 {g * 100:.1f}%", "near"
            elif late and now / ma[L, j] - 1 <= NEAR: note, st = f"已抱 {L - i} 天,離 60 日線只剩 {(now / ma[L, j] - 1) * 100:.1f}%", "near"
            elif tk is not None and L - tk < 5: note, st = "漲到 +15%,停損價上移到 +8%", "lock"
            add("fly", i, j, p, None, "", max(s, ma[L, j]) if late and ma[L, j] == ma[L, j] else s, note, st)
    # ── 平台突破(站穩第 3 天收盤進場)
    pm = C.rolling(60, min_periods=54).max().shift(1); lo15 = C.rolling(15, min_periods=14).min().shift(1); rg = C.rolling(15, min_periods=14).max().shift(1) / lo15 - 1; vr = V / V.rolling(20, min_periods=18).mean().shift(1)
    brk = ((rg < .2) & (C > pm) & (vr >= 1.5) & (vr < 2) & liq).to_numpy(); pv, lv = pm.to_numpy(), lo15.to_numpy()
    for j in np.where(brk[S0:].any(axis=0))[0]:
        l = -99
        for i in np.where(brk[:, j])[0]:
            e = i + 3
            if i < S0 or i - l < 20 or e >= N or not all(v[i + q, j] >= pv[i, j] for q in (1, 2, 3)) or not ok12[e, j]: continue
            l = i; k, why = _plat(v, lv[i, j], e, j); s = lv[i, j]
            if k is not None:
                if L - k < KEEP: add("plat", e, j, v[e, j], k, why, s)
                continue
            _, now = adj(j); g = now / s - 1; left = 60 - (L - e); note, st = "", "hold"
            if g <= NEAR: note, st = f"離平台低點只剩 {g * 100:.1f}%", "near"
            elif left <= 5: note, st = f"再 {left} 個交易日滿 60 天,到期就賣", "near"
            add("plat", e, j, v[e, j], None, "", s, note, st)
    # ── 裸K A(隔天開盤進場)
    F = f.to_numpy(); ru = nkcard.Rule(A, bad); fl = ~out; m20 = ru.M[20]; m60 = ru.M[60]
    for i, j in zip(*np.where(F[S0:])):
        i += S0; e = i + 1
        if e >= N: continue
        px, ex = ru.run(e, j, None if out[i] else fl)                      # 6/6 出場中才出現的訊號(照規則不買):只看個股條件
        if px is None or px == "bad": continue
        sold = sum(x[1] for x in ex)
        if ex and L - ex[-1][0] < KEEP:
            k = ex[-1][0]; r = sum(x[1] * (x[2] / px - 1) for x in ex) + (1 - sold) * (v[k, j] / px - 1)
            add("nk", i, j, px, k, ex[-1][3] if ex[-1][3] != "60 天強勢賣半" else "抱滿 60 天、仍強勢:先賣一半", None, half=sold < .999, ret=r)
            if sold >= .999: continue
        if sold >= .999: continue
        _, now = adj(j); ln = m20[L, j] if sold else m60[L, j]; note, st = "", "hold"
        if not sold:
            b = 0
            for k in range(L, e + 4, -1):
                if v[k, j] < m60[k, j]: b += 1
                else: break
            if b: note, st = f"已跌破季線 {b} 天,滿 3 天就賣", "near"
            elif 60 - (L - e + 1) <= 5: note, st = f"再 {60 - (L - e + 1)} 個交易日滿 60 天", "near"
        elif now / ln - 1 <= NEAR: note, st = f"已賣一半,離月線只剩 {(now / ln - 1) * 100:.1f}%", "near"
        add("nk", i, j, px, None, "", ln, note, st)
    n = lambda s: sum(r["st"] == s for r in R)
    print(f"出場警示:{DAY:%Y-%m-%d} 今天出場 {sum(r['ago'] == 0 for r in R)}、近 {KEEP} 日 {n('exit')}、快到 {n('near')}、剛保本 {n('lock')}、其餘持有 {n('hold')}")


CSS = ("<style>.xwr{margin:6px 0;padding:7px 12px;border:2px solid #c62828;border-radius:10px;background:#fff5f5;color:#c62828;font-size:13.5px;line-height:1.6;text-align:left}.xwe{display:flex;flex-wrap:wrap;gap:2px 10px;margin:4px 0;padding:5px 10px;background:#fff;border-left:5px solid;border-radius:6px;color:#333}.xwe>b{min-width:210px}.xwe>span{flex:1 1 230px}.xwe small{display:block;color:#777;font-size:12px}"
       ".xwb{margin:6px 0;padding:7px 12px;border:2px solid #1a5fb4;border-radius:10px;background:#f3f8ff;color:#174a8c;font-size:13.5px;line-height:1.6;text-align:left}.xw{margin:6px 0;padding:7px 12px;border-radius:10px;border:1.5px solid #c9ced6;background:#fafbfc;color:#333;font-size:13px;text-align:left}.xw.on{border:2px solid #222;background:#fff}"
       ".xw .xwt{overflow-x:auto}.xw table{border-collapse:collapse;width:100%;font-size:13px}.xw th,.xw td{padding:4px 7px;border-bottom:1px solid #e6e9ed;text-align:right;white-space:nowrap}.xw th{font-size:12px;color:#667}.xw .l{text-align:left}"
       ".xwp{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:800;color:#fff}.xw details{margin-top:5px}.xw summary{cursor:pointer;font-weight:700;color:#445}</style>")


def _pill(r):
    if r["ago"] == 0: return f"<span class=xwp style='background:#222'>🚨 明天開盤{'賣一半' if r['half'] else '賣'}</span>"
    if r["st"] == "exit": return f"<span class=xwp style='background:#6b7280'>{r['date']:%m/%d} 已{'賣一半' if r['half'] else '出場'}</span>"
    if r["st"] == "near": return "<span class=xwp style='background:#d95f00'>⚠ 快到了</span>"
    if r["st"] == "lock": return "<span class=xwp style='background:#1565c0'>🔒 剛保本</span>"
    return "<span class=xwp style='background:#e3e7ec;color:#445'>續抱</span>"


def _rows(L):
    o = ""
    for r in L:
        c = r["code"][1:]; col = "#c0392b" if r["ret"] > 0 else "#2e9e5b"
        o += (f"<tr data-xc='{c}'><td class=l>{_pill(r)}</td><td class=l><a href='https://tw.stock.yahoo.com/quote/{c}' target=_blank rel=noopener>{c}</a> {_h.escape(r['name'])}{'' if not r['paused'] else ' <small style=color:#999 title=訊號出現時大盤6/6出場中,照規則不會買>觀察</small>'}</td>"
              f"<td style='color:{col};font-weight:700'>{r['ret'] * 100:+.1f}%</td><td class=l>{r['why'] or r['note'] or '—'}</td><td>{r['sig']:%m/%d}<br><small style='color:#888'>{r['days']} 天</small></td><td>{'—' if r['date'] is None else f"<b>{r['date']:%m/%d}</b>"}</td><td>{r['ent']:,.2f}</td><td>{'—' if r['stop'] is None else f'{r['stop']:,.2f}'}</td><td>{'<small>股票分割</small>' if r['now'] is None else f"{r['now']:,.2f}{fvlamp.dts(r['code'])}"}</td></tr>")
    return o


TH = "<tr><th class=l>狀態</th><th class=l>股票</th><th>進場迄今<br><small>已出場算到出場日</small></th><th class=l>原因</th><th>訊號日<br><small>抱幾天</small></th><th>出場日</th><th>買進價</th><th>停損 /<br>出場線</th><th>現價</th></tr>"


def panel(kind, rule=True):
    """彈窗上方:出場規則 + 警示表"""
    rh = rule_html(kind) if rule else ""
    L = [r for r in R if r["kind"] == kind]
    if DAY is None: return CSS + rh
    o = {"exit": 0, "near": 1, "lock": 2}; A = sorted([r for r in L if r["st"] in o], key=lambda r: (o[r["st"]], r["ago"] or 0, r["sig"])); H = sorted([r for r in L if r["st"] == "hold"], key=lambda r: r["sig"], reverse=True); t = sum(r["ago"] == 0 for r in L)
    s = f"<div class='xw{' on' if t else ''}'><b>🚨 出場警示</b>　" + (f"<b style='color:#c62828'>今天有 {t} 檔碰到出場條件,明天開盤賣</b>" if t else f"今天({DAY:%m/%d})沒有股票碰到出場條件")
    if A: s += f"<div class=xwt><table>{TH}{_rows(A)}</table></div>"
    if kind == "cyc": s += "<div>追蹤<b>訊號當天</b>就符合「產業勝率 ≥ 60% + 裸K ≥ 1/3」的股票,<b style='color:#c62828'>抱滿 120 個交易日就賣,不設停損</b>。</div>"
    if H: s += f"<details{' open' if kind == 'cyc' else ''}><summary>其他還在抱的 {len(H)} 檔(含{'下面名單沒有的' if kind == 'cyc' else '超過 20 天、已不在下面名單的'})</summary><div class=xwt><table>{TH}{_rows(H)}</table></div></details>"
    return CSS + rh + s + f"<div style='font-size:12px;color:#777;margin-top:4px'>出場的股票會保留 {KEEP} 個交易日(約 1 個月);績效算到出場那天收盤。「觀察」= 訊號出現時大盤 6/6 出場中,照規則不會買。買進價用訊號的價格,你的成本不同時,請用自己的成本算{'績效' if kind == 'cyc' else '停損'}。</div></div>"


def badge(kinds):
    """主畫面按鈕上的黑底警示(只算今天剛觸發的)"""
    L = [r for r in R if r["kind"] in kinds and r["ago"] == 0]
    if not L: return ""
    tip = "、".join(f"{r['code'][1:]} {r['name']}({r['why']})" for r in L)
    return f"<span title='今天碰到出場條件,明天開盤賣:{_h.escape(tip)}' style='display:inline-block;margin-left:5px;padding:0 8px;border-radius:999px;background:#222;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px'>🚨 出場 {len(L)}</span>"


def seen(day):
    return DAY is not None and DAY == day


def line_txt(day):
    """LINE 日報加註:今天剛觸發、而且訊號出現時 6/6 持有中(照規則會買的)"""
    if DAY is None or DAY != day: return []
    L = [r for r in R if r["ago"] == 0 and not r["paused"]]
    return [f"🚨 出場 {KN[r['kind']][2:]} {r['code'][1:]} {r['name']}:{r['why']},明天開盤{'賣一半' if r['half'] else '賣'}({r['ret'] * 100:+.1f}%)" for r in L[:8]] + ([f"…另 {len(L) - 8} 檔見網頁"] if len(L) > 8 else [])


def mine_html():
    """曝險計算裡填的持股,碰到近 5 日出場 / 快到停損 → 在個股區上方跳出提醒(只在這台裝置比對,不上傳)"""
    D = {}
    for r in sorted((r for r in R if r["st"] == "near" or (r["st"] == "exit" and r["ago"] < 5)), key=lambda r: r["st"] != "exit"):
        D.setdefault(r["code"][1:], [r["name"], KN[r["kind"]][2:], r["why"] or r["note"], f"{r['date']:%m/%d}" if r["date"] is not None else "", int(r["st"] == "exit")])
    J = json.dumps(D, ensure_ascii=False).replace("<", "\\u003c")
    return ("<script>(function(){var D=" + J + ";function go(){var v={};try{v=JSON.parse(localStorage.getItem('expo-v1')||'{}')||{}}catch(e){}var o=document.getElementById('xwmine');if(o)o.remove();var a=document.querySelector('.fyopen');if(!a)return;var g=a.closest('.gbx')||a.parentNode,L=(v.rows||[]).filter(function(r){return r&&D[(r.code||'').toUpperCase()]&&parseFloat(String(r.sh||'').replace(/,/g,''))>0});if(!L.length)return;"
            "var d=document.createElement('div');d.id='xwmine';d.style.cssText='margin:6px 8px 0;padding:6px 10px;border-radius:9px;background:#222;color:#fff;font-size:13px;line-height:1.5;font-weight:700';L.forEach(function(r){var c=r.code.toUpperCase(),z=D[c],p=document.createElement('div');p.textContent=(z[4]?'🚨 ':'⚠ ')+'你持有的 '+c+' '+z[0]+':'+(z[3]?z[3]+' ':'')+z[2]+'('+z[1]+'規則)';d.appendChild(p)});var h=g.querySelector('.gh');if(h)h.after(d);else g.prepend(d)}"
            "go();document.addEventListener('change',function(e){if(e.target.closest&&e.target.closest('#exrows'))setTimeout(go,50)})})();</script>")
