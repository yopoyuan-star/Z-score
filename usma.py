"""台股加權 + 美股四大指數 MA 通道狀態(台股/道瓊/S&P500/那斯達克/費半)→ 一張卡片;另附動態日/週/月 KD 狀態與 K 值連升/連降天數。
規則與 MA220/240 頁相同:收盤 > MA×1.02 → 買進;收盤 < 下緣 → 賣出;每次跨越觸發一次。
台股下緣 MA×0.985、收盤確認當天即為訊號;美股下緣 MA×0.99、連續 3 天才是訊號。抓不到資料時顯示『暫無資料』。
均線方向:MA 與 20 個交易日前相比 > +0.5% 上彎、< −0.5% 下彎,其餘走平(標在指數名稱旁)。"""
import json
import time
import urllib.request
import pandas as pd

INDICES = [("台股加權", "%5ETWII", 220), ("道瓊", "%5EDJI", 220), ("S&P 500", "%5EGSPC", 220), ("那斯達克", "%5EIXIC", 240), ("費半 SOX", "%5ESOX", 220)]
RULE = {"台股加權": (0.015, 1)}          # 各指數 (下緣幅度, 連續天數);未列出的用美股預設 (DN_BAND, DAYS)
UP_BAND, DN_BAND, DAYS = 0.02, 0.01, 3
UP, DOWN = "#d9534f", "#2e9e5b"
SLOPE_DAYS, FLAT = 20, 0.005           # 均線方向:比較 20 個交易日前,變化在 ±0.5% 內視為走平


def latest_rows(sym):
    """Yahoo 長區間日線(range=3y/10y)常晚 1 天才補上最新一根 → 用 range=5d 的日K 與即時報價(meta)補。
    回傳 DataFrame(High/Low/Close/Volume,index=美東交易日),失敗回傳空表"""
    rows = {}
    for host in ("query1", "query2"):
        try:
            url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"
            r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))["chart"]["result"][0]
            q = r["indicators"]["quote"][0]; tz = r.get("meta", {}).get("exchangeTimezoneName") or "America/New_York"
            for i, t in enumerate(r.get("timestamp") or []):
                d = pd.Timestamp(t, unit="s").tz_localize("UTC").tz_convert(tz).normalize().tz_localize(None)
                c = q["close"][i]
                if c is not None and q["high"][i] is not None and q["low"][i] is not None:
                    rows[d] = dict(High=float(q["high"][i]), Low=float(q["low"][i]), Close=float(c), Volume=float(q["volume"][i] or 0) if q.get("volume") else None)
            mt = r.get("meta", {})
            if mt.get("regularMarketPrice") and mt.get("regularMarketTime"):
                now = pd.Timestamp(mt["regularMarketTime"], unit="s").tz_localize("UTC").tz_convert(tz)
                d = now.normalize().tz_localize(None)
                if d not in rows and now.hour >= 16 and mt.get("regularMarketDayHigh") and mt.get("regularMarketDayLow"):   # 收盤後才補,避免盤中半根
                    rows[d] = dict(High=float(mt["regularMarketDayHigh"]), Low=float(mt["regularMarketDayLow"]), Close=float(mt["regularMarketPrice"]),
                                   Volume=float(mt.get("regularMarketVolume") or 0))
            break
        except Exception as e:
            print("Yahoo 最新日K 失敗", sym, host, e)
    return pd.DataFrame.from_dict(rows, orient="index").sort_index() if rows else pd.DataFrame()


def add_latest(df, sym, cols=("High", "Low", "Close", "Volume")):
    """把 latest_rows 裡比 df 新的交易日接到 df 後面(只補新日期,不改舊資料)"""
    try:
        x = latest_rows(sym)
        if len(x) and df is not None and len(df):
            x = x[x.index > df.index[-1]]
            if len(x):
                x = x[[c for c in cols if c in df.columns and c in x.columns]]
                print(f"Yahoo {sym} 長區間日線只到 {df.index[-1]:%m/%d},用即時資料補 {', '.join(f'{d:%m/%d}' for d in x.index)}")
                df = pd.concat([df, x.astype(float)]).sort_index()
    except Exception as e:
        print("補最新日K 失敗", sym, e)
    return df


def fetch(sym, retries=2):
    err = None
    for _ in range(retries + 1):
        for host in ("query1", "query2"):
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=3y&interval=1d"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                r = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
                s = pd.Series(r["indicators"]["quote"][0]["close"], dtype=float,
                              index=pd.to_datetime(r["timestamp"], unit="s").normalize())
                s = s[~s.index.duplicated(keep="last")].dropna()
                if len(s) > 300:
                    return add_latest(s.to_frame("Close"), sym, cols=("Close",))["Close"]
            except Exception as e:
                err = e
        time.sleep(3)
    print("美股抓取失敗", sym, err)
    return None


def fetch_ohlc(sym, retries=2):
    """10 年日線開高低收(動態 KD 用);失敗回傳 None"""
    err = None
    for _ in range(retries + 1):
        for host in ("query1", "query2"):
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=10y&interval=1d"
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                r = json.load(urllib.request.urlopen(req, timeout=30))["chart"]["result"][0]
                q = r["indicators"]["quote"][0]
                df = pd.DataFrame({"High": q["high"], "Low": q["low"], "Close": q["close"], "Volume": q.get("volume") or [None] * len(q["close"])}, dtype=float,
                                  index=pd.to_datetime(r["timestamp"], unit="s").normalize())
                df = df[~df.index.duplicated(keep="last")].dropna(subset=["High", "Low", "Close"])
                if len(df) > 300:
                    return add_latest(df, sym)
            except Exception as e:
                err = e
        time.sleep(3)
    print("指數抓取失敗", sym, err)
    return None


def kd_info(df, look=80):
    """動態日/週/月 KD:狀態(金叉/死叉)、K 值、K 與前一日動態 K 相比的連升/連降天數"""
    from model import dynamic_kd, W_BAR, M_BAR, W_WINDOW
    spec = {"日": (1, None), "週": (W_BAR, W_WINDOW), "月": (M_BAR, None)}
    out = {}
    for kind, (bar, win) in spec.items():
        ks = []
        for i in range(look + 1):
            try:
                ks.append(dynamic_kd(df, bar, win, upto=len(df) - i, kind=kind)["K"])
            except Exception:
                break
        cur = dynamic_kd(df, bar, win, kind=kind)
        up = len(ks) > 1 and ks[0] > ks[1]
        n = 0
        for a, b in zip(ks, ks[1:]):
            if (a > b) == up and a != b:
                n += 1
            else:
                break
        out[kind] = dict(K=cur["K"], D=cur["D"], gold=cur["K"] > cur["D"], up=up, n=n)
    return out


def kd_html(kd):
    parts = []
    for kind, v in kd.items():
        st = f"<i style='font-style:normal;font-weight:700;color:{UP if v['gold'] else DOWN}'>{'金叉' if v['gold'] else '死叉'}</i>"
        ar = f"<i style='font-style:normal;color:{UP if v['up'] else DOWN}'>{'↑升' if v['up'] else '↓降'}{v['n']}</i>"
        parts.append(f"<span title='動態{kind}KD K {v['K']:.1f} / D {v['D']:.1f}'>{kind} {st} {ar}</span>")
    return "<small class=uskd>" + "・".join(parts) + "</small>"


def streak(f):
    return f.groupby((~f).cumsum()).cumsum()


def analyze(close, n, dn=DN_BAND, days=DAYS):
    ma = close.rolling(n).mean()
    ua, ub = streak(close > ma * (1 + UP_BAND)), streak(close < ma * (1 - dn))
    sig = pd.Series("", index=close.index)
    sig[ua == days], sig[ub == days] = "買進", "賣出"
    sg = sig[sig != ""]
    slope = ma.iloc[-1] / ma.iloc[-1 - SLOPE_DAYS] - 1 if len(ma.dropna()) > SLOPE_DAYS else float("nan")
    return dict(slope=slope, date=close.index[-1], close=close.iloc[-1], ma=ma.iloc[-1], dev=close.iloc[-1] / ma.iloc[-1] - 1,
                ua=int(ua.iloc[-1]), ub=int(ub.iloc[-1]), n=n, ma_s=ma, sig_s=sig,
                sig=sg.iloc[-1] if len(sg) else "", sig_date=sg.index[-1] if len(sg) else None)


def _hv(x0, x1, w, labels):
    """圖表滑鼠提示(和主網頁 HV_JS 共用):放在 <svg> 上的 data-hv 屬性,每個點一段文字,換行用 \\n"""
    import html as _h, json as _j
    return ' data-hv="' + _h.escape(_j.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": ""}, ensure_ascii=False)) + '"'


def chart_svg(close, ma, sig, dn, days=120, W=300, H=78, lvl=None):
    """近 days 日:收盤(藍)、年線(紫)、上緣 MA×1.02 / 下緣 MA×(1−dn)(虛線),買賣訊號點"""
    c, m = close.iloc[-days:], ma.reindex(close.index).iloc[-days:]
    up, lo = m * (1 + UP_BAND), m * (1 - dn)
    vals = pd.concat([c, up, lo] + ([pd.Series([lvl[0]])] if lvl else [])).dropna()
    if len(c) < 10 or vals.empty:
        return ""
    vmin, vmax = float(vals.min()), float(vals.max())
    L, R, T, B = 2, 80 if lvl else 70, 4, 12
    pw, ph = W - L - R, H - T - B
    x = lambda i: L + i / (len(c) - 1) * pw
    y = lambda v: T + (vmax - v) / ((vmax - vmin) or 1) * ph
    def line(sr, col, dash="", w=1.2):
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(sr.values) if v == v)
        return f"<polyline points='{pts}' fill='none' stroke='{col}' stroke-width='{w}'{f' stroke-dasharray={chr(39)}{dash}{chr(39)}' if dash else ''}/>"
    sg = sig.reindex(c.index)
    _lab = []
    for i, (d_, v_) in enumerate(c.items()):
        mv = m.iloc[i]
        t_ = f"{d_:%Y/%m/%d}\n收盤 {v_:,.2f}"
        if mv == mv:
            t_ += f"\n年線 {mv:,.0f}(離 {v_ / mv - 1:+.1%})\n上緣 {up.iloc[i]:,.0f}・下緣 {lo.iloc[i]:,.0f}"
        if lvl: t_ += f"\n大量低 {lvl[0]:,.0f}"
        if sg.iloc[i] in ("買進", "賣出"): t_ += f"\n● {sg.iloc[i]}訊號"
        _lab.append(t_)
    o = [f"<svg{_hv(L, L + pw, W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px' font-size='9'>",
         line(up, UP, "3 2", 1), line(lo, DOWN, "3 2", 1), line(m, "#8e44ad", "", 1.1), line(c, "#1565c0", "", 1.4)]
    for i, (d, v) in enumerate(sg.items()):
        if v in ("買進", "賣出"):
            o.append(f"<circle cx='{x(i):.1f}' cy='{y(float(c.iloc[i])):.1f}' r='3' fill='{UP if v == '買進' else DOWN}' stroke='#fff'><title>{v} {d:%Y-%m-%d}</title></circle>")
    labs = [[y(float(up.iloc[-1])) + 3, UP, f"上緣 {float(up.iloc[-1]):,.0f}"], [y(float(m.iloc[-1])) + 3, "#8e44ad", f"年線 {float(m.iloc[-1]):,.0f}"],
            [y(float(lo.iloc[-1])) + 3, DOWN, f"下緣 {float(lo.iloc[-1]):,.0f}"]]
    if lvl:                                                # 半年最大量週低點警示線(紅=警示、橘=未爆量、綠=守住)
        yl = y(lvl[0])
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{yl:.1f}' y2='{yl:.1f}' stroke='{lvl[1]}' stroke-width='1.6' stroke-dasharray='6 3'><title>半年最大量週低點 {lvl[0]:,.0f}</title></line>")
        labs.append([yl + 3, lvl[1], f"大量低 {lvl[0]:,.0f}"])
    labs.sort(key=lambda t: t[0])
    for k in range(1, len(labs)):                          # 標籤至少間隔 9px,避免重疊
        labs[k][0] = max(labs[k][0], labs[k - 1][0] + 9)
    over = labs[-1][0] - (H - B + 6)
    if over > 0:
        for t in labs: t[0] -= over
    for yy, col, lab in labs:
        o.append(f"<text x='{W - R + 2}' y='{max(yy, 8):.1f}' fill='{col}' font-weight='{700 if lab.startswith('大量') else 400}'>{lab}</text>")
    o.append(f"<circle cx='{x(len(c) - 1):.1f}' cy='{y(float(c.iloc[-1])):.1f}' r='2.5' fill='#1565c0'/>")
    o.append(f"<text x='{L}' y='{H - 2}' fill='#999'>{c.index[0]:%m/%d}</text><text x='{L + pw}' y='{H - 2}' text-anchor='end' fill='#999'>{c.index[-1]:%m/%d}</text></svg>")
    return "".join(o)


VOL_HOT = {"台股加權", "道瓊"}                         # 這兩個要「爆量 ≥1.5 倍」跌破才算紅燈;S&P/NASDAQ/費半跌破就紅燈
VOL_SRC = {"%5ESOX": "SOXX"}                          # 費半指數沒有成交量 → 用費半 ETF SOXX 的量找大量週


def bigvol(df, vdf=None, W=26):
    """近半年(26 週,不含本週)最大量週 → (那週低點, 週, 日均量倍數, 是否跌破, 收盤距低點)"""
    v = (vdf if vdf is not None else df).get("Volume") if isinstance(vdf if vdf is not None else df, pd.DataFrame) else None
    if v is None:
        return None
    v = v.dropna(); v = v[v > 0]
    if len(v) < 60:
        return None
    lw = df["Low"].resample("W-FRI").min(); vs = v.resample("W-FRI").sum(); vn = v.resample("W-FRI").count()
    w = pd.DataFrame({"low": lw, "v": vs, "n": vn}).dropna(); w = w[w["n"] > 0]
    if len(w) < W + 2:
        return None
    win = w.iloc[-W - 1:-1]                                   # 不含本週(可能還沒收完)
    k = win["v"].idxmax(); avg = win["v"] / win["n"]
    ratio = float(avg[k] / avg.median()) if avg.median() > 0 else float("nan")
    low = float(win.loc[k, "low"]); cl = float(df["Close"].iloc[-1])
    return dict(low=low, wk=k - pd.Timedelta(days=4), ratio=ratio, broken=cl < low, gap=cl / low - 1)


def bigvol_html(name, b):
    if not b:
        return "<small style='color:#999'>📊 半年最大量週:量資料不足</small>"
    need = name in VOL_HOT; hot = b["ratio"] == b["ratio"] and b["ratio"] >= 1.5
    if b["broken"] and (hot or not need):
        st, c = f"<b style='color:#fff;background:#c40000;padding:0 5px;border-radius:4px'>跌破 {b['gap']:+.1%}</b>", "#c40000"
    elif b["broken"]:
        st, c = f"<b style='color:#b07d00'>跌破 {b['gap']:+.1%}(未爆量,黃燈)</b>", "#b07d00"
    else:
        st, c = f"<b style='color:#2e7d32'>守住 {b['gap']:+.1%}</b>", "#2e7d32"
    rule = "需爆量≥1.5倍才算紅燈" if need else "跌破即警示"
    return (f"<small style='border-left:3px solid {c};padding-left:5px;margin-top:2px'>📊 半年最大量週 {b['wk']:%m/%d}(x{b['ratio']:.1f}"
            f"{'・爆量' if hot else ''})低點 <b>{b['low']:,.0f}</b> → {st}<span style='color:#999'>({rule})</span></small>")


LAST_FOUR = {}
FOUR_S = {}                                    # 四指數每日離年線 %(亮度軌跡用)
FOUR = {"台股加權": "台股", "S&P 500": "S&P", "那斯達克": "NASDAQ", "費半 SOX": "費半"}


def four_html(four):
    """四指數(台股/S&P/NASDAQ/費半)站上各自年線的數量:任一跌破就是轉弱警示"""
    if len(four) < 4:
        return "<div class=usr style='border-bottom:1.5px solid #f0a040'><b>四指數站上年線</b><small>資料不足(" + str(len(four)) + "/4)</small></div>"
    k = sum(v >= 0 for v in four.values())
    chips = " ".join(f"<span style='white-space:nowrap;color:{UP if four[nm] >= 0 else DOWN};font-weight:700'>{'✔' if four[nm] >= 0 else '✘'}{FOUR[nm]} {four[nm] * 100:+.1f}%</span>"
                     for nm in FOUR if nm in four)
    msg = ("全部站上:多頭環境,正常持有" if k == 4 else
           f"有 {4 - k} 個在年線下:轉弱警示,回測上「任一跌破就減碼、4/4 才進場」近 20 年最大回撤由 −27% 降到 −20%")
    bg = "#fde2e1" if k == 4 else "#fff8d6" if k >= 2 else "#e6f4ea"
    return (f"<div class=usr style='background:{bg};border-radius:6px;padding:4px 6px;margin-bottom:6px'>"
            f"<b>四指數站上年線 <span style='font-size:16px;color:{UP if k == 4 else DOWN}'>{k}/4</span></b>"
            f"<small>{chips}</small><small>{msg}</small>"
            "<small style='color:#999'>台股 MA220、S&P MA220、NASDAQ MA240、費半 MA220(同下方各卡)。回測 1999~2026:4/4 才持有台股、少一個就出場,"
            "年化 7.9%、最大回撤 −28%;只看台股年線 6.8%、−33%;一直持有 6.4%、−66%(不含股息)。</small></div>")


def _bv(df, sym, fetcher):
    try:
        vd = fetcher(VOL_SRC[sym]) if sym in VOL_SRC else None
        return bigvol(df, vd)
    except Exception as e:
        print("半年最大量週失敗", sym, e)
        return None


LAST_SIG = {}                                             # card() 算完後:各指數最近一次買賣訊號(主畫面「籌碼・均線區」用)
SHORT = {"台股加權": "台股", "S&P 500": "S&P", "費半 SOX": "費半"}


def sig_chips():
    """主畫面用:台股、道瓊、S&P、那斯達克、費半 目前的均線訊號(紅 = 買進、綠 = 賣出;3 天內剛出現的加「新」)"""
    o = ""
    for k, _, _ in INDICES:
        z = LAST_SIG.get(k)
        if not z or not z["sig"]: continue
        buy = z["sig"] == "買進"; c = UP if buy else DOWN; new = (z["date"] - z["day"]).days <= 3
        st = (f"background:{c};color:#fff;border:1px solid {c}" if new else f"background:#fff;color:{c};border:1px solid {c}66")
        tip = f"{k}:{z['day']:%Y/%m/%d} 出現{z['sig']}訊號,目前{'高於' if z['dev'] >= 0 else '低於'} MA{z['n']} {abs(z['dev']) * 100:.1f}%。" + ("還沒出現相反的訊號,維持" + ("持有" if buy else "空手"))
        o += f"<span title='{tip}' style='display:inline-block;margin:2px 0 2px 3px;padding:0 6px;border-radius:999px;font-size:11.5px;font-weight:700;white-space:nowrap;{st}'>{SHORT.get(k, k)} {z['sig']} {z['day']:%m/%d}{' 新' if new else ''} <small style='font-weight:600;opacity:.85'>{z['dev'] * 100:+.1f}%</small></span>"
    return o


def card(fetcher=fetch_ohlc):
    """回傳 (標題, html)"""
    rows, latest, four = [], None, {}
    LAST_SIG.clear()
    for name, sym, n in INDICES:
        df = fetcher(sym)
        s = None if df is None else (df["Close"] if isinstance(df, pd.DataFrame) else df)
        if s is None or len(s) < n + 10:
            rows.append(f"<div class=usr><b>{name}</b><small>暫無資料</small></div>")
            continue
        dn, days = RULE.get(name, (DN_BAND, DAYS))
        a = analyze(s, n, dn, days)
        latest = a["date"] if latest is None or a["date"] > latest else latest
        if name in FOUR: four[name] = a["dev"]; FOUR_S[name] = (s / a["ma_s"] - 1).dropna()
        LAST_SIG[name] = dict(sig=a["sig"], day=a["sig_date"], dev=a["dev"], n=n, date=a["date"], ua=a["ua"], ub=a["ub"])
        col = UP if a["dev"] >= 0 else DOWN
        state = (f"連續 {a['ua']} 天站上 MA+{UP_BAND:.0%}" if a["ua"] else
                 f"連續 {a['ub']} 天跌破 MA-{dn * 100:g}%" if a["ub"] else "通道內")
        state += f"<span style='color:#999'>(規則:{'當天' if days == 1 else f'連 {days} 天'}・下緣 MA-{dn * 100:g}%)</span>"
        sc = (UP if a["sig"] == "買進" else DOWN) if a["sig"] else "inherit"
        last = f"最近訊號 <i style='font-style:normal;color:{sc};font-weight:700'>{a['sig']}</i> {a['sig_date']:%Y-%m-%d}" if a["sig"] else "近三年無訊號"
        sl = a["slope"]
        trend = ("" if sl != sl else
                 f"<span title='MA{n} 近 {SLOPE_DAYS} 個交易日 {sl * 100:+.2f}%' style='display:inline;font-size:11px;font-weight:700;margin-left:4px;color:"
                 + (f"{UP}'>↗上彎" if sl > FLAT else f"{DOWN}'>↘下彎" if sl < -FLAT else "#888'>→走平") + "</span>")
        bv = _bv(df, sym, fetcher) if isinstance(df, pd.DataFrame) else None
        lvl = None
        if bv:
            need = name in VOL_HOT; hot = bv["ratio"] == bv["ratio"] and bv["ratio"] >= 1.5
            lvl = (bv["low"], "#c40000" if bv["broken"] and (hot or not need) else "#e69500" if bv["broken"] else "#2e7d32")
        rows.append(f"<div class=usr><b>{name}{trend}</b><em style='color:{col}'>{a['dev'] * 100:+.2f}%</em>"
                    f"<small>收盤 {a['close']:,.2f}｜MA{n} {a['ma']:,.2f}</small><small>{state}</small><small class=ussig>{last}</small>"
                    + (bigvol_html(name, bv) if isinstance(df, pd.DataFrame) else "")
                    + (kd_html(kd_info(df)) if isinstance(df, pd.DataFrame) else "") + chart_svg(s, a["ma_s"], a["sig_s"], dn, lvl=lvl) + "</div>")
    global LAST_FOUR
    LAST_FOUR = dict(four)
    rows.insert(0, four_html(four))
    title = "台股・美股 MA 通道" + (f"(收盤日 {latest:%Y-%m-%d})" if latest is not None else "")
    return title, rows[0] + "<div class=usdt>" + "".join(rows[1:]) + "</div>"     # 各指數明細預設收起(build.py 的「展開」鈕)
