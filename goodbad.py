"""利多不漲、利空不跌。
大盤:前一晚美股(那斯達克 100、標普 500 平均)跌 1% 以上 = 利空,台股當天收平或漲 = 利空不跌;20 個交易日內 2 次以上,而且大盤離一年高點跌 15% 以上才亮。
個股:月營收年增 20% 以上、比前 3 個月平均多 15 個百分點以上 = 利多;看月初到 11 日的股價比同期其他股票多漲多少(±3%)。"""
import html as _h, json, time
import pandas as pd
import feargreed as F

TAG = {}


def _px(sym):
    r = json.loads(F._get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={int(time.time()) - 200 * 86400}&period2={int(time.time()) + 86400}&interval=1d"))["chart"]["result"][0]
    s = pd.Series(r["indicators"]["quote"][0]["close"], index=pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None).normalize(), dtype=float)
    now = pd.Timestamp.now(tz="America/New_York")
    return s if now.hour >= 17 else s[s.index < now.tz_localize(None).normalize()]          # 美股盤中的當天價不算


def market():
    c = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).drop_duplicates("Date", keep="last").set_index("Date").sort_index()["Close"].astype(float); ix = c.index; R = []; last = None
    for k in ("ndx", "spx"):
        s = F._rd(k); last = s.index[-1] if last is None else min(last, s.index[-1]); s.index = s.index + pd.Timedelta(days=1)      # 台股當天只用前一天(含)以前的美股
        a = s.reindex(s.index.union(ix)).ffill().reindex(ix); R.append(a / a.shift(1) - 1)
    us = (R[0] + R[1]) / 2; us[ix > last + pd.Timedelta(days=4)] = float("nan"); tw = c.pct_change(); bad = us <= -.01; hit = bad & (tw >= 0)
    n, nb = hit.rolling(20).sum(), bad.rolling(20).sum(); dd = c / c.rolling(250).max() - 1
    return c, us, tw, bad, hit, n, nb, dd, (n >= 2) & (dd <= -.15), last


def page_html(fetch=True):
    """→ (低檔訊號燈的按鈕, 彈窗)"""
    if fetch:
        for k, y in (("ndx", "%5ENDX"), ("spx", "%5EGSPC")):
            try: F._merge(k, _px(y), 2)
            except Exception as e: print("利空不跌:美股更新失敗,用上次的", k, e)
    c, us, tw, bad, hit, n, nb, dd, ok, last = market(); ix = c.index; on = bool(ok.iloc[-1]); k = int(n.iloc[-1]); b = int(nb.iloc[-1]); D = float(dd.iloc[-1]) * 100; p = lambda v: f"{v * 100:+.1f}%"
    ds = [d for d in ix[-20:] if bad[d]]; hs = [f"{d:%m/%d}" for d in ds if hit[d]]; deep = D <= -15
    col = "background:#ffe3e1;color:#b3261e;border:1.5px solid #e08a84" if on else "background:#f4f6f8;color:#33475b;border:1px solid #c5ced8"
    sub = f"20 天內 {b} 次利空、{k} 次不跌" + (f"({'、'.join(hs)})" if hs else "") + ("" if deep else f"・大盤只離高點 {D:.0f}%,跌 15% 以上才算")
    chip = (f"<a{' data-z=1' if on else ''} href='#' class='tchip gbopen'" " onclick=\"var m=document.getElementById('gbm');if(m){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex'}return false\" "
            f"title='利空不跌:前一晚美股跌 1% 以上,台股當天卻收平或漲。20 個交易日內 2 次以上,而且大盤離一年高點跌 15% 以上才亮。只當加分,進出仍看 6/6' style='{col}'><b>🛡 利空不跌 {'亮燈中(加分用)' if on else '未亮'} {k}/2</b> <small style='color:inherit;opacity:.9'>{sub}</small></a>")
    rec = "".join(f"<tr><td>{d:%Y/%m/%d}</td><td>{p(us[d])}</td><td>{p(tw[d])}</td><td>{'<b style=color:#c0392b>✔ 不跌</b>' if hit[d] else '照跌'}</td></tr>" for d in reversed(ds)) or "<tr><td colspan=4>近 20 個交易日沒有利空日</td></tr>"
    E, l = [], -99
    for i in [i for i, v in enumerate(ok.values) if v]:
        if i - l >= 20: E.append(i); l = i
    f = lambda i, h: "還沒滿" if i + 1 + h >= len(c) else p(c.iloc[i + 1 + h] / c.iloc[i + 1] - 1)
    ev = "".join(f"<tr><td>{ix[i]:%Y/%m/%d}</td><td>{c.iloc[i]:,.0f}</td><td>{dd.iloc[i] * 100:.0f}%</td><td>{f(i, 60)}</td><td>{f(i, 120)}</td></tr>" for i in reversed(E))
    T = [("<b>跌 15% 以上 + 利空不跌 2 次</b>", 31, "<b>+7.2%</b>", "<b>81%</b>", "0.82", "−5.1%", "+5.6% / +11.6%"), ("只看跌 15% 以上", 62, "+3.6%", "66%", "1.09", "−11.5%", "+2.7% / +5.5%"), ("沒跌 15% + 利空不跌 2 次", 38, "+2.6%", "61%", "1.44", "−7.7%", "−0.0% / +4.4%"), ("隨便買", 267, "+2.2%", "62%", "1.13", "−11.0%", "+0.8% / +3.7%")]
    print(f"利空不跌:{ix[-1]:%Y-%m-%d} {k}/2 {'亮' if on else '不亮'},利空 {b} 次,離高點 {D:.1f}%,美股到 {last:%Y-%m-%d},歷史 {len(E)} 次")
    m = (F.CSS.replace("fgm", "gbm").replace("fgb", "gbb").replace("fgx", "gbx1") + "<div id=gbm onclick=\"if(event.target===this)this.style.display='none'\"><div class=gbb><button type=button class=gbx1 onclick=\"document.getElementById('gbm').style.display='none'\">✕</button><b style='font-size:17px'>利空不跌</b>"
         f"<div style='margin:8px 0;padding:8px 12px;border-radius:9px;{col}'><b>{'亮燈中(加分用)' if on else '未亮'} {k}/2</b>　{sub}<br>大盤離一年高點 {D:.1f}%・美股資料到 {last:%m/%d}</div>"
         f"<h4>近 20 個交易日的利空日</h4><div class=x><table><tr><th>台股日期</th><th>前一晚美股</th><th>台股當天</th><th>結果</th></tr>{rec}</table></div>"
         "<details><summary>📖 使用方法・條件</summary><div style='font-size:13.5px'><b>利空</b>:前一晚美股(那斯達克 100、標普 500 平均)跌 1% 以上;遇到連假就看累積漲跌。<br><b>不跌</b>:台股當天收平或漲。<br><b>亮燈</b>:20 個交易日內 2 次以上,而且大盤離一年高點跌 15% 以上。<br>"
         "<b>怎麼用</b>:只當止跌的加分,分批買回仍照 6/6。只發生一次不算數,回測和「利空照跌」差不多。<br><b>利多不漲為什麼沒有燈</b>:20 天內 2 次利多不漲之後,60 天大盤平均還漲 2.7%,拿來賣會太早。</div></details>"
         "<details><summary>📖 回測說明・成績(抱 60 個交易日)</summary><div class=x><table><tr><th></th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>2015 前 / 2016 起</th></tr>" + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in r) + "</tr>" for r in T)
         + "</table></div><div class=m>2026/12/30 做的回測,2005~2026,亮燈隔天收盤買,扣成本 0.47%,20 天內不重複算。<b>賺的次數多,但賠的時候賠得比賺的多</b>(賺賠比 0.82),不適合單獨重押。同一波下跌常連續亮;改成 60 天只算一次剩 17 筆:平均 +5.4%、勝率 82%、賺賠比 0.69。只算「剛亮起」那天是 23 筆:平均 +4.4%、勝率 78%、賺賠比 0.60、最差一成 −19.9%,第一次亮就買並不安全。條件是看過歷史後訂的。</div></details>"
         "<details><summary>🔥⚠ 個股標籤怎麼看・回測</summary><div style='font-size:13.5px'><b>利多</b>:月營收年增 20% 以上,而且比前 3 個月平均多 15 個百分點以上。<br><b>🔥 利多有漲</b>:月初到 11 日,比同期其他股票多漲 3% 以上;<b>⚠ 利多不漲</b>:少漲 3% 以上。每月 11 日後更新,只標成交量夠的股票。<br>只當參考,買賣仍照原本規則和 6/6。</div>"
         "<div class=x><table><tr><th>隔天買,抱 60 天</th><th>筆數</th><th>平均</th><th>勝率</th><th>賺賠比</th><th>最差一成</th><th>比同期其他股票</th></tr><tr><td>🔥 多漲 10% 以上</td><td>2,206</td><td><b>+8.8%</b></td><td>50%</td><td>2.07</td><td>−25.1%</td><td>+5.6%</td></tr><tr><td>🔥 多漲 3~10%</td><td>3,678</td><td>+5.0%</td><td>51%</td><td>1.77</td><td>−20.3%</td><td>+2.4%</td></tr><tr><td>⚠ 少漲 3% 以上</td><td>2,319</td><td>+3.1%</td><td>44%</td><td>1.73</td><td>−24.5%</td><td>+0.4%</td></tr></table></div><div class=m>只含現在還在交易的股票,結果偏好。</div></details>"
         f"<details><summary>歷次亮燈</summary><div class=x><table><tr><th>亮燈日</th><th>大盤</th><th>離高點</th><th>之後 60 天</th><th>之後 120 天</th></tr>{ev}</table></div></details><div class=m style='margin-top:8px'>歷史統計/回測,不是投資建議。</div></div></div>")
    return chip, m


def prepare(A):
    """個股標籤。A = nkcard.load() 的還原價;營收還沒到 11 日反應完的月份,用上一個月"""
    global TAG
    TAG = {}
    try:
        r = pd.read_csv("data/rev.csv.gz", dtype={"code": str}); r["yoy"] = pd.to_numeric(r["yoy"], errors="coerce"); Y = r.pivot_table(index="ym", columns="code", values="yoy", aggfunc="last")
        c = A["c"].ffill(limit=5); ix = c.index
        for ym in reversed(Y.index[-3:]):
            t = (pd.Period(ym, "M") + 1).start_time; a, b = ix.searchsorted(t) - 1, ix.searchsorted(t + pd.Timedelta(days=10))
            if b >= len(ix): continue
            liq = (A["amt"].iloc[max(0, b - 19):b + 1].mean() >= 2e7) & (A["raw"].iloc[b] >= 10); ch = c.iloc[b] / c.iloc[a] - 1; ex = (ch - ch[liq].median()) * 100
            y = Y.loc[ym]; j = Y.index.get_loc(ym); base = Y.iloc[j - 3:j].mean(skipna=False); g = y[(y >= 20) & (y - base >= 15)].index
            for k in g:
                if k in ex.index and liq.get(k, False) and ex[k] == ex[k] and abs(ex[k]) >= 3: TAG[k] = (ex[k] > 0, float(ex[k]), float(y[k]), ym, f"{ix[b]:%m/%d}")
            print(f"利多反應:{ym} 營收,利多 {len(g)} 檔 → 有漲 {sum(v[0] for v in TAG.values())}、不漲 {sum(not v[0] for v in TAG.values())}"); break
    except Exception as e:
        print("利多反應失敗", e)


def tag(code):
    z = TAG.get(code)
    if not z: return ""
    up, ex, y, ym, d = z; w = f"{ym[5:].lstrip('0')} 月營收年增 {y:+.0f}%(比前 3 個月明顯變好),月初到 {d} 股價比同期其他股票{'多漲' if up else '少漲'} {abs(ex):.1f}%。"
    w += "回測抱 60 個交易日:贏 3~10% 的 3,678 筆 平均 +5.0%、勝率 51%、賺賠比 1.77;贏 10% 以上 2,206 筆 平均 +8.8%、勝率 50%、賺賠比 2.07" if up else "回測抱 60 個交易日:2,319 筆 平均 +3.1%、勝率 44%、賺賠比 1.73,幾乎沒有贏過其他股票"
    return (f" <span title='{_h.escape(w)}。只當參考,不改買賣規則' style='display:inline-block;padding:0 7px;border-radius:999px;font-size:11px;font-weight:800;white-space:nowrap;cursor:help;"
            + ("background:#fde4e1;color:#c0392b;border:1px solid #eeb0aa'>🔥 利多有漲" if up else "background:#eceff3;color:#4a5a6e;border:1px solid #c3ccd7'>⚠ 利多不漲") + "</span>")
