"""熱門 ETF 籌碼(近 1 個月):0050 / 00631L / 00685L / 00632R,每檔一張每日買賣超柱狀圖。
- 主力買賣超:鉅亨網「主力券商」= 每天買賣超前 10 大券商(整家券商合併)買超合計 − 賣超合計(張);
  鉅亨缺資料的日子(例如 00631L 的歷史)用 Yahoo「主力進出」(前 15 大分點)補,圖上淡色
- 三大法人買賣超:證交所 T86(外資含外資自營商 / 投信 / 自營商,股 → 張)
- 收盤價:Yahoo chart
資料累積在 data/etf_chip.csv(最多留 120 天);任何一段抓失敗都改用快取,完全沒資料才顯示『暫無資料』。"""
import csv
import html as _h
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
ETFS = [("0050", "元大台灣50"), ("00631L", "元大台灣50正2"), ("00685L", "群益臺灣加權正2"), ("00632R", "元大台灣50反1")]
CSV = os.path.join("data", "etf_chip.csv")
FIELDS = ["date", "code", "px", "fi", "it", "dl", "inst", "main", "mbuy", "msell", "tb", "ts", "cmain", "cbuy", "csell", "ctb", "cts"]
CN_HIST = "https://marketinfo.api.cnyes.com/mi/api/v1/chipsObserve/10mainForce/TWS:{c}:STOCK"          # 近 ~42 個交易日,每天前 10 大券商淨買賣超
CN_DAY = "https://marketinfo.api.cnyes.com/mi/api/v1/chipsObserve/daily10mainForce/TWS:{c}:STOCK"       # 最新一天的前 10 大買超/賣超券商
YH_BROKER = "https://tw.stock.yahoo.com/_td-stock/api/resource/StockServices.brokerTrades;limit={n};sortBy=-date;symbol={c}.TW"
YH_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{c}.TW?range=3mo&interval=1d"
T86 = "https://www.twse.com.tw/rwd/zh/fund/T86?date={d}&selectType=ALL&response=json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json,text/plain,*/*", "Accept-Language": "zh-TW,zh;q=0.9"}
UP, DOWN = "#d9534f", "#2e9e5b"                 # 台股慣例:買超紅、賣超綠
C_FI, C_IT, C_DL = "#4e79a7", "#f28e2b", "#9c9c9c"
NDAYS = 22                                      # 圖上顯示的交易日數(約 1 個月)


def _get(url, ref=None, timeout=25):
    hd = dict(UA)
    if ref:
        hd["Referer"] = ref
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hd), timeout=timeout).read().decode("utf-8", "ignore"))


def _n(x):
    try:
        return float(str(x).replace(",", "").strip())
    except Exception:
        return None


# ---------- 快取 ----------
def load():
    rows = {}
    if os.path.exists(CSV):
        with open(CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[(r["date"], r["code"])] = {k: r.get(k, "") or "" for k in FIELDS}
    return rows


def save(rows):
    os.makedirs("data", exist_ok=True)
    cut = (datetime.now(TPE) - timedelta(days=120)).strftime("%Y%m%d")
    with open(CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for k in sorted(rows):
            if k[0] >= cut:
                w.writerow({x: rows[k].get(x, "") for x in FIELDS})


def _row(rows, d, c):
    return rows.setdefault((d, c), {k: "" for k in FIELDS} | {"date": d, "code": c})


# ---------- 抓資料 ----------
def fetch_main(rows, n=30):
    """Yahoo 主力進出:一次回傳近 n 個交易日"""
    ok = 0
    for c, _ in ETFS:
        for k in range(2):
            try:
                js = _get(YH_BROKER.format(n=n, c=c), ref=f"https://tw.stock.yahoo.com/quote/{c}.TW/broker-trading")
                for x in js.get("list") or []:
                    d = str(x.get("date", ""))[:10].replace("-", "")
                    if len(d) != 8 or x.get("totalDifferenceVolK") is None:
                        continue
                    r = _row(rows, d, c)
                    r["main"], r["mbuy"], r["msell"] = str(x["totalDifferenceVolK"]), str(x.get("totalOverbuyVolK", "")), str(x.get("totalOversellVolK", ""))
                    r["tb"] = "|".join(f"{b['name']}:{b['volume']}" for b in (x.get("buyerRankList") or [])[:3])
                    r["ts"] = "|".join(f"{b['name']}:{b['volume']}" for b in (x.get("sellerRankList") or [])[:3])
                ok += 1
                break
            except Exception as e:
                print("主力進出抓取失敗", c, e)
                time.sleep(3)
        time.sleep(1)
    return ok


def fetch_cnyes(rows):
    """鉅亨網主力券商:歷史(每天前 10 大券商淨買賣超)+ 最新一天的前 10 大明細(買超/賣超合計與前 3 名)"""
    ok = 0
    for c, _ in ETFS:
        try:
            js = _get(CN_HIST.format(c=c), ref=f"https://www.cnyes.com/twstock/{c}/chip/mainforce")
            d = (js.get("data") or [None])[0]
            if d:
                for t, v in zip(d.get("timeCharting") or [], d.get("volumeCharting") or []):
                    if v is None:
                        continue
                    _row(rows, datetime.fromtimestamp(int(t), TPE).strftime("%Y%m%d"), c)["cmain"] = str(int(v))
                ok += 1
        except Exception as e:
            print("鉅亨主力歷史抓取失敗", c, e)
        time.sleep(1)
        try:
            js = _get(CN_DAY.format(c=c), ref=f"https://www.cnyes.com/twstock/{c}/chip/mainforce")
            dd = js.get("data") or {}
            B, S = dd.get("netBuyTop") or [], dd.get("netSellTop") or []
            if B or S:
                day = str((B or S)[0].get("date", ""))[:10].replace("-", "")
                if len(day) == 8:
                    r = _row(rows, day, c)
                    sb, ss = sum(x.get("netBuySellVol") or 0 for x in B), sum(x.get("netBuySellVol") or 0 for x in S)
                    r["cbuy"], r["csell"] = str(int(sb)), str(int(-ss))
                    if not r.get("cmain"):
                        r["cmain"] = str(int(sb + ss))
                    nm = lambda x: x.get("name") or "其他"
                    r["ctb"] = "|".join(f"{nm(x)}:{int(x.get('netBuySellVol') or 0)}" for x in B[:3])
                    r["cts"] = "|".join(f"{nm(x)}:{-int(x.get('netBuySellVol') or 0)}" for x in S[:3])
        except Exception as e:
            print("鉅亨主力明細抓取失敗", c, e)
        time.sleep(1)
    return ok


def fetch_inst(rows, max_req=26):
    """證交所 T86:只補快取裡缺的日子(第一次約 22 次請求,之後每天 1~2 次),每次間隔 3 秒以免被擋"""
    codes = [c for c, _ in ETFS]
    today = datetime.now(TPE)
    main_days = sorted({d for (d, c), r in rows.items() if r.get("main") or r.get("cmain")})[-(NDAYS + 2):]
    recent = [(today - timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 6) if (today - timedelta(days=i)).weekday() < 5]
    if len(main_days) < 5:                      # 主力資料抓不到時,改用最近 35 天的平日
        recent = [(today - timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 36) if (today - timedelta(days=i)).weekday() < 5]
    want = sorted(set(main_days) | set(recent), reverse=True)
    todo = [d for d in want if any(not (rows.get((d, c)) or {}).get("inst") for c in codes)]
    for i, d in enumerate(todo[:max_req]):
        if i:
            time.sleep(3)
        try:
            js = _get(T86.format(d=d), timeout=30)
        except Exception as e:
            print("T86 抓取失敗", d, e)
            time.sleep(5)
            continue
        if js.get("stat") != "OK" or not js.get("data"):
            continue                             # 假日或當天還沒公布
        for x in js["data"]:
            c = str(x[0]).strip()
            if c not in codes:
                continue
            v = [_n(x[j]) or 0.0 for j in (4, 7, 10, 11, 18)]
            r = _row(rows, d, c)
            r["fi"], r["it"], r["dl"], r["inst"] = (str(round((v[0] + v[1]) / 1000)), str(round(v[2] / 1000)),
                                                    str(round(v[3] / 1000)), str(round(v[4] / 1000)))


def fetch_px(rows):
    for c, _ in ETFS:
        try:
            r = _get(YH_CHART.format(c=c))["chart"]["result"][0]
            for t, p in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
                if p is None:
                    continue
                d = datetime.fromtimestamp(t, TPE).strftime("%Y%m%d")
                if (d, c) in rows:
                    rows[(d, c)]["px"] = f"{p:.2f}"
        except Exception as e:
            print("ETF 收盤價抓取失敗", c, e)


def update():
    rows = load()
    try:
        fetch_cnyes(rows)
    except Exception as e:
        print("鉅亨主力失敗", e)
    try:
        fetch_main(rows)                         # Yahoo:鉅亨缺資料時備用
    except Exception as e:
        print("主力進出失敗", e)
    try:
        fetch_inst(rows)
    except Exception as e:
        print("T86 失敗", e)
    try:
        fetch_px(rows)
    except Exception as e:
        print("ETF 收盤價失敗", e)
    try:
        save(rows)
    except Exception as e:
        print("ETF 籌碼存檔失敗", e)
    return rows


# ---------- 畫圖 ----------
def _fmt(v, unit=True):
    """張數:≥1 萬用『萬』"""
    a = abs(v)
    s = f"{v / 1e4:+.1f}萬" if a >= 1e4 else f"{v:+,.0f}"
    return s + ("張" if unit else "")


def _col(v):
    return UP if v > 0 else DOWN if v < 0 else "#888"


def _hv(x0, x1, w, labels):
    return ' data-hv="' + _h.escape(json.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": ""}, ensure_ascii=False)) + '"'


def _brk(s):
    out = []
    for t in (s or "").split("|"):
        if ":" in t:
            nm, v = t.rsplit(":", 1)
            out.append(f"{nm} {_fmt(float(v), False).lstrip('+')}")
    return "、".join(out)


def chart(days, series, px, labels, W=520, H=170, fs=11, dim=None):
    """series: [(顏色, 值list)…] 依序堆疊(正值往上、負值往下);只有一組時依正負上紅/綠色。px: 收盤價 list(右軸藍線)"""
    n = len(days)
    L, R, T, B = 2, 52, 8, 16
    pw, ph = W - L - R, H - T - B
    tot = [sum(s[1][i] for s in series) for i in range(n)]
    pos = [sum(max(s[1][i], 0) for s in series) for i in range(n)]
    neg = [sum(min(s[1][i], 0) for s in series) for i in range(n)]
    hi, lo = max(pos + [0]), min(neg + [0])
    pad = (hi - lo) * .06 or 1
    hi, lo = hi + pad, lo - pad
    y = lambda v: T + (hi - v) / (hi - lo) * ph
    bw = pw / n
    o = [f"<svg{_hv(L + bw / 2, L + (n - .5) * bw, W, labels)} viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='{fs}'>",
         f"<line x1='{L}' x2='{L + pw}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='#bbb' stroke-width='.8'/>"]
    single = len(series) == 1
    for i in range(n):
        up, dn = 0.0, 0.0
        for colr, vals in series:
            v = vals[i]
            if not v:
                continue
            c = _col(v) if single else colr
            if v > 0:
                y0, y1 = y(up + v), y(up); up += v
            else:
                y0, y1 = y(dn), y(dn + v); dn += v
            op = " opacity='.4'" if dim and dim[i] else ""
            o.append(f"<rect x='{L + i * bw + bw * .14:.2f}' y='{y0:.1f}' width='{bw * .72:.2f}' height='{max(y1 - y0, .5):.1f}' fill='{c}'{op}/>")
        if not single:                          # 合計:黑色短橫線
            o.append(f"<line x1='{L + i * bw + bw * .04:.2f}' x2='{L + (i + 1) * bw - bw * .04:.2f}' y1='{y(tot[i]):.1f}' y2='{y(tot[i]):.1f}' stroke='#222' stroke-width='2'/>")
    pv = [(i, p) for i, p in enumerate(px) if p]
    if len(pv) > 2:
        pl, phh = min(p for _, p in pv), max(p for _, p in pv)
        rg = (phh - pl) or 1
        py = lambda v: T + 6 + (phh - v) / rg * (ph - 12)
        o.append("<polyline points='" + " ".join(f"{L + (i + .5) * bw:.1f},{py(p):.1f}" for i, p in pv)
                 + "' fill='none' stroke='#1565c0' stroke-width='1.6' opacity='.8'/>")
        i_, p_ = pv[-1]
        o.append(f"<circle cx='{L + (i_ + .5) * bw:.1f}' cy='{py(p_):.1f}' r='2.8' fill='#1565c0'/>")
    for v in (hi - pad, lo + pad):
        if abs(v) > 0:
            o.append(f"<text x='{W - R + 4}' y='{y(v) + 4:.1f}' fill='#999'>{_fmt(v, False)}</text>")
    o.append(f"<text x='{W - R + 4}' y='{y(0) + 4:.1f}' fill='#bbb'>0</text>")
    for k in (0, n // 4, n // 2, 3 * n // 4, n - 1):
        anc = "start" if k == 0 else "end" if k == n - 1 else "middle"
        xx = L if k == 0 else L + pw if k == n - 1 else L + (k + .5) * bw
        o.append(f"<text x='{xx:.1f}' y='{H - 2}' text-anchor='{anc}' fill='#999'>{days[k][4:6]}/{days[k][6:]}</text>")
    o.append("</svg>")
    return "".join(o)


def mini(vals, W=74, H=20):
    """簡表用迷你柱狀圖(主力,紅買綠賣)"""
    v = [x or 0 for x in vals]
    m = max(abs(x) for x in v) or 1
    bw = W / len(v)
    z = H / 2
    o = [f"<svg viewBox='0 0 {W} {H}' width='{W}' height='{H}' style='display:block'><line x1='0' x2='{W}' y1='{z}' y2='{z}' stroke='#ccc' stroke-width='.6'/>"]
    for i, x in enumerate(v):
        if x:
            h = abs(x) / m * (z - 1)
            o.append(f"<rect x='{i * bw + bw * .15:.2f}' y='{z - h if x > 0 else z:.2f}' width='{bw * .7:.2f}' height='{max(h, .4):.2f}' fill='{_col(x)}'/>")
    return "".join(o) + "</svg>"


def _sum(vals, k):
    v = [x for x in vals[-k:] if x is not None]
    return sum(v) if v else None


def _streak(vals):
    v = [x for x in vals if x is not None]
    if not v or v[-1] == 0:
        return ""
    s, k = (1 if v[-1] > 0 else -1), 0
    for x in reversed(v):
        if x * s > 0:
            k += 1
        else:
            break
    return f"連{k}日{'買' if s > 0 else '賣'}" if k >= 2 else ""


def _data(rows, code):
    days = sorted(d for (d, c), r in rows.items() if c == code and (r.get("main") or r.get("cmain") or r.get("inst")))[-NDAYS:]
    R_ = [rows[(d, code)] for d in days]
    f = lambda r, k: _n(r.get(k)) if r.get(k) not in ("", None) else None
    main = [f(r, "cmain") if r.get("cmain") not in ("", None) else f(r, "main") for r in R_]      # 鉅亨優先,沒有才用 Yahoo
    return days, R_, f, main, [f(r, "inst") for r in R_], [f(r, "px") for r in R_]


def _b(v):
    return "<td>–</td>" if v is None else f"<td style='color:{_col(v)}'>{_fmt(v, False)}</td>"


def row_html(rows, code, name):
    """簡表一列:代號 | 主力 5日 / 近N日 | 法人 5日 / 近N日 | 主力迷你圖"""
    days, R_, f, main, inst, px = _data(rows, code)
    if len(days) < 3:
        return f"<tr><td><b>{code}</b></td><td colspan=5 style='text-align:left;color:var(--mut)'>暫無資料</td></tr>"
    st = _streak(main)
    mix = any(r.get("cmain") in ("", None) and r.get("main") not in ("", None) for r in R_)
    tip = _h.escape(f"{name}  主力{st or ''}" + (";*部分日子鉅亨無資料,用 Yahoo 前 15 大分點補" if mix else ""))
    return (f"<tr title='{tip}'><td><b>{code}</b>{'<sup style=\'color:var(--mut)\'>*</sup>' if mix else ''}</td>{_b(_sum(main, 5))}{_b(_sum(main, len(main)))}{_b(_sum(inst, 5))}{_b(_sum(inst, len(inst)))}"
            f"<td class=ecsp>{mini(main)}</td></tr>")


def etf_html(rows, code, name):
    days, R_, f, main, inst, px = _data(rows, code)
    if len(days) < 3:
        return f"<div class=ecr><b>{code}</b> {name}<small>暫無資料</small></div>"
    lab_m, lab_i = [], []
    for i, (d, r) in enumerate(zip(days, R_)):
        h = f"{d[:4]}/{d[4:6]}/{d[6:]}"
        if px[i]:
            pp = next((px[j] for j in range(i - 1, -1, -1) if px[j]), None)
            h += f"  收盤 {px[i]:,.2f}" + (f"({px[i] / pp - 1:+.1%})" if pp else "")
        m = main[i]
        if r.get("cmain") not in ("", None):
            lab_m.append(h + "\n主力 " + _fmt(m) + (f"(前10買 {_n(r['cbuy']):,.0f} / 賣 {_n(r['csell']):,.0f})" if r.get("cbuy") else "")
                         + ("\n買超:" + _brk(r.get("ctb")) if r.get("ctb") else "") + ("\n賣超:" + _brk(r.get("cts")) if r.get("cts") else ""))
        elif m is not None:
            lab_m.append(h + "\n主力 " + _fmt(m) + "(Yahoo 前15大分點,鉅亨無資料)"
                         + ("\n買超:" + _brk(r.get("tb")) if r.get("tb") else "") + ("\n賣超:" + _brk(r.get("ts")) if r.get("ts") else ""))
        else:
            lab_m.append(h + "\n主力 暫無資料")
        lab_i.append(h + (f"\n三大法人 {_fmt(inst[i])}\n外資 {_fmt(f(r, 'fi') or 0)}・投信 {_fmt(f(r, 'it') or 0)}・自營 {_fmt(f(r, 'dl') or 0)}"
                          if inst[i] is not None else "\n三大法人 暫無資料"))
    sv_m = chart(days, [("", [v or 0 for v in main])], px, lab_m, dim=[r.get("cmain") in ("", None) for r in R_])
    sv_i = chart(days, [(C_FI, [f(r, "fi") or 0 for r in R_]), (C_IT, [f(r, "it") or 0 for r in R_]), (C_DL, [f(r, "dl") or 0 for r in R_])], px, lab_i)

    def stat(vals, nm):
        a, b = _sum(vals, 5), _sum(vals, len(vals))
        if a is None:
            return f"{nm} 暫無資料"
        st = _streak(vals)
        return (f"{nm} 5日 <b style='color:{_col(a)}'>{_fmt(a, False)}</b>・近{len(vals)}日 <b style='color:{_col(b)}'>{_fmt(b, False)}</b>"
                + (f"・<b style='color:{_col([v for v in vals if v is not None][-1])}'>{st}</b>" if st else ""))
    pl = next((p for p in reversed(px) if p), None)
    p0 = next((p for p in px if p), None)
    head = (f"<div class=emt><span><b>{code}</b> {name}</span><em>" + (f"{pl:,.2f}" if pl else "")
            + (f" <small style='display:inline;color:{_col(pl - p0)}'>{pl / p0 - 1:+.1%}</small>" if pl and p0 else "") + "</em></div>")
    return (f"<div class=ecr>{head}<small class=ecm>{stat(main, '主力')}</small><small class=eci>{stat(inst, '法人')}</small>"
            f"<div class=ecm>{sv_m}</div><div class=eci>{sv_i}</div></div>")


CSS = (".ecb{border-color:#8e44ad}.ecb .pyh{justify-content:space-between}.ecb .pyh small{color:var(--mut);font-size:11px;font-weight:400}"
       ".ecbt{border:1.5px solid #8e44ad;color:#8e44ad;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}.ecbt:hover{background:#8e44ad;color:#fff}"
       ".ect{width:100%;border-collapse:collapse;font-size:11.5px;margin-top:2px}.ect th,.ect td{padding:1px 3px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}"
       ".ect th{font-size:10.5px;color:var(--mut);font-weight:600}.ect th.g{text-align:center;border-bottom:0;padding-bottom:0}.ect td:first-child,.ect th:first-child{text-align:left}"
       ".ect td{font-weight:700}.ect td.ecsp{padding:1px 0 1px 4px;width:74px}"
       "#ecm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
       "#ecm .ecbx{background:var(--bg);color:var(--fg);width:min(1240px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
       "#ecm .echd{display:flex;align-items:center;gap:8px;flex-wrap:wrap;position:sticky;top:-10px;background:var(--bg);padding:4px 0;z-index:5}#ecm .echd .ecx{margin-left:auto}"
       "#ecm .ecg{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(500px,100%),1fr));gap:6px 22px}"
       ".ecr{margin:4px 0 6px;position:relative}.ecr small{display:block;color:var(--mut);font-size:11.5px}"
       "#ecm.inst .ecm,#ecm:not(.inst) .eci{display:none}.ectg{display:inline-flex;border:1.5px solid #8e44ad;border-radius:6px;overflow:hidden}"
       ".ectg button{border:0;background:var(--bg);color:#8e44ad;font:inherit;font-size:12.5px;font-weight:700;padding:2px 10px;cursor:pointer}"
       "#ecm:not(.inst) .ectg button[data-k=m],#ecm.inst .ectg button[data-k=i]{background:#8e44ad;color:#fff}"
       ".eclg{font-size:11px;color:var(--mut)}.eclg i{display:inline-block;width:9px;height:9px;margin:0 2px 0 8px;vertical-align:-1px}")

JS = ("<script>(function(){if(window.ECinit)return;window.ECinit=1;"
      "function cls(){var m=document.getElementById('ecm');if(m)m.style.display='none'}"
      "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.ecbt:not(.ecx)');var m=document.getElementById('ecm');"
      "if(b){if(m&&m.parentNode!==document.body)document.body.appendChild(m);if(m){m.style.display='flex'}return}"
      "if(!m||m.style.display!=='flex')return;var t=e.target.closest&&e.target.closest('.ectg button');if(t){m.classList.toggle('inst',t.getAttribute('data-k')==='i');return}"
      "if(e.target===m||(e.target.closest&&e.target.closest('.ecx')))cls()});"
      "document.addEventListener('keydown',function(e){if(e.key==='Escape')cls()})})();</script>")


def html(rows=None):
    rows = rows if rows is not None else update()
    if not rows:
        return ("<div class='pyb ecb'><div class=pyh><b>🏦 ETF 籌碼買賣超</b></div>"
                "<small style='color:var(--mut)'>暫無資料(主力/法人資料都抓不到)</small></div>")
    last = max(d for d, _ in rows)
    n = len(sorted({d for d, _ in rows})[-NDAYS:])
    tbl = ("<table class=ect><tr><th></th><th class=g colspan=2>主力</th><th class=g colspan=2>三大法人</th><th></th></tr>"
           f"<tr><th>張</th><th>5日</th><th>{n}日</th><th>5日</th><th>{n}日</th><th style='text-align:center'>主力 {n}日</th></tr>"
           + "".join(row_html(rows, c, nm) for c, nm in ETFS) + "</table>")
    lg = (f"<span class='eclg ecm'><i style='background:{UP}'></i>買超 <i style='background:{DOWN}'></i>賣超 <i style='background:#1565c0;height:2px'></i>收盤</span>"
          f"<span class='eclg eci'><i style='background:{C_FI}'></i>外資 <i style='background:{C_IT}'></i>投信 <i style='background:{C_DL}'></i>自營商"
          f" <i style='background:#222;height:2px'></i>合計 <i style='background:#1565c0;height:2px'></i>收盤</span>")
    modal = (f"<div id=ecm><div class=ecbx><div class=echd><b style='font-size:16px'>🏦 ETF 籌碼買賣超(近 {n} 個交易日)</b>"
             "<span class=ectg><button data-k=m>主力</button><button data-k=i>三大法人</button></span>" + lg
             + "<button class='ecbt ecx'>✕</button></div><div class=ecg>" + "".join(etf_html(rows, c, nm) for c, nm in ETFS) + "</div>"
             "<small style='color:var(--mut);display:block;margin-top:6px;line-height:1.5'>單位:張。主力 = 每天買賣超前 10 大券商(整家券商合併計算)買超 − 賣超(鉅亨網);"
             "鉅亨缺資料的日子用 Yahoo 前 15 大分點補,長條為淡色(目前 00631L 的歷史即是);"
             "三大法人 = 外資 + 投信 + 自營商(證交所 T86;自營商含避險,正 2/反 1 的法人買賣多為造市避險)。"
             "盤後資料晚上才齊,當天沒有的會在下一次更新補上。滑鼠移到圖上(手機用手指點)看當天明細與前 3 大買賣超分點;按 ✕、空白處或 Esc 關閉。</small></div></div>")
    return (f"<style>{CSS}</style><div class='pyb ecb'><div class=pyh><b>🏦 ETF 籌碼買賣超</b><small>資料至 {last[4:6]}/{last[6:]}</small>"
            "<button class=ecbt>📊 全圖</button></div>" + tbl + modal + "</div>" + JS)


if __name__ == "__main__":
    print(html()[:500])
