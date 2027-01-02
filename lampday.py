"""每盞訊號燈下面多兩行:①「🕐 m/d 亮燈・第 N 天」或「🕐 m/d 亮過,m/d 條件結束」②近 20 個交易日的亮度軌跡(一格一天)。
條件一消失就熄(變灰),熄了 20 個交易日內還留著 ① 的灰字。
為什麼不留著亮:2008~2026 回測,落底組合提早熄的 5 批,亮燈隔天買 60 天 +4.4%,熄了才買只剩 +0.8%;利空不跌 10 批是 +4.6% 對 +2.6%。
只影響顯示,不影響買賣規則、LINE、回測。
亮度 = 符合幾成條件(0~1,1 = 亮燈)。能從歷史資料算的每次整段重算;算不出來的從上線那天起每天記在 data/lamps.json {燈: {日期: 亮度}},沒資料的日子畫空框"""
import json, os, re
import numpy as np
import pandas as pd

N, KEEP = 20, 260
PATH = "data/lamps.json"
CSS = ("<style>.lbox .lampp .ldb{display:block!important;font-size:12px;font-weight:700;margin-top:3px;white-space:normal}.lbox .lampp .ldb.o{font-weight:500}"
       ".lbox .lampp .ldh{display:flex!important;align-items:flex-end;gap:2px;height:16px;margin-top:4px;font-size:11px;font-weight:500;line-height:1;flex-basis:100%;white-space:nowrap}"
       ".ldh em{font-style:normal;margin-right:4px}.ldh em+i{margin-left:0}.ldh i+em{margin:0 0 0 5px}.ldh i{display:block;width:6px;border-radius:1.5px;background:#b9c0c9;box-sizing:border-box;flex:none}"
       ".ldh i.f{height:14px}.ldh i.u{height:14px;background:none;border:1px dashed #c3c9d1}.lb1 .ldh i.f{background:#0a8f3c}.lb2 .ldh i.f{background:#e60000}.lb3 .ldh i.f{background:#1a5fb4}"
       ".lampp [data-z] .ldh i{background:#ffffff70}.lampp [data-z] .ldh i.f{background:#fff}.lampp [data-z] .ldh i.u{background:none;border-color:#ffffff90}"
       ".ldn{font-size:11.5px;color:#667;line-height:1.5;margin:-2px 2px 0}</style>")
NOTE = "<div class=ldn>小格子 = 近 20 個交易日,最右邊是今天。<b>高的深色格</b> = 那天亮燈,矮的灰格 = 條件只符合一部分,貼底的短線 = 都沒符合,虛線框 = 還沒有紀錄。</div>"
S = {}


def load():
    global S
    try: S = json.load(open(PATH, encoding="utf-8"))
    except Exception: S = {}


def save():
    os.makedirs("data", exist_ok=True); json.dump(S, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def hist(k, lit, ix, ser=None):
    """→ 近 KEEP 天的亮度 list(None = 沒資料);今天一律以燈的實際狀態為準"""
    h = S.setdefault(k, {}); ds = [f"{d:%Y-%m-%d}" for d in ix[-KEEP:]]
    if ser is not None:
        for d, v in zip(ds, ser.reindex(ix[-KEEP:]).astype(float)):
            if v == v: h[d] = round(min(1., max(0., float(v))), 2)
    t = ds[-1]; h[t] = 1 if lit else min(h.get(t, 0), .9)
    S[k] = {d: h[d] for d in ds if d in h}
    return [h.get(d) for d in ds]


def text(H, ix):
    """(何時亮、第幾天 / 何時結束, 是不是已經熄)"""
    ix = ix[-KEEP:]; n = len(H) - 1; on = lambda i: H[i] is not None and H[i] >= 1; j = n
    while j >= 0 and not on(j): j -= 1
    if j < 0: return "", True
    a = j
    while a > 0 and on(a - 1): a -= 1
    cut = a == 0 or H[a - 1] is None                                        # 再早沒有紀錄 → 只能說「至少」
    if j == n: return (f"🕐 已亮 {n - a + 1} 天以上" if cut and a < n else f"🕐 {ix[a]:%m/%d} 亮燈・第 {n - a + 1} 天"), False
    return (f"🕐 {ix[a]:%m/%d} 亮過,{ix[j + 1]:%m/%d} 條件結束" if n - j <= N else ""), True


def put(k, chip, ix, ser=None, badge=True):
    """chip = 一個按鈕(<a>、<span> 或 <summary>)→ 加上亮燈日和軌跡;ser = 歷史亮度;badge=False = 燈上已經寫日期"""
    m = re.search(r"<(a|span|summary)\b[^>]*>", chip or "")
    if not m: return chip or ""
    z = re.search(r" data-z='?(\w)'?", m[0])
    try:
        H = hist(k, bool(z) and z[1] == "1", ix, ser); t, off = text(H, ix)
        if (z and z[1] == "s") or (not badge and not off): t = ""
        q = ([None] * N + H)[-N:]; c = sum(v is not None and v >= 1 for v in q)
        b = "".join("<i class=u></i>" if v is None else "<i class=f></i>" if v >= 1 else f"<i style='height:{2 + round(v * 9)}px'></i>" for v in q)
        x = (f"<span class='ldb{' o' if off else ''}'>{t}</span>" if t else "") + (f"<span class=ldh><em>近 20 天</em>{b}<em>亮 {c} 天</em></span>" if sum(v is not None for v in q) > 1 else "")
    except Exception as e: print("亮燈日失敗", k, e); return chip
    j = chip.rfind(f"</{m[1]}>"); return chip[:j] + x + chip[j:]


def many(ks, html, pat, ix, sers, **kw):
    """一段 HTML 裡有好幾個燈 → 依序處理"""
    it = iter(zip(ks, sers)); return re.sub(pat, lambda m: (lambda p: put(p[0], m[0], ix, p[1], **kw) if p else m[0])(next(it, None)), html, flags=re.S)


def ser(ix, spans, base=0.):
    """亮燈區間 [(開始, 最後成立日)] → 每日 0/1"""
    return pd.Series([1. if any(a <= d <= b for a, b in spans) else base for d in ix], ix)


def five(c, days=60):
    """五線樂活:五線 ≤ −1σ、樂活 > 20%,兩個都要(算法同 build.py 的 FLV)"""
    c = c.dropna().astype(float); n = int(252 * 3.5); x = np.arange(n); o = {}
    for i in range(max(n, len(c) - days), len(c)):
        y = c.iloc[i + 1 - n:i + 1].to_numpy(); a, b = np.polyfit(x, y, 1); r = y - (a * x + b); w = c.iloc[:i + 1].iloc[-160:].resample("W-FRI").last().dropna().iloc[-20:]
        z = r[-1] / np.std(r); s = w.std(); o[c.index[i]] = ((z <= -1) + ((w.iloc[-1] - w.mean() + 2 * s) / (4 * s) > .2) if z <= 0 else 0) / 2
    return pd.Series(o)
