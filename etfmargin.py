"""熱門 ETF 融資餘額(近 3 個月):0050 / 0052 / 00981A / 00631L / 00685L。
資料來源 FinMind(融資融券 TaiwanStockMarginPurchaseShortSale、收盤 TaiwanStockPrice),每檔 2 次請求;失敗只顯示『暫無資料』。"""
import json
import time
import urllib.request
from datetime import datetime, timedelta

import pandas as pd

ETFS = [("0050", "元大台灣50"), ("0052", "富邦科技"), ("00981A", "主動統一台股增長"), ("00631L", "元大台灣50正2"), ("00685L", "群益臺灣加權正2")]
API = "https://api.finmindtrade.com/api/v4/data?dataset={ds}&data_id={id}&start_date={st}"
UP, DOWN = "#d9534f", "#2e9e5b"


def _get(ds, sid, st):
    for k in range(3):
        try:
            req = urllib.request.Request(API.format(ds=ds, id=sid, st=st), headers={"User-Agent": "Mozilla/5.0"})
            js = json.load(urllib.request.urlopen(req, timeout=40))
            if js.get("status") == 200:
                return pd.DataFrame(js.get("data") or [])
        except Exception as e:
            print("ETF 融資抓取失敗", ds, sid, e)
        time.sleep(2 * (k + 1))
    return None


def fetch(days=100):
    """回傳 {代號: DataFrame(index=日期, bal=融資餘額張, px=收盤)}"""
    st = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    out = {}
    for sid, _ in ETFS:
        m, p = _get("TaiwanStockMarginPurchaseShortSale", sid, st), _get("TaiwanStockPrice", sid, st)
        if m is None or m.empty:
            continue
        d = pd.DataFrame({"bal": m.set_index("date")["MarginPurchaseTodayBalance"].astype(float)})
        if p is not None and not p.empty:
            d = d.join(p.set_index("date")["close"].astype(float).rename("px"))
        d.index = pd.to_datetime(d.index)
        out[sid] = d.sort_index()
    return out


def _hv(x0, x1, w, labels):
    """圖表滑鼠提示(和主網頁 HV_JS 共用):放在 <svg> 上的 data-hv 屬性,每個點一段文字,換行用 \\n"""
    import html as _h, json as _j
    return ' data-hv="' + _h.escape(_j.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": ""}, ensure_ascii=False)) + '"'


def spark(d, W=300, H=70):
    """融資餘額(橘色面積)+ 收盤(藍線,右軸自動縮放)"""
    b = d["bal"].dropna()
    if len(b) < 5:
        return ""
    L, R, T, B = 2, 54, 6, 12
    pw, ph = W - L - R, H - T - B
    x = lambda i: L + i / (len(b) - 1) * pw
    lo, hi = float(b.min()), float(b.max())
    pad = (hi - lo) * .1 or hi * .05 or 1
    lo, hi = lo - pad, hi + pad
    y = lambda v: T + (hi - v) / (hi - lo) * ph
    pts = [f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(b.values)]
    _px = d["px"].reindex(b.index) if "px" in d else None
    _lab = [f"{k:%Y/%m/%d}\n融資 {v:,.0f} 張" + (f"({v - b.iloc[i - 1]:+,.0f})" if i else "")
            + (f"\n收盤 {_px.iloc[i]:,.2f}" if _px is not None and _px.iloc[i] == _px.iloc[i] else "") for i, (k, v) in enumerate(b.items())]
    o = [f"<svg{_hv(L, L + pw, W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px' font-size='9'>",
         f"<polygon points='{L},{T + ph} {' '.join(pts)} {x(len(b) - 1):.1f},{T + ph}' fill='#f0a040' opacity='.22'/>",
         f"<polyline points='{' '.join(pts)}' fill='none' stroke='#e67e22' stroke-width='1.6'/>"]
    if "px" in d and d["px"].notna().sum() > 5:
        px = d["px"].reindex(b.index).ffill()
        pl, phh = float(px.min()), float(px.max())
        py = lambda v: T + (phh - v) / ((phh - pl) or 1) * ph
        o.append("<polyline points='" + " ".join(f"{x(i):.1f},{py(v):.1f}" for i, v in enumerate(px.values) if v == v)
                 + "' fill='none' stroke='#1565c0' stroke-width='1' opacity='.75'/>")
    i_mx = int(b.values.argmax())
    o.append(f"<circle cx='{x(i_mx):.1f}' cy='{y(b.iloc[i_mx]):.1f}' r='2.5' fill='#e67e22'><title>最高 {b.iloc[i_mx]:,.0f} 張 {b.index[i_mx]:%m/%d}</title></circle>")
    o.append(f"<text x='{W - R + 3}' y='{y(float(b.iloc[-1])) + 3:.1f}' fill='#e67e22' font-weight='700'>{b.iloc[-1]:,.0f}</text>")
    yl = y(float(b.iloc[-1])) + 3
    if abs(yl - (y(float(b.max())) + 3)) > 11:            # 最新值離最高/最低標籤太近就不重複標
        o.append(f"<text x='{W - R + 3}' y='{y(float(b.max())) + 3:.1f}' fill='#999'>{float(b.max()):,.0f}</text>")
    if abs(yl - (y(float(b.min())) + 3)) > 11:
        o.append(f"<text x='{W - R + 3}' y='{y(float(b.min())) + 3:.1f}' fill='#999'>{float(b.min()):,.0f}</text>")
    o.append(f"<text x='{L}' y='{H - 1}' fill='#999'>{b.index[0]:%m/%d}</text><text x='{L + pw}' y='{H - 1}' text-anchor='end' fill='#999'>{b.index[-1]:%m/%d}</text></svg>")
    return "".join(o)


COLORS = {"0050": "#4e79a7", "0052": "#76b7b2", "00981A": "#59a14f", "00631L": "#f28e2b", "00685L": "#b07aa1"}


def total_html(data, W=300, H=120):
    """表頭:5 檔融資金額加總 → 占比值條 + 每日堆疊直條(合計走勢)+ 10 日均線"""
    amt = {}
    for sid, _ in ETFS:                                   # 融資金額(億)= 融資餘額張 × 1000 股 × 收盤
        d = data.get(sid)
        if d is None or "px" not in d or d["bal"].notna().sum() == 0 or d["px"].notna().sum() == 0:
            continue
        amt[sid] = d["bal"] * d["px"].ffill().bfill() * 1000 / 1e8
    bal = pd.DataFrame(amt)
    if bal.empty or len(bal) < 5:
        return ""
    bal = bal.sort_index().ffill().fillna(0.0)
    tot = bal.sum(axis=1)
    now, first = float(tot.iloc[-1]), float(tot.iloc[0])
    d5 = float(tot.iloc[-6]) if len(tot) > 5 else first
    c3, c5 = (now / first - 1) if first else 0, (now / d5 - 1) if d5 else 0
    col = lambda v: UP if v >= 0 else DOWN
    o = [f"<div class=emsum><div class=emt><span><b>5 檔融資金額合計</b></span><em>{now:,.1f} 億</em></div>"
         f"<small>近 5 日 <b style='color:{col(c5)}'>{c5:+.1%}</b>・3 個月 <b style='color:{col(c3)}'>{c3:+.1%}</b>"
         f"・區間最高 {float(tot.max()):,.1f} 億({tot.idxmax():%m/%d})</small>"]
    # 占比值條(最新一天)
    last = bal.iloc[-1]
    o.append("<div style='display:flex;height:14px;border-radius:3px;overflow:hidden;margin:4px 0 2px'>")
    for sid in bal.columns:
        sh = float(last[sid]) / now if now else 0
        if sh > 0:
            o.append(f"<span title='{sid} {float(last[sid]):,.1f} 億 {sh:.0%}' style='width:{sh * 100:.2f}%;background:{COLORS.get(sid, '#999')};"
                     f"color:#fff;font-size:9px;line-height:14px;text-align:center;overflow:hidden;white-space:nowrap'>{f'{sh:.0%}' if sh >= .08 else ''}</span>")
    o.append("</div><div style='font-size:10px;line-height:1.5'>" + " ".join(
        f"<span style='white-space:nowrap'><i style='display:inline-block;width:8px;height:8px;background:{COLORS.get(s, '#999')};margin-right:2px'></i>{s} {float(last[s]) / now:.0%}</span>"
        for s in bal.columns) + "</div>")
    # 每日堆疊直條 + 合計 10 日均線
    L, R, T, B = 2, 54, 6, 12
    pw, ph = W - L - R, H - T - B
    n = len(tot)
    hi = float(tot.max()) * 1.05 or 1
    y = lambda v: T + (hi - v) / hi * ph
    bw = pw / n
    ma = tot.rolling(10, min_periods=1).mean()
    _lab = [f"{k:%Y/%m/%d}\n合計 {float(tot.iloc[i]):,.1f} 億(10日均 {float(ma.iloc[i]):,.1f})\n"
            + "\n".join(f"{sid} {float(bal.iloc[i][sid]):,.1f} 億" for sid in bal.columns if float(bal.iloc[i][sid]) > 0) for i, k in enumerate(tot.index)]
    o.append(f"<svg{_hv(L + .4 * bw, L + (n - 1 + .4) * bw, W, _lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px' font-size='9'>")
    for i in range(n):
        acc = 0.0
        for sid in bal.columns:
            v = float(bal.iloc[i][sid])
            if v <= 0:
                continue
            o.append(f"<rect x='{L + i * bw:.2f}' y='{y(acc + v):.1f}' width='{max(bw * .8, .6):.2f}' height='{y(acc) - y(acc + v):.1f}' fill='{COLORS.get(sid, '#999')}'/>")
            acc += v
    o.append("<polyline points='" + " ".join(f"{L + (i + .4) * bw:.1f},{y(float(v)):.1f}" for i, v in enumerate(ma.values))
             + "' fill='none' stroke='#c0392b' stroke-width='1.6'/>")
    o.append(f"<text x='{W - R + 3}' y='{y(now) + 3:.1f}' fill='#333' font-weight='700'>{now:,.1f}億</text>")
    if abs(y(now) - y(float(tot.max()))) > 11:
        o.append(f"<text x='{W - R + 3}' y='{y(float(tot.max())) + 3:.1f}' fill='#999'>{float(tot.max()):,.1f}</text>")
    o.append(f"<text x='{W - R + 3}' y='{T + ph}' fill='#999'>0</text>")
    o.append(f"<text x='{L}' y='{H - 1}' fill='#999'>{tot.index[0]:%m/%d}</text><text x='{L + pw}' y='{H - 1}' text-anchor='end' fill='#999'>{tot.index[-1]:%m/%d}</text>"
             f"<text x='{L + 2}' y='{T + 8}' fill='#c0392b'>━ 合計金額 10 日均線</text></svg></div>")
    return "".join(o)


def html(data=None):
    data = data if data is not None else fetch()
    head = ("<style>.emb .pyh{flex-wrap:wrap}.emxb{margin-left:auto;border:1.5px solid #e67e22;color:#e67e22;background:var(--bg);border-radius:6px;padding:0 8px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap;line-height:1.5}"
            ".emxb:hover{background:#e67e22;color:#fff}.emb:not(.open) .emdt{display:none}</style>"
            "<div class='pyb emb'><div class=pyh><b>💳 ETF 融資餘額(近 3 個月)</b><small>張・<span style='color:#e67e22'>━ 融資</span> <span style='color:#1565c0'>━ 股價</span></small>"
            "<button type=button class=emxb title='展開/收起各檔明細'>展開 ▾</button></div>")
    js = ("<script>(function(){var c=document.currentScript.previousElementSibling;if(!c)return;var b=c.querySelector('.emxb');if(!b)return;"
          "function set(o){c.classList.toggle('open',o);b.textContent=o?'收起 ▴':'展開 ▾';try{localStorage.setItem('emopen',o?'1':'')}catch(e){}}"
          "b.addEventListener('click',function(){set(!c.classList.contains('open'))});var o0=false;try{o0=localStorage.getItem('emopen')==='1'}catch(e){}set(o0)})();</script>")
    if not data:
        return head.replace("<button type=button class=emxb title='展開/收起各檔明細'>展開 ▾</button>", "") + "<div class=emr>暫無資料(FinMind 抓取失敗)</div></div>"
    rows = [total_html(data)]
    for sid, nm in ETFS:
        d = data.get(sid)
        if d is None or d["bal"].dropna().empty:
            rows.append(f"<div class=emr><b>{sid}</b> {nm}<small>暫無資料</small></div>")
            continue
        b = d["bal"].dropna()
        now, first = float(b.iloc[-1]), float(b.iloc[0])
        d5 = float(b.iloc[-6]) if len(b) > 5 else first
        c3, c5 = (now / first - 1) if first else 0, (now / d5 - 1) if d5 else 0
        col = lambda v: UP if v >= 0 else DOWN
        rows.append(f"<div class=emr><div class=emt><span><b>{sid}</b> {nm}</span><em>{now:,.0f} 張</em></div>"
                    f"<small>近 5 日 <b style='color:{col(c5)}'>{c5:+.1%}</b>・3 個月 <b style='color:{col(c3)}'>{c3:+.1%}</b>"
                    f"・區間最高 {float(b.max()):,.0f}({b.idxmax():%m/%d})</small>{spark(d)}</div>")
    return (head + rows[0] + "<div class=emdt>" + "".join(rows[1:]) + "</div>"          # 各檔明細預設收起
            + "<small style='color:var(--mut);display:block;margin-top:4px'>融資餘額大增 = 散戶用槓桿追進;股價跌但融資不減,小心斷頭賣壓。資料來源 FinMind(證交所/櫃買)。</small></div>" + js)
