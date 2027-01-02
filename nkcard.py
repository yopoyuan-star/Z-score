"""裸K選股:A 量縮突破(2026-12 回測)。資料:data/stk/(stk.py 每天更新)

進場:訊號日收盤符合 ① 創 120 週新高(已收完週 K,最高價在近 0~2 週)② 收盤創 60 日新高
      ③ 20 日均量 < 60 日均量 × 0.8(不含當天)→ 隔天開盤買;同一檔 20 天內只算第一次
選股範圍:上市櫃滿 250 個交易日、20 日均成交金額 ≥ 2,000 萬、收盤 ≥ 10 元、4 位數普通股(不含 ETF、TDR)
出場(2026-12 使用者規則):持有 60 天;第 60 天若仍強勢(5>10>20>60 日線多頭排列且收盤站上月線)先賣一半,
      另一半收盤跌破月線(20MA)再賣;不強勢就全賣。賣出第一半前,連 3 日收盤跌破季線(60MA)全部停損。
      最多持有 250 天;6/6 轉出時全部賣出
大盤濾網:6/6 轉出期間不進場
回測頁:全歷史(2010~)每天重算,結果存 data/nk_bt.json;算不出來時沿用上次的
"""
import json, os, re
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd
import goodbad, exitwatch

DIR = "data/stk"
BT_PATH = "data/nk_bt.json"
TPE = timezone(timedelta(hours=8))
LOOK = 60                                    # 列出最近幾個交易日的訊號(約 3 個月,可看持有狀態)
COST = 0.0047                                # 手續費(打 6 折)+ 證交稅
BT_START = "2010-01-01"
NPOS = 10


def _roc(s):
    s = re.sub(r"\D", "", str(s))
    if len(s) == 7: return pd.Timestamp(int(s[:3]) + 1911, int(s[3:5]), int(s[5:7]))
    if len(s) == 6: return pd.Timestamp(int(s[:2]) + 1911, int(s[2:4]), int(s[4:6]))
    return None


def _num(v):
    try: return float(str(v).replace(",", ""))
    except Exception: return None


def load(years=4):
    y = datetime.now(TPE).year
    fs = [f"{DIR}/{k}.csv.gz" for k in range(y - years, y + 1) if os.path.exists(f"{DIR}/{k}.csv.gz")]
    d = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "o", "h", "l", "c", "v", "amt", "ref"]) for f in fs], ignore_index=True)
    d["date"] = pd.to_datetime(d["date"])
    W = {k: d.pivot(index="date", columns="code", values=k).astype("float64") for k in ("o", "h", "l", "c", "v", "amt", "ref")}
    del d
    C = W["c"]; dates, cols = C.index, C.columns
    F = pd.DataFrame(1.0, index=dates, columns=cols)
    for f in fs:                                                     # 上市:除權息表 + 減資表
        xp = f"{DIR}/xr/{os.path.basename(f)[:4]}.json"
        if not os.path.exists(xp): continue
        x = json.load(open(xp, encoding="utf-8"))
        for key in ("tw_div", "tw_red"):
            for r in (x.get(key) or {}).get("data") or []:
                code, dt, p, rf = "T" + str(r[1]).strip(), _roc(r[0]), _num(r[3]), _num(r[4])
                if code in cols and dt in dates and p and rf: F.at[dt, code] *= rf / p
    oc = [c for c in cols if c[0] == "O"]                            # 上櫃:次日參考價 ÷ 今日收盤
    rr = (W["ref"][oc] / C[oc])
    for c in oc:
        s = rr[c].dropna(); s = s[(s - 1).abs() > 0.0015]
        if not len(s): continue
        ix = C[c].dropna().index
        for dt, v in s.items():
            k = ix.get_loc(dt)
            if k + 1 < len(ix): F.at[ix[k + 1], c] *= v
    cum = F[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    A = {k: W[k] * cum for k in ("o", "h", "l", "c")}
    A["v"] = W["v"] / cum; A["amt"] = W["amt"]; A["raw"] = C; A["rawo"] = W["o"]
    return A


IND_PATH = f"{DIR}/industry.json"
CAP_PATH = f"{DIR}/capital.json"
CAP = {}
IND = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織", "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷", "09": "造紙", "10": "鋼鐵",
       "11": "橡膠", "12": "汽車", "14": "建材營造", "15": "航運", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨", "19": "綜合", "20": "其他",
       "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦週邊", "26": "光電", "27": "通信網路", "28": "電子零組件",
       "29": "電子通路", "30": "資訊服務", "31": "其他電子", "32": "文化創意", "33": "農業科技", "34": "電子商務", "35": "綠能環保",
       "36": "數位雲端", "37": "運動休閒", "38": "居家生活", "80": "管理股票", "91": "存託憑證"}


def industries(max_age_days=7):
    """{T2330: '半導體', O5483: '半導體', ...};證交所/櫃買 OpenAPI 公司基本資料,一週更新一次,抓不到用舊的"""
    import urllib.request, time as _t
    old = {}
    try:
        old = json.load(open(IND_PATH, encoding="utf-8"))
        if _t.time() - os.path.getmtime(IND_PATH) < max_age_days * 86400 and old and os.path.exists(CAP_PATH): return old
    except Exception:
        pass
    out = dict(old)
    for pre, url in (("T", "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"), ("O", "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O")):
        try:
            js = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", "ignore"))
            n = 0
            for r in js:
                code = next((str(v).strip() for k, v in r.items() if k in ("公司代號", "SecuritiesCompanyCode")), "")
                ind = next((str(v).strip() for k, v in r.items() if "產業" in k or "Industry" in k), "")
                if code and ind:
                    out[pre + code] = IND.get(ind.zfill(2), ind); n += 1
                capv = next((v for k, v in r.items() if "資本額" in k or "Capital" in k), None)
                try:
                    if code and capv not in (None, ""): CAP[pre + code] = round(float(str(capv).replace(",", "")) / 1e8, 2)   # 億元
                except Exception: pass
            print("產業別", pre, n, "家")
        except Exception as e:
            print("產業別抓取失敗", pre, e)
    if out:
        try: json.dump(out, open(IND_PATH, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True)
        except Exception: pass
    if CAP:
        try: json.dump(CAP, open(CAP_PATH, "w", encoding="utf-8"), sort_keys=True)
        except Exception: pass
    return out


def capital():
    """{T2330: 2593.3, ...} 實收資本額(億元),跟產業別一起抓"""
    try: return json.load(open(CAP_PATH, encoding="utf-8"))
    except Exception: return {}


PARTS = {}


def signals(A):
    O, H, L, C, V, AMT = A["o"], A["h"], A["l"], A["c"], A["v"], A["amt"]
    idx = C.index
    lim = pd.Series(np.where(idx >= pd.Timestamp("2015-06-01"), 0.105, 0.075), index=idx)
    r = C / C.ffill().shift(1) - 1
    bad = (r.abs().gt(lim + 0.003, axis=0)) & (C.notna().cumsum() > 5)
    badn = bad.rolling(250, min_periods=1).sum()
    age = C.notna().cumsum()
    amt20 = AMT.rolling(20, min_periods=15).mean()
    U = (age >= 250) & (amt20 >= 2e7) & (C >= 10) & (badn == 0)
    wh = H.resample("W-FRI").max(); wh = wh[C.resample("W-FRI").count().sum(axis=1) > 0]
    hh = wh.rolling(120, min_periods=120).max()
    near = (wh >= hh) | (wh.shift(1) >= hh) | (wh.shift(2) >= hh)                    # 120 週最高點在近 0~2 週
    c1 = near.reindex(idx, method="ffill").fillna(False).astype(bool)
    c2 = C >= C.rolling(60).max()
    c3 = V.shift(1).rolling(20, min_periods=20).mean() < V.shift(1).rolling(60, min_periods=60).mean() * 0.8
    m = U & c1 & c2 & c3
    f = m & ~m.shift(1).rolling(20, min_periods=1).max().fillna(0).astype(bool)
    PARTS.update(U=U, c1=c1, c2=c2, c3=c3, f=f)                       # 給族群熱度等其他卡片看個股符合哪幾項
    return f, amt20, bad


class Rule:
    """出場規則:run() 回傳 (進場價, [(列, 比例, 價, 原因)]),比例加總 < 1 代表仍持有"""
    def __init__(self, A, bad=None):
        C = A["c"]
        self.O, self.C = A["o"].to_numpy(), C.to_numpy()
        self.M = {n: C.rolling(n, min_periods=n).mean().to_numpy() for n in (5, 10, 20, 60)}
        self.bad = bad.to_numpy() if bad is not None else None
        self.n = len(C)

    def run(self, e, j, fl=None, maxh=250):
        O, C, M = self.O, self.C, self.M
        if e >= self.n or np.isnan(O[e, j]): return None, []
        px = O[e, j]; out = []; rem = 1.0; half = False; below = 0; lk = e
        for k in range(e, min(self.n, e + maxh + 1)):
            c = C[k, j]
            if self.bad is not None and self.bad[k, j] and k > e: return "bad", out
            if np.isnan(c): continue
            lk = k
            if fl is not None and not fl[k]:
                out.append((k, rem, c, "6/6 轉出")); return px, out
            if not half:
                if k - e >= 5:
                    below = below + 1 if c < M[60][k, j] else 0
                    if below >= 3: out.append((k, rem, c, "連 3 日破季線")); return px, out
                if k - e == 59:
                    m5, m10, m20, m60 = (M[q][k, j] for q in (5, 10, 20, 60))
                    if m5 > m10 > m20 > m60 and c > m20:
                        out.append((k, 0.5, c, "60 天強勢賣半")); rem = 0.5; half = True; continue
                    out.append((k, 1.0, c, "滿 60 天")); return px, out
            elif c < M[20][k, j]:
                out.append((k, rem, c, "賣半後破月線")); return px, out
        if lk >= e + maxh: out.append((lk, rem, C[lk, j], "滿 250 天"))
        return px, out


def track(A, f, amt20, names, rule):
    """最近 LOOK 個交易日的訊號與目前照規則的狀態(用還原價判斷,顯示用未還原價)"""
    C = A["c"]; raw = A["raw"]; rawo = A["rawo"]; idx = C.index
    M = {n: C.rolling(n, min_periods=n).mean() for n in (5, 10, 20, 60, 120, 240)}
    out = []
    for i in range(max(0, len(idx) - LOOK), len(idx)):
        for code in f.columns[f.iloc[i].to_numpy()]:
            j = C.columns.get_loc(code)
            mv = [M[n].iat[i, j] for n in (5, 10, 20, 60, 120, 240)]
            bull = ("全" if all(a > b for a, b in zip(mv, mv[1:])) else "短" if all(a > b for a, b in zip(mv[:4], mv[1:4])) else "") if not any(np.isnan(mv[:4])) else ""
            row = dict(sig=idx[i], code=code, name=names.get(code, ""), close=float(raw.iat[i, j]), amt=float(amt20.iat[i, j]) / 1e8, bull=bull)
            e = i + 1
            a2r = lambda k: (raw.iat[k, j] / C.iat[k, j]) if not np.isnan(C.iat[k, j]) else 1.0
            lastk = int(np.where(~np.isnan(C.iloc[:, j].to_numpy()))[0][-1])
            if e >= len(idx):
                row.update(state="明天開盤進場", ret=None, entry=None, now=row["close"], ref=None, refnm="", days=0)
                out.append(row); continue
            px, ex = rule.run(e, j)
            if px is None or px == "bad":
                continue
            sold = sum(x[1] for x in ex)
            if sold >= 0.999:
                st = ex[-1][3] + " 出場"
            elif sold > 0:
                st = "已賣半・續抱"
            else:
                st = f"持有中(第 {lastk - e + 1} 天)"
            nowc = C.iat[lastk, j]
            ret = (sum(x[1] * (x[2] / px - 1) for x in ex) + (1 - sold) * (nowc / px - 1)) * 100
            ref, refnm = None, ""
            if sold < 0.999:
                if sold > 0: ref, refnm = rule.M[20][lastk, j] * a2r(lastk), "月線"
                else: ref, refnm = rule.M[60][lastk, j] * a2r(lastk), "季線"
            row.update(state=st, entry=float(rawo.iat[e, j]), now=float(raw.iat[lastk, j]), ret=ret, ref=ref, refnm=refnm,
                       days=lastk - e + 1, sold=sold, xd=idx[ex[-1][0]] if ex else None)
            out.append(row)
    return out


def backtest(eq_out="", live_exit=None):
    """全歷史投組回測(最多 NPOS 檔、每檔 1/NPOS、成交金額大的先買、6/6 轉出期間不進場且全賣)"""
    A = load(years=99)
    f, amt20, bad = signals(A)
    idx = A["c"].index; cols = A["c"].columns
    out66 = np.zeros(len(idx), bool)
    for seg in [s for s in eq_out.split(";") if len(s) >= 13]:
        a, b = pd.Timestamp("20" + seg[:6]), pd.Timestamp("20" + seg[7:13])
        out66 |= (idx >= a) & (idx < b)
    if live_exit is not None:
        out66 |= idx >= pd.Timestamp(live_exit)
    fl = ~out66
    rule = Rule(A, bad)
    C = rule.C; A20 = amt20.to_numpy(); F = f.to_numpy() & (fl & (idx >= BT_START))[:, None]
    del A, f, amt20, bad
    cash = 1.0; pos = {}; eq = np.full(len(idx), np.nan); trades = []
    s0 = int(np.searchsorted(idx, pd.Timestamp(BT_START)))
    for k in range(s0, len(idx)):
        for j in list(pos):
            px, ex, al, en, rem = pos[j]
            for (kk, fr, q, why) in ex:
                if kk == k: cash += al * fr * q / px * (1 - COST); rem -= fr
            pos[j] = (px, ex, al, en, rem)
            if rem <= 1e-9:
                pos.pop(j); trades.append((str(idx[en].date()), cols[j], round(sum(x[1] * (x[2] / px - 1) for x in ex) - COST, 4)))
        val = cash + sum(p[2] * p[4] * (C[k, j] if not np.isnan(C[k, j]) else p[0]) / p[0] for j, p in pos.items())
        eq[k] = val
        if k + 1 < len(idx) and len(pos) < NPOS:
            cand = [j for j in np.where(F[k])[0] if j not in pos]
            cand.sort(key=lambda j: -(A20[k, j] if not np.isnan(A20[k, j]) else 0))
            for j in cand[:NPOS - len(pos)]:
                px, ex = rule.run(k + 1, j, fl)
                if px is None or px == "bad": continue
                al = min(val / NPOS, cash)
                if al <= val * 0.02: break
                cash -= al; pos[j] = (px, ex, al, k + 1, 1.0)
    e = pd.Series(eq, index=idx).dropna()
    return dict(d=[str(x.date()) for x in e.index], v=[round(float(x), 5) for x in e.values], trades=trades,
                open=len(pos), asof=str(idx[-1].date()))


def _stats(bt, tx):
    e = pd.Series(bt["v"], index=pd.to_datetime(bt["d"]))
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    dd = e / e.cummax() - 1
    ye = e.resample("YE").last(); yr = ye.pct_change(); yr.iloc[0] = ye.iloc[0] / e.iloc[0] - 1
    tr = np.array([t[2] for t in bt["trades"]]) if bt["trades"] else np.array([0.0])
    t = tx.reindex(e.index, method="ffill") if tx is not None else None
    ty = None
    if t is not None:
        tye = t.resample("YE").last(); ty = tye.pct_change(); ty.iloc[0] = tye.iloc[0] / t.iloc[0] - 1
    return dict(e=e, dd=dd, cagr=e.iloc[-1] ** (1 / yrs) - 1, mdd=dd.min(), cur=dd.iloc[-1], yr=yr, ty=ty, t=t,
                n=len(bt["trades"]), win=(tr > 0).mean(), avg=tr.mean(), yrs=yrs,
                tcagr=(t.iloc[-1] / t.iloc[0]) ** (1 / yrs) - 1 if t is not None else None, tmdd=(t / t.cummax() - 1).min() if t is not None else None)


def _svg(S):
    """資產曲線(對數)+ 回檔,SVG"""
    e, dd, t = S["e"], S["dd"], S["t"]
    W, H1, H2, P = 860, 250, 110, 44
    x = lambda i: P + i * (W - P - 10) / (len(e) - 1)
    ev = np.log(e.values); tv = np.log((t / t.iloc[0]).values) if t is not None else None
    lo = min(ev.min(), tv.min() if tv is not None else 9); hi = max(ev.max(), tv.max() if tv is not None else -9)
    y1 = lambda v: 10 + (hi - v) / (hi - lo) * (H1 - 20)
    pth = lambda vals, yf: "M" + " L".join(f"{x(i):.1f},{yf(v):.1f}" for i, v in enumerate(vals) if i % 2 == 0 or i == len(vals) - 1)
    g = ""
    for mult in (1, 2, 4, 8, 16, 32, 64):
        if lo <= np.log(mult) <= hi:
            yy = y1(np.log(mult)); g += f"<line x1={P} x2={W - 10} y1={yy:.1f} y2={yy:.1f} stroke='#ddd'/><text x={P - 4} y={yy + 4:.1f} font-size=11 text-anchor=end fill='#888'>{mult}x</text>"
    yrs_ = ""
    for i, d in enumerate(e.index):
        if i and d.year != e.index[i - 1].year and d.year % 2 == 0:
            yrs_ += f"<line x1={x(i):.1f} x2={x(i):.1f} y1=10 y2={H1 + H2 + 10} stroke='#f0f0f0'/><text x={x(i):.1f} y={H1 + H2 + 24} font-size=11 text-anchor=middle fill='#888'>{d.year}</text>"
    mdd = dd.min()
    y2 = lambda v: H1 + 10 + (-v) / (-mdd if mdd < 0 else 1) * (H2 - 10)
    area = "M" + f"{x(0):.1f},{y2(0):.1f} L" + " L".join(f"{x(i):.1f},{y2(v):.1f}" for i, v in enumerate(dd.values) if i % 2 == 0) + f" L{x(len(dd) - 1):.1f},{y2(0):.1f} Z"
    k = int(np.argmin(dd.values))
    # 滑鼠提示資料(每 3 天取一點):日期、策略倍數、加權倍數、回檔
    st_ = 3
    ii = list(range(0, len(e), st_)) + ([len(e) - 1] if (len(e) - 1) % st_ else [])
    hv = json.dumps(dict(W=W, P=P, n=len(e), i=ii, d=[f"{e.index[i]:%Y/%m/%d}" for i in ii], e=[round(float(e.iloc[i]), 3) for i in ii],
                         t=[round(float(t.iloc[i] / t.iloc[0]), 3) for i in ii] if t is not None else [], dd=[round(float(dd.iloc[i]) * 100, 1) for i in ii],
                         y=[round(min(y1(ev[i]), y1(tv[i]) if tv is not None else 999)) for i in ii], H1=H1, H=H1 + H2 + 30),
                    separators=(",", ":"))
    return (f"<div class=nkch data-hv='{hv}'><div class=nktp></div>"
            f"<svg viewBox='0 0 {W} {H1 + H2 + 30}' style='width:100%;height:auto;display:block'>{yrs_}{g}"
            f"<line class=nkcx x1=0 x2=0 y1=10 y2={H1 + H2 + 10} stroke='#555' stroke-dasharray='3 2' style='display:none'/>"
            + (f"<path d='{pth(tv, y1)}' fill=none stroke='#999' stroke-width=1.3 />" if tv is not None else "")
            + f"<path d='{pth(ev, y1)}' fill=none stroke='#c0392b' stroke-width=2 />"
            f"<line x1={P} x2={W - 10} y1={y2(0):.1f} y2={y2(0):.1f} stroke='#bbb'/>"
            f"<path d='{area}' fill='#2e9e5b33' stroke='#2e9e5b' stroke-width=1 />"
            f"<text x={P - 4} y={y2(mdd) + 4:.1f} font-size=11 text-anchor=end fill='#2e9e5b'>{mdd:.0%}</text>"
            f"<text x={x(k) + 6 if x(k) < W - 200 else x(k) - 6:.1f} y={y2(mdd) - 2:.1f} font-size=11 text-anchor={'start' if x(k) < W - 200 else 'end'} fill='#2e9e5b'>最大回檔 {mdd:.1%}({e.index[k]:%Y/%m})</text>"
            f"<text x={P + 6} y=22 font-size=12 fill='#c0392b' font-weight=700>策略 {e.iloc[-1]:.1f} 倍</text>"
            + (f"<text x={P + 6} y=38 font-size=12 fill='#888'>加權指數(不含息){(t.iloc[-1] / t.iloc[0]):.1f} 倍</text>" if t is not None else "")
            + f"<text x={P + 6} y={H1 + 5} font-size=12 fill='#2e9e5b'>回檔(距資產高點)・目前 {dd.iloc[-1]:.1%}</text></svg></div>")


def bt_html(eq_out="", live_exit=None, tx=None):
    bt = None
    try:
        old = json.load(open(BT_PATH, encoding="utf-8")) if os.path.exists(BT_PATH) else None
    except Exception:
        old = None
    try:
        bt = backtest(eq_out, live_exit)
        json.dump(bt, open(BT_PATH, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception as e:
        print("裸K回測重算失敗,沿用上次", e); bt = old
    if not bt:
        return ""
    S = _stats(bt, tx)
    yrow = "".join(f"<th>{d.year % 100:02d}</th>" for d in S["yr"].index)
    pc = lambda v: f"<span style='color:{'#d9534f' if v > 0.0005 else '#2e9e5b' if v < -0.0005 else 'inherit'}'>{v * 100:+.0f}</span>"
    ys = "".join(f"<td>{pc(v)}</td>" for v in S["yr"].values)
    ts = "".join(f"<td>{pc(v)}</td>" for v in S["ty"].values) if S["ty"] is not None else ""
    return ("<div class=nkbt id=nkbt><div class=nkst>"
            f"<div><b>{S['cagr']:.1%}</b><small>年化報酬</small></div><div><b>{S['mdd']:.1%}</b><small>最大回檔</small></div>"
            f"<div><b>{S['cur']:.1%}</b><small>目前回檔</small></div><div><b>{S['win']:.0%}</b><small>勝率({S['n']} 筆)</small></div>"
            f"<div><b>{S['avg']:+.1%}</b><small>平均每筆</small></div>"
            + (f"<div><b style='color:#888'>{S['tcagr']:.1%} / {S['tmdd']:.0%}</b><small>加權指數 年化/最大回檔</small></div>" if S["tcagr"] is not None else "")
            + f"</div>{_svg(S)}<div class=nkt><table class=nky><tr><th class=l>年</th>{yrow}</tr><tr><td class=l>策略 %</td>{ys}</tr>"
            + (f"<tr><td class=l>加權 %</td>{ts}</tr>" if ts else "")
            + f"</table></div><div class=sm>回測 {bt['d'][0]} ~ {bt['asof']}(每天重算):同時最多 {NPOS} 檔、每檔 1/{NPOS} 資金、訊號多時先買成交金額大的;6/6 轉出期間不進場並全部賣出(空手放現金、不計利息);"
            "扣手續費與證交稅 0.47%,不含滑價;股價用還原價(含股息),加權指數不含息。6/6 濾網是用同一段歷史調出來的,實際可能沒這麼好。</div></div>")


CSS = ("<style>.sgbt{margin:8px 0;padding:6px 10px;border:1.5px solid #9ec5ef;border-radius:8px;background:var(--card,#fff);font-size:12.5px}.sgbt table{border-collapse:collapse;margin:4px 0;width:auto!important;min-width:0!important}.sgbt th,.sgbt td{padding:2px 10px;border-bottom:1px solid var(--line,#e5e5e5);text-align:right}.sgbt .l{text-align:left}.nkm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}"
       ".nkm.on{display:flex}.nkb{background:var(--bg,#fff);color:var(--txt,#222);width:min(1080px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.45}"
       ".nkb h3{margin:0 0 4px;font-size:17px}.nkx{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
       ".nkql{margin-left:14px;font-size:13px;color:#1a5fb4;font-weight:700;vertical-align:2px}"
       ".nkqw{display:flex;gap:14px;align-items:flex-start}.nkqw>.a{flex:0 0 360px}.nkqw>.b{flex:1;min-width:0}"
       ".nkg .tb{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:12px}.nkg .tb button{border:1px solid #9bb3d6;background:#fff;border-radius:5px;padding:1px 10px;cursor:pointer;font-size:12px}"
       ".nkg .tb button.on{background:#1a5fb4;color:#fff;border-color:#1a5fb4}.nkg .inf{min-height:36px;font-size:12px;line-height:1.5;color:#333;margin:3px 0}"
       ".nkg canvas{width:100%;height:340px;display:block;background:#fff;border:1px solid #dde5f0;border-radius:6px;cursor:crosshair}"
       "@media(max-width:900px){.nkqw{flex-direction:column}.nkqw>.a{flex:none}}"
       ".nkbu{margin:12px 0 4px;border:1px solid #f0c9a8;border-radius:8px;padding:6px 10px;background:#fffaf5}.nkbu summary{cursor:pointer;font-weight:700;color:#d35400}"
       ".nkwm{position:fixed;inset:0;z-index:5;pointer-events:none;display:flex;align-items:center;justify-content:center;overflow:hidden}"
       ".nkwm>div{transform:rotate(-18deg);text-align:center;color:rgba(192,57,43,.11);user-select:none;line-height:1.1}"
       ".nkwm b{display:block;font-size:min(16vw,190px);font-weight:900;letter-spacing:.08em;-webkit-text-stroke:1.5px rgba(192,57,43,.18)}"
       ".nkwm span{display:block;font-size:min(3.6vw,40px);font-weight:700;letter-spacing:.2em;color:rgba(192,57,43,.2)}"
       ".nkm .nkb{position:relative;z-index:4}"
       ".nktn{display:inline-block;margin-left:3px;padding:0 5px;border-radius:999px;background:#fff0e0;border:1px solid #f0a040;color:#c25e00;font-size:11px;font-weight:700;white-space:nowrap}"
       ".nkq{margin-left:6px;border:1.5px solid #1a5fb4;border-radius:6px;padding:3px 8px;font-size:13px;width:110px;vertical-align:2px;background:var(--bg,#fff);color:inherit}"
       ".nkqr{display:none;margin:6px 0 8px;padding:10px 12px;border:1px solid #c9d6ea;border-radius:8px;background:#f5f8fd;font-size:13px;line-height:1.75}.nkqr.on{display:block}"
       ".nkqr .ok{color:#c0392b;font-weight:700}.nkqr .no{color:#2e9e5b;font-weight:700}.nkqr .ch{display:inline-block;margin:2px 4px 2px 0;padding:1px 8px;border:1px solid #9bb3d6;border-radius:999px;cursor:pointer;background:#fff}"
       ".nkqr .ch.on{background:#1a5fb4;color:#fff;border-color:#1a5fb4}.nkqr .big{font-size:15px;font-weight:700}"
       ".nkbtn{margin-left:10px;border:1.5px solid #c0392b;color:#c0392b;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-size:13px;font-weight:700;cursor:pointer;vertical-align:2px}.nkbtn.on{background:#c0392b;color:#fff}"
       ".nkbt{display:none;border:1px solid #f0c8c8;border-radius:8px;padding:8px 10px;margin:6px 0 10px;background:#fffafa}.nkbt.on{display:block}"
       ".nkch{position:relative}.nktp{position:absolute;top:2px;display:none;pointer-events:none;background:rgba(255,255,255,.92);border:1px solid #ddd;border-radius:5px;padding:2px 6px;font-size:11.5px;line-height:1.35;white-space:nowrap;box-shadow:0 1px 4px rgba(0,0,0,.12);z-index:2}"
       ".nkst{display:flex;flex-wrap:wrap;gap:6px 18px;margin-bottom:4px}.nkst div{display:flex;flex-direction:column}.nkst b{font-size:18px;color:#c0392b}.nkst small{font-size:11.5px;color:var(--mut,#777)}"
       ".nkban{padding:6px 10px;border-radius:6px;margin:6px 0;font-weight:700}.nkt{overflow-x:auto}.nkb table{border-collapse:collapse;width:100%;min-width:760px}.nkb table.nky{min-width:0;font-size:12px}"
       ".nkb th,.nkb td{border-bottom:1px solid var(--line,#e5e5e5);padding:4px 6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.nkb table.nky td,.nkb table.nky th{padding:2px 4px}"
       ".nkb th{font-size:12px;color:var(--mut,#777);background:var(--bg,#fff)}.nkb td.l,.nkb th.l{text-align:left}.nkb tr.td td{background:#fff8d6}"
       ".nkb .sm{font-size:12px;color:var(--mut,#777)}.nkb .rule{background:#f6f8fb;border-radius:6px;padding:6px 10px;margin-top:8px;font-size:12.5px}</style>")


KDIR = "docs/nkk"
KN = 740                                                             # 近 2 年 + 240 日線暖機


def charts(A, f, out_dir=KDIR, n=KN):
    """每檔近 ~3 年還原日 K(換算成今天價位)→ docs/nkk/代號.json,查詢框點開才載入"""
    C = A["c"]; last = C.index[-1]; sl = slice(-n, None)
    os.makedirs(out_dir, exist_ok=True)
    O, H, L, Cc, V = (A[k].iloc[sl] for k in ("o", "h", "l", "c", "v")); F = f.iloc[sl]
    keep = set()
    for code in C.columns:
        c = C.at[last, code]
        if c != c or not c: continue
        k = A["raw"].at[last, code] / c
        cs = Cc[code].values; ok = ~np.isnan(cs)
        if not ok.any(): continue
        st = int(np.argmax(ok))
        r2 = lambda a: [None if x != x else round(float(x) * k, 2) for x in a[st:]]
        d = dict(i=st, o=r2(O[code].values), h=r2(H[code].values), l=r2(L[code].values), c=r2(cs),
                 v=[None if x != x else int(round(x / 1000)) for x in V[code].values[st:]],
                 g=[int(t) - st for t in np.flatnonzero(F[code].values) if t >= st])
        nm = code[1:]; keep.add(nm + ".json")
        with open(f"{out_dir}/{nm}.json", "w") as fh: json.dump(d, fh, separators=(",", ":"))
    for x in os.listdir(out_dir):
        if x.endswith(".json") and x not in keep: os.remove(f"{out_dir}/{x}")
    return [f"{t:%Y-%m-%d}" for t in C.index[sl]]


def fin_info(path="data/fin.csv.gz"):
    """最近一季單季毛利率、毛利是否創 4 季新高、毛利率是否連 3 季成長(魔25 的毛利條件)"""
    if not os.path.exists(path): return {}
    f = pd.read_csv(path, dtype={"code": str}, usecols=["yq", "code", "rev", "gp"])
    f["y"] = f.yq.str[:4].astype(int); f["q"] = f.yq.str[-1].astype(int)
    f = f.sort_values(["code", "y", "q"])
    for k in ("rev", "gp"):
        f[k + "1"] = np.where(f.q == 1, f[k], f[k] - f.groupby(["code", "y"])[k].shift(1))
    f = f[(f.q == 1) | f.groupby(["code", "y"]).q.shift(1).eq(f.q - 1)].dropna(subset=["gp1", "rev1"])
    f = f[f.rev1 > 0]
    f["gm"] = f.gp1 / f.rev1
    g = f.groupby("code")
    f["n4"] = f.gp1 >= g.gp1.transform(lambda s: s.rolling(4, min_periods=4).max())
    f["u3"] = (f.gm > g.gm.shift(1)) & (g.gm.shift(1) > g.gm.shift(2)) & (g.gm.shift(2) > g.gm.shift(3))
    last = f.groupby("code").tail(1)
    return {r.code: (f"{r.y % 100}Q{r.q}", round(float(r.gm) * 100, 1), bool(r.n4), bool(r.u3)) for r in last.itertuples()}


def fin_html(v):
    if not v: return "—"
    yq, gm, n4, u3 = v
    n = (gm > 15) + n4 + u3
    tip = f"{yq} 單季毛利率 {gm:.1f}%;毛利創 4 季新高:{'是' if n4 else '否'};毛利率連 3 季成長:{'是' if u3 else '否'}(魔25 毛利條件 {n}/3)"
    return (f"<span title='{tip}' style='color:{'#c0392b' if n == 3 else 'inherit'}'>{gm:.1f}%"
            f"{'<b style=color:#c0392b> ★</b>' if n4 else ''}{'<b style=color:#d35400> ↑</b>' if u3 else ''}</span><br><small class=sm>{yq}</small>")


BURST_LOOK = 20


def burst(A, names, ind, FI, RI=None, TI=None):
    RI = RI or {}; TI = TI or {}
    """爆量突破觀察(不交易):收盤創上市以來新高(最多看 600 日)且 5 日均量 > 前 60 日均量 × 2;近 20 個交易日、20 天內只算第一次"""
    C, V, AMT, raw = A["c"], A["v"], A["amt"], A["raw"]; idx = C.index
    r = C / C.ffill().shift(1) - 1
    lim = pd.Series(np.where(idx >= pd.Timestamp("2015-06-01"), 0.105, 0.075), index=idx)
    badn = ((r.abs().gt(lim + 0.003, axis=0)) & (C.notna().cumsum() > 5)).iloc[-300:].rolling(250, min_periods=1).sum()
    age = C.notna().cumsum()
    hi = C.rolling(600, min_periods=1).max()
    v5 = V.rolling(5).mean(); v60p = V.shift(5).rolling(60, min_periods=40).mean()
    amt20 = AMT.rolling(20, min_periods=15).mean()
    sl = slice(-(BURST_LOOK + 21), None)
    m = ((C >= hi) & (v5 > v60p * 2) & (amt20 >= 2e7) & (C >= 10) & (age >= 60)).iloc[sl] & (badn.iloc[-(BURST_LOOK + 21):] == 0)
    f = (m & ~m.shift(1).rolling(20, min_periods=1).max().fillna(0).astype(bool)).iloc[-BURST_LOOK:]
    last = idx[-1]; out = []
    for d in f.index[::-1]:
        for code in f.columns[f.loc[d].to_numpy()]:
            j = C.columns.get_loc(code); k = idx.get_loc(d)
            n3 = int(PARTS["U"].at[last, code]) and sum(int(PARTS[c].at[last, code]) for c in ("c1", "c2", "c3"))
            out.append(dict(d=d, code=code, name=names.get(code, ""), ind=ind.get(code, ""), close=float(raw.iat[k, j]),
                            now=float(raw.at[last, code]), chg=(C.at[last, code] / C.iat[k, j] - 1) * 100,
                            vr=float(v5.iat[k, j] / v60p.iat[k, j]), age=int(age.iat[k, j]), fi=FI.get(code), ri=RI.get(code), ti=TI.get(code), a=n3))
    return out


def burst_html(rows):
    import fvlamp, exdiv
    if not rows:
        body = "<tr><td colspan=13 class=l>近 20 個交易日沒有爆量突破</td></tr>"
    else:
        tick = lambda c: f"<a href='https://tw.stock.yahoo.com/quote/{c[1:]}.{'TW' if c[0] == 'T' else 'TWO'}/technical-analysis' target=_blank rel=noopener>{c[1:]}</a>"
        body = "".join(
            f"<tr><td>{r['d']:%m/%d}</td><td class=l>{tick(r['code'])} {r['name']}{' <small class=sm>新股</small>' if r['age'] < 250 else ''}{turn_html(r.get('ti'))}{goodbad.tag(r['code'])}</td>"
            f"<td class=l style='color:#6a2fb0'>{r['ind']}</td>{fvlamp.td(fvlamp.get().get(r['code']))}<td>{fin_html(r['fi'])}</td><td>{rev_html(r.get('ri'))}</td><td>{r['close']:,.2f}</td>{fvlamp.pxd(r['now'], r['code'])}{exdiv.tds(r['code'])}"
            f"<td style='color:{'#c0392b' if r['chg'] > 0 else '#2e9e5b'}'>{r['chg']:+.1f}%</td><td>{r['vr']:.1f} 倍</td>"
            f"<td>{r['a'] or 0}/3</td></tr>" for r in rows)
    return ("<details class=nkbu><summary>🔥 爆量突破觀察名單(只觀察、不交易)・近 20 個交易日 " + str(len(rows)) + " 檔</summary>"
            "<div class=sm style='margin:4px 0'>條件:收盤創上市以來新高(最多看 600 日)+ 5 日均量 &gt; 前 60 日均量 × 2;成交金額、股價、異常資料的範圍同 A,但上市滿 60 天即可。"
            "A 抓不到這類股票(A 要量縮)。回測組合年化約 18%、最大回檔約 −24%,比 A 差、波動大,所以只列出觀察。</div>"
            "<div class='nkt fz2' style='--fz:74px'><table><tr><th>訊號日</th><th class=l>股票</th><th class=l>產業</th><th title='" + fvlamp.TIP_STOCK + "'>估值燈</th><th>毛利率</th><th>營收年增</th><th>訊號收盤</th><th>現價<br><small>今日漲跌</small></th>" + exdiv.ths() + "<th>訊號後</th>"
            "<th title='訊號日 5 日均量 ÷ 前 60 日均量'>爆量</th><th title='今天符合 A 三條件幾項(不在選股範圍算 0)'>A 條件</th></tr>" + body + "</table></div></details>")


def rev_info(path="data/rev.csv.gz"):
    """最近一個月營收年增率、是否創 12 個月新高、是否連 3 個月年增"""
    if not os.path.exists(path): return {}
    r = pd.read_csv(path, dtype={"code": str}).dropna(subset=["rev"]).sort_values(["code", "ym"])
    g = r.groupby("code")
    r["hi12"] = r.rev >= g.rev.transform(lambda s: s.rolling(12, min_periods=12).max())
    r["y3"] = (r.yoy > 0) & (g.yoy.shift(1) > 0) & (g.yoy.shift(2) > 0)
    last = r.groupby("code").tail(1)
    return {x.code: (x.ym[2:].replace("-", "/"), None if x.yoy != x.yoy else round(float(x.yoy), 1), bool(x.hi12), bool(x.y3)) for x in last.itertuples()}


def rev_html(v):
    if not v or v[1] is None: return "—"
    ym, y, h, y3 = v
    tip = f"{ym} 月營收年增 {y:+.1f}%;創 12 個月新高:{'是' if h else '否'};連 3 個月年增:{'是' if y3 else '否'}"
    return (f"<span title='{tip}' style='color:{'#c0392b' if y > 0 else '#2e9e5b' if y < 0 else 'inherit'}'>{y:+.0f}%"
            f"{'<b style=color:#c0392b> ★</b>' if h else ''}</span><br><small class=sm>{ym}</small>")


def turn_info(path="data/fin.csv.gz"):
    """最近一季稅後淨利(歸屬母公司)由虧轉盈:{code: (季, 連虧季數, 本業也轉盈)}"""
    if not os.path.exists(path): return {}
    f = pd.read_csv(path, dtype={"code": str}, usecols=["yq", "code", "op", "nip"])
    f["y"] = f.yq.str[:4].astype(int); f["q"] = f.yq.str[-1].astype(int)
    f = f.sort_values(["code", "y", "q"])
    for k in ("op", "nip"):
        f[k + "1"] = np.where(f.q == 1, f[k], f[k] - f.groupby(["code", "y"])[k].shift(1))
    f = f[(f.q == 1) | f.groupby(["code", "y"]).q.shift(1).eq(f.q - 1)]
    out = {}
    for code, g in f.groupby("code"):
        v = g.nip1.values; o = g.op1.values
        if len(v) < 2 or not v[-1] > 0 or not v[-2] <= 0: continue
        n = 0
        for x in v[-2::-1]:
            if x <= 0: n += 1
            else: break
        out[code] = (f"{g.y.iloc[-1] % 100}Q{g.q.iloc[-1]}", n, bool(o[-1] > 0 and len(o) > 1 and o[-2] <= 0))
    return out


def turn_html(v):
    if not v: return ""
    yq, n, op = v
    ex = "、本業也轉盈" if op else ""
    return (f" <span class=nktn title='{yq} 稅後淨利由虧轉盈(之前連虧 {n} 季{ex})。"
            f"回測 2014 起:A 訊號時最近一季剛轉盈 50 筆,60 天平均 +25%、勝率 62%(一般 A +7%);樣本少,只當優先參考'>🔄 虧轉盈</span>")


def lookup(A, f, amt20, bad, names, ind, FI=None, RI=None, TI=None):
    FI = FI or {}; RI = RI or {}; TI = TI or {}
    """每檔股票最新一天的三條件狀態,給彈窗搜尋框用"""
    H, C, V, raw = A["h"], A["c"], A["v"], A["raw"]
    idx = C.index; last = idx[-1]
    import fvlamp
    _dy = lambda c_: None if fvlamp.day(c_) is None else round(fvlamp.day(c_) * 100, 2)      # 今日漲跌幅 %
    wh = H.resample("W-FRI").max(); wh = wh[C.resample("W-FRI").count().sum(axis=1) > 0]
    wh = wh[wh.index <= last + pd.Timedelta(days=6)]
    done = wh[wh.index <= last]                                        # 已完成的週
    age = C.notna().cumsum().iloc[-1]; badn = bad.iloc[-250:].sum()
    v20 = V.shift(1).iloc[-20:].mean(); v60 = V.shift(1).iloc[-60:].mean()
    h60 = C.iloc[-60:].max(); fr = f.iloc[-60:]
    out = []
    for code in C.columns:
        c = C.at[last, code]
        if c != c: continue
        k = raw.at[last, code] / c if c else 1
        w = done[code].dropna().iloc[-120:]
        if len(w) >= 120:
            pos = int(np.argmax(w.values)); wk = len(w) - 1 - pos; hh = float(w.max())
        else: wk, hh = None, None
        rs = []; ag = int(age[code])
        if ag < 250: rs.append(f"上市櫃未滿 1 年({ag} 天)")
        a = amt20.at[last, code]
        if not a >= 2e7: rs.append(f"20 日均成交 {0 if a != a else a / 1e4:,.0f} 萬 < 2,000 萬")
        if c < 10: rs.append("股價 < 10 元")
        if badn[code] > 0: rs.append("近一年有異常跳動資料")
        sg = fr[code][fr[code]]
        out.append([code[1:], names.get(code, ""), ind.get(code, ""), "上市" if code[0] == "T" else "上櫃", round(float(raw.at[last, code]), 2),
                    rs, bool(PARTS["c1"].at[last, code]), wk, None if hh is None else round(hh * k, 2),
                    bool(PARTS["c2"].at[last, code]), round(float(h60[code] * k), 2),
                    bool(PARTS["c3"].at[last, code]), None if not v60[code] > 0 else round(float(v20[code] / v60[code]), 3),
                    f"{sg.index[-1]:%Y/%m/%d}" if len(sg) else "", FI.get(code), RI.get(code), TI.get(code), _dy(code)])
    return out


SG_TXT = {"🔥": ("🔥 流入", "#c0392b"), "↗": ("↗ 轉強", "#e67e22"), "—": ("— 持平", "#888"), "↘": ("↘ 轉弱", "#2e86c1"), "❄": ("❄ 流出", "#1a5fb4")}
SG_BT = [("🔥 資金流入", 49, 51, 9.8, 0.1), ("↗ 轉強", 56, 38, 2.9, -4.8), ("— 持平", 139, 48, 9.1, -0.3), ("↘ 轉弱", 22, 59, 20.4, 1.9), ("❄ 資金流出", 74, 58, 12.8, 3.3)]


def sg_html(T, S, code, d):
    """訊號日當天所屬族群狀態的小標籤"""
    try:
        s = S.get(code) if S is not None else None
        if not s or s not in T.columns: return "<span class=sm>—</span>"
        k = T.at[d, s]
        if not k: return "<span class=sm>產業小</span>"
        t, c = SG_TXT[k]
        return f"<span style='color:{c};font-weight:600;white-space:nowrap' title='{s}:訊號日 {d:%m/%d} 族群狀態 {t}'>{t}</span>"
    except Exception:
        return "<span class=sm>—</span>"


def sg_bt_html():
    """A 訊號依進場時族群狀態分組的回測表(避免誤以為族群資金流入比較好)"""
    tr = "".join(f"<tr{' style=\'background:#eef6ff\'' if r[3] > 12 else ''}><td class=l>{r[0]}</td><td>{r[1]}</td><td>{r[2]}%</td><td style='font-weight:700;color:{'#c0392b' if r[3] > 10 else 'inherit'}'>{r[3]:+.1f}%</td><td>{r[4]:+.1f}%</td></tr>" for r in SG_BT)
    return ("<div class=sgbt><b>族群狀態與 A 訊號績效</b> <small class=sm>(2010~2026 網站回測 383 筆,依訊號日所屬族群分組;每筆 = 照 A 出場規則的報酬)</small>"
            "<table><tr><th class=l>訊號日族群</th><th>筆數</th><th>勝率</th><th>每筆平均</th><th>中位數</th></tr>" + tr + "</table>"
            "<div class=sm>⚠ <b>族群資金流入不代表比較好</b>:族群弱(❄ 流出、↘ 轉弱)時,個股還能創 120 週新高,多半是自己的題材或基本面,續航反而最好;"
            "族群「轉強」時跟著拉上來的訊號最差(勝率 38%)。回測「只做流入族群」年化 6.8%、「排除弱勢族群」13.8%,都比現行 19.9% 差,所以只顯示、不當條件。轉弱 22 筆、流出 74 筆,樣本不大。</div></div>")


def page_html(paused=False, note="", eq_out="", live_exit=None, tx=None):
    """回傳 (標頭按鈕, 彈窗 HTML)"""
    A = load(); goodbad.prepare(A)
    try: exitwatch.run(A, eq_out, live_exit if paused else None)      # 🚨 出場警示(飆股、平台、裸K 共用)
    except Exception as e: print("出場警示失敗", e)
    names = json.load(open(f"{DIR}/names.json", encoding="utf-8")) if os.path.exists(f"{DIR}/names.json") else {}
    try: ind = industries()
    except Exception as e: print("產業別失敗", e); ind = {}
    f, amt20, bad = signals(A)
    rows = track(A, f, amt20, names, Rule(A))
    last = A["c"].index[-1]
    try: TI = turn_info()
    except Exception as e: print("虧轉盈資料失敗", e); TI = {}
    try: RI = rev_info()
    except Exception as e: print("營收資料失敗", e); RI = {}
    try: FI = fin_info()
    except Exception as e: print("毛利資料失敗", e); FI = {}
    try: BU = burst_html(burst(A, names, ind, FI, RI, TI))
    except Exception as e: print("爆量突破名單失敗", e); BU = ""
    try: LK = json.dumps(lookup(A, f, amt20, bad, names, ind, FI, RI, TI), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    except Exception as e: print("裸K查詢資料失敗", e); LK = "[]"
    try:                                                   # 訊號日當天所屬族群的狀態(只顯示、不當條件)
        import sector as _sg
        SGT, SGS = _sg.daily_tags(A, ind, tx)
    except Exception as e:
        print("族群狀態失敗", e); SGT, SGS = None, None
    try: DTS = json.dumps(charts(A, f))
    except Exception as e: print("裸K K線檔失敗", e); DTS = "[]"
    del A
    try:
        BT = bt_html(eq_out, live_exit if paused else None, tx)
    except Exception as e:
        print("裸K回測頁失敗", e); BT = ""
    today = [r for r in rows if r["sig"] == last]
    hold = [r for r in rows if r["state"].startswith(("持有中", "已賣半", "明天"))]
    fmt = lambda v, d=2: "—" if v is None or v != v else f"{v:,.{d}f}"
    pc = lambda v: "—" if v is None else f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else 'inherit'}'>{v:+.1f}%</span>"
    import fvlamp, exdiv
    FV = fvlamp.get()                                       # 估值燈(年線乖離法)
    trs = ""
    for r in sorted(rows, key=lambda r: (r["sig"], -r["amt"]), reverse=True):
        code = r["code"][1:]; mk = "上市" if r["code"][0] == "T" else "上櫃"
        link = f"<a href='https://tw.stock.yahoo.com/quote/{code}' target=_blank rel=noopener>{code}</a>"
        live = r["state"].startswith(("持有中", "已賣半", "明天"))
        stc = "#c0392b" if r["state"].startswith(("明天", "已賣半")) else "#1a5fb4" if live else "var(--mut,#777)"
        refc = f"{fmt(r.get('ref'))}<small class=sm> {r.get('refnm', '')}</small>" if r.get("ref") else "—"
        trs += (f"<tr{' class=td' if r['sig'] == last else ''}><td class=l>{r['sig']:%m/%d}</td><td class=l>{link} {r['name']}<small class=sm> {mk}</small>{turn_html(TI.get(r['code']))}{goodbad.tag(r['code'])}</td>"
                f"<td data-v='{-999 if r.get('ret') is None else round(r['ret'], 2)}' style='font-weight:700'>{pc(r.get('ret'))}</td><td class=l style='color:{stc};font-weight:700'>{r['state']}{'' if r.get('xd') is None else ('<br><small>' + ('賣一半日' if live else '出場日') + f' {r["xd"]:%Y/%m/%d}</small>')}</td><td class=l style='color:#6a2fb0'>{ind.get(r['code'], '')}</td>{fvlamp.td(FV.get(r['code']))}<td class=l>{sg_html(SGT, SGS, r['code'], r['sig'])}</td><td>{fin_html(FI.get(r['code']))}</td><td>{rev_html(RI.get(r['code']))}</td><td>{fmt(r['close'])}</td><td>{fmt(r.get('entry'))}</td><td>{fmt(r.get('now'))}{fvlamp.dsm(fvlamp.day(r['code']))}{fvlamp.dts(r['code'])}</td>{exdiv.tds(r['code'])}"
                f"<td>{refc}</td><td class=l>{ {'全': '✔ 5~240', '短': '✔ 5~60'}.get(r.get('bull'), '—') }</td>"
                f"<td>{r['amt']:.1f}</td></tr>")
    ban = ("<div class=nkban style='background:#fde2e1;color:#c0392b'>⏸ 6/6 已轉出:暫停進場(回測中這段期間不買)。名單只供觀察" + (f"・{note}" if note else "") + "</div>") if paused else \
          "<div class=nkban style='background:#e6f4ea;color:#1e7d45'>▶ 6/6 持股期間:可依名單進場(隔天開盤買,最多同時 10 檔、每檔 1/10 資金)</div>"
    btbtn = "<button type=button class=nkbtn id=nkbtb title='全歷史回測:資產曲線、回檔、逐年報酬'>📈 回測績效・回檔走勢</button>" if BT else ""
    wm = ("<div class=nkwm aria-hidden=true><div><b>停止操作</b><span>6/6 已轉出・暫停進場</span></div></div>") if paused else ""
    NKV = ("<details class=fvbx><summary>📖 估值燈 × 6/6 對裸K有沒有用・回測表 ▾</summary>"
           "<div><b>結論</b>:① 大盤 6/6 出場中不要買(影響最大,本來就會暫停);② <b>估值燈對裸K沒有幫助</b>,合理、偏高、非常高差不多,不用當條件;"
           "但「非常高」最差一成比較深(120 日 −38%),波動較大要照出場規則。</div>"
           "<div class=fvw><table><tr><th>條件</th><th>60 日</th><th>120 日</th><th>120 日<br>最差一成</th></tr>"
           "<tr><td>全部</td><td>+6.9%(51%)</td><td>+12.0%(55%)</td><td>−28%</td></tr>"
           "<tr><td>6/6 出場中</td><td>+1.1%(43%)</td><td>+3.2%(48%)</td><td>−28%</td></tr><tr><td>6/6 持有中</td><td>+9.3%(55%)</td><td>+15.5%(58%)</td><td>−27%</td></tr>"
           "<tr><td>合理 + 持有中</td><td>+8.4%(57%)</td><td>+15.0%(61%)</td><td>−19%</td></tr><tr><td>偏高 + 持有中</td><td>+10.1%(56%)</td><td>+18.6%(58%)</td><td>−26%</td></tr>"
           "<tr><td>非常高 + 持有中</td><td>+9.8%(51%)</td><td>+12.9%(53%)</td><td><b>−38%</b></td></tr></table></div>"
           "<div>回測 2011~2026(1,499 筆),訊號隔天開盤買、固定持有、扣成本 0.47%,括號 = 勝率。只含現在還在交易的股票,結果偏好。歷史統計/回測,不是投資建議。</div></details>")
    body = (fvlamp.CSS + f"<div class=nkm id=nkm>{wm}<div class=nkb><button class=nkx>✕</button><h3>🎯 裸K選股・A 量縮突破{btbtn}<span class=nkql>輸入股票代號或名稱</span><input id=nkq class=nkq placeholder='2330 或 台積電' autocomplete=off></h3><div id=nkqr class=nkqr></div>"
            f"<div class=sm>資料日 {last:%Y/%m/%d}・今天新訊號 <b>{len(today)}</b> 檔・近 {LOOK} 個交易日訊號 {len(rows)} 檔(仍持有 {len(hold)} 檔)</div>{BT}{ban}{exitwatch.panel('nk')}"
            "<div class='nkt fz2' style='--fz:74px'><table><tr><th class=l>訊號日</th><th class=l>股票</th><th title='隔天開盤買進到今天;已出場的算到出場那天(含已賣出部分)'>進場迄今<br><small>績效</small></th><th class=l>照規則狀態<br><small>出場日</small></th><th class=l>產業</th><th title='" + fvlamp.TIP_STOCK + "'>估值燈</th><th class=l title='訊號日當天所屬族群的狀態(族群熱度的規則)。回測:族群弱(❄ 流出、↘ 轉弱)時的 A 訊號反而最好,族群轉強時最差,只顯示、不當條件'>族群<br><small>訊號日</small></th><th title='最近一季單季毛利率;★ 毛利創 4 季新高;↑ 毛利率連 3 季成長;三項(含毛利率>15%)都符合顯示紅色'>毛利率<br><small>★4季高 ↑連3升</small></th><th title='最近一個月營收年增率;★ = 單月營收創 12 個月新高'>營收年增<br><small>★12月高</small></th><th>訊號收盤</th><th>進場價<br><small>隔日開盤</small></th><th>現價<br><small>今日漲跌</small></th>" + exdiv.ths() + ""
            "<th>出場參考<br><small>跌破就賣</small></th><th class=l>多頭排列<br><small>訊號日</small></th><th>20日均量<br><small>億元</small></th></tr>"
            + (trs or f"<tr><td colspan=17 class=l>近 {LOOK} 個交易日沒有訊號</td></tr>") + "</table></div>" + NKV + fvlamp.box() + sg_bt_html() + BU +
            "<div class=rule><b>進場</b>(收盤三條件同時成立,隔天開盤買):① 創 120 週新高(週 K 最高價在近 0~2 週)② 收盤創 60 日新高 ③ 20 日均量 &lt; 60 日均量 × 0.8(突破但沒爆量)"
            "<br><b>出場</b>:持有 60 個交易日;第 60 天若仍強勢(5>10>20>60 日線多頭排列且收盤站上月線)先賣一半,另一半收盤跌破月線再賣;不強勢就全賣。"
            "賣出第一半前,連 3 日收盤跌破季線就全部停損。最多 250 天;6/6 轉出時全部賣出。「出場參考」= 持有中看季線(連 3 日收盤跌破就賣)、賣半後看月線(收盤跌破就賣)"
            "<br><b>多頭排列</b>(只顯示、不當條件):✔ 5~60 = 5>10>20>60 日線;✔ 5~240 = 5>10>20>60>120>240 全部排好。回測加進進場條件反而變差(約 9 成訊號本來就是多頭排列)"
            "<br><b>毛利率</b>(只顯示、不當條件):最近一季單季毛利率,★ = 毛利創 4 季新高、↑ = 毛利率連 3 季成長,三項(含 &gt;15%)都符合顯示紅色。回測加進進場條件:每筆報酬變好但訊號太少,組合年化沒有提高"
            "<br><b>🔄 虧轉盈</b>(只標示、不當條件):最近一季稅後淨利由虧轉盈。回測 2014 起 A 訊號時剛轉盈 50 筆,60 天平均 +25%、勝率 62%,一年約 4 筆、樣本少,只當優先參考<br><b>營收年增</b>(只顯示、不當條件):最近一個月營收年增率,★ = 單月營收創 12 個月新高。回測(2011 起):加進進場條件每筆報酬變好(+7% → +10%)但訊號少一大半,組合年化反而下降;只當訊號多時的挑選參考<br><b>範圍</b>:上市櫃普通股、滿一年、20 日均成交金額 ≥ 2,000 萬、股價 ≥ 10 元;同一檔 20 天內只算第一次訊號。勝率不到一半時靠賺賠比獲利,連續停損是常態"
            "<br><span class=sm>查詢框的 K 線為還原價(換算成今天價位,除權息不跳空),「20日均量」「60日均量×0.8」不含當天,與條件③相同;20日均量線低於 60日均量×0.8 線 = 量縮成立。價格為未還原價;報酬與季線、月線依還原價計算後換算。以上是歷史回測,不是投資建議。</span></div></div></div>"
            f"<script type=application/json id=nklk>{LK}</script><script type=application/json id=nkdt>{DTS}</script>"
            "<script>""(function(){var D=JSON.parse(document.getElementById('nklk').textContent),q=document.getElementById('nkq'),R=document.getElementById('nkqr');if(!q)return;"
            "function f2(v){return v==null?'—':Number(v).toLocaleString(undefined,{maximumFractionDigits:2})}"
            "function E(t){return String(t).replace(/[&<>\"']/g,function(c){return'&#'+c.charCodeAt(0)+';'})}"
            "function card(r){var c=r[4],n=(r[6]?1:0)+(r[9]?1:0)+(r[11]?1:0),u=!r[5].length,h='';"
            "h+='<div class=big>'+E(r[0])+' '+E(r[1])+' <small class=sm>'+E(r[3])+' '+E(r[2])+'・" + fvlamp.day_date()[5:].replace('-', '/') + " 收盤 '+f2(c)+(r[17]==null?'':' <b style=\\'color:'+(r[17]>0?'#d9534f':r[17]<0?'#2e9e5b':'#888')+'\\'>'+(r[17]>0?'▲':r[17]<0?'▼':'')+Math.abs(r[17]).toFixed(1)+'%</b>')+'</small>・符合 <span class='+(n==3&&u?'ok':'')+'>'+n+'/3</span> '+(window.ZWB?ZWB(r[0],1):'')+'</div>';"
            "h+='<div>'+(r[6]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+' ① 創 120 週新高(週高點在近 0~2 週):'+(r[7]==null?'上市不到 120 週':'120 週高點 '+f2(r[8])+',在 '+(r[7]==0?'最近一週':r[7]+' 週前')+(r[6]?'':',收盤距高點 '+((c/r[8]-1)*100).toFixed(1)+'%'))+'</div>';"
            "h+='<div>'+(r[9]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+' ② 收盤創 60 日新高:60 日最高收盤 '+f2(r[10])+(r[9]?'':',還差 '+((r[10]/c-1)*100).toFixed(1)+'%')+'</div>';"
            "h+='<div>'+(r[11]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+' ③ 量縮:20 日均量 / 60 日均量 = '+(r[12]==null?'—':(r[12]*100).toFixed(0)+'%')+'(需 &lt; 80%)</div>';"
            "h+='<div>'+(u?'<span class=ok>✔</span> 選股範圍內':'<span class=no>✘</span> 不在選股範圍:'+r[5].map(E).join('、'))+'</div>';"
            "if(r[16]){var t=r[16];h+='<div>🔄 <b style=\\'color:#d35400\\'>虧轉盈</b>('+t[0]+' 稅後淨利轉正,之前連虧 '+t[1]+' 季'+(t[2]?',本業也轉盈':'')+')・回測:搭配 A 訊號 60 天平均 +25%(樣本少)</div>'}if(r[15]&&r[15][1]!=null){var v=r[15];h+='<div>📈 營收('+v[0]+'):年增 <b style=\\'color:'+(v[1]>0?'#c0392b':'#2e9e5b')+'\\'>'+(v[1]>0?'+':'')+v[1].toFixed(1)+'%</b>'+'・創 12 個月新高 '+(v[2]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+'・連 3 個月年增 '+(v[3]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+'</div>'}if(r[14]){var q=r[14],nn=(q[1]>15?1:0)+(q[2]?1:0)+(q[3]?1:0);h+='<div style=\\'margin-top:4px;padding-top:4px;border-top:1px dashed #c9d6ea\\'>📊 毛利(魔25 參考,'+q[0]+'):單季毛利率 <b>'+q[1].toFixed(1)+'%</b>'+(q[1]>15?'(&gt;15% ✔)':'(≤15%)')+'・毛利創 4 季新高 '+(q[2]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+'・毛利率連 3 季成長 '+(q[3]?'<span class=ok>✔</span>':'<span class=no>✘</span>')+'・<b>'+nn+'/3</b></div>'}else h+='<div class=sm style=\\'margin-top:4px\\'>📊 毛利:無資料(金融業或新上市)</div>';if(r[13])h+='<div>🎯 最近訊號日 <b>'+r[13]+'</b>'+(n==3&&u?'(20 天內只算第一次訊號)':'')+'</div>';"
            "else if(n==3&&u)h+='<div class=ok>🎯 今天三條件成立</div>';"
            "return h}"
            "function go(){var t=q.value.trim().toUpperCase();if(!t){R.classList.remove('on');return}"
            "var m=D.filter(function(r){return r[0].indexOf(t)===0||r[1].toUpperCase().indexOf(t)>=0});"
            "m.sort(function(a,b){return (b[0]===t)-(a[0]===t)||(b[1]===t)-(a[1]===t)||a[0].localeCompare(b[0])});"
            "if(!m.length){R.innerHTML='找不到「'+E(q.value)+'」(只含有今日收盤的上市櫃股票)';R.classList.add('on');return}"
            "var h=m.length>1?'<div>'+m.slice(0,12).map(function(r,i){return '<span class=\\'ch'+(i?'':' on')+'\\' data-c='+r[0]+'>'+E(r[0])+' '+E(r[1])+'</span>'}).join('')+(m.length>12?' …共 '+m.length+' 檔':'')+'</div>':'';"
            "R.innerHTML=h+'<div class=nkqw><div class=a id=nkqc>'+card(m[0])+'</div><div class=b><div class=nkg id=nkg></div></div></div>';R.classList.add('on');K(m[0])}"
            "q.addEventListener('input',go);"
            "R.addEventListener('click',function(e){var s=e.target.closest('.ch');if(!s)return;R.querySelectorAll('.ch').forEach(function(x){x.classList.toggle('on',x===s)});"
            "var r=D.filter(function(r){return r[0]===s.dataset.c})[0];document.getElementById('nkqc').innerHTML=card(r);K(r)});"
            "var DT=JSON.parse(document.getElementById('nkdt').textContent),CH={},TF='d',CUR=null,BS=null,HV=-1;"
            "var MC={5:'#f39c12',10:'#3498db',20:'#8e44ad',60:'#16a085',120:'#a0522d',240:'#7f8c8d'};"
            "function K(r){CUR=r;var g=document.getElementById('nkg');if(!g)return;"
            "g.innerHTML='<div class=tb><b>'+E(r[0])+' '+E(r[1])+'</b><button data-t=d>日</button><button data-t=w>週</button><button data-t=m>月</button><span id=nklg></span></div><div class=inf id=nkin>載入中…</div><canvas id=nkcv></canvas>';"
            "g.querySelectorAll('button').forEach(function(b){b.classList.toggle('on',b.dataset.t===TF);b.onclick=function(){TF=b.dataset.t;g.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b)});prep();draw()}});"
            "var cv=document.getElementById('nkcv');cv.onmousemove=function(e){var rc=cv.getBoundingClientRect();HV=xi(e.clientX-rc.left,rc.width);draw()};cv.onmouseleave=function(){HV=-1;draw()};"
            "if(CH[r[0]]){prep();draw();return}"
            "fetch('nkk/'+r[0]+'.json').then(function(x){if(!x.ok)throw 0;return x.json()}).then(function(j){CH[r[0]]=j;if(CUR===r){prep();draw()}}).catch(function(){var i=document.getElementById('nkin');if(i)i.textContent='K 線資料讀取失敗(資料每天收盤後更新)'})}"
            "function wk(d){var t=new Date(d+'T00:00:00Z'),w=(t.getUTCDay()+6)%7;t.setUTCDate(t.getUTCDate()-w);return t.toISOString().slice(0,10)}"
            "function ma(a,n,sh){var o=[],s=0,q=[];for(var i=0;i<a.length;i++){var v=a[i-(sh||0)];if(v==null){o.push(null);continue}q.push(v);s+=v;if(q.length>n)s-=q.shift();o.push(q.length===n?s/n:null)}return o}"
            "function prep(){var j=CH[CUR[0]];if(!j)return;var B=[];for(var t=0;t<j.c.length;t++){if(j.c[t]==null)continue;B.push({d:DT[j.i+t],o:j.o[t],h:j.h[t],l:j.l[t],c:j.c[t],v:j.v[t]||0,s:j.g.indexOf(t)>=0})}"
            "if(TF!=='d'){var A=[],k0=null;B.forEach(function(b){var k=TF==='w'?wk(b.d):b.d.slice(0,7);if(k!==k0){A.push({d:b.d,o:b.o,h:b.h,l:b.l,c:b.c,v:b.v,s:b.s});k0=k}else{var a=A[A.length-1];a.d=b.d;a.h=Math.max(a.h,b.h);a.l=Math.min(a.l,b.l);a.c=b.c;a.v+=b.v;a.s=a.s||b.s}});B=A}"
            "var cl=B.map(function(b){return b.c}),vo=B.map(function(b){return b.v}),P=TF==='d'?[5,10,20,60,120,240]:TF==='w'?[5,10,20,60]:[5,10,20],M={};P.forEach(function(n){M[n]=ma(cl,n)});"
            "var V1,V2;if(TF==='d'){V1=ma(vo,20,1);V2=ma(vo,60,1).map(function(x){return x==null?null:x*0.8})}else{V1=ma(vo,5);V2=ma(vo,20)}"
            "var N=TF==='d'?490:TF==='w'?104:B.length,s0=Math.max(0,B.length-N);BS={B:B.slice(s0),M:{},P:P,V1:V1.slice(s0),V2:V2.slice(s0)};P.forEach(function(n){BS.M[n]=M[n].slice(s0)});"
            "var u=TF==='d'?'日':TF==='w'?'週':'月';document.getElementById('nklg').innerHTML='　'+P.map(function(n){return '<span style=\\'color:'+MC[n]+'\\'>━'+n+u+'</span>'}).join(' ')+"
            "(TF==='d'?' <span style=\\'color:#e67e22\\'>━20日均量</span> <span style=\\'color:#2c3e50\\'>┅60日均量×0.8</span> <span style=\\'color:#c0392b\\'>┅120週高</span> <span style=\\'color:#c0392b\\'>▲訊號</span>':' <span style=\\'color:#e67e22\\'>━5'+u+'均量</span> <span style=\\'color:#2c3e50\\'>┅20'+u+'均量</span>');HV=-1}"
            "var PL=8,PR=58;function xi(px,w){if(!BS)return -1;var n=BS.B.length,i=Math.round((px-PL)/((w-PL-PR)/n)-0.5);return i<0||i>=n?-1:i}"
            "function fm(v){return v==null?'—':v>=1000?Math.round(v).toLocaleString():v.toFixed(2)}"
            "function draw(){var cv=document.getElementById('nkcv');if(!cv||!BS)return;var W=cv.clientWidth,Hh=cv.clientHeight,dp=window.devicePixelRatio||1;cv.width=W*dp;cv.height=Hh*dp;var x=cv.getContext('2d');x.scale(dp,dp);x.clearRect(0,0,W,Hh);"
            "var B=BS.B,n=B.length,bw=(W-PL-PR)/n,T1=8,H1=228,T2=246,H2=72,hi=-1e9,lo=1e9,vm=1;"
            "B.forEach(function(b){hi=Math.max(hi,b.h);lo=Math.min(lo,b.l);vm=Math.max(vm,b.v)});var h120=TF==='d'?CUR[8]:null;if(h120&&h120<hi*1.15&&h120>lo)hi=Math.max(hi,h120);"
            "var pd=(hi-lo)*0.04||1;hi+=pd;lo-=pd;var Y=function(v){return T1+(hi-v)/(hi-lo)*H1},VY=function(v){return T2+H2-v/vm*H2},X=function(i){return PL+(i+0.5)*bw};"
            "x.font='11px sans-serif';x.fillStyle='#888';x.strokeStyle='#eef2f7';x.lineWidth=1;for(var g=0;g<=4;g++){var v=lo+(hi-lo)*g/4,yy=Y(v);x.beginPath();x.moveTo(PL,yy);x.lineTo(W-PR,yy);x.stroke();x.fillText(fm(v),W-PR+4,yy+4)}"
            "var lm='';B.forEach(function(b,i){var k=b.d.slice(0,TF==='m'?4:7);if(k!==lm&&(TF==='m'||b.d.slice(5,7)%3===1)){if(lm){x.strokeStyle='#eef2f7';x.beginPath();x.moveTo(X(i),T1);x.lineTo(X(i),T2+H2);x.stroke();x.fillStyle='#999';x.fillText(TF==='m'?k:k.replace('-','/'),X(i)+2,T2+H2+13)}}lm=k});"
            "x.save();x.beginPath();x.rect(PL,T1,W-PL-PR,H1);x.clip();"
            "if(h120){x.setLineDash([5,4]);x.strokeStyle='#c0392b';x.beginPath();x.moveTo(PL,Y(h120));x.lineTo(W-PR,Y(h120));x.stroke();x.setLineDash([])}"
            "B.forEach(function(b,i){var up=b.c>=b.o,cx=X(i);x.strokeStyle=x.fillStyle=up?'#d9534f':'#2e9e5b';x.beginPath();x.moveTo(cx,Y(b.h));x.lineTo(cx,Y(b.l));x.stroke();var y1=Y(Math.max(b.o,b.c)),y2=Y(Math.min(b.o,b.c));x.fillRect(cx-Math.max(bw*0.35,0.5),y1,Math.max(bw*0.7,1),Math.max(y2-y1,1))});"
            "BS.P.forEach(function(p){var a=BS.M[p];x.strokeStyle=MC[p];x.lineWidth=(p===20||p===60)?1.6:1;x.beginPath();var on=false;a.forEach(function(v,i){if(v==null){on=false;return}on?x.lineTo(X(i),Y(v)):x.moveTo(X(i),Y(v));on=true});x.stroke()});x.lineWidth=1;x.restore();"
            "if(h120){x.fillStyle='#c0392b';x.textAlign='right';x.fillText('120週高 '+fm(h120),W-PR-4,Math.min(Math.max(Y(h120)-4,T1+10),T1+H1));x.textAlign='left'}"
            "x.fillStyle='#c0392b';B.forEach(function(b,i){if(b.s){var cx=X(i),yy=Math.min(Y(b.l)+12,T1+H1);x.beginPath();x.moveTo(cx,yy-7);x.lineTo(cx-5,yy+2);x.lineTo(cx+5,yy+2);x.fill()}});"
            "B.forEach(function(b,i){x.fillStyle=b.c>=b.o?'rgba(217,83,79,.55)':'rgba(46,158,91,.55)';var yy=VY(b.v);x.fillRect(X(i)-Math.max(bw*0.35,0.5),yy,Math.max(bw*0.7,1),T2+H2-yy)});"
            "[[BS.V1,'#e67e22',[]],[BS.V2,'#2c3e50',[4,3]]].forEach(function(z){x.setLineDash(z[2]);x.strokeStyle=z[1];x.beginPath();var on=false;z[0].forEach(function(v,i){if(v==null){on=false;return}on?x.lineTo(X(i),VY(v)):x.moveTo(X(i),VY(v));on=true});x.stroke()});x.setLineDash([]);"
            "x.fillStyle='#888';x.fillText('量(張)',W-PR+4,T2+10);x.fillText(fm(vm),W-PR+4,T2+22);"
            "var i=HV>=0?HV:n-1,b=B[i],pv=i>0?B[i-1].c:null,ch=pv?(b.c/pv-1)*100:null,cc=ch==null?'#333':ch>0?'#d9534f':ch<0?'#2e9e5b':'#333';"
            "if(HV>=0){x.strokeStyle='rgba(0,0,0,.35)';x.setLineDash([3,3]);x.beginPath();x.moveTo(X(i),T1);x.lineTo(X(i),T2+H2);x.stroke();x.setLineDash([])}"
            "var u=TF==='d'?'日':TF==='w'?'週':'月',h='<b>'+b.d.replace(/-/g,'/')+(TF==='d'?'':'('+u+')')+'</b>　開 '+fm(b.o)+'　高 '+fm(b.h)+'　低 '+fm(b.l)+'　收 <b style=\\'color:'+cc+'\\'>'+fm(b.c)+(ch==null?'':' '+(ch>0?'+':'')+ch.toFixed(2)+'%')+'</b>　量 '+Math.round(b.v).toLocaleString()+' 張'+(b.s?'　<b style=\\'color:#c0392b\\'>▲ A 訊號</b>':'')+'<br>';"
            "h+=BS.P.map(function(p){var v=BS.M[p][i];return '<span style=\\'color:'+MC[p]+'\\'>'+p+u+' '+fm(v)+'</span>'}).join('　')+'　<span style=\\'color:#e67e22\\'>'+(TF==='d'?'20日均量 ':'5'+u+'均量 ')+fm(BS.V1[i])+'</span>　<span style=\\'color:#2c3e50\\'>'+(TF==='d'?'60日均量×0.8 ':'20'+u+'均量 ')+fm(BS.V2[i])+'</span>';"
            "document.getElementById('nkin').innerHTML=h}"
            "window.addEventListener('resize',function(){draw()})})();"
            "(function(){var m=document.getElementById('nkm');if(!m)return;document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.nkopen');"
            "if(o){e.preventDefault();m.classList.add('on');return}"
            "if(e.target.id==='nkbtb'){var b=document.getElementById('nkbt');var on=b.classList.toggle('on');e.target.classList.toggle('on',on);return}"
            "if(e.target===m||e.target.classList.contains('nkx'))m.classList.remove('on')});"
            "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});"
            "function hv(ev){var c=ev.target.closest&&ev.target.closest('.nkch');if(!c)return;var D=c._d||(c._d=JSON.parse(c.dataset.hv)),sv=c.querySelector('svg'),r=sv.getBoundingClientRect();"
            "var px=((ev.touches?ev.touches[0].clientX:ev.clientX)-r.left)*D.W/r.width;var f=(px-D.P)/(D.W-D.P-10);if(f<0||f>1){out(c);return}"
            "var k=Math.round(f*(D.n-1)),b=0;for(var q=0;q<D.i.length;q++){if(Math.abs(D.i[q]-k)<Math.abs(D.i[b]-k))b=q}"
            "var x=D.P+D.i[b]*(D.W-D.P-10)/(D.n-1),ln=c.querySelector('.nkcx');ln.setAttribute('x1',x);ln.setAttribute('x2',x);ln.style.display='';"
            "var tp=c.querySelector('.nktp');tp.innerHTML='<b>'+D.d[b]+'</b><br><span style=\"color:#c0392b\">策略 '+D.e[b].toFixed(2)+' 倍</span>'+(D.t.length?'・<span style=\"color:#888\">加權 '+D.t[b].toFixed(2)+' 倍</span>':'')+'<br><span style=\"color:#2e9e5b\">回檔 '+D.dd[b].toFixed(1)+'%</span>';"
            "tp.style.display='block';var sc=r.height/D.H;tp.style.top=((D.y[b]<D.H1*0.45)?(D.H1-58)*sc:4)+'px';var lx=x*r.width/D.W;if(lx>r.width/2){tp.style.left='';tp.style.right=(r.width-lx+10)+'px'}else{tp.style.right='';tp.style.left=(lx+10)+'px'}}"
            "function out(c){var t=c.querySelector('.nktp'),l=c.querySelector('.nkcx');if(t)t.style.display='none';if(l)l.style.display='none'}"
            "document.addEventListener('mousemove',hv);document.addEventListener('touchmove',hv,{passive:true});"
            "document.addEventListener('mouseout',function(ev){var c=ev.target.closest&&ev.target.closest('.nkch');if(c&&!c.contains(ev.relatedTarget))out(c)})})();</script>")
    bg, fg = ("#fde2e1", "#c0392b") if (today and not paused) else ("#eef1f5", "#1a5fb4")
    chip = (f"<a href='#' class=nkopen style='padding:7px 12px;border-radius:999px;background:{bg};color:{fg};font-size:13px;font-weight:600;text-decoration:none' "
            f"title='裸K選股 A 量縮突破:今天 {len(today)} 檔新訊號、仍持有 {len(hold)} 檔;點開有回測績效'>🎯 裸K選股"
            + (__import__("fvlamp").cnt_badge(len(today), f"今日 {len(today)} 檔", "今天新訊號:" + "、".join(f"{r['code'][1:]} {r['name']}" for r in today), paused) if paused or not today else "")
            + (__import__("fvlamp").buy_badge(f"🔔 明天開盤買 {len(today)} 檔", "今天新訊號、大盤 6/6 持有中:" + "、".join(f"{r['code'][1:]} {r['name']}" for r in today)) if today and not paused else "") + exitwatch.badge(("nk",)) + "</a>")
    return chip, CSS + body


if __name__ == "__main__":
    import sys
    EQ = "000502-011206;040506-050722;070913-090505;110316-120321;140813-150209;150608-160803;170817-190322;200227-200714;210504-230208;240726-250731;260709-261210"
    tx = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).set_index("Date")["Close"]
    chip, html = page_html(paused="--paused" in sys.argv, eq_out=EQ, live_exit="2026-07-09", tx=tx)
    open("/tmp/nk_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + chip + html +
                                                             "<script>document.getElementById('nkm').classList.add('on');var b=document.getElementById('nkbtb');if(b)b.click()</script></body></html>")
    print(chip)
