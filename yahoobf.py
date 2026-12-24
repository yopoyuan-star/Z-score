"""一次性:把 Yahoo 的 VIX、VIX3M、VXN、那斯達克 100、S&P 500 日收盤(1990 起)存到 data/hist/yahoo_long.csv(回測燈號用)"""
import json, os, time, urllib.request
import pandas as pd

SYMS = {"VIX": "%5EVIX", "VIX3M": "%5EVIX3M", "VXN": "%5EVXN", "NDX": "%5ENDX", "SPX": "%5EGSPC"}


def get(sym):
    for k in range(4):
        for host in ("query1", "query2"):
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?period1=631152000&period2={int(time.time()) + 86400}&interval=1d"
                r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40))["chart"]["result"][0]
                t = pd.to_datetime(r["timestamp"], unit="s").normalize()
                s = pd.Series(r["indicators"]["quote"][0]["close"], index=t, dtype=float).dropna()
                return s[~s.index.duplicated(keep="last")]
            except Exception as e:
                print("失敗", sym, host, e)
        time.sleep(10 * (k + 1))
    return None


if __name__ == "__main__":
    out = {}
    for nm, sym in SYMS.items():
        s = get(sym)
        if s is not None:
            out[nm] = s; print(nm, len(s), "天", f"{s.index[0]:%Y-%m-%d} ~ {s.index[-1]:%Y-%m-%d}")
        time.sleep(2)
    os.makedirs("data/hist", exist_ok=True)
    df = pd.DataFrame(out).sort_index(); df.index.name = "date"
    df.round(4).to_csv("data/hist/yahoo_long.csv")
    print("存檔 data/hist/yahoo_long.csv", df.shape)
