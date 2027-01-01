"""期交所連線共用:同一次更新裡,某個期交所網址回 403/429(拒絕連線)後就不再打它,下次更新再試(一直重試只會被擋更久)。
LAST = 最後一次成功抓到的台指期三大法人、散戶多空比;抓不到時畫面沿用並標明是哪天的資料"""
import json
import os
import urllib.parse
import urllib.request

LAST = "data/taifex_last.json"; STOP = {}


def urlopen(req, timeout=40):
    h = urllib.parse.urlsplit(req if isinstance(req, str) else req.full_url).netloc
    if h in STOP: raise RuntimeError(f"期交所這次已拒絕連線({STOP[h]}),不再重試")
    try: return urllib.request.urlopen(req, timeout=timeout)
    except Exception as e:
        if getattr(e, "code", 0) in (403, 429): STOP[h] = e.code
        raise


def keep(k, v):
    """抓到 → 存起來並回傳;沒抓到 → 回傳上次的。→ (資料, 是否為舊資料)"""
    try: J = json.load(open(LAST, encoding="utf-8")) if os.path.exists(LAST) else {}
    except Exception: J = {}
    if v:
        if J.get(k) != json.loads(json.dumps(v)): J[k] = v; json.dump(J, open(LAST, "w", encoding="utf-8"), ensure_ascii=False)
        return v, False
    o = J.get(k)
    return (tuple(o) if isinstance(o, list) else {a: tuple(b) for a, b in o.items()} if o else None), bool(o)
