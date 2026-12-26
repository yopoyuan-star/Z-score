"""估值燈(年線乖離法)共用模組:個股 / 產業 / ETF / 加權都用同一套
週收盤距 48 週均線的乖離,對比自己近 5 年(至少 2 年)乖離的平均 ± 1σ / 2σ:
    很便宜 ≤ −2σ < 便宜 ≤ −1σ < 合理 ≤ +1σ < 偏高 ≤ +2σ < 非常高
個股用法:FV = fvlamp.stocks(A)  →  fvlamp.td(FV.get(code))  或  fvlamp.pill(FV.get(code))
產業用法:IV = fvlamp.industries(A, {code: 產業}) →  fvlamp.itd(IV.get(產業))
"""
import numpy as np
import pandas as pd

NAMES = [("很便宜", "#0a7d32", "#fff"), ("便宜", "#d9f2df", "#0a6b2c"), ("合理", "#eef0f3", "#555"),
         ("偏高", "#fff0dd", "#b35300"), ("非常高", "#ffd9b3", "#a04500")]
CSS = ("<style>.fvp{display:inline-block;padding:0 8px;border-radius:999px;font-weight:800;font-size:12px;white-space:nowrap;line-height:1.6}"
       ".fvs{display:block;font-size:10px;color:var(--mut,#888);line-height:1.25;margin-top:1px;white-space:nowrap;font-weight:400}</style>")
# 回測 2011~2026(每週,只含現在還在交易的股票,下市股不在內,結果偏好)
TIP_STOCK = ("估值燈(年線乖離法,和 ETF / 加權同一套):週收盤距 48 週均線的乖離,對比自己近 5 年(至少 2 年)平均 ± 1σ / 2σ。"
             "滑鼠移到燈上看 5 個價格。&#10;回測 2011~2026 上市櫃個股(每週 94 萬筆):&#10;"
             "很便宜 → 1 年後中位數 +13.4%、上漲 68%(全部 +3.3%、55%),但贏大盤只有 40%,和平常一樣;&#10;"
             "便宜 → +5.0%、58%,只比平常好一點;&#10;非常高 → 中位數 −0.3%,跌超過 2 成的機率 26%(平常 17%)。&#10;"
             "只含現在還在交易的股票,結果會偏好。歷史統計,不是投資建議")
TIP_IND = ("產業估值燈:把產業內股票每天的平均漲跌接成產業指數,再用年線乖離法(和個股、ETF、加權同一套)。&#10;"
           "回測 2011~2026(33 個產業,每週):&#10;很便宜 → 1 年後中位數 +23.2%、上漲 85%(全部 +9.4%、72%),但贏大盤只有 42%(多半是大盤一起跌);&#10;"
           "便宜 → +10.5%、73%,和平常差不多;偏高、非常高之後一樣常漲,不是賣點。歷史統計,不是投資建議")
NOTE = ("<b>估值燈</b> = 年線乖離法(和 ETF、加權同一套),上市不滿約 3 年不亮燈。回測 2011~2026:個股「很便宜」1 年後中位數 +13.4%、上漲 68%"
        "(平常 +3.3%、55%),產業「很便宜」+23.2%、85%,但都只有約 4 成贏大盤(多半是大盤一起跌);「便宜」只比平常好一點;"
        "個股「非常高」之後跌超過 2 成的機率 26%(平常 17%)。估值燈只當參考,買賣照各自的規則。")


def _lv(z):
    return 0 if z <= -2 else 1 if z <= -1 else 2 if z <= 1 else 3 if z <= 2 else 4


def _bands(C):
    """C:日收盤(還原)DataFrame → 最後一週的 (z, ma48, mu, sd) 各一個 Series"""
    w = C.resample("W-FRI").last().dropna(how="all")              # 過年整週休市要先去掉,不然 48 週均線會斷
    ma = w.rolling(48, min_periods=40).mean(); dv = w / ma - 1
    mu = dv.rolling(260, min_periods=104).mean().iloc[-1]; sd = dv.rolling(260, min_periods=104).std().iloc[-1]
    return (dv.iloc[-1] - mu) / sd, ma.iloc[-1], mu, sd


def stocks(A):
    """A = nkcard.load(...)(要有 c 還原收盤、raw 實際收盤,至少約 3 年)→ {code: (z, [5 個實際股價])}"""
    try:
        C = A["c"]; z, ma, mu, sd = _bands(C)
        sc = A["raw"].ffill().iloc[-1] / C.ffill().iloc[-1]           # 還原價 → 實際股價
        out = {}
        for c in C.columns:
            if pd.notna(z[c]) and sd[c] > 0 and pd.notna(sc[c]):
                out[c] = (float(z[c]), [float(ma[c] * (1 + mu[c] + k * sd[c]) * sc[c]) for k in (-2, -1, 0, 1, 2)])
        return out
    except Exception as e:
        print("估值燈:個股計算失敗", e); return {}


def industries(A, sec, min_n=5):
    """sec = {code: 產業};產業指數 = 成分股每日平均漲跌接起來 → {產業: (z, 距合理 %)}"""
    try:
        C = A["c"]; R = C.pct_change(fill_method=None).clip(-0.11, 0.11)
        s = pd.Series(sec); s = s[s.index.isin(C.columns)]
        I = {g: (1 + R[ix.index].mean(axis=1).fillna(0)).cumprod() for g, ix in s.groupby(s) if len(ix) >= min_n}
        if not I: return {}
        I = pd.DataFrame(I); z, ma, mu, sd = _bands(I); last = I.iloc[-1]
        return {g: (float(z[g]), float((last[g] / (ma[g] * (1 + mu[g])) - 1) * 100)) for g in I.columns if pd.notna(z[g]) and sd[g] > 0}
    except Exception as e:
        print("估值燈:產業計算失敗", e); return {}


def pill(f, small=True):
    """一顆燈(不含 td);f = stocks() 的值"""
    if not f: return "<small class=fvs title='上市未滿約 3 年,資料不足不亮燈'>—</small>"
    z, P = f; n, bg, fg = NAMES[_lv(z)]
    tip = "・".join(f"{a} {p:,.1f}" for (a, _, _), p in zip(NAMES, P))
    return (f"<span title='{tip}'><span class=fvp style='background:{bg};color:{fg}'>{n}</span>"
            + (f"<small class=fvs>合理 {P[2]:,.1f}・便宜 {P[1]:,.1f}</small>" if small else "") + "</span>")


def td(f, cls=""):
    """表格欄位;data-v 讓排序由便宜排到貴(數字越大越便宜)"""
    return f"<td{' class=' + cls if cls else ''} data-v='{-f[0]:.3f}' style='text-align:center'>{pill(f)}</td>" if f else f"<td data-v='-99' style='text-align:center'>{pill(None)}</td>"


def ipill(f):
    if not f: return "<small class=fvs>—</small>"
    z, d = f; n, bg, fg = NAMES[_lv(z)]
    return f"<span class=fvp style='background:{bg};color:{fg}' title='產業指數距合理 {d:+.1f}%'>{n}</span><small class=fvs>距合理 {d:+.1f}%</small>"


def itd(f):
    return f"<td data-v='{-f[0]:.3f}' style='text-align:center'>{ipill(f)}</td>" if f else "<td data-v='-99' style='text-align:center'><small class=fvs>—</small></td>"


_CACHE = {}


def get():
    """個股估值燈(整個 build 只算一次):自己載入 4 年股價"""
    if "s" not in _CACHE:
        try:
            import nkcard
            _CACHE["s"] = stocks(nkcard.load(years=4))
        except Exception as e:
            print("估值燈:載入股價失敗", e); _CACHE["s"] = {}
    return _CACHE["s"]
