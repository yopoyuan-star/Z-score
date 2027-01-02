"""LINE 日報最上面的「反1 燈 / put 燈」買賣提醒。狀態用 build.inv66_state 的同一份結果,只在有動作那天提醒。
廣度資料有時比 LINE 晚公布 → 近 5 個交易日內還沒通知過的會補發;真的送出後才記到 data/lamp_line.json,不會重複"""
import json
import os

import pandas as pd

import putlamp

FILE, BACK = "data/lamp_line.json", 5


def events(px, q):
    """→ [(日期, 代號, 文字)];代號 = 出場日 + 事件,同一件事只通知一次"""
    px = px.dropna().astype(float); ix = px.index; E = []
    if q and q.get("s") == "skip": return [(q["u"], "skip", "⚪ 反1、put 這次都不買:先出現 ▲廣度回升,等下一次 6/6 出場")]
    if not q or q.get("d") is None: return E
    def cn(d):
        x = putlamp.contract(d.date()); return f"{x.year} 年 {x.month} 月到期、履約價約 {round(px[d] * .95 / 200) * 200:,.0f} 的台指賣權"
    wy = "收盤跌破年線" if q.get("why") == "ma" else "廣度背離"; pu = q.get("pu"); i = int(ix.get_loc(q["d"]))
    import pvdiv; pv = pvdiv.txt(q["d"]) if wy == "廣度背離" else ""
    E.append((q["d"], "buy", f"🟢 反1 燈亮:{wy}{pv} → 隔天買 00632R(已照 6/6 規則買反1 的,不要重複買)"))
    E.append((q["d"], "put", f"🟣 put 燈亮:{wy} → 隔天買 {cn(q['d'])}(最多用總資金 5%,超過就不要買)"))
    end = ix[q["out"]] if "out" in q else None
    for d, w, y in q["ev"]:
        last = "out" in q and d == end
        E.append((d, "sell" if last else "s1", f"🟠 反1 燈:{y} → " + ("反1 全部賣掉" if w == "全部" else "反1 剩下的全部賣掉" if last else f"反1 賣 {w}") + ("" if last else "(剩下的續抱,put 也續抱)" if pu is None else "(剩下的續抱)")))
        if last and pu is None: E.append((d, "putsell", "🟠 put 燈:反1 已賣完 → put 也全部賣掉"))
    if pu is not None: E.append((ix[min(int(ix.searchsorted(pu)), len(ix) - 1)], "putup", "🟠 put 燈:先出現 ▲廣度回升 → put 全部賣掉(反1 照自己的規則,不用跟著賣)"))
    for n, k in enumerate(range(i + 1 + putlamp.H, len(ix), putlamp.H), 2):
        if (end is None or ix[k] < end) and (pu is None or ix[k] < pu): E.append((ix[k], f"renew{n}", f"🔁 put 燈:上一張到期 → 續買第 {n} 張,{cn(ix[k])}"))
    return sorted(E, key=lambda e: e[0])


def _sent():
    return json.load(open(FILE, encoding="utf-8")) if os.path.exists(FILE) else []


def pending(px, q):
    """→ ([要發的文字], [代號]);失敗回空的,不影響日報"""
    try:
        ix = px.dropna().index; old = _sent(); L, K = [], []
        for d, k, t in events(px, q):
            key = f"{q['ex']:%Y%m%d}-{k}"
            if d < ix[-min(BACK, len(ix))] or key in old: continue
            L.append(t + ("" if d == ix[-1] else f"({d:%m/%d} 的訊號,補通知)")); K.append(key)
        return L, K
    except Exception as e:
        print("LINE 反1/put 提醒失敗", e); return [], []


def done(keys):
    if keys: json.dump((_sent() + keys)[-60:], open(FILE, "w", encoding="utf-8"))
