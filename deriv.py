"""期貨・選擇權專區:期交所每日行情(futDataDown / optDataDown 下載檔)、買賣權比、三大法人台指選擇權部位、股票期保證金。
存檔(按月分檔,每天只動當月):data/drv/fYYYYMM.csv.gz 期貨近月、oYYYYMM.csv.gz 台指選擇權各履約價、pc.csv 買賣權比、inst.csv 法人、mg.json 股票期代號與保證金
網頁用:docs/drv/m.json(表格)、f.json(期貨走勢)、oh.json(選擇權走勢),點開才下載"""
import calendar, csv, gzip, html as H, io, json, os, re, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone

import pandas as pd

TPE = timezone(timedelta(hours=8)); D, W = "data/drv", "docs/drv"; T = "https://www.taifex.com.tw/cht/"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
MON_F, MON_O = 12, 2                                       # 第一次補幾個月(期貨 / 選擇權)
# 代碼: (名稱, 分組, 每點或每單位多少錢, 單位說明)
IDX = {"TX": ("台指期(大台)", "台股", 200, "元/點"), "MTX": ("小台", "台股", 50, "元/點"), "TMF": ("微台", "台股", 10, "元/點"), "TE": ("電子期", "台股", 4000, "元/點"), "ZEF": ("小型電子期", "台股", 500, "元/點"), "TF": ("金融期", "台股", 1000, "元/點"),
       "ZFF": ("小型金融期", "台股", 250, "元/點"), "XIF": ("非金電期", "台股", 100, "元/點"), "GTF": ("櫃買期", "台股", 4000, "元/點"), "G2F": ("富櫃200期", "台股", 50, "元/點"), "E4F": ("台灣永續期", "台股", 100, "元/點"), "BTF": ("台灣生技期", "台股", 50, "元/點"),
       "SOF": ("半導體30期", "台股", 50, "元/點"), "SHF": ("航運期", "台股", 1000, "元/點"), "M1F": ("中型100期", "台股", 10, "元/點"), "TJF": ("東證期", "海外", 200, "元/點"), "UDF": ("道瓊期", "海外", 20, "元/點"), "SPF": ("標普500期", "海外", 200, "元/點"),
       "UNF": ("那斯達克100期", "海外", 50, "元/點"), "SXF": ("費城半導體期", "海外", 80, "元/點"), "F1F": ("英國富時100期", "海外", 50, "元/點"), "GDF": ("黃金期(美元)", "商品", 0, ""), "TGF": ("黃金期(台幣)", "商品", 0, ""), "BRF": ("布蘭特原油期", "商品", 200, "元/點"),
       "RHF": ("美元/人民幣期", "匯率", 0, ""), "RTF": ("小型美元/人民幣期", "匯率", 0, ""), "XEF": ("歐元/美元期", "匯率", 0, ""), "XJF": ("美元/日圓期", "匯率", 0, ""), "XBF": ("英鎊/美元期", "匯率", 0, ""), "XAF": ("澳幣/美元期", "匯率", 0, "")}


def num(x):
    try:
        v = float(re.sub(r"[,%\s]|<[^>]*>", "", str(x)).replace("▲", "").replace("▼", "-").replace("--", "-")); return v if v == v else None
    except Exception: return None


def post(path, form, tries=2):
    for k in range(tries):
        try:
            r = urllib.request.Request(T + path, data=urllib.parse.urlencode(form).encode(), headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
            import tfx; raw = tfx.urlopen(r, timeout=90).read().decode("cp950", "ignore")
            return table(raw)
        except Exception as e:
            if k == tries - 1 or getattr(e, "code", 0) in (403, 429) or isinstance(e, RuntimeError): raise
            time.sleep(6)


def table(raw):
    rows = list(csv.reader(io.StringIO(raw)))
    if len(rows) < 2 or "日期" not in rows[0][0]: return []
    hd = [re.sub(r"\s", "", h) for h in rows[0]]
    return [dict(zip(hd, [x.strip() for x in r])) for r in rows[1:] if len(r) >= len(hd) - 1]


def g(r, *ks, no=()):
    """欄名含所有關鍵字(且不含 no)的第一欄"""
    for k, v in r.items():
        if all(x in k for x in ks) and not any(x in k for x in no): return v
    return None


def day(s): return re.sub(r"\D", "", str(s))[:8]


def near(rows):
    """期貨原始列 → 每天每商品一列:近月的開高低收、結算、漲跌%,全部月份合計的量(含夜盤)和未平倉;另回傳最新夜盤價"""
    A, N = {}, {}
    for r in rows:
        c = r.get("契約", "").strip(); m = re.sub(r"\s", "", g(r, "到期月份") or ""); d = day(g(r, "交易日期") or "")
        if not re.fullmatch(r"\d{6}", m) or not d or not (c in IDX or re.fullmatch(r"[A-Z][A-Z0-9]F", c)): continue      # 週期貨、價差、除權息調整後的舊契約不算
        a = A.setdefault((d, c), dict(v=0, oi=0, L=[], M={})); v0 = num(g(r, "成交量", no=("價差",))) or 0; a["v"] += v0; a["M"][m] = a["M"].get(m, 0) + v0
        q = dict(m=m, o=num(g(r, "開盤")), h=num(g(r, "最高價", no=("歷史",))), l=num(g(r, "最低價", no=("歷史",))), c=num(g(r, "收盤")), s=num(g(r, "結算")), p=num(g(r, "漲跌%")))
        if "盤後" in (g(r, "交易時段") or ""):
            if q["c"] and (c, d) not in N or q["c"] and m < N[c, d][0]: N[c, d] = (m, q["c"], q["p"])
        else: q["oi"] = num(g(r, "未沖銷")) or 0; a["oi"] += q["oi"]; a["L"].append(q)
    out = []
    for (d, c), a in A.items():
        L = sorted((q for q in a["L"] if q["s"] or q["c"]), key=lambda q: q["m"])
        if L: q = L[0]; f = L[1] if len(L) > 1 else {}; out.append([d, c, q["m"], q["o"], q["h"], q["l"], q["c"] or q["s"], q["s"] or q["c"], q["p"], int(a["v"]), int(a["oi"]), f.get("s") or f.get("c")])
    far = {}                                               # 每個商品最新一天的各月份:[月份, 結算, 漲跌%, 量(含夜盤), 未平倉]
    for (d, c), a in sorted(A.items()):
        L = sorted((q for q in a["L"] if q["s"] or q["c"]), key=lambda q: q["m"])
        if L: far[c] = [d, [[q["m"], q["s"] or q["c"], q["p"], int(a["M"].get(q["m"], 0)), int(q["oi"])] for q in L]]
    return out, N, far


FC = ["d", "c", "m", "o", "h", "l", "x", "s", "p", "v", "oi", "f"]; OC = ["d", "e", "k", "t", "s", "p", "v", "oi", "xd"]


def opts(rows):
    """台指選擇權日盤:每天每個到期、履約價、買賣權一列(沒量也沒未平倉的不留)"""
    out = []; V = {}
    for r in rows:
        if (r.get("契約") or "").strip() != "TXO": continue
        d, e, k = day(g(r, "交易日期") or ""), re.sub(r"\s", "", g(r, "到期月份") or ""), num(g(r, "履約價")); t = "C" if "買" in (g(r, "買賣權") or "") else "P"; v = int(num(g(r, "成交量", no=("價差",))) or 0); q = (d, e, k, t)
        if not e or not k: continue
        V[q] = V.get(q, 0) + v
        if "盤後" in (g(r, "交易時段") or ""): continue
        out.append([d, e, int(k), t, num(g(r, "結算")) or num(g(r, "收盤")), num(g(r, "漲跌價")), q, int(num(g(r, "未沖銷")) or 0), day(g(r, "契約到期日") or "")])
    for z in out: z[6] = V[z[6]]
    return [z for z in out if z[4] is not None and (z[6] or z[7])]


def save(kind, cols, rows):
    """按月寫檔,同一天以新的為準;內容沒變就不動檔案"""
    os.makedirs(D, exist_ok=True); B = {}
    for r in rows: B.setdefault(r[0][:6], []).append(r)
    for ym, L in B.items():
        fn = f"{D}/{kind}{ym}.csv.gz"; new = pd.DataFrame(L, columns=cols); days = set(new.d)
        if os.path.exists(fn):
            old = pd.read_csv(fn, dtype={"d": str, "e": str, "m": str, "xd": str}); new = pd.concat([old[~old.d.isin(days)], new], ignore_index=True)
        t = new.sort_values(cols[:4]).to_csv(index=False)
        if os.path.exists(fn) and gzip.open(fn, "rt", encoding="utf-8").read() == t: continue
        with open(fn, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", mtime=0) as z: z.write(t.encode())


def load(kind, n):
    fs = sorted(f for f in os.listdir(D) if re.fullmatch(kind + r"\d{6}\.csv\.gz", f))[-n:] if os.path.isdir(D) else []
    return pd.concat([pd.read_csv(f"{D}/{f}", dtype={"d": str, "e": str, "m": str, "xd": str}) for f in fs], ignore_index=True) if fs else pd.DataFrame()


def months(n):
    t = datetime.now(TPE).date(); o = []
    y, m = t.year, t.month
    for _ in range(n + 1): o.append((y, m)); y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return o


def merge_csv(fn, L, key):
    """小表:同鍵以新的為準"""
    old = list(csv.DictReader(open(fn, encoding="utf-8"))) if os.path.exists(fn) else []; M = {tuple(r[k] for k in key): r for r in old}
    for r in L: M[tuple(str(r[k]) for k in key)] = {k: str(v) for k, v in r.items()}
    if not M: return []
    R = [M[k] for k in sorted(M)]; os.makedirs(D, exist_ok=True)
    with open(fn, "w", newline="", encoding="utf-8") as f: w = csv.DictWriter(f, list(R[0])); w.writeheader(); w.writerows(R)
    return R


def pc_rows(rows):
    return [dict(d=day(g(r, "日期")), pv=int(num(g(r, "賣權成交量")) or 0), cv=int(num(g(r, "買權成交量", no=("比率",))) or 0), po=int(num(g(r, "賣權未平倉量")) or 0), co=int(num(g(r, "買權未平倉量", no=("比率",))) or 0)) for r in rows if g(r, "賣權未平倉量")]


def inst_rows(rows):
    """三大法人台指選擇權淨未平倉口數:正 = 淨買、負 = 淨賣"""
    O = {}
    for r in rows:
        w = g(r, "身份") or g(r, "身分") or ""; k = "f" if w.startswith("外資") else "i" if w.startswith("投信") else "s" if w.startswith("自營") else ""; t = "p" if "賣權" in (g(r, "權別") or "") or (g(r, "權別") or "").upper().startswith("P") else "c"
        v = num(g(r, "未平倉", "差額口數") or g(r, "未平倉", "淨額口數") or g(r, "未平倉口數", "淨額") or g(r, "未平倉口數", "差"))
        if k and v is not None: O.setdefault(day(g(r, "日期")), {})[t + k] = int(v)
    return [dict(d=d, **{a + b: q.get(a + b, 0) for a in "cp" for b in "fis"}) for d, q in O.items() if len(q) == 6]


def margins(t):
    """股票期保證金頁 → {代碼: [證券代號, 簡稱, 原始, 維持]};比例 = 小於 1 的數、ETF 等直接給金額"""
    M = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        c = [re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", x))).strip() for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        i = next((k for k, x in enumerate(c) if re.fullmatch(r"[A-Z][A-Z0-9]F", x)), None)
        if i is None or len(c) < i + 5 or c[i] in M: continue
        pc = [num(x) / 100 for x in c if re.fullmatch(r"[\d.]+\s*%", x)]; am = [num(x) for x in c[i + 3:] if re.fullmatch(r"[\d,]{3,}", x)]
        q = pc if len(pc) >= 3 else am if len(am) >= 3 else None
        if q: q = sorted(q[-3:]); M[c[i]] = [c[i + 1], re.sub(r"期貨$", "", c[i + 2]), round(q[2], 5), round(q[1], 5)]
    return M


def update(budget=300):
    """每次更新:最近 10 天全部重抓;缺的舊月份在時間內慢慢補"""
    t0 = time.time(); stop = []; now = datetime.now(TPE).date(); fmt = lambda d: f"{d:%Y/%m/%d}"; S = {}
    def run(nm, f):
        if stop: return                                    # 期交所拒絕連線(403)→ 這次不再試,下次更新再抓
        try: S[nm] = f()
        except Exception as e:
            if getattr(e, "code", 0) in (403, 429): stop.append(1)
            print(f"期權專區:{nm} 失敗", repr(e)[:160])
    def fut(a, b):
        L, N, far = near(post("3/futDataDown", {"down_type": "1", "commodity_id": "all", "commodity_id2": "", "queryStartDate": fmt(a), "queryEndDate": fmt(b)})); save("f", FC, L); return len(L), N, far
    def opt(a, b):
        L = opts(post("3/optDataDown", {"down_type": "1", "commodity_id": "TXO", "commodity_id2": "", "queryStartDate": fmt(a), "queryEndDate": fmt(b)})); save("o", OC, L); return len(L)
    a = now - timedelta(days=10)
    run("期貨", lambda: fut(a, now)); run("選擇權", lambda: opt(a, now))
    if S.get("期貨") and S["期貨"][1]:                      # 夜盤:只留比日盤新的那一場
        json.dump({c: [d, *v] for (c, d), v in sorted(S["期貨"][1].items(), key=lambda z: z[0][1])}, open(f"{D}/night.json", "w"))
    if S.get("期貨") and S["期貨"][2]: json.dump(S["期貨"][2], open(f"{D}/far.json", "w"), separators=(",", ":"))      # 各月份
    def rng(n, path, form, fn, conv, key):
        L = []; have = {r["d"][:6] for r in csv.DictReader(open(fn, encoding="utf-8"))} if os.path.exists(fn) else set()
        for i, (y, m) in enumerate(months(n)):
            if i > 1 and f"{y}{m:02d}" in have: continue
            if time.time() - t0 > budget: break
            e = min(date(y, m, calendar.monthrange(y, m)[1]), now); L += conv(post(path, {**form, "queryStartDate": f"{y}/{m:02d}/01", "queryEndDate": fmt(e)}) or [])
        return len(merge_csv(fn, L, key))
    os.makedirs(D, exist_ok=True)
    run("買賣權比", lambda: rng(12, "3/pcRatioDown", {"down_type": ""}, f"{D}/pc.csv", pc_rows, ["d"]))
    run("法人", lambda: rng(6, "3/callsAndPutsDateDown", {"commodityId": "TXO"}, f"{D}/inst.csv", inst_rows, ["d"]))
    def mg():
        t = urllib.request.urlopen(urllib.request.Request(T + "5/stockMargining", headers=UA), timeout=60).read().decode("utf-8", "ignore"); M = margins(t)
        if len(M) < 100: raise ValueError(f"只有 {len(M)} 檔")
        json.dump(M, open(f"{D}/mg.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True); return len(M)
    run("股票期保證金", mg)
    for kind, n, f in (("o", MON_O, opt), ("f", MON_F, fut)):
        for y, m in months(n)[1:]:
            fn = f"{D}/{kind}{y}{m:02d}.csv.gz"; full = os.path.exists(fn) and pd.read_csv(fn, usecols=["d"], dtype=str).d.nunique() >= 12      # 上個月只抓到最後幾天 → 補完整
            if full or time.time() - t0 > budget: continue
            run(f"補 {kind}{y}{m:02d}", lambda: f(date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])))
    print("期權專區:", {k: v[0] if isinstance(v, tuple) else v for k, v in S.items()}, f"{time.time() - t0:.0f} 秒")


def expiry(e):
    """202701W1 = 第 1 個星期三、202701F1 = 第 1 個星期五、202701 = 第 3 個星期三"""
    y, m = int(e[:4]), int(e[4:6]); wd, n = (4, int(e[7])) if "F" in e else (2, int(e[7])) if "W" in e else (2, 3); f = date(y, m, 1)
    return f + timedelta(days=(wd - f.weekday()) % 7 + 7 * (n - 1))


MN = {"TX": "臺股期貨", "MTX": "小型臺指", "TMF": "微型臺指期貨", "TE": "電子期貨", "ZEF": "小型電子期貨", "TF": "金融期貨", "ZFF": "小型金融期貨", "XIF": "非金電期貨", "GTF": "櫃買期貨", "G2F": "富櫃200期貨", "E4F": "臺灣永續期貨", "BTF": "臺灣生技期貨", "SOF": "半導體30期貨",
      "SHF": "航運期貨", "M1F": "臺灣中型100期貨", "TJF": "東證期貨", "UDF": "美國道瓊期貨", "SPF": "美國標普500期貨", "UNF": "美國那斯達克100期貨", "SXF": "美國費城半導體期貨", "F1F": "英國富時100期貨"}


def idxmg(c):
    """指數期貨一口 [原始, 維持] 保證金(futmargin 存的期交所一覽表);名稱對不上就留空"""
    try: S = json.load(open("data/futmargin.json", encoding="utf-8"))
    except Exception: return None
    k = {"TX": "tx", "MTX": "mtx", "TMF": "tmf"}.get(c)
    if k: return S["v"][k][:2]
    nm = lambda s: re.sub(r"期貨|契約|\s|\(.*?\)", "", s); return next((q[:2] for a, q in S.get("all", {}).items() if c in MN and nm(a) == nm(MN[c])), None)


def build(quotes, spot):
    """算好給網頁的三份 JSON,回傳摘要。quotes = {代號: [名稱, 收盤, 民國日期…]}、spot = 加權收盤"""
    F = load("f", 13)
    if F.empty: return None
    js = lambda o, f: json.dump(o, open(f"{W}/{f}", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.makedirs(W, exist_ok=True); z = lambda v, n=4: None if v is None or v != v else round(float(v), n) if float(v) % 1 else int(v)
    rd = lambda f, o: json.load(open(f"{D}/{f}", encoding="utf-8")) if os.path.exists(f"{D}/{f}") else o
    mg, ng, far = rd("mg.json", {}), rd("night.json", {}), rd("far.json", {}); FM = {}; days = sorted(F.d.unique())[-252:]; F = F[F.d.isin(days)]; last = days[-1]; pos = {d: i for i, d in enumerate(days)}
    I, K, G = [], [], {}
    for c, q in F.sort_values("d").groupby("c"):
        r = q.iloc[-1]
        if r.d < days[-min(6, len(days))]: continue                          # 已下市
        p = q.iloc[-2] if len(q) > 1 else None; av = q.v.tail(20).mean()
        n = ng.get(c); n = [n[0], z(n[2]), z(n[3], 2)] if n and n[0] > r.d else None
        if c in far and far[c][0] == r.d and len(far[c][1]) > 1: FM[c] = [[a, z(b), z(p2, 2), v2, o2] for a, b, p2, v2, o2 in far[c][1]]
        G[c] = [pos[q.d.iloc[0]], [z(v) for v in q.set_index("d").s.reindex(days[pos[q.d.iloc[0]]:])], [int(v) if v == v else 0 for v in q.set_index("d").v.reindex(days[pos[q.d.iloc[0]]:])], [int(v) if v == v else None for v in q.set_index("d").oi.reindex(days[pos[q.d.iloc[0]]:])], [z(v) for v in q.set_index("d").f.reindex(days[pos[q.d.iloc[0]]:])]]
        base = [c, z(r.x), z(r.p, 2), int(r.v), int(av), int(r.oi), None if p is None else int(r.oi - p.oi), r.m, r.d, n]
        if c in IDX: nm, grp, u, un = IDX[c]; I.append(base + [nm, grp, u, un, z(r.f), *(idxmg(c) or [None, None])])
        elif c in mg:
            sc, nm, a, b = mg[c]; etf = sc.startswith("00"); sm = nm.startswith("小型") or "小型" in nm; u = (1000 if sm else 10000) if etf else (100 if sm else 2000); Q = quotes.get(sc)
            K.append(base + [nm, sc, u, round(a * r.x * u) if a < 1 else int(a), z(Q[1]) if Q else None, str(Q[2]) if Q else "", 1 if etf else 0, 1 if sm else 0])
    order = list(IDX); I.sort(key=lambda r: order.index(r[0])); K.sort(key=lambda r: -r[3]); js(dict(t=days, s=G), "f.json")
    # 選擇權
    O = load("o", 4); X = []; OH = {}; od = ""
    if not O.empty:
        od = O.d.max(); ds = sorted(O.d.unique())[-60:]; O = O[O.d.isin(ds)]; pd_ = ds[-2] if len(ds) > 1 else ""; ip = {d: i for i, d in enumerate(ds)}; now = O[O.d == od]
        for e, q in now.groupby("e"):
            xd = str(q.xd.dropna().iloc[0]) if q.xd.notna().any() else ""; xd = xd[:8] if re.fullmatch(r"\d{8}.*", xd) else f"{expiry(e):%Y%m%d}"
            if xd <= od or q.oi.sum() < (1 if len(e) == 6 else 50): continue
            pv = O[(O.d == pd_) & (O.e == e)].set_index(["k", "t"]).oi; ks = sorted(q.k.unique()); M = {(r.k, r.t): r for r in q.itertuples()}
            cell = lambda k, t: (lambda r: None if r is None else [z(r.s), z(r.p), int(r.v), int(r.oi), int(r.oi - pv.get((k, t), 0))])(M.get((k, t)))
            R = [[int(k), cell(k, "C"), cell(k, "P")] for k in ks]; oi = lambda r, i: r[i][3] if r[i] else 0
            pain = min(ks, key=lambda x: sum(oi(r, 1) * max(x - r[0], 0) + oi(r, 2) * max(r[0] - x, 0) for r in R)); both = [r for r in R if r[1] and r[2] and r[1][0] and r[2][0]]
            # 價平跨式:用買權價和賣權價最接近的履約價
            atm = min(both, key=lambda r: abs(r[1][0] - r[2][0])) if both else None
            X.append(dict(e=e, x=xd, r=R, pain=int(pain), res=int(max(R, key=lambda r: oi(r, 1))[0]), sup=int(max(R, key=lambda r: oi(r, 2))[0]), co=sum(oi(r, 1) for r in R), po=sum(oi(r, 2) for r in R), atm=atm and [atm[0], z(atm[1][0] + atm[2][0], 1), z(atm[0] + atm[1][0] - atm[2][0], 0)]))
            h = O[O.e == e]; OH[e] = {}
            for (k, t), w in h.groupby(["k", "t"]):
                if (k, t) not in M: continue
                w = w.set_index("d"); i0 = ip[w.index.min()]; ix = ds[i0:]; OH[e][f"{t}{int(k)}"] = [i0, [z(v) for v in w.s.reindex(ix)], [int(v) if v == v else 0 for v in w.v.reindex(ix)], [int(v) if v == v else None for v in w.oi.reindex(ix)]]
        X.sort(key=lambda x: x["x"]); js(dict(t=ds, s=OH), "oh.json")
    rc = lambda f: list(csv.DictReader(open(f"{D}/{f}", encoding="utf-8"))) if os.path.exists(f"{D}/{f}") else []
    P = [[r["d"], int(r["pv"]), int(r["cv"]), int(r["po"]), int(r["co"])] for r in rc("pc.csv")][-252:]; N = [[r["d"], *(int(r[a + b]) for a in "cp" for b in "fis")] for r in rc("inst.csv")][-130:]
    tx = pd.read_csv("data/taiex.csv", usecols=["Date", "Close"]); tx = {re.sub(r"\D", "", a): b for a, b in zip(tx.Date, tx.Close)}
    try: J = json.load(open("data/nav20.json")); h6 = dict(w=round(J["w"][-1][0]), d=f"{pd.read_csv('data/taiex.csv', usecols=['Date']).Date[lambda q: q >= J['s']].iloc[len(J['w']) - 1]}"[5:].replace("-", "/"))
    except Exception as e: print("6/6 持股比例讀不到", e); h6 = {}
    m = dict(h6=h6, d=last, od=od, sp=round(spot, 2), I=I, K=K, F=FM, X=X, P=[p + [z(tx.get(p[0]), 0)] for p in P], N=[n + [z(tx.get(n[0]), 0)] for n in N]); js(m, "m.json"); print(f"期權專區:指數類 {len(I)}、個股 {len(K)}、選擇權到期 {len(X)},資料日 {last}/{od}")
    return m


CSS = """<style>.g4{border:1.5px solid #9d1c5a!important;background:#fff8fb!important;margin-top:10px;border-radius:12px;padding:6px 10px 8px;position:relative}.g4>.gh{background:#9d1c5a}.g4>a{display:flex;flex-wrap:wrap;align-items:center;gap:3px 8px;padding:7px 12px;border-radius:999px;font-size:13px;font-weight:600;text-decoration:none;color:#9d1c5a;background:#fbeaf2;margin-top:6px;cursor:pointer}.g4>a small{color:#555;font-weight:500;font-size:12.5px}.g4 .mgc{flex:none!important;margin-top:6px;max-width:none!important;border-radius:14px!important;width:100%}.g4 .mgp{position:static!important;width:auto!important;box-shadow:none!important;border:0!important;border-top:1px solid #d5e2f3!important;border-radius:0 0 12px 12px!important;max-height:none!important}
.g4 .ixc{border:1.5px solid #e3b6cd;border-radius:12px;background:#fff;margin-top:4px;overflow:hidden}.g4 .ixc>a{text-decoration:none;color:#222;display:block;cursor:pointer}.g4 .ixc>a.ixh{display:flex;justify-content:space-between;align-items:center;background:#fbeaf2;color:#9d1c5a;padding:7px 12px;font-size:14px}.ixh i,.ixr i{font-style:normal;font-weight:500;color:#777;font-size:12px}.ixh span{font-size:12.5px;font-weight:700}.ixn{padding:5px 12px 1px;font-size:12px;color:#666}.g4 .ixc>a.ixr{padding:6px 12px;border-top:1px solid #f1e3ea;font-size:13px;line-height:1.5}.ixr:hover{background:#fdf6fa}.ixn+.ixr{border-top:0!important}.ix1,.ix2{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}.ix1>b{font-size:14px;color:#9d1c5a}.ixp{font-size:15px}.ix2{color:#555;font-size:12.5px}.ix3{display:grid;grid-template-columns:repeat(3,1fr);gap:0 6px;color:#555;font-size:12.5px}.ix3 b{color:#1a5fb4;font-size:13.5px}.ix3 i{display:block;line-height:1.35}.g4 .ixc .mgc{border:0!important;border-top:1px solid #f1e3ea!important;border-radius:0!important;margin:0}
#dvm{position:fixed;inset:0;background:rgba(0,0,0,.5);z-index:9999;display:none;align-items:center;justify-content:center}#dvm.on{display:flex}#dvm .dvb{position:relative;background:#fff;color:#222;width:min(1040px,97vw);height:92vh;border-radius:12px;display:flex;flex-direction:column;box-sizing:border-box;padding:10px 12px;font-size:13.5px;line-height:1.5}#dvm .dvx0{position:absolute;right:10px;top:9px;border:1.5px solid #9d1c5a;color:#9d1c5a;background:#fff;border-radius:8px;font:700 13px/1.5 inherit;font-family:inherit;padding:2px 11px;cursor:pointer}
#dvm h3{margin:0 70px 6px 0;font-size:16.5px}#dvm h3 small{font-weight:500;color:#777;font-size:12px}#dvm .tb{display:flex;flex-wrap:wrap;gap:6px;margin:3px 0 6px}#dvm .tb button{font:700 13px/1.6 inherit;font-family:inherit;border:1.5px solid #9d1c5a;color:#9d1c5a;background:#fff;border-radius:999px;padding:2px 12px;cursor:pointer}#dvm .tb button.on{background:#9d1c5a;color:#fff}#dvm .t2 button{border-color:#1a5fb4;color:#1a5fb4;font-size:12.5px;padding:1px 10px}#dvm .t2 button.on{background:#1a5fb4;color:#fff}
#dvm .tb.sg{gap:0;flex-wrap:nowrap;border:1.5px solid #9d1c5a;border-radius:10px;overflow:hidden}#dvm .tb.sg.t2{border-color:#1a5fb4}#dvm .tb.sg button{flex:1 1 auto;border:0;border-radius:0;padding:4px 3px;white-space:nowrap}#dvm .tb.sg button+button{border-left:1px solid #e3b6cd}#dvm .tb.sg.t2 button+button{border-left-color:#b9cfe9}#dvm .tb.s6{display:grid;grid-template-columns:repeat(3,1fr)}#dvm .tb.s6 button{border-left:0}#dvm .tb.s6 button:nth-child(n+4){border-top:1px solid #b9cfe9}#dvm .tb.s6 button:not(:nth-child(3n+1)){border-left:1px solid #b9cfe9}#dvm .s3c{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px;margin:6px 0}#dvm .s3c>div{border:1.5px solid;border-radius:10px;padding:7px 11px;cursor:pointer}#dvm .s3c b.p{font-size:18px}#dvm td.w{white-space:normal;min-width:92px}
#dvm .ex{align-items:center;gap:4px 5px;margin:0 0 5px}#dvm .ex b{font-size:12.5px;color:#555}#dvm .ex button{padding:1px 8px}
#dvv{overflow:auto;flex:1;min-height:0;overscroll-behavior:contain}#dvm table{border-collapse:collapse;width:100%}#dvm th,#dvm td{padding:5px 7px;border-bottom:1px solid #eceff3;text-align:right;white-space:nowrap}#dvm th{position:sticky;top:-1px;background:#f7eaf1;font-size:12px;z-index:2;cursor:pointer}#dvm th.no{cursor:default}#dvm td:first-child,#dvm th:first-child{text-align:left;position:sticky;left:0;background:#fff;z-index:1}#dvm th:first-child{background:#f7eaf1;z-index:3}#dvm td small{display:block;color:#888;font-size:11.5px;line-height:1.35}#dvm tr.r{cursor:pointer}#dvm tr.r:hover td{background:#fdf3f8}#dvm .nm{color:#1a5fb4;font-weight:700;border-bottom:1px dotted #1a5fb4}
#dvm .u{color:#d9534f}#dvm .d{color:#2e9e5b}#dvm .n{color:#777;font-size:12px;margin:5px 0}#dvm .bx{border:1px solid #d8dee6;border-radius:10px;padding:7px 11px;margin:6px 0}#dvm .if{background:#f3f8fe;border-color:#c5d8ef;min-height:44px}#dvm .gd{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:7px;margin:6px 0}#dvm .gd>div{border:1px solid #d8dee6;border-radius:10px;padding:6px 10px}#dvm .gd small{display:block;color:#666;font-size:12px}#dvm .gd b{font-size:18px}#dvm svg{display:block;width:100%;touch-action:pan-y}#dvm input{font:600 14px/1.4 inherit;font-family:inherit;border:1.5px solid #c9ced6;border-radius:9px;padding:4px 10px;width:210px;max-width:60vw}#dvm details summary{cursor:pointer;color:#1a5fb4;font-weight:700}
#dvm .oi td{padding:2px 4px;border-bottom:1px solid #f3f4f6}#dvm .oi td:first-child{position:static;text-align:right}#dvm .oi i{display:inline-block;height:13px;border-radius:3px;vertical-align:middle}#dvm .oi .k small{color:inherit;font-weight:700}#dvm .oi .k small.u{color:#d9534f}#dvm .oi .k small.d{color:#2e9e5b}#dvm .oi .k{text-align:center;font-weight:700;background:#fafafa}#dvm .oi tr.at .k{background:#ffe9a8}#dvm .cn{text-align:center!important;font-weight:700;background:#f6f7f9!important}#dvm tr.at td.cn{background:#ffe9a8!important}#dvm .ci{background:#fdf1f0}#dvm .pi{background:#eef8f1}@media(max-width:600px){#dvm th,#dvm td{padding:5px 5px;font-size:12.5px}#dvm .dvb{padding:9px 8px}}</style>"""

JS = r"""<script>(function(){var M=null,FH=null,OH=null,m=document.getElementById('dvm');if(!m)return;document.body.appendChild(m);var V=document.getElementById('dvv'),T1=document.getElementById('dvt'),T2=document.getElementById('dvs'),st={t:'idx',g:'台股',q:'',s:3,a:-1,k:'全部',o:'sum',e:0,r:63,all:0},ch=null,top=0,ver='@V@';
var n0=function(v){return v==null?'—':Math.round(v).toLocaleString('en')},px=function(v){return v==null?'—':(+v).toLocaleString('en',{maximumFractionDigits:v<100?4:2})},md=function(d){d=String(d||'');return d.slice(4,6)+'/'+d.slice(6,8)},ym=function(d){return d.slice(0,4)+'/'+md(d)},pc=function(v){return v==null?'—':'<span class='+(v>0?'u':v<0?'d':'')+'>'+(v>0?'▲':v<0?'▼':'')+Math.abs(v).toFixed(2)+'%</span>'},df=function(v){return v==null?'—':'<span class='+(v>0?'u':v<0?'d':'')+'>'+(v>0?'+':v<0?'−':'')+Math.abs(v).toLocaleString('en')+'</span>'},wn=function(v){return v==null?'—':v>=1e4?(v/1e4).toLocaleString('en',{maximumFractionDigits:v<1e6?2:1})+' 萬':n0(v)};
function get(f,cb){fetch('drv/'+f+'?v='+ver).then(function(r){return r.json()}).then(cb).catch(function(){V.innerHTML='<div class=bx>資料沒載入成功,請關掉再點一次。</div>'})}
function open(t,c){st.t=t;ch=c?{c:c}:null;top=0;m.classList.add('on');document.body.style.overflow='hidden';if(M)draw();else{V.innerHTML='<div class=bx>載入中…</div>';get('m.json',function(j){M=j;st.e=Math.max(0,M.X.findIndex(function(x){return x.e.length==6}));draw()})}}
function close(){m.classList.remove('on');document.body.style.overflow=''}
function bt(L,cur,cls,cb){var d=document.createElement('div');d.className='tb '+cls;L.forEach(function(x){var b=document.createElement('button');b.type='button';b.textContent=x[1];b.className=x[0]===cur?'on':'';b.onclick=function(){cb(x[0])};d.appendChild(b)});return d}
var WD='日一二三四五六',en=function(e){var y=+e.slice(0,4),q=+e.slice(4,6);return e.length==6?q+' 月(月選)':q+' 月第 '+e[7]+' 個週'+(e[6]=='F'?'五':'三')},dl=function(x){var a=function(s){return Date.UTC(+s.slice(0,4),+s.slice(4,6)-1,+s.slice(6,8))};return Math.round((a(x)-a(M.od))/864e5)};
function draw(){T1.innerHTML='';T1.appendChild(bt([['idx','指數期貨'],['stk','個股期貨'],['opt','選擇權']],st.t,'sg',function(k){st.t=k;ch=null;draw()}));T2.innerHTML='';if(ch){chart();return}
if(st.t=='idx')idx();else if(st.t=='stk')stk();else opt()}
function sorter(R,F){return R.slice().sort(function(a,b){var x=F(a),y=F(b);return x==null?1:y==null?-1:(x<y?-1:x>y?1:0)*st.a})}
function th(L){return '<tr>'+L.map(function(x,i){return x[1]==null?'<th class=no>'+x[0]:'<th data-s="'+x[1]+'">'+x[0]+(st.s===x[1]?(st.a<0?' ▼':' ▲'):'')}).join('')+'</tr>'}
function night(r){return r[9]?px(r[9][1])+'<small>'+pc(r[9][2])+' '+md(r[9][0])+'場</small>':'—'}
function rows(R,H,f){V.innerHTML='<table>'+th(H)+R.map(function(r){return '<tr class=r data-c="'+r[0]+'">'+f(r)+'</tr>'}).join('')+'</table>'}
function idx(){T2.appendChild(bt(['台股','海外','商品','匯率'].filter(function(g){return M.I.some(function(r){return r[11]==g})}).map(function(g){return [g,g=='台股'?'台股指數':g=='海外'?'海外指數':g]}),st.g,'t2',function(g){st.g=g;draw()}));
var R=M.I.filter(function(r){return r[11]==st.g});rows(R,[['商品'],['近月價<br>漲跌・日期'],['下個月<br>比近月'],['夜盤'],['一口保證金<br>一口總值'],['成交量<br>20 日均'],['未平倉<br>增減']],function(r){return '<td><span class=nm>'+r[10]+'</span><small>'+r[0]+'・'+(+r[7].slice(4))+' 月</small><td><b>'+px(r[1])+'</b><small>'+pc(r[2])+' '+md(r[8])+'</small><td>'+px(r[14])+(r[14]==null?'':'<small>'+gap(r[14],r[1])+'</small>')+'<td>'+night(r)+'<td><b>'+wn(r[15])+'</b><small>'+(r[12]?wn(r[1]*r[12]):'—')+'</small><td>'+n0(r[3])+'<small>'+n0(r[4])+'</small><td>'+n0(r[5])+'<small>'+df(r[6])+'</small>'});
V.insertAdjacentHTML('beforeend','<div class=n>點商品看走勢。成交量含夜盤,未平倉是全部月份加總。'+(st.g=='台股'?'大盤收 '+px(M.sp)+'。期貨比大盤低叫逆價差、高叫正價差,除息旺季逆價差比較大是正常的。':'')+'來源:期交所每日行情。</div>')}
function gap(a,b){var v=+(a-b).toFixed(b<100?4:2);return v?'<span class='+(v>0?'u':'d')+'>'+(v>0?'+':'−')+px(Math.abs(v))+'</span>':'0'}
var w3=function(m){var y=+m.slice(0,4),q=+m.slice(4,6)-1,d=new Date(Date.UTC(y,q,1)),x=1+(3-d.getUTCDay()+7)%7+14;return (q+1)+'/'+x};
function months(r,S){var A=M.F&&M.F[r[0]];if(!A)return '';var ex=S||r[11]=='台股',b=S?r[14]:(/^(TX|MTX|TMF)$/.test(r[0])?M.sp:null);return '<div class=bx style="padding:7px 0 2px"><div style="padding:0 11px 4px"><b>各月份一起看</b> <small style="color:#777">'+md(r[8])+' 結算價</small></div><div style="overflow-x:auto"><table><tr><th class=no>月份<th class=no>價格<br>漲跌<th class=no>比近月'+(b?'<th class=no>比'+(S?'現貨':'大盤'):'')+'<th class=no>成交量<th class=no>未平倉</tr>'+A.map(function(q,i){return '<tr><td><b>'+(q[0].slice(0,4)==r[7].slice(0,4)?'':q[0].slice(0,4)+' 年 ')+(+q[0].slice(4))+' 月</b><small>'+(i?'':'近月・')+(ex?w3(q[0])+' 到期':'')+'</small><td><b>'+px(q[1])+'</b><small>'+pc(q[2])+'</small><td>'+(i?gap(q[1],A[0][1]):'—')+(b?'<td>'+gap(q[1],b)+'<small>'+((q[1]/b-1)*100).toFixed(2)+'%</small>':'')+'<td>'+n0(q[3])+'<td>'+n0(q[4])+'</tr>'}).join('')+'</table></div><div class=n style="padding:0 11px">'+(ex?'遠月比近月便宜,常是因為中間會除息,<b>不等於市場看跌</b>。':'')+'月份越遠成交量越少,買賣價差越大。'+(ex?'到期日是當月第 3 個週三,遇假日順延。':'')+'</div></div>'}
function bs(r){return r[14]==null||!r[1]?null:(r[1]/r[14]-1)*100}
var SF={3:function(r){return r[3]},2:function(r){return r[2]},5:function(r){return r[5]},6:function(r){return r[6]},13:function(r){return r[13]},b:bs,4:function(r){return r[4]?r[3]/r[4]:null}};
function stk(){var w=document.createElement('div');w.className='tb';w.innerHTML='<input placeholder="打代號或名稱,例如 2330" value="'+st.q.replace(/"/g,'')+'">';T2.appendChild(w);var I=w.firstChild;I.oninput=function(){st.q=I.value;list()};T2.appendChild(bt(['全部','大型(2,000 股)','小型(100 股)','ETF'].map(function(x){return [x,x]}),st.k,'t2',function(k){st.k=k;draw()}));list()}
function list(){var q=st.q.trim().toLowerCase().replace(/臺/g,'台'),A=M.K.filter(function(r){return (st.k=='全部'||(st.k=='ETF'?r[16]:!r[16]&&(st.k[0]=='小'?r[17]:!r[17])))&&(!q||(r[11]+r[10]+r[0]).toLowerCase().replace(/臺/g,'台').indexOf(q)>=0)}),R=sorter(A,SF[st.s]||SF[3]),N=st.all?R.length:Math.min(60,R.length);
rows(R.slice(0,N),[['股票'],['期貨近月<br>漲跌・日期',2],['一口保證金<br>一口總值',13],['現貨<br>價差','b'],['成交量<br>20 日均',3],['未平倉',5],['增減',6]],function(r){var b=bs(r);return '<td><span class=nm>'+r[10]+'</span><small>'+r[11]+'・'+r[0]+'</small><td><b>'+px(r[1])+'</b><small>'+pc(r[2])+' '+md(r[8])+'</small><td><b>'+wn(r[13])+'</b><small>'+wn(r[1]*r[12])+'</small><td>'+px(r[14])+'<small>'+(b==null?'—':'<span class='+(b>0?'u':b<0?'d':'')+'>'+(b>0?'+':'')+b.toFixed(2)+'%</span>')+'</small><td>'+n0(r[3])+'<small>'+n0(r[4])+'</small><td>'+n0(r[5])+'<td>'+df(r[6])});
V.insertAdjacentHTML('beforeend',(R.length>N?'<div class=tb style="justify-content:center"><button type=button id=dvmo>再看其他 '+(R.length-N)+' 檔</button></div>':'')+'<div class=n>共 '+R.length+' 檔,點股票看走勢、點表頭排序。<b>價差</b> = 期貨比現貨貴(+)或便宜(−)多少;除息前期貨常會比較便宜。保證金照期交所比例和近月價估算,期貨商可能收更多。成交量少的,買賣價差大,不容易成交。</div>');var o=document.getElementById('dvmo');if(o)o.onclick=function(){st.all=1;list()}}
function opt(){if(!M.X.length){V.innerHTML='<div class=bx>選擇權資料還沒抓到,下次更新再看。</div>';return}
T2.appendChild(bt([['sum','重點'],['oi','支撐壓力'],['tq','報價表'],['s3','三個月±5%'],['pc','多空比'],['in','法人']],st.o,'t2 sg s6',function(k){st.o=k;draw()}));if(st.e>=M.X.length)st.e=0;
if(st.o=='s3')return s3();if(st.o=='pc')return pcr();if(st.o=='in')return ins();[['月選',1],['週選',0]].forEach(function(w){var L=[];M.X.forEach(function(x,i){if((x.e.length==6)==!!w[1])L.push([i,(w[1]?'':x.e[6]=='F'?'五 ':'三 ')+(+x.x.slice(4,6))+'/'+(+x.x.slice(6,8))])});if(!L.length)return;var d=bt(L,st.e,'t2 ex',function(i){st.e=i;draw()}),b=document.createElement('b');b.textContent=w[0];d.insertBefore(b,d.firstChild);T2.appendChild(d)});var X=M.X[st.e];if(st.o!='sum'){var lg=document.createElement('div');lg.className='n';lg.style.margin='2px 0 4px';lg.innerHTML=(st.o=='oi'?'<b class=u>◀ 左:買權(壓力)</b>　<b class=d>右:賣權(支撐)▶</b>　長條 = 未平倉口數,小字 = 比前一天增減':'<b class=u>◀ 左:買權 Call(看漲)</b>　<b class=d>右:賣權 Put(看跌)▶</b>　點權利金看走勢');T2.appendChild(lg)}(st.o=='sum'?sum:st.o=='oi'?oi:tq)(X)}
function pct(v){var a=(v/M.sp-1)*100;return (a>=0?'高 ':'低 ')+Math.abs(a).toFixed(1)+'%'}
function sum(X){var r=X.co?X.po/X.co*100:null,a=X.atm,L=dl(X.x);V.innerHTML='<div class=gd><div><small>大盤收盤</small><b>'+n0(M.sp)+'</b><small>'+md(M.d)+'</small></div><div><small>壓力:買權未平倉最多</small><b class=u>'+n0(X.res)+'</b><small>比大盤'+pct(X.res)+'</small></div><div><small>支撐:賣權未平倉最多</small><b class=d>'+n0(X.sup)+'</b><small>比大盤'+pct(X.sup)+'</small></div><div><small>最大痛點</small><b>'+n0(X.pain)+'</b><small>比大盤'+pct(X.pain)+'</small></div>'
+(a?'<div><small>到期前市場預估上下波動</small><b>±'+n0(a[1])+' 點</b><small>約 ±'+(a[1]/a[2]*100).toFixed(1)+'%,'+n0(a[2]-a[1])+' ~ '+n0(a[2]+a[1])+'</small></div>':'')+'<div><small>多空比(賣權÷買權未平倉)</small><b>'+(r==null?'—':r.toFixed(0)+'%')+'</b><small>只算這個到期日</small></div><div><small>到期</small><b>'+md(X.x)+'</b><small>還有 '+L+' 天</small></div></div>'
+'<div class=bx><b>怎麼看</b><br>・<b class=u>壓力</b>、<b class=d>支撐</b>:賣方押最多錢的地方,接近時常會有攻防,<b>不是一定過不去或跌不破</b>。<br>・<b>最大痛點</b>:結算在這個價位,買方合計拿回最少。越接近到期才越有參考性。<br>・<b>預估波動</b>:同一個履約價的買權加賣權權利金,代表市場覺得到期前大概會動多少。</div>'
+'<details class=bx><summary>買權、賣權是什麼?買方和賣方差在哪?</summary><table style="margin-top:5px"><tr><th class=no><th class=no>看法<th class=no>最多賺<th class=no>最多賠</tr><tr><td>買 買權 Call<td>大漲<td>沒上限<td>權利金</tr><tr><td>買 賣權 Put<td>大跌<td>很大<td>權利金</tr><tr><td>賣 買權<td>不會漲過<td>權利金<td><b class=u>沒上限</b></tr><tr><td>賣 賣權<td>不會跌破<td>權利金<td><b class=u>很大</b></tr></table><div class=n>台指選擇權 1 點 = 50 元。例:權利金 200 點 = 1 萬元。賣方要付保證金,可能賠超過本金。</div></details>'+(document.getElementById('ptd')?'<div class=tb><button type=button id=dvpt>🛡 看網站的「買 put」燈號和回測</button></div>':'');
var b=document.getElementById('dvpt');if(b)b.onclick=function(){close();var e=document.getElementById('ptd');e.open=true;if(window.NAVGO)NAVGO(e);else e.scrollIntoView()}}
function s3(){var L=M.X.filter(function(x){return x.e.length==6}),X=L.slice().sort(function(a,b){return Math.abs(dl(a.x)-91)-Math.abs(dl(b.x)-91)})[0];if(!X){V.innerHTML='<div class=bx>還沒有三個月後的月選資料。</div>';return}
var pk=function(i,k){var z=X.r.filter(function(r){return r[i]&&r[i][0]});return z.sort(function(a,b){return Math.abs(a[0]-k)-Math.abs(b[0]-k)})[0]},c=pk(1,M.sp*1.05),p=pk(2,M.sp*.95),H=M.h6||{},out=!(H.w>=99),D=dl(X.x);
var card=function(r,i){if(!r)return '';var q=r[i],C=i==1,k=r[0],be=C?k+q[0]:k-q[0],f=(k/M.sp-1)*100;return '<div data-q="'+(C?'C':'P')+k+'" style="border-color:'+(C?'#d9534f':'#2e9e5b')+'"><b class='+(C?'u':'d')+'>'+(C?'買 買權(賭漲)':'買 賣權(賭跌・避險)')+'</b> <small style="color:#777">履約價 '+n0(k)+'(價外 '+Math.abs(f).toFixed(1)+'%)</small><br><b class=p>'+n0(q[0]*50)+' 元</b> 一口<small style="color:#777">('+px(q[0])+' 點・'+md(M.od)+' 結算)</small><br>到期要<b>'+(C?'漲破 ':'跌破 ')+n0(be)+'</b>('+(C?'漲 ':'跌 ')+Math.abs((be/M.sp-1)*100).toFixed(1)+'%)才開始賺<br><small style="color:#777">最多賠 '+n0(q[0]*50)+' 元・成交 '+n0(q[2])+' 口・未平倉 '+n0(q[3])+' 口'+(q[2]<50?'・<b class=u>成交少,買賣價差大</b>':'')+'</small><br><span class=nm>看這口的走勢 ▸</span></div>'};
var pl=function(r,i,v){if(!r)return '—';var g=Math.max(0,i==1?v-r[0]:r[0]-v)-r[i][0];return '<b class='+(g>0?'u':'d')+'>'+(g>0?'+':'−')+n0(Math.abs(g*50))+'</b><small>'+(g>0?'+':'−')+Math.abs(g/r[i][0]*100).toFixed(0)+'%</small>'};
V.innerHTML='<div class=bx style="border-color:'+(out?'#e0a800;background:#fff8e1':'#a9d8ba;background:#f3fbf6')+'"><b>現在 6/6:'+(out?'出場後'+(H.w>0?',股票分批買回到 '+H.w+'%':',空手'):'持有中')+'</b>'+(H.d?' <small style="color:#777">'+H.d+'</small>':'')+'<br>'+(out?'過去這種時候買買權,平均賠 56%,<b>不適合買買權</b>。買賣權要看「🛡 買 put」燈。':'過去這種時候買買權平均是賺的(+82%),但仍有 6 成的次數賠錢。')+'</div><div class=n>用最接近三個月的月選:<b>'+md(X.x)+' 到期</b>,還有 '+D+' 天</div><div class=s3c>'+card(c,1)+card(p,2)+'</div>'
+'<div class=bx style="padding:7px 0 2px"><div style="padding:0 11px 4px"><b>抱到到期,一口賺賠多少(元)</b></div><table><tr><th class=no>到期時大盤<th class=no>買買權<th class=no>買賣權</tr>'+[20,15,10,5,0,-5,-10,-15,-20].map(function(g){var v=M.sp*(1+g/100);return '<tr><td><b>'+(g>0?'漲 '+g+'%':g<0?'跌 '+-g+'%':'不動')+'</b><small>'+n0(v)+'</small><td>'+pl(c,1,v)+'<td>'+pl(p,2,v)+'</tr>'}).join('')+'</table></div>'
+'<div class=bx><b>先看重點</b><br>・平時每三個月都買買權:<b>10 次有 7 次賠,6 次權利金全部歸零</b>,最多連賠 9 次。<br>・平均會賺,是靠少數幾次大漲,而且<b>集中在 2019 年以後</b>;2018 以前平均賠 20%。<br>・6/6 出場中買買權最差,平均賠 56%。<br>・權利金只要比估計貴 2 成,平時買就從賺變成賠。<br>・要做的話,每次只用<b>賠光也沒關係的小錢</b>。每次用資產 10% 買,過去最多回落 90%;用 3% 也回落 48%。</div>'
+'<details class=bx><summary>回測明細(2007~2026)</summary><div style="overflow-x:auto;margin-top:5px"><table><tr>'+['買法','筆數','平均','勝率','賺賠比','最差一成','2018 以前','2019 起'].map(function(h){return '<th class=no>'+h}).join('')+'</tr>'+@S3@.map(function(r){return '<tr>'+r.map(function(x,i){return '<td'+(i?'':' class=w')+'>'+(i==2?'<b>'+x+'</b>':x)}).join('')+'</tr>'}).join('')+'</table></div><div class=n>都是三個月、價外 5%,報酬 = 權利金賺賠幾 %。選擇權沒有長期歷史報價,<b>權利金是估算的</b>(近 30 日波動 ×1.1,買貴 5%、賣便宜 5%),和「🛡 買 put」燈同一套。6/6 持有中 = 全部買回隔天買,到期續買,出場就賣。以上是歷史回測,不是投資建議。</div></details>';
[].forEach.call(V.querySelectorAll('[data-q]'),function(b){b.onclick=function(e){e.stopPropagation();st.e=M.X.indexOf(X);ch={o:b.dataset.q};top=0;draw();V.scrollTop=0}})}
function nearK(X){var c=M.sp,R=X.r;if(st.all)return R;var lo=Math.min(X.sup,c*.94),hi=Math.max(X.res,c*1.06);return R.filter(function(r){return r[0]>=lo-1&&r[0]<=hi+1})}
function atk(R){return R.reduce(function(a,r){return Math.abs(r[0]-M.sp)<Math.abs(a-M.sp)?r[0]:a},1e9)}
function more(X){V.insertAdjacentHTML('beforeend','<div class=tb style="justify-content:center"><button type=button id=dvmo>'+(st.all?'只看大盤附近':'看全部履約價')+'</button></div>');document.getElementById('dvmo').onclick=function(){st.all=st.all?0:1;draw()}}
function mid(){var a=V.querySelector('tr.at');if(a)V.scrollTop=Math.max(0,a.offsetTop-V.clientHeight/2)}
function oi(X){var R=nearK(X),mx=1;R.forEach(function(r){[1,2].forEach(function(i){if(r[i])mx=Math.max(mx,r[i][3])})});var at=atk(R),c=function(r,i,k){var q=r[i];if(!q||!q[3])return '<td>';var b='<i style="width:'+Math.max(2,q[3]/mx*100)*.45+'%;background:'+(i==1?'#e5736f':'#4fae79')+'"></i>',t=' <b>'+n0(q[3])+'</b> <span style="font-size:11px">'+df(q[4])+'</span> ';return i==1?'<td style="text-align:right">'+t+b:'<td style="text-align:left">'+b+t};
V.innerHTML='<table class=oi>'+R.slice().reverse().map(function(r){return '<tr class="r'+(r[0]==at?' at':'')+'" data-k='+r[0]+'>'+c(r,1,r[0]==X.res).replace('<td','<td width=43%')+'<td class=k>'+n0(r[0])+(r[0]==X.res?'<small class=u>壓力</small>':'')+(r[0]==X.sup?'<small class=d>支撐</small>':'')+(r[0]==X.pain?'<small>痛點</small>':'')+c(r,2,r[0]==X.sup).replace('<td','<td width=43%')+'</tr>'}).join('')+'</table><div class=n>黃底 = 最接近大盤 '+n0(M.sp)+' 的履約價。點一列看那個履約價的走勢。</div>';more(X);mid()}
function tq(X){var R=nearK(X),at=atk(R),c=function(q,o,t,k){return ['<b'+(q?' class=nm':'')+'>'+px(q&&q[0])+'</b><small>'+(q&&q[1]!=null?(q[1]>0?'<span class=u>▲'+px(q[1]):q[1]<0?'<span class=d>▼'+px(-q[1]):'<span>0')+'</span>':'—')+'</small>',q?n0(q[2]):'—',q?n0(q[3])+'<small>'+df(q[4])+'</small>':'—'].map(function(h,i){return '<td '+(q?'data-o="'+t+k+'"':'')+' class="'+(o?t=='C'?'ci':'pi':'')+'" style="position:static;text-align:right;cursor:pointer'+(o?';background:'+(t=='C'?'#fdf1f0':'#eef8f1'):'')+'">'+h})};
V.innerHTML='<table><tr>'+['未平倉','成交量','權利金','履約價','權利金','成交量','未平倉'].map(function(t,i){return '<th class=no style="left:auto;text-align:'+(i==3?'center':'right')+'">'+t}).join('')+'</tr>'
+R.map(function(r){var a=c(r[1],r[0]<M.sp,'C',r[0]).reverse(),b=c(r[2],r[0]>M.sp,'P',r[0]);return '<tr class="r'+(r[0]==at?' at':'')+'">'+a.join('')+'<td class=cn>'+n0(r[0])+b.join('')+'</tr>'}).join('')+'</table><div class=n>權利金是每日結算價,1 點 = 50 元。有底色 = 價內(現在履約就有價值)。黃底 = 最接近大盤。<b>點權利金看走勢</b>。</div>';more(X);mid()}
function pcr(){var P=M.P;if(!P.length){V.innerHTML='<div class=bx>多空比資料還沒抓到。</div>';return}var a=P.map(function(p){return p[4]?p[3]/p[4]*100:null}),l=P[P.length-1],v=a[a.length-1],S=a.filter(function(x){return x!=null}),k=S.filter(function(x){return x<v}).length/S.length*100;
V.innerHTML='<div class=gd><div><small>未平倉多空比・'+md(l[0])+'</small><b>'+v.toFixed(1)+'%</b><small>近 '+S.length+' 天裡,比 '+k.toFixed(0)+'% 的日子高</small></div><div><small>賣權未平倉</small><b>'+n0(l[3])+'</b><small>口</small></div><div><small>買權未平倉</small><b>'+n0(l[4])+'</b><small>口</small></div><div><small>成交量多空比</small><b>'+(l[1]/l[2]*100).toFixed(1)+'%</b><small>只看當天</small></div></div><div id=dvc></div><div class=bx>・<b>超過 100%</b> = 賣權的未平倉比買權多。常見說法是賣方敢賣很多賣權,覺得跌不下去,所以偏多;低於 100% 偏空。<br>・每次結算後數字會跳動,<b>看幾天的方向,不要只看一天</b>。這個指標本站還沒有回測,先當參考。</div>';
plot({t:P.map(function(p){return p[0]}),L:[['多空比','#9d1c5a',a,function(x){return x.toFixed(1)+'%'}]],R:['加權','#8a94a6',P.map(function(p){return p[5]})],b:100})}
function ins(){var N=M.N;if(!N.length){V.innerHTML='<div class=bx>法人資料還沒抓到。</div>';return}var l=N[N.length-1],p=N[N.length-2]||l,W=['外資','投信','自營商'];V.innerHTML='<div class=n>'+ym(l[0])+' 收盤,台指選擇權未平倉淨口數:<b class=u>正 = 買方</b>、<b class=d>負 = 賣方</b></div><table><tr><th class=no>法人<th class=no>買權<th class=no>比前一天<th class=no>賣權<th class=no>比前一天<th class=no>合起來看</tr>'+W.map(function(w,i){var c=l[1+i],q=l[4+i],s=c>=0?(q>=0?'買權賣權都買:押大波動':'買買權+賣賣權:偏多'):(q>=0?'賣買權+買賣權:偏空':'買權賣權都賣:押盤整');return '<tr><td><b>'+w+'</b><td>'+df(c)+'<td>'+df(c-p[1+i])+'<td>'+df(q)+'<td>'+df(q-p[4+i])+'<td style="text-align:left">'+(c||q?s:'—')}).join('')+'</table><div id=dvc></div><div class=bx>法人的選擇權常拿來替現貨、期貨避險,<b>不等於看多或看空</b>。要跟外資期貨淨未平倉一起看。</div>';
plot({t:N.map(function(x){return x[0]}),L:[['外資買權','#d9534f',N.map(function(x){return x[1]}),n0],['外資賣權','#2e9e5b',N.map(function(x){return x[4]}),n0]],b:0})}
function chart(){var b=document.createElement('div');b.className='tb';b.innerHTML='<button type=button>← 回列表</button>';b.firstChild.onclick=function(){ch=null;draw();V.scrollTop=top};T2.appendChild(b);V.innerHTML='<div class=bx>載入走勢中…</div>';
if(ch.o){var go=function(){var X=M.X[st.e],a=(OH.s[X.e]||{})[ch.o],k=ch.o.slice(1);if(!a){V.innerHTML='<div class=bx>這個履約價沒有走勢資料。</div>';return}V.innerHTML='<h3>'+en(X.e)+' '+n0(k)+' '+(ch.o[0]=='C'?'<span class=u>買權 Call</span>':'<span class=d>賣權 Put</span>')+' <small>'+md(X.x)+' 到期・1 點 = 50 元</small></h3><div id=dvc></div><div class=n>權利金用每日結算價。越接近到期,時間價值掉得越快,價外的最後會變 0。</div>';plot({t:OH.t.slice(a[0]),L:[['權利金',ch.o[0]=='C'?'#d9534f':'#2e9e5b',a[1],function(v){return px(v)+' 點('+n0(v*50)+' 元)'}]],V:a[2],O:a[3],z:1})};OH?go():get('oh.json',function(j){OH=j;go()});return}
var g=function(){var a=FH.s[ch.c],r=M.I.concat(M.K).filter(function(x){return x[0]==ch.c})[0];if(!a||!r){V.innerHTML='<div class=bx>沒有走勢資料。</div>';return}var S=r.length>17;V.innerHTML='<h3>'+r[10]+(S?'期 '+r[11]:'')+' <small>'+r[0]+'・'+(+r[7].slice(4))+' 月・'+md(r[8])+'</small> <b>'+px(r[1])+'</b> <small>'+pc(r[2])+'</small></h3><div id=dvr></div><div id=dvc></div><div class=gd>'+(S?'<div><small>一口</small><b>'+n0(r[12])+(r[16]?' 單位':' 股')+'</b><small>總值 '+wn(r[1]*r[12])+'</small></div><div><small>一口原始保證金(估)</small><b>'+wn(r[13])+'</b><small>槓桿約 '+(r[1]*r[12]/r[13]).toFixed(1)+' 倍</small></div><div><small>現貨</small><b>'+px(r[14])+'</b><small>期貨價差 '+(bs(r)==null?'—':(bs(r)>0?'+':'')+bs(r).toFixed(2)+'%')+'</small></div>':(r[12]?'<div><small>每點</small><b>'+n0(r[12])+' 元</b><small>一口總值 '+wn(r[1]*r[12])+'</small></div>':'')+(!S&&r[15]?'<div><small>一口原始保證金</small><b>'+n0(r[15])+'</b><small>維持 '+n0(r[16])+(r[12]?'・':'')+(r[12]?'槓桿約 '+(r[1]*r[12]/r[15]).toFixed(0)+' 倍':'')+'</small></div>':'')+(r[9]?'<div><small>夜盤 '+md(r[9][0])+'場</small><b>'+px(r[9][1])+'</b><small>'+pc(r[9][2])+'</small></div>':''))+'<div><small>未平倉</small><b>'+n0(r[5])+'</b><small>比前一天 '+df(r[6])+'</small></div></div>'+months(r,S)+'<div class=n>近月合約一個月接一個月,用每日結算價;<b>換月那天會跳一下</b>,不是真的漲跌。</div>';
var D=document.getElementById('dvr');(function rr(){D.innerHTML='';D.appendChild(bt([[21,'1 月'],[63,'3 月'],[126,'半年'],[252,'1 年']],st.r,'t2',function(k){st.r=k;rr()}));var s=Math.max(0,a[1].length-st.r);plot({t:FH.t.slice(a[0]+s),L:[['結算價','#1a5fb4',a[1].slice(s),px]],V:a[2].slice(s),O:a[3].slice(s),F:a[4]&&a[4].slice(s)})})()};FH?g():get('f.json',function(j){FH=j;g()})}
function plot(o){var C=document.getElementById('dvc'),W=Math.max(280,C.clientWidth),N=o.t.length-1,has=!!o.V,H=has?330:250,l=6,r=58,T=8,B=has?205:215,at=N;C.innerHTML='<div class="bx if"'+(has?'':' style="min-height:0"')+'></div><svg height='+H+'></svg>';var I=C.firstChild,S=C.lastChild,X=function(i){return l+(N?i*(W-l-r)/N:(W-l-r)/2)},rg=function(A){var a=1e18,b=-1e18;A.forEach(function(L){L.forEach(function(v){if(v!=null){a=Math.min(a,v);b=Math.max(b,v)}})});var p=(b-a)*.06||Math.abs(b)*.02||1;return [a-p,b+p]},q=rg(o.L.map(function(x){return x[2]}));if(o.b!=null){q[0]=Math.min(q[0],o.b);q[1]=Math.max(q[1],o.b)}if(o.z)q[0]=Math.min(0,q[0]);
var Y=function(v){return T+(q[1]-v)*(B-T)/(q[1]-q[0])},ln=function(A,y){var h='',m=1;A.forEach(function(v,i){if(v==null)return;h+=(m?'M':'L')+X(i).toFixed(1)+' '+y(v).toFixed(1);m=0});return h},h='',raw=(q[1]-q[0])/4,e=Math.pow(10,Math.floor(Math.log10(raw))),s=[1,2,2.5,5,10].map(function(z){return z*e}).filter(function(z){return z>=raw})[0];
for(var y=Math.ceil(q[0]/s)*s;y<=q[1];y+=s)h+='<path d="M'+l+' '+Y(y)+'H'+(W-r)+'" stroke="#eceff2"/><text x='+(W-r+4)+' y='+(Y(y)+4)+' font-size=11 fill="#777">'+(+y.toFixed(6)).toLocaleString('en')+'</text>';if(o.b!=null)h+='<path d="M'+l+' '+Y(o.b)+'H'+(W-r)+'" stroke="#8a94a6" stroke-dasharray="4 3"/>';
if(o.R){var z=rg([o.R[2]]);h+='<path d="'+ln(o.R[2],function(v){return T+(z[1]-v)*(B-T)/(z[1]-z[0])})+'" fill=none stroke="'+o.R[1]+'" stroke-width=1.4 opacity=.7 />'}
if(has){var mv=Math.max.apply(0,o.V.concat([1])),bw=Math.min(24,Math.max(1,(W-l-r)/(N+1)*.7)),z2=rg([o.O]);h+='<text x='+l+' y=226 font-size=11 fill="#666">▮ 成交量　<tspan fill="#e08a00">━ 未平倉</tspan></text>';o.V.forEach(function(v,i){var a=v/mv*72;h+='<rect x='+(X(i)-bw/2).toFixed(1)+' y='+(306-a).toFixed(1)+' width='+bw.toFixed(1)+' height='+a.toFixed(1)+' fill="#b9c7d9"/>'});h+='<path d="'+ln(o.O,function(v){return 234+(z2[1]-v)*72/(z2[1]-z2[0])})+'" fill=none stroke="#e08a00" stroke-width=1.6 />'}
o.L.forEach(function(L){h+='<path d="'+ln(L[2],Y)+'" fill=none stroke="'+L[1]+'" stroke-width=2.2 stroke-linejoin=round />'});var lx=-99;o.t.forEach(function(d,i){var k=N<70?i%Math.max(1,Math.ceil(N/5))==0:i==0||d.slice(4,6)!=o.t[i-1].slice(4,6);if(k&&X(i)-lx>44&&X(i)<W-r-20){lx=X(i);h+='<text x='+X(i)+' y='+(H-6)+' font-size=11 fill="#666">'+(N<70?md(d):d.slice(2,4)+'/'+d.slice(4,6))+'</text>'}});
function cur(){var c='<path d="M'+X(at)+' '+T+'V'+(H-22)+'" stroke="#555" stroke-dasharray="3 3"/>';o.L.forEach(function(L){if(L[2][at]!=null)c+='<circle cx='+X(at)+' cy='+Y(L[2][at])+' r=4 fill="'+L[1]+'" stroke="#fff"/>'});S.innerHTML=h+c;I.innerHTML='<b>'+ym(o.t[at])+'</b>　'+o.L.map(function(L){return '<b style="color:'+L[1]+'">'+L[0]+' '+(L[2][at]==null?'—':L[3](L[2][at]))+'</b>'}).join('　')+(o.R?'　<span style="color:#666">'+o.R[0]+' '+n0(o.R[2][at])+'</span>':'')+(o.F&&o.F[at]!=null&&o.L[0][2][at]!=null?'　<span style="color:#666">下個月 '+px(o.F[at])+'('+gap(o.F[at],o.L[0][2][at])+')</span>':'')+(has?'<br><span style="color:#666">成交量 '+n0(o.V[at])+' 口　未平倉 '+n0(o.O[at])+' 口</span>':'')}
function mv2(e){var i=Math.max(0,Math.min(N,Math.round((e.clientX-S.getBoundingClientRect().left-l)*N/(W-l-r))));if(i!=at){at=i;cur()}}S.addEventListener('click',mv2);S.addEventListener('pointermove',function(e){if(e.pointerType=='mouse')mv2(e)});cur()}
V.addEventListener('click',function(e){var h=e.target.closest('th[data-s]');if(h){var k=h.dataset.s;k=k=='b'?k:+k;if(st.s===k)st.a=-st.a;else{st.s=k;st.a=-1}list();return}if(ch)return;var o=e.target.closest('td[data-o]'),r=e.target.closest('tr.r');if(!o&&!(r&&(r.dataset.k||r.dataset.c)))return;top=V.scrollTop;if(o)ch={o:o.dataset.o};else if(r.dataset.k){var X=M.X[st.e],q=X.r.filter(function(z){return z[0]==r.dataset.k})[0],i=[].indexOf.call(r.children,e.target.closest('td'));ch={o:(i==0&&q[1]||!q[2]?'C':'P')+r.dataset.k}}else if(r.dataset.c)ch={c:r.dataset.c};else return;draw();V.scrollTop=0});
document.addEventListener('click',function(e){var a=e.target.closest('.dvopen');if(a){e.preventDefault();open(a.dataset.t,a.dataset.c)}else if(e.target===m||e.target.closest('.dvx0'))close()});})();</script>"""


SHOW = [("台指期", [("大台", "TX"), ("小台", "MTX"), ("微台", "TMF")]), ("電子期", [("大型", "TE"), ("小型", "ZEF")]), ("金融期", [("大型", "TF"), ("小型", "ZFF")]), ("半導體30期", [("一口", "SOF")]), ("那斯達克100期", [("一口", "UNF")]), ("費城半導體期", [("一口", "SXF")])]      # 外面直接列出的


# 三個月、價外 5% 的回測(2007/01~2026/12,每筆 63 個交易日、不重疊)
S3 = [["買權:6/6 持有中", "44", "+82%", "39%", "3.96", "全賠", "−16%", "+223%"], ["同上,權利金貴 2 成", "44", "+33%", "34%", "3.11", "全賠", "−36%", "+134%"], ["買權:平時每三個月", "77", "+33%", "30%", "3.53", "全賠", "−20%", "+122%"], ["同上,權利金貴 2 成", "77", "−4%", "29%", "2.36", "全賠", "−43%", "+60%"],
      ["買權:6/6 出場中", "39", "−56%", "18%", "1.29", "全賠", "−66%", "−41%"], ["賣權:6/6 出場後,廣度背離才買", "11", "+204%", "64%", "4.1", "全賠", "+322%", "+159%"], ["賣權:平時每三個月", "77", "−26%", "12%", "5.3", "全賠", "−11%", "−49%"]]


def html(m, mg):
    """專區(三列按鈕 + 保證金收合)和彈窗。還沒有資料時只留保證金"""
    zone = lambda b, mg=mg: CSS + f"<div class='gbx g4' id=drvz><div class=gh>🧮 期貨・選擇權區</div>{b}{mg}</div>"
    if not m: return zone("<div style='padding:6px 4px;color:#777;font-size:13px'>期交所目前沒有回應,行情還沒抓到,下次更新會再試。</div>")
    n = lambda v: f"{v:,.0f}"; pc = lambda v: "" if v is None else f"<b style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else '#777'}'>{'▲' if v > 0 else '▼' if v < 0 else ''}{abs(v):.2f}%</b>"; dd = lambda d: f"{d[4:6]}/{d[6:8]}"
    tx = next((r for r in m["I"] if r[0] == "TX"), None); K = m["K"][:3]; X = next((x for x in m["X"] if len(x["e"]) == 6), m["X"][0] if m["X"] else None)
    R = {r[0]: r for r in m["I"]}; L = ""; ds = [r[8] for r in m["I"]]; d0 = max(set(ds), key=ds.count) if ds else m["d"]
    def far(r):                                            # 後面兩個月份:價格和比近月高低幾點
        M = m["F"].get(r[0], [])[1:3]; fx = lambda v: f"{v:,.0f}" if r[1] >= 5000 else f"{v:,.2f}"
        return "<span class=ix2><span>遠月 " + "・".join(f"{int(q[0][4:])} 月 {fx(q[1])}<i>({'+' if q[1] > r[1] else '−' if q[1] < r[1] else ''}{fx(abs(q[1] - r[1]))})</i>" for q in M) + "</span></span>" if M else ""
    for nm, cs in SHOW:                                    # 價格一行、保證金一行;大台小台微台價格一樣,只列一次
        v = [(t, R[c]) for t, c in cs if c in R]
        if not v: continue
        r = v[0][1]; sp = r[1] - m["sp"] if r[0] == "TX" else 0; q = f"{r[1]:,.0f}" if r[1] >= 5000 else f"{r[1]:,.2f}"
        L += (f"<a href='#' class='dvopen ixr' data-t=idx data-c={r[0]}><span class=ix1><b>{nm}</b><span><b class=ixp>{q}</b> {pc(r[2])}{'' if r[8] == d0 else ' <i>' + dd(r[8]) + '</i>'}</span></span>"
              + (f"<span class=ix2>" + (f"<span>夜盤 {r[9][1]:,.0f} {pc(r[9][2])}</span>" if r[9] else "") + (f"<span>比大盤{'高' if sp > 0 else '低'} {abs(sp):,.0f} 點({'正' if sp > 0 else '逆'}價差)</span>" if abs(sp) >= 1 else "") + "</span>" if r[9] or abs(sp) >= 1 else "")
              + far(r) + "<span class=ix3>" + "".join(f"<span>{t} <b>{n(q[15])}</b><i>維持 {n(q[16])}</i></span>" if q[15] else f"<span>{t} <b>—</b></span>" for t, q in v) + "</span></a>")
    ck = re.search(r"class=mh>.*?</span>(<(?:small|b).*?</(?:small|b)>)", mg); ck = re.sub(r"\s*▾", "", re.sub(r"<[^>]+>", "", ck[1])) if ck else ""
    a = (f"<div class=ixc><a href='#' class='dvopen ixh' data-t=idx><b>📈 指數期貨 <i>{dd(d0)}</i></b><span>全部 {len(m['I'])} 項 ▸</span></a><div class=ixn>點一列看走勢。<b>遠月</b> = 後面月份的價格,括號是比近月高或低幾點。藍字 = 一口<b>原始保證金</b>(元){'・' + ck if ck else ''}</div>{L}@MG@</div>")
    # 保證金卡改成只剩一行的收合(數字已經列在上面)
    mg = re.sub(r"<span class=mh>.*?</summary>", "<span class=mh><span>🧾 <b>保證金明細・當沖・口數試算</b></span><small>▾</small></span></summary>", mg, count=1, flags=re.S); a = a.replace("@MG@", mg); mg = ""
    a += f"<a href='#' class=dvopen data-t=stk>🏢 個股期貨<small>{len(m['K'])} 檔" + ("・量大 " + "、".join(H.escape(r[10]) for r in K) if K else "") + "</small></a>"
    a += "<a href='#' class=dvopen data-t=opt>🎯 選擇權" + (f"<small>支撐 {n(X['sup'])}・壓力 {n(X['res'])}・{dd(X['x'])} 到期</small>" if X else "") + "</a>"
    pop = f"<div id=dvm><div class=dvb role=dialog aria-modal=true><button type=button class=dvx0>✕ 關閉</button><h3>🧮 期貨・選擇權 <small>{dd(m['d'])}</small></h3><div id=dvt></div><div id=dvs></div><div id=dvv></div></div></div>"
    return zone(a, '') + pop + JS.replace("@V@", f"{m['d']}{datetime.now(TPE):%H%M}").replace("@S3@", json.dumps(S3, ensure_ascii=False))
