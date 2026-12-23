"""櫃買三大法人網址測試:印出每個網址的回應開頭,找出哪個格式可用(只印不存)"""
import json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Referer": "https://www.tpex.org.tw/zh-tw/mainboard/trading/major-institutional/detail/day.html"}
D, R = "2026/12/22", "115/12/22"
URLS = [
    f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={D}&response=json",
    f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=AL&date={D}&response=json",
    f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&date={D}&response=json",
    f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={D}&id=&response=json",
    f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={R}",
    f"https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=AL&t=D&d={R}",
    "https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading",
    "https://www.tpex.org.tw/openapi/v1/tpex_3insti_trading",
]
for u in URLS:
    print("=" * 100); print(u)
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode("utf-8", "ignore")
        print("長度", len(b)); print("開頭:", b[:700].replace("\n", " "))
        try:
            js = json.loads(b)
            if isinstance(js, dict):
                print("keys:", list(js.keys()))
                for k in ("tables", "aaData", "data"):
                    v = js.get(k)
                    if isinstance(v, list) and v:
                        t = v[0]
                        if isinstance(t, dict): print(k, "[0] keys:", list(t.keys()), "fields:", t.get("fields"), "筆數:", len(t.get("data") or []), "第一筆:", (t.get("data") or [None])[0])
                        else: print(k, "筆數", len(v), "第一筆:", t)
                print("其他:", {k: js[k] for k in js if k not in ("tables", "aaData", "data")})
            elif isinstance(js, list): print("list 筆數", len(js), "第一筆:", js[0] if js else None)
        except Exception as e: print("不是 JSON:", e)
    except Exception as e: print("失敗:", e)
