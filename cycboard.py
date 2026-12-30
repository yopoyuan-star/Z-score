"""景氣循環看板:① 產業勝算表(營收年增率谷底翻正後的歷史表現)② 最新營收翻正名單 ③ 重點產業 營收年增率 vs 股價
資料:data/rev.csv.gz(月營收)、data/stk(股價)、data/stk/industry.json
訊號:3 個月平均營收年增率由負轉正、翻正前已連續 3 個月變好,且近 12 個月曾 ≤ −20%(營收公布後次月 11 日起才算數)
"""
import json, os
import html as _h
import numpy as np
import pandas as pd
import goodbad

# 2026-12 回測(2011/6~2026/12):訊號隔天開盤買、持有 120 天、扣 0.47% 成本;只算 20 日均成交 ≥2,000 萬、股價 ≥10 元
# 欄位:產業、筆數、60 日、120 日、勝率、中位數、同產業基準 120 日、基準勝率
WIN = [('航運', 33, 21.5, 17.4, 72.7, 16.4, 5.3, 45.6), ('鋼鐵', 21, 19.3, 20.4, 66.7, 7.7, 2.5, 45.1), ('塑膠', 26, 7.8, 13.3, 69.2, 11.8, 1.5, 41.7), ('化學', 17, 14.3, 20.1, 70.6, 5.1, 4.9, 47.0), ('橡膠', 11, 6.0, 10.4, 63.6, 10.3, 1.1, 43.8), ('通信網路', 95, 9.4, 24.4, 53.7, 2.8, 5.9, 49.5), ('其他', 28, 15.6, 28.1, 57.1, 2.3, 2.7, 47.8), ('電子通路', 20, 6.5, 15.4, 55.0, 1.7, 5.6, 53.8), ('建材營造', 34, 3.5, 8.5, 55.9, 3.2, 1.0, 46.4), ('電腦週邊', 90, 7.3, 15.0, 60.0, 6.2, 7.6, 51.9), ('電機機械', 47, 1.5, 13.0, 51.1, 0.3, 7.1, 48.4), ('紡織', 21, 4.0, 6.7, 57.1, 1.1, 0.9, 44.0), ('電子零組件', 137, 7.8, 13.5, 54.7, 2.9, 9.5, 51.6), ('其他電子', 57, 5.4, 11.1, 54.4, 7.0, 7.9, 52.2), ('金融保險', 16, 4.2, 9.4, 68.8, 9.2, 6.9, 67.4), ('光電', 124, 2.5, 4.4, 53.2, 1.5, 2.4, 41.2), ('半導體', 203, 6.2, 12.5, 56.2, 4.9, 11.0, 53.4), ('資訊服務', 13, 2.2, 2.9, 46.2, -1.9, 3.1, 48.6), ('綠能環保', 10, 11.1, -3.1, 40.0, -9.4, -1.0, 43.9), ('汽車', 24, 3.3, -0.2, 33.3, -7.9, 3.3, 45.9), ('運動休閒', 12, 2.7, -4.2, 50.0, -0.5, 4.0, 50.3), ('生技醫療', 31, -5.0, -5.5, 32.3, -7.7, 1.1, 41.2)]
CYC = {"塑膠", "航運", "鋼鐵", "橡膠", "化學", "光電", "半導體", "電子零組件", "玻璃陶瓷", "造紙", "油電燃氣"}
MEM = ["2408", "2344", "2337", "3006", "5351", "3260", "4967", "2451", "8271", "8088", "8299", "6239"]    # 記憶體(DRAM/NAND)
GROUPS = [("塑膠", None), ("航運", None), ("鋼鐵", None), ("化學", None), ("記憶體", MEM)]
WINMAP = {r[0]: r for r in WIN}


def _rev():
    r = pd.read_csv("data/rev.csv.gz", dtype={"code": str}).dropna(subset=["rev"])
    r = r.sort_values(["code", "ym"]); g = r.groupby("code")
    r["y3m"] = g.yoy.transform(lambda s: s.rolling(3, min_periods=3).mean())
    r["lo6"] = g.y3m.transform(lambda s: s.rolling(12, min_periods=6).min())       # 近 12 個月最低(欄名沿用 lo6)
    up3 = (g.y3m.diff() > 0) & (g.y3m.shift(1) - g.y3m.shift(2) > 0) & (g.y3m.shift(2) - g.y3m.shift(3) > 0)
    r["sig"] = (r.y3m > 0) & (g.y3m.shift(1) <= 0) & up3 & (r.lo6 <= -20)
    return r


def signals(r=None, months=3):
    """最近 months 個月營收中符合翻正的(code → 最新一筆)"""
    r = _rev() if r is None else r
    yms = sorted(r.ym.unique())[-months:]
    s = r[r.sig & r.ym.isin(yms)].groupby("code").tail(1)
    return s


def counts(ind):
    """族群熱度用:各產業最近 3 個月營收翻正檔數"""
    try:
        s = signals()
        out = {}
        for c in s.code:
            k = ind.get(c, "")
            if k: out[k] = out.get(k, 0) + 1
        return out
    except Exception as e:
        print("景氣循環:翻正檔數失敗", e); return {}


def _grp_series(r, codes, C):
    """產業合計營收年增率(3 個月平均)與等權股價指數(月)"""
    s = r[r.code.isin(codes)].copy()
    s = s[s.rev_ly > 0]
    a = s.groupby("ym").agg(rev=("rev", "sum"), ly=("rev_ly", "sum"), n=("code", "size"))
    a = a[a.n >= max(2, int(len(codes) * 0.4))]
    y = (a.rev / a.ly - 1) * 100
    y3 = y.rolling(3, min_periods=3).mean()
    cc = [c for c in codes if c in C.columns]
    px = None
    if cc:
        mo = C[cc].resample("ME").last()
        ret = mo.pct_change().where(mo.notna() & mo.shift(1).notna())
        idx_ = (1 + ret.mean(axis=1).fillna(0)).cumprod() * 100
        idx_.index = idx_.index.strftime("%Y-%m")
        px = idx_
    return y, y3, px


def _entry_day(ym):
    """營收月 ym → 可進場日(次月 11 日)"""
    y_, m_ = map(int, ym.split("-")); y_, m_ = (y_ + 1, 1) if m_ == 12 else (y_, m_ + 1)
    return f"{y_}/{m_:02d}/11"


def _fstreak(cs, raw):
    """產業買賣超金額合計:外資 / 投信 / 三大法人 最近連續買超天數(用近 2 年籌碼檔)"""
    try:
        import glob
        fs = sorted(glob.glob("data/chip/2*.csv.gz"))[-2:]
        d = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "fi", "it", "dl"]) for f in fs])
        d = d[d.code.isin(cs)]; d["date"] = pd.to_datetime(d.date)
        P = {k: d.pivot_table(index="date", columns="code", values=k, aggfunc="sum") for k in ("fi", "it", "dl")}
        px = raw.reindex(index=P["fi"].index, columns=P["fi"].columns).ffill()
        V = {k: (P[k].reindex(columns=px.columns) * px).sum(axis=1, min_count=1) for k in P}
        V["all"] = V["fi"].fillna(0) + V["it"].fillna(0) + V["dl"].fillna(0)
        def run_(v):
            n = 0
            for x in v.dropna().values[::-1]:
                if x > 0: n += 1
                else: break
            return n
        return {"外資": run_(V["fi"]), "投信": run_(V["it"]), "三大法人": run_(V["all"])}, V["fi"].index[-1]
    except Exception as e:
        print("法人連買計算失敗", e); return None, None


def _chart(name, y, y3, px, W=660, H=210, fs=(None, None), start="2016-01", zid=None):
    yms = [m for m in y3.dropna().index if m >= start]
    if len(yms) < 12: return ""
    _a = y3.dropna(); MU, SD = float(_a.mean()), float(_a.std())      # 平均與標準差(2011 起全部資料)
    zs = (y3 - MU) / SD
    y_ = y.reindex(yms); y3_ = y3.reindex(yms)
    p_ = px.reindex(yms).ffill() if px is not None else None
    L, R, T, B = 40, 52, 10, 22
    n = len(yms); pw = W - L - R; ph = H - T - B
    x = lambda i: L + pw * (i + .5) / n
    lo, hi = min(-30.0, float(np.nanmin(y_.values))), max(30.0, float(np.nanmax(y_.values)))
    lo = max(lo, -80); hi = min(hi, 150)
    Y = lambda v: T + ph * (hi - min(max(v, lo), hi)) / (hi - lo)
    o = [f"<svg viewBox='0 0 {W} {H}' width='100%' class=cbsv data-n='{n}' data-l='{L}' data-w='{W}' data-pw='{pw}' style='display:block'>"]
    for v in (-50, -20, 0, 20, 50, 100):
        if lo <= v <= hi:
            o.append(f"<line x1='{L}' x2='{W - R}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='{'#999' if v == 0 else 'var(--line,#e5e5e5)'}' stroke-width='{1 if v == 0 else .6}' {'' if v == 0 else "stroke-dasharray='3 3'"}/>"
                     f"<text x='{L - 4}' y='{Y(v) + 3.5:.1f}' font-size='10' text-anchor='end' fill='#c25e00'>{v:+d}%</text>")
    for k_, col_ in ((-2, '#2e9e5b'), (-1, '#7fbf95'), (0, '#888'), (1, '#e3a36b'), (2, '#c0392b')):     # 平均 ±1σ ±2σ
        v_ = MU + k_ * SD
        if lo <= v_ <= hi:
            o.append(f"<line x1='{L}' x2='{W - R}' y1='{Y(v_):.1f}' y2='{Y(v_):.1f}' stroke='{col_}' stroke-width='.9' stroke-dasharray='{'6 3' if k_ else '2 2'}' opacity='.85'/>"
                     f"<text x='{L + 3}' y='{Y(v_) - 2:.1f}' font-size='9.5' fill='{col_}'>{'平均' if k_ == 0 else f'{k_:+d}σ'} {v_:+.0f}%</text>")
    bw = max(pw / n * .72, 1)
    for i, m in enumerate(yms):
        v = y_[m]
        if v != v: continue
        y0, y1 = (Y(v), Y(0)) if v > 0 else (Y(0), Y(v))
        o.append(f"<rect x='{x(i) - bw / 2:.1f}' y='{y0:.1f}' width='{bw:.1f}' height='{max(y1 - y0, .5):.1f}' fill='{'#f0a35e' if v > 0 else '#9cc9a8'}' opacity='.75'/>")
    pts = [f"{x(i):.1f},{Y(v):.1f}" for i, v in enumerate(y3_.values) if v == v]
    o.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='#c25e00' stroke-width='1.8'/>")
    if p_ is not None and p_.notna().sum() > 3:
        pv = p_.values.astype(float); plo, phi = np.nanmin(pv), np.nanmax(pv)
        lg = lambda v: np.log(v)
        PY = lambda v: T + ph * (lg(phi) - lg(v)) / (lg(phi) - lg(plo) or 1)
        o.append("<polyline points='" + " ".join(f"{x(i):.1f},{PY(v):.1f}" for i, v in enumerate(pv) if v == v)
                 + "' fill='none' stroke='#1a5fb4' stroke-width='1.8'/>")
        for k in range(3):
            v = plo * (phi / plo) ** (k / 2)
            o.append(f"<text x='{W - R + 4}' y='{PY(v) + 3.5:.1f}' font-size='10' fill='#1a5fb4'>{v:,.0f}</text>")
    # 翻正點:3 個月平均由負轉正,且之前 6 個月內曾 ≤ −10%(產業合計波動比個股小)
    for i in range(1, n):
        a, b = y3_.iloc[i - 1], y3_.iloc[i]
        win = y3_.iloc[max(0, i - 12):i]
        up3 = i >= 3 and all(y3_.iloc[i - k] > y3_.iloc[i - k - 1] for k in range(3))
        if a == a and b == b and a <= 0 < b and up3 and win.min() <= -10:
            o.append(f"<path d='M{x(i):.1f},{T + ph - 2:.1f} l-5,8 h10z' fill='#c0392b'><title>{yms[i]} 營收年增率翻正</title></path>"
                     f"<line x1='{x(i):.1f}' x2='{x(i):.1f}' y1='{T}' y2='{T + ph}' stroke='#c0392b' stroke-width='.7' stroke-dasharray='2 3' opacity='.6'/>")
    # ● = 曾跌到 −1σ 以下後,3 月平均年增率連續 3 個月上升(止跌回升確認)
    # ✔✔ = 連升 4 個月;強 = 連 2 個月 3 月平均年增率都上升 > 5 百分點(短線最強)
    zall = zs.dropna(); yall = y3.reindex(zall.index)
    touched = False; ups = 0; ok_m, ok4_m, str_m = set(), set(), set(); prev = None; t4 = tS = False; dl = []
    for m_, v_ in zall.items():
        yv = yall[m_]
        if v_ > 0: touched = t4 = tS = False
        if v_ <= -1: touched = t4 = tS = True; ups = 0; dl = []
        elif prev is not None and (touched or t4 or tS):
            ups = ups + 1 if v_ > prev else 0
            dl.append(yv - yprev)
            if touched and ups >= 3: ok_m.add(m_); touched = False
            if t4 and ups >= 4: ok4_m.add(m_); t4 = False
            if tS and len(dl) >= 2 and dl[-1] > 5 and dl[-2] > 5: str_m.add(m_); tS = False
        prev = v_; yprev = yv
    UPN = ups if (touched or t4) else None                           # 目前:已連升幾個月(還沒確認 4 個月時)
    for i, m_ in enumerate(yms):
        if m_ not in ok_m and m_ not in ok4_m and m_ not in str_m: continue
        if m_ in ok_m:
            ent = _entry_day(m_)
            o.append(f"<line x1='{x(i):.1f}' x2='{x(i):.1f}' y1='{T}' y2='{T + ph}' stroke='#2e9e5b' stroke-width='1' stroke-dasharray='4 3' opacity='.8'/>"
                     f"<circle cx='{x(i):.1f}' cy='{Y(y3_[m_]):.1f}' r='5' fill='#2e9e5b' stroke='#fff' stroke-width='1.5'/>"
                     f"<g><rect x='{x(i) - 13:.1f}' y='{T}' width='26' height='14' rx='3' fill='#2e9e5b'/><text x='{x(i):.1f}' y='{T + 10.5}' font-size='10' font-weight='700' text-anchor='middle' fill='#fff'>進場</text>"
                     f"<title>進場:{m_} 營收止跌、連升 3 個月(之前曾 ≤ −1σ),{ent} 營收公布後進場</title></g>")
        if m_ in ok4_m:
            o.append(f"<g><rect x='{x(i) - 13:.1f}' y='{T + 16}' width='26' height='14' rx='3' fill='#1e7a43'/><text x='{x(i):.1f}' y='{T + 26.5}' font-size='10' font-weight='700' text-anchor='middle' fill='#fff'>✔✔</text>"
                     f"<title>{m_} 連升 4 個月(更穩:250 日勝率 93%)</title></g><circle cx='{x(i):.1f}' cy='{Y(y3_[m_]):.1f}' r='3.5' fill='#1e7a43' stroke='#fff'/>")
        if m_ in str_m:
            o.append(f"<g><rect x='{x(i) - 10:.1f}' y='{T + 32}' width='20' height='14' rx='3' fill='#d35400'/><text x='{x(i):.1f}' y='{T + 42.5}' font-size='10' font-weight='700' text-anchor='middle' fill='#fff'>強</text>"
                     f"<title>{m_} 強勢回升:連 2 個月 3 月平均年增率都 +5 百分點以上(短線最強:120 日 +15.7%)</title></g>")
    yr_step = 1 if n > 150 and W >= 1000 else 2
    for i, m_ in enumerate(yms):
        if i > 0 and yms[i - 1][:4] != m_[:4] and int(m_[:4]) % yr_step == 0:
            o.append(f"<text x='{x(i):.1f}' y='{H - 6}' font-size='10' text-anchor='middle' fill='var(--mut,#888)'>{m_[:4]}</text>")
    o.append(f"<line class=cbx x1='0' x2='0' y1='{T}' y2='{T + ph}' stroke='#555' stroke-dasharray='3 3' visibility='hidden'/></svg>")
    lab = [f"<b>{m}</b> 單月年增 " + ("—" if y_[m] != y_[m] else f"{y_[m]:+.1f}%") + "・3 月平均 " + ("—" if y3_[m] != y3_[m] else f"<b style='color:#c25e00'>{y3_[m]:+.1f}%</b>")
           + ("" if zs.get(m, np.nan) != zs.get(m, np.nan) else f"({zs[m]:+.1f}σ)")
           + (f"・<b style='color:#2e9e5b'>● 進場({_entry_day(m)} 起)</b>" if m in ok_m else "")
           + ("・<b style='color:#1e7a43'>✔✔ 連升 4 月</b>" if m in ok4_m else "")
           + ("・<b style='color:#d35400'>強勢回升</b>" if m in str_m else "")
           + ("" if p_ is None or p_[m] != p_[m] else f"・股價指數 <b style='color:#1a5fb4'>{p_[m]:,.0f}</b>") for m in yms]
    last = lab[-1]
    # 狀態:≤ −1.5σ 低檔(搭配外資連買 5 天);≥ +2σ 過熱;從 +2σ 以上回落 = 留意
    zz = zs.dropna(); zn = float(zz.iloc[-1]); st = ""
    after2 = zz.iloc[-12:]
    fsn, fsd = fs
    fst = "" if not fsn else "・連買 " + " ".join(f"{k_} {v_}" + ("✔" if v_ >= 5 else "") for k_, v_ in fsn.items()) + " 天"
    last3 = list(zall.index[-3:])
    stg = "<span class=cbst style='background:#d35400'>強勢回升</span>" if any(m_ in str_m for m_ in last3) else ""
    if any(m_ in ok4_m for m_ in last3):
        st = f"<span class=cbst style='background:#1e7a43'>🟢 營收止跌、連升 4 個月 ✔✔({zn:+.1f}σ){fst}</span>" + stg
    elif any(m_ in ok_m for m_ in last3):
        st = f"<span class=cbst style='background:#2e9e5b'>🟢 營收止跌、連升 3 個月 ✔({zn:+.1f}σ){fst}</span>" + stg
    elif UPN is not None:
        st = f"<span class=cbst style='background:#5a9e6f'>營收曾 ≤ −1σ,止跌連升 {UPN}/3 個月({zn:+.1f}σ){fst}</span>" + stg
    elif zn <= -1.5:
        st = f"<span class=cbst style='background:#2e9e5b'>🟢 營收低檔 {zn:+.1f}σ{fst}</span>"
    elif zn >= 2:
        st = f"<span class=cbst style='background:#c0392b'>🔥 營收過熱 {zn:+.1f}σ(還在 +2σ 上,先別急著賣)</span>"
    elif (after2.iloc[:-1] >= 2).any() and zn < 2:
        st = f"<span class=cbst style='background:#d97706'>⚠ 從 +2σ 以上回落({zn:+.1f}σ),之後常輸大盤</span>"
    else:
        st = f"<span class=cbst style='background:#888'>目前 {zn:+.1f}σ</span>"
    zb = "" if zid is None else f"<button type=button class=cbzb data-z='{zid}' title='放大看(月營收 {y3.dropna().index[0][:4]} 年起全部資料)'>🔍 放大</button>"
    return (f"<div class=cbc><div class=cbh><b>{name} {st} {zb}</b><span>"
            f"<span style='color:#c25e00'>━ 營收年增率 3 月平均(長條 = 單月)</span> <span style='color:#1a5fb4'>━ 等權股價指數(右軸,對數)</span> <span style='color:#c0392b'>▲ 翻正</span> <span style='color:#2e9e5b'>● 進場=止跌連升 3 月</span> <span style='color:#1e7a43'>✔✔ 4 月</span> <span style='color:#d35400'>強=連 2 月 +5</span> <span style='color:#888'>┅ 平均 ±1σ ±2σ</span></span></div>"
            f"<div class=cbi>{last}</div><div class=cbw data-l=\"{_h.escape(json.dumps(lab, ensure_ascii=False))}\">" + "".join(o) + "</div></div>")


def page_html(paused=False, cyc_txt=""):
    import nkcard
    ind = json.load(open("data/stk/industry.json", encoding="utf-8"))
    names = nkcard.names() if hasattr(nkcard, "names") else {}
    try:
        names = json.load(open("data/stk/names.json", encoding="utf-8"))
    except Exception:
        pass
    r = _rev()
    A = nkcard.load(years=17)                                        # 股價抓到 2009 年起(月營收 2010 起),放大圖畫全部
    C, raw = A["c"], A["raw"]
    amt20 = A["amt"].rolling(20, min_periods=15).mean().iloc[-1]
    last = C.index[-1]
    try:
        f, _, _ = nkcard.signals(nkcard.load(years=4)); P = nkcard.PARTS
    except Exception:
        P = None
    # ② 最新翻正名單
    s = signals(r)
    rows = []
    for x in s.itertuples():
        c = x.code
        if c not in C.columns or C[c].iloc[-1] != C[c].iloc[-1]: continue
        small = not (amt20.get(c, 0) >= 2e7 and raw[c].iloc[-1] >= 10)
        k = ind.get(c, ""); w = WINMAP.get(k)
        r20 = C[c].iloc[-1] / C[c].iloc[-21] - 1; r60 = C[c].iloc[-1] / C[c].iloc[-61] - 1
        na = None; nt = ""
        if P is not None and c in P["U"].columns:
            u_ = int(P["U"][c].iloc[-1]); cc_ = [int(P[q][c].iloc[-1]) for q in ("c1", "c2", "c3")]
            na = u_ and sum(cc_)
            nt = ("① 創 120 週新高 " + ("✔" if cc_[0] else "✘") + "\n② 收盤創 60 日新高 " + ("✔" if cc_[1] else "✘")
                  + "\n③ 量縮(20 日均量 < 60 日均量×0.8) " + ("✔" if cc_[2] else "✘")
                  + ("" if u_ else "\n✘ 不在選股範圍(上市未滿 1 年、成交金額不足、股價 < 10 或資料異常),所以算 0/3"))
        ok_ = (not small) and bool(w) and w[4] >= 60 and bool(na) and na >= 1      # 買入規則:產業勝率 ≥60% + 裸K ≥1(+ 大盤 6/6 持有中)
        rows.append((-(w[4] if w else 0) - (100 if ok_ else 0), x.ym, c, k, w, x.yoy, x.y3m, x.lo6, float(raw[c].iloc[-1]), r20, r60, (na, nt), small))
    rows.sort(key=lambda t: (t[12], t[0], t[1]))
    pc = lambda v: "<td>—</td>" if v != v else f"<td style='color:{'#c0392b' if v > 0 else '#2e9e5b'}'>{v * 100:+.1f}%</td>"
    def _sd(ym):
        d_ = pd.Timestamp(_entry_day(ym)); n_ = int(((C.index > d_) & (C.index <= last)).sum())
        return f"{d_:%y/%m/%d}<br><small class=sm>{'今天' if n_ == 0 else str(n_) + ' 日前'}</small>"
    def _xd(ym):                                                     # 賣出訊號日 = 買進(訊號日隔天)後第 120 個交易日;未來日期用平日估算(不含國定假日)
        if paused:
            return "<span style='color:#999'>買進後<br><small class=sm>滿 120 個交易日</small></span>"
        d_ = pd.Timestamp(_entry_day(ym)); i_ = int(C.index.searchsorted(d_)); e_ = i_ + 1
        if e_ + 120 < len(C.index):
            return f"<span style='color:#888'>{C.index[e_ + 120]:%y/%m/%d}<br><small class=sm>已到期</small></span>"
        held = max(0, len(C.index) - 1 - e_); x_ = C.index[-1] + pd.offsets.BDay(120 - held)
        return f"約 {x_:%y/%m/%d}<br><small class=sm>還有 {120 - held} 個交易日</small>"
    _si = lambda ym: int(C.index.searchsorted(pd.Timestamp(_entry_day(ym))))          # 買入訊號日在第幾列
    _ok = lambda w, na, sm: (not sm) and bool(w) and w[4] >= 60 and bool(na[0]) and na[0] >= 1
    _tag = "<span class=cbst style='background:#999'>⏸ 等大盤</span><br>" if paused else "<span class=cbst>⭐ 符合</span><br>"
    import fvlamp, exdiv
    FV = fvlamp.get()                                       # 估值燈(年線乖離法)
    # 估值燈在景氣循環要反過來看(回測 2011~2026,持有 120 日):非常高 +27.8%(6/6 持有中)、便宜 −1.4%、上市不滿 3 年 +0.8%
    def ctag(c, ok_):
        f = FV.get(c)
        if ok_ and f and f[0] > 2: return " <span class=cbplus title='符合買入規則 + 估值燈「非常高」:回測 120 日 +66.6%、勝率 87%(只有 15 筆,樣本少,當加分參考)'>🏆 加分</span>"
        if not f: return " <span class=cbweak title='上市不滿約 3 年(估值燈 —):回測 120 日只有 +0.8%、勝率 44%'>⚠ 較弱</span>"
        if f[0] <= -1: return " <span class=cbweak title='估值燈「便宜」:營收翻正但股價不認帳,回測 120 日 −1.4%、勝率 43%'>⚠ 較弱</span>"
        return ""
    CBX = ("<details class=fvbx><summary>📖 估值燈 × 6/6 怎麼搭配・回測表 ▾</summary>"
           "<div><b>結論</b>:① 大盤 6/6 出場中不要買(影響最大,買入規則已包含);② 估值燈要<b>反過來看</b>:營收翻正又漲很強(非常高)= 市場已認同,最好;"
           "看起來「便宜」常是營收翻正但股價不認帳,反而最差;③ 上市不滿 3 年(估值燈 —)較差。表上 <span class=cbplus>🏆 加分</span>、<span class=cbweak>⚠ 較弱</span> 只是參考,不改買入規則。</div>"
           "<div class=fvw><table><tr><th style='white-space:normal'>條件(持有 120 日)</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th></tr>"
           "<tr><td>全部營收翻正</td><td>1,210</td><td>+11.3%</td><td>54%</td><td>2.2</td></tr>"
           "<tr><td>6/6 出場中</td><td>369</td><td>+2.7%</td><td>43%</td><td>1.7</td></tr><tr><td>6/6 持有中</td><td>806</td><td>+15.9%</td><td>59%</td><td>2.5</td></tr>"
           "<tr><td>估值燈便宜</td><td>60</td><td><b style='color:#2e7d32'>−1.4%</b></td><td>43%</td><td>1.1</td></tr><tr><td>上市不滿 3 年(—)</td><td>203</td><td>+0.8%</td><td>44%</td><td>1.4</td></tr>"
           "<tr><td>非常高 + 6/6 持有中</td><td>112</td><td>+27.8%</td><td>62%</td><td>3.5</td></tr>"
           "<tr><td><b>買入規則</b>(勝率 ≥ 60% + 裸K ≥ 1/3 + 6/6 持有)</td><td>70</td><td><b>+29.0%</b></td><td><b>80%</b></td><td>3.3</td></tr>"
           "<tr><td>規則 + 偏高以上</td><td>29</td><td>+42.5%</td><td>83%</td><td>7.5</td></tr><tr><td><b>規則 + 非常高 🏆</b></td><td>15</td><td><b>+66.6%</b></td><td><b>87%</b></td><td>9.4</td></tr></table></div>"
           "<div>回測 2011~2026,營收公布後(次月 11 日)隔天開盤買、持有 120 個交易日、扣成本 0.47%。規則 + 非常高只有 15 筆,樣本太少,只能當加分參考。只含現在還在交易的股票,結果偏好。歷史統計/回測,不是投資建議。</div></details>")
    tr = "".join(f"<tr{(' class=cbwait' if paused else ' class=cbok') if _ok(w, na, sm) else ''}><td class=l style='font-weight:700;white-space:nowrap'>{_tag if _ok(w, na, sm) else ''}{_sd(ym)}</td><td class=l style='white-space:nowrap;font-weight:700;color:#1a5fb4'>{_xd(ym)}</td><td class=l>{ym[2:].replace('-', '/')}</td>"
                 f"<td class=l><a href='https://tw.stock.yahoo.com/quote/{c[1:]}.{'TW' if c[0] == 'T' else 'TWO'}/technical-analysis' target=_blank rel=noopener>{c[1:]}</a> {names.get(c, '')}{' <small class=sm>量小</small>' if sm else ''}{ctag(c, _ok(w, na, sm))}{goodbad.tag(c)}</td>"
                 f"<td class=l{' style=font-weight:700;color:#c25e00' if k in CYC else ''}>{k}</td>{fvlamp.td(FV.get(c))}<td>{'—' if not w else f'{w[4]:.0f}%'}</td>"
                 f"<td style='color:#c0392b'>{y3:+.0f}%</td><td style='color:#2e9e5b'>{lo:+.0f}%</td><td>{'—' if yy != yy else f'{yy:+.0f}%'}</td>"
                 f"{fvlamp.pxd(px, c)}{fvlamp.since_td(A, c, _si(ym), "data-tip")}{exdiv.tds(c)}{pc(a20)}{pc(a60)}<td data-tip='{_h.escape(na[1])}' style='cursor:help'>{'—' if na[0] is None else f'{na[0]}/3'}</td></tr>"
                 for _, ym, c, k, w, yy, y3, lo, px, a20, a60, na, sm in rows)
    cnt = {}
    for t in rows: cnt[t[3]] = cnt.get(t[3], 0) + 1
    # ① 產業勝算表
    wt = "".join(f"<tr{' class=cbhot' if k in ('塑膠', '航運', '鋼鐵', '化學') else ''}><td class=l{' style=font-weight:700' if k in CYC else ''}>{k}{' ♻' if k in CYC else ''}</td><td>{n}</td>"
                 f"<td>{a60:+.1f}%</td><td><b>{a120:+.1f}%</b></td><td><b>{wr:.0f}%</b></td><td>{md:+.1f}%</td><td style='color:var(--mut,#888)'>{b:+.1f}% / {bw:.0f}%</td>"
                 f"<td style='color:{'#c0392b' if a120 - b > 5 else 'inherit'};font-weight:700'>{a120 - b:+.1f}</td><td>{cnt.get(k, 0) or ''}</td></tr>"
                 for k, n, a60, a120, wr, md, b, bw in WIN)
    # ③ 重點產業走勢
    ch = ""; zch = ""
    for zi, (nm, codes) in enumerate(GROUPS):
        cs = [c for c in C.columns if (c[1:] in codes if codes else ind.get(c, "") == nm)]
        try:
            y, y3, px = _grp_series(r, cs, C)
            fs_ = _fstreak(cs, raw)
            ch += _chart(f"{nm}({len(cs)} 檔)", y, y3, px, fs=fs_, zid=zi)
            zch += f"<div class=cbzp data-z='{zi}'>" + _chart(f"{nm}({len(cs)} 檔)", y, y3, px, W=1180, H=430, fs=fs_, start="2000-01") + "</div>"
        except Exception as e:
            print("景氣循環圖失敗", nm, e)
    # 🚨 滿 120 天到期追蹤:用訊號當天的條件判斷有沒有符合買入規則(名單只留 3 個月,抱到期要半年,所以另外追)
    import exitwatch
    try:
        ot = exitwatch.OUT; Lr = len(C.index) - 1; exitwatch.R = [z for z in exitwatch.R if z["kind"] != "cyc"]; AM20 = A["amt"].rolling(20, min_periods=15).mean()
        for x in r[r.sig & r.ym.isin(sorted(r.ym.unique())[-9:])].itertuples():
            c = x.code; w = WINMAP.get(ind.get(c, "")); i = _si(x.ym); e = i + 1; o = e + 120
            if c not in C.columns or P is None or c not in P["U"].columns or not w or w[4] < 60 or e > Lr or Lr - o >= exitwatch.KEEP: continue
            if not (AM20[c].iloc[i] >= 2e7 and raw[c].iloc[i] >= 10): continue
            if (C[c].iloc[e:o + 1].pct_change(fill_method=None).abs() > .15).any(): continue            # 股票分割、減資沒還原到,績效不能信
            d = C.index[i]; p = P["U"].index.get_indexer([d])[0]
            if p < 0 or not int(P["U"][c].iloc[p]) or sum(int(P[q][c].iloc[p]) for q in ("c1", "c2", "c3")) < 1: continue
            z = fvlamp.since({"c": C.iloc[:o + 1], "o": A["o"].iloc[:o + 1]}, c, i)
            if not z: continue
            a = float(raw[c].iloc[-1] / C[c].iloc[-1]); en = A["o"][c].iloc[e]; en = float(en if en == en and en > 0 else C[c].iloc[e]); left = o - Lr; done = left <= 0
            exitwatch.R.append(dict(kind="cyc", code=c, name=names.get(c, ""), sig=d, days=min(Lr, o) - e, ent=en * a, now=float(raw[c].iloc[-1]), stop=None, ret=z[0], st="exit" if done else "near" if left <= 5 else "hold", k=o if done else None,
                                    ago=-left if done else None, date=C.index[o] if done else None, why="抱滿 120 個交易日" if done else "", note="" if done else f"約 {C.index[-1] + pd.offsets.BDay(left):%Y/%m/%d} 賣・還有 {left} 天",
                                    paused=bool(ot is not None and d in ot.index and ot[d]), half=False))
        xwp = exitwatch.panel("cyc", rule=False)
    except Exception as e: print("景氣循環到期追蹤失敗", e); xwp = ""
    n_sig = len(rows); n_ok = sum(1 for t in rows if _ok(t[4], t[11], t[12]))
    pf = [z[0] for z in (fvlamp.since(A, t[2], _si(t[1])) for t in rows if not t[12]) if z]          # 量小的不算
    pfs = (f" <small style='font-weight:400;color:#555'>買進迄今平均 <b style='color:{'#c0392b' if sum(pf) > 0 else '#2e9e5b'}'>{sum(pf) / len(pf) * 100:+.1f}%</b>(賺 {sum(v > 0 for v in pf)} / 賠 {sum(v <= 0 for v in pf)},不含量小)</small>") if pf else ""
    body = (f"<div class=cbm id=cbm><div class=cbb><button class=cbxb>✕</button><h3>♻ 景氣循環看板・營收谷底翻正</h3>"
            f"<div class=sm>資料:月營收至 {r.ym.max()}、股價至 {last:%Y/%m/%d}。訊號 = 3 個月平均營收年增率由負轉正、翻正前已連續 3 個月變好,且近 12 個月曾 ≤ −20%(營收公布後次月 11 日起才算)。</div>"
            "<h4>① 產業勝算表(歷史回測) <span class=cblg><b>♻</b> = 景氣循環產業</span><span class=cblg style='background:#fff1df;border-color:#f2c27a;color:#b45f00'>淡橘底 = 最有效的 4 個(航運・鋼鐵・塑膠・化學)</span></h4><div class=cbt><table><tr><th class=l>產業</th><th data-tip='歷史上這個產業出現訊號的次數(2011/6 起)。筆數少於 20 的,參考就好'>筆數</th><th data-tip='訊號隔天開盤買進,持有 60 個交易日的平均報酬(已扣成本)'>60 日</th><th data-tip='持有 120 個交易日的平均報酬(已扣成本)'>120 日</th><th data-tip='訊號後持有 120 個交易日,賺錢的比例'>勝率<br><small>120 日</small></th><th data-tip='120 日報酬由小排到大的中間值;比平均不受少數暴漲股影響'>中位數</th>"
            "<th data-tip='對照組:同產業所有股票、每個月 11 日都買進持有 120 日(不管營收有沒有翻正)\n的平均報酬 / 勝率。代表「隨便什麼時候買這個產業」的結果'>同產業基準<br><small>120 日 / 勝率</small></th><th data-tip='訊號 120 日報酬 − 同產業基準 120 日報酬\n= 營收翻正這個訊號額外多賺的部分'>超額<br><small>百分點</small></th><th data-tip='這個產業現在(近 3 個月營收)有幾檔符合訊號,點 ② 名單看明細'>目前<br>符合</th></tr>" + wt + "</table></div>"
            "<div class=sm>2011/6~2026/12,訊號隔天開盤買、持有 120 天、扣成本;♻ = 景氣循環產業。<b>航運、鋼鐵、塑膠、化學最有效</b>(平常幾乎不漲,訊號後 120 日 +13~20%、勝率 67~73%);"
            "<b>半導體(含記憶體)、光電幾乎沒有優勢</b>,股價通常領先營收,翻正時已反映。生技醫療、汽車翻正後反而下跌。全部股票 1,122 筆:120 日平均 +11.8%、勝率 55%(基準 +5.9%、49%)。各產業一年約 1~2 筆,樣本少。</div>"
            f"<h4>② 最新營收翻正名單(近 3 個月營收,{n_sig} 檔){pfs}</h4><div class=cbrule>✅ 買入規則:產業勝率 ≥ 60% + 裸K ≥ 1/3 + 大盤 6/6 持有中 <small>(符合的標 ⭐、排最前面)</small>"
            + (f"<div class=cbpause>⏸ 目前大盤 6/6 已轉出{'(' + _h.escape(cyc_txt) + ')' if cyc_txt and cyc_txt not in ('轉出',) else ''},暫停買進;前兩項符合的標「⏸ 等大盤」,等 6/6 全部買回後再進場</div>" if paused else "<div class=cbgo>▶ 目前大盤 6/6 持有中,可以照規則買進</div>") +
            f"<div>回測 2011~2026 營收翻正 1,243 筆(持有 120 日):全部照買 +11.7%、勝率 54%;產業 ≥60% + 裸K ≥1 → +21.1%、69%;<b>再加大盤 6/6 持有中 → +29.0%、勝率 80%</b>、最差一成 −11%(70 筆)。"
            "大盤 6/6 轉出時買的只有 +4.9%、47%,營收再好也會被大盤拖累。"
            "營收公布後(次月 11 日)隔天開盤買;不要逢低撿(60 日線下、近 20 日下跌的較差),也不用等裸K 2/3 才買(等到時漲幅已過一半)。</div>"
            "<div class=cbsell>🔵 賣出規則:買進後持有滿 120 個交易日(約半年)就賣 <small>(看「賣出訊號日」欄)</small></div>"
            "<div>回測符合規則的 104 筆:持有 120 日 <b>+21.1%</b>、勝率 <b>69%</b>、最差一成 −17%。<b>不要設停損</b>:−10% 停損 + 保本只剩 +10.4%、勝率 55%;−15% 停損 + 破 60 日線也只有 +9.8%(營收股常先震盪再發動,停損容易被洗掉)。"
            "滿 120 日後若還在 60 日線上可以續抱到跌破再賣(+20.5%、68%,差不多);抱滿 250 日 +25.3% 但最差一成 −21%。</div></div>" + xwp +
            "<div class='cbt fz4'" + (" style='position:relative'><div class=cbwm><span>⛔ 6/6 出場中・禁止交易</span><span>⛔ 6/6 出場中・禁止交易</span><span>⛔ 6/6 出場中・禁止交易</span></div>" if paused else ">") + "<table><tr><th class=l data-tip='營收月的次月 11 日(營收公布後),隔天開盤買'>買入<br>訊號日</th><th class=l data-tip='買進後滿 120 個交易日(約半年)賣出;未來日期用平日估算,遇國定假日會往後延'>賣出<br>訊號日</th><th class=l>營收月</th><th class=l>股票</th><th class=l>產業</th><th data-tip='" + fvlamp.TIP_STOCK.replace("&#10;", "\n") + "'>估值燈</th><th data-tip='該股所屬產業在 ① 勝算表的 120 日勝率'>產業<br>勝率</th>"
            "<th data-tip='最近 3 個月營收合計,比去年同期的成長率'>3 月平均<br>年增</th><th data-tip='翻正前 12 個月內,3 月平均年增率最差的一次\n(要 ≤ −20% 才算訊號)'>之前<br>谷底</th><th data-tip='最新一個月營收比去年同月的成長率'>單月<br>年增</th><th>收盤<br><small>今日</small></th><th data-tip='" + fvlamp.SINCE_TIP + "'>買進迄今<br>績效</th>" + exdiv.ths('data-tip') + "<th data-tip='最近 20 個交易日股價漲跌'>20 日</th><th data-tip='最近 60 個交易日股價漲跌'>60 日</th><th data-tip='裸K A 策略 3 個進場條件符合幾個\n滑鼠移到數字上看是哪幾個'>裸K<br>條件</th></tr>"
            + (tr or "<tr><td colspan=17 class=l>近 3 個月沒有符合的股票</td></tr>") + "</table></div>" + CBX + fvlamp.box() +
            "<div class=sm>預設依產業勝率排序,點欄位標題可重新排序,滑鼠移到標題看說明;「量小」= 20 日均成交 < 2,000 萬或股價 < 10 元(回測不含這類股票),排在最後。營收翻正適合持有半年到一年,和裸K 短線策略不同。</div>"
            "<h4>③ 重點產業:營收年增率 vs 股價</h4><div class=sm>產業合計營收年增率(成分股營收加總)與等權股價指數;▲ = 產業營收 3 月平均翻正且之前連 3 個月變好(近 12 個月曾 ≤ −10%;產業合計起伏比個股小,−10% 約等於個股的 −20%)。記憶體股價通常領先營收半年以上,看圖時特別留意。滑鼠移到圖上看數字。</div>"
            "<div class=sm style='background:#f4f8f5;border-left:3px solid #2e9e5b;padding:4px 8px;margin:4px 0'><b>虛線 = 營收年增率(3 月平均)的平均 ±1σ ±2σ</b>(2011 起)。回測 33 個產業 2012~2026(買產業等權指數):"
            "<br>🟢 <b>跌到 −1.5σ 以下</b>:120 日平均 +9.6%、勝率 82%;250 日 +25%、勝率 88%(任意一天買:120 日 +6.7%/69%、250 日 +15%/75%)。<b>−2σ</b>:120 日 +11%、250 日 +37%/92%,但 14 年只有 25 次。−1σ 和隨便買差不多。"
            "<br>再等<b>產業法人連買</b>(外資、投信、三大法人合計都測過):5 天時勝率、中位數略好、買後回檔略淺,但平均多等 3~4 週、期間已漲 2~6%,約 1~2 成等不到,大致打平;連買 1~3 天沒差。"
            "−2σ 後<b>投信連買 10 天</b>最好看(120 日 +16.5%、250 日 +40%、14 次全勝),但只有 14 次、11 次等不到,當參考。跟大盤比的超額不穩(贏大盤不到一半),當「產業低檔、開始注意」用。"
            "<br>● <b>止跌連升</b>(曾 ≤ −1σ 後,3 月平均年增率連續上升 N 個月才買):N=1 和隨便買差不多;"
            "<b>N=3</b>:120 日 +9.2%/76%、250 日 +23.5%/82%(88 次);<b>N=4</b>:120 日 +11.3%/85%、250 日 +25.6%/93%(61 次),買後最深回檔也較淺(−7%)。"
            "比「跌破 −2σ 當下買」少賺一段(250 日 +37% → +30%),但次數多 2~3 倍、勝率更穩。再加法人連買 5 天沒有一致的幫助。"
            "<b>強</b> = 跌破 −1σ 後連 2 個月、3 月平均年增率都上升 5 百分點以上:120 日 +15.7%、64% 贏大盤(短線最強),但只有 25 次、250 日 +24.8% 沒比較好。"
            "改用單月斜率、從谷底回升幅度、股價站上均線都沒有更好(單月跳 +12 以上反而常是基期造成的一次性跳升)。"
            "<br>🔥 <b>漲破 +2σ 不是賣訊號</b>:之後 120 日仍平均 +10.6%(動能延續);⚠ <b>從 +2σ 以上回落</b>才要留意:之後 250 日平均 +7%、64% 輸大盤(基準 +15%)。</div>"
            f"<div class=cbg>{ch}</div><div class=cbzm id=cbzm><div class=cbzb2><button type=button class=cbzx>✕ 關閉</button>{zch}</div></div><div class=sm style='margin-top:6px'>歷史回測與統計,不是投資建議。</div></div></div>")
    css = ("<style>.cbm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:10000;display:none;align-items:center;justify-content:center}.cbm.on{display:flex}"
           ".cbb{position:relative;background:var(--bg,#fff);color:var(--fg,#222);width:min(1120px,96vw);max-height:92vh;overflow:auto;border-radius:10px;padding:12px 16px;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
           ".cbb h3{margin:0 0 4px;font-size:17px}.cbb h4{margin:12px 0 4px;font-size:14px;color:#c25e00}.cbxb{position:absolute;top:10px;right:12px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
           ".cbb .sm{font-size:11.5px;color:var(--mut,#777);line-height:1.5}.cbt{overflow-x:auto}.cbrule{margin:6px 0 8px;border:2px solid #e60000;background:#fff5f5;border-radius:10px;padding:8px 12px;font-size:17px;font-weight:900;color:#c00000}.cbrule small{font-size:12.5px;font-weight:600;color:#a33}.cbrule div{font-size:12.5px;font-weight:500;color:#444;margin-top:3px;line-height:1.55}.cbrule b{color:#c00000}.cblg{display:inline-block;margin-left:10px;padding:1px 10px;border-radius:999px;border:1.5px solid #1e8e3e;background:#eefaf1;color:#1e6b34;font-size:13px;font-weight:800;vertical-align:2px}.cblg b{font-size:15px}.cbwm{position:absolute;inset:0;pointer-events:none;z-index:2;overflow:hidden;display:flex;flex-direction:column;justify-content:space-around;align-items:center}.cbwm span{transform:rotate(-18deg);font-size:clamp(28px,5vw,58px);font-weight:900;color:rgba(220,0,0,.13);white-space:nowrap;letter-spacing:4px;border:5px solid rgba(220,0,0,.12);border-radius:14px;padding:4px 24px}.cbrule div.cbpause{font-size:14px;font-weight:800;color:#fff;background:#777;border-radius:8px;padding:4px 10px;margin:6px 0 2px}.cbrule div.cbgo{font-size:14px;font-weight:800;color:#fff;background:#1e8e3e;border-radius:8px;padding:4px 10px;margin:6px 0 2px}.cbt tr.cbwait td{background:#f2f2f2}.cbrule div.cbsell{margin-top:8px;padding-top:6px;border-top:1px dashed #e8b4b4;font-size:17px;font-weight:900;color:#1a5fb4}.cbrule .cbsell small{font-size:12.5px;font-weight:600;color:#557}.cbt tr.cbok td{background:#fff7d6}.cbst{display:inline-block;padding:0 7px;border-radius:999px;background:#e60000;color:#fff;font-size:11px;font-weight:800}.cbt table{border-collapse:collapse;width:100%;font-size:12.5px}"
           ".cbt th,.cbt td{padding:3px 6px;border-bottom:1px solid var(--line,#e5e5e5);text-align:right;white-space:nowrap}.cbt th{font-size:11.5px;color:var(--mut,#666)}.cbt .l{text-align:left}"
           ".cbt tr.cbhot td{background:#fff4e5}.cbg{display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:10px}"
           ".cbc{border:1px solid var(--line,#e5e5e5);border-radius:8px;padding:6px 8px}.cbh{display:flex;justify-content:space-between;gap:6px;flex-wrap:wrap;font-size:11px}.cbh b{font-size:13.5px}"
           ".cbzb{font-size:11px;padding:1px 8px;margin-left:4px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;cursor:pointer;font-weight:700;vertical-align:1px}"
           ".cbzm{position:fixed;inset:0;z-index:10003;background:rgba(0,0,0,.5);display:none;align-items:center;justify-content:center}.cbzm.on{display:flex}"
           ".cbzb2{position:relative;background:var(--bg,#fff);width:min(1240px,98vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 14px}.cbzp{display:none}.cbzp.on{display:block}"
           ".cbzx{position:absolute;top:10px;right:12px;z-index:2;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}.cbzp .cbh b{font-size:15px}.cbzp .cbi{font-size:13px}"
           ".cbst{display:inline-block;color:#fff;font-size:11px;font-weight:700;border-radius:999px;padding:1px 8px;margin-left:4px;vertical-align:1px}.cbi{font-size:11.5px;min-height:18px;margin:2px 0}.cbw{position:relative;cursor:crosshair}.cbt th.cbs{cursor:pointer;user-select:none}.cbt th.cbs:hover{color:#c25e00}.cbt th.cbs::after{content:' ⇅';font-size:10px;opacity:.45}.cbt th.dn::after{content:' ▼';opacity:1;color:#c25e00}.cbt th.up::after{content:' ▲';opacity:1;color:#c25e00}#cbtip{position:fixed;z-index:10002;display:none;background:#fff;border:1px solid #bbb;border-radius:6px;box-shadow:0 2px 8px rgba(0,0,0,.18);padding:6px 9px;font-size:12.5px;line-height:1.6;white-space:pre;color:#333;pointer-events:none}#cbtip .ok{color:#d60000;font-weight:700}#cbtip .no{color:#aaa}</style>")
    js = ("<script>(function(){var m=document.getElementById('cbm');if(!m)return;"
          "document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.cbopen');if(o){e.preventDefault();m.classList.add('on');return}"
          "var zm=m.querySelector('#cbzm');if(e.target.closest&&e.target.closest('.cbzb')){var zi=e.target.closest('.cbzb').dataset.z;zm.querySelectorAll('.cbzp').forEach(function(p){p.classList.toggle('on',p.dataset.z===zi)});zm.classList.add('on');return}if(zm&&(e.target===zm||e.target.classList.contains('cbzx'))){zm.classList.remove('on');return}"
          "if(e.target===m||e.target.classList.contains('cbxb'))m.classList.remove('on')});document.addEventListener('keydown',function(e){if(e.key==='Escape'){var zm=m.querySelector('#cbzm');if(zm&&zm.classList.contains('on'))zm.classList.remove('on');else m.classList.remove('on')}});"
          "m.querySelectorAll('.cbt table').forEach(function(t){var h=t.rows[0];Array.prototype.forEach.call(h.cells,function(th,ci){th.classList.add('cbs');th.title='點一下排序(再點一下反向)';th.addEventListener('click',function(){var asc=th.dataset.o!=='d';Array.prototype.forEach.call(h.cells,function(x){x.dataset.o='';x.classList.remove('up','dn')});th.dataset.o=asc?'d':'a';th.classList.add(asc?'dn':'up');var rs=Array.prototype.slice.call(t.rows,1).filter(function(r){return r.cells.length>1});function v(r){var cc=r.cells[ci];if(cc&&cc.hasAttribute('data-v'))return parseFloat(cc.getAttribute('data-v'));var s=(cc||{}).textContent||'';var n=s.replace(/,/g,'').match(/-?\\d+(\\.\\d+)?/);return n&&!/^\\s*[\u4e00-\u9fff]/.test(s)?parseFloat(n[0]):s.trim()}rs.sort(function(a,b){var x=v(a),y=v(b);if(typeof x==='number'&&typeof y==='number')return asc?y-x:x-y;if(typeof x==='number')return -1;if(typeof y==='number')return 1;return asc?String(x).localeCompare(String(y),'zh-Hant'):String(y).localeCompare(String(x),'zh-Hant')});var tb=rs.length?rs[0].parentNode:null;rs.forEach(function(r){tb.appendChild(r)})})})});m.querySelectorAll('.cbw').forEach(function(w){var L=JSON.parse(w.dataset.l),sv=w.querySelector('svg'),info=w.parentNode.querySelector('.cbi'),dft=info.innerHTML,ln=sv.querySelector('.cbx');"
          "function at(ev){var r=sv.getBoundingClientRect(),W=+sv.dataset.w,l=+sv.dataset.l,pw=+sv.dataset.pw,n=+sv.dataset.n;var cx=ev.touches?ev.touches[0].clientX:ev.clientX;"
          "var x=(cx-r.left)/r.width*W,i=Math.floor((x-l)/pw*n);if(i<0||i>=n)return;var vx=l+pw*(i+.5)/n;ln.setAttribute('x1',vx);ln.setAttribute('x2',vx);ln.setAttribute('visibility','visible');info.innerHTML=L[i]}"
          "sv.addEventListener('mousemove',at);sv.addEventListener('touchstart',at,{passive:true});sv.addEventListener('mouseleave',function(){ln.setAttribute('visibility','hidden');info.innerHTML=dft})});var tp=document.createElement('div');tp.id='cbtip';document.body.appendChild(tp);function es(x){return x.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}m.addEventListener('mouseover',function(e){var t=e.target.closest('[data-tip]');if(!t){tp.style.display='none';return}tp.innerHTML=es(t.getAttribute('data-tip')).replace(/✔/g,'<span class=ok>✔</span>').replace(/✘/g,'<span class=no>✘</span>');tp.style.display='block'});m.addEventListener('mousemove',function(e){if(tp.style.display!='block')return;var w=tp.offsetWidth,x=e.clientX-w-14;if(x<4)x=e.clientX+14;tp.style.left=x+'px';tp.style.top=(e.clientY+12)+'px'});m.addEventListener('mouseout',function(e){if(e.target.closest('[data-tip]')&&!(e.relatedTarget&&e.relatedTarget.closest&&e.relatedTarget.closest('[data-tip]')))tp.style.display='none'})})();</script>")
    _buy = []
    if not paused:
        for _, ym, c, k, w, yy, y3, lo, px, a20, a60, na, sm in rows:
            if _ok(w, na, sm):
                i_ = int(C.index.searchsorted(pd.Timestamp(_entry_day(ym))))
                if 0 <= len(C.index) - 1 - i_ <= 4: _buy.append((c, names.get(c, ""), bool(FV.get(c)) and FV[c][0] > 2))   # 買入訊號日 5 個交易日內
    chip = (f"<a href='#' class=cbopen style='padding:7px 12px;border-radius:999px;background:#fff4e5;color:#c25e00;font-size:13px;font-weight:600;text-decoration:none' "
            f"title='景氣循環看板:產業勝算表、最新營收谷底翻正名單、營收年增率 vs 股價'>♻ 景氣循環"
            + (fvlamp.cnt_badge(n_ok, f"符合 {n_ok} 檔", "符合買入規則前兩項(產業勝率 ≥ 60% + 裸K ≥ 1/3)", paused) if not _buy else "") + f"<small style='font-weight:400;margin-left:5px'>名單 {n_sig}</small>"
            + (fvlamp.buy_badge(f"🔔 買進 {len(_buy)} 檔" + (f"・🏆{sum(b for *_, b in _buy)}" if any(b for *_, b in _buy) else ""),
                                "符合買入規則(產業勝率 ≥ 60% + 裸K ≥ 1/3 + 大盤 6/6 持有中)、買入訊號日 5 個交易日內:" + "、".join(f"{c[1:]} {n}" + ("🏆" if b else "") for c, n, b in _buy)) if _buy else "") + exitwatch.badge(("cyc",)) + "</a>")
    return chip, css + fvlamp.CSS + "<style>.cbplus{display:inline-block;padding:0 6px;border-radius:999px;background:#b8860b;color:#fff;font-size:11px;font-weight:800;white-space:nowrap;cursor:help}.cbweak{display:inline-block;padding:0 6px;border-radius:999px;background:#eee;color:#888;border:1px solid #ccc;font-size:11px;font-weight:700;white-space:nowrap;cursor:help}</style>" + body + js


if __name__ == "__main__":
    c, h = page_html()
    open("/tmp/cb.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + c + h + "<script>document.getElementById('cbm').classList.add('on')</script></body></html>")
    print(c)
