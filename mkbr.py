"""上市 / 上櫃 廣度卡:兩個市場各自站上 月線(20)、季線(60)、年線(200)的股票比例。

資料:data/breadth_mk.csv(breadth.update_mk 每天補;歷史用 workflow「Backfill breadth MK」)
     data/taiex.csv(加權指數日 K)
卡片:兩市場 × 三條均線的比例 + 5 日變化 + 解讀 + 年線廣度小圖
放大(🔍):上=加權日 K(MA20/60/200,對數座標)、下=廣度(全市場/上市/上櫃/上市 vs 上櫃 × 20/60/200/全部),近 3 年,可左右捲動
"""
import csv
import json
import math
import os

NS = (20, 60, 200)
NM = {20: "月線", 60: "季線", 200: "年線"}
MACOL = {20: "#f08c00", 60: "#1a5fb4", 200: "#8e44ad"}          # 同 K 線均線顏色
YEARS = 3
HOT, COLD = 80, 20


def _rows(path="data/breadth_mk.csv"):
    if not os.path.exists(path):
        return []
    out = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        o = {"d": r["Date"]}
        for n in NS:
            tt = ta = 0
            for m in ("tw", "otc"):
                t, a = int(r.get(f"{m}{n}t") or 0), int(r.get(f"{m}{n}a") or 0)
                o[f"{m}{n}"] = round(a / t * 100, 2) if t >= 50 else None
                o[f"{m}{n}n"] = a if t >= 50 else None
                tt += t; ta += a
            o[f"all{n}"] = round(ta / tt * 100, 2) if tt >= 100 and o[f"tw{n}"] is not None and o[f"otc{n}"] is not None else None
        out.append(o)
    return out


def _taiex(path="data/taiex.csv"):
    if not os.path.exists(path):
        return []
    out = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        try:
            out.append((r["Date"], float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])))
        except Exception:
            pass
    return out


def _zone(v):
    if v is None:
        return "—", "var(--mut)", "transparent"
    if v >= HOT: return "過熱", "#c0392b", "#fde2e1"
    if v >= 60: return "偏強", "#d9534f", "#fff0ef"
    if v > 40: return "中性", "var(--fg)", "transparent"
    if v > COLD: return "偏弱", "#2e9e5b", "#eef8f1"
    return "超賣", "#1a7f37", "#d9f2e1"


def _chg(rows, key, k=5):
    v = [r[key] for r in rows[-(k + 1):]]
    return None if len(v) < k + 1 or v[0] is None or v[-1] is None else v[-1] - v[0]


def _pctile(rows, key):
    v = [r[key] for r in rows[-YEARS * 245:] if r[key] is not None]
    return None if len(v) < 60 else sum(x < v[-1] for x in v) / len(v)


def _spark(rows, W=470, H=120):
    rs = rows[-250:]
    n = len(rs)
    if n < 20:
        return ""
    L, R, T, B = 20, 30, 12, 12
    x = lambda i: L + (W - L - R) * i / (n - 1)
    y = lambda v: T + (H - T - B) * (100 - v) / 100
    import html as _h
    _t = lambda r, k: "—" if r[k] is None else f"{r[k]:.1f}%"
    hv = _h.escape(json.dumps({"x0": L, "x1": W - R, "w": W, "d": [f"{r['d'].replace('-', '/')}\n上市 {_t(r, 'tw200')} 站上年線\n上櫃 {_t(r, 'otc200')} 站上年線" for r in rs]}, ensure_ascii=False))   # 滑鼠/手指移到圖上看數字
    o = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='9' data-hv=\"{hv}\">"]
    for v, c, t in ((HOT, "#d9534f", "過熱"), (50, "#bbb", ""), (10, "#2e9e5b", "超賣")):
        o.append(f"<line x1='{L}' x2='{W - R}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='{c}' stroke-dasharray='3 2' stroke-width='.8'/>"
                 f"<text x='{L - 2}' y='{y(v) + 3:.1f}' text-anchor='end' fill='{c}'>{v}</text>"
                 + (f"<text x='{W - R + 3}' y='{y(v) + 3.5:.1f}' fill='{c}' font-size='10' font-weight='700'>{t}</text>" if t else ""))
    o.append(f"<line x1='{L}' x2='{W - R}' y1='{y(SIG_UP):.1f}' y2='{y(SIG_UP):.1f}' stroke='#c0392b' stroke-dasharray='1 2' stroke-width='.8'/>"
             f"<text x='{L + 3}' y='{y(SIG_UP) - 2:.1f}' fill='#c0392b' font-size='8.5'>跌破 11% 後回升站上 15% = 不錯的加碼點</text>"
             f"<text x='{W - R + 3}' y='{y(SIG_UP) - 3:.1f}' fill='#c0392b' font-size='8.5'>15</text>")
    for m, c, w in (("tw", "#1a5fb4", 1.5), ("otc", "#e8590c", 1.5)):
        pts = " ".join(f"{x(i):.1f},{y(r[m + '200']):.1f}" for i, r in enumerate(rs) if r[m + "200"] is not None)
        if pts:
            o.append(f"<polyline points='{pts}' fill='none' stroke='{c}' stroke-width='{w}'/>")
    o.append(f"<text x='{L}' y='{H - 1}' fill='#999'>{rs[0]['d'][2:7].replace('-', '/')}</text>"
             f"<text x='{W - R}' y='{H - 1}' text-anchor='end' fill='#999'>{rs[-1]['d'][5:].replace('-', '/')}</text>"
             f"<text x='{W - R}' y='{T - 3}' text-anchor='end' font-size='9'><tspan fill='#1a5fb4'>━上市</tspan> <tspan fill='#e8590c'>━上櫃</tspan>"
             f"<tspan fill='#999'> 年線廣度・近 1 年</tspan></text></svg>")
    return "".join(o)


def _read(rows):
    """文字解讀"""
    r = rows[-1]
    out = []
    t2, o2 = r["tw200"], r["otc200"]
    if t2 is not None and o2 is not None:
        zt, zo = _zone(t2)[0], _zone(o2)[0]
        out.append(f"年線廣度:上市 <b>{t2:.0f}%</b>({zt})、上櫃 <b>{o2:.0f}%</b>({zo})"
                   + ("→ 多數股票在年線下,中長線偏空" if max(t2, o2) < 40 else "→ 多數股票在年線上,中長線偏多" if min(t2, o2) > 60 else ""))
    for n in (60, 200):
        a, b = r[f"tw{n}"], r[f"otc{n}"]
        if a is not None and b is not None and abs(a - b) >= 8:
            out.append(f"{NM[n]}:上櫃比上市{'強' if b > a else '弱'} <b>{abs(b - a):.0f}</b> 個百分點 → {'中小型股' if b > a else '大型股'}較撐盤")
            break
    c20t, c20o = _chg(rows, "tw20"), _chg(rows, "otc20")
    if c20t is not None and c20o is not None:
        if min(c20t, c20o) >= 15:
            out.append(f"月線廣度 5 日大增(上市 {c20t:+.0f}、上櫃 {c20o:+.0f})→ 短線普遍反彈")
        elif max(c20t, c20o) <= -15:
            out.append(f"月線廣度 5 日大減(上市 {c20t:+.0f}、上櫃 {c20o:+.0f})→ 短線普遍轉弱")
    for m, nm in (("tw", "上市"), ("otc", "上櫃")):
        p = _pctile(rows, m + "200")
        if p is not None and (p <= .1 or p >= .9):
            out.append(f"{nm}年線廣度在近 {YEARS} 年{'最低' if p <= .1 else '最高'}的 {max(p if p <= .1 else 1 - p, .01):.0%} 區間")
    return "".join(f"<div>・{x}</div>" for x in out)


SIG_LO, SIG_UP, SIG_WIN = 11, 15, 60          # 年線廣度:近 60 個交易日曾 <11%(2026/12 由 10% 放寬:2022/10 最低 10.5% 差一點沒亮),之後收盤回升 >15% → 訊號(60 日內只算第一次)


def _sig_days(rows, m):
    """回傳訊號成立的日期清單"""
    out, last = [], -999
    v = [r[f"{m}200"] for r in rows]
    for k, x in enumerate(v):
        if x is None or x <= SIG_UP:
            continue
        w = [y for y in v[max(0, k - SIG_WIN + 1):k + 1] if y is not None]
        if w and min(w) < SIG_LO:
            if k - last > SIG_WIN:
                out.append(rows[k]["d"])
            last = k
    return out


def lamp_state(rows=None, tx=None, on_days=20):
    """止跌燈用(上市年線廣度回升):on=訊號成立後 20 個交易日內;wait=近 60 日曾 <11% 但還沒站上 15%(或成立後又跌回 15% 以下);off=其他。
    回傳 (狀態, 成立日或 None, 說明文字)"""
    rows = _rows() if rows is None else rows
    v = [(r["d"], r["tw200"]) for r in rows if r["tw200"] is not None]
    if len(v) < SIG_WIN:
        return "off", None, "資料不足"
    sig = _sig_days(rows, "tw")
    ds = [d for d, _ in v]
    last = sig[-1] if sig else None
    k = len(ds) - 1 - ds.index(last) if last in ds else 9999
    cur = v[-1][1]
    w = v[-SIG_WIN:]
    lo_d, lo = min(w, key=lambda x: x[1])
    if k < on_days:
        return "on", last, f"{last[5:].replace('-', '/')} 回升站上 15% 成立(近 60 日最低 {lo:.1f}%),現在 {cur:.1f}%"
    if k < SIG_WIN and cur >= SIG_UP:                          # 成立過、還站在 15% 以上,只是超過 20 日:燈熄,不能寫「等站上」
        return "off", last, f"{last[5:].replace('-', '/')} 已站上 15% 成立過,超過 {on_days} 個交易日,燈已熄(現在 {cur:.1f}%)"
    if lo < SIG_LO:
        return "wait", last if k < SIG_WIN else None, f"{lo_d[5:].replace('-', '/')} 跌到 {lo:.1f}%,等站上 15%(現在 {cur:.1f}%)"
    return "off", None, f"現在 {cur:.1f}%,近 60 日最低 {lo:.1f}%"


def _sig_html(rows, tx):
    """年線廣度回升訊號(上市 / 上櫃):目前狀態 + 歷次回測(買加權指數)"""
    if not tx:
        return ""
    days = [t[0] for t in tx]
    cl = {t[0]: t[4] for t in tx}
    pos = {d: i for i, d in enumerate(days)}
    out = []
    for m, nm in (("tw", "上市"), ("otc", "上櫃")):
        v = [(r["d"], r[f"{m}200"]) for r in rows if r[f"{m}200"] is not None]
        if len(v) < SIG_WIN:
            continue
        sig = _sig_days(rows, m)
        ev = []
        for d in sig:
            i = pos.get(d)
            if i is None: continue
            c = cl[d]
            f = {h: (cl[days[i + h]] / c - 1 if i + h < len(days) else None) for h in (60, 120, 250)}
            dd = min(cl[days[j]] for j in range(i, min(i + 61, len(days)))) / c - 1 if i + 60 < len(days) else None
            ev.append((d, f, dd, cl[days[-1]] / c - 1))

        def st(h):
            x = [e[1][h] for e in ev if e[1][h] is not None]
            return (f"{sum(y > 0 for y in x) / len(x):.0%}/{sum(x) / len(x):+.1%}", len(x)) if x else ("—", 0)
        ddv = [e[2] for e in ev if e[2] is not None]
        cur_d, cur = v[-1]
        w = v[-SIG_WIN:]
        lo_d, lo = min(w, key=lambda x: x[1])
        recent = [e for e in ev if pos.get(e[0], -1) >= len(days) - SIG_WIN]
        if recent:
            e = recent[-1]
            state = (f"<b style='color:#c0392b'>● 已成立 {e[0][5:].replace('-', '/')}</b>(當天起至今加權 "
                     f"<b style='color:{'#d9534f' if e[3] >= 0 else '#2e9e5b'}'>{e[3]:+.1%}</b>);現在 {cur:.1f}%")
        elif lo < SIG_LO:
            state = (f"<b style='color:#e67e22'>◐ 等待中</b>:{lo_d[5:].replace('-', '/')} 跌到 {lo:.1f}%,"
                     f"等站上 {SIG_UP}%(現在 {cur:.1f}%,差 {SIG_UP - cur:.1f})")
        else:
            state = f"<span style='color:var(--mut)'>○ 未觸發(近 {SIG_WIN} 日最低 {lo:.1f}%)</span>"
        s60, n60 = st(60)
        past = "、".join(f"{e[0][2:7].replace('-', '/')}" + (f"({e[1][60]:+.0%})" if e[1][60] is not None else "(進行中)") for e in ev)
        out.append(f"<div class=mbs><b>{nm}</b> {state}"
                   f"<small>歷史 {n60} 次:60 日 <b>{s60}</b>・120 日 {st(120)[0]}・250 日 {st(250)[0]}"
                   + (f"・之後 60 日內平均再跌 {sum(ddv) / len(ddv):+.1%}" if ddv else "") + f"<br>{past}</small></div>")
    if not out:
        return ""
    return ("<div class=mbsg><div class=mbst>🔔 年線廣度回升訊號 <small>近 60 日曾 &lt;11%、收盤回升站上 15% 那天買加權(勝率/平均報酬)</small></div>"
            + "".join(out) + "</div>")


def _modal(rows, tx):
    """放大彈窗:近 3 年加權日 K + 廣度,同一條捲動軸"""
    if not rows or not tx:
        return ""
    d0 = rows[-1]["d"][:4]
    start = f"{int(d0) - YEARS}{rows[-1]['d'][4:]}"
    rs = [r for r in rows if r["d"] >= start]
    bmap = {r["d"]: r for r in rs}
    cl = [t[4] for t in tx]
    ma = {n: [None if i + 1 < n else sum(cl[i + 1 - n:i + 1]) / n for i in range(len(cl))] for n in NS}
    idx = [i for i, t in enumerate(tx) if t[0] >= rs[0]["d"]]
    if len(idx) < 60:
        return ""
    k = len(idx)
    bw = 3.3
    L, R = 4, 10
    W = int(L + R + bw * k)
    HP, HB = 330, 210
    TP, BP, TB, BB = 10, 22, 8, 22
    lo = min(tx[i][3] for i in idx); hi = max(tx[i][2] for i in idx)
    for n in NS:
        vv = [ma[n][i] for i in idx if ma[n][i]]
        if vv: lo, hi = min(lo, min(vv)), max(hi, max(vv))
    llo, lhi = math.log(lo * .98), math.log(hi * 1.02)
    yp = lambda v: TP + (HP - TP - BP) * (lhi - math.log(v)) / (lhi - llo)
    yb = lambda v: TB + (HB - TB - BB) * (100 - v) / 100
    xc = lambda j: L + bw * (j + .5)
    # 價格 K 線
    o = [f"<svg class=mbp width='{W}' height='{HP}' viewBox='0 0 {W} {HP}' font-size='11'>"]
    ticks = []
    s = 10 ** math.floor(math.log10(hi / 6))
    for m_ in (1, 2, 2.5, 5, 10):
        if (hi - lo) / (s * m_) <= 7: s *= m_; break
    v = math.ceil(lo / s) * s
    while v <= hi:
        ticks.append(v); v += s
    for v in ticks:
        o.append(f"<line class=mbs x1='0' x2='{W}' y1='{yp(v):.1f}' y2='{yp(v):.1f}' stroke='var(--line)' stroke-width='.7'/>")
    mon = []
    for j, i in enumerate(idx):
        d = tx[i][0]
        if j == 0 or d[5:7] != tx[idx[j - 1]][0][5:7]:
            mon.append((j, d))
    for j, d in mon:
        o.append(f"<line x1='{xc(j):.1f}' x2='{xc(j):.1f}' y1='{TP}' y2='{HP - BP}' stroke='var(--line)' stroke-width='{1.2 if d[5:7] == '01' else .5}'/>"
                 f"<text x='{xc(j) + 2:.1f}' y='{HP - 6}' fill='#888'{' font-weight=\"700\"' if d[5:7] == '01' else ''}>{d[:4] if d[5:7] == '01' else str(int(d[5:7])) + '月'}</text>")
    # 價格層(K 棒、均線):捲動時整層依畫面上那段的高低點拉伸,座標留 3 位小數
    o.append(f"<clipPath id=mbcp><rect x='0' y='{TP - 6}' width='{W}' height='{HP - TP - BP + 12}'/></clipPath><g clip-path='url(#mbcp)'><g class=mbz>")
    for j, i in enumerate(idx):
        _, op, h, l_, c = tx[i]
        col = "#d9534f" if c >= op else "#2e9e5b"
        y1, y2 = yp(max(op, c)), yp(min(op, c))
        o.append(f"<line x1='{xc(j):.1f}' x2='{xc(j):.1f}' y1='{yp(h):.3f}' y2='{yp(l_):.3f}' stroke='{col}' stroke-width='.8'/>"
                 f"<rect x='{xc(j) - bw * .36:.2f}' y='{y1:.3f}' width='{bw * .72:.2f}' height='{y2 - y1 + .001:.3f}' fill='{col}' stroke='{col}' stroke-width='.5'/>")
    for n in NS:
        pts = " ".join(f"{xc(j):.1f},{yp(ma[n][i]):.3f}" for j, i in enumerate(idx) if ma[n][i])
        o.append(f"<polyline points='{pts}' fill='none' stroke='{MACOL[n]}' stroke-width='1.3'/>")
    o.append("</g></g>")
    # 年線廣度回升(上市,計入止跌燈)成立日:K 棒下方實心三角形 + 日期
    _sg = set(_sig_days(rows, "tw"))
    for j, i in enumerate(idx):
        if tx[i][0] in _sg:
            x_, y_ = xc(j), min(yp(tx[i][3]) + 5, HP - BP - 30)
            o.append(f"<g class=mbmk data-y='{yp(tx[i][3]):.3f}'><path d='M{x_:.1f},{y_:.1f} L{x_ - 7:.1f},{y_ + 12:.1f} L{x_ + 7:.1f},{y_ + 12:.1f} Z' fill='#d6336c' stroke='#fff' stroke-width='1'>"
                     f"<title>年線廣度回升成立 {tx[i][0].replace('-', '/')}(上市站上年線比例近 60 日曾 &lt;11%,回升站上 15%)</title></path>"
                     f"<text x='{x_:.1f}' y='{y_ + 25:.1f}' text-anchor='middle' fill='#d6336c' font-weight='700' font-size='11'>年線廣度 {tx[i][0][5:].replace('-', '/')}</text></g>")
    try:                                                       # 🌊 量縮後放量(青色菱形):◆ 四個條件成立、◇ 量縮到位還在等放量
        import volamp
        _vm = {f"{d:%Y-%m-%d}": (d, k_) for d, k_ in volamp.MK}; _sj = [j for j, i in enumerate(idx) if tx[i][0] in _sg]
        for j, i in enumerate(idx):
            if tx[i][0] in _vm:
                d_, k_ = _vm[tx[i][0]]; x_ = xc(j); p_ = min([tx[i][3]] + [tx[idx[q]][3] for q in _sj if abs(xc(q) - x_) < 62]); y_ = min(yp(p_) + 5 + (30 if any(abs(xc(q) - x_) < 62 for q in _sj) else 0), HP - BP - 30); tt = volamp.tip(d_, k_).replace("<", "&lt;")
                o.append(f"<g class=mbmk data-y='{yp(p_):.3f}'><path d='M{x_:.1f},{y_:.1f} l6,6 l-6,6 l-6,-6Z' fill='{volamp.COL if k_ == 'on' else 'var(--bg,#fff)'}' stroke='{'#fff' if k_ == 'on' else volamp.COL}' stroke-width='{1 if k_ == 'on' else 2}'><title>{tt}</title></path>"
                         f"<text x='{min(x_, W - 46):.1f}' y='{y_ + 25:.1f}' text-anchor='middle' fill='{volamp.COL}' font-weight='700' font-size='11'><title>{tt}</title>{volamp.label(k_)} {d_:%m/%d}</text></g>")
    except Exception as e: print("廣度圖:量縮放量標記失敗", e)
    o.append(f"<line class=mbx x1='0' x2='0' y1='{TP}' y2='{HP - BP}' stroke='#555' stroke-dasharray='3 2' style='display:none'/></svg>")
    # 價格右軸
    c_ = cl[idx[-1]]
    tags = sorted([(yp(ma[n][idx[-1]]), ma[n][idx[-1]], MACOL[n]) for n in NS if ma[n][idx[-1]]] + [(yp(c_), c_, "#555")])
    for k_ in range(1, len(tags)):                       # 標籤互相錯開(至少 15px)
        if tags[k_][0] < tags[k_ - 1][0] + 15: tags[k_] = (tags[k_ - 1][0] + 15,) + tags[k_][1:]
    ax = [f"<svg class=mbpa width='58' height='{HP}' font-size='11'>"] + [f"<text x='4' y='{yp(v) + 4:.1f}' fill='#888'>{v:,.0f}</text>" for v in ticks
                                                              if all(abs(yp(v) - t[0]) > 11 for t in tags)]
    for y_, v, c in tags:
        ax.append(f"<rect x='1' y='{y_ - 7:.1f}' width='56' height='14' rx='3' fill='{c}'/><text x='29' y='{y_ + 4:.1f}' fill='#fff' text-anchor='middle' font-size='10.5'>{v:,.0f}</text>")
    ax.append("</svg>")
    # 廣度
    b = [f"<svg class=mbb width='{W}' height='{HB}' viewBox='0 0 {W} {HB}' font-size='11'>"]
    for v in (0, 20, 40, 60, 80, 100):
        c = "#d9534f" if v == HOT else "#2e9e5b" if v == COLD else "var(--line)"
        b.append(f"<line x1='0' x2='{W}' y1='{yb(v):.1f}' y2='{yb(v):.1f}' stroke='{c}' stroke-width='{.9 if v in (HOT, COLD) else .6}'{' stroke-dasharray=\"4 3\"' if v in (HOT, COLD) else ''}/>")
    for j, d in mon:
        b.append(f"<line x1='{xc(j):.1f}' x2='{xc(j):.1f}' y1='{TB}' y2='{HB - BB}' stroke='var(--line)' stroke-width='{1.2 if d[5:7] == '01' else .5}'/>"
                 f"<text x='{xc(j) + 2:.1f}' y='{HB - 6}' fill='#888'{' font-weight=\"700\"' if d[5:7] == '01' else ''}>{d[:4] if d[5:7] == '01' else str(int(d[5:7])) + '月'}</text>")
    for m in ("all", "tw", "otc"):
        for n in NS:
            seg, cur = [], []
            for j, i in enumerate(idx):
                r = bmap.get(tx[i][0])
                v = r and r[f"{m}{n}"]
                if v is None:
                    if cur: seg.append(cur); cur = []
                else:
                    cur.append(f"{xc(j):.1f},{yb(v):.1f}")
            if cur: seg.append(cur)
            for sg in seg:
                b.append(f"<polyline class='bl' data-m='{m}' data-n='{n}' points='{' '.join(sg)}' fill='none' stroke='{MACOL[n]}' stroke-width='1.5'/>")
    b.append(f"<line class=mbx x1='0' x2='0' y1='{TB}' y2='{HB - BB}' stroke='#555' stroke-dasharray='3 2' style='display:none'/></svg>")
    bax = (f"<svg width='58' height='{HB}' font-size='11'>" + "".join(
        f"<text x='4' y='{yb(v) + 4:.1f}' fill='{'#d9534f' if v == HOT else '#2e9e5b' if v == COLD else '#888'}'>{v}%{' 過熱' if v == HOT else ' 超賣' if v == COLD else ''}</text>"
        for v in (0, 20, 40, 60, 80, 100)) + "<g class=mbtag></g></svg>")
    # hover 資料
    data = []
    for j, i in enumerate(idx):
        d, op, h, l_, c = tx[i]
        pc = cl[i - 1] if i else c
        r = bmap.get(d) or {}
        data.append([d, round(op), round(h), round(l_), round(c, 2), round((c / pc - 1) * 100, 2)] + [round(ma[n][i]) if ma[n][i] else None for n in NS]
                    + [r.get(f"{m}{n}") for m in ("all", "tw", "otc") for n in NS])
    js = json.dumps({"d": data, "bw": bw, "L": L, "yb": [TB, HB - BB], "yp": [TP, HP - BP, llo, lhi, W]}, separators=(",", ":")).replace("<", "\\u003c")
    chips = ("<span class=mbc data-g=m><button data-v=all>全市場</button><button data-v=tw>上市</button><button data-v=otc>上櫃</button><button data-v=vs>上市 vs 上櫃</button></span>"
             "<span class=mbc data-g=n><button data-v=20>月線 20</button><button data-v=60>季線 60</button><button data-v=200>年線 200</button><button data-v=all>20/60/200 全部</button></span>")
    return (f"<div id=mbm class=mbm><div class=mbbx><div class=mbhd><b style='font-size:16px'>📊 上市櫃廣度 × 加權指數</b><small>近 {YEARS} 年日線・{rs[0]['d']} ~ {rs[-1]['d']}</small>"
            "<button type=button class=mbxb>✕</button></div>"
            f"<div class=mbtl>{chips}</div><div class=mbi>&nbsp;</div>"
            "<div class=mbwrap><div class=mbsc>" + "".join(o) + "<div class=mblg></div>" + "".join(b) + "</div>"
            "<div class=mbax>" + "".join(ax) + "<div style='height:22px'></div>" + bax + "</div></div>"
            "<small class=mbn>上圖:加權指數日 K(紅漲綠跌,對數座標;<b style='color:#f08c00'>━MA20</b> <b style='color:#1a5fb4'>━MA60</b> <b style='color:#8e44ad'>━MA200</b>;<b style='color:#d6336c'>▲</b> = 年線廣度回升成立日;<b style='color:#00838f'>◆</b> = 量縮後放量、<b style='color:#00838f'>◇</b> = 量縮到位等放量)。"
            "下圖:收盤站上自己 20/60/200 日均線的股票比例(線色同上圖均線;「上市 vs 上櫃」實線=上市、虛線=上櫃)。"
            f"≥{HOT}% 過熱、≤{COLD}% 超賣。普通股(4 碼),未還原權息、未過濾成交量,所以和其他網站的數字可能差幾個百分點。"
            "左右拖曳/捲動看更早的資料,價格刻度會照畫面上那段自動調整;滑鼠移到圖上(手機用手指點)看當天;按 ✕、空白處或 Esc 關閉。</small>"
            f"<script type='application/json' class=mbdata>{js}</script></div></div>")


CSS = ("<style>.mbk{box-sizing:border-box;border:2px solid #0f8b8d;border-radius:8px;padding:4px 9px;background:var(--card);font-size:12px}"
       ".mbk .mbh{display:flex;justify-content:space-between;align-items:center;gap:6px}.mbk .mbh small{color:var(--mut);font-size:10.5px;font-weight:400}"
       ".mbzb{border:1.5px solid #0f8b8d;color:#0f8b8d;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}.mbzb:hover{background:#0f8b8d;color:#fff}"
       ".mbt{width:100%;border-collapse:collapse;margin:3px 0;font-size:12px}.mbt th,.mbt td{padding:2px 3px;border-bottom:1px solid var(--line);text-align:center;white-space:nowrap}"
       ".mbt th{font-size:11px;color:var(--mut);font-weight:600}.mbt td:first-child,.mbt th:first-child{text-align:left;font-weight:700;color:var(--fg)}.mbt td b{font-size:13px}.mbt td small{display:block;font-size:10px;line-height:1.1}"
       ".mbt tr.df td{font-size:11px;color:var(--mut);border-bottom:0}"
       ".mbsg{margin:4px 0;padding:4px 6px;border:1.5px solid #c0392b;border-radius:6px;background:#fff7f5}.mbst{font-weight:700;font-size:12px}.mbst small{font-weight:400;color:var(--mut);font-size:10px}"
       ".mbs{font-size:11.5px;line-height:1.45;margin-top:3px}.mbs small{display:block;color:var(--mut);font-size:10.5px;line-height:1.4}.mbs small b{color:var(--fg)}.mbr{font-size:11.5px;line-height:1.45;margin:2px 0}.mbr b{font-weight:700}"
       ".mbm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
       ".mbbx{position:relative;background:var(--bg);color:var(--fg);width:min(1280px,98vw);max-height:96vh;overflow:auto;border-radius:10px;padding:8px 12px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35)}"
       ".mbhd{display:flex;align-items:baseline;gap:10px;padding-right:44px}.mbhd small{color:var(--mut)}.mbxb{position:absolute;top:8px;right:12px;border:1.5px solid #0f8b8d;color:#0f8b8d;background:var(--bg);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
       ".mbtl{display:flex;flex-wrap:wrap;gap:6px 12px;margin:6px 0 4px}.mbc{display:inline-flex;border:1.5px solid #0f8b8d;border-radius:6px;overflow:hidden}"
       ".mbc button{border:0;background:var(--bg);color:#0f8b8d;font:inherit;font-size:12.5px;font-weight:700;padding:2px 10px;cursor:pointer}.mbc button+button{border-left:1px solid #0f8b8d}.mbc button.on{background:#0f8b8d;color:#fff}"
       ".mbi{min-height:38px;font-size:12px;line-height:1.5;padding:2px 8px;border:1px solid var(--line);border-radius:6px;background:var(--card)}.mbi b{font-weight:700}.mbi i{font-style:normal;color:var(--mut)}"
       ".mbwrap{display:flex;margin-top:4px}.mbsc{flex:1 1 auto;min-width:0;overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch;cursor:crosshair}.mbsc svg{max-width:none!important;display:block}.mbz *{vector-effect:non-scaling-stroke}.mbax{flex:0 0 58px}.mbax svg{display:block}"
       ".mblg{height:22px;font-size:12px;line-height:22px;position:sticky;left:0;white-space:nowrap}.mbn{display:block;margin-top:4px;color:var(--mut);font-size:11.5px;line-height:1.5}</style>")

JS = r"""<script>(function(){if(window.MBinit)return;window.MBinit=1;
var M=null,D=null,st={m:'vs',n:'200'};try{var s=JSON.parse(localStorage.getItem('mbst')||'{}');if(s.m)st.m=s.m;if(s.n)st.n=s.n}catch(_){}
var NS=['20','60','200'],MC={'20':'#f08c00','60':'#1a5fb4','200':'#8e44ad'},MK={all:'全市場',tw:'上市',otc:'上櫃'};
function f(v,d){return v==null?'—':v.toFixed(d==null?1:d)}
function apply(){M.querySelectorAll('.mbc').forEach(function(g){var k=g.getAttribute('data-g');g.querySelectorAll('button').forEach(function(b){b.classList.toggle('on',b.getAttribute('data-v')===st[k])})});
 M.querySelectorAll('.bl').forEach(function(p){var m=p.getAttribute('data-m'),n=p.getAttribute('data-n');
  var okm=st.m==='vs'?(m==='tw'||m==='otc'):m===st.m,okn=st.n==='all'||n===st.n;p.style.display=okm&&okn?'':'none';
  p.setAttribute('stroke-dasharray',st.m==='vs'&&m==='otc'?'5 3':'');
  if(st.m==='vs'&&st.n!=='all')p.setAttribute('stroke',m==='tw'?'#1a5fb4':'#e8590c');else p.setAttribute('stroke',MC[n]);p.setAttribute('stroke-width',st.m==='vs'&&st.n!=='all'?'1.7':'1.5')});
 var lg=M.querySelector('.mblg'),h=[];var ms=st.m==='vs'?['tw','otc']:[st.m],nn=st.n==='all'?NS:[st.n];
 ms.forEach(function(m){nn.forEach(function(n){var c=(st.m==='vs'&&st.n!=='all')?(m==='tw'?'#1a5fb4':'#e8590c'):MC[n];var last=D.d[D.d.length-1],v=last[9+['all','tw','otc'].indexOf(m)*3+NS.indexOf(n)];
  h.push("<b style='color:"+c+"'>"+(st.m==='vs'&&m==='otc'?'┅':'━')+MK[m]+' MA'+n+' '+f(v)+'%</b>')})});lg.innerHTML=h.join('　')}
function info(j){var r=D.d[j];if(!r)return;var ch=r[5],cc=ch>=0?'#d9534f':'#2e9e5b';
 var t="<b>"+r[0]+"</b>　開 "+r[1].toLocaleString()+" 高 "+r[2].toLocaleString()+" 低 "+r[3].toLocaleString()+" 收 <b style='color:"+cc+"'>"+Math.round(r[4]).toLocaleString()+" ("+(ch>=0?'+':'')+ch.toFixed(2)+"%)</b>　"
  +"<i>MA20</i> "+(r[6]||'—').toLocaleString()+" <i>MA60</i> "+(r[7]||'—').toLocaleString()+" <i>MA200</i> "+(r[8]||'—').toLocaleString()+"<br>";
 ['all','tw','otc'].forEach(function(m,k){t+="<i>"+MK[m]+"</i> "+NS.map(function(n,q){var v=r[9+k*3+q];var c=v==null?'':v>=80?'#c0392b':v<=20?'#1a7f37':'';return n+':<b'+(c?" style='color:"+c+"'":'')+'>'+f(v)+'%</b>'}).join(' ')+'　'});
 M.querySelector('.mbi').innerHTML=t}
function move(e){var sc=M.querySelector('.mbsc'),rc=sc.getBoundingClientRect();var cx=(e.touches?e.touches[0].clientX:e.clientX)-rc.left+sc.scrollLeft;
 var j=Math.max(0,Math.min(D.d.length-1,Math.floor((cx-D.L)/D.bw)));var x=D.L+D.bw*(j+.5);
 M.querySelectorAll('.mbx').forEach(function(l){l.setAttribute('x1',x);l.setAttribute('x2',x);l.style.display=''});info(j)}
// 價格刻度只看畫面上那一段(對數座標);右邊標籤 = 畫面最右邊那天的收盤和均線
var RQ=0,LK='';function fit(){if(!RQ)RQ=requestAnimationFrame(function(){RQ=0;fit_()})}
function fit_(){if(!M||!D||!D.yp)return;var sc=M.querySelector('.mbsc'),sv=M.querySelector('.mbp'),n=D.d.length,cw=sc.clientWidth;if(!cw)return;
 var i0=Math.max(0,Math.floor((sc.scrollLeft-D.L)/D.bw)),i1=Math.min(n-1,Math.floor((sc.scrollLeft+cw-D.L)/D.bw)),lo=1e9,hi=0;
 for(var i=i0;i<=i1;i++){var r=D.d[i];hi=Math.max(hi,r[2],r[6]||0,r[7]||0,r[8]||0);lo=Math.min(lo,r[3],r[6]||1e9,r[7]||1e9,r[8]||1e9)}if(!(hi>lo))return;
 var key=lo+','+hi+','+i1;if(key===LK)return;LK=key;var T=D.yp[0],B=D.yp[1],H=B-T,a0=D.yp[2],b0=D.yp[3],a=Math.log(lo),b=Math.log(hi),p=b-a;a-=p*.13;b+=p*.05;
 var s=(b0-a0)/(b-a),c=T*(1-s)+H*(b-b0)/(b-a),Y=function(v){return T+H*(b-Math.log(v))/(b-a)};
 sv.querySelector('.mbz').setAttribute('transform','matrix(1 0 0 '+s+' 0 '+c+')');
 sv.querySelectorAll('.mbmk').forEach(function(g){var y=+g.dataset.y;g.setAttribute('transform','translate(0 '+(Math.min(s*y+c,B-34)-Math.min(y,B-34)).toFixed(1)+')')});
 sv.querySelectorAll('.mbs').forEach(function(x){x.remove()});var L0=Math.exp(a),L1=Math.exp(b),u=(L1-L0)/6,t=Math.pow(10,Math.floor(Math.log(u)/Math.LN10));t*=u/t<=1?1:u/t<=2?2:u/t<=5?5:10;
 var r=D.d[i1],tg=[[r[4],'#555'],[r[6],'#f08c00'],[r[7],'#1a5fb4'],[r[8],'#8e44ad']].filter(function(q){return q[0]}).map(function(q){return [Y(q[0]),q[0],q[1]]}).sort(function(x,y){return x[0]-y[0]});
 for(i=1;i<tg.length;i++)if(tg[i][0]<tg[i-1][0]+15)tg[i][0]=tg[i-1][0]+15;
 var h='',g=document.createElementNS('http://www.w3.org/2000/svg','g');g.setAttribute('class','mbs');var gl='';
 for(var v=Math.ceil(L0/t)*t;v<=L1;v+=t){var y=Y(v);gl+='<line x1="0" x2="'+D.yp[4]+'" y1="'+y.toFixed(1)+'" y2="'+y.toFixed(1)+'" stroke="var(--line)" stroke-width=".7"/>';
  if(tg.every(function(q){return Math.abs(q[0]-y)>11}))h+='<text x="4" y="'+(y+4).toFixed(1)+'" fill="#888">'+Math.round(v).toLocaleString()+'</text>'}
 g.innerHTML=gl;sv.insertBefore(g,sv.firstChild);
 tg.forEach(function(q){h+='<rect x="1" y="'+(q[0]-7).toFixed(1)+'" width="56" height="14" rx="3" fill="'+q[2]+'"/><text x="29" y="'+(q[0]+4).toFixed(1)+'" fill="#fff" text-anchor="middle" font-size="10.5">'+Math.round(q[1]).toLocaleString()+'</text>'});
 M.querySelector('.mbpa').innerHTML=h}
function open(){M=document.getElementById('mbm');if(!M)return;if(!D)D=JSON.parse(M.querySelector('.mbdata').textContent);apply();info(D.d.length-1);M.style.display='flex';
 var sc=M.querySelector('.mbsc');sc.scrollLeft=sc.scrollWidth;fit();
 if(!M._b){M._b=1;sc.addEventListener('scroll',fit,{passive:true});window.addEventListener('resize',fit);sc.addEventListener('mousemove',move);sc.addEventListener('touchstart',move,{passive:true});sc.addEventListener('touchmove',move,{passive:true});
  sc.addEventListener('mouseleave',function(){M.querySelectorAll('.mbx').forEach(function(l){l.style.display='none'});info(D.d.length-1)})}}
function close(){if(M)M.style.display='none'}
document.addEventListener('click',function(e){var t=e.target;if(t.closest&&t.closest('.mbzb')){open();return}
 if(!M||M.style.display!=='flex')return;var b=t.closest&&t.closest('.mbc button');
 if(b){st[b.parentNode.getAttribute('data-g')]=b.getAttribute('data-v');try{localStorage.setItem('mbst',JSON.stringify(st))}catch(_){}apply();return}
 if(t.closest('.mbxb')||t===M)close()});
document.addEventListener('keydown',function(e){if(e.key==='Escape')close()});})();</script>"""


def card_html(rows=None, tx=None, note=""):
    rows = _rows() if rows is None else rows
    if not rows or rows[-1]["tw20"] is None:
        return (CSS + f"<div class=mbk><div class=mbh><b>📊 上市櫃廣度</b></div><div class=mbr style='color:var(--mut)'>"
                f"{note or '上市 / 上櫃 月線・季線・年線廣度的歷史資料補齊中(GitHub Actions「Backfill breadth MK」),補完就會顯示表格和放大圖'}</div></div>")
    tx = _taiex() if tx is None else tx
    r = rows[-1]
    hd = "".join(f"<th>{NM[n]} {n}</th>" for n in NS)

    def cell(m, n):
        v = r[f"{m}{n}"]
        z, c, bg = _zone(v)
        ch = _chg(rows, f"{m}{n}")
        if v is None:
            return "<td>補齊中</td>"
        return (f"<td style='background:{bg}' title='{z}・{r[m + str(n) + 'n']} 家站上 MA{n}'><b style='color:{c}'>{v:.1f}%</b>"
                f"<small style='color:{'#d9534f' if (ch or 0) > 0 else '#2e9e5b' if (ch or 0) < 0 else 'var(--mut)'}'>5日 {'—' if ch is None else f'{ch:+.1f}'}</small></td>")
    body = "".join(f"<tr><td>{nm}</td>" + "".join(cell(m, n) for n in NS) + "</tr>" for m, nm in (("tw", "上市"), ("otc", "上櫃")))
    def dcell(n):
        a, b = r[f"tw{n}"], r[f"otc{n}"]
        return "<td>—</td>" if a is None or b is None else f"<td>{b - a:+.1f}</td>"
    df = "".join(dcell(n) for n in NS)
    body += f"<tr class=df><td>櫃−市</td>{df}</tr>"
    mod = _modal(rows, tx)
    return (CSS + f"<div class=mbk><div class=mbh><b>📊 上市櫃廣度 <small>站上均線比例・{r['d'][5:].replace('-', '/')}</small></b>"
            + ("<button type=button class=mbzb title='近 3 年加權 K 線 + 廣度'>🔍 放大</button>" if mod else "") + "</div>"
            f"<table class=mbt><tr><th></th>{hd}</tr>{body}</table><div class=mbr>{_read(rows)}</div>{_sig_html(rows, tx)}{_spark(rows)}"
            f"<small style='color:var(--mut);font-size:10px'>普通股(4 碼)收盤站上自己 20/60/200 日均線的比例;≥{HOT}% 過熱、≤{COLD}% 超賣。{note}</small></div>"
            + mod + (JS if mod else ""))
