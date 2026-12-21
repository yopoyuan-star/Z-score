"""基金 / ETF 資料來源探測(只跑一次):逐一試抓候選網址,把狀態和前段內容存到 data/fund_probe/,
用來決定正式版要用哪個來源。不會改動任何網頁或其他資料。"""
import os, ssl, time, urllib.request, json

OUT = "data/fund_probe"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CAND = [
    # ---- 第 2 輪:鉅亨淨值歷史、排序分頁;Yahoo 日資料;MoneyDJ 淨值表 ----
    ("c_nav_t1", "https://fund.api.cnyes.com/fund/api/v1/funds/A42026/nav?format=table&page=1"),
    ("c_nav_c1", "https://fund.api.cnyes.com/fund/api/v1/funds/A42026/nav?format=chart"),
    ("c_nav_t2", "https://fund.api.cnyes.com/fund/api/v2/funds/A42026/nav?format=table&page=1"),
    ("c_nav_rng", "https://fund.api.cnyes.com/fund/api/v1/funds/A42026/nav?format=table&page=1&startAt=1420070400&endAt=1797523200"),
    ("c_nav_off", "https://fund.api.cnyes.com/fund/api/v1/funds/B32,018/nav?format=table&page=1"),
    ("c_detail", "https://fund.api.cnyes.com/fund/api/v1/funds/A42026"),
    ("c_perf", "https://fund.api.cnyes.com/fund/api/v1/funds/A42026/performance"),
    ("c_search_p2", "https://fund.api.cnyes.com/fund/api/v2/search/fund?page=2"),
    ("c_search_full", "https://fund.api.cnyes.com/fund/api/v2/search/fund?page=1&order=return1Year&sort=desc"),
    ("c_search_fields", "https://fund.api.cnyes.com/fund/api/v2/search/fund?page=1&fields=categoryAbbr,displayNameLocal,return1Year,return3Month,return6Month,inceptionDate,investmentArea&order=return1Year&sort=desc"),
    ("c_invest_page", "https://invest.cnyes.com/funds/search"),
    ("y_0050_daily", "https://query1.finance.yahoo.com/v8/finance/chart/0050.TW?period1=0&period2=9999999999&interval=1d&events=div"),
    ("mdj_navtbl", "https://www.moneydj.com/funddj/yp/yp011000.djhtm?a=SHZL5"),
]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-TW,zh;q=0.9"})
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
            b = r.read(); return r.status, r.headers.get("Content-Type", ""), b
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", e.read()[:4000]
    except Exception as e:
        try:                                            # 證交所憑證有時驗不過 → 不驗證再試一次(只讀公開資料)
            ctx = ssl._create_unverified_context()
            with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
                b = r.read(); return r.status, r.headers.get("Content-Type", "") + " (unverified ssl)", b
        except Exception as e2:
            return -1, "", f"{type(e).__name__}: {e} / {type(e2).__name__}: {e2}".encode()


def main():
    os.makedirs(OUT, exist_ok=True)
    summary = []
    for name, url in CAND:
        t = time.time(); st, ct, b = get(url); dt = time.time() - t
        for enc in ("utf-8", "big5", "cp950"):
            try:
                txt = b.decode(enc); break
            except Exception:
                txt = None
        if txt is None:
            txt = b.decode("utf-8", "replace")
        with open(f"{OUT}/{name}.txt", "w", encoding="utf-8") as f:
            f.write(f"URL: {url}\nSTATUS: {st}\nTYPE: {ct}\nBYTES: {len(b)}\nSECONDS: {dt:.1f}\n\n")
            f.write(txt[:300000])
        summary.append(dict(name=name, status=st, bytes=len(b), type=ct, sec=round(dt, 1)))
        print(f"{name:16s} {st} {len(b):>9,d} bytes {dt:4.1f}s {ct}")
        time.sleep(1)
    json.dump(summary, open(f"{OUT}/_summary.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
