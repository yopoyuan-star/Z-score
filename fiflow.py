"""外資台股累積買賣超訊號(取代原「外資大買中華電」):近 20 個交易日外資淨買超 ÷ 外資總成交額 → 歷史百分位。
外資大賣(前 10%)時亮燈:歷史上之後 60 日 73% 上漲、平均 +4.4%,一年後平均 +13.3%(比隨便一天好),是「恐慌接近低檔」參考;
外資大買反而沒有比較好(一年後平均 +5.9%,比隨便一天的 +12% 差)。資料來源 FinMind(三大法人市場合計、加權指數),
任何一段抓失敗都只顯示『暫無資料』,不影響頁面更新。"""
import json
import time
import urllib.request
import pandas as pd

API = "https://api.finmindtrade.com/api/v4/data?dataset={ds}{id}&start_date={st}"
START, STAT_FROM, WIN, GAP = "2005-01-01", "2006-01-01", 20, 20
HORIZONS = (20, 60, 120, 250)
UP, DOWN = "#d9534f", "#2e9e5b"


def _get(ds, sid="", st=START, retries=2):
    for k in range(retries + 1):
        try:
            url = API.format(ds=ds, id=f"&data_id={sid}" if sid else "", st=st)
            js = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60))
            if js.get("status") == 200 and js.get("data"):
                return pd.DataFrame(js["data"])
        except Exception as e:
            print("FinMind 抓取失敗", ds, sid, e)
        time.sleep(3 * (k + 1))
    return None


def fetch():
    """回傳 DataFrame(index=日期):net20=20 日累積淨買超(億)、ratio=net20÷20 日外資總成交額、close=加權指數;失敗回傳 None"""
    inv, tx = _get("TaiwanStockTotalInstitutionalInvestors"), _get("TaiwanStockPrice", "TAIEX")
    if inv is None or tx is None:
        return None
    f = inv[inv["name"] == "Foreign_Investor"].set_index("date")
    t = tx.set_index("date")["close"].astype(float)
    d = pd.DataFrame({"buy": f["buy"].astype(float), "sell": f["sell"].astype(float)}).join(t.rename("close"), how="inner")
    d.index = pd.to_datetime(d.index)
    d = d.sort_index()
    net, gro = (d.buy - d.sell) / 1e8, (d.buy + d.sell) / 1e8
    d["net20"] = net.rolling(WIN).sum()
    d["ratio"] = d["net20"] / gro.rolling(WIN).sum()
    return d.dropna(subset=["ratio"])[["net20", "ratio", "close"]]


def events(d, cond):
    s = d[d.index >= STAT_FROM]
    out, last = [], -10 ** 9
    for i, (dt, ok) in enumerate(cond(s).items()):
        if ok:
            if i - last > GAP:
                out.append(dt)
            last = i
    return out


def fwd_stats(t, dates):
    pos = {d: i for i, d in enumerate(t.index)}
    row = []
    for h in HORIZONS:
        v = [t.iloc[pos[d] + h] / t.loc[d] - 1 for d in dates if d in pos and pos[d] + h < len(t)]
        row.append((sum(x > 0 for x in v) / len(v), sum(v) / len(v)) if v else None)
    return row


def bars_svg(d, q, ev, days=250, W=640, H=180):
    """近 days 日:外資 20 日累積買賣超(億)直條 + 大買/大賣門檻虛線 + 加權指數 + 大賣訊號點"""
    s = d.iloc[-days:]
    v, tx, n = s["net20"], s["close"], len(s)
    gro = s["net20"] / s["ratio"]                       # 20 日外資總成交額 → 把比率門檻換算成當下金額
    L, R, T, B = 40, 44, 20, 20
    pw, ph = W - L - R, H - T - B
    th = {k: float(gro.iloc[-1]) * q[k] for k in q}
    lo = min(float(v.min()), th["s10"]) * 1.08
    hi = max(float(v.max()), th["b10"]) * 1.08
    y = lambda x: T + (hi - x) / ((hi - lo) or 1) * ph
    bw = pw / n
    o = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='max-width:{W}px;display:block;margin-top:4px' font-size='10'>"]
    for k, lab, c, dy in (("b10", "大買10%", UP, -2), ("s10", "大賣10%", DOWN, -2), ("s05", "大賣5%", DOWN, 9)):
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(th[k]):.1f}' y2='{y(th[k]):.1f}' stroke='{c}' stroke-dasharray='4 3'/>"
                 f"<text x='{L + pw + 2}' y='{y(th[k]) + dy:.1f}' fill='{c}'>{lab}</text>")
    o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='#999' stroke-width='.8'/>")
    for i, x in enumerate(v.values):
        y0, y1 = y(max(x, 0)), y(min(x, 0))
        o.append(f"<rect x='{L + i * bw:.2f}' y='{y0:.1f}' width='{max(bw * .8, .6):.2f}' height='{max(y1 - y0, .5):.1f}' fill='{UP if x >= 0 else DOWN}' opacity='.8'/>")
    for x in (float(v.max()), 0.0, float(v.min())):
        o.append(f"<text x='{L - 3}' y='{y(x) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{x:,.0f}</text>")
    tl, thh = float(tx.min()), float(tx.max())
    ty = lambda x: T + (thh - x) / ((thh - tl) or 1) * ph
    o.append("<polyline points='" + " ".join(f"{L + (i + .4) * bw:.1f},{ty(x):.1f}" for i, x in enumerate(tx.values))
             + "' fill='none' stroke='#1565c0' stroke-width='1.3'/>")
    o.append(f"<text x='{W - 2}' y='{T + 8}' text-anchor='end' fill='#1565c0'>{thh:,.0f}</text><text x='{W - 2}' y='{T + ph}' text-anchor='end' fill='#1565c0'>{tl:,.0f}</text>")
    pos = {dt: i for i, dt in enumerate(s.index)}
    for dt in ev:
        if dt in pos:
            i = pos[dt]
            o.append(f"<circle cx='{L + (i + .4) * bw:.1f}' cy='{ty(float(tx.iloc[i])):.1f}' r='3.5' fill='#ff9800' stroke='#fff'><title>外資大賣訊號 {dt:%Y/%m/%d}</title></circle>")
    for i in (0, n // 2, n - 1):
        o.append(f"<text x='{L + i * bw:.1f}' y='{H - 5}' text-anchor='{'start' if i == 0 else 'end' if i == n - 1 else 'middle'}' fill='var(--mut)'>{s.index[i]:%y/%m/%d}</text>")
    o.append(f"<text x='{L}' y='11' fill='var(--mut)'>外資 20 日累積買賣超(億,紅買綠賣;門檻依比率換算)</text>"
             f"<text x='{L + pw}' y='11' text-anchor='end' fill='#1565c0'>━ 加權指數 <tspan fill='#ff9800'>●</tspan> 大賣訊號</text></svg>")
    return "".join(o)


def html(data=None):
    """回傳 (燈號狀態 on/wait/off, 內容 html);外框與燈號由 build.py 套用"""
    d = data if data is not None else fetch()
    head = "<b>🌏 外資台股累積買賣超</b> "
    if d is None or len(d) < 300:
        return "off", head + "暫無資料(FinMind 抓取失敗)"
    h = d[d.index >= STAT_FROM]["ratio"]
    q = {"b05": float(h.quantile(.95)), "b10": float(h.quantile(.90)), "s20": float(h.quantile(.20)),
         "s10": float(h.quantile(.10)), "s05": float(h.quantile(.05))}
    r, amt, d0 = float(d["ratio"].iloc[-1]), float(d["net20"].iloc[-1]), d.index[-1]
    pct = float((h <= r).mean())
    st = "on" if r <= q["s10"] else "wait" if r <= q["s20"] else "off"
    t = d["close"]
    rows, ev_s = [], []
    base = list(t.index[t.index >= STAT_FROM])
    for lab, cond, cls in (("大賣 前10%", lambda s: s.ratio <= q["s10"], "g"), ("大賣 前5%", lambda s: s.ratio <= q["s05"], "g"),
                           ("大買 前10%", lambda s: s.ratio >= q["b10"], ""), ("大買 前5%", lambda s: s.ratio >= q["b05"], ""),
                           ("隨便一天", None, "")):
        ds = events(d, cond) if cond else base
        if lab == "大賣 前10%":
            ev_s = ds
        cells = "".join(f"<td>{x[0]:.0%}/{x[1]:+.1%}</td>" if x else "<td>—</td>" for x in fwd_stats(t, ds))
        rows.append(f"<tr{' class=g' if cls else ''}><td>{lab}</td><td>{len(ds) if cond else '—'}</td>{cells}</tr>")
    pos = {dt: i for i, dt in enumerate(t.index)}
    recent = []
    for dt in ev_s[-5:][::-1]:
        i = pos[dt]
        recent.append(f"{dt:%Y/%m/%d}(" + (f"{t.iloc[i + 60] / t.loc[dt] - 1:+.1%}" if i + 60 < len(t) else "進行中") + ")")
    state = ("🟠 外資大賣(前 10%):恐慌接近低檔,照規則 ② 分批,不要追殺" if st == "on" else
             "🟡 外資賣超偏多(前 20%)" if st == "wait" else
             "⚠ 外資大買(前 10%):歷史上之後報酬反而低於平常,不要追高" if r >= q["b10"] else "中性")
    col = UP if amt >= 0 else DOWN
    return st, (head
                + f"近 20 日外資淨{'買' if amt >= 0 else '賣'}超 <b style='color:{col}'>{abs(amt):,.0f} 億</b>({d0:%m/%d})"
                f"・占外資成交 {r:+.1%}・歷史百分位 {pct:.0%}<br><small>{state}</small>"
                + bars_svg(d, q, ev_s)
                + "<table class=l20t style='max-width:640px'><tr><th>條件<small>勝率/平均</small></th><th>次</th>"
                + "".join(f"<th>{'1年' if x == 250 else f'{x}日'}</th>" for x in HORIZONS) + "</tr>" + "".join(rows) + "</table>"
                + f"<small>最近大賣訊號(60 日後):{'、'.join(recent) or '—'}。2006 起每日重算;以「淨買超÷外資總成交額」比較不同年代;"
                "外資大賣後長期反而較好、大買後反而較差,適合當輔助參考,不計入落底燈數。</small>")
