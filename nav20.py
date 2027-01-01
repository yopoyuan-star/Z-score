"""兩種操作的每日淨值(近 20 年淨值走勢圖用)→ data/nav20.json
a = 6/6 那筆:6/6 出場隔天賣股票,落底組合 1~7 名第一次成立的隔天起分 5 天買回
b = 廣度背離那筆:出場後第一次符合資格的廣度背離,隔天買反1(跌 15% 賣 1/3;跌 25% 或 −15~−25% 站上 MA10 或 6/6 全部買回 → 賣完),再等落底和 a 一起買股票
c = 6/6 完整規則:出場分成反1、中華電、現金(2027 年起的轉出:背離也加碼、破年線全部買反1),跌 15/20/25/30% 分批買回,三條件任兩個成立全部買回,−15% 停損;含保險 B
每單位 1 元起算,a、b、c 各自獨立 → 網頁上投入多少就乘多少。股票用加權指數(不含股息),成本單邊 0.235%,現金 0 息,中華電用估算(大盤四分之一波動、年息 6%)
2006/12/29~2026/12/29 = 回測算好的種子檔;之後每天接著走一步(狀態存在檔案裡)"""
import json, os

FILE = "data/nav20.json"
FEE = 0.00235
DD = ((0.15, None), (0.20, None), (0.25, None), (0.30, None))     # 比例由 build.DD_STEPS 帶入


def new_state():
    return dict(a=dict(k=0.0, s=None, v=0.0), b=dict(k=1.0, s=0.0, v=0.0), inp=1, q=0, sell=0, buy=0, inv=0, i15=0, v0=0.0,
                S=1.0, I=0.0, T=0.0, K=0.0, tv=0.0, out=0, mo=0, up=0, seen=0, bt=0, st={})


def step(z, d, dd, R2, w):
    """z 狀態、d 當天資料:px 收盤、lo 高點以來最低、h 一年最高收盤、ma、m10、sl 年線 20 日斜率、r 大盤日報酬、ri 反1 日報酬、
    ex 6/6 當天轉出、dv 符合資格的背離、bo 落底 1~7 名成立、c1/c2/c3 三個買回條件、early −30% 那批提早。回傳 (a, b, c) 當天淨值"""
    p, st = d["px"], z["st"]
    # ── c:6/6 完整規則
    tot = z["S"] + z["I"] + z["T"] + z["K"]
    g = 1 - z["tv"] * FEE / tot; z["S"] *= g * (1 + d["r"]); z["I"] *= g * (1 + d["ri"]); z["T"] *= g * (1 + 0.25 * d["r"] + 0.06 / 252); z["K"] *= g
    S0, I0, T0 = z["S"], z["I"], z["T"]; tot = c = z["S"] + z["I"] + z["T"] + z["K"]; back = 0

    def full():
        amt = z["I"] + z["T"] + z["K"]; z["S"] += amt; z["I"] = z["T"] = z["K"] = 0.0; return amt
    if not z["out"] and not z["mo"]:
        if not z["seen"] and p > d["ma"]: z["seen"] = 1
        if z["bt"] and z["seen"] and p < d["ma"] * 0.99 and d["sl"] < -0.005:
            z["K"] += z["S"]; z["S"] = 0.0; z["mo"] = 1; z["up"] = 0
        elif d["ex"]:
            z["S"], z["I"], z["T"], z["K"] = 0.0, tot * w["i0"], tot * w["t0"], tot * (1 - w["i0"] - w["t0"]); z["out"] = 1
            z["st"] = dict(px0=p, add=0, brk=0, s1=0, s2=0, done=[], cost=[], c1=0, c2=0, c3=0, stop=0)
    elif z["mo"]:
        z["up"] = z["up"] + 1 if p > d["ma"] else 0
        if z["up"] >= 3: full(); z["mo"] = 0; z["seen"] = 1
    else:
        if not st["brk"] and not st["s2"] and not st["add"] and p >= st["px0"] * 1.05:
            x = min(z["K"], tot * w["add"]); z["K"] -= x; z["I"] += x; st["add"] = 1
        if w.get("dv") and d["dv"] and not st["brk"] and not st["s2"] and not st.get("dvb"):      # 2027 起:第一次背離加碼
            x = min(z["K"], tot * w["dv"]); z["K"] -= x; z["I"] += x; st["dvb"] = 1
        if not st["brk"] and p < d["ma"] and w.get("dv"):                    # 2027 起:破年線全部買反1(反1 已賣完就不買)
            st["brk"] = 1
            if not st["s2"]: z["I"] += z["T"] + z["K"]; z["T"] = z["K"] = 0.0
        elif not st["brk"] and p < d["ma"]:
            st["brk"] = 1; z["I"] += z["T"]; z["T"] = 0.0
            x = min(z["K"], tot * (0 if st["add"] else w["add"])); z["K"] -= x; z["I"] += x
        q = p / d["h"] - 1
        if not st["s1"] and q <= -0.15: st["s1"] = 1; x = z["I"] / 3; z["I"] -= x; z["K"] += x
        elif st["s1"] and not st["s2"] and (q <= -0.25 or (q <= -0.15 and p > d["m10"])): st["s2"] = 1; z["K"] += z["I"]; z["I"] = 0.0
        for k, (x, wt) in enumerate(dd):
            if k in st["done"] or st["stop"] or not (d["lo"] <= d["h"] * (1 - x) or (d["early"] and k >= 3)): continue
            st["done"].append(k); nb = z["I"] + z["T"] + z["K"]; amt = min(R2 * wt * tot, nb)
            if amt > 0:
                f = 1 - amt / nb; z["I"] *= f; z["T"] *= f; z["K"] *= f; z["S"] += amt; st["cost"].append([amt, d["h"] * (1 - x)])
        for nm in ("c1", "c2", "c3"):
            if d[nm] and not st[nm]:
                f = 1 / (3 - st["c1"] - st["c2"] - st["c3"]); amt = f * (z["I"] + z["T"] + z["K"])
                z["I"] *= 1 - f; z["T"] *= 1 - f; z["K"] *= 1 - f; z["S"] += amt; st["cost"].append([amt, p]); st[nm] = 1
                if nm == "c1": z["K"] += z["I"] + z["T"]; z["I"] = z["T"] = 0.0
        if st["c1"] + st["c2"] + st["c3"] >= 2:
            full(); z["out"] = 0; z["bt"] = 1; z["seen"] = 0; back = 1; z["st"] = {}
        elif st["cost"] and z["S"] > 0:
            avg = sum(x for x, _ in st["cost"]) / sum(x / y for x, y in st["cost"])
            if p <= avg * 0.85: z["K"] += z["S"]; z["S"] = 0.0; st.update(cost=[], stop=1, c1=0, c2=0, c3=0)
    z["tv"] = abs(z["S"] - S0) + abs(z["I"] - I0) + abs(z["T"] - T0)
    # ── a、b:兩筆分開
    A, B = z["a"], z["b"]
    if A["s"] is None: A["s"] = (1 - FEE) / p
    B["v"] *= 1 + d["ri"]
    mark = []
    if z["inv"] and B["v"] > 0 and z["inv"] != 2:                        # 反1 出場(買進隔天起看)
        q = p / d["h"] - 1; sell = 0
        if q <= -0.25: sell = 1
        elif not z["i15"] and q <= -0.15: z["i15"] = 1; sell = 1 / 3
        elif z["i15"] and -0.25 < q <= -0.15 and p > d["m10"]: sell = 1
        elif back: sell = 1
        if sell:
            x = B["v"] * sell; B["v"] -= x; B["k"] += x * (1 - FEE); mark.append(["O", x * (1 - FEE)])
            if sell == 1: B["v"] = 0.0; z["inv"] = 0
    if z["inv"] == 2: z["inv"] = 1
    if z["buy"] == 1 and not z["inp"] and not z["q"]:
        mark.append(["I", B["k"]]); B["v"] = B["k"] * (1 - FEE); B["k"] = 0.0; z["inv"] = 1; z["i15"] = 0
    z["buy"] = 0
    if z["sell"] and z["inp"] and not z["q"]:
        for P in (A, B): P["k"] += P["s"] * p * (1 - FEE); P["s"] = 0.0
        z["inp"] = 0; mark.append(["X", A["k"], B["k"]])
    z["sell"] = 0
    if z.get("bp") and not z["inp"] and not z["q"]:
        if B["v"] > 0: B["k"] += B["v"] * (1 - FEE); B["v"] = 0.0; z["inv"] = 0
        z["q"] = 5; z["inp"] = 1
    z["bp"] = 0
    if z["q"]:
        for P in (A, B): x = P["k"] / z["q"]; P["k"] -= x; P["s"] += x * (1 - FEE) / p
        z["q"] -= 1
    if d["bo"] and not z["inp"]: z["bp"] = 1; mark.append(["L", d["bo"], A["k"], B["k"] + B["v"]])
    if d["ex"] and z["inp"]: z["sell"] = 1
    if d["dv"]: z["buy"] = 1
    return A["k"] + A["s"] * p, B["k"] + B["s"] * p + B["v"], c, mark


def update(m, ex, dv, bo, sr, dd, R2, w, inv_px=None):
    """接著算到最新一天。最近 5 天的狀態都留著,每次從 5 天前重算(法人、燈號比收盤晚公布,當天訊號可能晚上才確定)。
    m 需有 台股收盤價、最低價、220日均線;ex/dv = 日期集合;bo = {日期: 名次};sr = 三條件與分批狀態;inv_px = 00632R 還原價"""
    import pandas as pd
    J = json.load(open(FILE, encoding="utf-8"))
    c = m["台股收盤價"].astype(float).dropna(); ix = c.index; lo, ma = m["最低價"].reindex(ix).astype(float), m["220日均線"].reindex(ix).astype(float)
    i0 = ix.get_loc(pd.Timestamp(J["s"])); H = J["h"]; m10 = c.rolling(10).mean(); sl = ma / ma.shift(20) - 1
    if len(H) > 1: d0, z = H[0]; H = H[:1]
    else: d0, z = H[0]
    j = ix.get_loc(pd.Timestamp(d0)); n = j - i0 + 1
    if len(J["a"]) < n: raise ValueError("淨值種子檔和指數日期對不上")
    for k in "abcw": J[k] = J[k][:n]
    J["m"] = [x for x in J["m"] if x[0] < n]; z = json.loads(json.dumps(z))
    cd = [x.get("d") for x in (sr or {}).get("conds", [])] + [None] * 3
    es = [x.get("d") for x in (sr or {}).get("steps", []) if x.get("early")]
    for i in range(j + 1, len(ix)):
        t = ix[i]; w0 = c.iloc[i - 249:i + 1]; hd = w0.idxmax(); r = float(c.iloc[i] / c.iloc[i - 1] - 1); ri = -r
        if inv_px is not None and t in inv_px.index and ix[i - 1] in inv_px.index: ri = float(inv_px[t] / inv_px[ix[i - 1]] - 1)
        if abs(ri + r) > 0.03: ri = -r                                    # 反1 和指數差太多 = 分割或資料錯 → 用指數反向
        hit = lambda q: q is not None and pd.Timestamp(q) == t
        a, b, cc, mk = step(z, dict(px=float(c.iloc[i]), h=float(w0.max()), lo=float(lo.loc[hd:t].min()), ma=float(ma.iloc[i]), m10=float(m10.iloc[i]), sl=float(sl.iloc[i]), r=r, ri=ri,
                                    ex=t in ex, dv=t in dv, bo=bo.get(t, 0), c1=hit(cd[0]), c2=hit(cd[1]), c3=hit(cd[2]), early=any(hit(q) for q in es)), dd, R2, w)
        tot = z["S"] + z["I"] + z["T"] + z["K"]
        J["a"].append(round(a * 1e4)); J["b"].append(round(b * 1e4)); J["c"].append(round(cc / z["c0"] * 1e4)); J["w"].append([round(z["S"] / tot * 100), round(z["I"] / tot * 100)])
        J["m"] += [[i - i0] + [y if isinstance(y, (str, int)) else round(y, 6) for y in q] for q in mk]
        H.append([f"{t:%Y-%m-%d}", json.loads(json.dumps(z))])
    J["h"] = H[-5:]; J["e"] = f"{ix[-1]:%Y-%m-%d}"
    json.dump(J, open(FILE, "w", encoding="utf-8"), separators=(",", ":"))
    return J


def data(J, c):
    """網頁用的資料(JSON 字串)。c = 加權收盤"""
    import pandas as pd
    q = c.dropna(); q = q[q.index >= pd.Timestamp(J["s"])]; q = q.iloc[:len(J["a"])]; ix = q.index
    ch = "0123456789abcdefghijklmnopqrstuvwxyz"
    W = [[i, *v] for i, v in enumerate(J["w"]) if i == 0 or v != J["w"][i - 1]]
    return json.dumps(dict(s=J["s"], g="".join(ch[min(35, (y - x).days)] for x, y in zip(ix[:-1], ix[1:])), a=J["a"], b=J["b"], c=J["c"],
                           h=[round(float(v / q.iloc[0]) * (1 - FEE) * 1e4) for v in q], w=W, m=J["m"]), separators=(",", ":"))
