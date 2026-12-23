"""一次性補長期歷史(回測用):
  python instbf.py --twse 2010      證交所三大法人買賣超(BFI82U,2004/4 起),每天一次請求 → data/parts/inst_2010.csv
  python instbf.py --taifex          期交所台指期三大法人淨未平倉(2007 起)、小台三大法人淨未平倉 + 全市場未沖銷(散戶多空比)、
                                     證交所每月成交金額(FMTQIK)→ data/parts/fut.csv、mtx.csv、amt.csv
  python instbf.py --merge           合併 data/parts → data/hist/inst_long.csv、fut_long.csv、mtx_long.csv、amt_long.csv
"""
import csv, io, json, os, sys, time, urllib.parse, urllib.request
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
PART, HIST = os.path.join("data", "parts"), os.path.join("data", "hist")
TWSE = "https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={d}&response=json"
FMTQIK = "https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?date={d}&response=json"
WEB_INST = "https://www.taifex.com.tw/cht/3/futContractsDateDown"
WEB_DAILY = "https://www.taifex.com.tw/cht/3/futDataDown"
IDENTS = ("外資", "投信", "自營商")


def num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except Exception:
        return None


def get_json(url, tries=3):
    for k in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception as e:
            if k == tries - 1: print("失敗", url, e)
            time.sleep(8 * (k + 1))
    return None


def post_csv(url, form, tries=3):
    for k in range(tries):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(),
                                         headers={**UA, "Content-Type": "application/x-www-form-urlencoded"}), timeout=60).read().decode("cp950", "ignore")
            rows = list(csv.reader(io.StringIO(raw)))
            if not rows: return []
            hd = [h.strip() for h in rows[0]]
            return [dict(zip(hd, [x.strip() for x in r])) for r in rows[1:] if len(r) >= len(hd) - 1]
        except Exception as e:
            if k == tries - 1: print("失敗", url, form, e)
            time.sleep(8 * (k + 1))
    return []


def col(r, *keys):
    for k, v in r.items():
        if all(x in k for x in keys): return num(v)
    return None


def ymd(s):
    return str(s).replace("/", "").replace("-", "")[:8]


def twse_year(y, budget):
    os.makedirs(PART, exist_ok=True); fn = os.path.join(PART, f"inst_{y}.csv")
    have = set()
    if os.path.exists(fn): have = {r["date"] for r in csv.DictReader(open(fn, encoding="utf-8"))}
    t0 = time.time(); d = date(y, 1, 1); end = min(date(y, 12, 31), date.today())
    f = open(fn, "a", newline="", encoding="utf-8"); w = csv.writer(f)
    if not have: w.writerow(["date", "外資", "投信", "自營商", "合計"])
    while d <= end and time.time() - t0 < budget:
        ds = f"{d:%Y%m%d}"
        if d.weekday() < 5 and ds not in have:
            js = get_json(TWSE.format(d=ds))
            if js and js.get("stat") == "OK" and js.get("data"):
                o = {k: 0.0 for k in IDENTS}; tot = None
                for r in js["data"]:
                    nm, v = str(r[0]), num(r[-1])
                    if v is None: continue
                    if nm.startswith("外資自營商"): continue            # 已含在自營商
                    if nm.startswith("外資"): o["外資"] += v
                    elif nm.startswith("投信"): o["投信"] += v
                    elif nm.startswith("自營商"): o["自營商"] += v
                    elif nm.startswith("合計"): tot = v
                tot = tot if tot is not None else sum(o.values())
                w.writerow([ds] + [f"{o[k] / 1e8:.2f}" for k in IDENTS] + [f"{tot / 1e8:.2f}"]); f.flush()
            time.sleep(3.2)
        d += timedelta(days=1)
    f.close(); print(y, "完成到", d, "用時", int(time.time() - t0), "秒")


def months(a, b):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        s = date(y, m, 1); e = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        yield s, min(e, b)
        y, m = y + (m == 12), m % 12 + 1


def taifex(budget):
    os.makedirs(PART, exist_ok=True); t0 = time.time()
    fut, mtx, oi, amt = {}, {}, {}, {}
    for s, e in months(date(2007, 1, 1), date.today()):
        if time.time() - t0 > budget: print("時間到,停在", s); break
        q = {"queryStartDate": f"{s:%Y/%m/%d}", "queryEndDate": f"{e:%Y/%m/%d}"}
        for r in post_csv(WEB_INST, {**q, "commodityId": "TXF"}):
            idt = next((k for k in IDENTS if k in r.get("身份別", "")), None); net = col(r, "未平倉口數淨額")
            if idt and net is not None and "臺股期貨" in r.get("商品名稱", "").replace("台", "臺"): fut.setdefault(ymd(r["日期"]), {})[idt] = net
        time.sleep(1.5)
        for r in post_csv(WEB_INST, {**q, "commodityId": "MXF"}):
            net = col(r, "未平倉口數淨額")
            if net is not None and "小型" in r.get("商品名稱", ""): mtx[ymd(r["日期"])] = mtx.get(ymd(r["日期"]), 0) + net
        time.sleep(1.5)
        for r in post_csv(WEB_DAILY, {**q, "down_type": "1", "commodity_id": "MTX"}):
            mo = next((v for k, v in r.items() if "到期" in k), ""); ses = next((v for k, v in r.items() if "交易時段" in k), "一般")
            if "/" in mo or "盤後" in (ses or ""): continue
            o = col(r, "未沖銷")
            if o: d_ = ymd(next((v for k, v in r.items() if "日期" in k), "")); oi[d_] = oi.get(d_, 0) + o
        time.sleep(1.5)
    for s, e in months(date(2004, 1, 1), date.today()):           # 證交所每日成交金額(每月一次請求)
        if time.time() - t0 > budget: break
        js = get_json(FMTQIK.format(d=f"{s:%Y%m%d}"))
        for r in (js or {}).get("data", []) or []:
            try:
                p = str(r[0]).split("/"); ds = f"{int(p[0]) + 1911}{int(p[1]):02d}{int(p[2]):02d}"
                amt[ds] = num(r[2]) / 1e8
            except Exception: pass
        time.sleep(3.2)
    with open(os.path.join(PART, "fut.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["date", *IDENTS])
        for d_ in sorted(fut): w.writerow([d_] + ["" if fut[d_].get(k) is None else int(fut[d_][k]) for k in IDENTS])
    with open(os.path.join(PART, "mtx.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["date", "法人淨", "全市場未沖銷"])
        for d_ in sorted(set(mtx) & set(oi)): w.writerow([d_, int(mtx[d_]), int(oi[d_])])
    with open(os.path.join(PART, "amt.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["date", "成交金額億"])
        for d_ in sorted(amt): w.writerow([d_, f"{amt[d_]:.1f}"])
    print("期交所:台指", len(fut), "天;小台", len(set(mtx) & set(oi)), "天;成交金額", len(amt), "天;用時", int(time.time() - t0), "秒")


def merge():
    os.makedirs(HIST, exist_ok=True)
    def load(fn):
        return {r["date"]: r for r in csv.DictReader(open(fn, encoding="utf-8"))} if os.path.exists(fn) else {}
    def save(fn, rows, cols):
        with open(fn, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["date", *cols], extrasaction="ignore"); w.writeheader()
            for d_ in sorted(rows): w.writerow(rows[d_])
    inst = load(os.path.join(HIST, "inst_long.csv"))
    for fn in sorted(os.listdir(PART)) if os.path.isdir(PART) else []:
        if fn.startswith("inst_"): inst.update(load(os.path.join(PART, fn)))
    save(os.path.join(HIST, "inst_long.csv"), inst, ["外資", "投信", "自營商", "合計"])
    for nm, cols in (("fut", list(IDENTS)), ("mtx", ["法人淨", "全市場未沖銷"]), ("amt", ["成交金額億"])):
        old = load(os.path.join(HIST, f"{nm}_long.csv")); old.update(load(os.path.join(PART, f"{nm}.csv")))
        save(os.path.join(HIST, f"{nm}_long.csv"), old, cols)
    print("合併完成:三大法人", len(inst), "天")


if __name__ == "__main__":
    a = sys.argv[1:]; bud = int(a[a.index("--budget") + 1]) if "--budget" in a else 16000
    if "--twse" in a: twse_year(int(a[a.index("--twse") + 1]), bud)
    elif "--taifex" in a: taifex(bud)
    elif "--merge" in a: merge()
