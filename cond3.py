"""③ 買回條件三:落底組合第 1~7 名任一成立(2027 年起的 6/6 轉出適用;之前的轉出照舊用止跌燈 ≥3 盞)
2027/01 回測 2007~2026(只換這 1/3 的條件):年化 19.4% → 19.6%,最大回撤都是 −17.7%;8 次已完成的轉出 6 次相同,2018、2022 較好
名次和組合與 build.py 的 _RK 前 7 名相同"""
import json, os

import pandas as pd

START = pd.Timestamp("2027-01-01")       # 這天(含)以後的 6/6 轉出才用組合
RK7 = ("止跌燈+廣度回升+外資", "止跌燈+共振+廣度回升+外資", "廣度回升+外資", "共振+廣度回升+外資", "共振+廣度回升", "止跌燈+外資", "止跌燈+共振+廣度回升")


def first(ix, hist, on, ex):
    """轉出日 ex 之後,第 1~7 名第一次「開始成立」的 (日期, 名次);沒有回傳 (None, None)。
    ix = 交易日;hist = 四個燈到上次更新為止亮的區間(data/tri3.json);on = 今天四個燈的狀態"""
    ix = [x for x in ix if x >= pd.Timestamp("2021-12-01")]
    iv = {k: [(pd.Timestamp(a), pd.Timestamp(b)) for a, b in v] for k, v in hist.items()}
    lit = {k: [any(a <= x <= b for a, b in iv.get(k, [])) for x in ix[:-1]] + [bool(on[k])] for k in on}
    z = [[all(lit[p][i] for p in r.split("+")) for i in range(len(ix))] for r in RK7]
    for i in range(1, len(ix)):
        if ex is None or ix[i] <= ex: continue
        r = [k + 1 for k, q in enumerate(z) if q[i] and not q[i - 1]]
        if r: return ix[i], min(r)
    return None, None


def now(on):
    """今天成立的最好名次;都沒有 = None"""
    return next((k + 1 for k, r in enumerate(RK7) if all(on[p] for p in r.split("+"))), None)


def hist():
    p = "data/tri3.json"
    return (json.load(open(p, encoding="utf-8")).get("hist") or {}) if os.path.exists(p) else {}
