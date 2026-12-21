"""基金 / ETF 資料來源探測(只跑一次):逐一試抓候選網址,把狀態和前段內容存到 data/fund_probe/,
用來決定正式版要用哪個來源。不會改動任何網頁或其他資料。"""
import os, ssl, time, urllib.request, json

OUT = "data/fund_probe"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CAND = [
    # ---- ETF 清單 ----
    ("etf_list_mis", "https://mis.twse.com.tw/stock/data/all_etf.txt"),
    ("twse_day_all", "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"),
    ("tpex_quotes", "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"),
    ("twse_etf_rank", "https://www.twse.com.tw/rwd/zh/ETFortune/ajaxProductsResult?response=json"),
    # ---- ETF 價格歷史(含配息調整)----
    ("yahoo_0050", "https://query1.finance.yahoo.com/v8/finance/chart/0050.TW?range=max&interval=1d&events=div"),
    ("yahoo_00679B", "https://query1.finance.yahoo.com/v8/finance/chart/00679B.TWO?range=5y&interval=1d&events=div"),
    # ---- 基金:MoneyDJ ----
    ("mdj_perf", "https://www.moneydj.com/funddj/yp/yp012000.djhtm?a=SHZL5"),
    ("mdj_basic", "https://www.moneydj.com/funddj/ya/yp010000.djhtm?a=SHZL5"),
    ("mdj_nav1", "https://www.moneydj.com/funddj/yp/yp013000.djhtm?a=SHZL5"),
    ("mdj_nav2", "https://www.moneydj.com/funddj/bcd/tBCDNavList.djbcd?a=SHZL5&B=2016-01-01&C=2026-12-31"),
    ("mdj_rank_dom", "https://www.moneydj.com/funddj/yb/YP303000.djhtm"),
    ("mdj_rank_off", "https://www.moneydj.com/funddj/yb/YP303001.djhtm"),
    # ---- 基金:鉅亨 ----
    ("cnyes_search", "https://fund.api.cnyes.com/fund/api/v2/search/fund?order=return1Year&sort=desc&page=1"),
    ("cnyes_search1", "https://fund.api.cnyes.com/fund/api/v1/search/fund?order=return1Year&sort=desc&page=1"),
    ("cnyes_page", "https://fund.cnyes.com/search/"),
    # ---- 基金:基金資訊觀測站 / 投信投顧公會 ----
    ("fundclear", "https://www.fundclear.com.tw/"),
    ("sitca", "https://www.sitca.org.tw/ROC/Industry/IN2629.aspx?pid=IN22601_04"),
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
            f.write(txt[:12000])
        summary.append(dict(name=name, status=st, bytes=len(b), type=ct, sec=round(dt, 1)))
        print(f"{name:16s} {st} {len(b):>9,d} bytes {dt:4.1f}s {ct}")
        time.sleep(1)
    json.dump(summary, open(f"{OUT}/_summary.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
