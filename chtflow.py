"""外資買超中華電(2412)訊號:近 20 個交易日外資淨買超金額排在歷史前 10% / 前 5% → 亮燈,並每日重算累積統計。
資料來源 FinMind(三大法人買賣超、2412 收盤、加權指數);任何一段抓失敗都只顯示『暫無資料』,不影響頁面更新。
回測(2015~2026):前 10% 共 11 次,20 日後 91% 上漲、平均 +4.7%;前 5% 共 6 次,60 日後 100% 上漲、平均 +12.7%。
意義:外資躲進防禦股多半發生在急跌當中或剛跌完,之後台股反彈的機率比平常高(不是下跌訊號)。"""
import json
import time
import urllib.request
import pandas as pd

API = "https://api.finmindtrade.com/api/v4/data?dataset={ds}&data_id={id}&start_date={st}"
START, STAT_FROM, WIN, GAP = "2012-01-01", "2015-01-01", 20, 20
HORIZONS = (20, 60, 120)
UP, DOWN = "#d9534f", "#2e9e5b"


def _get(ds, sid, st=START, retries=2):
    for k in range(retries + 1):
        try:
            req = urllib.request.Request(API.format(ds=ds, id=sid, st=st), headers={"User-Agent": "Mozilla/5.0"})
            js = json.load(urllib.request.urlopen(req, timeout=40))
            if js.get("status") == 200 and js.get("data"):
                return pd.DataFrame(js["data"])
        except Exception as e:
            print("FinMind 抓取失敗", ds, sid, e)
        time.sleep(3 * (k + 1))
    return None


def fetch():
    """回傳 (外資 20 日買超億元 Series, 加權指數收盤 Series);失敗回傳 None"""
    inv, px, tx = _get("TaiwanStockInstitutionalInvestorsBuySell", "2412"), _get("TaiwanStockPrice", "2412"), _get("TaiwanStockPrice", "TAIEX")
    if inv is None or px is None or tx is None:
        return None
    p = px.set_index("date")["close"].astype(float)
    t = tx.set_index("date")["close"].astype(float)
    f = inv[inv["name"] == "Foreign_Investor"].set_index("date")
    net = ((f["buy"].astype(float) - f["sell"].astype(float)) * p.reindex(f.index) / 1e8).dropna()
    days = t.index.sort_values()
    net = net.reindex(days).fillna(0.0)
    r20 = net.rolling(WIN).sum().dropna()
    r20.index, t.index = pd.to_datetime(r20.index), pd.to_datetime(t.index)
    return r20, t.sort_index()


def events(r20, thr):
    """近 20 日買超 ≥ 門檻的第一天(兩次至少間隔 20 個交易日)"""
    s = r20[r20.index >= STAT_FROM]
    out, last = [], -10 ** 9
    for i, (d, v) in enumerate(s.items()):
        if v >= thr:
            if i - last > GAP:
                out.append(d)
            last = i
    return out


def fwd_stats(t, dates):
    pos = {d: i for i, d in enumerate(t.index)}
    row = []
    for h in HORIZONS:
        v = [t.iloc[pos[d] + h] / t.loc[d] - 1 for d in dates if d in pos and pos[d] + h < len(t)]
        row.append((sum(x > 0 for x in v) / len(v), sum(v) / len(v), len(v)) if v else None)
    dd = [t.iloc[pos[d]:pos[d] + 61].min() / t.loc[d] - 1 for d in dates if d in pos]
    return row, (sum(dd) / len(dd) if dd else None)


def bars_svg(r20, t, q90, q95, ev, days=250, W=640, H=180):
    """近 days 個交易日:外資 20 日累積買超(紅=買超、綠=賣超)直條 + 前10%/前5% 門檻虛線 + 加權指數折線 + 訊號點"""
    s = r20.iloc[-days:]
    tx = t.reindex(s.index).ffill()
    n = len(s)
    L, R, T, B = 34, 40, 20, 20
    pw, ph = W - L - R, H - T - B
    lo, hi = min(0.0, float(s.min())), max(float(s.max()), q95) * 1.05
    lo *= 1.05
    y = lambda v: T + (hi - v) / (hi - lo) * ph
    bw = pw / n
    out = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='max-width:{W}px;display:block;margin-top:4px' font-size='10'>"]
    for v in (q90, q95):
        out.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='#d9534f' stroke-dasharray='4 3' stroke-width='1'/>")
    out.append(f"<text x='{L + pw + 2}' y='{y(q95) - 2:.1f}' fill='#d9534f'>前5%</text><text x='{L + pw + 2}' y='{y(q90) + 9:.1f}' fill='#d9534f'>前10%</text>")
    out.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='#999' stroke-width='.8'/>")
    for i, v in enumerate(s.values):
        x0, y0, y1 = L + i * bw, y(max(v, 0)), y(min(v, 0))
        out.append(f"<rect x='{x0:.2f}' y='{y0:.1f}' width='{max(bw * .8, .6):.2f}' height='{max(y1 - y0, .5):.1f}' fill='{UP if v >= 0 else DOWN}' opacity='.8'/>")
    for v in (hi / 1.05, 0, lo / 1.05 if lo < 0 else None):
        if v is not None:
            out.append(f"<text x='{L - 3}' y='{y(v) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{v:,.0f}</text>")
    tl, th = float(tx.min()), float(tx.max())
    ty = lambda v: T + (th - v) / ((th - tl) or 1) * ph
    pts = " ".join(f"{L + (i + .4) * bw:.1f},{ty(v):.1f}" for i, v in enumerate(tx.values))
    out.append(f"<polyline points='{pts}' fill='none' stroke='#1565c0' stroke-width='1.3'/>")
    out.append(f"<text x='{W - 2}' y='{T + 8}' text-anchor='end' fill='#1565c0'>{th:,.0f}</text><text x='{W - 2}' y='{T + ph}' text-anchor='end' fill='#1565c0'>{tl:,.0f}</text>")
    pos = {d: i for i, d in enumerate(s.index)}
    for d in ev:
        if d in pos:
            i = pos[d]
            out.append(f"<circle cx='{L + (i + .4) * bw:.1f}' cy='{ty(float(tx.iloc[i])):.1f}' r='3.5' fill='#ff9800' stroke='#fff'><title>訊號 {d:%Y/%m/%d}</title></circle>")
    for i in (0, n // 2, n - 1):
        out.append(f"<text x='{L + i * bw:.1f}' y='{H - 5}' text-anchor='{'start' if i == 0 else 'end' if i == n - 1 else 'middle'}' fill='var(--mut)'>{s.index[i]:%y/%m/%d}</text>")
    out.append(f"<text x='{L}' y='11' fill='var(--mut)'>外資 20 日累積買超(億,紅買綠賣)</text><text x='{L + pw}' y='11' text-anchor='end' fill='#1565c0'>━ 加權指數 <tspan fill='#ff9800'>●</tspan> 前10%訊號</text></svg>")
    return "".join(out)


def html(data=None):
    """回傳 (燈號狀態 on/wait/off, 內容 html);外框與燈號由 build.py 套用"""
    data = data if data is not None else fetch()
    head = "<b>🏦 外資大買中華電</b> "
    if data is None:
        return "off", head + "暫無資料(FinMind 抓取失敗)"
    r20, t = data
    hist = r20[r20.index >= STAT_FROM]
    q90, q95 = float(hist.quantile(0.90)), float(hist.quantile(0.95))
    now, d0 = float(r20.iloc[-1]), r20.index[-1]
    pct = float((hist <= now).mean())
    on = now >= q90
    st = "on" if on else "wait" if now >= float(hist.quantile(0.80)) else "off"
    col = UP if now >= 0 else DOWN
    base = [t.index[i] for i in range(len(t)) if t.index[i] >= pd.Timestamp(STAT_FROM)]
    rows, ev10 = [], []
    for lab, thr in (("前 10%", q90), ("前 5%", q95), ("隨便一天", None)):
        ds = events(r20, thr) if thr is not None else base
        sts, dd = fwd_stats(t, ds)
        cells = "".join(f"<td>{x[0]:.0%}/{x[1]:+.1%}</td>" if x else "<td>—</td>" for x in sts)
        rows.append(f"<tr{' class=g' if lab != '隨便一天' else ''}><td>{lab}</td><td>{len(ds) if thr is not None else '—'}</td>{cells}"
                    f"<td>{dd:+.1%}</td></tr>" if dd is not None else "")
        if thr == q90:
            ev10 = ds
    recent = []
    pos = {d: i for i, d in enumerate(t.index)}
    for d in ev10[-5:][::-1]:
        i = pos.get(d)
        r60 = f"{t.iloc[i + 60] / t.loc[d] - 1:+.1%}" if i is not None and i + 60 < len(t) else "進行中"
        recent.append(f"{d:%Y/%m/%d}({r60})")
    state = ("🔴 前 5%:強訊號,歷史上 60 日後 100% 上漲" if now >= q95 else
             "🟠 前 10%:訊號成立,外資躲進防禦股,台股常接近低檔" if on else
             f"未達門檻(還差 {q90 - now:,.1f} 億)")
    return st, (head
            + f"近 20 日外資淨買超 <b style='color:{col}'>{now:+,.1f} 億</b>({d0:%m/%d})・歷史百分位 {pct:.0%}"
            f"・門檻 前10% {q90:+,.1f} 億/前5% {q95:+,.1f} 億<br><small>{state}</small>"
            + bars_svg(r20, t, q90, q95, ev10) +
            "<table class=l20t style='max-width:640px'><tr><th>條件<small>勝率/平均</small></th><th>次</th>"
            + "".join(f"<th>{h}日</th>" for h in HORIZONS) + "<th title='60 日內平均最深跌幅'>最深</th></tr>" + "".join(rows) + "</table>"
            + f"<small>最近訊號(60 日後):{'、'.join(recent) or '—'}。2015 起每日重算;外資大買中華電多在急跌中或剛跌完,是『接近低檔』參考,不是下跌訊號;不計入落底燈數。</small>")


def summary(data):
    """LINE 用一行文字"""
    if data is None:
        return None
    r20, _ = data
    hist = r20[r20.index >= STAT_FROM]
    now, q90 = float(r20.iloc[-1]), float(hist.quantile(0.90))
    return f"外資 20 日買超中華電 {now:+,.1f} 億" + ("(前 10% 訊號成立)" if now >= q90 else "")
