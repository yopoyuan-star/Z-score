"""漲跌停家數卡(上市 / 上櫃):每天收在漲停、跌停的家數 + 跌停潮回測 + 近 1 年圖。

資料:data/breadth_mk.csv 的 twup/twdn/otcup/otcdn(breadth.update_mk 用前後兩天收盤算:漲跌幅 ≥ 限制 −0.6% 視為漲/跌停)
回測:跌停家數 ≥ 門檻的第一天(前 20 個交易日沒出現過)買加權指數,看之後 20/60/120 日報酬、勝率,以及之後 60 日內還會再跌多少
"""
import csv
import html as _h
import json
import os

TH = {"tw": (20, 50, 100, 150, 200, 300), "otc": (20, 50, 100, 150, 200, 300)}
S5_TH = (20, 30, 40, 45, 50, 60)            # 5 日跌停家次累積 ÷ 當天上市(櫃)家數 的 % 門檻(只用 2015/6 起:漲跌幅 10%)
S5_FROM = "2015-06-01"
NM = {"tw": "上市", "otc": "上櫃"}
GAP = 20
HZ = (20, 60, 120)


def _i(v):
    try:
        return int(v)
    except Exception:
        return None


def _rows(path="data/breadth_mk.csv"):
    if not os.path.exists(path):
        return []
    out = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if "twdn" not in r:
            return []
        o = {"d": r["Date"]}
        for k in ("twup", "twdn", "otcup", "otcdn"):
            o[k] = _i(r.get(k))
        o["twn"], o["otcn"] = _i(r.get("tw20t")) or 0, _i(r.get("otc20t")) or 0   # 當天有資料的普通股家數(算佔比的分母)
        if not r.get("otc20t") or r.get("otc20t") == "0":          # 上櫃當天沒抓到
            o["otcup"] = o["otcdn"] = None
        out.append(o)
    return out


OTC_CSV = "data/otc_index.csv"


def _otc_get(y, m):
    import urllib.request
    url = f"https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?date={y}/{m:02d}/01&response=json"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.tpex.org.tw/zh-tw/indices/stock-index/industrial/inxh.html"})
    js = json.loads(urllib.request.urlopen(req, timeout=20).read().decode("utf-8"))
    out = {}
    for t in js.get("tables") or []:
        for r in t.get("data") or []:
            try:
                out[r[0].replace("/", "-")] = float(str(r[4]).replace(",", ""))
            except Exception:
                pass
    return out


def otc_index(months=13):
    """櫃買指數日收盤(櫃買中心「櫃買指數(月查詢)」):存 data/otc_index.csv,第一次補近 13 個月,之後每次只抓這個月和上個月"""
    import time
    from datetime import date
    d = {}
    if os.path.exists(OTC_CSV):
        for r in csv.DictReader(open(OTC_CSV, encoding="utf-8")):
            try:
                d[r["Date"]] = float(r["Close"])
            except Exception:
                pass
    t = date.today()
    ms = [((t.year * 12 + t.month - 1 - k) // 12, (t.year * 12 + t.month - 1 - k) % 12 + 1) for k in range(months)]
    first = f"{ms[-1][0]}-{ms[-1][1]:02d}"
    need = ms if not d or min(d) > first + "-15" else ms[:2]
    got = 0
    for y, m in need:
        for k in range(2):
            try:
                d.update(_otc_get(y, m)); got += 1; break
            except Exception as e:
                if k: print("櫃買指數失敗", y, m, e)
                time.sleep(3)
        time.sleep(1)
    if got:
        os.makedirs(os.path.dirname(OTC_CSV), exist_ok=True)
        with open(OTC_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["Date", "Close"])
            for k in sorted(d): w.writerow([k, d[k]])
    return d


def _taiex(path="data/taiex.csv"):
    if not os.path.exists(path):
        return {}, []
    d = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        try:
            d[r["Date"]] = float(r["Close"])
        except Exception:
            pass
    return d, sorted(d)


def backtest(rows, tx=None):
    tx, days = tx or _taiex()
    pos = {d: i for i, d in enumerate(days)}
    res = {}
    for m in ("tw", "otc"):
        for t in TH[m]:
            ev, last = [], -999
            for k, r in enumerate(rows):
                v = r[m + "dn"]
                if v is not None and v >= t:
                    if k - last > GAP:
                        i = pos.get(r["d"])
                        if i is not None:
                            c = tx[days[i]]
                            fw = {h: (tx[days[i + h]] / c - 1 if i + h < len(days) else None) for h in HZ}
                            dd = min(tx[days[j]] for j in range(i, min(i + 61, len(days)))) / c - 1
                            ev.append({"d": r["d"], "v": v, "fw": fw, "dd": dd, "full": i + 60 < len(days)})
                    last = k
            st = {"n": len(ev), "ev": ev}
            for h in HZ:
                x = [e["fw"][h] for e in ev if e["fw"][h] is not None]
                st[h] = (sum(v > 0 for v in x) / len(x), sum(x) / len(x), len(x)) if x else None
            dd = [e["dd"] for e in ev if e["full"]]
            st["dd"] = sum(dd) / len(dd) if dd else None
            st["near"] = sum(v > -0.05 for v in dd) / len(dd) if dd else None     # 之後 60 日最多再跌 < 5% = 接近低點
            res[(m, t)] = st
    return res


def _s5(rows, m):
    """5 日跌停家數合計(上櫃留空的日子算 0)"""
    v = [r[m + "dn"] or 0 for r in rows]
    return [sum(v[max(0, k - 4):k + 1]) for k in range(len(v))]


def _p5(rows, m):
    """5 日跌停家次累積 ÷ 當天家數(%);家數 <300(資料不全)算 0"""
    s, out, n = _s5(rows, m), [], None
    for k, r in enumerate(rows):
        c = r.get(m + "n") or 0
        if c >= 300: n = c
        out.append(s[k] / n * 100 if n else 0.0)
    return out


def backtest5(rows, tx=None):
    tx, days = tx or _taiex()
    pos = {d: i for i, d in enumerate(days)}
    res = {}
    for m in ("tw", "otc"):
        s5, c5 = _p5(rows, m), _s5(rows, m)
        for t in S5_TH:
            ev, last = [], -999
            for k, r in enumerate(rows):
                if r["d"] < S5_FROM:
                    continue
                if s5[k] >= t:
                    if k - last > GAP:
                        i = pos.get(r["d"])
                        if i is not None:
                            c = tx[days[i]]
                            fw = {h: (tx[days[i + h]] / c - 1 if i + h < len(days) else None) for h in HZ}
                            dd = min(tx[days[j]] for j in range(i, min(i + 61, len(days)))) / c - 1
                            ev.append({"d": r["d"], "v": s5[k], "c": c5[k], "fw": fw, "dd": dd, "full": i + 60 < len(days), "now": tx[days[-1]] / c - 1})
                    last = k
            st = {"n": len(ev), "ev": ev}
            for h in HZ:
                x = [e["fw"][h] for e in ev if e["fw"][h] is not None]
                st[h] = (sum(v > 0 for v in x) / len(x), sum(x) / len(x), len(x)) if x else None
            dd = [e["dd"] for e in ev if e["full"]]
            st["dd"] = sum(dd) / len(dd) if dd else None
            st["near"] = sum(v > -0.05 for v in dd) / len(dd) if dd else None
            res[(m, t)] = st
    return res


LAMP_TW, LAMP_OTC, LAMP_WAIT, LAMP_DAYS = 40, 45, 20, 20     # 5 日跌停累積佔家數 %:上市 ≥40% 或 上櫃 ≥45% 亮紅燈;任一 ≥20% 黃燈


def lamp_state(rows=None):
    """止跌燈「跌停潮」:2015/6 起,上市 5 日跌停累積 ≥ 上市家數 40% 或 上櫃 ≥ 上櫃家數 45% → 最後一天符合後 20 個交易日內亮紅燈;
    近 20 日任一市場 ≥20% → 黃燈。回傳 (狀態, 第一天成立日, 最後符合日, 說明)"""
    rows = _rows() if rows is None else rows
    if len(rows) < 30:
        return "off", None, None, "資料不足"
    a, b = _p5(rows, "tw"), _p5(rows, "otc")
    ca, cb = _s5(rows, "tw"), _s5(rows, "otc")
    n = len(rows)
    hit = [k for k in range(n) if rows[k]["d"] >= S5_FROM and (a[k] >= LAMP_TW or b[k] >= LAMP_OTC)]
    if hit and n - 1 - hit[-1] < LAMP_DAYS:
        k1 = hit[-1]
        k0 = k1
        while k0 - 1 in hit and k1 - k0 < 60: k0 -= 1
        ma = max(range(k0, k1 + 1), key=lambda k: a[k]); mb = max(range(k0, k1 + 1), key=lambda k: b[k])
        return ("on", rows[k0]["d"], rows[k1]["d"],
                f"{rows[k0]['d'][5:].replace('-', '/')} 起成立(5 日跌停最多:上市 {ca[ma]} 家 <b>{a[ma]:.0f}%</b>、上櫃 {cb[mb]} 家 <b>{b[mb]:.0f}%</b>),"
                f"亮到最後符合日 {rows[k1]['d'][5:].replace('-', '/')} 後 {LAMP_DAYS} 個交易日(還剩 {LAMP_DAYS - (n - 1 - k1)} 天)")
    w = range(max(0, n - LAMP_DAYS), n)
    if any(a[k] >= LAMP_WAIT or b[k] >= LAMP_WAIT for k in w):
        return "wait", None, None, f"近 20 日 5 日跌停累積最多:上市 {max(a[k] for k in w):.0f}%、上櫃 {max(b[k] for k in w):.0f}%(需上市 ≥{LAMP_TW}% 或上櫃 ≥{LAMP_OTC}%)"
    return "off", None, None, f"5 日跌停累積:上市 {ca[-1]} 家 {a[-1]:.0f}%、上櫃 {cb[-1]} 家 {b[-1]:.0f}%(需上市 ≥{LAMP_TW}% 或上櫃 ≥{LAMP_OTC}%)"


def _best(res, m):
    c = [(t, s) for (mm, t), s in res.items() if mm == m and s[120] and s[120][2] >= 5]
    return max(c, key=lambda x: (x[1][120][1], x[1][120][0]), default=(None, None))


def _hv(x0, x1, w, labels):
    return ' data-hv="' + _h.escape(json.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": ""}, ensure_ascii=False)) + '"'


def _chart(rows, m, idx, idx_nm, W=330, H=170):
    rs = rows[-245:]
    n = len(rs)
    if n < 20:
        return ""
    L, R, T, B = 26, 34, 8, 14
    pw, ph = W - L - R, H - T - B
    up = [r[m + "up"] for r in rs]
    dn = [r[m + "dn"] for r in rs]
    mx = max([v for v in up + dn if v is not None] + [10])
    mid = T + ph * .5
    yb = lambda v: ph * .5 * v / mx
    bw = pw / n
    o = []
    for i, (u, dd) in enumerate(zip(up, dn)):
        x = L + i * bw
        if u: o.append(f"<rect x='{x:.2f}' y='{mid - yb(u):.1f}' width='{max(bw * .8, .6):.2f}' height='{yb(u):.1f}' fill='#d9534f' opacity='.75'/>")
        if dd: o.append(f"<rect x='{x:.2f}' y='{mid:.1f}' width='{max(bw * .8, .6):.2f}' height='{yb(dd):.1f}' fill='#2e9e5b' opacity='.85'/>")
    o.append(f"<line x1='{L}' x2='{L + pw}' y1='{mid:.1f}' y2='{mid:.1f}' stroke='#999' stroke-width='.6'/>")
    for v in (mx, mx // 2):
        o.append(f"<text x='{L - 2}' y='{mid - yb(v) + 3:.1f}' text-anchor='end' fill='#d9534f'>{v}</text><text x='{L - 2}' y='{mid + yb(v) + 3:.1f}' text-anchor='end' fill='#2e9e5b'>{v}</text>")
    px = [idx.get(r["d"]) for r in rs]
    pv = [(i, p) for i, p in enumerate(px) if p]
    if len(pv) > 1:
        lo, hi = min(p for _, p in pv), max(p for _, p in pv)
        rg = (hi - lo) or 1
        py = lambda v: T + (hi - v) / rg * ph
        o.append("<polyline points='" + " ".join(f"{L + (i + .5) * bw:.1f},{py(p):.1f}" for i, p in pv) + "' fill='none' stroke='#1a5fb4' stroke-width='1.3'/>")
        o.append(f"<text x='{W - R + 2}' y='{py(hi) + 4:.1f}' fill='#1a5fb4'>{hi:,.0f}</text><text x='{W - R + 2}' y='{py(lo):.1f}' fill='#1a5fb4'>{lo:,.0f}</text>")
    for k in (0, n // 3, 2 * n // 3, n - 1):
        anc = "start" if k == 0 else "end" if k == n - 1 else "middle"
        o.append(f"<text x='{L + (k + .5) * bw:.1f}' y='{H - 2}' text-anchor='{anc}' fill='#999'>{rs[k]['d'][2:7].replace('-', '/')}</text>")
    labs = [f"{r['d']}\n漲停 {up[i] if up[i] is not None else '—'}・跌停 {dn[i] if dn[i] is not None else '—'}" + (f"\n{idx_nm} {px[i]:,.0f}" if px[i] else "") for i, r in enumerate(rs)]
    return (f"<svg{_hv(L + bw / 2, L + (n - .5) * bw, W, labs)} viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='9'>" + "".join(o)
            + f"<text x='{L + 2}' y='{T + 7}' font-size='9.5'><tspan fill='#d9534f'>▮漲停</tspan> <tspan fill='#2e9e5b'>▮跌停</tspan> <tspan fill='#1a5fb4'>━{idx_nm}</tspan></text></svg>")


def _pc(v, fmt):
    return "—" if v is None else format(v, fmt)


def _bt_table(res, m, ths=None, label="跌停", best=True, pct=False):
    rows = []
    bt, _ = _best(res, m) if best else (None, None)
    for t in (ths or TH[m]):
        s = res.get((m, t))
        if not s or not s["n"]:
            continue
        cells = "".join(f"<td>{s[h][0]:.0%}<small>{s[h][1]:+.1%}</small></td>" if s[h] else "<td>—</td>" for h in HZ)
        rows.append(f"<tr{' class=lcb' if t == bt else ''}><td>≥{t}{'%' if pct else ''}</td><td>{s['n']}</td>{cells}"
                    f"<td>{_pc(s['dd'], '+.1%')}</td><td>{_pc(s['near'], '.0%')}</td></tr>")
    if not rows:
        return ""
    return (f"<table class=lct><tr><th>{NM[m]}{label}</th><th>次</th>" + "".join(f"<th>{h}日<small>勝率/均報酬</small></th>" for h in HZ)
            + "<th>60日內<small>再跌</small></th><th>近低點<small>再跌&lt;5%</small></th></tr>" + "".join(rows) + "</table>")


CSS = ("<style>.lcb0{box-sizing:border-box;border:2px solid #2e9e5b;border-radius:8px;padding:4px 9px;background:var(--card);font-size:12px;margin-top:10px}"
       ".lch{display:flex;justify-content:space-between;align-items:center;gap:6px}.lch small{color:var(--mut);font-size:10.5px;font-weight:400}"
       ".lcx{border:1.5px solid #2e9e5b;color:#2e9e5b;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:11.5px;font-weight:700;cursor:pointer;white-space:nowrap}"
       ".lc0{width:100%;border-collapse:collapse;margin:3px 0;font-size:12px}.lc0 th,.lc0 td{padding:2px 4px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}"
       ".lc0 th{font-size:10.5px;color:var(--mut);font-weight:600}.lc0 td:first-child,.lc0 th:first-child{text-align:left;font-weight:700}"
       ".lcs{font-size:11.5px;line-height:1.45;margin:2px 0}.lcs.hot{padding:3px 6px;border:1.5px solid #2e9e5b;border-radius:6px;background:#eef8f1}"
       ".lct{width:100%;border-collapse:collapse;font-size:11px;margin:3px 0 6px}.lct th,.lct td{padding:1px 3px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}"
       ".lct th{font-size:10px;color:var(--mut);font-weight:600}.lct th small,.lct td small{display:block;font-size:9.5px;line-height:1.1}.lct td:first-child,.lct th:first-child{text-align:left}"
       ".lct tr.lcb td{background:#eef8f1;font-weight:700}.lcd h4{margin:6px 0 1px;font-size:12px}.lcn{color:var(--mut);font-size:10.5px;line-height:1.45}</style>")
JS = ("<script>(function(){var b=document.getElementById('lcdt'),t=document.getElementById('lctg');if(!b||!t)return;"
      "function s(o){b.style.display=o?'':'none';t.textContent=o?'▲ 收起':'▼ 展開';try{localStorage.setItem('lcopen',o?'1':'0')}catch(_){}}"
      "var o=false;try{o=localStorage.getItem('lcopen')==='1'}catch(_){}s(o);t.addEventListener('click',function(){s(b.style.display==='none')})})();</script>")


def card_html(rows=None, otc_idx=None):
    rows = _rows() if rows is None else rows
    if not rows:
        return (CSS + "<div class=lcb0><div class=lch><b>🚦 漲跌停家數</b></div><div class=lcs style='color:var(--mut)'>"
                "上市 / 上櫃每日漲跌停家數的歷史資料補齊中(和上市櫃廣度一起,GitHub Actions「Backfill breadth MK」),補完就會顯示</div></div>")
    tx, days = _taiex()
    r = rows[-1]
    res = backtest(rows, (tx, days))

    def s5(k):
        v = [x[k] for x in rows[-5:] if x[k] is not None]
        return sum(v) if v else None

    def mx20(k):
        v = [(x[k], x["d"]) for x in rows[-20:] if x[k] is not None]
        return max(v) if v else (None, "")
    f = lambda v: "—" if v is None else f"{v:,}"
    _pp = {m: _p5(rows, m)[-1] for m in ("tw", "otc")}
    tb = ("<table class=lc0><tr><th></th><th>漲停</th><th>跌停</th><th>5日跌停<small style='font-weight:400'>/佔家數</small></th><th>20日最多跌停</th></tr>"
          + "".join(f"<tr><td>{NM[m]}</td><td style='color:#d9534f'>{f(r[m + 'up'])}</td><td style='color:#2e9e5b;font-weight:700'>{f(r[m + 'dn'])}</td>"
                    f"<td>{f(s5(m + 'dn'))}<small style='color:var(--mut)'> {_pp[m]:.0f}%</small></td><td>{f(mx20(m + 'dn')[0])}<small style='color:var(--mut)'> {mx20(m + 'dn')[1][5:].replace('-', '/')}</small></td></tr>" for m in ("tw", "otc"))
          + "</table>")
    sig = []
    for m in ("tw", "otc"):
        v = r[m + "dn"]
        hit = [t for t in TH[m] if v is not None and v >= t]
        if hit:
            t = hit[-1]
            s = res.get((m, t))
            if s and s[60]:
                sig.append(f"{NM[m]}跌停 <b>{v}</b> 家(≥{t}):歷史 {s['n']} 次,60 日勝率 <b>{s[60][0]:.0%}</b>、平均 <b>{s[60][1]:+.1%}</b>"
                           + (f";之後 60 日內平均再跌 {s['dd']:+.1%}" if s["dd"] is not None else ""))
    res5 = backtest5(rows, (tx, days))
    for m in ("tw", "otc"):                                  # 5 日跌停合計訊號:最近 20 個交易日內成立過就顯示
        for t in sorted(S5_TH, reverse=True):
            s_ = res5.get((m, t))
            e = s_ and s_["ev"] and s_["ev"][-1]
            if e and e["d"] >= rows[max(0, len(rows) - GAP)]["d"]:
                lt = LAMP_TW if m == "tw" else LAMP_OTC
                st4 = res5.get((m, lt))
                sig.append(f"{NM[m]} 5 日跌停累積 {e['c']} 家 <b>{e['v']:.0f}%</b>(≥{t}%,{e['d'][5:].replace('-', '/')} 成立,至今加權 "
                           f"<b style='color:{'#d9534f' if e['now'] >= 0 else '#2e9e5b'}'>{e['now']:+.1%}</b>)"
                           + (f":2015 起 ≥{lt}% {st4[60][2]} 次,60 日 <b>{st4[60][0]:.0%}/{st4[60][1]:+.1%}</b>" if st4 and st4[60] else ""))
                break
    best = []
    for m in ("tw", "otc"):                                  # 摘要:5 日跌停累積佔家數(2015 起)裡,60 日平均報酬最高、至少 4 次的門檻
        c = [(t, s_) for (mm, t), s_ in res5.items() if mm == m and s_[60] and s_[60][2] >= 4]
        if c:
            t, s_ = max(c, key=lambda x: (x[1][60][1], x[1][60][0]))
            best.append(f"{NM[m]} 5 日跌停累積 ≥{t}% 最好(60 日 {s_[60][0]:.0%}/{s_[60][1]:+.1%}、之後 60 日內平均再跌 {_pc(s_['dd'], '+.1%')},{s_[60][2]} 次)")
    sig_html = (f"<div class='lcs hot'>⚠ " + "<br>".join(sig) + "</div>") if sig else ""
    det = ("<div id=lcdt class=lcd style='display:none'>"
           f"<h4>📈 上市 近 1 年(加權指數)</h4>{_chart(rows, 'tw', tx, '加權')}"
           f"<h4>📈 上櫃 近 1 年(櫃買指數)</h4>{_chart(rows, 'otc', otc_idx or {}, '櫃買')}"
           f"<h4>🔁 5 日跌停累積佔家數回測(買加權指數;2015/6 起,漲跌幅 10%)</h4>{_bt_table(res5, 'tw', S5_TH, '5日%', False, True)}{_bt_table(res5, 'otc', S5_TH, '5日%', False, True)}"
           f"<h4>🔁 單日跌停潮回測(買加權指數;{rows[0]['d'][:4]} 年起)</h4>{_bt_table(res, 'tw')}{_bt_table(res, 'otc')}"
           f"<div class=lcn>跌停家數(或 5 日合計)≥ 門檻、而且前 {GAP} 個交易日沒出現過的那天收盤買加權指數。5 日累積 = 5 天跌停家次加總 ÷ 當天上市(櫃)普通股家數(同一檔連跌 5 天算 5 次,可超過 100%;用比例是因為掛牌家數一直增加),只用 2015/6 以後(以前漲跌幅 7%,不能比)。綠底 = 120 日平均報酬最高(至少 5 次)。"
           "「近低點」= 之後 60 日最多再跌不到 5% 的比例。漲跌停是用前後兩天收盤推算(漲跌幅限制 2015/6 以前 7%、之後 10%),和交易所公布的家數可能差一兩家;"
           "普通股(4 碼),上櫃 2007 年中以後才有。</div></div>")
    lst, _l0, _l1, ltxt = lamp_state(rows)
    dot = {"on": "#e53935", "wait": "#f2c94c"}.get(lst, "#c8ccd4")
    lamp_html = (f"<div class=lcs style='padding:3px 6px;border-radius:6px;border:1.5px solid {dot};background:{'#fde2e1' if lst == 'on' else 'var(--yl)' if lst == 'wait' else 'transparent'}'>"
                 f"<span style='display:inline-block;width:11px;height:11px;border-radius:50%;background:{dot};vertical-align:-1px;margin-right:4px;box-shadow:0 0 {6 if lst == 'on' else 0}px {dot}'></span>"
                 f"<b>止跌燈・跌停潮</b> {'亮' if lst == 'on' else '等待' if lst == 'wait' else '未亮'}:{ltxt}</div>")
    return (CSS + f"<div class=lcb0><div class=lch><b>🚦 漲跌停家數 <small>{r['d'][5:].replace('-', '/')}</small></b><button type=button id=lctg class=lcx>▼ 展開</button></div>"
            + tb + lamp_html + sig_html + (f"<div class=lcs>回測:" + ";".join(best) + "</div>" if best else "") + det + "</div>" + JS)
