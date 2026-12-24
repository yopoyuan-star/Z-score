"""台股 ETF 全部持股(MoneyDJ「全部持股」頁),每週抓一次存 data/etf_hold.json。
給飆股候選等卡片查「哪些 ETF 持有這檔股票、權重多少」。抓不到就用上次的檔案。"""
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
CACHE = os.path.join("data", "etf_hold.json")
URL = "https://www.moneydj.com/etf/x/basic/basic0007b.xdjhtm?etfid={}.tw"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
EXTRA = ["0056", "00919", "00713", "00915", "00981A", "00980A", "00982A", "00984A", "00991A", "00878", "0050", "006208"]
REFRESH_DAYS = 6


def _etf_list():
    """data/funds.json 裡的台股股票型 ETF(去掉債券 B、槓桿 L、反向 R)+ 常見高股息/主動式"""
    out = {}
    try:
        for x in json.load(open("data/funds.json", encoding="utf-8")).get("rows", []):
            c = str(x.get("code", ""))
            if x.get("kind") == "ETF" and x.get("area") == "台灣" and x.get("typ") != "債券型" and not re.search(r"[BLR]$", c):
                out[c] = x.get("name", "")
    except Exception as e:
        print("ETF 清單讀取失敗", e)
    for c in EXTRA:
        out.setdefault(c, "")
    return out


def _parse(html):
    """回傳 (資料日期, 名稱, [(股票代號, 權重%)])"""
    t = re.sub(r"<[^>]+>", "|", html)
    t = re.sub(r"\s*\|\s*", "|", t)
    nm = re.search(r"\|([^|<>]{2,40}?)\(\w+\.TW\)-全部持股", t)
    dt = re.search(r"資料日期[::]\s*(\d{4}/\d{2}/\d{2})", t)
    rows = re.findall(r"\|?([^|()]{1,20})\((\d{4}[0-9A-Z]{0,2})\.TWO?\)\|+([\d.]+)\|", t)
    hold = []
    for _, code, w in rows:
        try:
            hold.append((code, round(float(w), 2)))
        except ValueError:
            pass
    return (dt.group(1) if dt else ""), (nm.group(1).strip() if nm else ""), hold


def update(force=False):
    old = {}
    try:
        old = json.load(open(CACHE, encoding="utf-8"))
        at = datetime.fromisoformat(old.get("at"))
        if not force and datetime.now(TPE) - at < timedelta(days=REFRESH_DAYS) and old.get("etf"):
            return old
    except Exception:
        pass
    etf = dict(old.get("etf", {}))
    ok = 0
    for c, nm0 in _etf_list().items():
        try:
            h = urllib.request.urlopen(urllib.request.Request(URL.format(c), headers=UA), timeout=20).read().decode("utf-8", "ignore")
            dt, nm, hold = _parse(h)
            if hold:
                etf[c] = dict(name=nm or nm0, d=dt, h=hold); ok += 1
        except Exception as e:
            print("ETF 持股抓取失敗", c, e)
        time.sleep(0.6)
    print(f"ETF 持股:更新 {ok} 檔")
    if ok:
        data = dict(at=datetime.now(TPE).isoformat(timespec="seconds"), etf=etf)
        try:
            os.makedirs("data", exist_ok=True)
            json.dump(data, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        except Exception as e:
            print("ETF 持股存檔失敗", e)
        return data
    return old


def by_stock():
    """股票代號(不含 T/O)→ [(ETF 代號, ETF 名稱, 權重%, 資料日期)],權重大到小"""
    try:
        d = update()
    except Exception as e:
        print("ETF 持股失敗", e); d = {}
    m = {}
    for c, x in (d.get("etf") or {}).items():
        for code, w in x.get("h", []):
            m.setdefault(code, []).append((c, x.get("name", ""), w, x.get("d", "")))
    for v in m.values():
        v.sort(key=lambda t: -t[2])
    return m


if __name__ == "__main__":
    m = by_stock()
    print(len(m), m.get("2330", [])[:5])
