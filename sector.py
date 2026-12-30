"""族群熱度:各產業的資金流向(成交金額佔比)與相對強弱
資料:data/stk(全市場日K,還原價由 nkcard.load 計算)、產業別 nkcard.industries()(證交所/櫃買 OpenAPI)
每天算:成交佔比(20 日平均)與 20/60 日前比較、相對強度(產業中位數漲幅 − 加權指數)、創 60 日新高比例、站上月線比例
"""
import json, os
import numpy as np
import pandas as pd

import nkcard, fvlamp, exdiv, goodbad, exitwatch
CBN = {}

MIN_N = 5                       # 產業至少幾檔流動性夠的股票才列入
SKIP = {"管理股票", "存託憑證", "其他", "綜合", ""}
FALLBACK = {"11": "水泥", "12": "食品", "13": "塑膠", "14": "紡織", "15": "電機機械", "16": "電器電纜", "17": "化學生技", "18": "玻璃陶瓷",
            "19": "造紙", "20": "鋼鐵", "21": "橡膠", "22": "汽車", "25": "建材營造", "26": "航運", "27": "觀光餐旅", "28": "金融保險", "29": "貿易百貨"}


def _ind(code, ind):
    v = ind.get(code)
    if v: return v
    return FALLBACK.get(code[1:3], "")                 # 抓不到產業別時,用代號前兩碼粗分(電子股無法分,會略過)


def daily_tags(A, ind, tx=None):
    """每天每個產業的狀態(🔥 ↗ — ↘ ❄,同 compute 的規則;流動性夠的股票不到 MIN_N 檔為空字串)。
    回傳 (DataFrame:日期 × 產業, Series:股票代號 → 產業)"""
    C, AMT = A["c"], A["amt"]; idx = C.index
    a20 = AMT.rolling(20, min_periods=10).mean(); liq = (a20 >= 2e7) & (C >= 10)
    sec = pd.Series({c: _ind(c, ind) for c in C.columns}); sec = sec[~sec.isin(SKIP)]
    r20 = C / C.shift(20) - 1; ab20 = C > C.rolling(20).mean(); tot = AMT.sum(axis=1)
    if tx is not None:
        t = tx.reindex(idx).ffill(); b20 = t / t.shift(20) - 1
    else:
        b20 = r20.where(liq).median(axis=1)
    out = {}
    for s, cols in sec.groupby(sec).groups.items():
        cols = list(cols); L = liq[cols]
        share = (AMT[cols].sum(axis=1) / tot * 100).rolling(20, min_periods=10).mean()
        rs20 = (r20[cols].where(L).median(axis=1) - b20) * 100
        br = ab20[cols].where(L).mean(axis=1) * 100
        rsh = (share / share.shift(20) - 1) * 100
        tg = np.where((rsh > 10) & (rs20 > 0) & (br >= 60), "🔥", np.where((rsh > 0) & (rs20 > 0), "↗",
             np.where((rsh < -10) & (rs20 < 0), "❄", np.where((rs20 < 0) & (br < 40), "↘", "—"))))
        out[s] = np.where(L.sum(axis=1).to_numpy() >= MIN_N, tg, "")
    return pd.DataFrame(out, index=idx), sec


PB_H = 90                                             # 💡 回檔布局:抱滿 90 個交易日賣(回測比 60 天好)
BZ_H, BZ_KEEP = 60, 20                              # 💡 轉弱布局:隔天收盤買,抱滿 60 個交易日賣;到期後再保留 20 個交易日


def bz_track(df, A, tx, key="bzl", H=BZ_H):
    """每一次轉弱布局 → 進場迄今(訊號當天族群內成交夠的股票各買一份,抱著不換,還原價含息)、同期大盤、賣出日"""
    C = A["c"].ffill(limit=10); idx = C.index; L = len(idx) - 1; o = []; t = None if tx is None else tx.reindex(idx).ffill()
    for _, r in df.iterrows():
        for i, b in (r[key] if isinstance(r.get(key), list) else []):
            e, x = i + 1, i + 1 + H; d = dict(s=r.s, sig=idx[i], n=len(b), left=x - L, e=None, ret=None, mk=None, x=idx[x] if x <= L else None)
            if d["x"] is None: d["x"] = idx[-1] + pd.offsets.BDay(x - L)       # 未來日期用平日估,遇國定假日會往後延
            if e <= L and b:
                k = min(x, L); q = (C[b].iloc[e:k + 1] / C[b].iloc[e]).mean(axis=1) - 1
                d.update(e=idx[e], ret=float(q.iloc[-1]), hi=float(q.max()), lo=float(q.min()), mk=None if t is None else float(t.iloc[k] / t.iloc[e] - 1))
            o.append(d)
    return sorted(o, key=lambda d: (d["left"] != 0, d["left"] < 0, d["left"]))


def bz_html(T, pb=False):
    H = PB_H if pb else BZ_H; nm = "回檔布局" if pb else "轉弱布局"; BT = PB_BT if pb else BZ_BT
    pill = lambda bg, x: f"<span style='display:inline-block;padding:1px 9px;border-radius:999px;background:{bg};color:#fff;font-weight:800;font-size:12px;white-space:nowrap'>{x}</span>"
    pc = lambda v: "—" if v is None else f"<b style='color:{'#c0392b' if v > 0 else '#2e9e5b'}'>{v * 100:+.1f}%</b>"
    def tr(d):
        n = d["left"]; st = pill("#e60000", "🛒 明天買") if d["e"] is None else pill("#222", f"🚨 抱滿 {H} 天,明天賣") if n == 0 else pill("#6b7280", "已出場") if n < 0 else pill("#d95f00", f"⚠ 剩 {n} 天到期") if n <= 5 else pill("#1e8449", f"續抱・剩 {n} 天")
        return (f"<tr><td class=l><b>{d['s']}</b> <small class=sm>{d['n']} 檔</small></td><td>{pc(d['ret'])}" + ("" if d["ret"] is None else f"<br><small class=sm>高 {d['hi'] * 100:+.1f}%・低 {d['lo'] * 100:+.1f}%</small>")
                + f"</td><td class=l>{st}</td><td>{pc(d['mk'])}</td><td><b style='color:{'#c62828' if n <= 5 else 'inherit'}'>{'約 ' if n > 0 else ''}{d['x']:%Y/%m/%d}</b></td><td>{d['sig']:%m/%d}</td><td>{'—' if d['e'] is None else format(d['e'], '%m/%d')}</td></tr>")
    due = [d["s"] for d in T if d["left"] == 0]
    return (f"<div class=xw{' style=\"border:2px solid #222\"' if due else ''}><b>💡 {nm}・進場迄今</b>　" + (f"<b style='color:#c62828'>🚨 {'、'.join(due)} 抱滿 {H} 天,明天賣</b>" if due else "")
            + f"<div style='margin:3px 0;color:#c62828'><b>怎麼買</b>:" + ("強勢族群拉回(轉弱滿 10 天、熱度仍 ≥ 40)的隔天," if pb else "訊號出現的隔天,") + f"族群內成交量夠的股票各買一份。<b>怎麼賣</b>:<b>抱滿 {H} 個交易日(約 {'4 個半' if pb else '3 個'}月)就賣</b>,中途不停損。</div>"
            + ("<div style='margin:4px 0;padding:5px 10px;border-radius:8px;background:#fff4e0;border:1px solid #f0c27a;color:#7a4a00'><b>⚠ 注意</b>:① <b>6/6 出場中買比較有效</b>(回測贏大盤 5.4%),6/6 持有中買只和大盤差不多(+0.4%)。② 同一波下跌常有好幾個族群一起出現,<b>等於押同一件事,不要每個都重押</b>。</div>" if pb else "")
            + (f"<div class=xwt><table><tr><th class=l>產業</th><th>進場迄今</th><th class=l>狀態</th><th>同期大盤</th><th>賣出日</th><th>訊號日</th><th>買進日</th></tr>{''.join(map(tr, T))}</table></div>" if T else "<div>最近沒有出現訊號。</div>")
            + f"<details><summary>📖 為什麼抱 {H} 天?回測表</summary><div class=xwt><table><tr><th class=l>怎麼賣</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>比大盤</th><th>2018 前 / 2019 起</th></tr>"
            + "".join("<tr>" + "".join(f"<td{' class=l' if k == 0 else ''}>{v}</td>" for k, v in enumerate(q.split("|"))) + "</tr>" for q in BT)
            + "</table></div><div style='font-size:12px;color:#777'>回測 2011~2026,隔天收盤買,扣成本 0.47%。" + ("同一段轉弱只算第一次符合。6/6 持有中時買,只和大盤差不多;主要是大盤出場、強勢族群拉回時有效。一年約 9 次,同一波下跌常一起出現,樣本不算獨立。" if pb else "勝率不到六成,最差一成虧 14%,而且 6/6 持有中只有 27 筆,樣本少,只當參考。") + "只含現在還在交易的股票,結果偏好。歷史統計/回測,不是投資建議。</div></details></div>")


PB_BT = ["抱 20 天|148|+1.9%|53%|1.61|−8.3%|+1.2%|+0.4% / +4.2%", "抱 60 天|145|+7.5%|70%|1.64|−9.8%|+3.6%|+5.7% / +10.5%", "<b>抱 90 天</b>|144|<b>+10.4%</b>|<b>72%</b>|<b>2.51</b>|−6.5%|<b>+3.8%</b>|+7.0% / +16.0%", "抱 120 天|144|+9.7%|66%|2.48|−9.1%|+1.6%|+5.3% / +17.1%",
         "60 天 + 跌 10% 停損|146|+4.9%|62%|1.31|−12.7%|+2.4%|+2.8% / +8.1%", "轉強後又轉弱就賣(最多 60 天)|147|+5.4%|62%|1.86|−9.5%|+2.3%|+4.6% / +6.6%", "抱 90 天:6/6 持有中|48|+8.2%|73%|2.23|−5.4%|+0.4%|+4.4% / +14.6%", "抱 90 天:6/6 出場中|96|+11.4%|72%|2.64|−6.9%|+5.4%|+8.2% / +16.7%"]
BZ_BT = ["抱 20 天|83|+1.9%|57%|1.39|−7.1%|+1.0%|+0.0% / +3.5%", "<b>抱 60 天</b>|82|<b>+6.3%</b>|59%|1.91|−14.1%|<b>+3.0%</b>|+3.7% / +8.4%", "抱 120 天|79|+9.1%|61%|2.19|−12.1%|+0.6%|+4.2% / +13.4%",
         "60 天 + 跌 10% 停損|83|+4.3%|51%|1.90|−12.6%|+2.4%|+1.3% / +6.8%", "轉強後又轉弱就賣(最多 60 天)|83|+4.3%|58%|1.62|−12.2%|+1.7%|+3.3% / +5.1%", "資金流出就賣(最多 60 天)|83|+3.0%|52%|2.03|−7.4%|+2.1%|+2.6% / +3.3%",
         "抱 60 天:6/6 持有中|27|+4.0%|59%|1.75|−8.8%|+0.5%|−0.2% / +7.0%", "抱 60 天:6/6 出場中|55|+7.4%|58%|1.97|−16.7%|+4.2%|+5.3% / +9.2%"]


def compute(A, ind, tx=None):
    C, AMT = A["c"], A["amt"]
    idx = C.index
    amt20 = AMT.rolling(20, min_periods=10).mean()
    liq = (amt20 >= 2e7) & (C >= 10)
    sec = pd.Series({c: _ind(c, ind) for c in C.columns})
    sec = sec[~sec.isin(SKIP)]
    r20 = C / C.shift(20) - 1; r60 = C / C.shift(60) - 1; r5 = C / C.shift(5) - 1
    nh = C >= C.rolling(60, min_periods=40).max()
    nh5 = nh.rolling(5, min_periods=1).max().astype(bool)
    ab20 = C > C.rolling(20).mean()
    tot = AMT.sum(axis=1)
    if tx is not None:
        t = tx.reindex(idx).ffill()
        b20, b60, b5 = t / t.shift(20) - 1, t / t.shift(60) - 1, t / t.shift(5) - 1
    else:
        b20 = r20.where(liq).median(axis=1); b60 = r60.where(liq).median(axis=1); b5 = r5.where(liq).median(axis=1)
    rows, hist, HX = [], {}, {}
    for s, cols in sec.groupby(sec).groups.items():
        cols = list(cols)
        L = liq[cols]
        n = int(L.iloc[-1].sum())
        if L.iloc[-300:].sum(axis=1).max() < MIN_N: continue
        share = (AMT[cols].sum(axis=1) / tot * 100).rolling(20, min_periods=10).mean()
        rs20 = (r20[cols].where(L).median(axis=1) - b20) * 100
        rs60 = (r60[cols].where(L).median(axis=1) - b60) * 100
        nhr = nh5[cols].where(L).mean(axis=1) * 100
        br = ab20[cols].where(L).mean(axis=1) * 100
        d5 = r5[cols].where(L).median(axis=1) * 100
        sh0, sh20, sh60 = share.iloc[-1], share.iloc[-21], share.iloc[-61]
        # 每天的狀態(和下面 tag() 同規則),算目前狀態連續幾個交易日
        rshS = (share / share.shift(20) - 1) * 100
        tg = np.where((rshS > 10) & (rs20 > 0) & (br >= 60), "🔥", np.where((rshS > 0) & (rs20 > 0), "↗",
             np.where((rshS < -10) & (rs20 < 0), "❄", np.where((rs20 < 0) & (br < 40), "↘", "—"))))
        # 布局訊號:轉弱連續 9 天 + 成交佔比在自己近一年前 20%(回測 2011~2026:60 日 +5.3%、勝率 62%、贏大盤 2.1%)
        _st = pd.Series((tg == "↘").astype(int), index=idx); _sk = _st.groupby((_st != _st.shift()).cumsum()).cumsum().to_numpy()
        _pr = share.rolling(250, min_periods=120).rank(pct=True).to_numpy()
        _hit = np.where((_sk == 9) & (_pr >= 0.8))[0]
        bz = int(len(idx) - 1 - _hit[-1]) if len(_hit) and len(idx) - 1 - _hit[-1] < 20 else -1      # 成立後幾個交易日(20 日內才顯示)
        bzd = f"{idx[_hit[-1]]:%m/%d}" if bz >= 0 else ""; bpr = float(_pr[-1] * 100) if _pr[-1] == _pr[-1] else 0.0
        HX[s] = (rshS, rs20, nhr, br, L.sum(axis=1), _sk, L)                       # 回檔布局要用每天的熱度
        if n < MIN_N: continue                                                    # 今天檔數不夠的不顯示,但過去每天的排名要算進去
        tg = tg[-250:]; streak = 1
        for k_ in range(len(tg) - 2, -1, -1):
            if tg[k_] == tg[-1]: streak += 1
            else: break
        _nh = (rs20 >= rs20.rolling(120, min_periods=60).max()).to_numpy()[-30:]   # 近 30 天相對強度創 120 日新高天數
        nhs = int(_nh.sum()) if bool(_nh[-1]) else 0                              # 今天也要是新高才算
        top = []
        for c in cols:
            if not L[c].iloc[-1]: continue
            top.append(dict(code=c, r5=float(r5[c].iloc[-1] * 100), r20=float(r20[c].iloc[-1] * 100), amt=float(amt20[c].iloc[-1] / 1e8),
                            nh=bool(nh[c].iloc[-1]), close=float(A["raw"][c].iloc[-1]),
                            dh=float((A["c"][c].iloc[-1] / A["c"][c].iloc[-250:].max() - 1) * 100)))
        top.sort(key=lambda z: -z["r20"])
        rows.append(dict(s=s, n=n, share=sh0, dsh20=sh0 - sh20, dsh60=sh0 - sh60, rsh20=(sh0 / sh20 - 1) * 100 if sh20 else 0,
                         rs20=float(rs20.iloc[-1]), rs60=float(rs60.iloc[-1]), nh=float(nhr.iloc[-1]), br=float(br.iloc[-1]), d5=float(d5.iloc[-1] - b5.iloc[-1] * 100), top=top[:8], days=int(streak), nhs=int(nhs), bz=bz, bzd=bzd, bpr=bpr,
                         bzl=[(int(q), [c for c in cols if bool(L[c].iloc[q])]) for k, q in enumerate(_hit) if len(idx) - 1 - q <= BZ_H + 1 + BZ_KEEP and (k == 0 or q - _hit[k - 1] >= 20)]))
        hist[s] = dict(d=[f"{x:%m/%d}" for x in idx[-120:]], share=[round(float(x), 2) if x == x else None for x in share.iloc[-120:]],
                       rs=[round(float(x), 1) if x == x else None for x in rs20.iloc[-120:]],
                       rsnh=[bool(x) for x in (rs20 >= rs20.rolling(120, min_periods=60).max()).iloc[-120:]])   # 相對強度創 120 日新高
    df = pd.DataFrame(rows)
    if df.empty: return df, hist, idx
    # 熱度分數:成交佔比 20 日變化(相對)、相對強度 20 日、創新高比例、月線廣度 的排名平均(0~100)
    score = (df["rsh20"].rank(pct=True) + df["rs20"].rank(pct=True) + df["nh"].rank(pct=True) + df["br"].rank(pct=True)) / 4 * 100
    df["score"] = score.round(0)
    try:                                                                         # 💡 回檔布局:同一段轉弱裡第一次「滿 10 天 + 熱度 ≥ 40」
        W = slice(-300, None); ok_ = pd.DataFrame({k: v[4].iloc[W] for k, v in HX.items()}) >= MIN_N
        sc_ = (sum(pd.DataFrame({k: v[q].iloc[W] for k, v in HX.items()}).where(ok_).rank(axis=1, pct=True) for q in range(4)) / 4 * 100).round(0); o_ = len(idx) - len(sc_); pl = {}
        for k, v in HX.items():
            h_ = (v[5][o_:] >= 10) & (sc_[k].to_numpy() >= 40); dn = False; pl[k] = []
            for q in range(len(h_)):
                if v[5][o_ + q] <= 1: dn = False
                if h_[q] and not dn:
                    dn = True; q0 = o_ + q
                    if len(idx) - 1 - q0 <= PB_H + 1 + BZ_KEEP: pl[k].append((q0, [c for c in v[6].columns if bool(v[6][c].iloc[q0])]))
        df["pbl"] = df.s.map(pl)
    except Exception as e: print("回檔布局歷史失敗", e)
    def tag(r):
        if r.rsh20 > 10 and r.rs20 > 0 and r.br >= 60: return "🔥 資金流入"
        if r.rsh20 > 0 and r.rs20 > 0: return "↗ 轉強"
        if r.rsh20 < -10 and r.rs20 < 0: return "❄ 資金流出"
        if r.rs20 < 0 and r.br < 40: return "↘ 轉弱"
        return "— 持平"
    df["tag"] = df.apply(tag, axis=1)
    return df.sort_values("score", ascending=False).reset_index(drop=True), hist, idx


def _line(vals, dates, unit, W=300, H=90, col="#1a5fb4", zero=False, marks=None):
    """小走勢圖;滑鼠移上去顯示日期與數值(提示框避開線)"""
    v = [x for x in vals if x is not None]
    if len(v) < 3: return ""
    lo, hi = min(v + ([0] if zero else [])), max(v + ([0] if zero else []))
    rg = (hi - lo) or 1
    y = lambda x: H - 4 - (x - lo) / rg * (H - 8)
    xs = lambda i: i * (W - 4) / (len(vals) - 1) + 2
    pts = " ".join(f"{xs(i):.1f},{y(x):.1f}" for i, x in enumerate(vals) if x is not None)
    z = f"<line x1=0 x2={W} y1={y(0):.1f} y2={y(0):.1f} stroke='#bbb' stroke-dasharray='3 2'/>" if zero and lo < 0 < hi else ""
    data = json.dumps(dict(W=W, H=H, d=dates[-len(vals):], v=vals, y=[None if x is None else round(y(x), 1) for x in vals], u=unit), ensure_ascii=False, separators=(",", ":"))
    return (f"<div class=sgch data-v='{data}'><div class=sgtp></div><svg viewBox='0 0 {W} {H}' style='width:100%;height:{H}px;display:block' preserveAspectRatio='none'>{z}"
            f"<polyline points='{pts}' fill=none stroke='{col}' stroke-width=1.6 vector-effect='non-scaling-stroke'/>"
            f"<line class=sgcx x1=0 x2=0 y1=0 y2={H} stroke='#555' stroke-dasharray='3 2' vector-effect='non-scaling-stroke' style='display:none'/>"
            f"<circle class=sgcd r=3 fill='{col}' style='display:none'/></svg>"
            + "".join(f"<span class=sgnh style='left:{xs(i) / W * 100:.2f}%;top:{y(vals[i]):.1f}px' title='{dates[-len(vals):][i]} 相對強度創 120 日新高 {vals[i]:+.1f}'></span>"
                      for i, m in enumerate(marks or []) if m and i < len(vals) and vals[i] is not None) + "</div>")


CSS = ("<style>.sgpb{display:inline-block;margin-left:4px;padding:0 7px;border-radius:999px;background:#1a5fb4;color:#fff!important;font-size:11px;font-weight:800;cursor:help;white-space:nowrap}.sgst tr.sg33 td{background:#fffbe6}"
       ".sgm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}.sgm.on{display:flex}"
       ".sgb{background:var(--bg,#fff);color:var(--txt,#222);width:min(1000px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.45}"
       ".sgb h3{margin:0 0 4px;font-size:17px}.sgx{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
       ".sgt{overflow-x:auto}.sgb table{border-collapse:collapse;width:100%;min-width:780px}.sgb th,.sgb td{border-bottom:1px solid var(--line,#e5e5e5);padding:4px 6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}"
       ".sgb th{font-size:12px;color:var(--mut,#777)}.sgb td.l,.sgb th.l{text-align:left}.sgb tr.sgr{cursor:pointer}.sgb tr.sgr:hover td{background:#f6f8fb}"
       ".sgb tr.sgd{display:none}.sgb tr.sgd.on{display:table-row}.sgb tr.sgd td{background:#fafbfd;white-space:normal}.sgdd{display:flex;flex-wrap:wrap;gap:10px}.sgdd>div{flex:1 1 280px;min-width:240px}"
       ".sgch{position:relative}.sgnh{position:absolute;width:7px;height:7px;margin:-3.5px 0 0 -3.5px;border-radius:50%;background:#00e05a;border:1px solid #fff;box-shadow:0 0 0 1px #00a844;cursor:help}.sgtp{position:absolute;display:none;pointer-events:none;background:rgba(255,255,255,.93);border:1px solid #ddd;border-radius:5px;padding:1px 6px;font-size:11.5px;white-space:nowrap;box-shadow:0 1px 4px rgba(0,0,0,.12);z-index:2}"
       ".sgb th.ts{cursor:pointer;user-select:none}.sgb th.ts:hover{color:#1a5fb4}.sgb th.ts i{font-style:normal;font-size:10px;opacity:.45;margin-left:1px}.sgb th.ts.dn i,.sgb th.ts.up i{opacity:1;color:#c25e00}.sgb th.ss{cursor:pointer;user-select:none}.sgb th.ss:hover{color:#1a5fb4}.sgb th.ss i{font-style:normal;font-size:10px;color:#aaa;margin-left:2px}.sgb th.ss.up i,.sgb th.ss.dn i{color:#1a5fb4}"
       ".sgnb{margin-left:10px;border:1.5px solid #c0392b;color:#c0392b;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-size:13px;font-weight:700;cursor:pointer;vertical-align:2px}.sgnb.on{background:#c0392b;color:#fff}"
       ".sgnk{display:none;border:1px solid #f0c8c8;border-radius:8px;padding:8px 10px;margin:6px 0 10px;background:#fffafa}.sgnk.on{display:block}"
       ".sgb .sm{font-size:12px;color:var(--mut,#777)}.sgbuy{display:inline-block;margin-left:4px;padding:1px 8px;border-radius:999px;background:#e60000;color:#fff!important;font-size:11.5px;font-weight:800;cursor:help;white-space:nowrap;animation:sgbb 1.6s ease-in-out infinite}@keyframes sgbb{50%{box-shadow:0 0 0 4px rgba(230,0,0,.22)}}"
       # 橫向捲動:股名、產業名固定在左邊;展開的明細固定佔滿看得到的寬度
       ".sgt{container-type:inline-size}.sgdd{position:sticky;left:6px;width:calc(100cqw - 12px)}.sgdd>div{min-width:0!important}.sgdd>div:last-child{flex-grow:1.7}@container (max-width:640px){.sgdd>div{flex-basis:100%!important}}"
       ".sgsw{overflow-x:auto;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch;padding-bottom:3px;scrollbar-width:auto}.sgsw::-webkit-scrollbar{height:12px}.sgsw::-webkit-scrollbar-track{background:#e9edf4;border-radius:6px}.sgsw::-webkit-scrollbar-thumb{background:#9db3d6;border-radius:6px;border:2px solid #e9edf4}"
       ".sgb table.sgfx{width:max-content;min-width:100%!important;border-collapse:separate;border-spacing:0}.sgfx th,.sgfx td{white-space:nowrap!important}.sgfx tr>:first-child{position:sticky;left:0;z-index:2;background:#fafbfd;box-shadow:3px 0 4px -2px rgba(0,0,0,.18);white-space:normal!important;min-width:104px;max-width:150px}.sgfx tr.sg33>:first-child{background:#fffbe6}"
       ".sgtb tr.sgr>td:first-child,.sgtb>tbody>tr:first-child>th:first-child{position:sticky;left:0;z-index:3;background:var(--bg,#fff);box-shadow:3px 0 4px -2px rgba(0,0,0,.15)}.sgb tr.sgr:hover>td:first-child{background:#f6f8fb}@container (max-width:640px){.sgtb tr.sgr>td:first-child{white-space:normal;min-width:104px}}"
       ".sgbar{display:inline-block;height:8px;border-radius:4px;background:#e67e22;vertical-align:middle}</style>")


def pb_box():
    """熱度 × 狀態怎麼搭配:說明 + 回測表(預設收起來)"""
    R = [("全部族群隨便買", "+1.7%", "54%", "1.2", "42%", "−11.4%", "+3.6%"), ("熱度 &lt; 40", "+1.0%", "52%", "1.1", "39%", "−11.9%", "+2.2%"),
         ("🔥 資金流入+熱度 ≥ 80(追最熱)", "+1.7%", "53%", "1.3", "42%", "−12.0%", "+3.7%"), ("↗ 轉強+熱度 ≥ 60", "+2.0%", "57%", "1.2", "43%", "−11.5%", "+4.5%"),
         ("↘ 轉弱+熱度 ≥ 60", "+5.7%", "66%", "1.6", "55%", "−11.0%", "+8.7%"), ("<b>💡 回檔布局:↘ 轉弱滿 10 天+熱度 ≥ 40</b>", "<b>+8.1%</b>", "<b>69%</b>", "<b>1.7</b>", "<b>57%</b>", "<b>−8.7%</b>", "<b>+11.4%</b>(賺賠比 3.0)")]
    tr = "".join("<tr>" + "".join(f"<td style='white-space:normal;min-width:110px'>{v}</td>" if i == 0 else f"<td>{v}</td>" for i, v in enumerate(r)) + "</tr>" for r in R)
    return ("<details class=fvbx><summary>📖 熱度 × 狀態怎麼搭配・回測表 ▾</summary>"
            "<div><b>結論</b>:熱度只用來<b>排除弱的</b>(&lt; 40 最差,40 以上差不多),不是越高越好;"
            "<b>強勢族群在拉回</b>(↘ 轉弱已連續 10 天、熱度仍 ≥ 40)期望值最高,表上標 <span class=sgpb>💡 回檔布局</span>;"
            "<b>不要追最熱的</b>(🔥+熱度 ≥ 80 和隨便買差不多,和「⚠ 過熱」結論一致)。<b>回檔布局抱 90 個交易日最好</b>(平均 +10.4%、勝率 72%、賺賠比 2.51,扣成本),看上面「回檔布局・進場迄今」。</div>"
            "<div class=fvw><table><tr><th style='white-space:normal'>怎麼買</th><th>60 日<br>平均</th><th>勝率</th><th>60 日<br>賺賠比</th><th>贏大盤</th><th>最差一成</th><th>120 日<br>平均</th></tr>" + tr + "</table></div>"
            "<div>回測 2011~2026:訊號隔天收盤,買族群內成交量夠的股票各一份;回檔布局只算轉弱滿第 10 天那一次(110 次、24 個產業),扣成本 0.47% 後 60 日仍 +7.6%。"
            "一年約 7 次、樣本少;前後兩段(2011~18、2019~26)都賺,但後段較好;實際只買幾檔結果會更分散;只含現在還在交易的股票,結果偏好。"
            "「💡 轉弱布局」(轉弱 9 天+成交佔比前 20%)是同一個道理。歷史統計/回測,不是投資建議。</div></details>")


TRACK = "data/sg_track.json"      # 6/6 持有中成立的族群進場日 {產業: 日期}


def flow_mark(df, idx, paused, track=None):
    """強+錢進來:60 日相對強度、佔比 20 日增減都在前 20%;最弱 20% = 避開。
    6/6 持有中才進場,進場後抱滿 120 個交易日或 6/6 出場就賣 → 每列 (代碼, 排序值, 文字, 說明, 底色, 字色)"""
    a, b = df.rs60.rank(pct=True), df.rsh20.rank(pct=True); ok = (a >= .8) & (b >= .8); bad = a <= .2; today = f"{idx[-1]:%Y-%m-%d}"
    if track is None:
        try: track = json.load(open(TRACK, encoding="utf-8"))
        except Exception: track = {}
    D = [f"{x:%Y-%m-%d}" for x in idx]; age = lambda d: sum(x > d for x in D)
    if paused: track = {}
    else:
        track = {k: v for k, v in track.items() if age(v) <= 125}
        for k, v in df.s.items():
            if ok[k] and v not in track: track[v] = today
    out = []
    for k, r in df.iterrows():
        why = f"60 日相對強度第 {int(df.rs60.rank(ascending=False)[k])} 名、佔比增減第 {int(df.rsh20.rank(ascending=False)[k])} 名(共 {len(df)} 個族群)"
        n = age(track[r.s]) if r.s in track else None
        if paused and ok[k]: z = ("w", 4, "⏸ 等 6/6", why + "。強 + 錢進來,但 6/6 出場中先不買;等 6/6 買回後還符合再進場", "#eef0f3", "#555")
        elif n is not None and n >= 120: z = ("s", 5, "🔵 滿 120 天・賣", f"{track[r.s]} 進場,已滿 120 個交易日", "#1a5fb4", "#fff")
        elif n is not None and n <= 5: z = ("b", 6, "🔴 可進場" + ("・今天" if n == 0 else f"・第 {n + 1} 天"), why + "。強 + 錢進來,而且 6/6 持有中。抱滿 120 個交易日或 6/6 出場就賣", "#e60000", "#fff")
        elif n is not None: z = ("h", 3, f"抱 {n}/120 天", f"{track[r.s]} 進場;抱滿 120 個交易日或 6/6 出場就賣。中途轉弱不用急著賣", "#fff0dd", "#b35300")
        elif bad[k]: z = ("x", 1, "避開", why + "。60 日相對強度最弱的 20%:回測比大盤少 5.6%", "#e8f1fb", "#1a5fb4")
        else: z = ("-", 2, "", why, "", "")
        out.append(z)
    return out, track


def flow_box(paused):
    R = [("<b>強 + 錢進來</b>(6/6 持有中)", "258", "<b>+7.4%</b>", "62%", "<b>2.57</b>", "−8.5%", "−2.6%", "+2.7% / +12.0%"), ("只看強", "374", "+5.8%", "59%", "2.17", "−9.3%", "−3.4%", "+1.9% / +9.7%"),
         ("隨便買", "507", "+5.7%", "60%", "2.25", "−7.6%", "−3.4%", "+2.2% / +9.5%"), ("買最弱的 20%", "332", "+3.6%", "54%", "1.84", "−9.3%", "<b>−5.6%</b>", "+0.9% / +6.3%")]
    return ("<details class=fvbx><summary>📖 進出場怎麼看・回測表 ▾</summary><div><b>進場</b>(三個都要):6/6 持有中 + 60 日相對強度前 20% + 成交佔比 20 日增減前 20%。<b>出場</b>:6/6 出場,或抱滿 120 個交易日。"
            "<br><b>只能挑族群,平均贏不了大盤</b>;20 日相對強度一轉負就賣反而更差(平均 −0.1%)。</div><div class=fvw><table><tr><th>進場方式</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>比大盤</th><th>2018 前 / 2019 起</th></tr>"
            + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in r) + "</tr>" for r in R)
            + "</table></div><div>回測 2010~2026、28 個族群:隔天收盤買族群內成交夠的股票各一份,扣成本 0.47%。試過多種組合後挑出來的,實際可能較差;只含現在還在交易的股票,結果偏好。歷史統計/回測,不是投資建議。</div></details>")


def page_html(tx=None, paused=True, track=None):
    global CBN
    try:
        import cycboard; CBN = cycboard.counts(json.load(open("data/stk/industry.json", encoding="utf-8")))
    except Exception as e:
        print("族群熱度:營收翻正檔數失敗", e); CBN = {}
    A = nkcard.load(years=4)                                   # 裸K 條件要 120 週資料
    try: nkcard.signals(A)
    except Exception as e: print("族群熱度:裸K 條件失敗", e)
    P = nkcard.PARTS
    try: ind = nkcard.industries()
    except Exception as e: print("產業別失敗", e); ind = {}
    names = json.load(open(f"{nkcard.DIR}/names.json", encoding="utf-8")) if os.path.exists(f"{nkcard.DIR}/names.json") else {}
    df, hist, idx = compute(A, ind, tx)
    FV = fvlamp.get()                                          # 個股估值燈(4 年股價,整個 build 共用)
    IV = fvlamp.industries(A, {c: _ind(c, ind) for c in A["c"].columns})   # 產業估值燈(產業指數)
    cap = nkcard.capital()
    def nk(code):
        """個股是否符合裸K A:今日訊號 / 近 20 日訊號 / 三條件符合幾項"""
        try:
            f = P["f"][code]; d = f.index
            if bool(f.iloc[-1]): return "<b style='color:#c0392b'>🎯 今日訊號</b>"
            hit = d[-20:][f.iloc[-20:].to_numpy()]
            if len(hit): return f"<span style='color:#c25e00;font-weight:700'>✔ 訊號 {hit[-1]:%m/%d}</span>"
            ok = [("120週新高", bool(P["c1"][code].iloc[-1])), ("60日新高", bool(P["c2"][code].iloc[-1])), ("量縮", bool(P["c3"][code].iloc[-1]))]
            n = sum(v for _, v in ok); miss = "、".join(k for k, v in ok if not v)
            if not bool(P["U"][code].iloc[-1]): return "<span class=sm title='上市未滿一年或流動性不足'>不在範圍</span>"
            tip = "・".join(f"{k}{'✔' if v else '✘'}" for k, v in ok)
            return f"<span class=sm title='{tip}'>{n}/3" + (f"・差{miss}" if n >= 2 else "") + "</span>"
        except Exception:
            return ""
    def nk3(code):
        """裸K A 三條件今天都成立(3/3)"""
        try:
            return bool(P["U"][code].iloc[-1]) and all(bool(P[q][code].iloc[-1]) for q in ("c1", "c2", "c3"))
        except Exception:
            return False
    if df.empty: return "", ""
    pc = lambda v, d=1, suf="%": f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else 'inherit'}'>{v:+.{d}f}{suf}</span>"
    # 💡 回檔布局:狀態 ↘ 轉弱已連續 ≥10 天、熱度仍 ≥40(強勢族群在拉回)
    #   回測 2011~2026(隔天收盤買族群內流動性夠的股票等權,轉弱滿第 10 天進場,110 次):60 日 +8.1%、勝率 69%、贏大盤 57%、最差一成 −8.7%
    df["pb"] = (df.tag.str.startswith("↘")) & (df.days >= 10) & (df.score >= 40)
    PBT = ("💡 回檔布局:狀態「↘ 轉弱」已連續 10 天以上,但熱度仍 ≥ 40(強勢族群在拉回)。&#10;"
           "回測 2011~2026(轉弱滿第 10 天隔天收盤,買族群內成交夠的股票各一份,110 次):&#10;"
           "60 日平均 +8.1%、勝率 69%、賺賠比 1.7、贏大盤 57%、最差一成 −8.7%;120 日 +11.4%(賺賠比 3.0)。&#10;"
           "對照:隨便買族群 60 日 +1.7%、54%、贏大盤 42%;追 🔥+熱度≥80 只有 +1.7%、贏大盤 42%。&#10;一年約 7 次,樣本少;歷史統計,不是投資建議")
    try:
        MK, TK = flow_mark(df, idx, paused, track)
        if track is None: json.dump(TK, open(TRACK, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception as e:
        print("族群熱度:進出場標記失敗", e); MK = [("-", 2, "", "", "", "")] * len(df)
    trs = ""
    for k, r in df.iterrows():
        mk_ = MK[k]
        tc = {"🔥": "#c0392b", "↗": "#e67e22", "❄": "#1a5fb4", "↘": "#2e9e5b"}.get(r.tag[:1], "var(--mut,#777)")
        _cb = CBN.get(r.s, 0)
        trs += (f"<tr class=sgr data-k={k}><td class=l><b>{r.s}</b><small class=sm> {r.n} 檔</small>"
                + (f" <a href='#' class=cbopen title='近 3 個月營收谷底翻正 {_cb} 檔,點開景氣循環看板' style='display:inline-block;padding:0 6px;border-radius:999px;background:#fff4e5;border:1px solid #f0a040;color:#c25e00;font-size:11px;font-weight:700;text-decoration:none'>♻ 營收翻正 {_cb}</a>" if _cb else "")
                + "</td>"
                f"<td class=l data-v={mk_[1]} title='{mk_[3]}'>" + (f"<span style='display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:800;white-space:nowrap;background:{mk_[4]};color:{mk_[5]}'>{mk_[2]}</span>" if mk_[2] else "") + "</td>"
                f"<td><span class=sgbar style='width:{max(r.score, 3) * 0.5:.0f}px'></span> {r.score:.0f}</td>"
                f"<td class=l style='color:{tc};font-weight:700'>{r.tag}<small style='font-weight:400;color:var(--mut,#888)' title='目前狀態已連續 {r.days} 個交易日'> {r.days if r.days < 250 else '250+'} 日</small>"
                + (f" <span title='今天相對強度創 120 日新高(近 30 天共 {r.nhs} 天),且族群 {r.nh:.0f}% 股票創新高\n回測(2011~2026,33 次):之後 120 日 78% 輸大盤、平均落後大盤 5.5%(60 日 66% 輸大盤);\n全族群一起創新高常是一波的尾段,不要追高' style='display:inline-block;padding:0 6px;border-radius:999px;background:#fdecea;border:1px solid #e74c3c;color:#c0392b;font-size:11px;font-weight:700;cursor:help'>⚠ 過熱</span>" if r.nhs >= 5 and r.nh > 70 else "")
                + (f" <span class=sgbuy title='💡 布局訊號 {r.bzd} 成立:轉弱連續 9 天、但成交佔比仍在近一年前 20%(目前第 {100 - r.bpr:.0f}% 高)。\n錢還在、價格先休息。\n回測 2011~2026(82 筆):抱滿 60 個交易日賣,平均 +6.3%、勝率 59%、賺賠比 1.91、贏大盤 3.0%;\n等站上 5 日線再買差不多,等 20/60 日線反而少賺。進場迄今和賣出日看上面的「轉弱布局・進場迄今」。\n歷史統計,不是投資建議'>💡 轉弱布局 {r.bzd}{'' if r.bz == 0 else f'・{r.bz} 日前'}</span><!--bz:{r.s}-->" if r.bz >= 0 else "")
                + (f" <span class=sgpb title='{PBT}'>💡 回檔布局・轉弱第 {r.days} 天</span><!--pb:{r.s}-->" if r.pb else "")
                + "</td>" + fvlamp.itd(IV.get(r.s)) +
                f"<td>{r.share:.1f}%</td><td>{pc(r.dsh20, 1, '')}</td><td>{pc(r.rsh20, 0)}</td>"
                f"<td>{pc(r.rs20)}</td><td>{pc(r.rs60)}</td><td>{r.nh:.0f}%</td><td>{r.br:.0f}%</td><td>{pc(r.d5)}</td></tr>")
        h = hist.get(r.s, {})
        tops = "".join(f"<tr{' class=sg33 title=\'裸K 三條件都成立(3/3)\'' if nk3(t['code']) else ''}><td class=l><a href='https://tw.stock.yahoo.com/quote/{t['code'][1:]}' target=_blank rel=noopener>{t['code'][1:]}</a> {names.get(t['code'], '')}{goodbad.tag(t['code'])}"
                       f"{' <b style=\"color:#c0392b\">新高</b>' if t['nh'] else ''}</td>{fvlamp.pxd(t['close'], t['code'])}{fvlamp.td(FV.get(t['code']))}{exdiv.tds(t['code'])}<td>{pc(t['r5'])}</td><td>{pc(t['r20'])}</td><td data-v='{t.get("dh", 0):.2f}' style='color:{"#c0392b" if t.get("dh", -99) > -0.05 else "#2e7d32" if t.get("dh", 0) > -10 else "#1a5fb4" if t.get("dh", 0) > -30 else "#666"};font-weight:700'>{"新高" if t.get("dh", -99) > -0.05 else f"{t.get('dh', 0):.1f}%"}</td><td>{t['amt']:.1f}</td><td>{'' if cap.get(t['code']) is None else f"{cap[t['code']]:,.1f}"}</td><td class=l>{nk(t['code'])}</td></tr>"
                       for t in r.top)
        trs += (f"<tr class=sgd data-k={k}><td colspan=13><div class=sgdd>"
                f"<div><div class=sm>成交金額佔全市場 %(20 日平均,近 120 日)</div>{_line(h.get('share', []), h.get('d', []), '%', col='#e67e22')}"
                f"<div class=sm style='margin-top:4px'>相對強度(產業 20 日漲幅中位數 − 加權,近 120 日)<span style='color:#00c853;font-weight:700'> ● 創 120 日新高</span></div>{_line(h.get('rs', []), h.get('d', []), ' 百分點', col='#1a5fb4', zero=True, marks=h.get('rsnh'))}</div>"
                f"<div><div class=sgsw><table class='sgst sgfx' style='min-width:0'><tr><th class='l ts'>20 日漲幅前幾名<i>⇅</i></th><th class=ts>收盤<i>⇅</i><br><small>今日</small></th><th class=ts title='{fvlamp.TIP_STOCK}'>估值燈<i>⇅</i></th>{exdiv.ths('title', 'ts', '<i>⇅</i>')}<th class=ts>5 日<i>⇅</i></th><th class='ts dn'>20 日<i>▼</i></th><th class=ts title='現在收盤距離近一年(250 個交易日)最高收盤的跌幅;還原權值'>距一年高<i>⇅</i></th><th class=ts>日均額<i>⇅</i><br><small>億</small></th><th class=ts>股本<i>⇅</i><br><small>億</small></th><th class='l ts'>裸K<i>⇅</i><br><small>A 量縮突破</small></th></tr>{tops}</table></div></div>"
                f"</div></td></tr>")
    hot = [r.s for _, r in df.iterrows() if r.tag.startswith("🔥")][:3]
    # ---- 裸K 標的匯總:今日訊號、近 20 日訊號、三條件差一項 ----
    nkp = ""; nkn = nk0 = 0
    try:
        C_, raw_ = A["c"], A["raw"]; a20 = A["amt"].rolling(20, min_periods=10).mean()
        r5_ = C_.iloc[-1] / C_.iloc[-6] - 1; r20_ = C_.iloc[-1] / C_.iloc[-21] - 1
        sinfo = {r.s: r for _, r in df.iterrows()}
        lst = []
        for code in C_.columns:
            sname = _ind(code, ind)
            if not (bool(P["U"][code].iloc[-1]) and bool(P["c1"][code].iloc[-1]) and bool(P["c2"][code].iloc[-1]) and bool(P["c3"][code].iloc[-1])):
                continue                                             # 只列今天三條件都成立(3/3)
            f = P["f"][code]; d_ = f.index
            hit = d_[-20:][f.iloc[-20:].to_numpy()]
            if bool(f.iloc[-1]): pri, st_ = 0, "<b style='color:#c0392b'>🎯 今日訊號</b>"
            elif len(hit): pri, st_ = 1, f"<span style='color:#c25e00;font-weight:700'>3/3・訊號 {hit[-1]:%m/%d}</span>"
            else: pri, st_ = 1, "<span style='color:#c25e00;font-weight:700'>3/3</span>"
            si = sinfo.get(sname)
            lst.append((pri, -(si.score if si is not None else -1), -float(a20[code].iloc[-1] or 0), code, sname, si, st_))
        lst.sort()
        tr_ = ""
        for pri, _, _, code, sname, si, st_ in lst:
            _hx = P["f"][code].to_numpy().nonzero()[0]; _sx_ = int(_hx[-1]) if len(_hx) else -1          # 最近一次訊號在第幾列
            tg = si.tag if si is not None else ""
            tc = {"🔥": "#c0392b", "↗": "#e67e22", "❄": "#1a5fb4", "↘": "#2e9e5b"}.get(tg[:1], "var(--mut,#777)")
            tr_ += (f"<tr><td class=l>{st_}</td><td class=l><a href='https://tw.stock.yahoo.com/quote/{code[1:]}' target=_blank rel=noopener>{code[1:]}</a> {names.get(code, '')}{goodbad.tag(code)}</td>"
                    f"<td class=l>{sname or '—'}</td><td class=l style='color:{tc}'>{tg}{'' if si is None else f' <small class=sm>熱度 {si.score:.0f}</small>'}</td>"
                    f"{fvlamp.pxd(float(raw_[code].iloc[-1]), code)}{fvlamp.since_td(A, code, _sx_)}{fvlamp.td(FV.get(code))}{exdiv.tds(code)}<td>{pc(float(r5_[code]) * 100)}</td><td>{pc(float(r20_[code]) * 100)}</td>"
                    f"<td>{float(a20[code].iloc[-1]) / 1e8:.1f}</td><td>{'' if cap.get(code) is None else f'{cap[code]:,.1f}'}</td></tr>")
        n0 = sum(1 for x in lst if x[0] == 0)
        nkn, nk0 = len(lst), n0
        nkp = (f"<div class=sgnk id=sgnk><div class=sm style='margin-bottom:4px'>今天三條件(120 週新高、60 日新高、量縮)都成立 <b>{len(lst)}</b> 檔,其中今日新訊號 <b>{n0}</b> 檔"
               "(新訊號在前,再依族群熱度、成交金額排序;同一檔 20 天內只算第一次訊號,所以已出過訊號的標「3/3・訊號 MM/DD」;K 線和回測見標頭「🎯 裸K選股」)</div>" + exitwatch.panel("nk") +
               "<div class=sgt><table class=sgst><tr><th class='l ts'>裸K 狀態<i>⇅</i></th><th class='l ts'>股票<i>⇅</i></th><th class='l ts'>產業<i>⇅</i></th><th class='l ts'>族群狀態<i>⇅</i></th><th class=ts>收盤<i>⇅</i><br><small>今日</small></th><th class=ts title='" + fvlamp.SINCE_TIP + "'>買進迄今<i>⇅</i><br><small>績效</small></th><th class=ts title='" + fvlamp.TIP_STOCK + "'>估值燈<i>⇅</i></th>" + exdiv.ths('title', 'ts', '<i>⇅</i>') + "<th class=ts>5 日<i>⇅</i></th><th class=ts>20 日<i>⇅</i></th>"
               "<th class=ts>日均額<i>⇅</i><br><small>億</small></th><th class=ts>股本<i>⇅</i><br><small>億</small></th></tr>"
               + (tr_ or "<tr><td colspan=14 class=l>今天沒有三條件都成立的股票</td></tr>") + "</table></div></div>")
    except Exception as e:
        print("族群熱度:裸K 匯總失敗", e)
    try: BZT = bz_track(df, A, tx); bzp = exitwatch.CSS + bz_html(BZT)
    except Exception as e: print("轉弱布局績效失敗", e); BZT, bzp = [], ""
    try: PBL = bz_track(df, A, tx, "pbl", PB_H); bzp += bz_html(PBL, True)
    except Exception as e: print("回檔布局績效失敗", e); PBL = []
    nkbtn = (f"<button type=button class=sgnb id=sgnb title='今天三條件都成立(3/3)的裸K(A 量縮突破)股票,依族群熱度排序'>🎯 裸K標的匯總 <b>{nkn}</b> 檔" + (f"<small>(今日 {nk0})</small>" if nk0 else "") + "</button>" if nkp else "")
    body = (f"<div class=sgm id=sgm><div class=sgb><button class=sgx>✕</button><h3>🔥 族群熱度・資金流向{nkbtn}<button type=button class=sgnb id=sgall title='一次展開或收合所有產業的走勢圖和成分股'>⊕ 全部展開</button></h3>"
            f"<div class=sm>資料日 {idx[-1]:%Y/%m/%d}・" + ("資金流入:" + "、".join(hot) if hot else "目前沒有明顯資金流入的族群") + "・點產業看走勢與成分股"
            + ("".join(f" <span class=sgbuy style='animation:none' title='轉弱 9 天 + 成交佔比仍在近一年前 20%;回測抱 60 日 +6.3%、勝率 59%、賺賠比 1.91'>💡 轉弱布局:{x}</span>" for x in df[df.bz >= 0].s) if "bz" in df else "")
            + "".join(f" <span class=sgpb style='animation:none' title='{PBT}'>💡 回檔布局:{x}</span>" for x in df[df.pb].s) + "</div>" + bzp + nkp + flow_box(paused) + pb_box() +
            fvlamp.box("ind") + "<div class=sgt><table class=sgtb><tr><th class=\"ss l\" data-c=0>產業<i>⇅</i></th><th class=\"ss l\" data-c=1 title='強 + 錢進來 = 60 日相對強度、佔比 20 日增減都在前 20%'>進出場<i>⇅</i></th><th class=\"ss\" data-c=2>熱度<i>⇅</i></th><th class=\"ss l\" data-c=3>狀態<i>⇅</i></th><th class=\"ss\" data-c=4 title='" + fvlamp.TIP_IND + "'>產業<br>估值燈<i>⇅</i></th><th class=\"ss\" data-c=5>成交佔比<i>⇅</i></th><th class=\"ss\" data-c=6>佔比<br>20 日變化<i>⇅</i></th><th class=\"ss\" data-c=7>佔比<br>20 日增減<i>⇅</i></th><th class=\"ss\" data-c=8>相對強度<br>20 日<i>⇅</i></th><th class=\"ss\" data-c=9>相對強度<br>60 日<i>⇅</i></th><th class=\"ss\" data-c=10>創新高<br>比例<i>⇅</i></th><th class=\"ss\" data-c=11>站上<br>月線<i>⇅</i></th><th class=\"ss\" data-c=12>5 日<br>相對漲跌<i>⇅</i></th></tr>" + trs + "</table></div>"
            "<div class=sm style='margin-top:6px'>成交佔比 = 產業成交金額 ÷ 全市場(20 日平均);佔比 20 日增減 = 和 20 日前相比多了幾成(資金流入的證據)。"
            + fvlamp.NOTE + "相對強度 = 產業內股票漲幅中位數 − 加權指數漲幅(百分點)。創新高比例 = 近 5 日曾創 60 日新高的股票比例;站上月線 = 收盤在 20 日線上的比例。"
            "熱度 = 佔比增減、相對強度、創新高比例、站上月線四項的排名平均(0~100)。"
            "🔥 資金流入 = 佔比增 10% 以上、強於大盤、7 成股票站上月線以上 6 成;❄ 資金流出 = 佔比減 10% 以上且弱於大盤。狀態後的「N 日」= 目前狀態已連續幾個交易日。⚠ 過熱 = 今天相對強度創 120 日新高、近 30 天已有 5 天以上新高,且創新高比例 > 70%(比較多種條件後最準的:回測 33 次,之後 120 日 78% 輸大盤、平均落後 5.5%,不要追高)。"
            "只算 20 日均成交 ≥ 2,000 萬、股價 ≥ 10 元的普通股;產業別來自證交所/櫃買。不是投資建議。</div></div></div>"
            "<script>(function(){var m=document.getElementById('sgm');if(!m)return;document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.sgopen');"
            "if(o){e.preventDefault();m.classList.add('on');return}var ab=e.target.closest&&e.target.closest('#sgall');if(ab){var op=!ab.classList.contains('on');m.querySelectorAll('tr.sgd').forEach(function(d){d.classList.toggle('on',op)});ab.classList.toggle('on',op);ab.textContent=op?'⊖ 全部收合':'⊕ 全部展開';return}var nb=e.target.closest&&e.target.closest('#sgnb');if(nb){var p=document.getElementById('sgnk');var on=p.classList.toggle('on');nb.classList.toggle('on',on);return}if(e.target.closest&&e.target.closest('.cbopen'))return;var r=e.target.closest&&e.target.closest('tr.sgr');"
            "if(r&&m.contains(r)){var d=m.querySelector('tr.sgd[data-k=\"'+r.dataset.k+'\"]');if(d)d.classList.toggle('on');return}"
            "if(e.target===m||e.target.classList.contains('sgx'))m.classList.remove('on')});"
            "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});"
            "m.addEventListener('click',function(e){var th=e.target.closest&&e.target.closest('table.sgst th.ts');if(!th)return;e.stopPropagation();var tb=th.closest('table'),hr=th.parentNode,c=[].indexOf.call(hr.cells,th),dn=!th.classList.contains('dn');hr.querySelectorAll('th.ts').forEach(function(h){h.classList.remove('up','dn');h.querySelector('i').textContent='⇅'});th.classList.add(dn?'dn':'up');th.querySelector('i').textContent=dn?'▼':'▲';var rs=[].slice.call(tb.rows).slice(1).filter(function(r){return r.cells.length===hr.cells.length});function key(r){if(r.cells[c].hasAttribute('data-v'))return parseFloat(r.cells[c].getAttribute('data-v'));var t=r.cells[c].textContent.trim();var m_=t.match(/[-−+]?\\d[\\d,]*(\\.\\d+)?/);if(m_&&(c>0||/^\\d/.test(t))&&!/^[\\u4e00-\\u9fff]/.test(t))return parseFloat(m_[0].replace(/,/g,'').replace('−','-'));return t}rs.sort(function(a,b){var x=key(a),y=key(b),nx=typeof x==='number',ny=typeof y==='number';var r=nx&&ny?x-y:nx?-1:ny?1:String(x).localeCompare(String(y),'zh-Hant');if(nx!==ny)return r;return dn?-r:r});var body=rs.length?rs[0].parentNode:null;rs.forEach(function(r){body.appendChild(r)})},true);"
            "m.addEventListener('click',function(e){var th=e.target.closest&&e.target.closest('th.ss');if(!th)return;var tb=th.closest('table'),c=+th.dataset.c,dn=!th.classList.contains('dn');"
            "tb.querySelectorAll('th.ss').forEach(function(h){h.classList.remove('up','dn');h.querySelector('i').textContent='⇅'});th.classList.add(dn?'dn':'up');th.querySelector('i').textContent=dn?'▼':'▲';"
            "var rs=[].slice.call(tb.querySelectorAll('tr.sgr'));function key(r){if(r.cells[c].hasAttribute('data-v'))return parseFloat(r.cells[c].getAttribute('data-v'));var t=r.cells[c].textContent.replace(/[,%+]/g,'').trim();var n=parseFloat(t.replace(/[^0-9.\\-]/g,''));return isNaN(n)||c===0||c===3?t:n}"
            "rs.sort(function(a,b){var x=key(a),y=key(b);var r=(typeof x==='number'&&typeof y==='number')?x-y:String(x).localeCompare(String(y),'zh-Hant');return dn?-r:r});"
            "var body=rs[0].parentNode;rs.forEach(function(r){var d=tb.querySelector('tr.sgd[data-k=\"'+r.dataset.k+'\"]');body.appendChild(r);if(d)body.appendChild(d)})});"
            "function dr(c,px){var D=c._d||(c._d=JSON.parse(c.dataset.v)),sv=c.querySelector('svg'),r=sv.getBoundingClientRect();"
            "var i=Math.max(0,Math.min(D.v.length-1,Math.round(px*(D.v.length-1))));if(D.v[i]===null){out(c);return}"
            "var x=i*(D.W-4)/(D.v.length-1)+2,ln=c.querySelector('.sgcx'),dt=c.querySelector('.sgcd');ln.setAttribute('x1',x);ln.setAttribute('x2',x);ln.style.display='';dt.setAttribute('cx',x);dt.setAttribute('cy',D.y[i]);dt.style.display='';"
            "var tp=c.querySelector('.sgtp');tp.textContent=D.d[i]+'  '+(D.v[i]>0&&D.u!=='%'?'+':'')+D.v[i]+D.u;tp.style.display='block';var lx=x/D.W*r.width,ly=D.y[i]/D.H*r.height;"
            "tp.style.top=(ly<r.height/2?(r.height-22):2)+'px';if(lx>r.width/2){tp.style.left='';tp.style.right=(r.width-lx+8)+'px'}else{tp.style.right='';tp.style.left=(lx+8)+'px'}}"
            "function grp(c){var g=c.parentNode;return g?g.querySelectorAll('.sgch'):[c]}"
            "function hv(ev){var c=ev.target.closest&&ev.target.closest('.sgch');if(!c)return;var r=c.querySelector('svg').getBoundingClientRect();"
            "var px=((ev.touches?ev.touches[0].clientX:ev.clientX)-r.left)/r.width;px=Math.max(0,Math.min(1,px));Array.prototype.forEach.call(grp(c),function(k){dr(k,px)})}"
            "function out(c){['.sgtp','.sgcx','.sgcd'].forEach(function(q){var z=c.querySelector(q);if(z)z.style.display='none'})}"
            "m.addEventListener('mousemove',hv);m.addEventListener('touchmove',hv,{passive:true});m.addEventListener('mouseout',function(ev){var c=ev.target.closest&&ev.target.closest('.sgch');if(c&&!c.contains(ev.relatedTarget)&&!(ev.relatedTarget&&ev.relatedTarget.closest&&ev.relatedTarget.closest('.sgch')&&ev.relatedTarget.closest('.sgch').parentNode===c.parentNode))Array.prototype.forEach.call(grp(c),out)})})();</script>")
    _bz = list(df[df.bz >= 0].s) if (len(df) and "bz" in df) else []
    for tg_, d in [("bz", d) for d in sorted(BZT, key=lambda d: d["sig"], reverse=True)] + [("pb", d) for d in sorted(PBL, key=lambda d: d["sig"], reverse=True)]:                                                        # 產業列的「轉弱布局」後面直接接績效和賣出日
        if d["ret"] is not None and d["left"] > 0:
            body = body.replace(f"<!--{tg_}:{d['s']}-->", f" <small style='white-space:nowrap'>迄今 <b style='color:{'#c0392b' if d['ret'] > 0 else '#2e9e5b'}'>{d['ret'] * 100:+.1f}%</b>・約 {d['x']:%m/%d} 賣</small>")
    chip = ("<a href='#' class=sgopen style='padding:7px 12px;border-radius:999px;background:#fff3e6;color:#c25e00;font-size:13px;font-weight:600;text-decoration:none' "
            f"title='族群熱度:各產業成交佔比變化、相對強度、創新高比例" + (f"\n💡 轉弱布局:{'、'.join(_bz)}(轉弱 9 天 + 成交佔比仍在近一年前 20%;回測抱 60 日 +6.3%、勝率 59%、賺賠比 1.91)" if _bz else "") + "'>🔥 族群" + (f" {hot[0]}" if hot else "")
            + (f" <span style='display:inline-block;margin-left:6px;padding:0 8px;border-radius:999px;background:#e60000;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px'>💡 轉弱布局 {'、'.join(f"{a_} {b_}" for a_, b_ in zip(_bz, df[df.bz >= 0].bzd))}</span>" if _bz else "")
            + (lambda D: f" <span style='display:inline-block;margin-left:6px;padding:0 8px;border-radius:999px;background:#222;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px'>🚨 滿 60 天賣 {'、'.join(D)}</span>" if D else "")([d["s"] for d in BZT if d["left"] == 0])
            + (lambda D: f" <span style='display:inline-block;margin-left:6px;padding:0 8px;border-radius:999px;background:#222;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px'>🚨 滿 90 天賣 {'、'.join(D)}</span>" if D else "")([d["s"] for d in PBL if d["left"] == 0])
            + (f" <span style='display:inline-block;margin-left:6px;padding:0 8px;border-radius:999px;background:#1a5fb4;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px' title='轉弱滿 10 天、熱度仍 ≥ 40;回測抱 90 日 +10.4%、勝率 72%、賺賠比 2.51'>💡 回檔布局 {'、'.join(df[df.pb].s)}</span>" if df.pb.any() else "")
            + ((lambda B, S: (fvlamp.buy_badge("🔔 可進場 " + "、".join(B), "強 + 錢進來、6/6 持有中;抱滿 120 個交易日或 6/6 出場就賣") if B else "") + (fvlamp.buy_badge("🔵 滿 120 天賣 " + "、".join(S), "進場已滿 120 個交易日") if S else ""))
               ([x for x, z in zip(df.s, MK) if z[0] == "b"], [x for x, z in zip(df.s, MK) if z[0] == "s"])) + "</a>")
    return chip, CSS + fvlamp.CSS + body


if __name__ == "__main__":
    tx = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).set_index("Date")["Close"]
    c, h = page_html(tx)
    open("/tmp/sg.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + c + h + "<script>document.getElementById('sgm').classList.add('on')</script></body></html>")
    print(c)
