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
       ".fvs{display:block;font-size:10px;color:var(--mut,#888);line-height:1.25;margin-top:1px;white-space:nowrap;font-weight:400}</style>"
       # 橫向捲動時固定左邊欄位:fz2 = 日期+股票(--fz 是日期欄寬);fz4 = 第 4 欄股票。手機只固定股票,不然畫面會被占滿
       "<style>.fz2 table,.fz4 table{border-collapse:separate!important;border-spacing:0}.fz2 tr>:nth-child(1):not([colspan]),.fz2 tr>:nth-child(2),.fz4 tr>:nth-child(4){position:sticky;z-index:4}:where(.fz2 tr>:nth-child(1):not([colspan]),.fz2 tr>:nth-child(2),.fz4 tr>:nth-child(4)){background-color:var(--bg,#fff)}"
       ".fz2 tr>:nth-child(1):not([colspan]){left:0;box-sizing:border-box;width:var(--fz,100px);min-width:var(--fz,100px);max-width:var(--fz,100px)}.fz2 tr>:nth-child(2){left:var(--fz,100px)}.fz4 tr>:nth-child(4){left:0}.fz2 tr>:nth-child(2),.fz4 tr>:nth-child(4){box-shadow:4px 0 5px -3px rgba(0,0,0,.25)}"
       ".fz2,.fz4{scrollbar-width:auto}.fz2::-webkit-scrollbar,.fz4::-webkit-scrollbar{height:12px}.fz2::-webkit-scrollbar-track,.fz4::-webkit-scrollbar-track{background:#e9edf4;border-radius:6px}.fz2::-webkit-scrollbar-thumb,.fz4::-webkit-scrollbar-thumb{background:#9db3d6;border-radius:6px;border:2px solid #e9edf4}"
       "@media(max-width:700px){.fz2 tr>:nth-child(1):not([colspan]){position:static}.fz2 tr>:nth-child(2){left:0}.fz2 tr>:nth-child(2),.fz4 tr>:nth-child(4){min-width:108px;max-width:130px;white-space:normal!important}}</style>")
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
            A = nkcard.load(years=4)
            try:                                                       # 今日漲跌幅(除權息已還原;今天沒成交的不顯示)
                C = A["c"]; r = C.iloc[-1] / C.iloc[-2] - 1; _CACHE["d"] = {c: float(v) for c, v in r.items() if v == v}; _CACHE["dt"] = f"{C.index[-1]:%Y-%m-%d}"
                _lk = C.iloc[-60:].notna(); _CACHE["ld"] = {c: f"{_lk.index[int(np.flatnonzero(_lk[c].to_numpy())[-1])]:%Y-%m-%d}" for c in _lk.columns if _lk[c].any()}      # 每檔最近一次有成交的日期
            except Exception as e:
                print("今日漲跌幅失敗", e)
            _CACHE["s"] = stocks(A)
        except Exception as e:
            print("估值燈:載入股價失敗", e); _CACHE["s"] = {}
    return _CACHE["s"]


def day(code):
    """個股最近一個交易日漲跌幅(0.05 = +5%),沒有資料回 None"""
    get(); return (_CACHE.get("d") or {}).get(code)


def day_date():
    get(); return _CACHE.get("dt", "")


def dts(code):
    """價格日期小字:每一檔各自標。整批資料比大盤舊 → 紅;只有這檔沒成交(停牌、沒人買賣)→ 橘"""
    get(); d = (_CACHE.get("ld") or {}).get(code); dt = _CACHE.get("dt", "")
    if not d: return ""
    if "tx" not in _CACHE:
        try: _CACHE["tx"] = open("data/taiex.csv", encoding="utf-8").read().strip().splitlines()[-1][:10]
        except Exception: _CACHE["tx"] = ""
    t = d[5:].replace("-", "/")
    c, w, m = ("#c62828", " 未更新", "還沒更新到最近一個交易日") if dt < _CACHE["tx"] else ("#b35300", " 後沒成交", "這檔最近沒有成交,價格是這一天的") if d < dt else ("#888", "", "價格日期")
    return f"<small title='{m}' style='display:block;font-size:11px;line-height:1.3;font-weight:400;color:{c}'>{t}{w}</small>"


def dsm(v):
    """收盤價下面那行小字:今日漲跌幅"""
    if v is None or v != v: return ""
    p = round(v * 100, 1); col = "#d9534f" if p > 0 else "#2e9e5b" if p < 0 else "#888"
    return f"<small class=dchg title='最近一個交易日漲跌幅' style='display:block;font-size:11.5px;font-weight:700;line-height:1.3;color:{col}'>{'▲' if p > 0 else '▼'}{abs(p):.1f}%</small>" if p else f"<small class=dchg title='最近一個交易日漲跌幅' style='display:block;font-size:11.5px;line-height:1.3;color:{col}'>0.0%</small>"


def pxd(px, code):
    """收盤價 + 今日漲跌幅 的整格 <td>(排序仍用收盤價)"""
    return f"<td data-v='{px:.4f}'>{px:,.2f}{dsm(day(code))}{dts(code)}</td>"


# ── 說明+回測表(預設收起來,點開才看到;手機沒有滑鼠提示,所以每一區都放一個)
_BT = {  # 燈號: (3 個月中位數, 上漲%), (6 個月), (1 年), 1 年贏大盤%
    "stock": [("很便宜", (5.0, 65), (6.7, 65), (13.4, 68), 40, 2.8), ("便宜", (1.0, 53), (1.5, 53), (5.0, 58), 37, 2.5), ("合理", (0.0, 50), (0.8, 52), (3.0, 55), 40, 2.3),
              ("偏高", (0.7, 52), (2.4, 55), (4.2, 56), 43, 2.4), ("非常高", (-0.7, 48), (-0.6, 49), (-0.3, 50), 39, 2.4), ("全部", (0.3, 51), (1.0, 52), (3.3, 55), 40, 2.3)],
    "ind": [("很便宜", (8.3, 82), (12.8, 84), (23.2, 85), 42, 5.5), ("便宜", (1.8, 58), (3.7, 61), (10.5, 73), 41, 2.8), ("合理", (1.9, 61), (4.1, 66), (8.5, 70), 49, 2.0),
            ("偏高", (3.6, 69), (6.0, 72), (10.9, 75), 51, 2.5), ("非常高", (3.6, 63), (6.6, 66), (14.2, 72), 55, 2.4), ("全部", (2.3, 62), (4.6, 66), (9.4, 72), 49, 2.2)],
}
_BCSS = ("<style>.fvbx{margin:6px 0;border:1px solid #d8cdee;border-radius:10px;background:#fcfaff;padding:3px 10px;font-size:12px;color:#444;line-height:1.55}"
         ".fvbx>summary{cursor:pointer;font-weight:700;color:#6a3fb5;list-style:none}.fvbx>summary::-webkit-details-marker{display:none}.fvbx[open]>summary{margin-bottom:3px}"
         ".fvbx table{border-collapse:collapse;margin:3px 0 5px;font-size:11.5px;width:auto!important;min-width:0!important;table-layout:auto!important}.fvbx td,.fvbx th{padding:2px 6px!important;border-bottom:1px solid #eee;text-align:right!important;white-space:nowrap;position:static!important;background:none!important;font-size:11.5px!important}"
         ".fvbx td small{font-size:10px;color:#888;display:inline!important}.fvbx table.fvf td{white-space:normal}.fvbx table.fvf td:last-child{text-align:left!important;min-width:120px}"
         ".fvbx td:first-child,.fvbx th:first-child{text-align:left!important}.fvbx .fvp{white-space:nowrap}.fvbx .fvw{overflow-x:auto;-webkit-overflow-scrolling:touch}</style>")


def _tbl(k, title):
    f = lambda v: f"<b>{v[0]:+.1f}%</b><small>({v[1]}%)</small>" if v[0] >= 5 else f"{v[0]:+.1f}%<small>({v[1]}%)</small>"
    rows = "".join(f"<tr><td>{fvp_(n)}</td><td>{f(a)}</td><td>{f(b)}</td><td>{f(c)}</td><td>{w}%</td><td><b>{p:.1f}</b></td></tr>" for n, a, b, c, w, p in _BT[k])
    return (f"<b>{title}</b><div class=fvw><table><tr><th>燈號</th><th>3 個月後</th><th>6 個月後</th><th>1 年後</th><th>1 年<br>贏大盤</th><th>1 年<br>賺賠比</th></tr>{rows}</table></div>")


def fvp_(n):
    for a, bg, fg in NAMES:
        if a == n: return f"<span class=fvp style='background:{bg};color:{fg}'>{n}</span>"
    return f"<b>{n}</b>"


def box(kind="stock"):
    """kind: stock = 個股;ind = 個股 + 產業"""
    t = _tbl("stock", "個股(2011~2026 上市櫃,每週約 94 萬筆)")
    if kind == "ind": t += _tbl("ind", "產業估值燈(33 個產業指數,每週)")
    return (_BCSS + "<details class=fvbx><summary>📖 估值燈怎麼看・回測表 ▾</summary>"
            "<div><b>怎麼算</b>:週收盤距 48 週均線的乖離,對比自己近 5 年(至少 2 年)乖離的平均 ± 1σ / 2σ:"
            f"{fvp_('很便宜')} ≤ −2σ < {fvp_('便宜')} ≤ −1σ < {fvp_('合理')} ≤ +1σ < {fvp_('偏高')} ≤ +2σ < {fvp_('非常高')}。"
            "燈下面的小字是現在的合理價、便宜價(實際股價);上市不滿約 3 年不亮燈(—)。"
            + ("產業估值燈 = 產業內股票每天平均漲跌接成的產業指數,下面是距合理 %。" if kind == "ind" else "") + "</div>"
            + t +
            "<div>數字 = 中位數報酬,括號 = 上漲機率;賺賠比 = 賺錢筆數平均獲利 ÷ 賠錢筆數平均虧損(扣成本 0.47%)。<b>怎麼用</b>:「很便宜」之後較常上漲,但贏大盤的比例和平常差不多(多半是大盤一起跌、一起漲);"
            "「便宜」只比平常好一點;「非常高」之後 1 年跌超過 2 成的機率 26%(合理 17%),是風險提醒、不是賣點。"
            "估值燈只當參考,買賣照各區自己的規則。只含現在還在交易的股票,下市股不在內,結果會偏好。歷史統計/回測,不是投資建議。</div></details>")


def box_fund():
    return (_BCSS + "<details class=fvbx><summary>📖 估值燈怎麼看・回測表 ▾</summary>"
            "<div><b>怎麼算</b>:和加權、個股同一套年線乖離法(週收盤距 48 週均線,近 5 年平均 ± 1σ / 2σ);資料不足 2 年不亮燈(—)。"
            "小字是合理價;滑鼠移到燈上看 5 個價格。詳細(高股息的殖利率法、股息、存股試算)看上方「💰 估值・股息・存股」。</div>"
            "<b>怎麼買最好(回測 2011~2026,每週買進、含息、扣成本 0.47%)</b>:<b>打算抱 1 年 → 估值燈「便宜」以下就分批買,不用等 6/6</b>;"
            "只抱半年 → 等 6/6 持有中再買;<b>6/6 出場中又不便宜 → 先不要買</b>(半年後只有 +0.3~1.2%)。主畫面「ETF / 基金」按鈕出現 🔔 = 市值型 / 高股息型有便宜可分批買的。"
            "<div class=fvw><table><tr><th style='white-space:normal'>類型(持有 1 年)</th><th>隨便哪週買</th><th>便宜以下買</th><th>6/6 出場中<br>+不便宜</th></tr>"
            "<tr><td>市值型(10 檔)</td><td>+21.9% / 80% / 3.3</td><td><b>+32.3% / 93% / 8.5</b></td><td>+9.7% / 51% / 2.9</td></tr>"
            "<tr><td>高股息型(11 檔)</td><td>+15.9% / 77% / 3.6</td><td><b>+25.5% / 96% / 3.1</b></td><td>+4.7% / 57% / 1.9</td></tr>"
            "<tr><td>其他 ETF(43 檔)</td><td>+13.7% / 64% / 2.6</td><td>+20.9% / 75% / 3.0</td><td>+12.4% / 61% / 2.7</td></tr>"
            "<tr><td>基金(96 檔)</td><td>+18.6% / 74% / 2.4</td><td><b>+27.7% / 81% / 3.7</b></td><td>+9.3% / 50% / 2.3</td></tr></table></div>"
            "<div>格式 = 平均 / 勝率 / 賺賠比(賺的平均 ÷ 賠的平均)。便宜的機會集中在 2015、2018、2022、2025 幾次股災,獨立樣本只有 4~5 次;每週一筆、持有 1 年,相鄰筆數高度重疊;"
            "便宜後 1 年內平均還會再跌約 12%(很便宜約 17%),要分批;只含現在還在的基金 / ETF(下市清算的不在內),結果偏好。</div>"
            "<b>其他回測</b><div class=fvw><table class=fvf><tr><th>對象</th><th>燈號</th><th>1 年後</th></tr>"
            f"<tr><td>大盤指數(2006 起)</td><td>{fvp_('便宜')}</td><td><b>上漲 86%</b>(平均 74%)</td></tr>"
            f"<tr><td>大盤指數</td><td>{fvp_('非常高')}</td><td>+11.7%(不是賣點)</td></tr>"
            f"<tr><td>高股息 ETF 11 檔(真實股息 2009 起)</td><td>{fvp_('便宜')}</td><td><b>+22%</b>、上漲 97%</td></tr>"
            f"<tr><td>高股息:年線乖離+殖利率都便宜</td><td>{fvp_('便宜')}</td><td><b>+23.8%</b>、上漲 100%(60 次)</td></tr>"
            f"<tr><td>高股息:只有殖利率便宜</td><td>—</td><td>半年 +3.4%、59%(殖利率陷阱)</td></tr></table></div>"
            "<div>海外、債券型 ETF 和基金沒有另外回測,只當參考。歷史統計/回測,不是投資建議。</div></details>")


def cnt_badge(n, text, tip="", wait=True):
    """主畫面按鈕上的「符合檔數」燈:有符合 → 米底棕字(等 6/6,不搶紅燈)或紅底(6/6 持有中);0 檔 → 灰字不亮"""
    if not n: return f"<span title='{tip}' style='display:inline-block;margin-left:5px;padding:0 7px;border-radius:999px;background:#e9ecef;color:#8a929a;font-size:11.5px;font-weight:700;vertical-align:1px'>{text}</span>"
    return (f"<span title='{tip}{'。米色 = 有符合,但大盤 6/6 出場中,先觀察不買' if wait else ''}' style='display:inline-block;margin-left:5px;padding:0 8px;border-radius:999px;{'background:#fffaf0;color:#8a6116;border:1px solid #e3c993' if wait else 'background:#e60000;color:#fff'};"
            f"font-size:11.5px;font-weight:800;vertical-align:1px'>{text}</span>")


def since(A, code, i):
    """訊號在第 i 列 → 隔天開盤買,(到最新收盤的報酬, 期間最高, 期間最低, 進場日);還原價 = 含息,沒扣成本。還沒進場回 None"""
    C, O = A["c"][code], A["o"][code]; j = i + 1
    if i < 0 or j >= len(C): return None
    e = O.iloc[j] if O.iloc[j] == O.iloc[j] and O.iloc[j] > 0 else C.iloc[j]; x = C.iloc[j:].dropna()
    if not len(x) or not e > 0: return None
    return float(x.iloc[-1] / e - 1), float(x.max() / e - 1), float(x.min() / e - 1), C.index[j]


SINCE_TIP = "訊號隔天開盤買進,到最新收盤賺賠多少(含息,沒扣成本);小字 = 買進後收盤最高 / 最低時的賺賠。6/6 出場中照規則不買,這裡只是假設有買的參考"


def since_td(A, code, i, h="title"):
    z = since(A, code, i)
    if not z: return f"<td data-v='-999' {h}='{SINCE_TIP}'><small style='color:#888'>明天開盤<br>才進場</small></td>"
    r, mx, mn, d = z; p0 = lambda v: f"{v * 100:+.0f}%" if abs(v) >= .005 else "0%"; col = lambda v: "#c0392b" if v > 0 else "#2e9e5b" if v < 0 else "#888"
    return (f"<td data-v='{r * 100:.2f}' {h}='{d:%Y/%m/%d} 開盤買進。{SINCE_TIP}' style='white-space:nowrap'><b style='color:{col(r)}'>{r * 100:+.1f}%</b>"
            f"<br><small style='color:#888;font-size:11px'>高 {p0(mx)}・低 {p0(mn)}</small></td>")


def buy_badge(text, tip=""):
    """主畫面按鈕上的紅色「買進」提示(和轉弱布局同樣式)"""
    return (f"<span title='{tip}' style='display:inline-block;margin-left:6px;padding:0 8px;border-radius:999px;background:#e60000;color:#fff;"
            f"font-size:11.5px;font-weight:800;vertical-align:1px;box-shadow:0 0 0 2px rgba(230,0,0,.25)'>{text}</span>")
