"""試抓景氣循環股要用的資料來源,原始回應存 data/cyc_probe/(給 Claude 判斷哪些能用)"""
import os, urllib.request, time

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}
os.makedirs("data/cyc_probe", exist_ok=True)
T = {
    # 月營收(公開資訊觀測站,上市/上櫃,全部公司一個檔)
    "mops_sii_11511": "https://mops.twse.com.tw/nas/t21/sii/t21sc03_115_11_0.html",
    "mops_sii_9001": "https://mops.twse.com.tw/nas/t21/sii/t21sc03_90_1_0.html",
    "mops_otc_11511": "https://mops.twse.com.tw/nas/t21/otc/t21sc03_115_11_0.html",
    "twse_openapi_rev": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
    # DRAM 現貨價
    "trendforce_dram_spot": "https://www.trendforce.com/price/dram/dram_spot",
    "dramexchange_home": "https://www.dramexchange.com/",
    # 貨櫃運價 SCFI
    "sse_scfi_en": "https://en.sse.net.cn/indices/scfinew.jsp",
    "sse_scfi_cn": "https://www.sse.net.cn/index/singleIndex?indexType=scfi",
    "sse_scfi_api": "https://www.sse.net.cn/index/indexData/getHistoryIndexData?indexType=scfi",
    # 散裝 BDI
    "stooq_bdi": "https://stooq.com/q/d/l/?s=^bdi&i=d",
    "investing_bdi": "https://www.investing.com/indices/baltic-dry-historical-data",
    "te_bdi": "https://tradingeconomics.com/commodity/baltic",
    # 美光(DRAM 景氣參考)
    "yahoo_mu": "https://query1.finance.yahoo.com/v8/finance/chart/MU?range=max&interval=1mo",
}
out = []
for k, u in T.items():
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read()
        open(f"data/cyc_probe/{k}.txt", "wb").write(b[:400000])
        out.append(f"✔ {k} {len(b)} bytes")
    except Exception as e:
        out.append(f"✘ {k} {str(e)[:120]}")
    print(out[-1]); time.sleep(2)
open("data/cyc_probe/result.txt", "w", encoding="utf-8").write("\n".join(out))
