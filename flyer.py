"""🚀 飆股候選:股價創 250 日新高 + 營收創歷史新高 + 20 日漲 > 20%(今天三條件都成立)
加分:股本 < 10 億、投信 20 日買超 > 股本 1%、外資 20 日買超 > 股本 1%
資料:data/stk(股價)、data/rev.csv.gz(月營收)、data/chip(法人、股本)、data/stk/industry.json
"""
import glob
import html as _h
import json

import numpy as np
import pandas as pd

# 2026-12 回測(2013~2026,每 5 天取樣,日均額 ≥ 2,000 萬、股價 ≥ 10 元;報酬未扣成本)
BT = ("回測 2013~2026:隨便挑一檔,之後 60 日內曾漲 50% 的機率 6.7%、持有 120 日漲 > 50% 的機率 7.9%。"
      "<b>三條件都成立</b>:60 日內曾漲 50% 的機率 23%(3.4 倍)、120 日平均 +17.4%、漲 > 50% 的機率 19%;"
      "再加<b>股本 < 10 億</b>:120 日平均 +30%;加<b>投信 20 日買超 > 股本 1%</b>:+20%。前後兩段(2013~19、2020~26)都有效。"
      "<br>但 120 日勝率只有五成左右,報酬靠少數大漲股 → <b>停損要嚴</b>(可用裸K 規則:跌破進場 K 低點或 −10% 出場)。"
      "只看股價(20 日漲 > 40%)勝率只剩 41%,營收創新高是能不能續漲的關鍵;盤整不動、跌深的股票成為飆股的機率反而低於平均。")


def _rev_hi():
    """各股最新一筆月營收,是否創歷史新高(資料 2010 起)"""
    r = pd.read_csv("data/rev.csv.gz", dtype={"code": str}).dropna(subset=["rev"]).sort_values(["code", "ym"])
    r["hi"] = r.rev >= r.groupby("code").rev.cummax()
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


def page_html(A=None, EH=None):
    try:
        import nkcard
        A = A or nkcard.load(years=2)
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
        today = cond.iloc[-1]
        codes = list(today[today].index)
        sh, fi20, it20, cd = _chip(codes) if codes else (pd.Series(dtype=float),) * 3 + (None,)
        P = getattr(nkcard, "PARTS", {}) or {}
        if EH is None:
            try:
                import etfhold
                EH = etfhold.by_stock()                                  # 股票 → 持有它的 ETF(權重大到小)
            except Exception as e:
                print("ETF 持股讀取失敗", e); EH = {}
        rows = []
        for c in codes:
            run = cond[c].iloc[-60:].to_numpy()[::-1]; k = 0
            while k < len(run) and run[k]: k += 1
            first = cond.index[-k]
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
            rows.append(dict(c=c, nm=names.get(c, ""), ind=ind.get(c, ""), px=float(raw[c].iloc[-1]), r20=float(r20[c].iloc[-1]),
                             r5=float(C[c].iloc[-1] / C[c].iloc[-6] - 1), ym=x.ym, yoy=float(x.yoy) if x.yoy == x.yoy else np.nan,
                             cap=cap, it=f_it, fi=f_fi, plus=plus, etf=EH.get(c[1:], []), first=first, days=k, amt=float(amt20[c].iloc[-1] / 1e8), n3=n3))
        rows.sort(key=lambda d: (-len(d["plus"]), -d["r20"]))
        pc = lambda v: "<td>—</td>" if v != v else f"<td style='color:{'#c0392b' if v > 0 else '#2e9e5b'}'>{v * 100:+.1f}%</td>"
        pp = lambda v: "<td>—</td>" if v != v else f"<td{' style=color:#c0392b;font-weight:700' if v > 0.01 else ''}>{v * 100:+.2f}%</td>"
        tag = {"小股本": "#8e44ad", "投信買": "#c25e00", "外資買": "#1a5fb4"}
        tr = "".join(
            f"<tr{' class=fyhot' if len(d['plus']) >= 2 else ''}><td class=l><a href='https://tw.stock.yahoo.com/quote/{d['c'][1:]}.{'TW' if d['c'][0] == 'T' else 'TWO'}/technical-analysis' target=_blank rel=noopener>{d['c'][1:]}</a> {_h.escape(d['nm'])}</td>"
            f"<td class=l>{_h.escape(d['ind'])}</td><td class=l>" + "".join(f"<span class=fyt style='background:{tag[t]}'>{t}</span>" for t in d["plus"]) + "</td>"
            f"<td>{d['px']:,.2f}</td>{pc(d['r5'])}{pc(d['r20'])}<td>{d['ym'][2:].replace('-', '/')}</td>"
            f"<td style='color:#c0392b'>{'—' if d['yoy'] != d['yoy'] else f'{d['yoy']:+.0f}%'}</td>"
            f"<td>{'—' if d['cap'] != d['cap'] else f'{d['cap']:,.1f}'}</td>{pp(d['it'])}{pp(d['fi'])}<td>{d['amt']:.1f}</td>"
            f"<td class=l>{_etfcell(d['etf'])}</td>"
            f"<td title='連續符合 {d['days']} 個交易日'>{d['first']:%m/%d}{' 🆕' if d['days'] == 1 else ''}</td><td>{d['n3'] or '—'}</td></tr>"
            for d in rows)
        n = len(rows); nnew = sum(d["days"] == 1 for d in rows)
        th = ("<tr><th class=l>股票</th><th class=l>產業</th><th class=l data-t='小股本 = 股本 < 10 億;投信買 / 外資買 = 近 20 日買超 > 股本 1%'>加分</th><th>收盤</th><th>5 日</th><th>20 日</th>"
              "<th data-t='最新一筆月營收(創歷史新高)'>營收月</th><th>單月<br>年增</th><th>股本<br><small>億</small></th><th data-t='投信近 20 日買賣超 ÷ 股本'>投信<br>20 日</th><th data-t='外資近 20 日買賣超 ÷ 股本'>外資<br>20 日</th>"
              "<th>日均額<br><small>億</small></th><th class=l data-t='持有這檔股票的台股 ETF,依權重大到小列前 3 檔(MoneyDJ 全部持股,每週更新);滑鼠移上去看全部'>相關 ETF<br><small>權重</small></th><th data-t='這一段連續符合的第一天;🆕 = 今天第一天'>首次<br>符合</th><th data-t='裸K A 三條件(120 週新高、60 日新高、量縮)符合幾項'>裸K</th></tr>")
        body = (f"<div class=fym id=fym><div class=fyb><button class=fyx>✕</button><h3>🚀 飆股候選・{n} 檔</h3>"
                f"<div class=sm>資料:股價至 {last:%Y/%m/%d}。條件(今天都成立):<b>① 收盤創 250 日新高 ② 最新月營收創歷史新高 ③ 20 日漲 > 20%</b>;"
                "只列日均成交 ≥ 2,000 萬、股價 ≥ 10 元。加分越多排越前面(黃底 = 2 項以上),同分依 20 日漲幅。點代號看技術線圖,點 ETF 看它的全部持股。</div>"
                "<div class=fyt2><table>" + th + (tr or "<tr><td colspan=15 class=l>今天沒有三條件都成立的股票</td></tr>") + "</table></div>"
                f"<div class=sm style='margin-top:6px;line-height:1.6'>{BT}</div><div class=sm>歷史回測與統計,不是投資建議。</div></div></div>")
        css = ("<style>.fym{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:10000;display:none;align-items:center;justify-content:center}.fym.on{display:flex}"
               ".fyb{position:relative;background:var(--bg,#fff);color:var(--fg,#222);width:min(1120px,96vw);max-height:92vh;overflow:auto;border-radius:10px;padding:12px 16px;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13px}"
               ".fyb h3{margin:0 0 4px;font-size:17px}.fyx{position:absolute;top:10px;right:12px;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
               ".fyb .sm{font-size:11.5px;color:var(--mut,#777)}.fyt2{overflow-x:auto;margin-top:6px}.fyt2 table{border-collapse:collapse;width:100%;font-size:12.5px}"
               ".fyt2 th,.fyt2 td{padding:4px 6px;border-bottom:1px solid var(--line,#e5e5e5);text-align:right;white-space:nowrap}.fyt2 th{font-size:11.5px;color:var(--mut,#666);cursor:pointer;user-select:none}.fyt2 .l{text-align:left}"
               ".fyt2 tr.fyhot td{background:#fffbe6}.fye{display:inline-block;font-size:11.5px;padding:0 5px;margin:1px 2px 1px 0;border:1px solid #9cc3e6;border-radius:4px;color:#1a5fb4;text-decoration:none}.fye:hover{background:#eaf3fc}.fyt{display:inline-block;color:#fff;font-size:10.5px;font-weight:700;border-radius:999px;padding:0 6px;margin-right:3px}</style>")
        js = ("<script>(function(){var m=document.getElementById('fym');if(!m)return;if(m.parentNode!==document.body)document.body.appendChild(m);"
              "document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.fyopen');if(o){e.preventDefault();m.classList.add('on');return}"
              "if(e.target===m||e.target.classList.contains('fyx'))m.classList.remove('on')});document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')});"
              "var t=m.querySelector('.fyt2 table');if(!t)return;var h=t.rows[0];Array.prototype.forEach.call(h.cells,function(th,ci){if(th.dataset.t)th.title=th.dataset.t+'(點一下排序)';else th.title='點一下排序';"
              "th.addEventListener('click',function(){var asc=th.dataset.o!=='d';Array.prototype.forEach.call(h.cells,function(x){x.dataset.o=''});th.dataset.o=asc?'d':'a';"
              "var rs=Array.prototype.slice.call(t.rows,1).filter(function(r){return r.cells.length>1});function v(r){var s=(r.cells[ci]||{}).textContent||'';if(ci==2)return (s.match(/[小投外]/g)||[]).length;var n=s.replace(/,/g,'').match(/-?\\d+(\\.\\d+)?/);return n&&ci>2?parseFloat(n[0]):s.trim()}"
              "rs.sort(function(a,b){var x=v(a),y=v(b);if(typeof x==='number'&&typeof y==='number')return asc?y-x:x-y;return asc?String(x).localeCompare(String(y),'zh-Hant'):String(y).localeCompare(String(x),'zh-Hant')});"
              "rs.forEach(function(r){r.parentNode.appendChild(r)})})})})();</script>")
        chip = (f"<a href='#' class=fyopen title='飆股候選:股價創 250 日新高 + 營收創歷史新高 + 20 日漲 > 20%(今天三條件都成立)' "
                f"style='padding:7px 12px;border-radius:999px;background:#fdecea;color:#c0392b;font-size:13px;font-weight:700;text-decoration:none'>🚀 飆股候選 {n}"
                + (f"<small style='font-weight:400'>(新 {nnew})</small>" if nnew else "") + "</a>")
        return chip, css + body + js
    except Exception as e:
        print("飆股候選失敗", e)
        return "", ""


if __name__ == "__main__":
    c, h = page_html()
    open("/tmp/fly_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf-8></head><body>" + c + h + "</body></html>")
    print(c)
