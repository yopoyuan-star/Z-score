"""裸K選股:A 量縮突破(2026-12 回測)。資料:data/stk/(stk.py 每天更新)

進場:訊號日收盤符合 ① 創 120 週新高(已收完週 K,最高價在近 0~2 週)② 收盤創 60 日新高
      ③ 20 日均量 < 60 日均量 × 0.8(不含當天)→ 隔天開盤買;同一檔 20 天內只算第一次
選股範圍:上市櫃滿 250 個交易日、20 日均成交金額 ≥ 2,000 萬、收盤 ≥ 10 元、4 位數普通股(不含 ETF、TDR)
出場:進場後創新高(收盤創 60 日新高且賺錢)之後收盤跌破季線(60MA)、或停損 −10%、或最多 120 天;6/6 轉出時全部賣出
大盤濾網:6/6 轉出期間不進場
回測 2010~2026(最多 10 檔、每檔 1/10、扣 0.47% 成本):年化 20.1%、最大回檔 −14.7%、虧損年 1/17、勝率 47%、平均 +10.9%/筆
"""
import gzip, json, os, re
from datetime import datetime, timedelta, timezone
import numpy as np
import pandas as pd

DIR = "data/stk"
TPE = timezone(timedelta(hours=8))
LOOK = 60                                    # 列出最近幾個交易日的訊號(約 3 個月,可看持有狀態)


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
    d = pd.concat([pd.read_csv(f, dtype={"code": str}) for f in fs], ignore_index=True)
    d["date"] = pd.to_datetime(d["date"])
    W = {k: d.pivot(index="date", columns="code", values=k).astype("float64") for k in ("o", "h", "l", "c", "v", "amt", "ref")}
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
    near = (wh.shift(0) >= hh) | (wh.shift(1) >= hh) | (wh.shift(2) >= hh)          # 120 週最高點在近 0~2 週
    c1 = near.reindex(idx, method="ffill").fillna(False).astype(bool)
    c2 = C >= C.rolling(60).max()
    c3 = V.shift(1).rolling(20, min_periods=20).mean() < V.shift(1).rolling(60, min_periods=60).mean() * 0.8
    m = U & c1 & c2 & c3
    f = m & ~m.shift(1).rolling(20, min_periods=1).max().fillna(0).astype(bool)
    return f, amt20


def track(A, f, amt20, names):
    """最近 LOOK 個交易日的訊號,以及目前照規則的狀態(用還原價判斷,顯示用未還原價)"""
    O, H, L, C = A["o"], A["h"], A["l"], A["c"]
    raw = A["raw"]; idx = C.index
    ma60 = C.rolling(60, min_periods=60).mean(); h60 = H.rolling(60, min_periods=60).max()
    out = []
    for i in range(max(0, len(idx) - LOOK), len(idx)):
        for code in f.columns[f.iloc[i].to_numpy()]:
            e = i + 1
            row = dict(sig=idx[i], code=code, name=names.get(code, ""), close=float(raw.iat[i, raw.columns.get_loc(code)]),
                       amt=float(amt20.at[idx[i], code]) / 1e8)
            j = C.columns.get_loc(code)
            if e >= len(idx) or np.isnan(O.iat[e, j]):
                row.update(state="明天開盤進場", ret=None, stop=row["close"] * 0.9, entry=None, days=0)
                out.append(row); continue
            px = O.iat[e, j]; r_e = A['rawo'].iat[e, j] / px if px else 1
            adj2raw = raw.iat[-1, j] / C.iat[-1, j] if not np.isnan(C.iat[-1, j]) else 1
            newhi = False; st = "持有中"; ex = None
            for k in range(e, len(idx)):
                c = C.iat[k, j]
                if np.isnan(c): continue
                if L.iat[k, j] <= px * 0.9: st, ex = "停損 −10%", px * 0.9; break
                if k - e >= 5:
                    if c >= h60.iat[k, j] * 0.999 and c > px: newhi = True
                    if newhi and c < ma60.iat[k, j]: st, ex = "創新高後破季線", c; break
                if k - e >= 120: st, ex = "滿 120 天", c; break
            last = C.iloc[:, j].dropna().iloc[-1]
            row.update(state=st, entry=px * r_e, stop=px * 0.9 * r_e, days=len(idx) - 1 - i,
                       ret=((ex if ex is not None else last) / px - 1) * 100, now=float(raw.iloc[:, j].dropna().iloc[-1]),
                       ma60=float(ma60.iat[-1, j] * adj2raw) if not np.isnan(ma60.iat[-1, j]) else None, newhi=newhi)
            out.append(row)
    return out


CSS = ("<style>.nkm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}"
       ".nkm.on{display:flex}.nkb{background:var(--bg,#fff);color:var(--txt,#222);width:min(1080px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.45}"
       ".nkb h3{margin:0 0 4px;font-size:17px}.nkx{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
       ".nkban{padding:6px 10px;border-radius:6px;margin:6px 0;font-weight:700}.nkt{overflow-x:auto}.nkb table{border-collapse:collapse;width:100%;min-width:760px}"
       ".nkb th,.nkb td{border-bottom:1px solid var(--line,#e5e5e5);padding:4px 6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}"
       ".nkb th{font-size:12px;color:var(--mut,#777);position:sticky;top:0;background:var(--bg,#fff)}.nkb td.l,.nkb th.l{text-align:left}.nkb tr.td td{background:#fff8d6}"
       ".nkb .sm{font-size:12px;color:var(--mut,#777)}.nkb .rule{background:#f6f8fb;border-radius:6px;padding:6px 10px;margin-top:8px;font-size:12.5px}</style>")


def page_html(paused=False, note=""):
    """回傳 (標頭按鈕, 彈窗 HTML)"""
    A = load()
    names = json.load(open(f"{DIR}/names.json", encoding="utf-8")) if os.path.exists(f"{DIR}/names.json") else {}
    f, amt20 = signals(A)
    rows = track(A, f, amt20, names)
    last = A["c"].index[-1]
    today = [r for r in rows if r["sig"] == last]
    hold = [r for r in rows if r["state"] == "持有中"]
    fmt = lambda v, d=2: "—" if v is None else f"{v:,.{d}f}"
    pc = lambda v: "—" if v is None else f"<span style='color:{'#d9534f' if v > 0 else '#2e9e5b' if v < 0 else 'inherit'}'>{v:+.1f}%</span>"
    trs = ""
    for r in sorted(rows, key=lambda r: (r["sig"], -r["amt"]), reverse=True):
        code = r["code"][1:]; mk = "上市" if r["code"][0] == "T" else "上櫃"
        link = f"<a href='https://tw.stock.yahoo.com/quote/{code}' target=_blank rel=noopener>{code}</a>"
        stc = {"持有中": "#1a5fb4", "明天開盤進場": "#c0392b"}.get(r["state"], "var(--mut,#777)")
        trs += (f"<tr{' class=td' if r['sig'] == last else ''}><td class=l>{r['sig']:%m/%d}</td><td class=l>{link} {r['name']}<small class=sm> {mk}</small></td>"
                f"<td>{fmt(r['close'])}</td><td>{fmt(r.get('entry'))}</td><td>{fmt(r.get('now'))}</td><td>{pc(r.get('ret'))}</td>"
                f"<td>{fmt(r['stop'])}</td><td>{fmt(r.get('ma60'))}</td><td class=l>{'✔' if r.get('newhi') else '—'}</td>"
                f"<td class=l style='color:{stc};font-weight:700'>{r['state']}</td><td>{r['amt']:.1f}</td></tr>")
    ban = ("<div class=nkban style='background:#fde2e1;color:#c0392b'>⏸ 6/6 已轉出:暫停進場(回測中這段期間不買)。名單只供觀察" + (f"・{note}" if note else "") + "</div>") if paused else \
          "<div class=nkban style='background:#e6f4ea;color:#1e7d45'>▶ 6/6 持股期間:可依名單進場(隔天開盤買,最多同時 10 檔、每檔 1/10 資金)</div>"
    body = (f"<div class=nkm id=nkm><div class=nkb><button class=nkx>✕</button><h3>🎯 裸K選股・A 量縮突破</h3>"
            f"<div class=sm>資料日 {last:%Y/%m/%d}・今天新訊號 <b>{len(today)}</b> 檔・近 {LOOK} 個交易日訊號 {len(rows)} 檔(仍持有中 {len(hold)} 檔)</div>{ban}"
            "<div class=nkt><table><tr><th class=l>訊號日</th><th class=l>股票</th><th>訊號收盤</th><th>進場價<br><small>隔日開盤</small></th><th>現價</th><th>報酬</th>"
            "<th>停損價<br><small>進場 −10%</small></th><th>季線<br><small>60MA</small></th><th class=l>已創<br>新高</th><th class=l>照規則狀態</th><th>20日均量<br><small>億元</small></th></tr>"
            + (trs or "<tr><td colspan=11 class=l>近 60 個交易日沒有訊號</td></tr>") + "</table></div>"
            "<div class=rule><b>進場</b>(收盤三條件同時成立,隔天開盤買):① 創 120 週新高(週 K 最高價在近 0~2 週)② 收盤創 60 日新高 ③ 20 日均量 &lt; 60 日均量 × 0.8(突破但沒爆量)"
            "<br><b>出場</b>:進場後創新高,之後收盤跌破季線;或碰到停損 −10%;最多 120 個交易日;6/6 轉出時全部賣出"
            "<br><b>範圍</b>:上市櫃普通股、滿一年、20 日均成交金額 ≥ 2,000 萬、股價 ≥ 10 元;同一檔 20 天內只算第一次訊號"
            "<br><b>回測 2010~2026</b>(最多 10 檔、每檔 1/10、扣手續費與證交稅 0.47%、不含滑價):年化 20.1%、最大回檔 −14.7%、虧損年 1/17(2011 −3%)、勝率 47%、平均每筆 +10.9%、5 年約 108 筆;"
            "同期加權指數(不含息)年化 9.7%、最大回檔 −31.6%。勝率不到一半,靠賺賠比(約 3.9)獲利,連續停損是常態。"
            "<br><span class=sm>價格為未還原價;報酬、停損、季線依還原價計算後換算。以上是歷史回測,不是投資建議。</span></div></div></div>"
            "<script>(function(){var m=document.getElementById('nkm');if(!m)return;document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.nkopen');"
            "if(o){e.preventDefault();m.classList.add('on');return}if(e.target===m||e.target.classList.contains('nkx'))m.classList.remove('on')});"
            "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')})})();</script>")
    bg, fg = ("#fde2e1", "#c0392b") if (today and not paused) else ("#eef1f5", "#1a5fb4")
    chip = (f"<a href='#' class=nkopen style='padding:7px 12px;border-radius:999px;background:{bg};color:{fg};font-size:13px;font-weight:600;text-decoration:none' "
            f"title='裸K選股 A 量縮突破:今天 {len(today)} 檔新訊號、持有中 {len(hold)} 檔'>🎯 裸K選股 {len(today)}{'・⏸' if paused else ''}</a>")
    return chip, CSS + body


if __name__ == "__main__":
    import sys
    chip, html = page_html(paused="--paused" in sys.argv)
    open("/tmp/nk_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + chip + html +
                                                             "<script>document.getElementById('nkm').classList.add('on')</script></body></html>")
    print(chip)
