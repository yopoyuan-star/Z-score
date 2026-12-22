"""景氣循環報價每日收集(免費來源只有當天/當週,從現在起累積)
  data/cyc/dram.csv  date,item,avg,high,low   TrendForce DRAM 現貨價(每天)
  data/cyc/scfi.csv  date,item,value          上海航交所 SCFI 綜合指數與各航線(每週五)
  data/cyc/bdi.csv   date,value               波羅的海乾散貨指數(TradingEconomics 頁面上的最新值)
"""
import csv, json, os, re, urllib.request
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
D = "data/cyc"


def _get(url, timeout=40):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "ignore")


def _append(path, head, rows, key):
    os.makedirs(D, exist_ok=True)
    old = list(csv.DictReader(open(path, encoding="utf-8"))) if os.path.exists(path) else []
    m = {tuple(r[k] for k in key): r for r in old}
    n0 = len(m)
    for r in rows: m[tuple(str(r[k]) for k in key)] = {k: r[k] for k in head}
    out = sorted(m.values(), key=lambda r: tuple(str(r[k]) for k in key))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=head); w.writeheader(); w.writerows(out)
    return len(m) - n0


def dram():
    t = _get("https://www.trendforce.com/price/dram/dram_spot")
    m = re.search(r"Last Update (\d{4}-\d{2}-\d{2})", t)
    if not m: return 0
    d = m.group(1)
    tb = t[t.find("price-table"):]; tb = tb[:tb.find("</table>")]                       # 第一張表 = DRAM 現貨
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", tb, flags=re.S):
        nm = re.search(r"<span[^>]*>([^<]+)</span>", tr)
        nums = re.findall(r'class="lcd-num-l">([\d.,]+)<', tr)
        if nm and len(nums) >= 5:
            rows.append(dict(date=d, item=nm.group(1).strip(), avg=nums[4], high=nums[0], low=nums[1]))
    return _append(f"{D}/dram.csv", ["date", "item", "avg", "high", "low"], rows, ["date", "item"])


def scfi():
    js = json.loads(_get("https://en.sse.net.cn/currentIndex?indexName=scfi"))["data"]
    rows = []
    for which, dk in (("currentContent", "currentDate"), ("lastContent", "lastDate")):
        for x in js.get("lineDataList") or []:
            v = x.get(which)
            if v is None: continue
            nm = "SCFI" if x.get("dataItemTypeName") == "SCFI_T" else (x.get("properties") or {}).get("lineName_EN", "")
            rows.append(dict(date=js[dk], item=nm, value=v))
    return _append(f"{D}/scfi.csv", ["date", "item", "value"], rows, ["date", "item"])


def bdi():
    t = _get("https://tradingeconomics.com/commodity/baltic")
    m = re.search(r'"last":\s*([\d.]+)', t)
    if not m: return 0
    d = datetime.now(timezone.utc) - timedelta(hours=20)                              # 倫敦收盤日(台灣早上跑時是前一天)
    while d.weekday() >= 5: d -= timedelta(days=1)
    return _append(f"{D}/bdi.csv", ["date", "value"], [dict(date=f"{d:%Y-%m-%d}", value=float(m.group(1)))], ["date"])


def update():
    for nm, f in (("DRAM 現貨價", dram), ("SCFI", scfi), ("BDI", bdi)):
        try: print(nm, "新增", f(), "筆")
        except Exception as e: print(nm, "抓取失敗", e)


if __name__ == "__main__":
    update()
