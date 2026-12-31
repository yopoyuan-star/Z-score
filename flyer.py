"""🚀 飆股候選:股價創 250 日新高 + 營收創歷史新高 + 20 日漲 > 20%(今天三條件都成立)
加分:股本 < 10 億、投信 20 日買超 > 股本 1%、外資 20 日買超 > 股本 1%
資料:data/stk(股價)、data/rev.csv.gz(月營收)、data/chip(法人、股本)、data/stk/industry.json
"""
import glob
import html as _h
import json

import numpy as np
import pandas as pd
import goodbad, exitwatch

# 2026-12 回測(2013~2026,每 5 天取樣,日均額 ≥ 2,000 萬、股價 ≥ 10 元;報酬未扣成本)
BT = ("回測 2013~2026:隨便挑一檔,之後 60 日內曾漲 50% 的機率 6.7%、持有 120 日漲 > 50% 的機率 7.9%。"
      "<b>三條件都成立</b>:60 日內曾漲 50% 的機率 23%(3.4 倍)、120 日平均 +17.4%、漲 > 50% 的機率 19%;"
      "再加<b>股本 < 10 億</b>:120 日平均 +30%;加<b>投信 20 日買超 > 股本 1%</b>:+20%。前後兩段(2013~19、2020~26)都有效。"
      "<br><b style='color:#c62828'>建議出場規則:停損 −10%;收盤漲到 +15%(保本觸發價)後,停損上移到 +8%(只往上不往下);買進滿 90 個交易日後,收盤跌破 60 日線出場。</b>"
      "回測每筆平均 +11.3%、勝率 50%、中位數 +0.1%、最差一成 −13%、平均持有 44 天。"
      "對照:不停損抱 60 天 +12.1% 但最差一成 −23%;−8% 停損勝率只有 31%;漲到 +15~20% 就全部賣掉勝率五成但每筆只剩 +3.5~5%(抱不住飆股)。"
      "只看股價(20 日漲 > 40%)勝率只剩 41%,營收創新高是能不能續漲的關鍵;盤整不動、跌深的股票成為飆股的機率反而低於平均。")


def _rev_hi():
    """各股最新一筆月營收,是否創歷史新高(資料 2010 起)"""
    r = pd.read_csv("data/rev.csv.gz", dtype={"code": str}).dropna(subset=["rev"]).sort_values(["code", "ym"])
    r["hi"] = r.rev >= r.groupby("code").rev.cummax()
    r["hi12"] = r.groupby("code").rev.transform(lambda x: x >= x.rolling(12, min_periods=12).max())
    r["n"] = r.groupby("code").cumcount() + 1
    last = r.groupby("code").tail(1).set_index("code")
    return last


def _chip(cols):
    fs = sorted(glob.glob("data/chip/2*.csv.gz"))[-2:]
    d = pd.concat([pd.read_csv(f, dtype={"code": str}, usecols=["date", "code", "fi", "it", "sh"]) for f in fs])
    d = d[d.code.isin(cols)]; d["date"] = pd.to_datetime(d.date)
    P = {k: d.pivot_table(index="date", columns="code", values=k, aggfunc="last") for k in ("fi", "it", "sh")}
    sh = P["sh"].ffill().iloc[-1]
    fi20 = P["fi"].fillna(0).iloc[-20:].sum() / sh
    it20 = P["it"].fillna(0).iloc[-20:].sum() / sh
    return sh, fi20, it20, P["fi"].index[-1]


def _etfcell(lst):
    if not lst: return "<span class=sm>—</span>"
    tip = "\n".join(f"{c} {_h.escape(n)} {w:.2f}%({d})" for c, n, w, d in lst)
    a = " ".join(f"<a href='https://www.moneydj.com/etf/x/basic/basic0007b.xdjhtm?etfid={c}.tw' target=_blank rel=noopener class=fye>{c} <b>{w:.1f}%</b></a>" for c, n, w, d in lst[:3])
    return f"<span title='{tip}'>{a}" + (f" <small class=sm>等 {len(lst)} 檔</small>" if len(lst) > 3 else "") + "</span>"


def page_html(A=None, EH=None, paused=False):
    try:
        import nkcard, fvlamp, exdiv
        A = A or nkcard.load(years=2)
        FV = fvlamp.get()                                      # 估值燈(年線乖離法)
        # 🏆 最佳組合 = 估值燈「非常高」(漲勢最強)+ 大盤 6/6 持有中
        #   回測 2011~2026(照各自出場規則、扣成本):飆股 +18.3%、勝率 51%、賺賠比 4.0(468 筆);平台 +13.5%、54%、2.7(211 筆)
        hi_ = lambda c: bool(FV.get(c)) and FV[c][0] > 2
        btag = lambda c: ((" <span class=fywait title='大盤 6/6 出場中:暫停進場。估值燈非常高,等 6/6 恢復持有後優先看'>🏆⏸ 等大盤</span>" if hi_(c) else
                           " <span class='fywait fywl' title='大盤 6/6 出場中:暫停進場。估值燈不是非常高,等 6/6 恢復後排在 🏆 後面'>⏸ 等大盤</span>") if paused else "" if not hi_(c)
                          else " <span class=fybest title='估值燈「非常高」(漲勢最強)+ 大盤 6/6 持有中;回測飆股每筆 +18.3%、賺賠比 4.0,平台 +13.5%、2.7'>🏆 最佳組合</span>")
        C, raw, AMT = A["c"], A["raw"], A["amt"]
        ind = json.load(open("data/stk/industry.json", encoding="utf-8"))
        try:
            names = json.load(open("data/stk/names.json", encoding="utf-8"))
        except Exception:
            names = {}
        amt20 = AMT.rolling(20, min_periods=15).mean()
        liq = (amt20 >= 2e7) & (raw >= 10)
        hi250 = C >= C.rolling(250, min_periods=200).max()
        r20 = C / C.shift(20) - 1
        rv = _rev_hi()
        okrev = pd.Series(False, index=C.columns)
        k_ = [c for c in C.columns if c in rv.index]
        okrev[k_] = (rv.loc[k_, "hi"] & (rv.loc[k_, "n"] >= 24)).values          # 至少 2 年營收資料才算「歷史新高」
        cond = hi250 & (r20 > 0.2) & liq & okrev.reindex(C.columns).values
        last = C.index[-1]
        # 名單 = 近 20 個交易日內出現訊號(前 20 天沒出現過的第一天 = 進場日),且還沒觸發出場(停損 −10%,漲 +15% 後停損上移到 +8%)
        WIN = 20
        today = cond.iloc[-1]
        codes, EVI = [], {}
        cv = C.to_numpy(); TT0 = len(C); cnd = cond.to_numpy()
        for j, c in enumerate(C.columns):
            last_ = -999; i0 = None                                        # 和回測一樣:訊號後 20 個交易日內不重複算,之後再符合 = 新訊號
            for i_ in np.where(cnd[:, j])[0]:
                if i_ - last_ >= 20: last_ = i_
            if last_ < TT0 - WIN: continue
            i0 = last_                                                     # 最近一次訊號
            p0 = cv[i0, j]; ok = True; trig_ = False
            for t_ in range(i0 + 1, TT0):
                x_ = cv[t_, j]
                if x_ != x_: continue
                if x_ >= p0 * 1.15: trig_ = True
                if x_ < p0 * (1.08 if trig_ else 0.9): ok = False; break
            if ok: codes.append(c); EVI[c] = i0
        # ── 平台突破:整理 15 日(收盤高低差 < 20%)→ 收盤突破前 60 日最高收盤、量 = 前 20 日均量 1.5~2 倍 → 之後 3 天收盤都沒跌回突破價;+ 營收創 12 個月新高
        V = A["v"].reindex(C.index)
        pmax60 = C.rolling(60, min_periods=54).max().shift(1)
        rg15 = C.rolling(15, min_periods=14).max().shift(1) / C.rolling(15, min_periods=14).min().shift(1) - 1
        lo15 = C.rolling(15, min_periods=14).min().shift(1)
        vr = V / V.rolling(20, min_periods=18).mean().shift(1)
        ok12 = pd.Series(False, index=C.columns)
        ok12[k_] = rv.loc[k_, "hi12"].fillna(False).astype(bool).values
        brk = (rg15 < 0.2) & (C > pmax60) & (vr >= 1.5) & (vr < 2) & liq
        TT = len(C); pb = {}
        for b in range(1, 13):                                            # 近 12 個交易日內的突破(最近的一次)
            i = TT - 1 - b
            hit = brk.iloc[i]
            for c in hit[hit].index:
                if c in pb or not ok12.get(c, False): continue
                lvl = float(pmax60[c].iloc[i])
                after = C[c].iloc[i + 1:].to_numpy()
                if np.all(after >= lvl):
                    pb[c] = dict(i=i, lvl=lvl, held=b, lo=float(lo15[c].iloc[i]), vr=float(vr[c].iloc[i]))
        fly20 = cond.iloc[-21:].any()                                     # 近 20 天曾符合飆股候選 → ⭐
        allc = sorted(set(codes) | set(pb))
        sh, fi20, it20, cd = _chip(allc) if allc else (pd.Series(dtype=float),) * 3 + (None,)
        P = getattr(nkcard, "PARTS", {}) or {}
        if EH is None:
            try:
                import etfhold
                EH = etfhold.by_stock()                                  # 股票 → 持有它的 ETF(權重大到小)
            except Exception as e:
                print("ETF 持股讀取失敗", e); EH = {}
        rows = []
        for c in codes:
            first = C.index[EVI[c]]; k = TT0 - 1 - EVI[c]                   # k = 訊號後第幾個交易日(0 = 今天)
            cap = sh.get(c, np.nan) * 10 / 1e8
            f_it = it20.get(c, np.nan); f_fi = fi20.get(c, np.nan)
            plus = [t for t, v in (("小股本", cap < 10), ("投信買", f_it > 0.01), ("外資買", f_fi > 0.01)) if v]
            n3 = ""
            try:
                if P and c in P["U"].columns:
                    u_ = int(P["U"][c].iloc[-1]); cc = [int(P[q][c].iloc[-1]) for q in ("c1", "c2", "c3")]
                    n3 = f"{u_ and sum(cc)}/3"
            except Exception:
                pass
            x = rv.loc[c]
            # 出場規則價位(實際股價):進場 = 首次符合那天收盤;停損 −10%;收盤漲到 +15% 後停損上移到 +8%;滿 90 天後跌破 60 日線出場
            adj = float(raw[c].iloc[-1]) / float(C[c].iloc[-1]) if C[c].iloc[-1] else 1.0
            ent = float(C[c].loc[first]) * adj
            mx = float(C[c].loc[first:].max()) * adj
            ma60 = float(C[c].rolling(60, min_periods=54).mean().iloc[-1]) * adj
            trig = mx >= ent * 1.15
            ex = dict(ent=ent, sl=ent * (1.08 if trig else 0.9), tg=ent * 1.15, trig=trig, ma60=ma60, held=k,
                      ret=float(raw[c].iloc[-1]) / ent - 1 if ent else np.nan, mxr=mx / ent - 1 if ent else np.nan)
            rows.append(dict(**ex, c=c, nm=names.get(c, ""), ind=ind.get(c, ""), px=float(raw[c].iloc[-1]), r20=float(r20[c].iloc[-1]),
                             r5=float(C[c].iloc[-1] / C[c].iloc[-6] - 1), ym=x.ym, yoy=float(x.yoy) if x.yoy == x.yoy else np.nan,
                             cap=cap, it=f_it, fi=f_fi, plus=plus, etf=EH.get(c[1:], []), first=first, days=k, now=bool(today.get(c, False)), amt=float(amt20[c].iloc[-1] / 1e8), n3=n3))
        rows.sort(key=lambda d: (not hi_(d["c"]), d["days"] > 0, -len(d["plus"]), -d["r20"]))
        pc = lambda v: "<td>—</td>" if v != v else f"<td style='color:{'#c0392b' if v > 0 else '#2e9e5b'}'>{v * 100:+.1f}%</td>"
        pp = lambda v: "<td>—</td>" if v != v else f"<td{' style=color:#c0392b;font-weight:700' if v > 0.01 else ''}>{v * 100:+.2f}%</td>"
        tag = {"小股本": "#8e44ad", "投信買": "#c25e00", "外資買": "#1a5fb4"}
        tr = "".join(
            f"<tr{' class=fyhot' if len(d['plus']) >= 2 else ''}>"
            f"<td class=l style='font-weight:700' title='訊號日(進場日);之後還沒觸發停損'>{d['first']:%y/%m/%d}{' 🆕' if d['days'] == 0 else ''}<br><small class=sm>{'今天' if d['days'] == 0 else str(d['days']) + ' 日前'}{'・今天仍符合' if d['now'] and d['days'] else ''}</small></td>"
            f"<td class=l><a href='https://tw.stock.yahoo.com/quote/{d['c'][1:]}.{'TW' if d['c'][0] == 'T' else 'TWO'}/technical-analysis' target=_blank rel=noopener>{d['c'][1:]}</a> {_h.escape(d['nm'])}{btag(d['c'])}{goodbad.tag(d['c'])}</td>"
            f"<td class=l>{_h.escape(d['ind'])}</td>{fvlamp.td(FV.get(d['c']))}<td class=l>" + "".join(f"<span class=fyt style='background:{tag[t]}'>{t}</span>" for t in d["plus"]) + "</td>"
            f"{fvlamp.pxd(d['px'], d['c'])}{exdiv.tds(d['c'])}{pc(d['r5'])}{pc(d['r20'])}<td>{d['ym'][2:].replace('-', '/')}</td>"
            f"<td style='color:#c0392b'>{'—' if d['yoy'] != d['yoy'] else f'{d['yoy']:+.0f}%'}</td>"
            f"<td>{'—' if d['cap'] != d['cap'] else f'{d['cap']:,.1f}'}</td>{pp(d['it'])}{pp(d['fi'])}<td>{d['amt']:.1f}</td>"
            f"<td>{d['ent']:,.2f}</td>"
            f"<td style='color:{'#c0392b' if d['ret'] > 0 else '#2e9e5b'};font-weight:700' title='訊號日收盤到今天;期間最高 {d['mxr'] * 100:+.1f}%'>{d['ret'] * 100:+.1f}%<br><small class=sm>最高 {d['mxr'] * 100:+.1f}%</small></td>"
            f"<td style='color:#2e9e5b;font-weight:700' title='{'已觸發保本:停損上移到進場價 +8%' if d['trig'] else '進場價 −10%'}'>{d['sl']:,.2f}{' 🔒' if d['trig'] else ''}"
            + ("<br><small style='color:#c0392b'>⚠ 已跌破</small>" if d['px'] < d['sl'] else "") + "</td>"
            f"<td title='收盤漲到這裡(進場價 +15%)→ 停損上移到 {d['ent'] * 1.08:,.2f}(+8%)'>{'<span class=sm>已觸發</span>' if d['trig'] else f'{d['tg']:,.2f}'}</td>"
            f"<td title='買進滿 90 天後,收盤跌破 60 日線出場'>{d['ma60']:,.2f}</td>"
            f"<td>{d['n3'] or '—'}</td><td class=l>{_etfcell(d['etf'])}</td></tr>"
            for d in rows)
        n = len(rows); nnew = sum(d["days"] == 0 for d in rows)
        th = ("<tr><th class=l data-t='訊號日 = 進場日(收盤價 = 進場價);🆕 = 今天出現'>訊號日</th><th class=l>股票</th><th class=l>產業</th><th data-t='" + fvlamp.TIP_STOCK.replace("&#10;", " ") + "'>估值燈</th><th class=l data-t='小股本 = 股本 < 10 億;投信買 / 外資買 = 近 20 日買超 > 股本 1%'>加分</th><th>收盤<br><small>今日</small></th>" + exdiv.ths('data-t') + "<th>5 日</th><th>20 日</th>"
              "<th data-t='最新一筆月營收(創歷史新高)'>營收月</th><th>單月<br>年增</th><th>股本<br><small>億</small></th><th data-t='投信近 20 日買賣超 ÷ 股本'>投信<br>20 日</th><th data-t='外資近 20 日買賣超 ÷ 股本'>外資<br>20 日</th>"
              "<th>日均額<br><small>億</small></th><th data-t='訊號日收盤價(實際股價)'>進場價</th><th data-t='訊號日收盤到今天的漲跌(下方 = 期間最高)'>迄今<br>績效</th>"
              "<th data-t='一開始 = 進場價 −10%;收盤漲到 +15% 後上移到 +8%(🔒 = 已上移,只往上不往下)。收盤跌破就賣'>停損價</th>"
              "<th data-t='保本觸發價 = 進場價 +15%;收盤站上後停損上移到 +8%'>保本<br>觸發價</th><th data-t='買進滿 90 天後,收盤跌破 60 日線出場'>60 日線</th>"
              "<th data-t='裸K A 三條件(120 週新高、60 日新高、量縮)符合幾項'>裸K</th><th class=l data-t='持有這檔股票的台股 ETF,依權重大到小列前 3 檔(MoneyDJ 全部持股,每週更新);滑鼠移上去看全部'>相關 ETF<br><small>權重</small></th></tr>")
        # 平台突破表(調整價 → 實際價:用今天的 實際/調整 比例換算突破價與停損價)
        prow = []
        for c, x in pb.items():
            adj = float(raw[c].iloc[-1]) / float(C[c].iloc[-1]) if C[c].iloc[-1] else 1.0
            cap = sh.get(c, np.nan) * 10 / 1e8; f_it = it20.get(c, np.nan); f_fi = fi20.get(c, np.nan)
            plus = [t for t, v in (("小股本", cap < 10), ("投信買", f_it > 0.01), ("外資買", f_fi > 0.01)) if v]
            y_ = rv.loc[c]
            prow.append(dict(c=c, nm=names.get(c, ""), ind=ind.get(c, ""), star=bool(fly20.get(c, False)), held=x["held"], d=C.index[x["i"]],
                             lvl=x["lvl"] * adj, lo=x["lo"] * adj, ed=(C.index[x["i"] + 3] if x["held"] >= 3 else None), ep=(float(C[c].iloc[x["i"] + 3]) * adj if x["held"] >= 3 else np.nan), px=float(raw[c].iloc[-1]), vr=x["vr"], ym=y_.ym,
                             yoy=float(y_.yoy) if y_.yoy == y_.yoy else np.nan, cap=cap, it=f_it, plus=plus, etf=EH.get(c[1:], [])))
        prow.sort(key=lambda d: (not hi_(d["c"]), not d["star"], d["held"] != 3, d["held"] < 3, -len(d["plus"]), d["held"]))
        def stt(h):
            if h == 3: return "<b style='color:#c0392b'>✔ 今天可進場</b>"
            if h < 3: return f"<span style='color:#d97706'>站穩 {h}/3 天</span>"
            return f"<span class=sm>已站穩 {h} 天</span>"
        ptr = "".join(
            f"<tr{' class=fyhot' if d['star'] else ''}><td class=l style='font-weight:700'>{d['d']:%y/%m/%d}<br><small class=sm>{d['held']} 日前</small></td><td class=l>{'⭐ ' if d['star'] else ''}<a href='https://tw.stock.yahoo.com/quote/{d['c'][1:]}.{'TW' if d['c'][0] == 'T' else 'TWO'}/technical-analysis' target=_blank rel=noopener>{d['c'][1:]}</a> {_h.escape(d['nm'])}{btag(d['c'])}{goodbad.tag(d['c'])}</td>"
            f"<td class=l>{_h.escape(d['ind'])}</td>{fvlamp.td(FV.get(d['c']))}<td class=l>{stt(d['held'])}</td><td class=l>" + "".join(f"<span class=fyt style='background:{tag[t]}'>{t}</span>" for t in d["plus"]) + "</td>"
            f"<td>{d['lvl']:,.2f}</td>{fvlamp.pxd(d['px'], d['c'])}{exdiv.tds(d['c'])}{pc(d['px'] / d['lvl'] - 1)}"
            + (f"<td style='font-weight:700'>{d['ed']:%y/%m/%d}<br><small class=sm>{'今天' if d['held'] == 3 else str(d['held'] - 3) + ' 日前'}</small></td><td>{d['ep']:,.2f}</td>"
               f"<td style='color:{'#c0392b' if d['px'] >= d['ep'] else '#2e9e5b'};font-weight:700'>{(d['px'] / d['ep'] - 1) * 100:+.1f}%</td>"
               if d['ed'] is not None else "<td class=sm colspan=3>未進場(還沒站穩 3 天)</td>") +
            
            f"<td style='color:#2e9e5b;font-weight:700'>{d['lo']:,.2f}</td>{pc(d['lo'] / d['px'] - 1)}<td>{d['vr']:.1f}×</td>"
            f"<td>{d['ym'][2:].replace('-', '/')}</td><td style='color:#c0392b'>{'—' if d['yoy'] != d['yoy'] else f'{d['yoy']:+.0f}%'}</td>"
            f"<td>{'—' if d['cap'] != d['cap'] else f'{d['cap']:,.1f}'}</td>{pp(d['it'])}<td class=l>{_etfcell(d['etf'])}</td></tr>"
            for d in prow)
        np_ = len(prow); nst = sum(d["star"] for d in prow); nent = sum(d["held"] == 3 for d in prow)
        pth = ("<tr><th class=l data-t='收盤突破前 60 日最高收盤的那一天'>突破日</th><th class=l data-t='⭐ = 近 20 天也符合飆股候選(兩者都符合,回測最好)'>股票</th><th class=l>產業</th><th data-t='" + fvlamp.TIP_STOCK.replace("&#10;", " ") + "'>估值燈</th><th class=l data-t='突破後收盤都沒跌回突破價的天數;第 3 天 = 可進場'>狀態</th><th class=l>加分</th>"
               "<th data-t='前 60 日最高收盤(之後收盤不能跌破)'>突破價</th><th>收盤<br><small>今日</small></th>" + exdiv.ths('data-t') + "<th>距突破價</th><th data-t='站穩第 3 天 = 進場日'>進場日</th><th data-t='進場日收盤價'>進場價</th><th data-t='進場價到今天收盤的漲跌'>迄今<br>報酬</th>"
               "<th data-t='突破前 15 日最低收盤 = 建議停損價'>平台低點<br><small>停損</small></th><th>距停損</th><th data-t='突破日成交量 ÷ 前 20 日均量'>量<br>倍數</th>"
               "<th data-t='最新一筆月營收(創 12 個月新高)'>營收月</th><th>單月<br>年增</th><th>股本<br><small>億</small></th><th>投信<br>20 日</th><th class=l>相關 ETF<br><small>權重</small></th></tr>")
        PBT = ("回測 2012~2026(同樣篩選,站穩第 3 天收盤買,未扣成本):120 日平均 +13.2%、勝率 56%、超額 +6.5%,60 日 +7.9%;"
               "跌破平台低點停損(最多抱 60 天)每筆平均 +6.4%、賺賠比 2.1。不加營收條件時 120 日只有 +8.8%,爆量(> 2 倍)反而比隨便買差。"
               "<br><b>⭐ 兩者都符合</b>(平台突破 + 前後 20 天也符合飆股候選):120 日平均 +20.1%、勝率 58%、超額 +13.1%,−8% 停損每筆 +9.2%(359 次)。"
               "<br>和飆股候選比:平台突破報酬較低但較穩(60 日勝率 56% vs 53%、最差一成 −17% vs −23%),兩者大多抓到不同股票(只重疊 27%)。")
        RULE = lambda k_: ("<div class=fyrule><b>🛒 什麼時候買</b>　" + exitwatch.BUY[k_] + ";上市不滿 3 年(估值燈 —)要小心"
                + ("<div class=fypause>⏸ 目前大盤 6/6 出場中:暫停進場,名單只供觀察,每一檔都要等大盤;有 🏆 的(估值燈非常高)等 6/6 恢復後優先看(回測:平台突破這時買每筆 −0.3%、飆股只有 +3.1%)</div>" if paused
                   else "<div class=fygo>▶ 目前大盤 6/6 持有中,可以照規則買進</div>") + "</div>")
        WM = (" style='position:relative'><div class=fywm><span>⛔ 6/6 出場中・暫停進場</span><span>⛔ 6/6 出場中・暫停進場</span><span>⛔ 6/6 出場中・暫停進場</span></div>" if paused else ">")
        BOX = ("<details class=fvbx><summary>📖 怎麼搭配才賺最多・回測表 ▾</summary>"
               "<div><b>結論</b>:① <b>大盤 6/6 出場中不要買</b>(影響最大);② 估值燈要<b>反過來看</b>:飆股、平台買的是強勢股,「非常高」= 漲勢最強,結果最好,「合理」以下反而較弱;"
               "③ 上市不滿 3 年(估值燈 —)較差;④ 裸K 條件幾乎沒差(3/3 反而較差),不用等。勝率都約五成,靠少數大漲賺錢,一定要照停損。</div>"
               "<div class=fvw><table><tr><th style='white-space:normal'>條件</th><th>飆股<br>每筆平均</th><th>勝率</th><th>賺賠比</th><th>平台<br>每筆平均</th><th>勝率</th><th>賺賠比</th></tr>"
               "<tr><td>全部</td><td>+9.8%</td><td>48%</td><td>2.7</td><td>+5.1%</td><td>47%</td><td>2.0</td></tr>"
               "<tr><td>6/6 出場中買</td><td>+3.1%</td><td>44%</td><td>1.9</td><td><b style='color:#2e7d32'>−0.3%</b></td><td>38%</td><td>1.6</td></tr>"
               "<tr><td>6/6 持有中買</td><td>+13.6%</td><td>51%</td><td>3.2</td><td>+8.0%</td><td>52%</td><td>2.2</td></tr>"
               "<tr><td>估值燈合理以下</td><td>+6.8%</td><td>49%</td><td>2.2</td><td>+5.1%</td><td>49%</td><td>2.0</td></tr>"
               "<tr><td>估值燈非常高</td><td>+15.0%</td><td>50%</td><td>3.5</td><td>+10.4%</td><td>50%</td><td>2.5</td></tr>"
               "<tr><td>上市不滿 3 年(—)</td><td>+3.8%</td><td>46%</td><td>1.9</td><td>+0.8%</td><td>36%</td><td>1.9</td></tr>"
               "<tr><td><b>🏆 非常高+6/6 持有中</b></td><td><b>+18.3%</b></td><td><b>51%</b></td><td><b>4.0</b></td><td><b>+13.5%</b></td><td><b>54%</b></td><td><b>2.7</b></td></tr></table></div>"
               "<div>回測 2011~2026(飆股 2,037 筆、平台 1,567 筆),照各自出場規則(飆股:停損 −10%、+15% 後上移 +8%、滿 90 個交易日破 60 日線;平台:<b style='color:#c62828'>破平台低點、最多 60 個交易日</b>),扣成本 0.47%。"
               "前後兩段(2011~18、2019~26)結論相同,後段較好;非常高的最差一成仍 −13~−22%;只含現在還在交易的股票,結果偏好。歷史統計/回測,不是投資建議。</div></details>")
        body = (f"<div class=fym id=fym><div class=fyb><button class=fyx>✕</button>"
                f"<div class=fytab><button type=button data-p=0 class=on>🚀 飆股候選 {n}</button><button type=button data-p=1>📦 平台突破 {np_}" + (f" <small>(⭐{nst})</small>" if nst else "") + "</button></div>"
                "<div class=fyp>"
                f"<h3>🚀 飆股候選・{n} 檔" + (f"<small style='font-size:13px;font-weight:400;margin-left:8px'>名單平均迄今 <b style='color:{'#c0392b' if np.mean([d['ret'] for d in rows]) > 0 else '#2e9e5b'}'>{np.mean([d['ret'] for d in rows]) * 100:+.1f}%</b>(賺 {sum(d['ret'] > 0 for d in rows)} / 賠 {sum(d['ret'] <= 0 for d in rows)})</small>" if rows else "") + "</h3>"
                f"<div class=sm>資料:股價至 {last:%Y/%m/%d}。訊號(三條件同一天成立):<b>① 收盤創 250 日新高 ② 最新月營收創歷史新高 ③ 20 日漲 > 20%</b>。名單 = <b>近 20 個交易日內出現訊號、而且還沒觸發停損</b>的股票(訊號只需要成立那一天,之後不必天天符合,照出場規則持有);"
                "只列日均成交 ≥ 2,000 萬、股價 ≥ 10 元。加分越多排越前面(黃底 = 2 項以上),同分依 20 日漲幅。點代號看技術線圖,點 ETF 看它的全部持股。</div>"
                + RULE("fly") + exitwatch.panel("fly") + "<div class='fyt2 fz2'" + WM + "<table>" + th + (tr or "<tr><td colspan=23 class=l>近 20 個交易日沒有出現訊號(或都已停損)的股票</td></tr>") + "</table></div>" + BOX + fvlamp.box() +
                f"<div class=sm style='margin-top:6px;line-height:1.6'>{BT}</div></div>"
                "<div class=fyp style='display:none'>"
                f"<h3>📦 平台突破・{np_} 檔" + (f"(今天可進場 {nent})" if nent else "") + "</h3>"
                f"<div class=sm>條件:<b>① 突破前 15 日(3 週)收盤高低差 < 20% ② 收盤突破前 60 日最高收盤 ③ 成交量 = 前 20 日均量 1.5~2 倍 ④ 之後 3 天收盤都沒跌回突破價 ⑤ 最新月營收創 12 個月新高</b>;"
                "列近 12 個交易日內的突破、到今天都還站在突破價上的股票。<b>站穩第 3 天 = 可進場</b>;<b style='color:#2e9e5b'>平台低點 = 停損價</b>(收盤跌破就出場)。⭐ = 近 20 天也符合飆股候選。價格為實際股價。</div>"
                + RULE("plat") + exitwatch.panel("plat") + "<div class='fyt2 fz2'" + WM + "<table>" + pth + (ptr or "<tr><td colspan=22 class=l>近 12 個交易日沒有符合的平台突破</td></tr>") + "</table></div>" + BOX + fvlamp.box() +
                f"<div class=sm style='margin-top:6px;line-height:1.6'>{PBT}</div></div>"
                "<div class=sm>歷史回測與統計,不是投資建議。</div></div></div>")
        css = ("<style>.fym{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:10000;display:none;align-items:center;justify-content:center}.fym.on{display:flex}"
               ".fyb{position:relative;background:var(--bg,#fff);color:var(--fg,#222);width:min(1120px,96vw);max-height:92vh;overflow:auto;border-radius:10px;padding:12px 16px;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
               ".fyb h3{margin:0 0 4px;font-size:17px}.fyx{position:absolute;top:10px;right:12px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
               ".fyb .sm{font-size:11.5px;color:var(--mut,#777)}.fyt2{overflow-x:auto;margin-top:6px}.fyt2 table{border-collapse:collapse;width:100%;font-size:12.5px}"
               ".fyt2 th,.fyt2 td{padding:4px 6px;border-bottom:1px solid var(--line,#e5e5e5);text-align:right;white-space:nowrap}.fyt2 th{font-size:11.5px;color:var(--mut,#666);cursor:pointer;user-select:none}.fyt2 .l{text-align:left}"
               ".fyt2 tr.fyhot td{background:#fffbe6}.fybest{display:inline-block;padding:0 7px;border-radius:999px;background:#b8860b;color:#fff;font-size:11px;font-weight:800;white-space:nowrap;cursor:help}"
               ".fywait{display:inline-block;padding:0 7px;border-radius:999px;background:#999;color:#fff;font-size:11px;font-weight:800;white-space:nowrap;cursor:help}.fywait.fywl{background:#f1f3f5;color:#6b7280;border:1px solid #c9ced6;padding:0 6px}"
               ".fyrule{margin:6px 0;padding:6px 10px;border:2px solid #c0392b;border-radius:10px;background:#fff8f7;font-size:13px}.fyrule b{color:#c0392b}"
               ".fygo{margin-top:4px;padding:4px 10px;border-radius:6px;background:#1e8e3e;color:#fff;font-weight:800}.fypause{margin-top:4px;padding:4px 10px;border-radius:6px;background:#888;color:#fff;font-weight:800}"
               ".fywm{position:absolute;inset:0;pointer-events:none;z-index:3;display:flex;flex-direction:column;justify-content:space-around;align-items:center;overflow:hidden}"
               ".fywm span{transform:rotate(-18deg);font-size:30px;font-weight:900;color:rgba(192,57,43,.16);white-space:nowrap}.fytab{margin:0 0 8px}.fytab button{font-size:13px;font-weight:700;padding:4px 14px;margin-right:6px;border:1.5px solid #c0392b;color:#c0392b;background:var(--bg,#fff);border-radius:999px;cursor:pointer}.fytab button.on{background:#c0392b;color:#fff}.fye{display:inline-block;font-size:11.5px;padding:0 5px;margin:1px 2px 1px 0;border:1px solid #9cc3e6;border-radius:4px;color:#1a5fb4;text-decoration:none}.fye:hover{background:#eaf3fc}.fyt{display:inline-block;color:#fff;font-size:10.5px;font-weight:700;border-radius:999px;padding:0 6px;margin-right:3px}</style>")
        js = ("<script>(function(){var m=document.getElementById('fym');if(!m)return;if(m.parentNode!==document.body)document.body.appendChild(m);"
              "document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.fyopen');if(o){e.preventDefault();m.classList.add('on');return}"
              "if(e.target===m||e.target.classList.contains('fyx'))m.classList.remove('on')});document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});"
              "var tb=m.querySelectorAll('.fytab button'),ps=m.querySelectorAll('.fyp');tb.forEach(function(b){b.addEventListener('click',function(){tb.forEach(function(x){x.classList.remove('on')});b.classList.add('on');ps.forEach(function(p,i){p.style.display=(i==b.dataset.p)?'':'none'})})});"
              "m.querySelectorAll('.fyt2 table').forEach(function(t){var h=t.rows[0];Array.prototype.forEach.call(h.cells,function(th,ci){if(th.dataset.t)th.title=th.dataset.t+'(點一下排序)';else th.title='點一下排序';"
              "th.addEventListener('click',function(){var asc=th.dataset.o!=='d';Array.prototype.forEach.call(h.cells,function(x){x.dataset.o=''});th.dataset.o=asc?'d':'a';"
              "var rs=Array.prototype.slice.call(t.rows,1).filter(function(r){return r.cells.length>1});function v(r){var cc=r.cells[ci];if(cc&&cc.hasAttribute('data-v'))return parseFloat(cc.getAttribute('data-v'));var s=(cc||{}).textContent||'';if(/[小投外]/.test(s)&&!/\\d/.test(s))return (s.match(/[小投外]/g)||[]).length;if(ci==0)return (s.indexOf('⭐')>=0?'0':'1')+s;var n=s.replace(/,/g,'').match(/-?\\d+(\\.\\d+)?/);return n&&ci>1?parseFloat(n[0]):s.trim()}"
              "rs.sort(function(a,b){var x=v(a),y=v(b);if(typeof x==='number'&&typeof y==='number')return asc?y-x:x-y;return asc?String(x).localeCompare(String(y),'zh-Hant'):String(y).localeCompare(String(x),'zh-Hant')});"
              "rs.forEach(function(r){r.parentNode.appendChild(r)})})})})})();</script>")
        _buy = [] if paused else [d for d in rows if hi_(d["c"]) and d["days"] <= 5] + [d for d in prow if hi_(d["c"]) and 3 <= d["held"] <= 5]
        _bn = "、".join(dict.fromkeys(f"{d['c'][1:]} {d['nm']}" for d in _buy))
        chip = (f"<a href='#' class=fyopen title='飆股候選:股價創 250 日新高 + 營收創歷史新高 + 20 日漲 > 20%;平台突破:整理 3 週後帶量突破 60 日高 + 營收創 12 個月新高' "
                f"style='padding:7px 12px;border-radius:999px;background:#fdecea;color:#c0392b;font-size:13px;font-weight:700;text-decoration:none'>🚀 飆股候選"
                + fvlamp.cnt_badge(n, f"{n} 檔" + (f"・新 {nnew}" if nnew else ""), "名單上還沒停損的飆股候選", paused)
                + "<span style='white-space:nowrap;margin-left:8px'>📦 平台" + fvlamp.cnt_badge(np_, f"{np_} 檔" + (f"・⭐{nst}" if nst else ""), "平台突破後站穩的股票", paused) + "</span>"
                + (fvlamp.buy_badge(f"🔔 買進 {len(set(d['c'] for d in _buy))} 檔", f"🏆 最佳組合(估值燈非常高 + 大盤 6/6 持有中)、剛出現訊號:{_bn}") if _buy else "") + exitwatch.badge(("fly", "plat")) + "</a>")
        return chip, css + fvlamp.CSS + body + js
    except Exception as e:
        print("飆股候選失敗", e)
        return "", ""


if __name__ == "__main__":
    c, h = page_html()
    open("/tmp/fly_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf-8></head><body>" + c + h + "</body></html>")
    print(c)
