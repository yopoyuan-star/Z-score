"""融資跌幅 vs 大盤跌幅:大盤從近一年最高收盤下跌時,上市融資餘額跌了多少。
融資跌幅 ÷ 大盤跌幅 = 融資(散戶槓桿)出清的程度;2001 年以來 11 次真正落底時平均 1.19 倍(±1σ 0.88~1.50);沒落底的 2 次(2007/08、2024/08)都在 0.45 倍以下。
資料:證交所 MI_MARGN 信用交易統計「融資金額(仟元)今日餘額」,每天補進 data/margin_bal.csv(億元)。"""
import html as _h
import json
import os
import time
import urllib.request
from datetime import timedelta

import pandas as pd

PATH = os.path.join("data", "margin_bal.csv")
# 歷次大跌 15% 以上(2001 起,證交所融資資料從 2001 年開始;大盤高點日 → 大盤低點日,融資以大盤高點當天為基準;單位 億元)
# 「沒落底」= 一年內又跌破這個低點
HIST = [
        ('2001/02/15', '2001/10/03', 6104.0, 3446.0, 2416.68, 1111.31, '落底'),
        ('2002/04/22', '2002/10/11', 6462.0, 3850.0, 2751.94, 1800.44, '落底'),
        ('2004/03/04', '2004/08/04', 7034.1, 5316.87, 3372.7, 2587.57, '落底'),
        ('2006/05/08', '2006/07/17', 7474.05, 6257.8, 2653.67, 2418.17, '落底'),
        ('2007/07/24', '2007/08/17', 9744.06, 8090.29, 3634.57, 3725.51, '沒落底'),
        ('2007/10/29', '2008/11/20', 9809.88, 4089.93, 4132.91, 1180.53, '落底'),
        ('2011/01/28', '2011/12/19', 9145.35, 6633.33, 3161.0, 1982.88, '落底'),
        ('2015/04/27', '2015/08/24', 9973.12, 7410.34, 2152.56, 1325.25, '落底'),
        ('2018/01/23', '2019/01/04', 11253.11, 9382.51, 1750.18, 1261.55, '落底'),
        ('2020/01/14', '2020/03/19', 12179.81, 8681.34, 1419.42, 928.64, '落底'),
        ('2022/01/04', '2022/10/25', 18526.35, 12666.12, 2835.77, 1678.84, '落底'),
        ('2024/07/11', '2024/08/05', 24390.03, 19830.88, 3345.42, 3075.69, '沒落底'),
        ('2025/01/07', '2025/04/09', 23651.27, 17391.76, 3291.73, 2237.85, '落底'),
]
_R = [((ml / mh - 1) / (lo / hi - 1)) for _, _, hi, lo, mh, ml, o in HIST if o == "落底"]
AVG = sum(_R) / len(_R)
SD = (sum((x - AVG) ** 2 for x in _R) / (len(_R) - 1)) ** .5


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=30))


def update(today, max_back=15):
    """補齊最近 max_back 天的上市融資餘額(億),回傳 Series"""
    try:
        df = pd.read_csv(PATH, parse_dates=["date"]).set_index("date")
    except Exception:
        df = pd.DataFrame(columns=["bal"])
    have = set(df.index)
    for k in range(max_back, -1, -1):
        d = pd.Timestamp(today.date()) - timedelta(days=k)
        if d.weekday() >= 5 or d in have:
            continue
        try:
            a = _get(f"https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={d:%Y%m%d}&selectType=MS&response=json")
            if a.get("stat") == "OK":
                df.loc[d] = round(float(str(a["tables"][0]["data"][2][5]).replace(",", "")) / 1e5, 2)
        except Exception as e:
            print("融資餘額抓取失敗", d.date(), e)
        time.sleep(2)
    df = df.sort_index()
    try:
        os.makedirs("data", exist_ok=True)
        df.to_csv(PATH, index_label="date", float_format="%.2f")
    except Exception as e:
        print("融資餘額寫檔失敗", e)
    return df["bal"].astype(float) if len(df) else None


def _hv(x0, x1, w, labels):
    return ' data-hv="' + _h.escape(json.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels, "n": "", "up": 1}, ensure_ascii=False)) + '"'


def html(close, bal):
    """close:加權收盤(日期索引);bal:融資餘額(億)。回傳卡片 HTML"""
    if bal is None or len(bal) < 20:
        return ""
    close = close.astype(float).copy(); close.index = pd.to_datetime(close.index)
    w = close.iloc[-250:]; hi_d = w.idxmax(); hi = float(w.max())
    now_d, now = close.index[-1], float(close.iloc[-1])
    b = bal[bal.index <= hi_d]
    ref_d, ref = (b.index[-1], float(b.iloc[-1])) if len(b) else (bal.index[0], float(bal.iloc[0]))
    mb = bal[bal.index <= now_d]; m_now, m_d = float(mb.iloc[-1]), mb.index[-1]
    idd = now / hi - 1; mdd = m_now / ref - 1
    ratio = mdd / idd if idd <= -0.10 else None
    # ---- 走勢圖:大盤高點前 40 個交易日起
    st = max(close.index[max(close.index.get_loc(hi_d) - 40, 0)], bal.index[0])
    dd = pd.DataFrame({"i": close / hi - 1, "m": bal / ref - 1}).loc[st:].dropna()
    dd = dd[dd.index.isin(bal.index)]
    if len(dd) < 5:
        return ""
    W, H, L, R, T, B = 300, 104, 30, 50, 8, 14
    pw, ph = W - L - R, H - T - B
    lo = min(dd.min().min(), -0.05) * 1.1; top = max(dd.max().max(), 0) + 0.03
    x = lambda k: L + pw * k / max(len(dd) - 1, 1)
    y = lambda v: T + ph * (top - v) / (top - lo)
    o = []
    v = 0.0
    while v >= lo:
        o.append(f"<line x1='{L}' x2='{L + pw}' y1='{y(v):.1f}' y2='{y(v):.1f}' stroke='var(--line)' stroke-width='{.8 if v == 0 else .4}'/>"
                 f"<text x='{L - 2}' y='{y(v) + 3:.1f}' text-anchor='end' fill='var(--mut)'>{v:.0%}</text>")
        v -= 0.1
    k_hi = dd.index.get_indexer([hi_d], method="nearest")[0]
    o.append(f"<line x1='{x(k_hi):.1f}' x2='{x(k_hi):.1f}' y1='{T}' y2='{T + ph}' stroke='#999' stroke-dasharray='2 2'/>"
             f"<text x='{x(k_hi) + 2:.1f}' y='{T + 8}' fill='var(--mut)'>高點 {hi_d:%m/%d}</text>")
    for col, c, sw in (("i", "#1565c0", 1.4), ("m", "#e67e22", 1.6)):
        o.append(f"<polyline points='{' '.join(f'{x(k):.1f},{y(v):.1f}' for k, v in enumerate(dd[col]))}' fill='none' stroke='{c}' stroke-width='{sw}'/>")
    li, lm = float(dd["i"].iloc[-1]), float(dd["m"].iloc[-1])
    yi, ym = y(li), y(lm)
    if abs(yi - ym) < 10: (yi, ym) = (yi - 5, ym + 5) if yi < ym else (yi + 5, ym - 5)
    o.append(f"<text x='{L + pw + 3}' y='{yi + 3:.1f}' fill='#1565c0' font-weight='700'>大盤 {li:+.1%}</text>"
             f"<text x='{L + pw + 3}' y='{ym + 3:.1f}' fill='#e67e22' font-weight='700'>融資 {lm:+.1%}</text>")
    o.append(f"<text x='{L}' y='{H - 2}' fill='var(--mut)'>{dd.index[0]:%m/%d}</text><text x='{L + pw}' y='{H - 2}' text-anchor='end' fill='var(--mut)'>{dd.index[-1]:%m/%d}</text>")
    lab = [f"{d:%Y/%m/%d}\n大盤 {float(close.loc[d]):,.0f}({r.i:+.1%})\n融資 {float(bal.loc[d]):,.0f} 億({r.m:+.1%})"
           + (f"\n融資跌幅 ÷ 大盤跌幅 {r.m / r.i:.2f} 倍" if r.i <= -0.10 else "") for d, r in dd.iterrows()]
    svg = f"<svg{_hv(x(0), x(len(dd) - 1), W, lab)} viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:3px' font-size='9'>" + "".join(o) + "</svg>"
    # ---- 倍數刻度條
    lo_b, hi_b = AVG - SD, AVG + SD
    if ratio is None:
        verdict, vc = f"大盤離高點只跌 {idd:.1%},還沒進入修正(跌 10% 以上才計算)", "var(--mut)"
    elif ratio >= AVG:
        verdict, vc = f"已達過去落底的平均水準({AVG:.2f} 倍)→ 融資籌碼清洗充分,<b>落底機率高</b>", "#d9534f"
    elif ratio >= lo_b:
        tgt = ref * (1 + AVG * idd)
        verdict, vc = (f"進入過去落底區間(±1σ {lo_b:.2f}~{hi_b:.2f} 倍)的下緣 → <b>可能接近落底</b>,但還沒到平均;"
                       f"若大盤不再跌,融資降到約 {tgt:,.0f} 億(再少 {m_now - tgt:,.0f} 億)才到平均水準"), "#e67e22"
    else:
        verdict, vc = f"低於過去落底區間({lo_b:.2f} 倍以下),籌碼還沒洗乾淨,<b>小心像 2024/08 之後再殺一段</b>", "#2e9e5b"
    bar = ""
    if ratio is not None:
        bw, b0, b1 = 300, 0.0, 2.0
        bx = lambda v: 4 + (bw - 8) * (min(max(v, b0), b1) - b0) / (b1 - b0)
        bar = (f"<svg viewBox='0 0 {bw} 30' width='100%' style='display:block;max-width:{bw}px;margin-top:3px' font-size='8.5'>"
               f"<rect x='4' y='6' width='{bw - 8}' height='7' fill='#e9ecef'/>"
               f"<rect x='{bx(lo_b):.1f}' y='6' width='{bx(hi_b) - bx(lo_b):.1f}' height='7' fill='#f0a040' opacity='.45'/>"
               f"<line x1='{bx(AVG):.1f}' x2='{bx(AVG):.1f}' y1='3' y2='16' stroke='#d9534f' stroke-width='1.4'/>"
               + "".join(f"<text x='{bx(v):.1f}' y='26' text-anchor='middle' fill='var(--mut)'>{v:g}</text>" for v in (0, 0.5, 1, 1.5, 2) if abs(v - AVG) > 0.2)
               + f"<text x='{bx(AVG):.1f}' y='26' text-anchor='middle' fill='#d9534f'>平均 {AVG:.2f}</text>"
               f"<path d='M{bx(ratio) - 4:.1f},0 L{bx(ratio) + 4:.1f},0 L{bx(ratio):.1f},6Z' fill='#222'/>"
               f"<line x1='{bx(ratio):.1f}' x2='{bx(ratio):.1f}' y1='5' y2='14' stroke='#222' stroke-width='1.8'/></svg>")
    # ---- 歷年表
    def cl(v): return "#2e9e5b" if v < 0 else "#d9534f"
    rows = ""
    for a, b_, h_, l_, mh, ml, oc in HIST:
        i_, m_ = l_ / h_ - 1, ml / mh - 1; r_ = m_ / i_
        rows += (f"<tr><td>{a[2:]}<br><small>→{b_[2:]}</small></td><td style='color:{cl(i_)}'>{i_:+.1%}</td><td style='color:{cl(m_)}'>{m_:+.1%}</td>"
                 f"<td style='font-weight:700'>{r_:.2f}</td><td><small style='color:{'#2e9e5b' if oc == '落底' else '#d9534f'}'>{oc}</small></td></tr>")
    rows += (f"<tr class=now><td>{hi_d:%y/%m/%d}<br><small>→{now_d:%m/%d}</small></td><td style='color:{cl(idd)}'>{idd:+.1%}</td><td style='color:{cl(mdd)}'>{mdd:+.1%}</td>"
             f"<td style='font-weight:700;color:{vc}'>{'—' if ratio is None else f'{ratio:.2f}'}</td><td><small>進行中</small></td></tr>"
             f"<tr class=sxs><td colspan=3>2001 起落底 {len(_R)} 次 平均 / ±1σ</td><td style='font-weight:700'>{AVG:.2f}</td><td><small>{lo_b:.2f}~{hi_b:.2f}</small></td></tr>")
    tip = ("融資跌幅 ÷ 大盤跌幅:大盤從近一年最高收盤跌下來時,上市融資餘額(以大盤高點當天為基準)跌了幾倍。"
           f"2001 年以來大跌 15% 以上共 13 次:11 次真正落底,倍數平均 {AVG:.2f}(±1σ {lo_b:.2f}~{hi_b:.2f});沒落底的 2007/08(−0.15 倍,融資還在增加)和 2024/08(0.43 倍)都在 0.5 倍以下,之後又再跌一段。"
           "2010 年以前落底時倍數常不到 1(2002、2004、2006),近 10 年落底多在 1.2~1.7。只算上市、不含上櫃,只當籌碼面參考,買回時機仍照 ③。資料:證交所 MI_MARGN(2001 起)")
    return (f"<div class='altb mgdd' title='{tip}'><div><b>📉 融資跌幅 vs 大盤跌幅</b> <span>上市・以大盤高點日為基準</span></div>"
            f"<div style='margin:2px 0;font-size:12.5px;line-height:1.5'>大盤 {hi:,.0f}({hi_d:%m/%d})→ <b>{now:,.0f}</b> <b style='color:{cl(idd)}'>{idd:+.1%}</b>"
            f"<br>融資 {ref:,.0f} 億({ref_d:%m/%d})→ <b>{m_now:,.0f} 億</b>({m_d:%m/%d}) <b style='color:{cl(mdd)}'>{mdd:+.1%}</b>"
            f"<br>融資跌幅 ÷ 大盤跌幅 = <b style='font-size:15px;color:{vc}'>{'—' if ratio is None else f'{ratio:.2f} 倍'}</b>"
            f"<br><small style='color:{vc}'>{verdict}</small></div>"
            + bar +
            f"<div style='font-size:11px;margin-top:2px'><span style='color:#1565c0;font-weight:700'>━ 大盤跌幅</span>  <span style='color:#e67e22;font-weight:700'>━ 融資跌幅</span></div>"
            + svg +
            "<details class=sxd style='margin-top:4px'><summary><span class=sxo>▼ 歷年數據</span><span class=sxc>▲ 收合</span>(平均 ±1σ)</summary>"
            "<table class=rt style='width:100%;margin-top:4px;font-size:12px'><tr><th>高點→低點</th><th>大盤</th><th>融資</th><th>倍數</th><th>之後</th></tr>"
            + rows + "</table></details></div>")
