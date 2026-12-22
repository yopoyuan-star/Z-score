"""試抓公開資訊觀測站「綜合損益表彙總表」(每季全部公司:營業收入、營業毛利…),給魔25 毛利條件用
原始回應存 data/fin_probe/"""
import os, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Content-Type": "application/x-www-form-urlencoded", "Referer": "https://mopsov.twse.com.tw/mops/web/t163sb04"}
os.makedirs("data/fin_probe", exist_ok=True)
out = []
for host in ("mopsov.twse.com.tw", "mops.twse.com.tw"):
    for typ, y, s in (("sii", 115, "03"), ("sii", 102, "01"), ("otc", 115, "03")):
        body = urllib.parse.urlencode(dict(encodeURIComponent=1, step=1, firstin=1, off=1, isQuery="Y", TYPEK=typ, year=y, season=s)).encode()
        k = f"{host.split('.')[0]}_{typ}_{y}_{s}"
        try:
            b = urllib.request.urlopen(urllib.request.Request(f"https://{host}/mops/web/ajax_t163sb04", data=body, headers=UA), timeout=60).read()
            open(f"data/fin_probe/{k}.html", "wb").write(b[:600000]); out.append(f"✔ {k} {len(b)} bytes")
        except Exception as e:
            out.append(f"✘ {k} {str(e)[:120]}")
        print(out[-1]); time.sleep(4)
open("data/fin_probe/result.txt", "w", encoding="utf-8").write("\n".join(out))
