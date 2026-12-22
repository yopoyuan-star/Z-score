"""試抓景氣循環股要用的資料來源,原始回應存 data/cyc_probe/(給 Claude 判斷哪些能用)"""
import os, urllib.request, time

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}
os.makedirs("data/cyc_probe", exist_ok=True)
T = {
    "mopsov_sii_11511": "https://mopsov.twse.com.tw/nas/t21/sii/t21sc03_115_11_0.html",
    "mopsov_sii_9001": "https://mopsov.twse.com.tw/nas/t21/sii/t21sc03_90_1_0.html",
    "mopsov_otc_11511": "https://mopsov.twse.com.tw/nas/t21/otc/t21sc03_115_11_0.html",
    "mopsov_otc_9601": "https://mopsov.twse.com.tw/nas/t21/otc/t21sc03_96_1_0.html",
    "sse_current_scfi": "https://en.sse.net.cn/currentIndex?indexName=scfi",
    "sse_single_js": "https://en.sse.net.cn/js/singleIndex/single.js",
    "sse_cn_single_js": "https://www.sse.net.cn/js/singleIndex/single.js",
    "te_bdi_hist": "https://tradingeconomics.com/commodity/baltic",
    "dram_tf_module": "https://www.trendforce.com/price/dram/module_spot",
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
