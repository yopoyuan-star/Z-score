"""🛟 樂活備援:股票抱著、6/6 沒出現,但週收盤跌破樂活下緣(20 週均線 −2σ)→ 照 6/6 同一套規則轉出。
全部買回後要先有一週收盤站上中軌(20 週均線)才重新啟動,避免剛買回就被洗掉。
2007~2026 回測:9 次轉出都是 6/6 先到,備援 0 次搶先(成績和只用 6/6 相同);假設 6/6 漏掉一次,9 次有 8 次補救後較好(平均 31.6 → 37.8 倍),只有 2014 較差"""
import pandas as pd

START = pd.Timestamp("2027-01-01")      # 這天起才生效,過去的轉出不受影響


def weeks(c):
    """{判斷日的位置: (週收盤, 中軌, 下緣)}。判斷日 = 週五;週五休市的那週,下一個交易日才能確定一週已結束 → 那天才判斷"""
    c = c.astype(float); w = c.dropna().resample("W-FRI").last().dropna(); mid = w.rolling(20).mean(); lo = mid - 2 * w.rolling(20).std()
    ix = c.index; wk = ix.to_period("W-FRI"); R = {}
    for i in range(len(ix)):
        end = i + 1 < len(ix) and wk[i + 1] != wk[i]; fri = ix[i].weekday() == 4
        if not (end or fri): continue
        j = i if fri else i + 1; k = wk[i].end_time.normalize()
        if k in mid.index and mid[k] == mid[k]: R[j] = (float(w[k]), float(mid[k]), float(lo[k]))
    return R


def now(c):
    """本週到目前為止的 (收盤, 中軌, 下緣)"""
    w = c.astype(float).dropna().resample("W-FRI").last().dropna(); m = w.rolling(20).mean(); s = w.rolling(20).std()
    return float(w.iloc[-1]), float(m.iloc[-1]), float(m.iloc[-1] - 2 * s.iloc[-1])


def state(cy, c):
    """→ dict(s=via 已用備援轉出 / out 空手 / hold 持有, arm 已啟動, px, mid, lo, hit 成立日)"""
    px, mid, lo = now(c); q = dict(px=px, mid=mid, lo=lo, arm=False, hit=None, gap=False)
    fd = (cy.get("sr") or {}).get("full_d")
    if cy["state"] == "持有": return dict(q, s="hold", arm=bool(cy.get("lhs")))
    if cy.get("via"): return dict(q, s="via", hit=cy["exit"])
    if fd is None or not cy["sr"].get("us_ok", True): return dict(q, s="out")      # 費半抓不到時 ③ 不可靠,先當還沒買回
    d0 = pd.Timestamp(fd[0]); arm = False                      # ③ 已全部買回,但原本的循環還沒切回持有 → 這裡自己接著看
    for i, (w, m_, l_) in weeks(c).items():
        if c.index[i] <= d0: continue
        if w > m_: arm = True
        elif arm and w < l_ and c.index[i] >= START: return dict(q, s="hold", arm=True, hit=c.index[i], gap=True)
    return dict(q, s="hold", arm=arm, gap=True)


def html(q):
    ck = lambda o: "<b class=ok>☑</b>" if o else "<b class=no>☐</b>"; s = q["s"]; f = lambda d: f"{d:%m/%d}"; g = q["lo"] / q["px"] - 1
    msg, col = ((f"⚠ {f(q['hit'])} 備援成立,照 6/6 規則轉出" if q["hit"] is not None else None), "#c1121f")
    if msg is None:
        msg, col = (("目前空手(轉出中),全部買回後才啟動", "#c1121f") if s == "out" else
                    (f"持有中,備援啟動中(再跌 {-g:.1%} 才會觸發)" if g < 0 else "持有中,本週收盤若維持在下緣以下就成立", "#1a7f37" if g < 0 else "#c1121f") if q["arm"] else
                    ("持有中,等一週收盤站上中軌後啟動", "#b35300"))
    held = s != "out"
    return f"""<div class=ins id=lhbak style='border-color:#1a5fb4'><div><b class=it>🛟 樂活備援</b><br><span class=mu>6/6 沒出現時的第二道出場</span><br><b style="color:{col}">{msg}</b></div>
<div class=ic><b>週收盤跌破樂活下緣</b> <span class=mu>3 格全打 V → 照 6/6 規則轉出(反1、中華電、現金)</span><br>{ck(held)} 股票已全部買回、抱著　{ck(held and (q['arm'] or s == 'via'))} 買回後有一週站上中軌({q['mid']:,.0f})<br>
{ck(held and (q['hit'] is not None or q['px'] < q['lo']))} 週收盤 &lt; 下緣({q['lo']:,.0f}),現在 {q['px']:,.0f}</div>
<div class=ib><span class=mu>↳ 6/6 先到就照 6/6,兩個只做一次。近 20 年 9 次都是 6/6 先到,備援沒搶先過;假設 6/6 漏掉一次,9 次有 8 次靠它補救後較好,2014 較差。歷史回測不代表未來</span></div></div>"""


def lines(q):
    """LINE 用:只有抱著股票或成立時才寫"""
    if q["s"] == "via" or q["s"] == "out": return []
    if q["hit"] is not None: return [f"⚠ 樂活備援 {q['hit']:%m/%d} 成立(週收盤跌破下緣):6/6 沒出現也請照 6/6 規則轉出"]
    return [f"🛟 樂活備援:週收盤跌破 {q['lo']:,.0f}(現在 {q['px']:,.0f})→ 照 6/6 規則轉出" if q["arm"] else f"🛟 樂活備援:等一週收盤站上中軌 {q['mid']:,.0f} 後啟動"]
