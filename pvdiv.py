"""量價背離提示(只當提示,不影響買賣規則):廣度背離那天,20 日平均成交金額比近 120 日最高時少 20% 以上 → 「量價也背離」。
2004~2026 回測 24 次廣度背離:兩種都有 13 次,60 天後平均 −4.0%、一年內跌 15% 以上 62%;只有廣度背離 11 次,+2.1%、27%。加進 6/6 規則績效幾乎不變(41.2 → 40.8 倍),所以不改規則"""
import pandas as pd

CUT, S = -0.20, pd.Series(dtype=float)
UCUT, U = 0.20, pd.Series(dtype=float)                       # 廣度回升那天:20 日平均成交金額比近 60 日最低時多 20% 以上 → 「+量增」(只當提示)


def load(vol, ix):
    """vol = 每日成交金額;ix = 交易日。缺的日子不補,那天就不顯示提示"""
    global S, U
    v = vol.astype(float).reindex(ix); a = v.rolling(20, min_periods=18).mean(); q = a / a.rolling(120, min_periods=110).max() - 1
    S = q[v.notna()].dropna(); U = (a / a.rolling(60, min_periods=50).min() - 1)[v.notna()].dropna()


def gap(d):
    d = pd.Timestamp(d); return float(S[d]) if d in S.index else None


def on(d):
    g = gap(d); return g is not None and g <= CUT


def txt(d, pre="・"):
    g = gap(d)
    return "" if g is None else pre + (f"量價也背離(量比高峰少 {-g:.0%}),可信度較高" if g <= CUT else ("量沒有縮" if g > -0.005 else f"量沒有明顯縮(比高峰少 {-g:.0%},不到 20%)"))



def ugap(d):
    d = pd.Timestamp(d); return float(U[d]) if d in U.index else None


def uon(d):
    g = ugap(d); return g is not None and g >= UCUT


def utxt(d, pre="・"):
    g = ugap(d)
    return "" if g is None else pre + (f"量也增加(比近 60 日最低多 {g:.0%}),加分" if g >= UCUT else f"量還沒增加(比近 60 日最低多 {g:.0%},不到 20%)")


UNOTE = "量增 = 20 日平均成交金額比近 60 日最低時多 20% 以上。8 次廣度回升裡有量增的只有 3 次,120 天後平均 +19.9%(2 次漲);沒量增的 5 次 +10.9%(4 次漲),但 2007 年底那次之後大跌。樣本很少,只當加分提示,買賣規則不變。"
NOTE = "量價背離 = 指數創新高,但 20 日平均成交金額比近 120 日最高時少 20% 以上。20 年 24 次廣度背離:量也背離的 13 次,60 天後平均 −4.0%、一年內跌 15% 以上的有 62%;量沒背離的 11 次是 +2.1%、27%。只當提示,買賣規則不變。"
