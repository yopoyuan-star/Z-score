"""全市場個股法人籌碼(上市 + 上櫃)回補,給裸K選股回測用(投信連買、買超佔股本等)。

資料放在 data/chip/YYYY.csv.gz:每個交易日每檔一列
  date,code,fi,it,dl,qfii,sh
  fi=外資(含陸資,不含外資自營商)買賣超股數、it=投信買賣超股數、dl=自營商買賣超股數(自行+避險)
  qfii=外資持股比率%(只有上市)、sh=發行股數(只有上市;上櫃的發行股數在 data/stk 的 sh 欄)
來源:證交所 T86(2012/5 起)、MI_QFIIS(外資持股);櫃買中心三大法人日報
用法:python chip.py --chunk 2015 / --fill 2015 / --merge / --update
"""
import csv, gzip, json, os, re, shutil, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0"}
SLEEP = 3.5
DIR, PARTS = "data/chip", "data/parts"
HEAD = ["date", "code", "fi", "it", "dl", "qfii", "sh"]
T86_FROM = date(2012, 5, 2)


STAT = {}                                                            # 各網址 成功/失敗/秒數,印出來找慢在哪


def _get(url, timeout=30, tries=4):
    err = None; key = url.split("?")[0].rsplit("/", 1)[-1][:24]
    st = STAT.setdefault(key, [0, 0, 0.0])
    for k in range(tries):
        t = time.time()
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "ignore")
            st[2] += time.time() - t
            try: js = json.loads(raw)
            except Exception:                                        # 回 HTML = 多半被證交所暫時封鎖,等久一點
                err = f"非 JSON:{raw[:60]!r}"; st[1] += 1; print("  ⚠", key, err); time.sleep(90); continue
            st[0] += 1; return js
        except Exception as e:
            st[1] += 1; st[2] += time.time() - t
            err = e; time.sleep(8 * (k + 1))
    raise RuntimeError(f"{url[:90]} → {err}")


def _stat():
    return "  ".join(f"{k}:成功{v[0]}/失敗{v[1]}/{v[2] / max(v[0] + v[1], 1):.1f}s" for k, v in STAT.items())


def _num(v):
    try: return float(re.sub(r"<[^>]*>", "", str(v)).replace(",", "").strip())
    except Exception: return None


def _ok(c):
    c = str(c).strip()
    return len(c) == 4 and c.isdigit() and not c.startswith("0") and not c.startswith("91")


def _col(fields, inc, exc=()):
    for i, f in enumerate(fields):
        s = re.sub(r"\s", "", str(f))
        if all(k in s for k in inc) and not any(k in s for k in exc): return i
    return None


def _fi(fields):
    """外資(不含外資自營商)買賣超欄"""
    for i, f in enumerate(fields):
        s = re.sub(r"\s", "", str(f))
        if "買賣超" in s and ("外陸資" in s or "外資" in s) and not s.startswith("外資自營商") and "外資自營商買賣超" not in s.replace("(不含外資自營商)", "").replace("不含外資自營商", ""):
            return i
    return None


def _tables(js):
    t = [(x.get("fields"), x.get("data")) for x in js.get("tables", []) if isinstance(x, dict)]
    if js.get("fields"): t.append((js.get("fields"), js.get("data")))
    return [(f, d) for f, d in t if f and d]


def fetch_t86(d):
    """上市三大法人:{代號: [fi, it, dl]}"""
    js = _get(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json")
    if js.get("stat") not in (None, "OK"): return {}
    for f, rows in _tables(js):
        ic = _col(f, ["代號"])
        ifi = _fi(f)
        iit = _col(f, ["投信買賣超"])
        idl = _col(f, ["自營商買賣超股數"], ("外資", "自行", "避險"))
        if idl is None: idl = _col(f, ["自營商買賣超"], ("外資", "自行", "避險"))
        if ic is None or iit is None: continue
        out = {}
        for r in rows:
            if len(r) > ic and _ok(r[ic]):
                g = lambda i: _num(r[i]) if i is not None and i < len(r) else None
                out["T" + str(r[ic]).strip()] = [g(ifi), g(iit), g(idl)]
        if len(out) > 100: return out
    return {}


def fetch_qfii(d):
    """上市外資持股:{代號: [持股比率%, 發行股數]}"""
    js = _get(f"https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json")
    if js.get("stat") not in (None, "OK"): return {}
    for f, rows in _tables(js):
        ic, isr, ish = _col(f, ["代號"]), _col(f, ["持股比率"], ("尚可", "上限")), _col(f, ["發行股數"])
        if ic is None or isr is None: continue
        out = {}
        for r in rows:
            if len(r) > ic and _ok(r[ic]):
                out["T" + str(r[ic]).strip()] = [_num(r[isr]), _num(r[ish]) if ish is not None else None]
        if len(out) > 100: return out
    return {}


SAMPLE = {}


def _otc_rows(js, d):
    """櫃買新格式(2025 起新舊網址都一樣):tables[0] 欄位只寫「買進股數/賣出股數/買賣超股數」沒有分組名稱,依位置取:
    0 代號、1 名稱、2~4 外資及陸資(不含外資自營商)、5~7 外資自營商、8~10 外資合計、11~13 投信、…、倒數第 2 = 自營商合計買賣超、最後 = 三大法人合計"""
    out = {}
    for t in js.get("tables", []) if isinstance(js, dict) else []:
        if not isinstance(t, dict): continue
        jd = re.sub(r"\D", "", str(t.get("date") or js.get("date") or ""))
        if jd and jd not in (f"{d:%Y%m%d}", f"{d.year - 1911}{d:%m%d}"): continue          # 非交易日會回最近一天,丟掉
        for r in t.get("data") or []:
            if len(r) < 23 or not _ok(r[0]): continue
            fi, it, dl, tot = _num(r[4]), _num(r[13]), _num(r[-2]), _num(r[-1])
            if None not in (fi, it, dl, tot) and abs(fi + it + dl - tot) > 2:             # 位置不對就整張不要(格式又變了)
                SAMPLE.setdefault("bad_row", r); return {}
            out["O" + str(r[0]).strip()] = [fi, it, dl]
        if out: SAMPLE.setdefault("otc_row", t["data"][0]); return out
    rows = js.get("aaData") or [] if isinstance(js, dict) else []                         # 更早的舊格式
    for r in rows:
        if not _ok(r[0]): continue
        n = len(r)
        if n >= 24: out["O" + r[0]] = [_num(r[4]), _num(r[13]), _num(r[22])]
        elif n >= 9: out["O" + r[0]] = [_num(r[4]), _num(r[7]), _num(r[8])]
    return out


def fetch_otc(d):
    """上櫃三大法人:{代號: [fi, it, dl]};先試新網址,再試舊網址(兩者現在回一樣的格式)"""
    for u, tr in ((f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={d:%Y/%m/%d}&response=json", 2),
                  (f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={d.year - 1911}/{d:%m/%d}", 3)):
        try:
            out = _otc_rows(_get(u, timeout=40, tries=tr), d)
            if len(out) > 100: return out
        except Exception as e:
            print("  櫃買法人失敗", d, str(e)[:120])
    return {}


def _w(rows, path):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(HEAD)
        for r in rows:
            w.writerow(["" if v is None or v == "" else (int(v) if isinstance(v, float) and v.is_integer() else v) for v in r])


def _day(d):
    t = fetch_t86(d) if d >= T86_FROM else {}
    time.sleep(SLEEP)
    if not t: return None
    q = {}
    try: q = fetch_qfii(d)
    except Exception as e: print("  外資持股失敗", d, e)
    time.sleep(SLEEP)
    o = {}
    try: o = fetch_otc(d)
    except Exception as e: print("  櫃買法人失敗", d, e)
    time.sleep(SLEEP)
    rows = [[d.isoformat(), c] + v + (q.get(c) or [None, None]) for c, v in t.items()]
    rows += [[d.isoformat(), c] + v + [None, None] for c, v in o.items()]
    return rows, bool(o)


def _save(year, rows, miss):
    rows = sorted(rows, key=lambda x: (x[0], x[1]))
    _w(rows, f"{PARTS}/chip_{year}.csv.gz")
    json.dump({"year": year, "days": len({x[0] for x in rows}), "rows": len(rows), "missing": miss, "sample": SAMPLE},
              open(f"{PARTS}/chipmeta_{year}.json", "w", encoding="utf-8"), ensure_ascii=False)


def run_chunk(year, budget=16000, days=None):
    t0 = time.time(); os.makedirs(PARTS, exist_ok=True)
    now = datetime.now(TPE); today = now.date() if now.hour >= 18 else now.date() - timedelta(days=1)
    d, end = max(date(year, 1, 1), T86_FROM), min(date(year, 12, 31), today)
    todo = days or []
    if not days:
        while d <= end:
            if d.weekday() < 5: todo.append(d)
            d += timedelta(days=1)
    rows, miss, n = [], [], 0
    for d in todo:
        if time.time() - t0 > budget: miss.append(d.isoformat()); continue
        try:
            r = _day(d)
            if r is None: continue
            rows += r[0]; n += 1
            if not r[1]: miss.append(d.isoformat())
            if n % 20 == 1:
                print(d, len(r[0]), "筆", f"{time.time() - t0:.0f}s", _stat(), flush=True)
                _save(year, rows, miss + [x.isoformat() for x in todo if x > d])     # 中途存檔:被砍掉也有部分結果
        except Exception as e:
            print("⚠", d, e); miss.append(d.isoformat()); time.sleep(30)
    for rnd in range(2):                                         # 缺的日子(多半是櫃買連不上)再補兩輪
        if not miss or time.time() - t0 > budget + 1500: break
        time.sleep(60 * (rnd + 1)); again = []
        for ds in miss:
            if time.time() - t0 > budget + 1500: again.append(ds); continue
            dd = date.fromisoformat(ds)
            try:
                r = _day(dd)
                if r and r[1]:
                    rows = [x for x in rows if x[0] != ds] + r[0]
                else: again.append(ds)
            except Exception: again.append(ds)
        miss = again
    _save(year, rows, miss)
    print(_stat())
    print(f"{year}: {len({x[0] for x in rows})} 天 {len(rows)} 筆,缺 {len(miss)} 天", miss[:10])
    for x in [x for x in rows if x[1] in ("T2330", "O5483")][:4]: print("  ", x)


def fill(year):
    """已補好的年份:找出有上市、沒上櫃的日子重抓"""
    with gzip.open(f"{DIR}/{year}.csv.gz", "rt", encoding="utf-8") as f:
        rows = list(csv.reader(f))[1:]
    tw = {r[0] for r in rows if r[1][0] == "T"}; ot = {r[0] for r in rows if r[1][0] == "O"}
    days = [date.fromisoformat(x) for x in sorted(tw - ot)]
    print(year, "缺櫃買", len(days), "天")
    keep = [r for r in rows if r[0] not in {d.isoformat() for d in days}]
    run_chunk(year, days=days)
    with gzip.open(f"{PARTS}/chip_{year}.csv.gz", "rt", encoding="utf-8") as f:
        new = list(csv.reader(f))[1:]
    allr = sorted(keep + new, key=lambda x: (x[0], x[1]))
    _w([[None if v == "" else v for v in r] for r in allr], f"{PARTS}/chip_{year}.csv.gz")
    m = json.load(open(f"{PARTS}/chipmeta_{year}.json", encoding="utf-8")); m["rows"] = len(allr); m["days"] = len({r[0] for r in allr})
    json.dump(m, open(f"{PARTS}/chipmeta_{year}.json", "w", encoding="utf-8"), ensure_ascii=False)


def merge():
    os.makedirs(DIR, exist_ok=True); rep = []
    for m in sorted(os.listdir(PARTS)) if os.path.isdir(PARTS) else []:
        if not m.startswith("chipmeta_"): continue
        meta = json.load(open(f"{PARTS}/{m}", encoding="utf-8")); y = meta["year"]
        if meta["rows"]:
            shutil.copy(f"{PARTS}/chip_{y}.csv.gz", f"{DIR}/{y}.csv.gz")
        rep.append(f"{y}: {meta['days']} 天 {meta['rows']} 筆 缺 {len(meta['missing'])} {meta['missing'][:5]} 樣本 {json.dumps(meta.get('sample'), ensure_ascii=False)[:300]}")
    print("\n".join(rep))
    open(f"{DIR}/backfill_report.txt", "w", encoding="utf-8").write(datetime.now(TPE).strftime("%Y-%m-%d %H:%M\n") + "\n".join(rep) + "\n")


def update(budget=240):
    """每日:從最後一天接著補到最新交易日,跨年也接得上(去年沒補完的先補去年檔);每補完一天就存檔"""
    t0 = time.time(); os.makedirs(DIR, exist_ok=True)
    now = datetime.now(TPE); F = {}
    def load(y):
        if y not in F:
            p = f"{DIR}/{y}.csv.gz"; F[y] = []
            if os.path.exists(p):
                with gzip.open(p, "rt", encoding="utf-8") as f: F[y] = list(csv.reader(f))[1:]
        return F[y]
    ys = sorted(int(f[:4]) for f in os.listdir(DIR) if re.fullmatch(r"\d{4}\.csv\.gz", f))
    last = max((r[0] for r in load(ys[-1])), default=f"{ys[-1] - 1}-12-31") if ys else f"{now.year - 1}-12-31"
    d = date.fromisoformat(last) + timedelta(days=1); end = now.date() if now.hour >= 17 else now.date() - timedelta(days=1); added = 0
    while d <= end and time.time() - t0 < budget:
        if d.weekday() < 5:
            try: r = _day(d)
            except Exception as e: print("⚠ 法人籌碼停在", d, e); break
            if r:
                if not r[1]: print("⚠ 櫃買法人還沒有資料,停在", d - timedelta(days=1)); break
                R = load(d.year); R += r[0]; added += 1; last = d.isoformat()
                p = f"{DIR}/{d.year}.csv.gz"; _w([[None if v == "" else v for v in x] for x in R], p + ".tmp"); os.replace(p + ".tmp", p)
        d += timedelta(days=1)
    print(f"法人籌碼:新增 {added} 天,最後 {last}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--chunk" in a: run_chunk(int(a[a.index("--chunk") + 1]), int(a[a.index("--budget") + 1]) if "--budget" in a else 16000)
    elif "--fill" in a: fill(int(a[a.index("--fill") + 1]))
    elif "--merge" in a: merge()
    elif "--update" in a: update()
