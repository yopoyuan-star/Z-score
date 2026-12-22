"""熱門 ETF 籌碼(近 1 個月):0050 / 00631L / 00685L / 00632R,每檔一張每日買賣超柱狀圖。
- 主力買賣超:鉅亨網「主力券商」= 每天買賣超前 10 大券商(整家券商合併)買超合計 − 賣超合計(張);
  鉅亨缺資料的日子(例如 00631L 的歷史)用 Yahoo「主力進出」(前 15 大分點)補,圖上淡色
- 三大法人買賣超:證交所 T86(外資含外資自營商 / 投信 / 自營商,股 → 張)
- 收盤價:Yahoo chart
- 淨值/申購贖回:證交所 ETF 即時預估淨值(mis all_etf.txt),每天存到 data/etf_nav.csv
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
    try:
        fetch_px_mis(rows)
    except Exception as e:
        print("ETF 收盤價(證交所備援)失敗", e)


def fetch_px_mis(rows):
    """Yahoo 偶爾缺最後一天(2026-12-21 曾整天空白)→ 用證交所即時行情補:y = 前一交易日收盤、z = 今天(收盤後才用)"""
    miss = {c for (d, c), r in rows.items() if not r.get("px")}
    if not miss:
        return
    msgs = []
    for c0, _ in ETFS:                                            # 代號要保留大寫(00631L);一檔一檔問,一檔失敗不影響其他
        if c0 not in miss: continue
        try:
            js = _get(f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_{c0}.tw&json=1&delay=0", ref="https://mis.twse.com.tw/stock/index.jsp")
            msgs += js.get("msgArray") or []
        except Exception as e:
            print("ETF 收盤價(證交所備援)失敗", c0, e)
        time.sleep(1)
    now = datetime.now(TPE)
    for q in msgs:
        c, d = str(q.get("c", "")).upper(), str(q.get("d", ""))
        if c not in miss or len(d) != 8:
            continue
        y, z = _n(q.get("y")), _n(q.get("z"))
        prev = sorted(dd for (dd, cc) in rows if cc == c and dd < d)
        if y and prev and not rows[(prev[-1], c)].get("px"):
            rows[(prev[-1], c)]["px"] = f"{y:.2f}"; print("ETF 收盤價補上", prev[-1], c, y)
        if z and (d, c) in rows and not rows[(d, c)].get("px") and (d < now.strftime("%Y%m%d") or now.hour * 60 + now.minute >= 14 * 60):
            rows[(d, c)]["px"] = f"{z:.2f}"; print("ETF 收盤價補上", d, c, z)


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
    # 三大法人(T86)已從卡片拿掉,不再抓(減少證交所請求)
    try:
        fetch_px(rows)
    except Exception as e:
        print("ETF 收盤價失敗", e)
    try:
        save(rows)
    except Exception as e:
        print("ETF 籌碼存檔失敗", e)
    return rows


# ---------- 淨值與申購/贖回(已發行單位數,每日)----------
NAV_CSV = os.path.join("data", "etf_nav.csv")
NAV_URL = "https://mis.twse.com.tw/stock/data/all_etf.txt"      # 證交所「ETF 即時預估淨值」:已發行單位數、與前日差異數、前一營業日淨值
NAV_F = ["date", "code", "units", "diff", "nav"]                 # date = 公告日;diff = 與前日已發行單位差異數(單位);nav = 前一營業日每單位淨值
NAV_DAYS = 44                                                    # 圖上顯示的天數(約 2 個月)


def nav_load():
    nv = {}
    if os.path.exists(NAV_CSV):
        with open(NAV_CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                nv[(r["date"], r["code"])] = r
    return nv


def nav_update():
    nv = nav_load()
    try:
        j = _get(NAV_URL, ref="https://mis.twse.com.tw/stock/etf_nav.jsp?ex=tse")
        want = {c for c, _ in ETFS}
        n = 0
        for blk in j.get("a1") or []:
            for x in blk.get("msgArray") or []:
                c, d = str(x.get("a", "")).strip(), str(x.get("i", "")).strip()
                if c in want and len(d) == 8 and _n(x.get("c")):
                    u, df, h = _n(x.get("c")), _n(x.get("d")), _n(x.get("h"))
                    nv[(d, c)] = {"date": d, "code": c, "units": f"{u:.0f}", "diff": "" if df is None else f"{df:.0f}", "nav": "" if not h else f"{h:g}"}
                    n += 1
        if n:
            os.makedirs("data", exist_ok=True)
            cut = (datetime.now(TPE) - timedelta(days=400)).strftime("%Y%m%d")
            with open(NAV_CSV, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, NAV_F)
                w.writeheader()
                for k in sorted(nv):
                    if k[0] >= cut:
                        w.writerow({x: nv[k].get(x, "") for x in NAV_F})
    except Exception as e:
        print("ETF 淨值/申贖失敗", e)
    return nv


def nav_series(nv, code):
    s = sorted((d, r) for (d, c), r in nv.items() if c == code)[-NAV_DAYS:]
    return [(d, _n(r.get("diff")), _n(r.get("nav")), _n(r.get("units"))) for d, r in s]


def nav_chart(ser, W=520, H=170, fs=11):
    """申購/贖回柱(與前日已發行單位差異數,張 = 千單位;右軸)+ 淨值線(左軸,藍)"""
    n = len(ser)
    L, R, T, B = 40, 52, 8, 16
    pw, ph = W - L - R, H - T - B
    dv = [(x[1] or 0) / 1000 for x in ser]
    hi, lo = max(dv + [0]), min(dv + [0])
    pad = (hi - lo) * .08 or 1
    hi, lo = hi + pad, lo - pad
    y = lambda v: T + (hi - v) / (hi - lo) * ph
    bw = pw / n
    labs = []
    for i, (d, df, nav, u) in enumerate(ser):
        p0 = next((ser[j][2] for j in range(i - 1, -1, -1) if ser[j][2]), None)
        labs.append(f"{d[:4]}/{d[4:6]}/{d[6:]}(公告日)\n申購/贖回 " + (_fmt(df / 1000) if df is not None else "暫無") + ("(淨申購)" if df and df > 0 else "(淨贖回)" if df and df < 0 else "")
                    + (f"\n淨值 {nav:,.2f}" + (f"({nav / p0 - 1:+.1%})" if p0 else "") if nav else "") + (f"\n已發行 {u / 1000:,.0f} 張" if u else ""))
    o = [f"<svg{_hv(L + bw / 2, L + (n - .5) * bw, W, labs)} viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='{fs}'>",
         f"<line x1='{L}' x2='{L + pw}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='#bbb' stroke-width='.8'/>"]
    for i, v in enumerate(dv):
        if v:
            y0, y1 = (y(v), y(0)) if v > 0 else (y(0), y(v))
            o.append(f"<rect x='{L + i * bw + bw * .14:.2f}' y='{y0:.1f}' width='{bw * .72:.2f}' height='{max(y1 - y0, .5):.1f}' fill='{_col(v)}' opacity='.85'/>")
    pv = [(i, x[2]) for i, x in enumerate(ser) if x[2]]
    if len(pv) > 1:
        pl, phh = min(p for _, p in pv), max(p for _, p in pv)
        rg = (phh - pl) or 1
        py = lambda v: T + 6 + (phh - v) / rg * (ph - 12)
        o.append("<polyline points='" + " ".join(f"{L + (i + .5) * bw:.1f},{py(p):.1f}" for i, p in pv)
                 + "' fill='none' stroke='#1565c0' stroke-width='1.8'/>")
        i_, p_ = pv[-1]
        o.append(f"<circle cx='{L + (i_ + .5) * bw:.1f}' cy='{py(p_):.1f}' r='2.8' fill='#1565c0'/>")
        for v in (phh, pl):
            o.append(f"<text x='{L - 3}' y='{py(v) + 4:.1f}' text-anchor='end' fill='#1565c0'>{v:,.2f}</text>")
    for v in (hi - pad, lo + pad):
        if abs(v) > 0:
            o.append(f"<text x='{W - R + 4}' y='{y(v) + 4:.1f}' fill='#999'>{_fmt(v, False)}</text>")
    o.append(f"<text x='{W - R + 4}' y='{y(0) + 4:.1f}' fill='#bbb'>0</text>")
    for k in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
        anc = "start" if k == 0 else "end" if k == n - 1 else "middle"
        xx = L if k == 0 else L + pw if k == n - 1 else L + (k + .5) * bw
        o.append(f"<text x='{xx:.1f}' y='{H - 2}' text-anchor='{anc}' fill='#999'>{ser[k][0][4:6]}/{ser[k][0][6:]}</text>")
    return "".join(o) + "</svg>"


def nav_html(nv, code, name):
    ser = nav_series(nv, code)
    head = f"<div class=emt><span><b>{code}</b> {name}</span></div>"
    if len(ser) < 3:
        return f"<div class=ecr>{head}<small>淨值/申贖 暫無資料</small></div>"
    dv = [x[1] for x in ser]
    d1, df1, nav1, u1 = ser[-1]
    s5, sn = _sum([v and v / 1000 for v in dv], 5), _sum([v and v / 1000 for v in dv], len(dv))
    k = 0
    for v in reversed(dv):
        if v and df1 and v * df1 > 0:
            k += 1
        else:
            break
    st = (f"・<b style='color:{_col(df1)}'>連{k}日{'申購' if df1 > 0 else '贖回'}</b>" if k >= 2 else "")
    u0 = next((x[3] for x in ser if x[3]), None)
    txt = (f"<small>{d1[4:6]}/{d1[6:]} 申贖 <b style='color:{_col(df1 or 0)}'>{_fmt((df1 or 0) / 1000, False)}</b>"
           f"・5日 <b style='color:{_col(s5 or 0)}'>{_fmt(s5 or 0, False)}</b>・近{len(dv)}日 <b style='color:{_col(sn or 0)}'>{_fmt(sn or 0, False)}</b>{st}"
           + (f"<br>淨值 {nav1:,.2f}・已發行 {u1 / 1000:,.0f} 張" + (f"(近{len(dv)}日 {u1 / u0 - 1:+.1%})" if u0 else "") if nav1 and u1 else "") + "</small>")
    return f"<div class=ecr>{head}{txt}<div>{nav_chart(ser)}</div></div>"


# ---------- 大戶/散戶(集保股權分散表,每週)----------
HD_CSV = os.path.join("data", "etf_holders.csv")
HD_URL = "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5"      # 集保戶股權分散表(最新一週,全部證券)
HD_F = ["date", "code"] + [f"l{i}" for i in range(1, 16)] + ["people", "total", "big_sh", "ret_sh"]     # total/big_sh/ret_sh:集保總股數、大戶股數、散戶股數
ALERT_UP, ALERT_DAYS = 0.15, 28                 # 提醒:大戶張數比近 20 個交易日(約 4 週)最低點多 15% 以上
BIG_LV, RET_LV = range(12, 16), range(1, 6)                    # 大戶 = 400 張以上(第 12~15 級);散戶 = 20 張以下(第 1~5 級),同 CMoney


def hd_load():
    out = {}
    if os.path.exists(HD_CSV):
        with open(HD_CSV, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                out[(r["date"], r["code"])] = r
    return out


def hd_update():
    """抓集保 open data 最新一週,補進 data/etf_holders.csv(每週五資料、週六前後公布);抓不到就用快取"""
    hd = hd_load()
    try:
        raw = urllib.request.urlopen(urllib.request.Request(HD_URL, headers=UA), timeout=60).read().decode("utf-8-sig", "ignore")
        codes = {c for c, _ in ETFS}
        new = {}
        for line in raw.splitlines()[1:]:
            p = [x.strip() for x in line.split(",")]
            if len(p) < 6 or p[1] not in codes:
                continue
            r = new.setdefault((p[0], p[1]), {"date": p[0], "code": p[1]})
            lv = int(p[2]) if p[2].isdigit() else 0
            sh = int(float(p[4] or 0))
            if 1 <= lv <= 15:
                r[f"l{lv}"] = p[5]
                if lv >= 12:
                    r["big_sh"] = str(int(r.get("big_sh") or 0) + sh)
                if lv <= 5:
                    r["ret_sh"] = str(int(r.get("ret_sh") or 0) + sh)
            elif lv == 17:
                r["people"], r["total"] = p[3], str(sh)
        for k, r in new.items():
            if all(r.get(f"l{i}") not in (None, "") for i in range(1, 16)):
                hd[k] = r
        os.makedirs("data", exist_ok=True)
        with open(HD_CSV, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, HD_F)
            w.writeheader()
            for k in sorted(hd):
                w.writerow({x: hd[k].get(x, "") for x in HD_F})
    except Exception as e:
        print("集保股權分散表抓取失敗", e)
    return hd


def hd_series(hd, code):
    """回傳 [(日期, 大戶%, 散戶%, 人數, 大戶張數)],日期由舊到新;大戶張數優先用股數,沒有就用 比例 × 總股數"""
    out = []
    for (d, c), r in sorted(hd.items()):
        if c != code:
            continue
        try:
            big = sum(float(r[f"l{i}"]) for i in BIG_LV); ret = sum(float(r[f"l{i}"]) for i in RET_LV)
            tot = float(r.get("total") or 0)
            lots = float(r["big_sh"]) / 1000 if r.get("big_sh") else (big / 100 * tot / 1000 if tot else None)
            out.append((d, big, ret, int(float(r.get("people") or 0)), lots))
        except Exception:
            continue
    return out


def hd_clean(hd, code, weeks=53):
    """近 1 年;分割/反分割那週集保查無資料 → 級距基準改變,只取分割之後。回傳 (序列, 分割週)"""
    hs = hd_series(hd or {}, code)[-weeks:]
    split = ""
    if hs:
        alld = sorted({d for d, _ in (hd or {}) if d >= hs[0][0]})
        have = {x[0] for x in hs}
        miss = [d for d in alld if d not in have and d < hs[-1][0]]
        if miss:
            split = miss[-1]; hs = [x for x in hs if x[0] > split]
    return hs, split


def hd_rise(hs):
    """每一週:大戶張數 ÷ 近 20 個交易日(含本週往前 28 天內各週)最低張數 − 1;資料不足回 None"""
    from datetime import datetime as _dt
    out = []
    for i, x in enumerate(hs):
        if x[4] is None:
            out.append(None); continue
        t = _dt.strptime(x[0], "%Y%m%d")
        win = [y[4] for y in hs[:i + 1] if y[4] is not None and (t - _dt.strptime(y[0], "%Y%m%d")).days <= ALERT_DAYS]
        out.append(x[4] / min(win) - 1 if len(win) >= 2 and min(win) > 0 else None)
    return out


def hd_chart(ser, W=520, H=170, fs=11):
    """大戶%(藍,左軸)+ 散戶%(橘,右軸),每週一點"""
    n = len(ser)
    L, R, T, B = 40, 44, 8, 16
    pw, ph = W - L - R, H - T - B
    x = lambda i: L + pw * i / max(n - 1, 1)
    def rng(v):
        lo, hi = min(v), max(v); pad = (hi - lo) * .1 or 1
        return lo - pad, hi + pad
    bl, bh = rng([s[1] for s in ser]); rl, rh = rng([s[2] for s in ser])
    yb = lambda v: T + (bh - v) / (bh - bl) * ph
    yr = lambda v: T + (rh - v) / (rh - rl) * ph
    labs = []
    rise = hd_rise(ser)
    for i, (d, b, r, pp, lt) in enumerate(ser):
        pb, pr, ppp = (ser[i - 1][1], ser[i - 1][2], ser[i - 1][3]) if i else (None, None, None)
        labs.append(f"{d[:4]}/{d[4:6]}/{d[6:]}\n大戶(≥400張) {b:.2f}%" + (f"({b - pb:+.2f})" if pb is not None else "")
                    + f"\n散戶(≤20張) {r:.2f}%" + (f"({r - pr:+.2f})" if pr is not None else "")
                    + (f"\n大戶張數 {lt:,.0f}" + (f",比近 20 日低點 {rise[i]:+.1%}" + (" 🔔" if rise[i] >= ALERT_UP else "") if rise[i] is not None else "") if lt else "")
                    + (f"\n集保人數 {pp:,}" + (f"({pp - ppp:+,})" if ppp else "") if pp else ""))
    o = [f"<svg{_hv(L, L + pw, W, labs)} viewBox='0 0 {W} {H}' width='100%' style='display:block' font-size='{fs}'>"]
    for k in range(4):
        vb = bl + (bh - bl) * (k + .5) / 4; vr = rl + (rh - rl) * (k + .5) / 4
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{yb(vb):.1f}' y2='{yb(vb):.1f}' stroke='var(--line)' stroke-width='.5'/>"
                 f"<text x='{L - 4}' y='{yb(vb) + 4:.1f}' text-anchor='end' fill='#d9534f'>{vb:.1f}</text>"
                 f"<text x='{L + pw + 4}' y='{yr(vr) + 4:.1f}' fill='#2e9e5b'>{vr:.1f}</text>")
    o.append("<polyline points='" + " ".join(f"{x(i):.1f},{yb(s[1]):.1f}" for i, s in enumerate(ser)) + "' fill='none' stroke='#d9534f' stroke-width='2'/>"
             "<polyline points='" + " ".join(f"{x(i):.1f},{yr(s[2]):.1f}" for i, s in enumerate(ser)) + "' fill='none' stroke='#2e9e5b' stroke-width='2'/>"
             f"<circle cx='{x(n - 1):.1f}' cy='{yb(ser[-1][1]):.1f}' r='3.5' fill='#d9534f'/><circle cx='{x(n - 1):.1f}' cy='{yr(ser[-1][2]):.1f}' r='3.5' fill='#2e9e5b'/>")
    for i, v in enumerate(rise):                 # 🔔 大戶張數比 20 日低點多 15% 以上的週
        if v is not None and v >= ALERT_UP:
            o.append(f"<circle cx='{x(i):.1f}' cy='{yb(ser[i][1]):.1f}' r='5.5' fill='none' stroke='#8e44ad' stroke-width='2'/>")
    for k in sorted({0, n // 4, n // 2, 3 * n // 4, n - 1}):
        d = ser[k][0]
        o.append(f"<text x='{x(k):.1f}' y='{H - 2}' text-anchor='{'start' if k == 0 else 'end' if k == n - 1 else 'middle'}' fill='var(--mut)'>{d[2:4]}/{d[4:6]}/{d[6:]}</text>")
    return "".join(o) + "</svg>"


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


def mini(vals, W=36, H=20):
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
    # 同一檔整段用同一種算法:近 NDAYS 天鉅亨都有 → 全用鉅亨;鉅亨缺任何一天(例如 00631L 鉅亨無歷史)→ 全用 Yahoo,等鉅亨每天累積滿了自動切回
    use_c = bool(R_) and all(r.get("cmain") not in ("", None) for r in R_ if r.get("main") not in ("", None) or r.get("cmain") not in ("", None))
    SRC[code] = "c" if use_c else "y"
    main = [f(r, "cmain") if use_c else f(r, "main") for r in R_]
    return days, R_, f, main, [f(r, "inst") for r in R_], [f(r, "px") for r in R_]


SRC = {}            # 每檔目前用哪個主力來源:c = 鉅亨、y = Yahoo


def _b(v):
    return "<td>–</td>" if v is None else f"<td style='color:{_col(v)}'>{_fmt(v, False)}</td>"


def row_html(rows, code, name):
    """簡表一列:代號 | 主力 5日 / 近N日 | 法人 5日 / 近N日 | 主力迷你圖"""
    days, R_, f, main, inst, px = _data(rows, code)
    if len(days) < 3:
        return f"<tr><td><b>{code}</b></td><td colspan=6 style='text-align:left;color:var(--mut)'>暫無資料</td></tr>"
    st = _streak(main)
    mix = SRC.get(code) == "y"
    nc = sum(1 for r in R_ if r.get("cmain") not in ("", None))
    tip = _h.escape(f"{name}  主力{st or ''}" + (f";*鉅亨沒有這檔的歷史,整段暫用 Yahoo 前 15 大分點(已累積鉅亨 {nc}/{NDAYS} 天,滿了自動切換)" if mix else ""))
    return (f"<tr title='{tip}'><td><b>{code}</b>{'<sup style=\'color:var(--mut)\'>*</sup>' if mix else ''}</td>{_b(_sum(main, 5))}{_b(_sum(main, len(main)))}"
            f"<td class=ecsp>{mini(main)}</td></tr>")


def etf_html(rows, code, name, hd=None):
    days, R_, f, main, inst, px = _data(rows, code)
    if len(days) < 3:
        e = f"<div class=ecr><b>{code}</b> {name}<small>暫無資料</small></div>"
        return e, e
    lab_m, lab_i = [], []
    for i, (d, r) in enumerate(zip(days, R_)):
        h = f"{d[:4]}/{d[4:6]}/{d[6:]}"
        if px[i]:
            pp = next((px[j] for j in range(i - 1, -1, -1) if px[j]), None)
            h += f"  收盤 {px[i]:,.2f}" + (f"({px[i] / pp - 1:+.1%})" if pp else "")
        m = main[i]
        if SRC.get(code) == "c" and r.get("cmain") not in ("", None):
            lab_m.append(h + "\n主力 " + _fmt(m) + (f"(前10買 {_n(r['cbuy']):,.0f} / 賣 {_n(r['csell']):,.0f})" if r.get("cbuy") else "")
                         + ("\n買超:" + _brk(r.get("ctb")) if r.get("ctb") else "") + ("\n賣超:" + _brk(r.get("cts")) if r.get("cts") else ""))
        elif m is not None:
            lab_m.append(h + "\n主力 " + _fmt(m) + "(Yahoo 前15大分點)"
                         + ("\n買超:" + _brk(r.get("tb")) if r.get("tb") else "") + ("\n賣超:" + _brk(r.get("ts")) if r.get("ts") else ""))
        else:
            lab_m.append(h + "\n主力 暫無資料")
        lab_i.append(h + (f"\n三大法人 {_fmt(inst[i])}\n外資 {_fmt(f(r, 'fi') or 0)}・投信 {_fmt(f(r, 'it') or 0)}・自營 {_fmt(f(r, 'dl') or 0)}"
                          if inst[i] is not None else "\n三大法人 暫無資料"))
    sv_m = chart(days, [("", [v or 0 for v in main])], px, lab_m, dim=None)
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
    hs, split = hd_clean(hd, code)
    if len(hs) >= 3:
        (d1, b1, r1, p1, l1), (_, b0, r0, p0, l0) = hs[-1], hs[-2]
        rz = hd_rise(hs)[-1]
        cb = lambda v: UP if v > 0 else DOWN if v < 0 else "#888"
        hst = (f"<small class=ech>大戶 <b style='color:#d9534f'>{b1:.2f}%</b>(週 <b style='color:{cb(b1 - b0)}'>{b1 - b0:+.2f}</b>)"
               f"・散戶 <b style='color:#2e9e5b'>{r1:.2f}%</b>(週 <b style='color:{cb(r1 - r0)}'>{r1 - r0:+.2f}</b>)"
               + (f"・人數 {p1:,}(週 {p1 - p0:+,})" if p1 and p0 else "") + f"・{d1[4:6]}/{d1[6:]}"
               + (f"<br>大戶 {l1:,.0f} 張,比近 20 日低點 <b style='color:{cb(rz)}'>{rz:+.1%}</b>" + (" <b style='color:#8e44ad'>🔔 大戶加碼 ≥15%</b>" if rz >= ALERT_UP else "") if l1 and rz is not None else "")
               + ("・<b style='color:#d9534f'>大戶 > 散戶</b>" if b1 > r1 else "・大戶 < 散戶")
               + (f"<br>{split[:4]}/{split[4:6]} 分割,圖從分割後開始(分割前後持股張數級距不同,不能直接比)" if split else "") + "</small>")
        hsv = f"<div class=ech>{hd_chart(hs, H=135)}</div>"
    else:
        hst, hsv = "<small class=ech>大戶散戶 暫無資料</small>", ""
    hhead = f"<div class=emt><span><b>{code}</b> {name}</span></div>"
    return (f"<div class=ecr>{head}<small>{stat(main, '主力')}"
            + (f"・<i style='font-style:normal;color:#8e44ad'>來源 Yahoo 前15大分點(鉅亨無歷史,已累積 {sum(1 for r in R_ if r.get('cmain') not in ('', None))}/{NDAYS} 天)</i>" if SRC.get(code) == "y" else "")
            + f"</small><div>{sv_m}</div></div>",
            f"<div class=ecr>{hhead}{hst.replace('<small class=ech>', '<small>')}{hsv.replace('<div class=ech>', '<div>')}</div>")


CSS = (".ecb{border-color:#8e44ad}.ecb .pyh{justify-content:space-between}.ecb .pyh small{color:var(--mut);font-size:11px;font-weight:400}"
       ".ecbt{border:1.5px solid #8e44ad;color:#8e44ad;background:var(--bg);border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap}.ecbt:hover{background:#8e44ad;color:#fff}"
       ".ect{width:100%;border-collapse:collapse;font-size:11px;margin-top:2px;letter-spacing:-.2px}.ect th,.ect td{padding:1px 3px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}"
       ".ect th{font-size:10.5px;color:var(--mut);font-weight:600}.ect th.g{text-align:center;border-bottom:0;padding-bottom:0}.ect td:first-child,.ect th:first-child{text-align:left}"
       ".ect td{font-weight:700}.ect td.ecsp{padding:1px 0 1px 2px;width:36px}.ect th,.ect td{padding-left:2px;padding-right:2px}"
       "#ecm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}"
       "#ecm .ecbx{background:var(--bg);color:var(--fg);width:min(1240px,97vw);max-height:95vh;overflow:auto;border-radius:10px;padding:10px 14px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
       "#ecm .echd{display:flex;align-items:center;gap:8px;flex-wrap:wrap;position:sticky;top:-10px;background:var(--bg);padding:4px 0;z-index:5}#ecm .echd .ecx{margin-left:auto}"
       "#ecm .ecg{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(500px,100%),1fr));gap:6px 22px}"
       ".ecr{margin:4px 0 6px;position:relative}.ecr small{display:block;color:var(--mut);font-size:11.5px}"
       "#ecm .ecph,#ecm .ecpn,#ecm.hold .ecpm,#ecm.navt .ecpm{display:none}#ecm.hold .ecph,#ecm.navt .ecpn{display:block}#ecm.hold span.ecph,#ecm.navt span.ecpn{display:inline}"
       ".ecst{margin-top:4px;font-size:12.5px;font-weight:700;color:#555}.ectg{display:inline-flex;border:1.5px solid #8e44ad;border-radius:6px;overflow:hidden}"
       ".ectg button{border:0;background:var(--bg);color:#8e44ad;font:inherit;font-size:12.5px;font-weight:700;padding:2px 10px;cursor:pointer}"
       ".ectg button+button{border-left:1px solid #8e44ad}#ecm:not(.navt):not(.hold) .ectg button[data-k=m],#ecm.navt .ectg button[data-k=n],#ecm.hold .ectg button[data-k=h]{background:#8e44ad;color:#fff}"
       ".ect td.echd2{font-weight:700}.ect td.ecal{background:#fde2e1}.ect td.echd2 small{font-weight:400;font-size:10px;margin-left:1px}"
       ".eclg{font-size:11px;color:var(--mut)}.eclg i{display:inline-block;width:9px;height:9px;margin:0 2px 0 8px;vertical-align:-1px}")

JS = ("<script>(function(){if(window.ECinit)return;window.ECinit=1;"
      "function cls(){var m=document.getElementById('ecm');if(m)m.style.display='none'}"
      "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.ecbt:not(.ecx)');var m=document.getElementById('ecm');"
      "if(b){if(m&&m.parentNode!==document.body)document.body.appendChild(m);if(m){var k='m';try{k=localStorage.getItem('ectab')||'m'}catch(_){}m.classList.toggle('navt',k==='n');m.classList.toggle('hold',k==='h');m.style.display='flex'}return}"
      "if(!m||m.style.display!=='flex')return;var t=e.target.closest&&e.target.closest('.ectg button');if(t){var k=t.getAttribute('data-k');m.classList.toggle('navt',k==='n');m.classList.toggle('hold',k==='h');try{localStorage.setItem('ectab',k)}catch(_){}var bx=m.querySelector('.ecbx');if(bx)bx.scrollTop=0;return}"
      "if(e.target===m||(e.target.closest&&e.target.closest('.ecx')))cls()});"
      "document.addEventListener('keydown',function(e){if(e.key==='Escape')cls()})})();</script>")


def html(rows=None):
    rows = rows if rows is not None else update()
    if not rows:
        return ("<div class='pyb ecb'><div class=pyh><b>🏦 ETF 籌碼買賣超</b></div>"
                "<small style='color:var(--mut)'>暫無資料(主力/法人資料都抓不到)</small></div>")
    try:
        hd = hd_update()
    except Exception as e:
        print("大戶散戶失敗", e); hd = {}
    last = max(d for d, _ in rows)
    n = len(sorted({d for d, _ in rows})[-NDAYS:])
    def bigc(code):
        hs, _sp = hd_clean(hd, code)
        if len(hs) < 2:
            return "<td>–</td><td>–</td><td>–</td>"
        (d1, b1, r1, _p, l1), b0 = hs[-1], hs[-2][1]
        rz = hd_rise(hs)[-1]
        al = rz is not None and rz >= ALERT_UP
        return (f"<td class=echd2 title='大戶(≥400張)持股 {d1[4:6]}/{d1[6:]} {b1:.2f}%,週變化 {b1 - b0:+.2f};散戶(≤20張){r1:.2f}%'>{b1:.1f}<small style='color:{_col(b1 - b0)}'>{b1 - b0:+.1f}</small></td>"
                f"<td style='text-align:center;color:{'#d9534f' if b1 > r1 else 'var(--mut)'}' title='大戶 {b1:.1f}% vs 散戶 {r1:.1f}%'>{'✔' if b1 > r1 else '✖'}</td>"
                + (f"<td{' class=ecal' if al else ''} title='大戶張數 {l1:,.0f},比近 20 日(約 4 週)最低點 {rz:+.1%}'>{'🔔' if al else ''}<span style='color:{_col(rz)}'>{rz * 100:+.1f}%</span></td>"
                   if rz is not None else "<td>–</td>"))
    try:
        nv = nav_update()
    except Exception as e:
        print("ETF 淨值/申贖失敗", e); nv = {}
    def navc(code):
        ser = nav_series(nv, code)
        dv = [x[1] for x in ser if x[1] is not None]
        if not dv:
            return "<td>–</td>"
        d1, v1 = ser[-1][0], dv[-1]
        if not v1:
            return f"<td style='text-align:center;color:var(--mut)' title='{d1[4:6]}/{d1[6:]} 申贖 0(公告日)'>0</td>"
        k, tot = 0, 0
        for v in reversed(dv):
            if v and v * v1 > 0:
                k += 1; tot += v
            else:
                break
        w = "申" if v1 > 0 else "贖"
        return (f"<td style='text-align:center;color:{_col(v1)}' title='{d1[4:6]}/{d1[6:]}(公告日)連 {k} 日淨{"申購" if v1 > 0 else "贖回"},"
                f"合計 {_fmt(tot / 1000)};當天 {_fmt(v1 / 1000)}'>{w}{k}</td>")
    rws = "".join(row_html(rows, c, nm).replace("<td class=ecsp>", bigc(c) + navc(c) + "<td class=ecsp>", 1) for c, nm in ETFS)
    tbl = ("<table class=ect><tr><th></th><th class=g colspan=2>主力</th><th class=g colspan=3>大戶(≥400張)</th><th></th><th></th></tr>"
           f"<tr><th>張</th><th>5日</th><th>{n}日</th><th>%週變</th><th>&gt;散</th><th>20日↑</th><th style='text-align:center' title='連續幾日淨申購(紅)/淨贖回(綠),公告日'>申贖</th><th style='text-align:center'>主力</th></tr>"
           + rws + "</table>")
    parts = {c: etf_html(rows, c, nm, hd) for c, nm in ETFS}
    lg = (f"<span class='eclg ecpm'><i style='background:{UP}'></i>買超 <i style='background:{DOWN}'></i>賣超 <i style='background:#1565c0;height:2px'></i>收盤</span>"
          "<span class='eclg ecph'><i style='background:#d9534f;height:3px'></i>大戶 ≥400張(左軸) <i style='background:#2e9e5b;height:3px'></i>散戶 ≤20張(右軸)・每週・<b style='color:#8e44ad'>○</b> 大戶張數 20 日 +15%</span>"
          f"<span class='eclg ecpn'><i style='background:{UP}'></i>淨申購 <i style='background:{DOWN}'></i>淨贖回(張,右軸) <i style='background:#1565c0;height:2px'></i>淨值(左軸)</span>")
    tabs = ("<span class=ectg><button data-k=m>💰 主力</button><button data-k=h>👥 大戶散戶</button><button data-k=n>📈 淨值/申贖</button></span>")
    nd = len(nav_series(nv, ETFS[0][0])) if nv else 0
    modal = (f"<div id=ecm><div class=ecbx><div class=echd><b style='font-size:16px'>🏦 ETF 籌碼</b>" + tabs + lg
             + "<button class='ecbt ecx'>✕</button></div>"
             f"<div class=ecpm><div class=ecst>💰 主力買賣超(近 {n} 個交易日)</div><div class=ecg>" + "".join(parts[c][0] for c, _ in ETFS) + "</div></div>"
             "<div class=ecph><div class=ecst>👥 大戶 / 散戶持股(近 1 年・每週)</div><div class=ecg>" + "".join(parts[c][1] for c, _ in ETFS) + "</div></div>"
             f"<div class=ecpn><div class=ecst>📈 淨值與申購/贖回(近 {nd} 個交易日)</div><div class=ecg>" + "".join(nav_html(nv, c, nm) for c, nm in ETFS) + "</div></div>"
             "<small style='color:var(--mut);display:block;margin-top:6px;line-height:1.5'>單位:張。"
             "<span class=ecpm>主力 = 每天買賣超前 10 大券商(整家券商合併計算)買超 − 賣超(鉅亨網);"
             "鉅亨沒有歷史的(目前 00631L)整段暫用 Yahoo 前 15 大分點,等網站每天存下的鉅亨資料滿 22 天自動換成鉅亨(標 *)。</span>"
             "<span class=ecph>大戶散戶 = 集保股權分散表(每週五):大戶 = 持有 400 張以上、散戶 = 20 張以下占集保庫存的比例(同 CMoney 預設),近 1 年;"
             "🔔 = 大戶張數比近 20 個交易日(約 4 週)最低點多 15% 以上(圖上紫圈)。</span>"
             "<span class=ecpn>淨值/申贖 = 證交所「ETF 即時預估淨值」公告的「與前日已發行單位差異數」(1 張 = 1,000 單位;正 = 淨申購、負 = 淨贖回)與「前一營業日淨值」,"
             "日期是公告日(跟投信申購買回清單一樣,反映前一交易日的申贖);每天累積,最多留 1 年多。</span>"
             "盤後資料晚上才齊,當天沒有的會在下一次更新補上。滑鼠移到圖上(手機用手指點)看當天明細;按 ✕、空白處或 Esc 關閉。</small></div></div>")
    _hl = max((d for d, _ in hd), default="")
    return (f"<style>{CSS}</style><div class='pyb ecb'><div class=pyh><b style='white-space:nowrap'>🏦 ETF 籌碼</b><small style='white-space:nowrap'>單位:張・主力 {last[4:6]}/{last[6:]}"
            + (f"・大戶 {_hl[4:6]}/{_hl[6:]}" if _hl else "") + "</small>"
            "<button class=ecbt>📊 全圖</button></div>" + tbl + modal + "</div>" + JS)


if __name__ == "__main__":
    print(html()[:500])
