"""融資維持率(不含 ETF)落底燈:
維持率 = 上市個股(排除代號 00 開頭的 ETF)融資餘額市值 ÷ 上市融資總金額;資料來源證交所 MI_MARGN(融資融券彙總)+ MI_INDEX(收盤價)。
每天算一次存進 data/margin_ratio.csv(缺的日子自動往回補最多 15 個交易日)。
規則見 RULE_LO / RULE_UP:跌破 RULE_LO% 進入斷頭恐慌區(黃燈)→ 回升到 RULE_UP% 以上 = 止跌訊號(紅燈,90 天內維持)。"""
import json
import os
import time
import urllib.request
from datetime import timedelta

import pandas as pd

PATH = os.path.join("data", "margin_ratio.csv")
RULE_LO, RULE_UP = 135.0, 145.0
TIP = ("融資維持率(不含ETF)= 上市個股融資市值 ÷ 上市融資總金額(證交所資料自算):跌破 135% 進入斷頭恐慌區 → 回升到 145% = 止跌訊號。"
       "2020~2026 回測 3 次(2020/04/06、2022/11/11、2025/04/15):20 日後全上漲、平均 +8%;60 日後全上漲、平均 +15%;120 日後平均 +25%。樣本少")


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return 0.0


def calc(d):
    """回傳 (不含ETF 維持率%, 含ETF 維持率%);非交易日或失敗回傳 None"""
    ds = d.strftime("%Y%m%d")
    a = _get(f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={ds}&selectType=ALL&response=json")
    if a.get("stat") != "OK":
        return None
    time.sleep(3)
    b = _get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ds}&type=ALLBUT0999&response=json")
    if b.get("stat") != "OK":
        return None
    t = next(t for t in b["tables"] if "收盤價" in (t.get("fields") or []) and len(t.get("data") or []) > 500)
    ci = t["fields"].index("收盤價")
    px = {r[0]: _num(r[ci]) for r in t["data"]}
    loan = _num(a["tables"][0]["data"][2][5]) * 1000           # 融資金額(仟元)今日餘額
    tab = next(t for t in a["tables"] if len(t.get("data") or []) > 500)
    vs = ve = 0.0
    for r in tab["data"]:
        p = px.get(r[0]) or 0.0
        v = _num(r[6]) * 1000 * p
        if r[0].startswith("00"):
            ve += v
        else:
            vs += v
    if loan <= 0 or vs <= 0:
        return None
    return round(vs / loan * 100, 2), round((vs + ve) / loan * 100, 2)


def update(today, max_back=15):
    """補齊最近 max_back 個平日的維持率,寫回 CSV;回傳 Series(不含ETF)"""
    try:
        df = pd.read_csv(PATH, parse_dates=["date"]).set_index("date")
    except Exception:
        df = pd.DataFrame(columns=["ex_etf", "all"])
    have = set(df.index)
    for k in range(max_back, -1, -1):
        d = pd.Timestamp(today.date()) - timedelta(days=k)
        if d.weekday() >= 5 or d in have:
            continue
        try:
            r = calc(d)
            if r:
                df.loc[d] = r
        except Exception as e:
            print("融資維持率抓取失敗", d.date(), e)
        time.sleep(3)
    df = df.sort_index()
    try:
        os.makedirs("data", exist_ok=True)
        df.to_csv(PATH, index_label="date", float_format="%.2f")
    except Exception as e:
        print("融資維持率寫檔失敗", e)
    return df["ex_etf"].astype(float) if len(df) else None


def state(s):
    """回傳 (燈號 on/wait/off, 說明 html, 訊號日期或 None)"""
    if s is None or len(s) < 3:
        return "off", "暫無資料", None
    armed, low, lowd, sig = False, 999.0, None, None
    for d, v in s.items():
        if not armed and v < RULE_LO:
            armed, low, lowd = True, v, d
        if armed:
            if v < low:
                low, lowd = v, d
            if v >= RULE_UP:
                armed, sig = False, (d, v, low, lowd)
    now, nd = float(s.iloc[-1]), s.index[-1]
    if armed:
        return "wait", (f"已跌破 {RULE_LO:.0f}%(最低 {low:.1f}%・{lowd:%m/%d})→ 回升到 <b>{RULE_UP:.0f}%</b> 即止跌訊號;"
                        f"目前 <b>{now:.1f}%</b>({nd:%m/%d})<small style='color:var(--mut)'>(還差 {RULE_UP - now:.1f})</small>"), None
    if sig is not None and (nd - sig[0]).days <= 90:
        return "on", (f"<b style='color:#d9534f'>✔ {sig[0]:%m/%d} 止跌訊號成立</b>(最低 {sig[2]:.1f}%・{sig[3]:%m/%d} → {sig[1]:.1f}%);"
                      f"目前 {now:.1f}%({nd:%m/%d})"), sig[0]
    return "off", f"目前 {now:.1f}%({nd:%m/%d})・近期未跌破 {RULE_LO:.0f}%(斷頭賣壓不足,不算訊號)", None
