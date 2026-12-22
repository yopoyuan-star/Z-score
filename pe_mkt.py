"""台股上市大盤本益比(自算,月底):Σ市值 ÷ Σ(市值 ÷ 個股本益比),只用本益比 > 0 的公司
來源:證交所 BWIBBU_d(個股本益比,2005/9 起)、MI_QFIIS(發行股數);收盤價用 data/stk
輸出 data/mkt_pe.csv:date,pe,n(納入家數),cap(兆元)
用法:python pe_mkt.py          補齊所有月底(第一次約 40 分鐘)
      python pe_mkt.py --daily  網站每天跑:只補最新月底與最新一天
"""
import csv, gzip, json, os, re, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0"}
PATH = "data/mkt_pe.csv"
FROM = date(2005, 9, 1)


def _get(url, tries=3):
    for k in range(tries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "ignore"))
        except Exception as e:
            err = e; time.sleep(8 * (k + 1))
    raise RuntimeError(err)


def _num(v):
    try: return float(str(v).replace(",", "").strip())
    except Exception: return None


def _tables(js):
    t = [(x.get("fields"), x.get("data")) for x in js.get("tables", []) if isinstance(x, dict)]
    if js.get("fields"): t.append((js.get("fields"), js.get("data")))
    return [(f, d) for f, d in t if f and d]


def _col(f, k):
    for i, x in enumerate(f):
        if k in re.sub(r"\s", "", str(x)): return i
    return None


def _ok(c):
    c = str(c).strip(); return len(c) == 4 and c.isdigit() and not c.startswith("0")


def day_pe(d, close):
    js = _get(f"https://www.twse.com.tw/rwd/zh/afterTrading/BWIBBU_d?date={d:%Y%m%d}&selectType=ALL&response=json")
    pe = {}
    for f, rows in _tables(js):
        ic, ip, icl = _col(f, "代號"), _col(f, "本益比"), _col(f, "收盤價")
        if ic is None or ip is None: continue
        for r in rows:
            if _ok(r[ic]):
                p = _num(r[ip]); c = _num(r[icl]) if icl is not None else None
                pe[str(r[ic]).strip()] = (p, c)
    time.sleep(3.5)
    js = _get(f"https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json")
    sh = {}
    for f, rows in _tables(js):
        ic, ish = _col(f, "代號"), _col(f, "發行股數")
        if ic is None or ish is None: continue
        for r in rows:
            if _ok(r[ic]): sh[str(r[ic]).strip()] = _num(r[ish])
    time.sleep(3.5)
    cap = earn = 0.0; n = 0; capall = 0.0
    for c, (p, cl) in pe.items():
        px = close.get(c) or cl; s = sh.get(c)
        if not px or not s: continue
        mv = px * s; capall += mv
        if p and p > 0:
            cap += mv; earn += mv / p; n += 1
    if not n or not earn: return None
    return dict(date=d.isoformat(), pe=round(cap / earn, 2), n=n, cap=round(capall / 1e12, 2))


_YC = {}


def closes(d):
    """data/stk 該年檔案讀一次快取:{日期: {代號: 收盤}}(只留月底附近用到的日子也行,這裡全留)"""
    if d.year not in _YC:
        _YC.clear(); m = {}
        p = f"data/stk/{d.year}.csv.gz"
        if os.path.exists(p):
            with gzip.open(p, "rt", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r["code"][0] == "T": m.setdefault(r["date"], {})[r["code"][1:]] = _num(r["c"])
        _YC[d.year] = m
    return _YC[d.year].get(d.isoformat(), {})


def month_ends():
    ds = [date.fromisoformat(r["Date"][:10]) for r in csv.DictReader(open("data/taiex.csv", encoding="utf-8"))]
    ds = [d for d in ds if d >= FROM]
    out = [d for i, d in enumerate(ds) if i + 1 == len(ds) or ds[i + 1].month != d.month]
    return out


def load():
    return {r["date"]: r for r in csv.DictReader(open(PATH, encoding="utf-8"))} if os.path.exists(PATH) else {}


def save(rows):
    os.makedirs("data", exist_ok=True)
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "pe", "n", "cap"]); w.writeheader()
        for k in sorted(rows): w.writerow(rows[k])


def run(daily=False, budget=3000):
    t0 = time.time(); rows = load()
    todo = month_ends()
    if daily: todo = todo[-2:]
    todo = [d for d in todo if d.isoformat() not in rows or d == todo[-1]]
    for d in todo:
        if time.time() - t0 > budget: break
        try:
            r = day_pe(d, closes(d))
            if r: rows[d.isoformat()] = r; print(d, r["pe"], r["n"])
        except Exception as e:
            print("⚠", d, e)
    save(rows)
    print("大盤本益比:共", len(rows), "個月")


if __name__ == "__main__":
    run(daily="--daily" in sys.argv)
