"""台股廣度:每天統計上市+上櫃普通股(4 碼、非 0 開頭)中,收盤站上自己 20 日均線(月線)與 60 日均線(季線)的比例。

資料:
  data/breadth.csv        每日結果 Date,total,above,pct(月線),total60,above60,pct60(季線),tw_total,tw_above,otc_total,otc_above
  data/breadth_state.json 最後處理日 + 每檔最近 60 個收盤(用來算下一天的 MA20/MA60)

用法:
  python breadth.py --budget 3000      補歷史(依日期往後補,最多跑 3000 秒;下次再接著補)
  build.py 每天呼叫 update(budget=240),只在歷史補完後才補當天
"""
import argparse
import csv
import json
import os
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
START = date(2009, 9, 1)                    # 歷史從這天開始補(多抓 4 個月,讓 2010 年起就有季線廣度)
CSV_PATH, STATE_PATH = "data/breadth.csv", "data/breadth_state.json"
N, N60 = 20, 60
SLEEP = 3.2                                 # 證交所/櫃買中心不能抓太快
UA = {"User-Agent": "Mozilla/5.0"}


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore"))


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if x > 0 else None
    except Exception:
        return None


def _ok_code(c):
    c = str(c).strip()
    return len(c) == 4 and c.isdigit() and not c.startswith("0")


def _pick(tables, key_code, key_close):
    """在多個表格中找出有「代號」與「收盤」欄位的那一個,回傳 {代號: 收盤}"""
    for fields, data in tables:
        if not fields or not data:
            continue
        try:
            ic = next(i for i, f in enumerate(fields) if key_code in str(f))
            ip = next(i for i, f in enumerate(fields) if key_close in str(f))
        except StopIteration:
            continue
        out = {}
        for r in data:
            if len(r) > max(ic, ip) and _ok_code(r[ic]):
                v = _num(r[ip])
                if v: out["T" + str(r[ic]).strip()] = v
        if len(out) > 100:
            return out
    return {}


def fetch_twse(d):
    """上市:回傳 {代號: 收盤};當天休市/尚未公布回傳 {};連線失敗丟例外"""
    js = _get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json")
    if js.get("stat") not in (None, "OK"):
        return {}
    tables = [(t.get("fields"), t.get("data")) for t in js.get("tables", []) if isinstance(t, dict)]
    tables += [(js.get(f"fields{i}"), js.get(f"data{i}")) for i in range(1, 12)]          # 舊格式
    return _pick(tables, "證券代號", "收盤價")


def fetch_tpex(d, fast=False):
    """上櫃:回傳 {代號: 收盤};先試新網址,再試舊網址。fast=True(補歷史用):只試新網址、15 秒逾時"""
    err = None
    try:
        js = _get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d:%Y/%m/%d}&type=EW&response=json", timeout=15 if fast else 30)
        tables = [(t.get("fields"), t.get("data")) for t in js.get("tables", []) if isinstance(t, dict)]
        out = _pick(tables, "代號", "收盤")
        if out:
            return {"O" + k[1:]: v for k, v in out.items()}
    except Exception as e:
        err = e
    if fast:
        raise RuntimeError(f"櫃買中心抓取失敗: {err or '沒有資料'}")
    try:
        js = _get(f"https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&o=json&d={d.year - 1911}/{d:%m/%d}")
        jd = str(js.get("date") or js.get("reportDate") or "").replace("/", "")
        if jd and jd not in (f"{d:%Y%m%d}", f"{d.year - 1911}{d:%m%d}"):
            return {}                                        # 舊網址查不到的日子會回傳最新一天,不能用(櫃買 2007 年中以前沒有資料)
        rows = js.get("aaData") or (js.get("tables") or [{}])[0].get("data") or []
        out = {}
        for r in rows:
            if len(r) > 2 and _ok_code(r[0]):
                v = _num(r[2])
                if v: out["O" + str(r[0]).strip()] = v
        return out
    except Exception as e:
        raise RuntimeError(f"櫃買中心抓取失敗: {err} / {e}")


_CACHE = {}                                  # 同一次執行內抓過的日子(update 抓過,update_mk 直接用)


OTC_FROM = date(2007, 4, 1)                  # 櫃買中心網站更早沒有每日行情,不用去問(問了只會逾時拖慢)


def _fetch_day(d, soft_otc=False):
    """soft_otc=True(補上市櫃廣度歷史用):櫃買抓 3 次都失敗就當天上櫃留空,不卡住整段"""
    if d in _CACHE:
        return _CACHE[d]
    tw = fetch_twse(d); time.sleep(SLEEP)
    otc = {}
    if tw and d >= OTC_FROM:
        for k in range(2 if soft_otc else 1):
            try:
                otc = fetch_tpex(d, fast=soft_otc); break
            except Exception as e:
                if not soft_otc: raise
                print("⚠ 櫃買", d, e, f"(第 {k + 1} 次)")
                otc = None; time.sleep(6)
        time.sleep(SLEEP)
    _CACHE[d] = (tw, otc)
    return tw, otc


def _load():
    st = {"last": (START - timedelta(days=1)).isoformat(), "hist": {}}
    if os.path.exists(STATE_PATH):
        st = json.load(open(STATE_PATH, encoding="utf-8"))
    return st


def _save(st):
    os.makedirs("data", exist_ok=True)
    json.dump(st, open(STATE_PATH, "w", encoding="utf-8"), separators=(",", ":"))


def _append(row):
    new = not os.path.exists(CSV_PATH)
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new: w.writerow(["Date", "total", "above", "pct", "total60", "above60", "pct60", "tw_total", "tw_above", "otc_total", "otc_above"])
        w.writerow(row)


def _step(st, d, tw, otc):
    """用當天收盤更新每檔最近 60 日,並統計站上 MA20 / MA60 的家數"""
    hist = st["hist"]
    cnt = {"T": [0, 0], "O": [0, 0]}
    c60 = [0, 0]
    for code, px in {**tw, **otc}.items():
        h = hist.get(code, [])
        h.append(round(px, 2)); h = h[-N60:]; hist[code] = h
        if len(h) >= N:
            cnt[code[0]][0] += 1
            cnt[code[0]][1] += px > sum(h[-N:]) / N
        if len(h) == N60:
            c60[0] += 1
            c60[1] += px > sum(h) / N60
    for code in [c for c in hist if c not in tw and c not in otc]:   # 當天沒交易(停牌/下市)的不更新;太久沒更新就刪掉
        if c_stale(st, code): hist.pop(code, None)
    tot, ab = cnt["T"][0] + cnt["O"][0], cnt["T"][1] + cnt["O"][1]
    if tot:
        _append([d.isoformat(), tot, ab, round(ab / tot * 100, 2), c60[0], c60[1], round(c60[1] / c60[0] * 100, 2) if c60[0] else "",
                 cnt["T"][0], cnt["T"][1], cnt["O"][0], cnt["O"][1]])
    st["last"] = d.isoformat()


def c_stale(st, code):
    st.setdefault("miss", {})
    st["miss"][code] = st["miss"].get(code, 0) + 1
    if st["miss"][code] > 60:
        st["miss"].pop(code, None); return True
    return False


def update(budget=3000, until=None, retry=0):
    """從上次處理日的下一天,依序補到 until(預設今天);超過 budget 秒就先存檔結束。回傳最後處理日
    retry>0:抓取失敗時等一下重試(平行補歷史用),不直接結束"""
    t0 = time.time()
    st = _load()
    now = datetime.now(TPE)
    until = until or (now.date() if now.hour >= 15 else now.date() - timedelta(days=1))
    d = date.fromisoformat(st["last"]) + timedelta(days=1)
    n = 0
    while d <= until and time.time() - t0 < budget:
        if d.weekday() >= 5:
            st["last"] = d.isoformat(); d += timedelta(days=1); continue
        tw = otc = None
        for k in range(retry + 1):
            try:
                tw, otc = _fetch_day(d)
                break
            except Exception as e:
                tw = None
                print("⚠ 廣度抓取失敗", d, e, f"(第 {k + 1} 次)")
                if k < retry: time.sleep(20 * (k + 1))
        if tw is None:
            print("→ 下次再補"); break
        if tw:
            _step(st, d, tw, otc); n += 1
            if n % 20 == 0:
                print("廣度已補到", d); _save(st)
        else:
            st["last"] = d.isoformat()                       # 休市
        d += timedelta(days=1)
    _save(st)
    print(f"廣度:本次處理 {n} 個交易日,最後處理日 {st['last']}")
    return st["last"]


def latest():
    """回傳最新一筆 dict 與全部歷史(list of dict);沒有資料回傳 (None, [])"""
    if not os.path.exists(CSV_PATH):
        return None, []
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8")))
    return (rows[-1] if rows else None), rows


def done(max_lag=5):
    """歷史是否已補到最近幾天內(補完後 build.py 才每天跑)"""
    st = _load()
    return (datetime.now(TPE).date() - date.fromisoformat(st["last"])).days <= max_lag


def state(rows, lo=10.0, up=25.0, win=60):
    """季線廣度止跌燈:近 60 日曾 < 10% 且今天回升 > 25% = 紅;近 60 日曾 < 10% 但還沒回升 = 黃。
    全體上市櫃回測 2010~2026(8 次):120 日後 8 次全部上漲、平均 +12.5%,60 日內沒有再跌 10% 以上。
    回傳 (on/wait/off, 說明 html)"""
    r = [x for x in rows if x.get("pct60") not in (None, "")]
    if len(r) < win:
        return "off", "歷史資料補齊中"
    p60 = [float(x["pct60"]) for x in r]; p20 = [float(x["pct"]) for x in r]
    now60, now20, d = p60[-1], p20[-1], r[-1]["Date"]
    k = min(range(len(p60) - win, len(p60)), key=lambda i: p60[i]); low, lowd = p60[k], r[k]["Date"]
    if low < lo and now60 > up:
        return "on", f"<b style='color:#d9534f'>✔ 止跌確認</b>:季線廣度 {lowd[5:].replace('-', '/')} 最低 {low:.1f}% → 今天回升到 <b>{now60:.1f}%</b>(月線 {now20:.0f}%,{d})"
    if low < lo:
        return "wait", (f"季線廣度 {lowd[5:].replace('-', '/')} 最低 {low:.1f}%(極弱),目前 <b>{now60:.1f}%</b>、月線 {now20:.0f}%({d})"
                        f" → 回升到 <b>{up:.0f}%</b> 以上才算止跌確認(還差 {up - now60:.1f} 個百分點)")
    return "off", f"季線廣度 {now60:.1f}%、月線 {now20:.0f}%({d})・近 60 日沒有跌破 {lo:.0f}%"


def run_chunk(year, budget=9000):
    """平行補歷史:只補某一年(前面多算 4 個月暖機),結果寫到 data/parts/"""
    global CSV_PATH, STATE_PATH, START
    os.makedirs("data/parts", exist_ok=True)
    CSV_PATH, STATE_PATH = f"data/parts/breadth_{year}.csv", f"data/parts/state_{year}.json"
    START = date(year - 1, 9, 1)
    for f in (CSV_PATH, STATE_PATH):
        if os.path.exists(f): os.remove(f)
    now = datetime.now(TPE)
    today = now.date() if now.hour >= 15 else now.date() - timedelta(days=1)
    end = min(date(year, 12, 31), today)
    last = update(budget, until=end, retry=6)
    print(f"{year}: 補到 {last}(目標 {end})", "✔" if last >= end.isoformat() else "✘ 沒補完")


def merge(first=2010):
    """把 data/parts/ 各年份合併成 data/breadth.csv;最新一年的 state 當作 breadth_state.json"""
    import glob
    head = ["Date", "total", "above", "pct", "total60", "above60", "pct60", "tw_total", "tw_above", "otc_total", "otc_above"]
    years = sorted(int(f[-8:-4]) for f in glob.glob("data/parts/breadth_*.csv"))
    miss = [y for y in range(first, datetime.now(TPE).year + 1) if y not in years]
    if miss:                                                 # 有年份沒補成功就不合併,免得把現有的 breadth.csv 蓋掉
        print("⚠ 缺少年份,不合併:", miss); raise SystemExit(1)
    rows = [r for r in (list(csv.DictReader(open(CSV_PATH, encoding="utf-8"))) if os.path.exists(CSV_PATH) else [])
            if r["Date"] < f"{first}-01-01"]
    for y in years:
        part = [r for r in csv.DictReader(open(f"data/parts/breadth_{y}.csv", encoding="utf-8")) if r["Date"][:4] == str(y)]
        print(f"{y}: {len(part)} 天", part[0]["Date"] if part else "", "~", part[-1]["Date"] if part else "")
        rows += part
    rows.sort(key=lambda r: r["Date"])
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=head); w.writeheader(); w.writerows(rows)
    if years:
        st = json.load(open(f"data/parts/state_{years[-1]}.json", encoding="utf-8"))
        _save(st)
        print("合併完成,共", len(rows), "天,最後處理日", st["last"])
    missing = [y for y in range(first, datetime.now(TPE).year + 1) if y not in years]
    if missing: print("⚠ 缺少年份:", missing)


# ---------- 上市 / 上櫃 分開的 月線(20)、季線(60)、年線(200)廣度 ----------
# data/breadth_mk.csv:Date, tw20t,tw20a, tw60t,tw60a, tw200t,tw200a, otc20t,otc20a, otc60t,otc60a, otc200t,otc200a(t=有足夠天數的家數,a=收盤站上均線的家數)
# data/mk_closes/YYYY.txt:每個交易日一行「日期<TAB>代號=收盤,…」(只往後加,git 好存);算均線時讀最近 200 行
# data/breadth_mk_last.txt:最後處理日(休市日也會往前推)
# 歷史用 workflow「Backfill breadth MK」平行補(上市 2004/2 起、上櫃 2007 年中起;每年多抓 11 個月暖機)
MK_CSV, MK_DIR, MK_LAST = "data/breadth_mk.csv", "data/mk_closes", "data/breadth_mk_last.txt"
MK_START = date(2022, 2, 1)
MK_NS = (20, 60, 200)
MK_HEAD = ["Date"] + [f"{m}{n}{x}" for m in ("tw", "otc") for n in MK_NS for x in ("t", "a")] + ["twup", "twdn", "otcup", "otcdn"]
# 漲跌停家數:用前後兩天收盤算(漲跌幅限制 2015/6/1 起 10%、以前 7%;因為價格跳動單位,收在漲跌停的漲跌幅最小約 9.5%/6.5%)
_MK = {}                                     # 記憶體中的 {代號: 最近 200 個收盤}、最近 60 天有交易的代號


def _mk_last():
    if os.path.exists(MK_LAST):
        return open(MK_LAST, encoding="utf-8").read().strip()
    return (MK_START - timedelta(days=1)).isoformat()


def _mk_hist():
    """從 mk_closes 讀最近 200 個交易日,重建每檔收盤序列;最近 60 天都沒交易的(下市/長期停牌)不算"""
    if "hist" in _MK:
        return _MK["hist"]
    import glob
    lines = []
    for f in sorted(glob.glob(os.path.join(MK_DIR, "*.txt")))[-3:]:
        lines += [l.rstrip("\n") for l in open(f, encoding="utf-8") if "\t" in l]
    lines = sorted(lines)[-MK_NS[-1]:]
    hist, seen = {}, {}
    for k, l in enumerate(lines):
        for it in l.split("\t", 1)[1].split(","):
            c, _, v = it.partition("=")
            if v:
                hist.setdefault(c, []).append(float(v)); seen[c] = k
    cut = len(lines) - 60
    _MK["hist"] = {c: h for c, h in hist.items() if seen[c] >= cut}
    return _MK["hist"]


def _mk_step(d, tw, otc):
    hist = _mk_hist()
    otc_ok = otc is not None
    if not otc_ok:                                           # 上櫃留空:沿用前一天收盤讓序列不斷,但當天上櫃廣度記 0(畫圖時視為缺值)
        otc = {c: h[-1] for c, h in hist.items() if c[0] == "O" and h}
    px_all = {**tw, **otc}
    cnt = {(m, n): [0, 0] for m in ("T", "O") for n in MK_NS}
    lim = (0.10 if d >= date(2015, 6, 1) else 0.07) - 0.006
    ud = {"T": [0, 0], "O": [0, 0]}
    for code, px in px_all.items():
        h = hist.get(code, [])
        if h and h[-1] > 0:
            r = px / h[-1] - 1
            if r >= lim: ud[code[0]][0] += 1
            elif r <= -lim: ud[code[0]][1] += 1
        h.append(round(px, 2)); h = h[-MK_NS[-1]:]; hist[code] = h
        for n in MK_NS:
            if len(h) >= n:
                c = cnt[(code[0], n)]; c[0] += 1; c[1] += px > sum(h[-n:]) / n
    os.makedirs(MK_DIR, exist_ok=True)
    with open(os.path.join(MK_DIR, f"{d.year}.txt"), "a", encoding="utf-8") as f:
        f.write(d.isoformat() + "\t" + ",".join(f"{c}={round(v, 2):g}" for c, v in sorted(px_all.items())) + "\n")
    if cnt[("T", 20)][0]:
        os.makedirs(os.path.dirname(MK_CSV) or ".", exist_ok=True)
        new = not os.path.exists(MK_CSV)
        with open(MK_CSV, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new: w.writerow(MK_HEAD)
            if not otc_ok:
                for n in MK_NS: cnt[("O", n)] = [0, 0]
                ud["O"] = ["", ""]
            w.writerow([d.isoformat()] + [v for m in ("T", "O") for n in MK_NS for v in cnt[(m, n)]] + ud["T"] + ud["O"])


def _mk_set_last(d):
    os.makedirs(os.path.dirname(MK_LAST) or ".", exist_ok=True)
    open(MK_LAST, "w", encoding="utf-8").write(d.isoformat() if hasattr(d, "isoformat") else str(d))


def update_mk(budget=3000, until=None, retry=0):
    """上市/上櫃分開的 20/60/200 日廣度:從上次處理日的下一天補到 until"""
    t0 = time.time()
    now = datetime.now(TPE)
    until = until or (now.date() if now.hour >= 15 else now.date() - timedelta(days=1))
    d = date.fromisoformat(_mk_last()) + timedelta(days=1)
    n = nmiss = 0
    while d <= until and time.time() - t0 < budget:
        if d.weekday() >= 5:
            _mk_set_last(d); d += timedelta(days=1); continue
        tw = otc = None
        for k in range(retry + 1):
            try:
                tw, otc = _fetch_day(d, soft_otc=True); break
            except Exception as e:
                tw = None
                print("⚠ 上市櫃廣度抓取失敗", d, e, f"(第 {k + 1} 次)")
                if k < retry: time.sleep(min(30 * (k + 1), 180))
        if tw is None:
            print("→ 下次再補"); break
        if tw:
            if otc is None: nmiss += 1; print("⚠ 上櫃留空", d)
            _mk_step(d, tw, otc); n += 1
            if n % 20 == 0: print("上市櫃廣度已補到", d)
        _mk_set_last(d)
        d += timedelta(days=1)
    print(f"上市櫃廣度:本次處理 {n} 個交易日,最後處理日 {_mk_last()}" + (f",其中 {nmiss} 天上櫃抓不到(留空)" if nmiss else ""))
    return _mk_last()


def mk_done(max_lag=5):
    return os.path.exists(MK_CSV) and (datetime.now(TPE).date() - date.fromisoformat(_mk_last())).days <= max_lag


def mk_rows():
    if not os.path.exists(MK_CSV):
        return []
    return list(csv.DictReader(open(MK_CSV, encoding="utf-8")))


def run_chunk_mk(year, budget=9000):
    """平行補上市櫃廣度歷史:輸出某一年(前面多抓 11 個月讓年線 200 日有足夠天數)到 data/parts/"""
    global MK_CSV, MK_DIR, MK_LAST
    import shutil
    base = f"data/parts/mk{year}"
    shutil.rmtree(base, ignore_errors=True); os.makedirs(base)
    MK_CSV, MK_DIR, MK_LAST = f"{base}/breadth_mk.csv", f"{base}/closes", f"{base}/last.txt"
    _MK.clear()
    _mk_set_last(date(year - 1, 2, 1) - timedelta(days=1))
    now = datetime.now(TPE)
    today = now.date() if now.hour >= 15 else now.date() - timedelta(days=1)
    end = min(date(year, 12, 31), today)
    last = update_mk(budget, until=end, retry=10)
    ok = last >= end.isoformat()
    print(f"{year}: 補到 {last}(目標 {end})", "✔" if ok else "✘ 沒補完")
    if not ok:
        raise SystemExit(1)                                  # 這一年失敗:不上傳,合併時保留舊資料,之後可以只重跑這一年


def merge_mk(first=2004):
    """合併 data/parts/mkYYYY(只有補成功的年份才會在這裡);沒在這次補的年份保留 breadth_mk.csv 原本的資料"""
    import glob, shutil
    years = sorted(int(f.split("mk")[-1]) for f in glob.glob("data/parts/mk[0-9]*") if os.path.exists(f + "/breadth_mk.csv"))
    if not years:
        print("⚠ 沒有任何年份補成功,不合併"); raise SystemExit(1)
    rows = [r for r in (list(csv.DictReader(open(MK_CSV, encoding="utf-8"))) if os.path.exists(MK_CSV) else []) if int(r["Date"][:4]) not in years]
    os.makedirs(MK_DIR, exist_ok=True)
    for y in years:
        b = f"data/parts/mk{y}"
        part = [r for r in csv.DictReader(open(f"{b}/breadth_mk.csv", encoding="utf-8")) if r["Date"][:4] == str(y)]
        print(f"{y}: {len(part)} 天", part[0]["Date"] if part else "", "~", part[-1]["Date"] if part else "")
        rows += part
    rows.sort(key=lambda r: r["Date"])
    with open(MK_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MK_HEAD); w.writeheader(); w.writerows(rows)
    have = sorted({int(r["Date"][:4]) for r in rows})
    top = max(have)
    for y in years:                                          # 只留最近 2 年收盤(算均線夠用)
        src = f"data/parts/mk{y}/closes/{y}.txt"
        if os.path.exists(src) and y >= top - 1: shutil.copy(src, f"{MK_DIR}/{y}.txt")
    for f in glob.glob(f"{MK_DIR}/*.txt"):
        if int(os.path.basename(f)[:4]) < top - 1: os.remove(f)
    if top in years:
        _mk_set_last(open(f"data/parts/mk{top}/last.txt", encoding="utf-8").read().strip())
    print("上市櫃廣度合併完成,共", len(rows), "天,最後處理日", _mk_last())
    miss = [y for y in range(first, datetime.now(TPE).year + 1) if y not in have]
    if miss: print("⚠ 還缺的年份(請只重跑這幾年):", miss)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=3000)
    ap.add_argument("--chunk", type=int, help="平行補歷史:只補這一年")
    ap.add_argument("--merge", action="store_true", help="合併 data/parts/ 的各年份")
    ap.add_argument("--mk", action="store_true", help="上市/上櫃 20/60/200 日廣度(配合 --chunk / --merge)")
    a = ap.parse_args()
    if a.mk and a.chunk: run_chunk_mk(a.chunk, a.budget if a.budget != 3000 else 9000)
    elif a.mk and a.merge: merge_mk()
    elif a.mk: update_mk(a.budget)
    elif a.chunk: run_chunk(a.chunk, a.budget if a.budget != 3000 else 9000)
    elif a.merge: merge()
    else: update(a.budget)
