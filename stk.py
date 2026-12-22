"""全市場個股日K(上市 + 上櫃)資料回補,給裸K選股回測用。

資料放在 data/stk/:
  YYYY.csv.gz      每個交易日每檔一列:date,code,o,h,l,c,v,amt,chg,x,ref,sh
                   code 前面加 T(上市)或 O(上櫃);v=成交股數、amt=成交金額(元)
                   chg=漲跌價差(帶正負號);x=1 表示證交所標記「X」(除權息/減資等,當天漲跌是跟參考價比)
                   ref=次日參考價、sh=發行股數(只有櫃買有)
  xr/              除權息、減資的原始表格(證交所 TWT49U、TWTAUU,櫃買除權息表),之後算還原價用
  names.json       {代號: 名稱}
只收 4 位數、不是 0 開頭的代號(排除 ETF、權證、債券);TDR(91xx)也排除。

用法:
  python stk.py --chunk 2015      補某一年,結果寫到 data/parts/
  python stk.py --fill 2026       已補好的年份,重抓缺的櫃買日子(結果也寫到 data/parts/)
  python stk.py --update          每日更新今年(網站每天跑)
  python stk.py --merge           把 data/parts/ 搬進 data/stk/
"""
import csv, glob, gzip, io, json, os, re, shutil, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0"}
SLEEP = 3.5
OTC_FROM = date(2007, 4, 1)
DIR, PARTS = "data/stk", "data/parts"
HEAD = ["date", "code", "o", "h", "l", "c", "v", "amt", "chg", "x", "ref", "sh"]


def _get(url, timeout=30, tries=4):
    err = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            raw = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")
            return json.loads(raw)
        except Exception as e:
            err = e
            time.sleep(8 * (k + 1))
    raise RuntimeError(f"{url[:90]} → {err}")


def _num(v):
    try:
        s = re.sub(r"<[^>]*>", "", str(v)).replace(",", "").strip()
        return float(s)
    except Exception:
        return None


def _ok(c):
    c = str(c).strip()
    return len(c) == 4 and c.isdigit() and not c.startswith("0") and not c.startswith("91")


def _col(fields, *keys, skip=()):
    for i, f in enumerate(fields):
        s = re.sub(r"\s", "", str(f))
        if any(k in s for k in keys) and not any(k in s for k in skip):
            return i
    return None


def _parse(tables, pre, names):
    """從多個表格中找出個股行情表,回傳 {代號: [o,h,l,c,v,amt,chg,x,ref,sh]}"""
    for fields, data in tables:
        if not fields or not data or len(data) < 100:
            continue
        ic = _col(fields, "代號")
        icl = _col(fields, "收盤")
        if ic is None or icl is None:
            continue
        io_, ih, il = _col(fields, "開盤"), _col(fields, "最高"), _col(fields, "最低")
        iv, ia = _col(fields, "成交股數"), _col(fields, "成交金額")
        isg = _col(fields, "漲跌(+/-)")
        idf = _col(fields, "漲跌價差") if isg is not None else _col(fields, "漲跌", skip=("漲跌停", "次日"))
        iref, ish = _col(fields, "次日參考價"), _col(fields, "發行股數")
        inm = _col(fields, "名稱")
        out = {}
        for r in data:
            if len(r) <= icl or not _ok(r[ic]):
                continue
            code = pre + str(r[ic]).strip()
            g = lambda i: _num(r[i]) if i is not None and i < len(r) else None
            c = g(icl)
            if not c or c <= 0:
                continue                                   # 當天沒成交
            chg, x = g(idf), 0
            if isg is not None:
                sg = re.sub(r"<[^>]*>", "", str(r[isg])).strip()
                if sg == "-" and chg is not None: chg = -chg
                if "X" in sg.upper(): x = 1
            elif idf is not None:
                s = re.sub(r"<[^>]*>", "", str(r[idf])).strip()
                if chg is None and s: x = 1                # 櫃買漲跌欄寫「除息」「除權」等文字
            out[code] = [g(io_), g(ih), g(il), c, g(iv), g(ia), chg, x, g(iref), g(ish)]
            if inm is not None: names[code] = str(r[inm]).strip()
        if len(out) > 100:
            return out
    return {}


def fetch_tw(d, names):
    js = _get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json")
    if js.get("stat") not in (None, "OK"):
        return {}
    tables = [(t.get("fields"), t.get("data")) for t in js.get("tables", []) if isinstance(t, dict)]
    tables += [(js.get(f"fields{i}"), js.get(f"data{i}")) for i in range(1, 12)]
    return _parse(tables, "T", names)


def fetch_otc(d, names):
    try:
        js = _get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d:%Y/%m/%d}&type=EW&response=json", timeout=20, tries=3)
        tables = [(t.get("fields"), t.get("data")) for t in js.get("tables", []) if isinstance(t, dict)]
        out = _parse(tables, "O", names)
        if out:
            return out
    except Exception as e:
        print("  櫃買新網址失敗", d, e)
    js = _get(f"https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&o=json&d={d.year - 1911}/{d:%m/%d}")
    jd = str(js.get("date") or js.get("reportDate") or "").replace("/", "")
    if jd and jd not in (f"{d:%Y%m%d}", f"{d.year - 1911}{d:%m%d}"):
        return {}
    rows = js.get("aaData") or []
    # 舊格式:代號,名稱,收盤,漲跌,開盤,最高,最低,均價,成交股數,成交金額,成交筆數,...,發行股數,次日參考價
    f = ["代號", "名稱", "收盤", "漲跌", "開盤", "最高", "最低", "均價", "成交股數", "成交金額", "成交筆數",
         "最後買價", "最後賣價", "發行股數", "次日參考價"]
    return _parse([(f, rows)], "O", names)


def fetch_xr(year):
    """除權息、減資原始表(一年一次);抓不到就記錄錯誤,不影響行情"""
    a, b = f"{year}0101", f"{year}1231"
    roc = year - 1911
    urls = {
        "tw_div": f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={a}&endDate={b}&response=json",
        "tw_red": f"https://www.twse.com.tw/rwd/zh/reducation/TWTAUU?startDate={a}&endDate={b}&response=json",
        "otc_div": f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={year}/01/01&endDate={year}/12/31&response=json",
        "otc_div_old": f"https://www.tpex.org.tw/web/stock/exright/dailyquo/exDailyQ_result.php?l=zh-tw&d={roc}/01/01&ed={roc}/12/31&o=json",
        "otc_red": f"https://www.tpex.org.tw/www/zh-tw/bulletin/revivt?startDate={year}/01/01&endDate={year}/12/31&response=json",
    }
    out = {}
    for k, u in urls.items():
        try:
            out[k] = _get(u, tries=2)
            n = len(out[k].get("data") or out[k].get("aaData") or (out[k].get("tables") or [{}])[0].get("data") or [])
            print(f"  {k}: {n} 筆")
        except Exception as e:
            out[k] = {"error": str(e)}
            print(f"  {k}: 失敗 {e}")
        time.sleep(SLEEP)
    return out


def _w(rows, path):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        for r in rows:
            w.writerow(["" if v is None else (int(v) if isinstance(v, float) and v.is_integer() else v) for v in r])


def run_chunk(year, budget=16000):
    t0 = time.time()
    os.makedirs(PARTS, exist_ok=True)
    now = datetime.now(TPE)
    today = now.date() if now.hour >= 15 else now.date() - timedelta(days=1)
    d, end = date(year, 1, 1), min(date(year, 12, 31), today)
    names, rows, miss, days = {}, [], [], 0
    while d <= end and time.time() - t0 < budget:
        if d.weekday() < 5:
            try:
                tw = fetch_tw(d, names); time.sleep(SLEEP)
                otc = {}
                if tw and d >= OTC_FROM:
                    try:
                        otc = fetch_otc(d, names)
                    except Exception as e:
                        print("⚠ 櫃買", d, e)
                    if not otc: miss.append(("O", d.isoformat()))
                    time.sleep(SLEEP)
                if tw:
                    days += 1
                    for code, v in list(tw.items()) + list(otc.items()):
                        rows.append([d.isoformat(), code] + v)
                    if days % 20 == 1:
                        print(d, "上市", len(tw), "上櫃", len(otc), f"{time.time() - t0:.0f}s")
            except Exception as e:
                print("⚠ 證交所", d, e); miss.append(("T", d.isoformat())); time.sleep(30)
        d += timedelta(days=1)
    done = d > end
    rows += _retry_otc(miss, names, t0, budget + 1500)
    _w(rows, f"{PARTS}/stk_{year}.csv.gz")
    xr = fetch_xr(year)
    json.dump(xr, open(f"{PARTS}/xr_{year}.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"year": year, "days": days, "rows": len(rows), "last": (d - timedelta(days=1)).isoformat(),
               "complete": done, "missing": miss, "names": names},
              open(f"{PARTS}/meta_{year}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{year}: {days} 個交易日、{len(rows)} 筆,補到 {d - timedelta(days=1)}", "✔" if done and not miss else f"✘ 缺 {len(miss)} 天 / 完成={done}")
    # 抽查:印出台積電與一檔上櫃股的前幾天
    for r in rows[:3] + [r for r in rows if r[1] in ("T2330", "O5483")][:4]:
        print("  ", r)


def _retry_otc(miss, names, t0, budget):
    """櫃買偶爾連不上:全年跑完後,慢慢再補缺的日子(最多 3 輪)。補到的從 miss 移除"""
    out = []
    for rnd in range(3):
        todo = [m for m in miss if m[0] == "O"]
        if not todo or time.time() - t0 > budget:
            break
        print(f"第 {rnd + 1} 輪補櫃買缺的 {len(todo)} 天")
        time.sleep(60 * (rnd + 1))
        for m in todo:
            if time.time() - t0 > budget: break
            d = date.fromisoformat(m[1])
            try:
                otc = fetch_otc(d, names)
            except Exception as e:
                otc = {}; print("  ⚠", d, e)
            if otc:
                out += [[d.isoformat(), code] + v for code, v in otc.items()]
                miss.remove(m); print("  ✔", d, len(otc))
            time.sleep(SLEEP * 3)
    return out


def fill(year, budget=16000):
    """已經補好的年份:找出有上市、沒上櫃的交易日,重抓櫃買,結果寫到 data/parts/(再用 --merge 存回)"""
    t0 = time.time()
    os.makedirs(PARTS, exist_ok=True)
    src = f"{DIR}/{year}.csv.gz"
    with gzip.open(src, "rt", encoding="utf-8") as f:
        rows = [r for r in csv.reader(f)][1:]
    tw = {r[0] for r in rows if r[1][0] == "T"}; otc = {r[0] for r in rows if r[1][0] == "O"}
    miss = [("O", x) for x in sorted(tw - otc) if date.fromisoformat(x) >= OTC_FROM]
    print(f"{year}: 缺櫃買 {len(miss)} 天", [m[1] for m in miss])
    names = {}
    rows += _retry_otc(miss, names, t0 - 60, budget)
    rows.sort(key=lambda r: (r[0], r[1]))
    _w([[None if v == "" else v for v in r] for r in rows], f"{PARTS}/stk_{year}.csv.gz")
    if os.path.exists(f"{DIR}/xr/{year}.json"):
        shutil.copy(f"{DIR}/xr/{year}.json", f"{PARTS}/xr_{year}.json")
    days = len(tw)
    json.dump({"year": year, "days": days, "rows": len(rows), "last": max(tw) if tw else "",
               "complete": True, "missing": miss, "names": names},
              open(f"{PARTS}/meta_{year}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{year}: 補完後還缺 {len(miss)} 天", [m[1] for m in miss])


def merge():
    os.makedirs(f"{DIR}/xr", exist_ok=True)
    npath = f"{DIR}/names.json"
    names = json.load(open(npath, encoding="utf-8")) if os.path.exists(npath) else {}
    report = []
    for m in sorted(glob.glob(f"{PARTS}/meta_*.json")):
        meta = json.load(open(m, encoding="utf-8"))
        y = meta["year"]
        if meta["rows"] == 0:
            report.append(f"{y}: 沒有資料,略過"); continue
        shutil.copy(f"{PARTS}/stk_{y}.csv.gz", f"{DIR}/{y}.csv.gz")
        if os.path.exists(f"{PARTS}/xr_{y}.json"):
            shutil.copy(f"{PARTS}/xr_{y}.json", f"{DIR}/xr/{y}.json")
        names.update(meta.get("names") or {})
        report.append(f"{y}: {meta['days']} 天 {meta['rows']} 筆 到 {meta['last']} 完成={meta['complete']} 缺={len(meta['missing'])}"
                      + (f" {meta['missing'][:5]}" if meta["missing"] else ""))
    json.dump(names, open(npath, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True)
    rep = "\n".join(report)
    print(rep)
    open(f"{DIR}/backfill_report.txt", "w", encoding="utf-8").write(datetime.now(TPE).strftime("%Y-%m-%d %H:%M\n") + rep + "\n")


def update(budget=240):
    """每日更新:把今年檔案補到最新交易日;今年的除權息、減資表每天重抓一次。回傳最後資料日"""
    t0 = time.time()
    os.makedirs(f"{DIR}/xr", exist_ok=True)
    now = datetime.now(TPE)
    y = now.year
    path = f"{DIR}/{y}.csv.gz"
    rows = []
    if os.path.exists(path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            rows = [r for r in csv.reader(f)][1:]
    last = max((r[0] for r in rows), default=None)
    if last is None:                                       # 新的一年:從上一年最後一天之後開始
        prev = f"{DIR}/{y - 1}.csv.gz"
        last = f"{y - 1}-12-31"
        if os.path.exists(prev):
            with gzip.open(prev, "rt", encoding="utf-8") as f:
                last = max(r[0] for r in list(csv.reader(f))[1:])
    d = max(date.fromisoformat(last) + timedelta(days=1), date(y, 1, 1))
    end = now.date() if now.hour >= 15 else now.date() - timedelta(days=1)
    names, added = {}, 0
    npath = f"{DIR}/names.json"
    while d <= end and time.time() - t0 < budget:
        if d.weekday() < 5:
            tw = fetch_tw(d, names); time.sleep(SLEEP)
            if tw:
                otc = {}
                try:
                    otc = fetch_otc(d, names)
                except Exception as e:
                    print("⚠ 櫃買", d, e)
                if not otc:
                    print("⚠ 櫃買沒有資料,先停在", d - timedelta(days=1)); break      # 明天再補,不留洞
                time.sleep(SLEEP)
                for code, v in list(tw.items()) + list(otc.items()):
                    rows.append([d.isoformat(), code] + v)
                added += 1
            elif d == end:
                break
        d += timedelta(days=1)
    if added:
        _w([[None if v == "" else v for v in r] for r in rows], path)
        nm = json.load(open(npath, encoding="utf-8")) if os.path.exists(npath) else {}
        nm.update(names); json.dump(nm, open(npath, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True)
    xp, stamp = f"{DIR}/xr/{y}.json", f"{DIR}/xr/last.txt"
    if added or not os.path.exists(xp) or (open(stamp).read().strip() if os.path.exists(stamp) else "") != now.strftime("%Y-%m-%d"):
        if time.time() - t0 < budget:
            json.dump(fetch_xr(y), open(xp, "w", encoding="utf-8"), ensure_ascii=False)
            open(stamp, "w").write(now.strftime("%Y-%m-%d"))
    lastd = max((r[0] for r in rows), default=last)
    print(f"個股日K:新增 {added} 天,最後 {lastd}")
    return lastd


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--chunk" in a:
        b = int(a[a.index("--budget") + 1]) if "--budget" in a else 16000
        run_chunk(int(a[a.index("--chunk") + 1]), b)
    elif "--fill" in a:
        fill(int(a[a.index("--fill") + 1]))
    elif "--update" in a:
        update()
    elif "--merge" in a:
        merge()
