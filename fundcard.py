"""基金 / ETF 績效分析卡片
分 ETF、基金兩大類,再分 主動/被動、境內/境外;每類取前幾名。
表格:今日、近 1/3/6/9/12 個月、2/3/5/10 年、成立迄今報酬,以及(1/3/5 年可切換)年化報酬、年化標準差、±1σ 區間、β、夏普。
點一列 → 彈窗看淨值走勢、累積報酬(和比較基準疊圖)。
目前 demo() 產生示意資料,只用來看版面;真實資料之後由 update() 抓取。"""
import json
import numpy as np
import pandas as pd

RF = 0.015                                          # 無風險利率(夏普用),約一年期定存
PER = [("今日", None), ("1月", 1), ("3月", 3), ("6月", 6), ("9月", 9), ("1年", 12), ("2年", 24), ("3年", 36), ("5年", 60), ("10年", 120), ("成立", "all")]
WIN = {"1年": 1, "3年": 3, "5年": 5}               # 統計期間(可切換)


def _ret(s, months):
    end = s.index[-1]
    if months is None:
        return float(s.iloc[-1] / s.iloc[-2] - 1) if len(s) > 1 else None
    if months == "all":
        return float(s.iloc[-1] / s.iloc[0] - 1)
    st = end - pd.DateOffset(months=months)
    if s.index[0] > st + pd.Timedelta(days=7):      # 成立不滿這段期間
        return None
    return float(s.iloc[-1] / s.asof(st) - 1)


def _stats(s, b, years, wk=False, lag=0):
    """wk = 比較基準在海外:美股比台股晚一天收盤,同一天的漲跌對不上(β 會接近 0)→ β 改用每週報酬算;lag=1:台灣掛牌 ETF 今天的價格反映的是「前一天」的美股收盤 → 基準往後挪一天"""
    end = s.index[-1]; st = end - pd.DateOffset(years=years)
    if s.index[0] > st + pd.Timedelta(days=7):
        return None
    x = s[s.index >= st]
    r = x.pct_change().dropna()
    n = (x.index[-1] - x.index[0]).days / 365.25
    b0 = s.asof(st)
    ann = float((x.iloc[-1] / b0) ** (1 / years) - 1) if b0 == b0 else float((x.iloc[-1] / x.iloc[0]) ** (1 / n) - 1)
    sd = float(r.std() * np.sqrt(252))
    beta = None
    if b is not None:
        if wk:
            xw = x.resample("W-FRI").last().dropna(); bb = b.copy(); bb.index = bb.index + pd.Timedelta(days=lag); j = pd.concat([xw.pct_change(), bb.resample("W-FRI").last().reindex(xw.index).ffill().pct_change()], axis=1, sort=True).dropna()
        else:
            rb = b.reindex(x.index).ffill().pct_change()
            j = pd.concat([r, rb], axis=1, sort=True).dropna()
        if len(j) > (40 if wk else 60) and j.iloc[:, 1].var() > 0:
            beta = float(j.iloc[:, 0].cov(j.iloc[:, 1]) / j.iloc[:, 1].var())
    dn = float(np.sqrt((np.minimum(r - RF / 252, 0) ** 2).mean()) * np.sqrt(252)) if len(r) else 0           # 下跌波動:只算比無風險利率差的日子
    return dict(ann=ann, sd=sd, lo=ann - sd, hi=ann + sd, beta=beta, sharpe=(ann - RF) / sd if sd else None, sortino=(ann - RF) / dn if dn else None)


def analyse(items, bench):
    """items: [dict(code,name,kind(ETF/基金),act(主動/被動),loc(境內/境外),bm(基準名),nav=Series)]"""
    out = []
    for it in items:
        s = it["nav"].dropna()
        b = bench.get(it["bm"])
        row = dict(code=it["code"], name=it["name"], kind=it["kind"], act=it["act"], loc=it["loc"], bm=it["bm"],
                   typ=it.get("typ", ""), geo=it.get("geo", ""), area=it.get("area", ""),
                   since=f"{s.index[0]:%Y-%m-%d}", nav=float(s.iloc[-1]), d=f"{s.index[-1]:%Y-%m-%d}",
                   d0=f"{s.index[0]:%Y-%m-%d}", r0=float(s.iloc[-1] / s.iloc[0] - 1), r=[_ret(s, m) for _, m in PER], st={k: _stats(s, b, y, it["bm"] != "加權指數", 1 if it["kind"] == "ETF" else 0) for k, y in WIN.items()})
        w = s.resample("W-FRI").last().dropna()       # 走勢圖用週資料(檔案小)
        bw = b.reindex(w.index, method="ffill") if b is not None else None
        row["ch"] = dict(t=[f"{t:%Y-%m-%d}" for t in w.index], v=[round(float(v), 4) for v in w],
                         b=[round(float(v), 2) if v == v else None for v in bw] if bw is not None else None)
        out.append(row)
    return out


# ---------------- 真實資料 ----------------
import os, re, time, ssl, urllib.request
from datetime import datetime, timezone, timedelta

TPE_TZ = timezone(timedelta(hours=8))
CACHE = "data/funds.json"                 # 表格資料(每天更新一次)
CH_FILE = "docs/funds_ch.json"            # 走勢週資料(點開時才下載)
N_TOP = 100
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TECH = re.compile(r"科技|半導體|晶圓|AI|人工智慧|資訊|電子|網路|資安|雲端|機器人|創新|數位|5G|通訊|電動車|智能|晶片|IC設計|科創|元宇宙|太空|衛星|TMT|FANG|NASDAQ|那斯達克|費城|Tech", re.I)
BAL = re.compile(r"平衡|股債|混合|多重資產|組合|配置")
LEV = re.compile(r"正向|反向|槓桿|[2２]倍")
REGION = re.compile(r"亞洲|亞太|歐洲|新興|東協|拉丁|拉美|北美|已開發|大中華|金磚|中東|東歐|非洲|環太平洋|泛歐|歐非")
GLOBAL = re.compile(r"全球|環球|國際|世界|萬國|全世界|Global", re.I)
AREA_KW = [("美國", r"美國|美股|美債|標普|S&P|那斯達克|NASDAQ|費城|道瓊|美元|美"), ("日本", r"日本|日經|東證|日"), ("中國", r"中國|大陸|滬深|A50|上證|恒生|香港|中"),
           ("印度", r"印度"), ("越南", r"越南"), ("韓國", r"韓國|韓"), ("德國", r"德國"), ("英國", r"英國"), ("澳洲", r"澳洲"), ("台灣", r"台灣|臺灣|台股|台")]


def _get(url, tries=3, timeout=25):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 400): return None
        except Exception:
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()) as r:
                    return r.read()
            except Exception:
                pass
        time.sleep(1.5 * (i + 1))
    return None


def _yahoo(sym):
    b = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2={int(time.time()) + 86400}&interval=1d&events=div")
    if not b: return None
    try:
        r = json.loads(b)["chart"]["result"][0]
        ts = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("Asia/Taipei").tz_localize(None).normalize()
        q = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
        x = pd.Series(q, index=ts, dtype=float).dropna()
        x = x[~x.index.duplicated(keep="last")]
        return x[x > 0] if len(x) > 20 else None
    except Exception:
        return None


# 名稱看不出投資海外的 ETF(只看名稱會誤判成台股、比較基準也跟著錯):代號 → (市場, 地區)。2027-01 用「和加權指數同步程度」逐檔檢查過
AREA_FIX = {**{c: ("全球型", "全球") for c in "00875 00895 00897 00898 00893 00899 00902 00903 00908 00909 00910 00911 00917 00737 00941 00965 009821 009822 009831 009836 00411A 00998A".split()},
            **{c: ("國家型", "美國") for c in "00757 00712 00771 009819 009830 009820 00983A".split()}}
CHINA = re.compile(r"上證|上証|中証|中證|深証|深證|深100|A股|寶滬深")


def _etf_class(code, name):
    """→ (主動/被動, 境內/境外, 類型, 市場, 地區)"""
    if code[-1] in "BCD":                                    # 代號尾巴 B、C = 債券,D = 主動式債券:台灣掛牌的全部投資海外
        act = "主動" if code[-1] == "D" or "主動" in name else "被動"
        a = "新興" if re.search(r"新興|EM主權|EM", name) else next((k for k, kw in AREA_KW if k != "台灣" and re.search(kw.replace("|美", "") if k == "美國" else kw.replace("|日", "").replace("|中", ""), name)), None)
        if re.search(r"美債|美國|美公債|US|美A|美投等|零息超長美", name): a = "美國"
        if not a: a = "歐洲" if "歐洲" in name else "全球" if GLOBAL.search(name) else None
        return act, "境外", "債券型", ("全球型" if a == "全球" else "區域型" if a in ("新興", "歐洲") else "國家型" if a else "全球型"), a or "海外"
    act, loc, typ, geo, area = _etf_class0(code, name)
    if code in AREA_FIX: loc, (geo, area) = "境外", AREA_FIX[code]
    elif CHINA.search(name): loc, geo, area = "境外", "國家型", "中國"
    return act, loc, typ, geo, area


def _etf_class0(code, name):
    act = "主動" if code.endswith("A") or "主動" in name else "被動"
    foreign = bool(GLOBAL.search(name) or REGION.search(name) or re.search(r"美|日本|日經|東證|中國|大陸|滬深|A50|恒生|香港|印度|越南|韓|德國|英國|澳洲|歐|標普|S&P|那斯達克|NASDAQ|費城|道瓊|國際|海外|新興", name))
    loc = "境外" if foreign else "境內"
    typ = "科技型" if TECH.search(name) else "非科技型" if BAL.search(name) else "債券型" if "債" in name else "非科技型"
    if not foreign: geo, area = "國家型", "台灣"
    elif GLOBAL.search(name): geo, area = "全球型", "全球"
    elif REGION.search(name): geo, area = "區域型", REGION.search(name).group(0)
    else:
        geo = "國家型"; area = next((a for a, kw in AREA_KW if re.search(kw, name)), "海外")
    return act, loc, typ, geo, area


def _fund_class(it, d):
    name = it.get("displayNameLocal") or ""
    cat = (it.get("categoryAbbr") or "") + " " + (d.get("categoryLocal") or "") + " " + (d.get("globalCategory") or "")
    act = "被動" if "指數" in name else "主動"
    loc = "境內" if d.get("onshore") or str(it.get("cnyesId", "")).startswith("A") else "境外"
    if TECH.search(name) or "科技" in cat: typ = "科技型"
    elif BAL.search(name + cat) or d.get("fundGroup") == "Allocation": typ = "非科技型"          # 平衡 / 股債混合 / 多重資產不算債券型
    elif "債" in cat or "債" in name or d.get("fundGroup") == "Fixed Income": typ = "債券型"
    else: typ = "非科技型"
    ia = it.get("investmentArea") or ""
    if GLOBAL.search(ia) or ia == "全球市場": geo, area = "全球型", "全球"
    elif REGION.search(ia) or re.search(r"&|、|及|和", ia): geo, area = "區域型", ia.replace("地區", "")
    else: geo, area = "國家型", ia.replace("中國大陸", "中國") or "—"
    return act, loc, typ, geo, area


CLS = r"類型|級別|類股|累積|配息|不配息|月配|季配|年配|固定|新台幣|新臺幣|台幣|美元|人民幣|歐元|澳幣|南非幣|日圓|英鎊|紐幣|加幣|新元|港幣|計價|型|數位|一般|後收|前收|TISA|避險|穩定|月月"
def _base(name):
    n = re.sub(r"[\(（][^\)）]*[\)）]", "", name).strip()
    if "基金" in n:
        after = n.split("基金")[-1]
        rest = re.sub(CLS, "", after); rest = re.sub(r"[^\u4e00-\u9fff]", "", rest)
        if len(rest) < 2:                                   # 「…基金」後面只剩級別/幣別 → 取到最後一個「基金」
            return n[:n.rindex("基金") + 2]
    n = re.sub(r"(\s+[A-Za-z0-9]{1,6})+(\s*(" + CLS + r"))*\s*$", "", n)   # 境外:去掉尾巴的 A2 美元 / B 歐元
    n = re.sub(r"\s*[-－–]\s*[A-Za-z0-9]*\s*(" + CLS + r")+.*$", "", n)
    return n.strip()


def _cnyes_list(pages=60):
    out = []
    for p in range(1, pages + 1):
        b = _get("https://fund.api.cnyes.com/fund/api/v2/search/fund?page=%d&order=return1Year&sort=desc"
                 "&fields=cnyesId,displayNameLocal,return1Year,categoryAbbr,investmentArea,inceptionDate,classCurrencyLocal" % p)
        if not b: break
        try:
            d = json.loads(b)["items"]["data"]
        except Exception:
            break
        if not d: break
        out += d
        time.sleep(0.3)
    return out


def _desplit_nav(x, cid=""):
    """基金淨值分割還原(例如元大卓越50 2025/06/11 1 拆 4:188.80 → 47.82)。只認「連續交易日、倍數接近整數」的跳動;
    停止計價很久才恢復的(俄羅斯、東歐基金)不是分割,不動"""
    v = x.to_numpy(float).copy(); t = x.index
    for i in range(1, len(v)):
        a, b = x.iloc[i - 1], x.iloc[i]
        if (t[i] - t[i - 1]).days > 12: continue
        k = a / b if a > b else b / a; n = round(k)
        if n >= 2 and k > 1.8 and abs(k / n - 1) < 0.08:
            f = 1 / n if a > b else n; v[:i] *= f
            print(f"基金卡:{cid} 淨值分割 {t[i]:%Y-%m-%d} {a:g} → {b:g}(×{n}),已還原")
    return pd.Series(v, index=t)


def _cnyes_nav(cid):
    b = _get(f"https://fund.api.cnyes.com/fund/api/v1/funds/{urllib.request.quote(cid, safe=',')}/nav?format=chart")
    if not b: return None, {}
    try:
        it = json.loads(b)["items"]
        x = pd.Series(it["nav"], index=pd.to_datetime(it["tradeDate"], unit="s", utc=True).tz_convert("Asia/Taipei").tz_localize(None).normalize(), dtype=float)
        x = x[~x.index.duplicated()].sort_index().dropna(); x = x[x > 0]
        if len(x) <= 20: return None, it
        x = _desplit_nav(x, cid); g = (x / x.shift(1)).to_numpy(); t = x.index
        # 相鄰兩筆淨值差超過 50%、又不是分割 → 停止計價很久才恢復(東方匯理新興歐非中東 B 歐元 2026/01/29 恢復,20.69 → 49.8)或資料接錯:
        # 好幾年的變化擠在一天,會讓「近 1 年」失真 → 只用恢復之後的資料(不滿一年就不列入排名)
        k = [i for i in range(1, len(x)) if g[i] > 1.5 or g[i] < .5]
        if k: print(f"基金卡:{cid} 淨值 {t[k[-1]]:%Y-%m-%d} 不連續(×{g[k[-1]]:.2f}),之前的不用"); x = x.iloc[k[-1]:]
        return (x if len(x) > 20 else None), it
    except Exception:
        return None, {}


# 比較基準對照:先看產業(金屬、能源、生技…),再看國家/區域;都對不到才用 MSCI 全球
BM_FUT = [("黃金", "GC=F", "黃金期貨"), ("白銀", "SI=F", "白銀期貨"), ("石油|原油", "CL=F", "西德州原油期貨"), ("黃豆", "ZS=F", "黃豆期貨"), ("銅", "HG=F", "銅期貨"), ("美元指", "DX-Y.NYB", "美元指數"), ("日圓", "FXY", "日圓(FXY)")]
BM_SEC = [("潔淨|綠能|太陽能|替代能源|新能源", "ICLN", "全球潔淨能源(ICLN)"), ("(?<!科技)能源|油氣", "IXC", "全球能源(IXC)"), ("黃金|貴金屬|金礦", "GDX", "全球金礦股(GDX)"),
          ("礦業|金屬|資源|原物料|天然", "GNR", "全球天然資源(GNR)"), ("生技|生化|生物|基因免疫", "IBB", "那斯達克生技(IBB)"), ("醫療|健康|製藥", "IXJ", "全球醫療(IXJ)"), ("航運", "BOAT", "全球航運(BOAT)"),
          ("基建|基礎建設|公用事業", "IGF", "全球基礎建設(IGF)"), ("REIT|不動產|房地產", "REET", "全球不動產(REET)"), ("費城|費半", "SOXX", "美國半導體(SOXX)"), ("NASDAQ|那斯達克|納斯達克", "QQQ", "那斯達克 100(QQQ)")]
BM_AREA = [("臺韓|台韓|亞洲|亞太|環太平洋|東協|東南亞", "AAXJ", "MSCI 亞洲(日本除外)(AAXJ)"), ("韓國|南韓", "EWY", "MSCI 南韓(EWY)"), ("日本|日經|東證", "EWJ", "MSCI 日本(EWJ)"), ("中國|中華|滬深|A50|恒生", "MCHI", "MSCI 中國(MCHI)"),
           ("香港", "EWH", "MSCI 香港(EWH)"), ("印度", "INDA", "MSCI 印度(INDA)"), ("越南", "VNM", "越南(VNM)"), ("新興|金磚|拉丁|東歐", "EEM", "MSCI 新興市場(EEM)"), ("德國", "EWG", "MSCI 德國(EWG)"), ("歐洲|歐元區|北歐", "IEUR", "MSCI 歐洲(IEUR)")]
BM_TECH = ("科技|AI|5G|通訊|機器人|網路|物聯網|元宇宙|雲端|資安|半導體|ARK", "IXN", "全球科技(IXN)")


def bm_pick(name, area, typ="", code=""):
    """→ (Yahoo 代號, 顯示名稱);台股回傳 None(用加權指數)"""
    n = re.sub(r"[\(（][^\)）]*[\)）]", "", name or "")
    hit = lambda L, t: next(((s, w) for k, s, w in L if re.search(k, t)), None)
    if re.search(r"U$", code) or re.search(r"期貨|^期", n) or re.search(r"原油", n):
        if (h := hit(BM_FUT, n)): return h
    if "ARK" in n: return BM_TECH[1:]
    if area == "台灣": return None
    if (h := hit(BM_AREA[1:2], n)): return h                  # 名稱寫明南韓的,投資區域常只標「亞洲」
    if typ == "債券型": return None
    return hit(BM_SEC, n) or hit(BM_AREA, n + "|" + (area or "")) or ((BM_TECH[1:]) if re.search(BM_TECH[0], n) or typ == "科技型" else None) or (("SPY", "標普 500(SPY)") if area == "美國" else ("ACWI", "MSCI 全球(ACWI)"))


def _bench():
    out = {}
    try:
        t = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).set_index("Date")["Close"].astype(float)
        out["加權指數"] = t
    except Exception as e:
        print("基金卡:加權指數讀取失敗", e)
    for nm, sym in (("MSCI 全球(ACWI)", "ACWI"), ("美國綜合債券(AGG)", "AGG")):
        x = _yahoo(sym)
        if x is not None: out[nm] = x
    return out


def _tw_days(n=5):
    """最近 n 個台股交易日(data/taiex.csv,build.py 一開始就更新)"""
    try: return list(pd.to_datetime(pd.read_csv("data/taiex.csv")["Date"]).sort_values().iloc[-n:])
    except Exception: return []


def _official(d):
    """某一天全部上市、上櫃 ETF 的官方收盤 {代號: 收盤};抓不到就空的"""
    import stk
    out = {}
    def rd(tables):
        for t in tables:
            f, data = (t.get("fields"), t.get("data")) if isinstance(t, dict) else t
            if not f or not data or len(data) < 100: continue
            ic, il = stk._col(f, "代號"), stk._col(f, "收盤")
            if ic is None or il is None: continue
            for r in data:
                c = str(r[ic]).strip(); v = stk._num(r[il])
                if c.startswith("00") and v and v > 0: out[c] = v
    try:
        j = stk._get(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json")
        if j.get("stat") in (None, "OK"): rd(j.get("tables", []))
    except Exception as e: print("基金卡:證交所官方收盤失敗", f"{d:%m/%d}", e)
    try:
        j = stk._get(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d:%Y/%m/%d}&type=EW&response=json", timeout=20, tries=2); jd = re.sub(r"\D", "", str(j.get("date") or ""))
        if not jd or jd in (f"{d:%Y%m%d}", f"{d.year - 1911}{d:%m%d}"): rd(j.get("tables", []))
    except Exception as e: print("基金卡:櫃買官方收盤失敗", f"{d:%m/%d}", e)
    return out


def _fill(code, s, cl, dv, days, off):
    """Yahoo 日線常晚 1~2 天才補齊 → 最近幾個交易日缺的,用官方收盤補(除息日把股息加回,含息價才不會假跌)。off = 當天官方收盤的快取"""
    for d in days:
        if d in cl.index or not (cl.index < d).any(): continue
        if d not in off: off[d] = _official(d)
        v = off[d].get(code)
        if v is None: continue
        p = float(cl[cl.index < d].iloc[-1]); r = (v + (float(dv.get(d, 0)) if dv is not None and len(dv) else 0)) / p
        if not .65 < r < 1.35 or not (s.index < d).any(): continue               # 差太多 = 分割或對錯,等 Yahoo
        s = s.copy(); cl = cl.copy(); s[d] = float(s[s.index < d].iloc[-1]) * r; cl[d] = v; s = s.sort_index(); cl = cl.sort_index()
        off["n"] = off.get("n", 0) + 1
    return s, cl


def _slot(now=None):
    """快取分早、晚兩段:下午 2 點以後 = 當天收盤後,要重抓"""
    now = now or datetime.now(TPE_TZ)
    return now.strftime("%Y-%m-%d") + ("p" if now.hour >= 14 else "a")


def stale():
    """ETF 價格是不是比大盤舊(build.py:就算大盤沒有新資料,ETF 舊了也要重建網頁)"""
    try:
        c = json.load(open(CACHE, encoding="utf-8")); D = _tw_days(1)
        ds = sorted(r["d"] for r in c["rows"] if r["kind"] == "ETF")
        return bool(D) and bool(ds) and ds[len(ds) // 2] < f"{D[-1]:%Y-%m-%d}"
    except Exception: return False


def update(force=False):
    """早、晚各抓一次(ETF 價格比大盤舊時再抓):ETF(證交所清單 + Yahoo 含息價格)、基金(鉅亨網);ETF 全部列入,基金取近 1 年報酬前 100 名。回傳 analyse() 結果"""
    today = datetime.now(TPE_TZ).strftime("%Y-%m-%d")
    if not force and os.path.exists(CACHE):
        try:
            c = json.load(open(CACHE, encoding="utf-8"))
            if c.get("slot") == _slot() and c.get("ver") == CACHE_VER and c.get("rows") and not stale():
                return c["rows"]
        except Exception:
            pass
    t0 = time.time()
    bench = _bench()
    def bm_of(typ, area, name="", code=""):                 # 比較基準:先對產業,再對國家;指數抓不到就退回 MSCI 全球
        p = bm_pick(name, area, typ, code)
        if p and p[1] not in bench and p[1] not in miss:
            x = _yahoo(p[0]); time.sleep(0.15)
            if x is not None: bench[p[1]] = x
            else: miss.add(p[1]); print("基金卡:比較基準抓不到", p)
        if p and p[1] in bench and not (typ == "債券型" and p[1].startswith("MSCI")): return p[1]
        return "美國綜合債券(AGG)" if typ == "債券型" else "加權指數" if p is None else "MSCI 全球(ACWI)"
    miss = set()
    items = []; prem = {}; units = {}; scan = []; SDV = {}
    # ---- ETF ----
    try:
        b = _get("https://mis.twse.com.tw/stock/data/all_etf.txt")
        lst = {}; prem = {}; units = {}
        for blk in json.loads(b)["a1"]:
            for m in blk.get("msgArray", []):
                lst[m["a"]] = m["b"]
                try:                                            # e 成交價、f 預估淨值、g 預估折溢價(%)、c 已發行受益權單位數
                    g = str(m.get("g", "")).replace("%", "").strip()
                    if g not in ("", "-", "--"): prem[m["a"]] = float(g)
                    elif float(m.get("e") or 0) > 0 and float(m.get("f") or 0) > 0: prem[m["a"]] = (float(m["e"]) / float(m["f"]) - 1) * 100
                    if float(m.get("c") or 0) > 0: units[m["a"]] = float(m["c"])
                except Exception:
                    pass
        meta = {}
        b2 = _get("https://www.twse.com.tw/rwd/zh/ETFortune/ajaxProductsResult?response=json")
        if b2:
            for d in json.loads(b2).get("data", []):
                meta[d["stockNo"]] = d
        cand = []; _dd, _off = _tw_days(), {}
        for code, name in lst.items():
            name = re.sub(r"\s*[\(（][^\)）]*(配息|收益平準金|保證|原名稱|原[:：])[^\)）]*[\)）]?\s*$", "", name).strip(); name = re.sub(r"ETF證券投資信託基金$", "", name)
            if code[-1] == "K" and code[:-1] in lst: continue    # 同一檔的外幣交易單位(例如 00657K)
            s, cl, dv = _yahoo_full(code + ".TW")
            if s is None: s, cl, dv = _yahoo_full(code + ".TWO")
            if s is None or (pd.Timestamp(today) - s.index[-1]).days > 20: continue      # 抓不到或已下市
            s, cl = _fill(code, s, cl, dv, _dd, _off)
            r1 = _ret(s, 12)
            cand.append((r1 if r1 is not None else -9, code, name, s, "槓桿" if code[-1] == "L" else "反向" if code[-1] == "R" else "", cl, dv))
            time.sleep(0.15)
        print(f"基金卡:官方收盤補了 {_off.pop('n', 0)} 筆:" + "、".join(f"{d:%m/%d} {len(v)} 檔" for d, v in _off.items()))
        cand.sort(key=lambda x: -x[0]); SDV.update({c[1]: c[6] for c in cand})
        norm = [c for c in cand if not c[4]]; levs = [c for c in cand if c[4]]
        top = norm[:N_TOP]; have = {c[1] for c in top}
        extra = [c for c in norm[N_TOP:] if c[1] not in have]   # 2027-01 起:全部掛牌 ETF 都列入(以前只補三類,上市未滿一年、名稱對不到的會漏,例如 009816)
        for r1, code, name, s, lev, cl, dv in top + extra + levs:   # 一般 ETF 全部;槓桿/反向另外附上(預設不顯示,按鈕切換)
            act, loc, typ, geo, area = _etf_class(code, name)
            md = meta.get(code, {})
            lst_d = md.get("listingDate", "").replace(".", "-")
            items.append(dict(code=code, name=name, kind="ETF", act=act, loc=loc, typ=typ, geo=geo, area=area, bm=bm_of(typ, area, name, code), nav=s,
                              listed=lst_d, lev=lev, close=cl, divs=dv))
        scan += [(c[1], c[2], "ETF", c[3], bm_of(*(lambda z: (z[2], z[4]))(_etf_class(c[1], c[2])), c[2], c[1])) for c in norm]             # 打底起漲燈:掃描全部 ETF(不只前 100 名)
        print(f"基金卡:ETF 清單 {len(lst)} 檔,有價格 {len(cand)} 檔,一般 {len(norm)} 檔全部列入 + 槓桿/反向 {len(levs)} 檔;抓不到價格:" + ("、".join(f"{k}{v}" for k, v in lst.items() if k not in {c[1] for c in cand} and k[-1] != "K")[:400] or "無"))
    except Exception as e:
        print("基金卡:ETF 失敗", e)
    # ---- 基金 ----
    try:
        lst = _cnyes_list()
        groups, order = {}, []                                  # 同一檔基金的各級別放一組;名次用該組最好的級別
        for it in lst:
            name = it.get("displayNameLocal") or ""
            if not it.get("cnyesId") or it.get("return1Year") is None: continue
            if re.search(r"ETF|指數股票型|期貨信託|貨幣市場|貨幣型", name) or LEV.search(name): continue   # ETF 連結、貨幣型、槓桿/反向不列入
            bn = _base(name)
            if bn not in groups: groups[bn] = []; order.append(bn)
            groups[bn].append(it)
        n = 0
        for bn in order:
            # 同組優先用成立最早的級別(歷史最長,3/5 年統計才算得出來)
            for it in sorted(groups[bn], key=lambda x: x.get("inceptionDate") or 9e9):
                s, d = _cnyes_nav(it["cnyesId"])
                time.sleep(0.25)
                if s is None or d.get("institutional") == 1 or d.get("isInvalid"): continue
                if (pd.Timestamp(today) - s.index[-1]).days > 20 or (s.index[-1] - s.index[0]).days < 330: continue
                r1 = _ret(s, 12)
                if r1 is None or abs(r1 * 100 - float(it["return1Year"])) > 25: continue     # 和鉅亨網公布的近 1 年差太多 → 淨值資料有問題(分割/換算)
                act, loc, typ, geo, area = _fund_class(it, d)
                inc = pd.to_datetime(it.get("inceptionDate"), unit="s") if it.get("inceptionDate") else None
                items.append(dict(code=it["cnyesId"], name=it.get("displayNameLocal"), kind="基金", act=act, loc=loc, typ=typ, geo=geo, area=area,
                                  bm=bm_of(typ, area, it.get("displayNameLocal") or ""), nav=s, cur=it.get("classCurrencyLocal") or "", cat=it.get("categoryAbbr") or "",
                                  listed=f"{inc:%Y-%m-%d}" if inc is not None else "", ncls=len(groups[bn])))
                n += 1
                break
            if n >= N_TOP: break
        print(f"基金卡:鉅亨網清單 {len(lst)} 筆({len(order)} 檔基金),取 {n} 檔")
    except Exception as e:
        print("基金卡:基金失敗", e)
    rows = analyse(items, bench)
    for r, it in zip(rows, items):
        if it.get("listed"):                                     # ETF:用上市日當成立日;資料起點晚於上市日 → 成立迄今不算
            r["since"] = it["listed"]
            if pd.Timestamp(r["ch"]["t"][0]) - pd.Timestamp(it["listed"]) > pd.Timedelta(days=40):
                r["r"][-1] = None; r["since_note"] = "走勢資料自 " + r["ch"]["t"][0] + " 起,成立迄今從這天算"
        if it.get("cur"): r["cur"] = it["cur"]
        if it.get("ncls", 1) > 1: r["ncls"] = it["ncls"]
        if it.get("lev"): r["lev"] = it["lev"]
    try:                                                         # 估值・股息・風險(💰 分頁用)
        flow = _units_flow(units, pd.Timestamp(today))
        nf = 0
        for r, it in zip(rows, items):
            try:
                r["fv"] = _extras(it, r, prem, flow, pd.Timestamp(today)); nf += 1
            except Exception as e:
                print("基金卡:估值失敗", it.get("code"), e)
        print(f"基金卡:估值 {nf} 檔,折溢價 {len(prem)} 檔,資金流入 {len(flow)} 檔")
        dvh = {}                                                 # 股息 + 原始週收盤存進 repo,之後可以直接回測殖利率法
        for it in items:
            if it.get("kind") == "ETF" and _cat(it["code"], it["name"]) in ("市值型", "高股息型", "主動型") and it.get("close") is not None:
                wc = it["close"].resample("W-FRI").last().dropna()
                dvh[it["code"]] = dict(n=it["name"], d=[[f"{k:%Y-%m-%d}", round(float(v), 4)] for k, v in (it.get("divs") if it.get("divs") is not None else pd.Series(dtype=float)).items()],
                                       w0=f"{wc.index[0]:%Y-%m-%d}", w=[round(float(v), 3) for v in wc])
        json.dump(dvh, open("data/etf_divs.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"基金卡:股息紀錄 {len(dvh)} 檔 → data/etf_divs.json")
    except Exception as e:
        print("基金卡:估值整體失敗", e)
    os.makedirs("data", exist_ok=True); os.makedirs("docs", exist_ok=True)
    try:
        scan += [(i["code"], i["name"], "基金", i["nav"], i["bm"]) for i in items if i["kind"] == "基金"]
        bs = base_scan([(c, n, k, s.resample("W-FRI").last(), b) for c, n, k, s, b in scan], bench["加權指數"].resample("W-FRI").last(), datetime.now(TPE_TZ), bench={k: v.resample("W-FRI").last() for k, v in bench.items()})
        _in = {z[0] for z in bs["lit"] + bs["trk"] + bs["bas"]}         # 今日漲跌幅(名單裡很多檔不在績效排名大表)
        bs["dy"] = {c: round(float(s.iloc[-1] / s.iloc[-2] - 1) * 100, 2) for c, n, k, s, b in scan if c in _in and len(s) > 1}
        bs["dd"] = {c: f"{s.index[-1]:%Y-%m-%d}" for c, n, k, s, b in scan if c in _in}
        try:                                                     # 近 2 年沒配過息的 ETF(上市、上櫃都有),除權息日欄顯示「不配息」用
            l2 = pd.Timestamp(datetime.now(TPE_TZ).strftime("%Y-%m-%d")) - pd.DateOffset(years=2); inl = {z[0] for k in ("lit", "trk", "bas") for z in bs[k]}
            bs["nd"] = [c for c, v in SDV.items() if c in inl and (v is None or not len(v) or pd.Timestamp(v.index[-1]) < l2)]
        except Exception as e:
            print("基金卡:不配息名單失敗", e)
        json.dump(bs, open(BASE_FILE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"基金卡:打底起漲 掃描 {bs['n']} 檔,亮燈 {len(bs['lit'])},追蹤 {len(bs['trk'])},打底中 {len(bs['bas'])}")
    except Exception as e:
        print("基金卡:打底起漲失敗", e)
    json.dump(dict(day=today, slot=_slot(), ver=CACHE_VER, at=datetime.now(TPE_TZ).strftime("%Y-%m-%d %H:%M"), rows=[{k: v for k, v in r.items() if k != "ch"} for r in rows]),
              open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(compact_ch(rows, bench, {it["code"]: it["nav"] for it in items}, closes={it["code"]: it["close"] for it in items if it.get("close") is not None}), open(CH_FILE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"基金卡:完成 {len(rows)} 檔,{time.time() - t0:.0f} 秒")
    return rows


def compact_ch(rows, bench, navs=None, days=760, closes=None):
    """走勢週資料壓縮:共用一條週日期軸,每檔只存「起點位置 + 數值」,比較基準只存一份(檔案約小 3 倍)"""
    T = sorted({t for r in rows for t in r["ch"]["t"]})
    pos = {t: i for i, t in enumerate(T)}
    sig = lambda v: float(f"{v:.5g}")
    out = dict(t=T, s={}, b={})
    for r in rows:
        ch = r["ch"]
        i0, i1 = pos[ch["t"][0]], pos[ch["t"][-1]]
        w = pd.Series(ch["v"], index=ch["t"]).reindex(T[i0:i1 + 1]).ffill()     # 有些週沒交易(春節)→ 補上前一週,對齊共用日期軸
        out["s"][r["code"]] = [i0, [sig(v) for v in w]]
    out["p"] = {}                                # 原始收盤(沒把股息加回去),和含息價不同的才存 → 明細「淨值」用
    for code, c in (closes or {}).items():
        try:
            k0, v = out["s"][code]; w = c.resample("W-FRI").last().reindex(pd.to_datetime(T[k0:k0 + len(v)])).ffill().bfill()
            if w.notna().all() and max(abs(a / b - 1) for a, b in zip(w, v)) > .002: out["p"][code] = [sig(x) for x in w]
        except Exception as e: print("基金卡:原始價失敗", code, e)
    for nm, b in bench.items():
        w = b.resample("W-FRI").last().reindex(pd.to_datetime(T)).ffill()
        k0 = int(w.notna().to_numpy().argmax()) if w.notna().any() else len(T)
        out["b"][nm] = [k0, [sig(v) for v in w.iloc[k0:]]]
    if navs:                                     # 近 2 年另存每日資料:自選區間可以精確到某一天
        cut = max(s.index[-1] for s in navs.values()) - pd.Timedelta(days=days)
        DA = sorted({t for s in navs.values() for t in s.index if t >= cut})
        DI = pd.DatetimeIndex(DA)
        out["dt"] = [f"{t:%Y-%m-%d}" for t in DA]; out["ds"] = {}; out["db"] = {}
        for code, s in navs.items():
            x = s.reindex(DI).ffill()
            if x.notna().any():
                k0 = int(x.notna().to_numpy().argmax()); out["ds"][code] = [k0, [sig(v) for v in x.iloc[k0:]]]
        for nm, b in bench.items():
            x = b.reindex(b.index.union(DI)).ffill().reindex(DI)
            if x.notna().any():
                k0 = int(x.notna().to_numpy().argmax()); out["db"][nm] = [k0, [sig(v) for v in x.iloc[k0:]]]
    return out


def page_html():
    """build.py 用:回傳 (標頭按鈕, 大表彈窗 HTML)。資料抓不到時回傳 ('', '')"""
    try:
        rows = update(force=os.environ.get("FUND_FORCE") == "1")
    except Exception as e:
        print("基金卡失敗", e); rows = None
    if not rows:
        return "", ""
    src = "資料:ETF 為證交所清單 + Yahoo 還原權值收盤價(含息);基金為鉅亨網淨值(配息型級別未含配息,報酬可能低估;境外基金為原幣計價)。"
    return chip(rows), html(rows, False, "funds_ch.json", src)



# ================= 估值・股息・存股(ETF 分市值型 / 高股息型 / 主動型)=================
CACHE_VER = 16                                # 改了計算方式就 +1,當天快取會重抓(例如分割還原)
MKR = re.compile(r"台灣50|臺灣50|台50|領袖50|TOP ?50|MSCI台灣|旗艦50|精彩50|優選50|ESG永續|公司治理|摩台|加權|中型100|智慧50|低碳50|Smart|市值")
HDR = re.compile(r"高股息|高息|優息|股利|填息|息收")
CAT_ORDER = {"市值型": 0, "高股息型": 1, "主動型": 2, "其他ETF": 3, "基金": 4}
UNITS_FILE = "data/etf_units.json"          # 每天記一次受益權單位數(算資金流入)


def _cat(code, name, kind="ETF"):
    """ETF 三類 + 其他;00927 這類「收益」主題型不算高股息"""
    if kind != "ETF": return "基金"
    if code.endswith("A") or "主動" in name: return "主動型"
    if code == "00927" or re.search(r"正2|反1|債|中國|亞太|美國|全球|日本|日經|越南|印度|US|美|特別股|NASDAQ|標普|S&P|歐洲|新興", name): return "其他ETF"
    if MKR.search(name): return "市值型"
    if HDR.search(name): return "高股息型"
    return "其他ETF"


def _ratio(d, k, sp):
    """分割倍數要用「公告的整數」(0053 是 8),不能直接用前後價格相除(8.6):停牌幾天的真實漲跌會被抹掉,報酬就算錯。
    先找 Yahoo 分割紀錄(前後 12 天、倍數相近),沒有就取最接近的整數(差 8% 以內),都不像才用原值"""
    for t, q in sp or []:
        if abs((t - d).days) <= 12 and abs(k / q - 1) < .25: return q
    n = max(1, round(k)) if k > 1 else 1 / max(1, round(1 / k))
    return float(n) if n != 1 and abs(k / n - 1) <= .08 else k


def _desplit(x, lo=0.55, hi=1.8, sp=None):
    """Yahoo 有時沒有還原分割(例如 0053 分割後價格從 214 變 25):單日漲跌超過 ×1.8 / ×0.55 視為分割,把之前的價格除以倍數。回傳 (還原後序列, [(日期, 倍數)])"""
    if x is None or len(x) < 3: return x, []
    r = (x.shift(1) / x).dropna(); ev = [(d, _ratio(d, float(v), sp)) for d, v in r.items() if v >= hi or v <= lo]
    if not ev: return x, []
    y = x.copy()
    for d, k in ev:
        y[y.index < d] = y[y.index < d] / k
    return y, ev


def _yahoo_full(sym):
    """含息價格(報酬用)+ 原始收盤(殖利率/填息用)+ 股息紀錄"""
    b = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2={int(time.time()) + 86400}&interval=1d&events=div%2Csplit")
    if not b: return None, None, None
    try:
        r = json.loads(b)["chart"]["result"][0]
        ts = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("Asia/Taipei").tz_localize(None).normalize()
        adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
        x = pd.Series(adj, index=ts, dtype=float).dropna(); x = x[~x.index.duplicated(keep="last")]; x = x[x > 0]
        cl = pd.Series(r["indicators"]["quote"][0]["close"], index=ts, dtype=float).dropna(); cl = cl[~cl.index.duplicated(keep="last")]; cl = cl[cl > 0]
        dv = {}
        for v in ((r.get("events") or {}).get("dividends") or {}).values():
            d = pd.Timestamp(int(v["date"]), unit="s", tz="UTC").tz_convert("Asia/Taipei").tz_localize(None).normalize()
            if v.get("amount"): dv[d] = dv.get(d, 0) + float(v["amount"])
        dvs = pd.Series(dv, dtype=float).sort_index()
        if sym == "0050.TW" and abs(dvs.get(pd.Timestamp("2014-10-24"), 0) - 1.55) < .01:      # Yahoo 這一筆沒換算 1 拆 4(前後年度都有):1.55 → 0.3875
            dvs[pd.Timestamp("2014-10-24")] = .3875; p_ = cl[cl.index < "2014-10-24"]
            if len(p_): x[x.index < "2014-10-24"] *= (1 - .3875 / float(p_.iloc[-1])) / (1 - 1.55 / float(p_.iloc[-1]))
        if re.match(r"0063[12][LR]\.", sym):                     # Yahoo 把 00631L、00632R 在 2015/10 以前的價格放反了(反1 跟著大盤漲 2 倍),那段不用
            x = x[x.index >= "2015-10-26"]; cl = cl[cl.index >= "2015-10-26"]
        if not sym.startswith("00887."):                         # 00887 2024/10/7 單日真的漲 116%、10/14 跌 51%(陸股 ETF 沒有漲跌幅限制、溢價炒作),不是分割
            # 槓桿/反向也要還原(00632R 2024/12 反分割 7 併 1:3.38 → 22.96);單日 ×1.8 / ×0.55 不可能是正常漲跌
            sp = []
            for v in ((r.get("events") or {}).get("splits") or {}).values():
                if v.get("numerator") and v.get("denominator"):
                    sp.append((pd.Timestamp(int(v["date"]), unit="s", tz="UTC").tz_convert("Asia/Taipei").tz_localize(None).normalize(), float(v["numerator"]) / float(v["denominator"])))
            cl, ev = _desplit(cl, sp=sp)
            if ev:
                for d, k in ev:                                   # Yahoo 有分割紀錄時,之前的股息它已經換算過(0053:3 元 → 0.375),不能再除一次
                    if len(dvs) and not any(abs((t - d).days) <= 12 and abs(k / q - 1) < .01 for t, q in sp): dvs[dvs.index < d] = dvs[dvs.index < d] / k
                x = cl.copy()                                     # Yahoo 的還原價是用沒分割的價格算的,股息影響會少算 → 用還原後的收盤 + 股息自己重算
                for d, v in dvs.items():
                    p = cl[cl.index < d]
                    if len(p) and 0 < v < float(p.iloc[-1]) * .5: x[x.index < d] = x[x.index < d] * (1 - v / float(p.iloc[-1]))
            if ev: print(f"基金卡:{sym} 偵測到分割 " + "、".join(f"{d:%Y-%m-%d} ×{k:.2f}" for d, k in ev) + ",已還原")
        return (x if len(x) >= 5 else None), cl, dvs              # 剛上市的也列入(滿 5 天)
    except Exception:
        return None, None, None


def _band(adj, px):
    """年線乖離法:週收盤距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ 換算價格(資料至少 100 週)"""
    w = adj.resample("W-FRI").last().dropna()
    if len(w) < 152: return None, f"上市 {len(w)} 週,資料不足 2 年"
    ma = w.rolling(48).mean(); dev = (w / ma - 1).dropna().iloc[-260:]
    mu, sd = float(dev.mean()), float(dev.std())
    m48 = float(ma.iloc[-1]) * px / float(w.iloc[-1])
    return [m48 * (1 + mu + k * sd) for k in (-2, -1, 0, 1, 2)], f"年線乖離({min(5, round(len(dev) / 52, 1))} 年)"


def _div_stats(cl, dvs, today):
    """股息統計:近 5 年(每年 = 往前 12 個月合計)、目前殖利率、殖利率 μ±σ、配息頻率、填息、下次除息月"""
    o = {}
    if cl is None or not len(cl): return o
    px = float(cl.iloc[-1]); t0 = cl.index[0]
    n12 = int(((dvs.index > today - pd.Timedelta(days=365)) & (dvs.index <= today)).sum()) if dvs is not None and len(dvs) else 0
    o["fq"] = "不配息" if n12 == 0 else "月" if n12 >= 10 else "雙月" if n12 >= 5 else "季" if n12 >= 3 else "半年" if n12 == 2 else "年"
    if dvs is None or not len(dvs): return o
    ttm = lambda t: float(dvs[(dvs.index > t - pd.Timedelta(days=365)) & (dvs.index <= t)].sum())
    yrs = []
    for k in range(4, -1, -1):
        t = today - pd.DateOffset(years=k)
        if t - pd.Timedelta(days=365) >= t0 - pd.Timedelta(days=7): yrs.append((t.year, round(ttm(t), 3)))
    o["yrs"] = yrs
    o["ycal"] = [(y, round(float(dvs[dvs.index.year == y].sum()), 3)) for y in range(today.year - 5, today.year + 1) if y >= t0.year and (y < today.year or (dvs.index.year == y).any())]
    if yrs: o["avg"] = float(np.mean([v for _, v in yrs]))
    o["yl"] = ttm(today) / px * 100
    w = cl.resample("W-FRI").last().dropna()
    first = dvs.index[0]
    ys = [ttm(t) / float(p) for t, p in w.items() if t >= first + pd.Timedelta(days=365) and t >= today - pd.DateOffset(years=5)]
    ys = [y for y in ys if y > 0]
    if len(ys) >= 104:
        o["mu"], o["sd"] = float(np.mean(ys)), float(np.std(ys))
    x = dvs.index[-1]; pre = cl[cl.index < x]
    if len(pre):
        p0 = float(pre.iloc[-1]); aft = cl[cl.index >= x]
        hit = aft[aft >= p0]
        o["exd"] = f"{x:%Y-%m-%d}"
        o["fill"] = int((aft.index < hit.index[0]).sum()) if len(hit) else None
        o["fill_wait"] = int(len(aft))
    if n12:
        nxt = x + pd.Timedelta(days=365 / n12)
        o["nxm"] = int(nxt.month)
    return o


def _extras(it, r, prem, flow, today):
    """每檔加上:分類、估值燈、股息、風險"""
    x = {"cat": _cat(it["code"], it["name"], it["kind"])}
    adj = it["nav"]; px = float(adj.iloc[-1])
    w5 = adj[adj.index >= adj.index[-1] - pd.DateOffset(years=5)]
    x["mdd"] = float((w5 / w5.cummax() - 1).min() * 100)
    w = adj.resample("W-FRI").last().dropna()
    x["dh"] = float((w.iloc[-1] / w.iloc[-52:].max() - 1) * 100)
    P, meth = None, ""
    if it["kind"] == "ETF":
        cl = it.get("close"); px = float(cl.iloc[-1]) if cl is not None and len(cl) else px
        ds = _div_stats(cl, it.get("divs"), today); x.update({k: v for k, v in ds.items() if k not in ("mu", "sd")})
        if x["cat"] == "高股息型" and ds.get("mu") and ds.get("yl"):
            # 殖利率法只當第二意見:回測(11 檔高股息、真實股息)單用殖利率法沒有優勢,和年線乖離一起「都便宜」才明顯較好
            mu, sd = ds["mu"], ds["sd"]; y = ds["yl"] / 100
            zy = (y - mu) / sd if sd > 0 else 0
            x["lv2"] = 0 if zy >= 2 else 1 if zy >= 1 else 2 if zy > -1 else 3 if zy > -2 else 4
            x["yfair"] = y * px / mu
            x["ylo"], x["yhi"] = (mu - sd) * 100, (mu + sd) * 100
        elif ds.get("yrs") and len(ds["yrs"]) >= 2:
            v = np.array([b for _, b in ds["yrs"]]) / px * 100; x["ylo"], x["yhi"] = float(v.mean() - v.std()), float(v.mean() + v.std())
        if it["code"] in prem: x["prem"] = prem[it["code"]]
        if it["code"] in flow: x["flow"] = flow[it["code"]]
    if P is None:
        P, meth = _band(adj, px)
    x["px"] = px; x["P"] = None if P is None else [None if p is None else round(p, 3) for p in P]; x["meth"] = meth
    if P is not None:
        hi1 = P[3] if P[3] is not None else 9e9; hi2 = P[4] if P[4] is not None else 9e9
        x["lv"] = 0 if px <= P[0] else 1 if px <= P[1] else 2 if px <= hi1 else 3 if px <= hi2 else 4
    return x


def _units_flow(lst_units, today):
    """受益權單位數:每天存一次,算近 1 個月變化(照日期往前推一個月;週末也有紀錄,不能用筆數算)"""
    try:
        h = json.load(open(UNITS_FILE, encoding="utf-8")) if os.path.exists(UNITS_FILE) else {}
    except Exception:
        h = {}
    d = f"{today:%Y-%m-%d}"
    for c, u in lst_units.items():
        a = h.setdefault(c, [])
        if not a or a[-1][0] != d: a.append([d, u])
        h[c] = a[-60:]
    try:
        json.dump(h, open(UNITS_FILE, "w", encoding="utf-8"), separators=(",", ":"))
    except Exception:
        pass
    out = {}
    for c, a in h.items():
        t0 = f"{pd.Timestamp(a[-1][0]) - pd.DateOffset(months=1):%Y-%m-%d}"; old = [z for z in a if z[0] <= t0]
        if not old or not old[-1][1] or (pd.Timestamp(t0) - pd.Timestamp(old[-1][0])).days > 10: continue      # 還沒滿一個月,或中間斷太久
        k = a[-1][1] / old[-1][1]
        if .55 < k < 1.8: out[c] = (k - 1) * 100                  # 差太多 = 分割讓張數變多,不是資金流入
    return out


FV_LV = [("很便宜", "#0a7d32", "#fff", "適合分批加碼"), ("便宜", "#d9f2df", "#0a6b2c", "適合分批加碼"), ("合理", "#eef0f3", "#555", "照常持有"),
         ("偏高", "#fff0dd", "#b35300", "不追、不加碼"), ("非常高", "#ffd9b3", "#a04500", "不追、不加碼")]


def value_html(rows, dvm=None):
    """「💰 估值・股息・存股」分頁(伺服器端產生,不動原本的績效排名表)"""
    import html as _h
    try:
        hold = json.load(open("data/etf_hold.json", encoding="utf-8")).get("etf", {})
    except Exception:
        hold = {}
    try:
        nm = json.load(open("data/stk/names.json", encoding="utf-8"))
    except Exception:
        nm = {}
    name = lambda c: next((nm[k] for k in (c, "T" + c, "O" + c) if k in nm), c)
    rs = [r for r in rows if r.get("fv") and not r.get("lev")]; rl = [r for r in rows if r.get("fv") and r.get("lev")]; xd = ""
    b50 = next((r["r"] for r in rows if r["code"] == "0050"), None)
    num = lambda v, f, col=None: "<td data-v='-9999'>—</td>" if v is None or v != v else f"<td data-v='{v:.4f}'" + (f" style='color:{col}'" if col else "") + f">{f.format(v)}</td>"
    pc = lambda v: "<td data-v='-9999'>—</td>" if v is None or v != v else f"<td data-v='{v:.4f}' style='color:{'#c0392b' if v > 0 else '#2e7d32'}'>{v * 100:+.1f}%</td>"
    def vs(v):
        if v is None or v != v: return "<td data-v='-9999'>—</td>"
        return f"<td data-v='{v:.3f}' style='color:{'#c0392b' if v > 0 else '#2e7d32'};font-weight:700'>{'贏 ' if v > 0 else '輸 '}{abs(v):.1f}%</td>"
    def hcell(code):
        h = (hold.get(code) or {}).get("h") or []
        if not h: return "<td class=l data-v='0'><small class=fvmut>—</small></td>"
        top5 = sum(w for _, w in h[:5])
        chips = "".join(f"<span class=fvhc>{_h.escape(name(c))} <b>{w:.1f}%</b></span>" for c, w in h[:5])
        allh = "".join(f"<li><a href='https://tw.stock.yahoo.com/quote/{c}' target=_blank>{c} {_h.escape(name(c))}</a><b>{w:.2f}%</b></li>" for c, w in h)
        return (f"<td class='l fvhcell' data-v='{top5:.2f}'><div class=fvhcs>{chips}</div><details><summary>前 5 大占 {top5:.0f}%・全部 {len(h)} 檔 ▾</summary><ol class=fvhl>{allh}</ol>"
                f"<a class=fvmdj href='https://www.moneydj.com/etf/x/basic/basic0007b.xdjhtm?etfid={code}.tw' target=_blank>MoneyDJ 完整持股 ↗</a></details></td>")
    try:
        _since_ann(rs)
        HDX = hd_check([(r["code"], r["name"]) for r in rs if r["fv"].get("cat") == "高股息型"], {r["code"]: (r["a"]["v"] if r.get("a") else None, r["r"][5], r["a"]["y"] if r.get("a") else 0) for r in rs}, {r["code"]: (r["fv"].get("px"), r["r"][0], r["d"], dtol(r)) for r in rs})
    except Exception as e:
        print("高股息體檢失敗", e); HDX = ""
    try: CKX = ck_tables(rs)
    except Exception as e: print("ETF/基金體檢失敗", e); CKX = ""
    HDX += CKX
    HDX = ("<style>.ckp{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 6px}.ckp b{cursor:pointer;border:1.5px solid #e8a36b;border-radius:999px;padding:1px 12px;font-size:12.5px;color:#b34700;background:#fff}.ckp b.on{background:#e8590c;color:#fff;border-color:#e8590c}.ckg{display:inline-block;font-size:11px;border-radius:999px;padding:0 7px;background:#f1ece6;color:#7a5b3f}.hdt td{vertical-align:middle}.hdw{max-height:620px;overflow:auto}.hdt tr>:first-child{position:sticky;left:0;z-index:1;background:#fffaf5;box-shadow:2px 0 4px -2px rgba(0,0,0,.15);white-space:normal!important;min-width:112px;max-width:250px}.hdt tr:first-child th{position:sticky;top:0;z-index:2}.hdt tr:first-child th:first-child{z-index:3;background:#fdebd9}@media(max-width:600px){.hdt tr>:first-child{max-width:128px}}.ckn{font-size:12.5px;color:#7a4a00;background:#fff1de;border-radius:8px;padding:5px 10px;margin:4px 0 6px;line-height:1.6}.hdbx{display:none;margin:6px 0 8px;border:2px solid #e8590c;border-radius:12px;background:#fffaf5;padding:6px 10px}.hdh{font-size:14px;color:#b34700;margin-bottom:4px}.hdh small{color:#888;font-weight:400}"
           ".hdw{overflow-x:auto;-webkit-overflow-scrolling:touch}.hdt{border-collapse:collapse;font-size:12.5px;width:100%}.hdt th{cursor:pointer;background:#fdebd9;padding:3px 6px;white-space:nowrap;font-size:12px}"
           ".hdt td{padding:3px 6px;border-bottom:1px solid #f1e3d3;text-align:right;white-space:nowrap}.hdt td.l,.hdt th.l{text-align:left}.hdt small{color:#888}.hdok{color:#1e8e3e}.hdno{color:#ccc}</style>"
           + HDX + "<script>(function(){[].forEach.call(document.querySelectorAll('.ckp'),function(p){p.onclick=function(e){var b=e.target.closest('b');if(!b)return;[].forEach.call(p.children,function(x){x.classList.toggle('on',x===b)});[].forEach.call(p.parentNode.querySelectorAll('.hdt tr[data-g]'),function(r){r.style.display=!b.dataset.g||r.dataset.g===b.dataset.g?'':'none'})}});[].forEach.call(document.querySelectorAll('.hdt'),function(t){[].forEach.call(t.rows[0].cells,function(h,i){h.onclick=function(){var rs=[].slice.call(t.rows,1),d=h.dataset.d=h.dataset.d==='1'?'-1':'1';"
           "rs.sort(function(a,b){var x=a.cells[i].dataset.v,y=b.cells[i].dataset.v,nx=parseFloat(x),ny=parseFloat(y);return (isNaN(nx)||isNaN(ny)?String(x).localeCompare(y):nx-ny)*(d==='1'?-1:1)});"
           "rs.forEach(function(r){t.tBodies[0].appendChild(r)})}})})})()</script>") if HDX else ""
    def premc(p):
        if p is None or p != p: return "<td data-v='-9999'><small class=fvmut>—</small></td>"
        col, tag = ("#c0392b", "<br><small style='color:#c0392b'>溢價偏高</small>") if p > 1 else ("#1e8e3e", "<br><small style='color:#1e8e3e'>折價</small>") if p < -1 else ("#555", "")
        return f"<td data-v='{p:.3f}' style='color:{col};font-weight:{700 if abs(p) > 1 else 400}'>{p:+.2f}%{tag}</td>"
    ann = lambda v, n: None if v is None or v != v or v <= -1 else (1 + v) ** (1 / n) - 1        # 累積報酬 → 平均每年
    def sin_(r):
        """成立迄今含息年化;未滿 1 年會放大短期漲跌,變淡、排序排在最後"""
        a = r.get("a")
        if not a: return "<td data-v='-9999'>—</td>"
        yg = a["y"] < 1; v = a["v"]
        nt = f"自 {a['d'][:7].replace('-', '/')}" if a["p"] else "未滿 1 年" if yg else f"{a['y']:.1f} 年"
        tip = f"從 {a['d'].replace('-', '/')} 算起・{a['y']:.1f} 年・累積 {a['t'] * 100:+.1f}%" + ("・更早的價格資料抓不到" if a["p"] else "") + ("・未滿 1 年,年化會放大短期漲跌,只供參考" if yg else "")
        return f"<td data-v='{v - (1000 if yg else 0):.4f}' title='{tip}' style='color:{'#c0392b' if v > 0 else '#2e7d32'}{';opacity:.6' if yg else ''}'>{v * 100:+.1f}%<br><small>{nt}</small></td>"
    def sit_(r):
        """成立迄今累積含息報酬"""
        a = r.get("a")
        if not a: return "<td data-v='-9999'>—</td>"
        t = a["t"]; nt = f"自 {a['d'][:7].replace('-', '/')}" if a["p"] else f"{a['y']:.1f} 年"
        tip = f"從 {a['d'].replace('-', '/')} 算起・{a['y']:.1f} 年・100 元變成 {100 * (1 + t):,.0f} 元" + ("・更早的價格資料抓不到" if a["p"] else "")
        return f"<td data-v='{t:.4f}' title='{tip}' style='color:{'#c0392b' if t > 0 else '#2e7d32'}'>{t * 100:+,.1f}%<br><small>{nt}</small></td>"
    def _day(r):
        v = r["r"][0]
        if v is None or v != v: return ""
        p = round(v * 100, 1); c_ = "#c0392b" if p > 0 else "#2e7d32" if p < 0 else "#888"
        return f"<br><small title='{r['d'].replace('-', '/')} 比前一個交易日' style='color:{c_};font-weight:700'>{'0.0' if p == 0 else f'▲{p:.1f}' if p > 0 else f'▼{-p:.1f}'}%</small> {dsmall(r['d'], dtol(r))}"
    TC = {"市值型": "tm", "高股息型": "th", "主動型": "ta", "其他ETF": "to", "基金": "tf"}
    FQV = {"月": 12, "雙月": 6, "季": 4, "半年": 2, "年": 1, "不配息": 0}
    tr = ""; cnt = {}; cheap = {}; dear = {}
    for r in sorted(rs, key=lambda z: (CAT_ORDER[z["fv"]["cat"]], -(z["r"][5] or -9))) + rl:
        x = r["fv"]; e = r["kind"] == "ETF"; cat = x["cat"]; lv = None if r.get("lev") else x.get("lv")
        if not r.get("lev"): cnt[cat] = cnt.get(cat, 0) + 1
        if lv in (0, 1): cheap[cat] = cheap.get(cat, 0) + 1
        if lv in (3, 4): dear[cat] = dear.get(cat, 0) + 1
        P = None if r.get("lev") else x.get("P")
        # ---- 主列(精簡)----
        if lv is None:
            lvc = f"<td data-v='9'><span class=fvlv style='background:#f3f3f3;color:#999'>—</span></td>"
        else:
            t, bg, fg, adv = FV_LV[lv]
            two = ""
            if x.get("lv2") is not None:                         # 高股息:燈下面一定顯示殖利率法的結果
                t2, b2, f2, _ = FV_LV[x["lv2"]]
                two = (f"<div class=fvy>殖利率法 <span style='background:{b2};color:{f2}'>{t2}</span></div>"
                       + ("<div class=fvok>✔ 兩法都便宜</div>" if lv <= 1 and x["lv2"] <= 1 else
                          "<div class=fvwarn>⚠ 只有一法便宜</div>" if (lv <= 1) != (x["lv2"] <= 1) else ""))
            lvc = f"<td data-v='{lv}' title='{adv}'><span class='fvlv{' fvg' if lv == 0 else ''}' style='background:{bg};color:{fg}'>{t}</span>{two}</td>"
        lvc += f"<td class=dvx data-c='{r['code']}' data-k=0></td><td class=dvx data-c='{r['code']}' data-k=1></td>"      # 除權息日、入帳日期:開網頁時才依當天日期填
        fair = ("<td data-v='-1'>—</td>" if not P or P[2] is None else
                f"<td data-v='{P[2]:.3f}'><b>{P[2]:,.2f}</b><br><small>{P[1]:,.2f} ~ {(P[3] if P[3] is not None else 0):,.2f}</small></td>")
        R = r["r"]; a5 = ((1 + R[8]) ** 0.2 - 1) * 100 if R[8] is not None and R[8] == R[8] and R[8] > -1 else None
        v1 = v3 = None
        if e and r["code"] != "0050" and b50:
            v1 = None if R[5] is None or b50[5] is None else (R[5] - b50[5]) * 100
            v3 = None if R[7] is None or b50[7] is None else (R[7] - b50[7]) * 100
        dh = x.get("dh"); fq = x.get("fq")
        nm_ = _h.escape(r["name"])
        main = (f"<tr data-t='{cat}' data-s='{_h.escape((r['code'] + ' ' + nm_).lower(), quote=True)}' class=fvm><td class='l fvnm' data-v='{nm_}' title='{nm_}'><b>{nm_}</b><small>{r['code'] + ' ' if e else ''}<span class='fvtg {TC[cat]}'>{cat}</span></small></td>"
                f"<td data-v='{x['px']:.4f}'><b>{x['px']:,.2f}</b>{_day(r)}</td>{premc(x.get('prem') if e else None)}{lvc}{fair}"
                + (num(x.get("yl"), "{:.1f}%") if e else "<td data-v='-9999'>—</td>")
                + (f"<td data-v='{FQV.get(fq, -1)}'>{(fq + '配') if fq and fq != '不配息' else ('不配息' if r['code'] in NODIV else '近1年沒配' if fq else '—')}</td>" if e else "<td data-v='-9999'>—</td>")
                + pc(ann(R[5], 1)) + pc(ann(R[7], 3)) + pc(ann(R[8], 5)) + sin_(r) + pc(R[7]) + sit_(r) + vs(v3)
                + ("<td data-v='-9999'>—</td>" if dh is None else f"<td data-v='{dh:.3f}' style='color:{'#c0392b' if dh > -0.5 else '#1a5fb4'}'>{'新高' if dh > -0.5 else f'{dh:.0f}%'}</td>")
                + "<td class=fvar>›</td></tr>")
        # ---- 細項(點一下展開)----
        it = []
        if P:
            it.append(("估值價格(年線乖離)", " / ".join(f"{n} {'—' if p is None else f'{p:,.2f}'}" for (n, _, _, _), p in zip(FV_LV, P))))
        elif r.get("lev"):
            it.append(("估值", "槓桿/反向每天重新計算倍數,不適合用年線乖離估便宜或貴"))
        elif x.get("meth"):
            it.append(("估值", x["meth"]))
        _lu = (f"https://www.moneydj.com/etf/x/basic/basic0004.xdjhtm?etfid={r['code']}.tw" if e
               else f"https://fund.cnyes.com/detail/{_h.escape(r['name'])}/{r['code']}/")
        it.append(("選股邏輯", (_h.escape(HD_LOGIC[r["code"]]) + " " if r["code"] in HD_LOGIC else "")
                   + f"<a class=fvsl href='{_lu}' target=_blank rel=noopener>{'MoneyDJ 基本資料・投資策略' if e else '鉅亨基金資料・投資策略'} ↗</a>"))
        if x.get("lv2") is not None:
            it.append(("殖利率法(第二意見)", f"{FV_LV[x['lv2']][0]}・殖利率合理價 {x.get('yfair', 0):,.2f}"))
        if e:
            yrs = x.get("yrs") or []
            yc = x.get("ycal") or []
            if yc: it.append(("每年配息(元,除息日在那一年)", "、".join(f"{y}:{v:.2f}" for y, v in yc)))
            elif yrs: it.append(("近 12 個月配息(元)", f"{yrs[-1][1]:.2f}"))
            if x.get("yl") is not None or fq: it.append(("殖利率(近 12 個月)/ 多久配一次", (f"{x['yl']:.1f}%" if x.get('yl') else '0%') + ' / ' + ((fq + '配') if fq and fq != '不配息' else '不配息' if r['code'] in NODIV else '近 1 年沒配')))
            if x.get("ylo") is not None: it.append(("殖利率區間 μ±1σ", f"{x['ylo']:.1f}% ~ {x['yhi']:.1f}%"))
            if x.get("exd"):
                it.append(("除息 / 填息", f"上次 {x['exd'].replace('-', '/')}・" + (f"{x['fill']} 天填息" if x.get("fill") is not None else f"尚未填息({x.get('fill_wait', 0)} 天)")
                           + (f"・下次約 {x['nxm']} 月" if x.get("nxm") else "")))
            if v1 is not None: it.append(("vs 0050 1 年", f"{'贏' if v1 > 0 else '輸'} {abs(v1):.1f}%"))
            if x.get("prem") is not None: it.append(("折溢價", f"{x['prem']:+.2f}%" + ("  ⚠ 溢價 >1%,買貴了" if x["prem"] > 1 else "")))
            it.append(("資金流入(1 月)", "累積中(2026/12/25 開始記錄,滿 1 個月才有)" if x.get("flow") is None else f"{x['flow']:+.1f}%"))
        it.append(("含息報酬 5 年 / 年化", ("—" if R[8] is None or R[8] != R[8] else f"{R[8] * 100:+.1f}%") + " / " + ("—" if a5 is None else f"{a5:.1f}%")))
        st3 = (r.get("st") or {}).get("3年") or (r.get("st") or {}).get("1年")
        it.append(("風險", f"最大回檔 {x.get('mdd', 0):.0f}%" + (f"・夏普 {st3['sharpe']:.2f}" + (f"・Sortino {st3['sortino']:.2f}" if st3.get('sortino') is not None else "") + f"・波動 {st3['sd'] * 100:.0f}%" if st3 else "")))
        h = (hold.get(r["code"]) or {}).get("h") or [] if e else []
        hs = ""
        if h:
            top5 = sum(w for _, w in h[:5])
            hs = (f"<div class=fvdi style='grid-column:1/-1'><span>成分股(前 5 大占 {top5:.0f}%)</span><div class=fvhcs>" + "".join(f"<span class=fvhc>{_h.escape(name(c))} <b>{w:.1f}%</b></span>" for c, w in h[:5]) + "</div>"
                  f"<details><summary>全部 {len(h)} 檔 ▾</summary><ol class=fvhl>" + "".join(f"<li><a href='https://tw.stock.yahoo.com/quote/{c}' target=_blank>{c} {_h.escape(name(c))}</a><b>{w:.2f}%</b></li>" for c, w in h)
                  + f"</ol><a class=fvmdj href='https://www.moneydj.com/etf/x/basic/basic0007b.xdjhtm?etfid={r['code']}.tw' target=_blank>MoneyDJ 完整持股 ↗</a></details></div>")
        if e:
            lk = (f"<a href='https://tw.stock.yahoo.com/quote/{r['code']}.TW/technical-analysis' target=_blank>Yahoo K 線 ↗</a>"
                  f"<a href='https://www.moneydj.com/etf/x/basic/basic0004.xdjhtm?etfid={r['code']}.tw' target=_blank>MoneyDJ ↗</a>"
                  f"<a href='https://goodinfo.tw/tw/StockDetail.asp?STOCK_ID={r['code']}' target=_blank>Goodinfo ↗</a>")
        else:
            lk = f"<a href='https://fund.cnyes.com/detail/{_h.escape(r['name'])}/{r['code']}/' target=_blank>鉅亨基金頁 ↗</a>"
        det = (f"<div class=fvxd data-c='{r['code']}'><div class=fvlk>{lk}</div><div class=fvdg>"
               + "".join(f"<div class=fvdi><span>{a}</span><b>{b if a == '選股邏輯' else _h.escape(b)}</b></div>" for a, b in it) + hs + "</div></div>")
        xd += det
        if not r.get("lev"): tr += main
    calc_codes = [r["code"] for r in sorted(rs, key=lambda z: (CAT_ORDER[z["fv"]["cat"]], z["code"])) if r["kind"] == "ETF" and not r.get("lev")]
    nmap = {r["code"]: r["name"] for r in rs}
    yl = {r["code"]: round(r["fv"].get("yl") or 0, 3) for r in rs if r["kind"] == "ETF"}
    opts = "".join(f"<option value='{c}'{' selected' if c == '0050' else ''}>{c} {_h.escape(nmap[c])}</option>" for c in calc_codes)
    lvl = "".join(f"<span class=fvlv style='background:{b};color:{f};font-size:11.5px;margin-right:4px'>{t}</span><small style='margin-right:10px'>{a}</small>" for t, b, f, a in FV_LV)
    # 高股息 vs 0050(3 年):讓提醒文字跟著資料走
    hd3 = [(r["r"][7] - b50[7]) * 100 for r in rs if r["fv"]["cat"] == "高股息型" and b50 and r["r"][7] is not None and b50[7] is not None]
    hdn = (f"近 3 年有資料的 {len(hd3)} 檔高股息 ETF," + (f"全部輸 0050(差 {-max(hd3):.0f}~{-min(hd3):.0f} 個百分點)" if hd3 and max(hd3) < 0 else f"{sum(1 for v in hd3 if v < 0)} 檔輸 0050")
           + ";回測 0056 從 2007 年起任選 3 年,只有約 4 成贏過 0050。高股息適合要穩定現金流、怕波動的人。") if hd3 else ""
    js = ("(function(){var CNT=" + json.dumps(cnt) + ",CH=" + json.dumps(cheap) + ",DR=" + json.dumps(dear) + ",YL=" + json.dumps(yl) + ",DV=" + json.dumps(dvm or {}, separators=(",", ":")) + ",PICK=['0050','0056','00878'].filter(function(c){return YL[c]!==undefined}),"
          "COL=['#6a3fb5','#e8590c','#1a7f37','#1a5fb4','#c2255c','#8a6d00'],D=null;"
          "function q(s){return document.querySelector(s)}function qa(s){return [].slice.call(document.querySelectorAll(s))}"
          # 除權息日(k=0)、入帳日期(k=1):規則和績效排名那張表一樣 → [內容, 說明, 顏色, 排序值(越近越大;沒有日期 = null)]
          "var TD=new Date(Date.now()+288e5).toISOString().slice(0,10);function dvx(c,k){var v=DV[c]||{s:'u'},E=v.e||[],S=function(x){return x.replace(/-/g,'/')},A=function(z,t){return z&&z[2]?'<small>'+(t||'')+'每股 '+parseFloat(z[2].toFixed(z[2]<.1?4:3))+' 元</small>':t?'':'<small>金額待公告</small>'},N=function(j){return E.filter(function(x){return x[j]&&x[j]>=TD}).sort(function(a,b){return a[j]<b[j]?-1:1})[0]},"
          "T={n:[v.p?'不配息':'近2年沒配','近 2 年都沒有配息紀錄(多半是不配息的商品,但也可能是條件沒到,以基金公司公告為準)'],x:['尚未配過','上市未滿 1 年,還沒有配息紀錄'],u:['—','沒有配息日期的資料(基金由各基金公司自行公告)']}[v.s];if(T)return [T[0],T[1],'#999',null];"
          "var a=N(0),b=N(1),p=!a&&b&&b[0]<TD?b:null,z=k?b:a;if(!k&&p)return [S(p[0])+'<small>已除息</small>'+(p[2]?A(p):''),S(p[0])+' 已經除息,'+S(p[1])+' 入帳','#8e44ad',-1e6-Date.parse(p[0])/864e5];"
          "if(!z){var l=E.filter(function(x){return x[k]}).pop();return ['待公告'+(k?'':A(l,'上次 ')),(l?'上一次:'+S(l[k])+',已經過了;':'')+'下一次還沒公告','#9a6700',null]}"
          "var n=Math.round((Date.parse(z[k])-Date.parse(TD))/864e5),o=k&&!p&&(!a||a[0]!=z[0]);return [S(z[k])+'<small>'+(o?S(z[0]).slice(5)+' 除息':n?n+' 天後':'今天')+'</small>'+(!k||o&&z[2]?A(z):'')+(!k&&!z[2]?A(E.filter(function(x){return x[2]&&x[0]<z[0]}).pop(),'上次 '):''),'除息日 '+S(z[0])+(z[1]?',入帳 '+S(z[1]):',入帳日還沒公告')+'。要在除息日前一個交易日(含)以前買進才領得到','#1a5fb4',-Date.parse(z[k])/864e5]}"
          "function dvf(){qa('td.dvx').forEach(function(t){var d=dvx(t.dataset.c,+t.dataset.k);t.innerHTML=d[0];t.title=d[1];t.style.color=d[2];t.dataset.v=d[3]==null?-9e6:d[3]})}dvf();setTimeout(dvf,0);document.addEventListener('DOMContentLoaded',dvf);"
          "function sh(f){qa('.hdbx').forEach(function(x){x.style.display=x.dataset.cat===f?'block':'none'});var et=['市值型','高股息型','主動型','其他ETF'];F=f;var w=(q('#fvq').value||'').trim().toLowerCase().split(/\\s+/).filter(Boolean),n=0;qa('#fvt tr[data-t]').forEach(function(r){var t=r.dataset.t,s=r.dataset.s||'',ok=w.length?w.every(function(x){return s.indexOf(x)>=0}):(f==='ETF'?et.indexOf(t)>=0:t===f);r.style.display=ok?'':'none';if(ok)n++});q('#fvqn').textContent=w.length?(n?'找到 '+n+' 檔(搜尋全部類型)':'找不到符合的,試試代號或名稱的一部分'):'';q('#fvtabs').classList.toggle('dim',w.length>0);"
          "var ks=f==='ETF'?et:[f],a=0,b=0;ks.forEach(function(k){a+=CH[k]||0;b+=DR[k]||0});"
          "q('#fvsum').innerHTML=\"<span style='background:#0a7d32;color:#fff'>🟢 偏便宜・適合分批加碼 \"+a+\" 檔</span><span style='background:#fff0dd;color:#b35300;border:1px solid #f2c27a'>🟠 偏高・不追 \"+b+\" 檔</span><span style='background:#eef0f3;color:#555'>點「估值燈」表頭可以把便宜的排到最前面</span>\";"
          "q('#fvhdn').style.display=f==='高股息型'&&q('#fvhdn').textContent.length>3?'block':'none'}"
          "var F='ETF';q('#fvq').oninput=function(){sh(F)};q('#fvqx').onclick=function(){q('#fvq').value='';sh(F);q('#fvq').focus()};q('#fvtabs').onclick=function(e){var b=e.target.closest('b');if(!b)return;q('#fvq').value='';qa('#fvtabs b').forEach(function(x){x.classList.toggle('on',x===b)});sh(b.dataset.f)};sh('ETF');"
          "q('#fvt').onclick=function(e){if(e.target.closest('a,button'))return;var m=e.target.closest('tr.fvm');if(m&&window.FD_OPEN)FD_OPEN(m.querySelector('.dvx').dataset.c,qa('#fvt tr.fvm').filter(function(r){return r.style.display!=='none'}).map(function(r){return r.querySelector('.dvx').dataset.c}))};"
          "q('#fvt tr').onclick=function(e){var th=e.target.closest('th');if(!th||!th.querySelector('i'))return;e.stopPropagation();var c=[].indexOf.call(this.cells,th),tb=q('#fvt'),rs=qa('#fvt tr.fvm'),dn=th.dataset.s!=='dn';"
          "qa('#fvt th').forEach(function(h){h.dataset.s='';var i=h.querySelector('i');if(i)i.textContent='⇅'});th.dataset.s=dn?'dn':'up';var i=th.querySelector('i');if(i)i.textContent=dn?'▼':'▲';"
          "rs.sort(function(a,b){var x=a.cells[c].dataset.v,y=b.cells[c].dataset.v,nx=parseFloat(x),ny=parseFloat(y);var r=(isNaN(nx)||isNaN(ny))?String(x).localeCompare(String(y)):nx-ny;return dn?-r:r});rs.forEach(function(r){tb.tBodies[0].appendChild(r)})};"
          # 存股試算:走勢資料點開時才下載(同一份 funds_ch.json)
          "function nm(c){var o=qa('#fvcs option').filter(function(x){return x.value===c})[0];return o?o.textContent:c}"
          "var MD=0,YR=5,BD='';try{var sv0=JSON.parse(localStorage.getItem('fvone')||'{}');MD=sv0.m?1:0;YR=sv0.y||5;BD=sv0.d||'';if(sv0.a)q('#fvcb1').value=sv0.a}catch(e){}"
          # 起算位置:定期定額固定近 5 年;單筆 = 選的年數或自選日期那一週(之後第一個週收盤)
          "function cut0(){var T=D.t,n=T.length;if(!MD)return Math.max(0,n-261);var d=BD;if(!d){if(YR>=99)return 0;d=(+T[n-1].slice(0,4)-YR)+T[n-1].slice(4)}for(var i=0;i<n-2;i++)if(T[i]>=d)return i;return n-2}"
          "function ser(c){if(!D||!D.s[c])return null;var s=D.s[c],T=D.t,n=T.length,cut=cut0();var i0=Math.max(s[0],cut),v=s[1].slice(i0-s[0]);return{off:i0-cut,v:v}}"
          "function sim(c,a){var s=ser(c);if(!s||!s.v.length)return null;if(MD){var T=D.t.slice(cut0()),V=s.v.map(function(x){return a/s.v[0]*x}),e=V[V.length-1],dy=(Date.parse(T[s.off+V.length-1])-Date.parse(T[s.off]))/864e5;return{off:s.off,V:V,val:e,inv:a,irr:a>0&&dy>=358?Math.pow(e/a,365.25/dy)-1:null,mn:Math.min.apply(0,V),d0:T[s.off],yy:dy/365.25}}var sh_=0,inv=0,V=[];for(var i=0;i<s.v.length;i++){if(i%4===0){sh_+=a/s.v[i];inv+=a}V.push(sh_*s.v[i])}return{off:s.off,V:V,val:sh_*s.v[s.v.length-1],inv:inv,irr:irr(V.length,a,V[V.length-1])}}"
          # 定期定額的年化:每一筆投入的時間不同,用內部報酬率(IRR)算,不能直接拿總報酬開根號
          "function irr(n,a,val){if(!(a>0)||n<9||!(val>0))return null;var g=function(w){var t=0;for(var i=0;i<n;i+=4)t+=a*Math.pow(1+w,n-1-i);return t-val},lo=-.08,hi=.08;if(g(lo)>0||g(hi)<0)return null;for(var k=0;k<70;k++){var m=(lo+hi)/2;if(g(m)>0)hi=m;else lo=m}return Math.pow(1+(lo+hi)/2,365.25/7)-1}"
          "var SK='',SD=-1,HD=[['c','ETF'],['inv','投入本金'],['val','現在市值'],['ret','總報酬'],['irr','年化報酬'],['yr','每年股息(估)'],['yr','每月約'],['d0','除權息日'],['d1','入帳日期']];"
          "function calc(){if(!D){q('#fvcl').innerHTML='<small>走勢資料載入中…</small>';return}var a=+q(MD?'#fvcb1':'#fvca').value||0,f=function(x){return Math.round(x).toLocaleString()},"
          "h=\"<div class='fvcrow h'><span></span>\"+HD.map(function(x,i){var on=SK===x[0]+i;return \"<span class='st\"+(on?' on':'')+\"' data-s='\"+x[0]+i+\"' title='\"+(x[0]==='irr'?'考慮每一筆投入時間的年化報酬(IRR),可以直接和定存利率比':'點一下排序')+\"'>\"+x[1]+' '+(on?(SD<0?'▼':'▲'):'⇅')+'</span>'}).join('')+\"<span></span></div>\",R=[],Z=[];"
          "PICK.forEach(function(c,k){var r=sim(c,a);if(!r)return;R.push([c,r,COL[k%6]]);Z.push({c:c,r:r,k:k,inv:r.inv,val:r.val,ret:r.inv?r.val/r.inv-1:0,irr:r.irr,yr:r.val*(YL[c]||0)/100,d0:dvx(c,0)[3],d1:dvx(c,1)[3]})});"
          "if(SK){var kk=SK.slice(0,-1);Z.sort(function(x,y){var p=x[kk],q_=y[kk];if(kk==='c')return SD*(p<q_?-1:p>q_?1:0);if(p==null)return q_==null?0:1;if(q_==null)return -1;return SD*(p-q_)})}"
          "Z.forEach(function(z){var r=z.r,c=z.c,k=z.k,cl=function(v){return v>=0?'#c0392b':'#2e7d32'},pc=function(v){return (v>0?'+':'')+(v*100).toFixed(1)+'%'};"
          "h+=\"<div class=fvcrow style='--sw:\"+COL[k%6]+\"'><span class=sw style='background:\"+COL[k%6]+\"'></span><span><b style='font-size:13px'>\"+nm(c)+\"</b> \"+(window.ZWB?ZWB(c):'')+(MD?\"<br><small\"+(r.off>0?\" style='color:#b35300;font-weight:700'\":'')+\">\"+r.d0.replace(/-/g,'/')+\" 那週買進,約 \"+r.yy.toFixed(1)+\" 年\"+(r.off>0?'(較晚才有資料)':'')+\"</small>\":r.off>0?\"<br><small>上市後才開始算,約 \"+(r.V.length*7/365.25).toFixed(1)+\" 年</small>\":\"\")+\"</span><span data-l='投入本金'>\"+f(r.inv)+\"</span><span data-l='現在市值'><b>\"+f(r.val)+\"</b>\"+(MD&&a?\"<small style='display:block;font-weight:400;color:#777'>中途最低 \"+f(r.mn)+(r.mn<a*.9995?'('+((r.mn/a-1)*100).toFixed(0)+'%)':'')+\"</small>\":'')+\"</span><span data-l='總報酬' style='color:\"+cl(z.ret)+\";font-weight:800'>\"+pc(z.ret)+\"</span><span data-l='年化報酬' style='color:\"+cl(z.irr||0)+\";font-weight:800'>\"+(z.irr==null?(MD&&a?'—<small style=\"display:block;font-weight:400;color:#888\">未滿 1 年不換算</small>':'—'):pc(z.irr)+((MD?r.yy<.98:r.V.length<53)?\"<small style='display:block;font-weight:400;color:#888'>未滿 1 年</small>\":''))+\"</span><span data-l='每年股息(估)'>\"+f(z.yr)+\"</span><span data-l='每月約'>\"+f(z.yr/12)+\"</span>\"+['除權息日','入帳日期'].map(function(t,j){var d=dvx(c,j);return \"<span class=dvs data-l='\"+t+\"' title='\"+d[1]+\"' style='color:\"+d[2]+\"'>\"+d[0]+'</span>'}).join('')+\"<button class=x data-c='\"+c+\"' title='移除'>×</button></div>\"});"
          "q('#fvcl').innerHTML=h;draw(R,a)}"
          "function draw(R,a){var T=D.t.slice(cut0()),IV=function(i){return MD?a:(Math.floor(i/4)+1)*a},W=1000,H=300,L=70,Rm=110,Tp=14,B=28,N=T.length,mx=0;R.forEach(function(x){x[1].V.forEach(function(v){mx=Math.max(mx,v)})});var invMax=IV(N-1);mx=Math.max(mx,invMax)*1.05||1;"
          "var X=function(i){return L+i*(W-L-Rm)/(N-1)},Y=function(v){return Tp+(H-Tp-B)*(1-v/mx)},g='';for(var k=0;k<=4;k++){var v=mx*k/4,y=Y(v);g+=\"<line x1='\"+L+\"' x2='\"+(W-Rm)+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#eee'></line><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' text-anchor='end' font-size='11' fill='#888'>\"+(v>=1e4?Math.round(v/1e4)+' 萬':Math.round(v))+\"</text>\"}"
          "for(var i=1;i<N;i++)if(T[i].slice(0,4)!==T[i-1].slice(0,4))g+=\"<line x1='\"+X(i)+\"' x2='\"+X(i)+\"' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#f0f0f0'></line><text x='\"+(X(i)+3)+\"' y='\"+(H-B+15)+\"' font-size='11' fill='#888'>\"+T[i].slice(0,4)+\"</text>\";"
          "var inv='';for(var i=0;i<N;i++){inv+=(i?'L':'M')+X(i).toFixed(1)+','+Y(IV(i)).toFixed(1)}"
          "g+=\"<path d='\"+inv+\"' fill='none' stroke='#999' stroke-width='1.5' stroke-dasharray='5 4'></path><text x='\"+(W-Rm+6)+\"' y='\"+(Y(invMax)+4)+\"' font-size='11' fill='#888'>投入本金</text>\";"
          "var ends=[];R.forEach(function(x){var r=x[1],d='';r.V.forEach(function(v,j){d+=(j?'L':'M')+X(j+r.off).toFixed(1)+','+Y(v).toFixed(1)});g+=\"<path d='\"+d+\"' fill='none' stroke='\"+x[2]+\"' stroke-width='2.2'></path>\";ends.push([Y(r.val),x])});"
          "ends.sort(function(p,q_){return p[0]-q_[0]});var ly=-99;ends.forEach(function(e){var y=Math.max(e[0],ly+14);ly=y;g+=\"<text x='\"+(W-Rm+6)+\"' y='\"+(y+4)+\"' font-size='11.5' font-weight='800' fill='\"+e[1][2]+\"'>\"+e[1][0]+' '+Math.round(e[1][1].val/1e4)+\" 萬</text>\"});"
          "g+=\"<line id=fvcv x1='0' x2='0' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#bbb' visibility='hidden'></line>\";"
          "q('#fvch').innerHTML=\"<div style='position:relative'><svg viewBox='0 0 \"+W+\" \"+H+\"' id=fvsv style='width:100%;height:auto;display:block;background:#fff;border:1px solid #eee;border-radius:8px'>\"+g+\"</svg><div class=fvtp id=fvtp></div></div>\";"
          "var sv=q('#fvsv'),tp=q('#fvtp'),cv=q('#fvcv');sv.onmousemove=function(e){var b=sv.getBoundingClientRect(),x=(e.clientX-b.left)*W/b.width,i=Math.round((x-L)/(W-L-Rm)*(N-1));if(i<0||i>=N){tp.style.display='none';return}"
          "cv.setAttribute('x1',X(i));cv.setAttribute('x2',X(i));cv.setAttribute('visibility','visible');var t='<b>'+T[i]+'</b>　投入 '+Math.round(IV(i)).toLocaleString();"
          "R.forEach(function(x){var j=i-x[1].off;if(j>=0&&j<x[1].V.length)t+=\"<br><span style='color:\"+x[2]+\"'>■</span> \"+x[0]+' '+Math.round(x[1].V[j]).toLocaleString()});tp.innerHTML=t;tp.style.display='block';"
          "tp.style.left=Math.min(b.width-190,(e.clientX-b.left)+12)+'px';tp.style.top='10px'};sv.onmouseleave=function(){tp.style.display='none';cv.setAttribute('visibility','hidden')}}"
          # 可以打字的選單:邊打邊篩,點一下(或 Enter)直接加入
          "(function(){var I=q('#fvcq'),B=q('#fvcd'),M=q('#fvcm'),M0=M.textContent,L=[],K=0,O=qa('#fvcs option').map(function(o){return {c:o.value,n:o.textContent,t:lw(o.textContent)}});"
          "function lw(x){return String(x).toLowerCase().replace(/臺/g,'台')}function es(x){return x.replace(/[&<>\"']/g,function(c){return '&#'+c.charCodeAt(0)+';'})}"
          "function say(x){M.textContent=x||M0;M.style.color=x?'#c0392b':''}"
          "function show(){var v=lw(I.value).trim(),w=v.split(/\\s+/).filter(Boolean);L=O.filter(function(o){return w.every(function(x){return o.t.indexOf(x)>=0})});"
          "if(v)L.sort(function(a,b){return (b.t.indexOf(v)===0)-(a.t.indexOf(v)===0)});K=0;"
          "B.innerHTML=L.length?L.map(function(o,i){var p=PICK.indexOf(o.c)>=0;return '<a data-i='+i+' class=\"'+(i?'':'on')+(p?' pk':'')+'\">'+es(o.n)+(p?' <small>✓ 已加入</small>':'')+'</a>'}).join(''):'<i>找不到「'+es(I.value.trim())+'」,試試代號或短一點的名稱</i>';B.style.display='block';B.scrollTop=0;I.closest('.fvcalc').style.overflow='visible'}"
          "function hide(){B.style.display='none';I.closest('.fvcalc').style.overflow=''}"
          "function mv(d){if(!L.length)return;K=(K+d+L.length)%L.length;[].forEach.call(B.children,function(x,i){x.classList.toggle('on',i===K);if(i===K)x.scrollIntoView({block:'nearest'})})}"
          "function add(o){if(!o)return;if(PICK.indexOf(o.c)>=0){say('這檔已經在比較裡了');return}if(PICK.length>=6){say('最多 6 檔,先按 × 移除一檔');return}say('');PICK.push(o.c);I.value='';hide();calc()}"
          "I.addEventListener('focus',show);I.addEventListener('click',show);I.addEventListener('input',function(){say('');show()});"
          "I.addEventListener('keydown',function(e){if(e.isComposing)return;if(e.key==='ArrowDown'){e.preventDefault();mv(1)}else if(e.key==='ArrowUp'){e.preventDefault();mv(-1)}else if(e.key==='Enter'){e.preventDefault();add(L[K])}else if(e.key==='Escape'&&B.style.display==='block'){e.stopPropagation();hide()}});"
          "B.addEventListener('click',function(e){var a=e.target.closest('a');if(a){e.stopPropagation();add(L[+a.dataset.i])}});document.addEventListener('click',function(e){if(!e.target.closest('.fvcb'))hide()});"
          "q('#fvadd').onclick=function(e){e.stopPropagation();if(!I.value.trim()){I.focus();return}show();add(L[K])}})();"
          "q('#fvcl').onclick=function(e){var t=e.target.closest('.st');if(t){if(SK===t.dataset.s)SD=-SD;else{SK=t.dataset.s;SD=SK==='c0'?1:-1}calc();return}var b=e.target.closest('.x');if(!b)return;PICK=PICK.filter(function(c){return c!==b.dataset.c});calc()};q('#fvca').oninput=calc;"
          "function md(){qa('#fvmd button').forEach(function(b,i){b.classList.toggle('on',i===MD);b.setAttribute('aria-pressed',i===MD)});q('#fvm0').style.display=MD?'none':'';q('#fvm1').style.display=MD?'':'none';qa('#fvyr button').forEach(function(b){var o=!BD&&+b.dataset.y===YR;b.classList.toggle('on',o);b.setAttribute('aria-pressed',o)});q('#fvbd').value=BD;q('#fvbd').max=TD;q('#fvn0').style.display=MD?'none':'';q('#fvn1').style.display=MD?'':'none'}"
          "function go1(){try{localStorage.setItem('fvone',JSON.stringify({m:MD,y:YR,d:BD,a:q('#fvcb1').value}))}catch(e){}md();calc()}"
          "q('#fvmd').onclick=function(e){var b=e.target.closest('button');if(b){MD=+b.dataset.m;go1()}};q('#fvyr').onclick=function(e){var b=e.target.closest('button');if(b){YR=+b.dataset.y;BD='';go1()}};q('#fvbd').onchange=function(){BD=this.value;go1()};q('#fvcb1').oninput=go1;md();"
          "function dn(j){D=j;calc();}"
          "window.FV_LOAD=function(){if(D){calc();return}if(window.FD_CH_DATA){dn(window.FD_CH_DATA);return}calc();fetch(window.FD_CH_URL||'funds_ch.json').then(function(r){return r.json()}).then(function(j){D=j;calc();}).catch(function(){q('#fvcl').innerHTML='<small>走勢資料載入失敗</small>';qa('.fvk').forEach(function(e){e.innerHTML='<small class=fvmut>走勢資料載入失敗,請重新整理</small>'})})};"
          "})();")
    head = ("<tr><th class=l>名稱<i>⇅</i></th><th title='小字 = 最近一天的漲跌幅和日期;基金是最新淨值日比前一日'>收盤<i>⇅</i><br><small>漲跌・日期</small></th><th title='市價 ÷ 證交所盤中預估淨值 − 1。正 = 溢價(買貴),負 = 折價(買便宜);超過 ±1% 會標色'>折溢價<i>⇅</i></th><th>估值燈<i>⇅</i></th><th title='藍色 = 下一次除息日;紫色 = 已經除息、錢還沒入帳;入帳過了就顯示待公告'>除權息日<i>⇅</i></th><th title='下一次配息入帳日(收益分配發放日)'>入帳日期<i>⇅</i></th><th>合理價<i>⇅</i><br><small>便宜 ~ 偏高</small></th>"
            "<th>殖利率<i>⇅</i></th><th title='多久配息一次'>配息<br>頻率<i>⇅</i></th><th class=gp title='1 年的年化就是近 1 年含息報酬'><small>含息年化</small><br>1 年<i>⇅</i></th><th class=gp title='近 3 年含息報酬,換算成平均每年'><small>含息年化</small><br>3 年<i>⇅</i></th><th class=gp title='近 5 年含息報酬,換算成平均每年'><small>含息年化</small><br>5 年<i>⇅</i></th><th class=gp title='成立到現在的含息報酬,換算成平均每年;小字是年數,或資料從哪個月開始'><small>含息年化</small><br>成立迄今<i>⇅</i></th><th title='近 3 年總共賺多少(累積)'>累積含息<br>3 年<i>⇅</i></th><th title='成立到現在總共賺多少(含息累積);小字是年數,或資料從哪個月開始'>累積含息<br>成立迄今<i>⇅</i></th><th title='兩邊都含息:這檔近 3 年累積含息報酬 減 0050 近 3 年累積含息報酬,差幾個百分點'>含息 vs 0050<br>3 年<i>⇅</i></th><th>距一年高<i>⇅</i></th><th></th></tr>")
    tabs = "".join(f"<b{' class=on' if f == 'ETF' else ''} data-f='{f}'>{t} <small>{n}</small></b>" for f, t, n in
                   (("ETF", "ETF 全部", sum(cnt.get(k, 0) for k in ("市值型", "高股息型", "主動型", "其他ETF"))), ("市值型", "市值型", cnt.get("市值型", 0)), ("高股息型", "高股息型", cnt.get("高股息型", 0)),
                    ("主動型", "主動型", cnt.get("主動型", 0)), ("其他ETF", "其他 ETF", cnt.get("其他ETF", 0)), ("基金", "基金", cnt.get("基金", 0))))
    return ("<div id=fvv style='display:none'>"
            f"<div class=fvtabs id=fvtabs>{tabs}</div><div class=fvsum id=fvsum></div>" + HDX +
            f"<div class=fvhdn id=fvhdn>⚠ {_h.escape(hdn)}</div>"
            + _fvbox2() +
            "<div class=fvcalc>🧮 <b>存股試算・多檔比較</b><div class=fvmd id=fvmd><button type=button data-m=0>每月定期定額</button><button type=button data-m=1>單筆投入</button></div>"
            "<div id=fvm0>過去 5 年,每月定期定額、股息再投入　每月 <input id=fvca type=number value=10000 step=1000 style='width:90px'> 元</div>"
            "<div id=fvm1 style='display:none'>一次買進後一直抱著、股息再投入　投入 <input id=fvcb1 type=number inputmode=numeric min=0 value=100000 step=10000 style='width:110px'> 元"
            "<div class=fvyr id=fvyr><button type=button data-y=1>1 年前</button><button type=button data-y=3>3 年前</button><button type=button data-y=5>5 年前</button><button type=button data-y=10>10 年前</button><button type=button data-y=99>最早</button></div>"
            "<label>或自選買進日 <input id=fvbd type=date></label></div>"
            "<div id=fvcl style='margin-top:6px'></div>"
            f"<div style='margin-top:4px'><select id=fvcs style='display:none'>{opts}</select><span class=fvcb><input id=fvcq type=search placeholder='🔍 打代號、名稱、關鍵字,例如 0056、高股息' title='點一下看全部;用空格隔開 = 都要符合' autocomplete=off><span id=fvcd></span></span> <button id=fvadd class=fvbtn>＋ 加入比較</button> <small id=fvcm>最多 6 檔,點名稱就加入</small></div><div id=fvn1 style='display:none;font-size:12px;color:#777;margin-top:4px'>用買進那一週的收盤(含息還原)一次買進。<b>年化報酬</b> = 換算成平均每年;中途最低 = 抱著期間市值最少剩多少。比較晚才有資料的,從最早那週算起,期間不同,比年化也要小心。沒有扣手續費和稅。</div><div id=fvn0 style='font-size:12px;color:#777;margin-top:4px'>總報酬 = 市值比本金多多少;<b>年化報酬</b>有考慮每筆錢投入的時間(後面投的還沒賺多久),要和定存、其他投資比看這個。每 4 週投一次,5 年約 66 次;上市較晚的期間不同,不能直接比。</div><div id=fvch style='margin-top:8px'></div>"
            "<small>用含息價格回算。「每年股息(估)」= 現在市值 × 近 12 月殖利率。歷史試算不代表未來。</small></div>"
            f"<div class=fvnote><b>估值燈</b> {lvl}<br>所有類型的主燈與 5 個價格都用 <b>年線乖離法</b>;高股息另外附上 <b>殖利率法</b>(近 12 個月殖利率對比自己近 5 年 μ ± σ)當第二意見。"
            "年線乖離法 = 價格距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ。資料不足 2 年不亮燈。"
            "<b>高股息回測(11 檔、真實股息 2009 起)</b>:年線乖離「便宜」1 年後 +22%、上漲 97%;<b>兩法都便宜 1 年後 +23.8%、上漲 100%</b>(60 次);但<b>只有殖利率便宜</b>半年後只有 +3.4%、59%,殖利率高常是股價跌、配息之後也會跟著降(殖利率陷阱)。<br>"
            "回測(大盤指數 2006 起):「便宜」時買進 1 年後上漲機率 86%(平均 74%),可以當加碼參考;<b>「偏高」不是賣出訊號</b>(非常高之後 1 年仍 +11.7%),只提醒不追、不加碼,賣不賣看 6/6。"
            "股息、配息、填息:Yahoo 除息紀錄;折溢價:證交所 ETF 預估淨值;資金流入:受益權單位數(每天記錄,滿 1 個月才有數字)。點表頭排序,<b>點一列看完整資料</b>(估值帶/淨值/含息報酬走勢、5 個估值價格、每年配息、除息填息、折溢價、資金流入、風險、成分股)。</div>"
            f"<div class=fvsrch>🔍 <input id=fvq type=search placeholder='輸入代號或名稱搜尋,例如 0056、高股息、半導體' autocomplete=off><button id=fvqx class=fvbtn>清除</button><small id=fvqn></small></div><div class=fvwrap><table id=fvt>{head}{tr}</table></div><template id=fvxs>{xd}</template><div class=fvnote>以上是歷史統計/回測,不是投資建議。</div></div>"
            f"<script>{js}</script>")


FV_CSS = (".fvview{display:inline-flex;border:1.5px solid #6a3fb5;border-radius:999px;overflow:hidden;margin-right:6px}.fvview button{border:none;background:#fff;color:#6a3fb5;padding:4px 12px;font-weight:800;cursor:pointer;font-size:13px}.fvview button.on{background:#6a3fb5;color:#fff}"
          "#fvv{font-size:13px}.fvtabs{display:inline-flex;flex-wrap:wrap;border:1.5px solid #6a3fb5;border-radius:10px;overflow:hidden;margin:6px 0 8px}.fvtabs b{padding:5px 13px;cursor:pointer;color:#6a3fb5;font-size:14px}.fvtabs b.on{background:#6a3fb5;color:#fff}.fvtabs b small{color:inherit;opacity:.75}"
          ".fvsrch{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 8px;font-size:14px}.fvsrch input{flex:1;min-width:200px;max-width:420px;font-size:15px;padding:6px 10px;border:1.5px solid #6a3fb5;border-radius:10px}.fvsrch small{color:#6a3fb5;font-weight:700}.fvtabs.dim{opacity:.45}.fvsum{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 8px}.fvsum span{padding:4px 12px;border-radius:999px;font-weight:800;font-size:13.5px}"
          ".fvnote{font-size:12.5px;color:#555;background:#f7f4fc;border-radius:8px;padding:6px 10px;margin:0 0 8px;line-height:1.6}"
          ".fvhdn{display:none;background:#fff3e6;border:1.5px solid #f2a65a;color:#8a3d00;border-radius:8px;padding:6px 10px;font-size:13px;font-weight:700;margin:0 0 8px}"
          ".fvmd{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0;max-width:420px}.fvyr{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.fvmd button,.fvyr button{min-height:40px;border:1.5px solid #6a3fb5;border-radius:8px;background:#fff;color:#6a3fb5;font:inherit;font-weight:700;cursor:pointer;padding:4px 12px}.fvmd button.on,.fvyr button.on{background:#6a3fb5;color:#fff}.fvcalc{border:1.5px solid #c9b8ec;border-radius:10px;padding:8px 12px;margin:0 0 10px;background:#fcfaff;font-size:13.5px}.fvcalc select,.fvcalc input{font-size:14px;padding:3px 6px;border:1px solid #bbb;border-radius:6px}"
          ".fvcb{position:relative;display:inline-block;width:min(360px,100%);vertical-align:middle}.fvcb input{width:100%;box-sizing:border-box;border:1.5px solid #6a3fb5!important;padding:6px 10px!important}@media(max-width:620px){.fvcb input{font-size:16px!important}}"
          "#fvcl .st{cursor:pointer;white-space:nowrap}#fvcl .st.on{color:#6a3fb5;font-weight:800}@media(max-width:700px){#fvcl .fvcrow.h{display:flex;flex-wrap:wrap;gap:4px 6px;border:0;padding:4px 0}#fvcl .fvcrow.h span:not(.st){display:none}#fvcl .st{border:1px solid #d5c8f0;border-radius:999px;padding:3px 9px;background:#fff}#fvcl .st.on{background:#efe8fb}#fvcl .st:last-of-type{display:none}}"
          "#fvcd{display:none;position:absolute;left:0;top:calc(100% + 3px);z-index:50;width:100%;max-height:280px;overflow:auto;background:#fff;color:#222;border:1px solid #c9b8ec;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);font-size:14px}#fvcd a{display:block;padding:7px 12px;cursor:pointer;line-height:1.35}#fvcd a.on,#fvcd a:hover{background:#efe8fb}#fvcd a.pk{color:#999}#fvcd i{display:block;padding:10px 12px;color:#777;font-style:normal}"
          "#fvcl{overflow-x:auto;-webkit-overflow-scrolling:touch}.fvcalc{overflow:hidden}.dvs,td.dvx{font-weight:700;white-space:nowrap}.dvs small,td.dvx small{display:block;font-weight:400;font-size:11px;color:inherit}.fvcrow{min-width:960px;box-sizing:border-box;font-variant-numeric:tabular-nums;display:grid;grid-template-columns:18px minmax(150px,1.6fr) repeat(8,minmax(80px,1fr)) 26px;gap:6px;align-items:center;background:#fff;border:1px solid #e6def7;border-radius:8px;padding:5px 8px;margin:4px 0}"
          ".fvcrow.h{background:none;border:none;font-size:11.5px;color:#777;padding:0 8px}@media(max-width:700px){#cl,#fvcl{overflow:visible}.crow,.fvcrow{min-width:0;grid-template-columns:repeat(3,1fr);row-gap:2px;border-left:5px solid var(--sw,#ccc)}.crow.h,.fvcrow.h{display:none}.crow .sw,.fvcrow .sw{display:none}.crow>span:nth-child(2),.fvcrow>span:nth-child(2){grid-column:1/3}.crow>.x,.fvcrow>.x{grid-column:3;grid-row:1;justify-self:end}.crow>span[data-l]::before,.fvcrow>span[data-l]::before{content:attr(data-l);display:block;font-size:10.5px;color:#888;font-weight:400}}.fvcrow b{font-size:15px}.fvcrow .sw{width:14px;height:14px;border-radius:3px}"
          ".fvcrow .x{border:none;background:#f3f0fa;color:#6a3fb5;border-radius:6px;cursor:pointer;font-weight:800}.fvbtn{border:1.5px solid #6a3fb5;background:#6a3fb5;color:#fff;border-radius:999px;padding:3px 12px;font-weight:800;cursor:pointer}"
          ".fvtp{position:absolute;pointer-events:none;background:rgba(30,30,30,.92);color:#fff;font-size:12px;padding:5px 8px;border-radius:6px;display:none;white-space:nowrap;line-height:1.5}"
          ".fvwrap{overflow:auto;max-height:78vh}#fvt{border-collapse:collapse;font-size:13px;width:100%;min-width:1270px}"
          "#fvt td.fvsl{display:inline-block;margin-top:2px;padding:0 8px;border:1px solid #1a5fb4;border-radius:999px;color:#1a5fb4!important;font-size:12px;font-weight:700;text-decoration:none;white-space:nowrap}.fvnm{max-width:190px;min-width:112px;white-space:normal!important;line-height:1.3}#fvt td.fvnm b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}#fvt td.fvnm small{display:block}"
          "#fvt tr.fvm{cursor:pointer}#fvt tr.fvm:hover td{background:#faf7ff}#fvt tr.fvm.op td{background:#f4efff}#fvt td.fvar{color:#6a3fb5;font-weight:900;width:18px}#fvt tr.op td.fvar{transform:rotate(180deg)}"
          "#fvt tr.fvd>td{background:#fbf9ff!important;white-space:normal!important;text-align:left!important;padding:8px 12px;position:static!important}"
          ".fvdg{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px 14px;position:sticky;left:12px;max-width:min(1100px,calc(100vw - 70px))}@media(max-width:700px){.fvdg{grid-template-columns:1fr 1fr}}.fvdi{font-size:12.5px;line-height:1.45}.fvdi>span{display:block;color:#888;font-size:11px}.fvdi>b{font-weight:600;color:#222}"
          ".fvk{margin:0 0 6px;max-width:min(1000px,calc(100vw - 70px));position:sticky;left:12px}.fvlk{margin:0 0 8px;display:flex;gap:6px;flex-wrap:wrap;position:sticky;left:12px}.fvlk a{border:1.5px solid #1a5fb4;color:#1a5fb4!important;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;text-decoration:none;background:#fff}"
          ".fvok,.fvwarn{font-size:12px;font-weight:800;margin-top:2px;white-space:nowrap}.fvok{color:#0a7d32!important}.fvwarn{color:#b35300!important}.fvy{font-size:11.5px;color:#555;margin-top:3px;white-space:nowrap}.fvy span{display:inline-block;padding:0 6px;border-radius:999px;font-weight:800;font-size:11.5px}"
          "#fvt th,#fvt td{border-bottom:1px solid #eee;padding:6px 7px;text-align:right!important;white-space:nowrap;vertical-align:middle}"
          "#fvt th{background:#f4f1fa;color:#4b2a8a;cursor:pointer;user-select:none;vertical-align:bottom;position:sticky;top:0;z-index:1}#fvt th.gp{background:#ece5f8}#fvt th i{font-style:normal;color:#aaa;margin-left:2px}"
          "#fvt .l{text-align:left!important}#fvt small{font-size:11px;color:#777}.fvmut{color:#999!important;font-size:10.5px!important}"
          "#fvt tr.fvm td:first-child,#fvt th:first-child{position:sticky;left:0;background:#fff;z-index:1}#fvt th:first-child{z-index:2;background:#f4f1fa}"
          ".fvtg{display:inline-block;padding:0 6px;border-radius:5px;font-size:10.5px;background:#f0f0f3;color:#555}.fvtg.tm{background:#e6efff;color:#1a5fb4}.fvtg.th{background:#fff0e0;color:#b35300}.fvtg.ta{background:#f1e8ff;color:#6a3fb5}.fvtg.to{background:#eef6ee;color:#2e7d32}.fvtg.tf{background:#fdeef3;color:#a3335a}"
          ".fvlv{display:inline-block;padding:2px 10px;border-radius:999px;font-weight:900;font-size:13px}.fvg{animation:fvg 1.5s ease-in-out infinite}@keyframes fvg{50%{box-shadow:0 0 0 5px rgba(10,125,50,.25)}}"
          "#fvt td.fvcur{outline:2px solid #6a3fb5;outline-offset:-3px;font-weight:800;background:#f7f3ff}"
          ".fvdv i{font-style:normal;display:inline-block;min-width:32px;text-align:right;color:#555}.fvdv i:last-child{color:#000;font-weight:800}.fvfq{display:inline-block;padding:0 8px;border-radius:999px;background:#eef0f3;font-weight:700}"
          ".fvhcell{white-space:normal!important;min-width:320px;max-width:360px}.fvhcs{display:flex;flex-wrap:wrap;gap:3px}.fvhc{display:inline-block;background:#f3f4f6;border-radius:6px;padding:1px 6px;font-size:11.5px;color:#333}.fvhc b{color:#6a3fb5}"
          "#fvt details summary{cursor:pointer;font-size:11.5px;color:#1a5fb4;margin-top:3px}.fvhl{margin:4px 0;padding-left:22px;max-height:220px;overflow:auto;font-size:12px;max-width:310px;text-align:left}.fvhl a{color:#222;text-decoration:none}.fvhl b{float:right;color:#6a3fb5;font-weight:600;margin-left:6px}.fvmdj{font-size:11.5px;color:#1a5fb4}")


# ---------------- 示意資料(只看版面用) ----------------
def demo(taiex=None, n_each=100):
    rng = np.random.default_rng(7)
    end = pd.Timestamp("2026-12-18")
    days = pd.bdate_range(end - pd.DateOffset(years=12), end)
    if taiex is None:
        taiex = pd.Series(np.exp(np.cumsum(rng.normal(0.0004, 0.011, len(days)))) * 8000, index=days)
    taiex = taiex[taiex.index >= days[0]]; days = taiex.index
    glob = pd.Series(np.exp(np.cumsum(rng.normal(0.0003, 0.009, len(days)))) * 300, index=days)
    bond = pd.Series(np.exp(np.cumsum(rng.normal(0.00012, 0.003, len(days)))) * 100, index=days)
    bench = {"加權指數": taiex, "MSCI 全球(示意)": glob, "全球債券(示意)": bond}
    AREA = {"國家型": ["台灣", "美國", "日本", "印度", "中國", "越南", "韓國", "德國"], "區域型": ["亞洲", "歐洲", "新興市場", "拉丁美洲", "東協"], "全球型": ["全球"]}
    TYP = {"科技型": ["科技", "半導體", "AI", "雲端", "電動車"], "非科技型": ["高股息", "價值", "中小型", "金融", "醫療", "消費", "基礎建設"], "債券型": ["公債", "投資級債", "非投等債", "新興債"]}
    items, k = [], 0
    for kind in ("ETF", "基金"):
        for _ in range(n_each):
            k += 1
            typ = rng.choice(list(TYP), p=[0.35, 0.4, 0.25]); geo = rng.choice(list(AREA), p=[0.6, 0.25, 0.15])
            area = str(rng.choice(AREA[geo])); sub = str(rng.choice(TYP[typ]))
            act = "主動" if rng.random() < (0.25 if kind == "ETF" else 0.85) else "被動"
            loc = ("境內" if area == "台灣" else "境外") if kind == "ETF" else ("境內" if rng.random() < 0.5 else "境外")
            bm = "全球債券(示意)" if typ == "債券型" else "加權指數" if area == "台灣" else "MSCI 全球(示意)"
            b = bench[bm].pct_change().fillna(0).to_numpy()
            yrs = int(rng.choice([1, 2, 3, 4, 6, 8, 11, 12]))
            beta = rng.uniform(0.6, 1.4) if typ == "科技型" else rng.uniform(0.4, 1.1) if typ == "非科技型" else rng.uniform(0.5, 1.2)
            noise = rng.normal(0, 0.003 if typ == "債券型" else 0.006, len(days))
            r = rng.normal(0.00003, 0.00015) + beta * b + noise
            sr = pd.Series(np.exp(np.cumsum(r)) * 10, index=days)
            sr = sr[sr.index >= end - pd.DateOffset(years=yrs)]
            sr = sr / sr.iloc[0] * (20 if kind == "ETF" else 10)
            code = f"00{800 + k}" if kind == "ETF" else f"F{k:03d}"
            items.append(dict(code=code, name=f"{area}{sub}{'主動' if act == '主動' and kind == 'ETF' else ''}{'ETF' if kind == 'ETF' else '基金'}(示意{k})",
                              kind=kind, act=act, loc=loc, bm=bm, typ=str(typ), geo=str(geo), area=area, nav=sr))
    return analyse(items, bench)


# ---------------- HTML ----------------
CSS = """
.fdb{border:2px solid #7b3fb0;border-radius:8px;padding:6px 10px;background:var(--card);font-size:13px;margin-top:10px}
.fdh{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px}
.fdh b.t{font-size:15px}
.fdtab,.fdf,.fdw{display:inline-flex;border:1px solid #7b3fb0;border-radius:6px;overflow:hidden}
.fdtab button,.fdf button,.fdw button{border:0;background:var(--bg);color:var(--fg);padding:3px 10px;font-size:13px;cursor:pointer}
.fdf button,.fdw button{padding:2px 8px;font-size:12px}
.fdtab button.on,.fdf button.on,.fdw button.on{background:#7b3fb0;color:#fff;font-weight:700}
.fdsc{overflow:auto;max-height:640px;margin-top:6px;border:1px solid var(--line);border-radius:6px;background:var(--bg)}
.fdt{border-collapse:collapse;width:100%;white-space:nowrap;font-variant-numeric:tabular-nums;font-size:12.5px}
.fdt th,.fdt td{padding:4px 6px;text-align:right;border-bottom:1px solid var(--line)}
.fdt th{background:#f1ebf7;position:sticky;top:0;z-index:2;cursor:pointer;font-weight:700;user-select:none}
.fdt th.sep,.fdt td.sep{border-left:2px solid #c9b3e0}
.fdt td:first-child,.fdt th:first-child{position:sticky;left:0;background:var(--bg);z-index:1;width:22px;min-width:22px;max-width:22px;padding:4px 2px;text-align:center}
.fdt td:nth-child(2),.fdt th:nth-child(2){text-align:left;position:sticky;left:26px;background:var(--bg);z-index:1;max-width:210px;overflow:hidden;text-overflow:ellipsis}
.fdt th:first-child,.fdt th:nth-child(2){background:#f1ebf7;z-index:3}
.fdt tr.r:hover td{background:#faf5ff;cursor:pointer}
.fdt td small{color:var(--mut);display:block;font-size:10.5px}
.fdt .tg{display:inline-block;font-size:10px;padding:0 4px;border-radius:3px;margin-left:3px;vertical-align:1px}
.fdt .tg.a{background:#fde2e1;color:#c0392b}.fdt .tg.p{background:#e3effa;color:#1a5fb4}
.fdt .tg.i{background:#e6f4ea;color:#2e7d32}.fdt .tg.o{background:#fff3d6;color:#9a6700}
.fdt .tg.lv{background:#c0392b;color:#fff;font-weight:700}.fdt .tg.iv{background:#2e7d32;color:#fff;font-weight:700}
.fdt .tg.t1{background:#ede4fb;color:#6a2fb0}.fdt .tg.t2{background:#eef0f2;color:#555}.fdt .tg.t3{background:#e0f4f4;color:#127a7a}.fdt .tg.g{background:#f3f3f3;color:#666}
.fdt td.dvd{font-weight:700;color:#1a5fb4}.fdt td.dvo{color:#8e44ad}.fdt td.dvw{color:#9a6700}.fdt td.dvn{color:#999}
.fdt .u{color:#d9534f}.fdt .d{color:#2e9e5b}.fdt .na{color:#bbb}
.fdr{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:6px;font-size:12.5px;background:#f6f1fb;border-radius:6px;padding:4px 8px}
.fdr input{font-size:12.5px;padding:1px 4px;border:1px solid #c9b3e0;border-radius:4px;background:var(--bg);color:var(--fg)}
.fdx{margin-top:4px;font-size:12px;color:var(--mut);background:#fbf8ff;border-left:3px solid #c9b3e0;border-radius:4px;padding:3px 8px;line-height:1.6}
.fdx span{display:inline-block;margin-left:10px}@media(max-width:700px){.fdh{position:relative}.fdh>b.t{min-height:36px;line-height:36px;width:100%}.fdbig .fdh .xx{position:absolute;right:0;top:0;min-width:44px;min-height:36px}}.fdx b{color:var(--fg)}
.fdi{position:relative;display:inline-flex;align-items:center;gap:2px}.fdi input{cursor:pointer}
.fdcal{position:absolute;z-index:995;background:var(--bg);border:1px solid #c9b3e0;border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.2);padding:8px;width:262px;font-size:13px}
.fdcal .ch{display:flex;gap:3px;align-items:center;margin-bottom:6px}.fdcal .ch button{border:1px solid #c9b3e0;background:var(--bg);color:#7b3fb0;border-radius:4px;padding:1px 6px;cursor:pointer}
.fdcal select{font-size:13px;border:1px solid #c9b3e0;border-radius:4px;padding:1px 2px;background:var(--bg);color:var(--fg)}
.fdcal .cg{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}.fdcal .cg b{font-size:11px;color:var(--mut);font-weight:600}
.fdcal .cg a{padding:4px 0;border-radius:4px;cursor:pointer}.fdcal .cg a:hover{background:#f1ebf7}.fdcal .cg a.we{color:#c0392b}
.fdcal .cg a.td{outline:1px solid #7b3fb0}.fdcal .cg a.on{background:#7b3fb0;color:#fff;font-weight:700}
.fdcal .cf{display:flex;justify-content:space-between;margin-top:6px;font-size:12px}.fdcal .cf a{color:#7b3fb0;cursor:pointer}
.fdr .fdi input{width:88px;font-variant-numeric:tabular-nums}.fdr button.pk{border:0;background:none;padding:0 2px;font-size:14px}
.fdr button{border:1px solid #7b3fb0;background:var(--bg);color:#7b3fb0;border-radius:4px;padding:1px 8px;font-size:12px;cursor:pointer}
.fdr button.go{background:#7b3fb0;color:#fff;font-weight:700}
.fdt th.cus,.fdt td.cus{background:#fbf6ff}.fdt td.b{font-weight:800}.fdt th small{display:block;font-weight:400;font-size:10px;color:var(--mut)}
.fdn{color:var(--mut);font-size:11.5px;margin-top:4px}
.fdbig{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;z-index:990;align-items:flex-start;justify-content:center;padding:2vh 0;overflow:auto}
.fdbig.on{display:flex}
.fdbig .fdb{width:min(1900px,98vw);box-sizing:border-box;margin:0;box-shadow:0 8px 30px rgba(0,0,0,.3)}
.fdbig .fdsc{max-height:calc(96vh - 190px)}
.fdbig .xx{margin-left:8px;border:1px solid #1a5fb4;background:var(--bg);color:#1a5fb4;border-radius:6px;padding:2px 10px;font-size:15px;cursor:pointer}
.fdm{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;z-index:1000;align-items:center;justify-content:center}
.fdm.on{display:flex}
.fdmb{background:var(--bg);border-radius:10px;padding:12px 14px;width:min(1000px,96vw);max-height:96vh;overflow:auto;box-shadow:0 8px 30px rgba(0,0,0,.3)}
.fdmh{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.fdmh .x{margin-left:auto;border:1px solid #1a5fb4;background:var(--bg);color:#1a5fb4;border-radius:6px;padding:2px 10px;font-size:15px;cursor:pointer}
.fdms{display:grid;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));gap:6px;margin:8px 0}
.fdms div{background:var(--card);border-radius:6px;padding:4px 8px;font-size:12px;color:var(--mut)}
.fdms b{display:block;font-size:15px;color:var(--fg)}
.fdmst{position:sticky;top:-12px;z-index:3;background:var(--bg);margin:-12px -14px 0;padding:8px 14px;border-bottom:1px solid #eee}.fdmst .x{min-height:38px}.fdmnv{display:inline-flex;align-items:center;gap:8px}.fdmnv button{border:1.5px solid #7b3fb0;background:var(--bg);color:#7b3fb0;border-radius:999px;padding:4px 12px;min-height:38px;font:inherit;font-size:13px;font-weight:700;cursor:pointer}.fdmnv button:disabled,#fdmm button:disabled{opacity:.35;cursor:default}
#fdmx .fvlk,#fdmx .fvdg{position:static;max-width:none}#fdmx .fvdi>b{color:var(--fg);font-size:13.5px}#fdmx .fvdi small{font-weight:400;color:var(--mut)}
.fdsvg{width:100%;height:auto;display:block}
"""

JS = r"""
(function(){
var D=window.FD_DATA||[],DEF={kind:'ETF',lev:'不含',act:'全部',loc:'全部',typ:'全部',geo:'全部',w:'3年',sort:5,dir:-1,rs:'',re:'',q:''},st=JSON.parse(JSON.stringify(DEF));
var CHL=0;function loadCh(cb){if(D.every(function(r){return r.ch}))return cb();var m=document.getElementById('fdrmsg');if(m)m.textContent='讀取走勢資料中…';
 if(CHL)return;CHL=1;fetch((window.FD_CH_URL||'funds_ch.json')).then(function(x){return x.json()}).then(function(j){
  D.forEach(function(r){if(!j.t){r.ch=j[r.code]||null;return}var a=j.s[r.code];if(!a){r.ch=null;return}var i0=a[0],v=a[1],t=j.t.slice(i0,i0+v.length),bb=j.b[r.bm],b=null;
   if(bb)b=t.map(function(_,k){var q=i0+k-bb[0];return q>=0&&q<bb[1].length?bb[1][q]:null});r.ch={t:t,v:v,b:b,p:j.p&&j.p[r.code]||null};
   var c2=j.ds&&j.ds[r.code];if(c2){var d0=c2[0],dv=c2[1],dt=j.dt.slice(d0,d0+dv.length),db=j.db[r.bm],dbv=null;if(db)dbv=dt.map(function(_,k){var q=d0+k-db[0];return q>=0&&q<db[1].length?db[1][q]:null});r.dd={t:dt,v:dv,b:dbv}}});CHL=0;if(m)m.textContent='';cb()}).catch(function(){CHL=0;if(m)m.textContent='走勢資料讀取失敗,請重新整理'})}
function ds(x){return (x||'').replace(/-/g,'/')}
function pd_(x){var m=(x||'').trim().match(/^(\d{4})[\/\-.](\d{1,2})[\/\-.](\d{1,2})$/);if(!m)return '';return m[1]+'-'+('0'+m[2]).slice(-2)+'-'+('0'+m[3]).slice(-2)}
function idx(t,d){var k=-1;for(var i=0;i<t.length;i++){if(t[i]<=d)k=i;else break}return k}
function src(r){return r.dd&&st.rs>=r.dd.t[0]?r.dd:r.ch}
function rr(r){if(!st.rs||!st.re||!r.ch)return null;if(st.rs<r.ch.t[0])return null;var c=src(r),t=c.t,a=idx(t,st.rs),b=idx(t,st.re);if(a<0||b<=a)return null;return c.v[b]/c.v[a]-1}
function rb(r){if(!st.rs||!st.re||!r.ch)return null;var c=src(r);if(!c.b)return null;var t=c.t,a=idx(t,st.rs),b=idx(t,st.re);if(a<0||b<=a||!c.b[a]||c.b[b]==null)return null;return c.b[b]/c.b[a]-1}
var P=['漲跌','1月','3月','6月','9月','1年','2年','3年','5年','10年','成立'];
function pc(v,c){if(v==null||v!==v)return "<td class='na"+(c||'')+"'>—</td>";return "<td class='"+(v>0?'u':v<0?'d':'')+(c||'')+"'>"+(v>0?'+':'')+(v*100).toFixed(1)+"%</td>"}
var FVN=[['很便宜','#0a7d32','#fff'],['便宜','#d9f2df','#0a6b2c'],['合理','#eef0f3','#555'],['偏高','#fff0dd','#b35300'],['非常高','#ffd9b3','#a04500']];function fvl(r){var f=r.fv;if(!f||f.lv==null||!f.P)return "<td class=na style='text-align:center' title='"+((f&&f.meth)||'資料不足 2 年')+"'>—</td>";var n=FVN[f.lv],P=f.P,dg=P[2]<100?2:1;return "<td style='text-align:center;white-space:nowrap' title='很便宜 "+(P[0]==null?'—':P[0].toFixed(dg))+"・便宜 "+(P[1]==null?'—':P[1].toFixed(dg))+"・合理 "+P[2].toFixed(dg)+"・偏高 "+(P[3]==null?'—':P[3].toFixed(dg))+"・非常高 "+(P[4]==null?'—':P[4].toFixed(dg))+"'><span style='display:inline-block;padding:0 8px;border-radius:999px;font-weight:800;font-size:12px;background:"+n[1]+";color:"+n[2]+"'>"+n[0]+"</span><small style='display:block;font-size:10px;color:var(--mut);margin:0'>合理 "+P[2].toFixed(dg)+"</small></td>"}function nm(v,dg){return v==null?"<td class=na>—</td>":"<td>"+v.toFixed(dg)+"</td>"}
function nq(x){return String(x||'').toLowerCase().replace(/臺/g,'台')}
function hit(r,w){var t=r._t||(r._t=nq([r.code,r.name,r.kind,r.act,r.loc,r.typ,r.geo,r.area,r.lev,r.dv&&r.dv.s=='n'?'不配息':''].join(' ')));return w.every(function(x){return t.indexOf(x)>=0})}
function rows(){var w=nq(st.q).split(/\s+/).filter(Boolean);if(w.length)return D.filter(function(r){return hit(r,w)});
 return D.filter(function(r){return r.kind==st.kind&&(st.act=='全部'||r.act==st.act)&&(st.loc=='全部'||r.loc==st.loc)&&(st.typ=='全部'||r.typ==st.typ)&&(st.geo=='全部'||r.geo==st.geo)&&(st.lev=='含'||(st.lev=='只看'?!!r.lev:!r.lev))})}
function an(r,n){var v=r.r[{1:5,3:7,5:8}[n]];return v==null?null:Math.pow(1+v,1/n)-1}
function ad(r){var a=r.a;return a.p?'自 '+ds(a.d).slice(0,7):a.y<1?'未滿 1 年':''}
function at(r){var a=r.a;return "title='"+(a.p?'成立 '+ds(r.since)+',價格資料從 '+ds(a.d)+' 才有,從那天算起':'從 '+ds(a.d)+' 算起')+"・"+a.y.toFixed(1)+' 年・累積 '+(a.t>0?'+':'')+(a.t*100).toFixed(1)+'%'+(a.y<1?'・未滿 1 年,年化是把短期漲跌放大換算,不能當真;排序時排在滿 1 年的後面':'')+"'"}
function sc(r,v,c){if(!r.a)return pc(null,c);var n=ad(r);return "<td "+at(r)+" class='"+(v>0?'u':v<0?'d':'')+(c||'')+"'"+(r.a.y<1?" style='opacity:.6'":'')+">"+(v>0?'+':'')+(v*100).toFixed(1)+"%"+(n?"<small>"+n+"</small>":'')+"</td>"}
var TD=(function(){var d=new Date(Date.now()+288e5);return d.toISOString().slice(0,10)})();
function dv(r,k){var v=r.dv;if(!v||!v.e)return null;var z=v.e.filter(function(x){return x[k]&&x[k]>=TD}).sort(function(a,b){return a[k]<b[k]?-1:1})[0];return z||null}
function dva(z,t){return z&&z[2]?(t||'')+'每股 '+parseFloat(z[2].toFixed(z[2]<.1?4:3))+' 元':t?'':'金額待公告'}
function dvl(v,z){var l=(v.e||[]).filter(function(x){return x[2]&&x[0]<z[0]}).pop();return l?"<small>"+dva(l,'上次 ')+"</small>":''}
function dvp(r){var z=dv(r,0)?null:dv(r,1);return z&&z[0]<TD?z:null}
function dvc(r,k,c){var v=r.dv||{s:'u'},z=dv(r,k),T={n:[v.p?'不配息':'近2年沒配','近 2 年都沒有配息紀錄(多半是不配息的商品,但也可能是條件沒到,以基金公司公告為準)'],x:['尚未配過','上市未滿 1 年,還沒有配息紀錄'],u:['—',r.kind=='基金'?'基金的除息日由基金公司各自公告,這裡沒有資料':'抓不到資料']}[v.s];
 if(r.kind=='基金'&&v.s=='n')T[1]='名稱是累積型/不配息級別';else if(v.p)T[1]='基金公司明定收益不分配,股利留在基金裡再投入';
 if(T)return "<td class='dvn"+(c||'')+"' title='"+T[1]+"'>"+T[0]+"</td>";
 var p=dvp(r);if(k==0&&p)return "<td class='dvd dvo"+(c||'')+"' title='"+ds(p[0])+' 已經除息,'+ds(p[1])+" 入帳;入帳過了、下一次還沒公告就變成待公告'>"+ds(p[0])+"<small>已除息</small><small>"+(p[2]?dva(p):'')+"</small></td>";
 if(!z){var l=(v.e||[]).filter(function(x){return x[k]}).pop();return "<td class='dvw"+(c||'')+"' title='"+(l?'上一次:'+ds(l[k])+',已經過了;':'')+"下一次還沒公告'>待公告"+(k==0&&l&&l[2]?"<small>"+dva(l,'上次 ')+"</small>":'')+"</td>"}
 var n=Math.round((Date.parse(z[k])-Date.parse(TD))/864e5),o=k==1&&!p&&(!dv(r,0)||dv(r,0)[0]!=z[0]);
 return "<td class='dvd"+(c||'')+"' title='"+(k==0?'除息日 '+ds(z[0])+(z[1]?',入帳 '+ds(z[1]):',入帳日還沒公告')+'。要在除息日前一個交易日(含)以前買進才領得到':'除息日 '+ds(z[0])+' 那次的錢,'+ds(z[1])+' 入帳')+"'>"+ds(z[k])+"<small>"+(o?z[0].slice(5).replace('-','/')+' 除息':n==0?'今天':n+' 天後')+"</small>"+(k==0||o&&z[2]?"<small>"+dva(z)+"</small>":'')+(k==0&&!z[2]?dvl(v,z):'')+"</td>"}
function key(r,i){var v=key0(r,i);return v!==v?null:v}
function key0(r,i){if(i==96||i==97){var z=dv(r,i-96),p=i==96?dvp(r):null;return z?Date.parse(z[i-96]):p?1e14-Date.parse(p[0]):null}if(i==98){var f=r.fv;if(!f||f.lv==null||!f.P||!f.P[2])return null;return (4-f.lv)+(1-f.px/f.P[2])*0.1}if(i==99)return rr(r);if(i==21)return r.a?r.a.v:null;if(i>21)return an(r,[1,3,5][i-22]);if(i==10&&r.r[10]==null)return r.a?r.a.t:null;if(i<11)return r.r[i];var s=r.st[st.w];if(!s)return null;return [s.ann,s.sd,s.lo,s.beta,s.sharpe,s.sortino][i-11]}
function draw(){
 var qi=document.getElementById('fdq');if(qi&&document.activeElement!==qi)qi.value=st.q;var qn=document.getElementById('fdqn');if(qn)qn.textContent=st.q?'ETF、基金一起找,不受上面篩選影響':'';
 var lv=document.getElementById('fdv');if(lv)lv.style.display=st.kind=='ETF'?'':'none';
 var R=rows().slice();var i=st.sort;R.sort(function(a,b){var x=key(a,i),y=key(b,i);if(x==null)return y==null?0:1;if(y==null)return -1;if(i==21){var p=a.a.y<1,q=b.a.y<1;if(p!=q)return p?1:-1}return (x-y)*st.dir});
 var cus=!!(st.rs&&st.re);
 var h="<table class=fdt><tr><th data-i=-1 style='width:22px'>#</th><th data-i=-1>名稱</th><th data-i=98 title='估值燈(年線乖離法):週收盤距 48 週均線的乖離,對比自己近 5 年平均 ± 1σ / 2σ。點表頭便宜的排前面;詳細看「💰 估值・股息・存股」'>估值燈"+(st.sort==98?(st.dir<0?' ▼':' ▲'):'')+"</th>"+[['除權息日','藍色 = 下一次除息日;紫色 = 已經除息、錢還沒入帳;入帳過了就顯示待公告。點表頭,最近要除息的排前面'],['入帳日期','下一次配息入帳日(收益分配發放日)。除息日過了、錢還沒入帳的也會顯示']].map(function(q,k){return "<th data-i="+(96+k)+" title='"+q[1]+"'>"+q[0]+(st.sort==96+k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')+(cus?"<th data-i=99 class=cus>自選區間"+(st.sort==99?(st.dir<0?' ▼':' ▲'):'')+"<small>"+ds(st.rs)+"~"+ds(st.re)+"</small></th><th data-i=-1 class=cus title='超額 = 本檔自選區間報酬 − 同期比較基準報酬。比較基準:投資台股 → 加權指數;海外股票 → MSCI 全球(ACWI);債券型 → 美國綜合債券(AGG)。正數 = 贏基準'>超額<small>vs 基準 ⓘ</small></th>":"")+P.map(function(p,k){return "<th data-i="+k+(k==0||k==5?" class=sep":"")+">"+p+(st.sort==k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')
  +["成立迄今","1年","3年","5年"].map(function(p,k){return "<th data-i="+(21+k)+(k==0?" class=sep":"")+" title='含息年化報酬:換算成平均每年賺多少"+(k==1?"(1 年的年化就是近 1 年報酬)":"")+"'>"+p+(st.sort==21+k?(st.dir<0?' ▼':' ▲'):'')+"<small>含息年化</small></th>"}).join('')
  +["標準差","±1σ 區間","β","夏普","Sortino"].map(function(p,k){return "<th data-i="+(12+k)+(k==0?" class=sep":"")+(k==4?" title='每承擔一分下跌風險賺多少,越高越好(夏普連上漲的波動也算風險,Sortino 只算下跌)'":"")+">"+p+(st.sort==12+k?(st.dir<0?' ▼':' ▲'):'')+"<small>"+st.w+"</small></th>"}).join('')+"</tr>";
 R.forEach(function(r,ix){var s=r.st[st.w],q=cus?rr(r):null,qb=cus?rb(r):null;
  h+="<tr class=r data-c='"+r.code+"'><td style='color:var(--mut);text-align:center'>"+(key(r,st.sort)==null?'':ix+1)+"</td><td title='"+r.name+(r.ncls?"(共 "+r.ncls+" 個級別,顯示歷史最長的一個)":"")+(r.since_note?"・"+r.since_note:"")+"'>"+(window.ZWB?ZWB(r.code)+' ':'')+r.name+"<small>"+r.code+(r.dv&&r.dv.s=='n'?"<span class='tg' style='background:#e3f2e8;color:#14663a;font-weight:800'>"+(r.dv.p?'不配息':'近2年沒配')+"</span>":"")+"<span class='tg "+(r.act=='主動'?'a':'p')+"'>"+r.act+"</span><span class='tg "+(r.loc=='境內'?'i':'o')+"'>"+r.loc+"</span>"+(r.lev?"<span class='tg "+(r.lev=='槓桿'?'lv':'iv')+"'>"+r.lev+"</span>":"")+(r.typ?"<span class='tg t"+({'科技型':'1','非科技型':'2','債券型':'3'}[r.typ]||'')+"'>"+r.typ.replace('型','')+"</span>":"")+(r.area?"<span class='tg g'>"+r.area+"</span>":"")+"</small></td>"
   +fvl(r)+dvc(r,0)+dvc(r,1)
   +(cus?(q==null?"<td class='na cus'>"+(r.ch&&st.rs<r.ch.t[0]?'未成立':'—')+"</td><td class=na>—</td>":pc(q,' cus b')+pc(qb==null?null:q-qb,' cus')):'')
   +r.r.map(function(v,k){return k==0?pc(v,' sep').replace('>+','>▲').replace('>-','>▼').replace('</td>','<small>'+(r.d||'').slice(5).replace('-','/')+'</small></td>'):k==10&&v==null?sc(r,r.a?r.a.t:null):pc(v,k==0||k==5?' sep':'')}).join('')
   +sc(r,r.a?r.a.v:null,' sep')+pc(an(r,1))+pc(an(r,3))+pc(an(r,5))
   +(s?"<td class=sep>"+(s.sd*100).toFixed(1)+"%</td><td>"+(s.lo>0?'+':'')+(s.lo*100).toFixed(1)+"% ~ "+(s.hi>0?'+':'')+(s.hi*100).toFixed(1)+"%</td>"+nm(s.beta,2)+nm(s.sharpe,2)+nm(s.sortino,2)
      :"<td class='na sep'>—</td><td class=na>成立未滿 "+st.w+"</td><td class=na>—</td><td class=na>—</td><td class=na>—</td>")+"</tr>"});
 if(!R.length)h+="<tr><td colspan=30 style='text-align:center;color:var(--mut);padding:18px'>"+(st.q?"找不到「"+st.q.replace(/[&<>"']/g,'')+"」。這裡有全部掛牌的 ETF 和前 100 檔基金,試試代號或短一點的關鍵字":"這個分類目前沒有標的")+"</td></tr>";
 document.getElementById('fdtb').innerHTML=h+"</table>";
 document.getElementById('fdcnt').textContent=(st.q?"找到 ":"")+R.length+" 檔";
}
function bind(sel,k){document.querySelectorAll(sel+' button').forEach(function(b){b.onclick=function(){st[k]=b.dataset.v;document.querySelectorAll(sel+' button').forEach(function(x){x.classList.toggle('on',x==b)});draw()}})}
function setR(a,b){st.rs=a;st.re=b;document.getElementById('fdrs').value=ds(a);document.getElementById('fdre').value=ds(b);if(a&&b){st.sort=99;st.dir=-1;loadCh(draw);return}else if(st.sort==99){st.sort=5;st.dir=-1}draw()}
var lastD=D.reduce(function(m,r){return r.d>m?r.d:m},'');document.getElementById('fdre').value=ds(lastD);
document.getElementById('fdrgo').onclick=function(){var a=pd_(document.getElementById('fdrs').value),b=pd_(document.getElementById('fdre').value);if(!a||!b||a>=b){document.getElementById('fdrmsg').textContent='請輸入起訖日,格式 2026/12/21(起日要早於訖日)';return}document.getElementById('fdrmsg').textContent='';setR(a,b)};
document.getElementById('fdrclr').onclick=function(){setR('','');document.getElementById('fdre').value=ds(lastD)};
document.querySelectorAll('#fdrq button').forEach(function(b){b.onclick=function(){var e=new Date(lastD),s=new Date(lastD),v=b.dataset.v;
 if(v=='ytd')s=new Date(e.getFullYear(),0,1);else s.setMonth(s.getMonth()-(+v));
 var f=function(d){return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2)};setR(f(s),lastD)}});
// ---- 日曆(點輸入框或 🗓 跳出;也可以直接打字)----
var cal=document.createElement('div');cal.className='fdcal';cal.style.display='none';document.getElementById('fdbig').appendChild(cal);var calT=null,calY,calM;
function calOpen(t){calT=t;var v=pd_(t.value)||lastD;calY=+v.slice(0,4);calM=+v.slice(5,7)-1;calDraw();var r=t.getBoundingClientRect(),b=document.getElementById('fdbig').getBoundingClientRect();
 cal.style.left=(r.left-b.left)+'px';cal.style.top=(r.bottom-b.top+document.getElementById('fdbig').scrollTop+4)+'px';cal.style.display=''}
function calClose(){cal.style.display='none';calT=null}
function calDraw(){var sel=pd_(calT.value),f=new Date(calY,calM,1).getDay(),n=new Date(calY,calM+1,0).getDate(),h="<div class=ch><button data-m=-12>«</button><button data-m=-1>‹</button><select class=cy>";
 for(var y=+lastD.slice(0,4);y>=1995;y--)h+="<option"+(y==calY?" selected":"")+">"+y+"</option>";
 h+="</select><select class=cm>"+[1,2,3,4,5,6,7,8,9,10,11,12].map(function(m){return "<option value="+(m-1)+(m-1==calM?" selected":"")+">"+m+" 月</option>"}).join('')+"</select><button data-m=1>›</button><button data-m=12>»</button></div><div class=cg>";
 h+=['日','一','二','三','四','五','六'].map(function(w){return "<b>"+w+"</b>"}).join('');for(var i=0;i<f;i++)h+="<span></span>";
 for(var d=1;d<=n;d++){var iso=calY+'-'+('0'+(calM+1)).slice(-2)+'-'+('0'+d).slice(-2),wd=(f+d-1)%7;h+="<a data-d="+iso+" class='"+(iso==sel?'on ':'')+(iso==lastD?'td ':'')+(wd==0||wd==6?'we':'')+"'>"+d+"</a>"}
 cal.innerHTML=h+"</div><div class=cf><a data-d="+lastD+">最新("+ds(lastD)+")</a><a class=cx>關閉</a></div>"}
cal.addEventListener('click',function(e){e.stopPropagation();var b=e.target.closest('button');if(b){calM+=+b.dataset.m;while(calM<0){calM+=12;calY--}while(calM>11){calM-=12;calY++}calDraw();return}
 var a=e.target.closest('a');if(!a)return;if(a.classList.contains('cx')){calClose();return}calT.value=ds(a.dataset.d);var nx=calT.id=='fdrs'?document.getElementById('fdre'):null;calClose();
 if(nx&&pd_(nx.value)){/* 起日選好 → 接著選訖日 */}});
cal.addEventListener('change',function(e){if(e.target.className=='cy')calY=+e.target.value;if(e.target.className=='cm')calM=+e.target.value;calDraw()});
['fdrs','fdre'].forEach(function(id){var t=document.getElementById(id);
 t.addEventListener('click',function(e){e.stopPropagation();calOpen(t)});
 document.getElementById(id+'b').onclick=function(e){e.stopPropagation();if(calT==t)calClose();else calOpen(t)};
 t.addEventListener('input',function(){var v=pd_(t.value);if(v&&calT==t){calY=+v.slice(0,4);calM=+v.slice(5,7)-1;calDraw()}});
 t.addEventListener('keydown',function(e){if(e.key=='Enter'){calClose();document.getElementById('fdrgo').click()}if(e.key=='Escape'){e.stopPropagation();calClose()}})});
document.getElementById('fdbig').addEventListener('click',function(e){if(calT&&!cal.contains(e.target))calClose()});
document.getElementById('fdreset').onclick=function(){var k=st.kind;st=JSON.parse(JSON.stringify(DEF));st.kind=k;
 [['#fdv','lev'],['#fda','act'],['#fdl','loc'],['#fdy','typ'],['#fdg','geo'],['#fdw','w']].forEach(function(a){document.querySelectorAll(a[0]+' button').forEach(function(x){x.classList.toggle('on',x.dataset.v==st[a[1]])})});
 document.getElementById('fdrs').value='';document.getElementById('fdre').value=ds(lastD);document.getElementById('fdrmsg').textContent='';var sc=document.getElementById('fdtb');if(sc)sc.scrollTop=0;draw()};
(function(){var i=document.getElementById('fdq'),k;if(!i)return;i.addEventListener('input',function(){clearTimeout(k);k=setTimeout(function(){st.q=i.value.trim();draw()},120)});
 i.addEventListener('keydown',function(e){if(e.key=='Escape'&&i.value){e.stopPropagation();i.value='';st.q='';draw()}});
 document.getElementById('fdqx').onclick=function(){i.value='';st.q='';draw();i.focus()}})();
window.FD_OPEN=function(c,L){loadCh(function(){openM(c,L||[c])})};
window.FD_SEARCH=function(q){openB();var b=document.querySelector('#fvview button[data-v=perf]');if(b)b.click();st.q=q;draw()};
bind('#fdk','kind');bind('#fdv','lev');bind('#fda','act');bind('#fdl','loc');bind('#fdy','typ');bind('#fdg','geo');bind('#fdw','w');
document.getElementById('fdtb').addEventListener('click',function(e){var th=e.target.closest('th');if(th){var i=+th.dataset.i;if(i<0)return;if(st.sort==i)st.dir=-st.dir;else{st.sort=i;st.dir=i==96||i==97?1:-1}draw();return}
 var tr=e.target.closest('tr.r');if(tr){var c=tr.dataset.c;var L=[].map.call(document.querySelectorAll('#fdtb tr.r'),function(x){return x.dataset.c});loadCh(function(){openM(c,L)})}});
// ---- 完整資料視窗(排名、估值、打底、自選、搜尋都開這一個):估值帶/淨值/含息報酬 + 全部細項 + 上一檔下一檔 ----
var cur=null,mode='band',rg='5',LS=[];
function $i(x){return document.getElementById(x)}
function bandOk(){return cur.ch&&!cur.lev&&cur.ch.v.length>=151}
function openM(c,L){var r=D.filter(function(r){return r.code==c})[0];if(!r)return;cur=r;if(L)LS=L;if(LS.indexOf(c)<0)LS=[c];$i('fdm').classList.add('on');
 var k=LS.indexOf(c);$i('fdmp').disabled=k<1;$i('fdmn').disabled=k>=LS.length-1;$i('fdmk').textContent=LS.length>1?(k+1)+' / '+LS.length:'';$i('fdmk').parentNode.style.display=LS.length>1?'':'none';
 $i('fdmt').innerHTML="<b style='font-size:17px'>"+cur.name+"</b> "+(window.ZWB?ZWB(cur.code,1):'')+"<br><span style='color:var(--mut);font-size:12.5px'>"+(cur.kind=='ETF'?cur.code+'・':'')+[cur.kind,cur.act,cur.lev||'',cur.loc,'成立 '+ds(cur.since),cur.typ||'',cur.area||'','比較基準 '+cur.bm].filter(Boolean).join('・')+"</span>";
 var w=cur.st[st.w]?st.w:cur.st['3年']?'3年':cur.st['1年']?'1年':st.w,s=cur.st[w],f0=cur.fv,lm=!cur.lev&&f0&&f0.lv!=null?FVN[f0.lv]:null;
 $i('fdms').innerHTML=[[cur.kind=='ETF'?"收盤價":"最新淨值",cur.nav.toFixed(2)+" <small>"+f(cur.r[0])+" "+ds(cur.d).slice(5)+"</small>"],["估值燈",lm?"<span style='background:"+lm[1]+";color:"+lm[2]+";border-radius:999px;padding:0 10px'>"+lm[0]+"</span>":"<small>"+(cur.lev?"槓桿/反向不適用":"資料不足 2 年")+"</small>"],["近 1 年",f(cur.r[5])],["近 3 年年化",f(an(cur,3))],["成立迄今",f(cur.r[10]!=null?cur.r[10]:cur.a?cur.a.t:null)],["成立迄今年化",cur.a?f(cur.a.v)+(ad(cur)?" <small>"+ad(cur)+"</small>":""):"—"],[w+" 標準差",s?(s.sd*100).toFixed(1)+'%':'—'],[w+" ±1σ 區間",s?"<small>"+f(s.lo)+" ~ "+f(s.hi)+"</small>":'—'],[w+" β",s&&s.beta!=null?s.beta.toFixed(2):'—'],[w+" 夏普",s&&s.sharpe!=null?s.sharpe.toFixed(2):'—'],[w+" Sortino",s&&s.sortino!=null?s.sortino.toFixed(2):'—']]
  .map(function(a){return "<div>"+a[0]+"<b>"+a[1]+"</b></div>"}).join('');
 var tp=$i('fvxs'),x=tp&&[].filter.call(tp.content.children,function(e){return e.dataset.c==c})[0],B=$i('fdmx');B.innerHTML='';
 if(x){x=x.cloneNode(true);var g=x.querySelector('.fvdg');if(cur.kind=='ETF'&&cur.dv){[['除權息日',0],['入帳日期',1]].reverse().forEach(function(a){var t=document.createElement('table');t.innerHTML='<tr>'+dvc(cur,a[1],'')+'</tr>';var d=document.createElement('div');d.className='fvdi';d.innerHTML='<span>'+a[0]+'</span><b>'+t.querySelector('td').innerHTML.replace(/<small>/g,' <small>')+'</b>';g.insertBefore(d,g.firstChild)})}B.appendChild(x)}
 var bb=$i('fdmm').querySelector('[data-v=band]');bb.disabled=!bandOk();$i('fdmm').querySelector('[data-v=nav]').textContent=cur.kind=='ETF'?'淨值(市價)':'淨值';
 fitM();$i('fdm').querySelector('.fdmb').scrollTop=0;chart()}
function f(v){return v==null?'—':"<span style='color:"+(v>0?'#d9534f':v<0?'#2e9e5b':'inherit')+"'>"+(v>0?'+':'')+(v*100).toFixed(1)+"%</span>"}
function chart(){
 var ch=cur.ch,md=mode=='band'&&!bandOk()?'nav':mode;[].forEach.call($i('fdmm').children,function(x){x.classList.toggle('on',x.dataset.v==md)});
 if(!ch){$i('fdc').innerHTML="<div style='padding:40px;text-align:center;color:var(--mut)'>這檔沒有走勢資料</div>";return}var n=ch.t.length,k0=0;
 if(rg!='all'){var lim=new Date(ch.t[n-1]);lim.setFullYear(lim.getFullYear()-(+rg));var ls=lim.toISOString().slice(0,10);while(k0<n-1&&ch.t[k0]<ls)k0++}
 var T=ch.t.slice(k0);if(T[T.length-1]>cur.d)T[T.length-1]=cur.d;var V=ch.v.slice(k0),PR=(ch.p||ch.v).slice(k0),B=ch.b?ch.b.slice(k0):null,A,Bb=null,BD=null,BN=['很便宜','便宜','合理','偏高','非常高'],BC=['#0a7d32','#4fae72','#888','#e8963c','#d9480f'];
 if(md=='band'){A=V;var ma=[],dv=[],q=0;ch.v.forEach(function(v,i){q+=v-(i>=48?ch.v[i-48]:0);if(i>=47){ma.push(q/48);dv.push(v/(q/48)-1)}else ma.push(null)});dv=dv.slice(-260);var mu=dv.reduce(function(a,b){return a+b},0)/dv.length,sd=Math.sqrt(dv.reduce(function(a,b){return a+(b-mu)*(b-mu)},0)/(dv.length-1));
  BD=[-2,-1,0,1,2].map(function(k){return ma.slice(k0).map(function(m){return m==null?null:m*(1+mu+k*sd)})})}
 else if(md=='nav')A=PR;else{A=V.map(function(v){return (v/V[0]-1)*100});if(B&&B[0])Bb=B.map(function(v){return v==null?null:(v/B[0]-1)*100})}
 var W=Math.max(330,Math.min(960,$i('fdc').clientWidth||940)),sm=W<620,H=sm?270:340,L=6,Rr=BD?92:58,Tp=12,Bt=24,all=A.slice();if(Bb)all=all.concat(Bb);if(BD)BD.forEach(function(b){all=all.concat(b)});all=all.filter(function(v){return v!=null});
 var lo=Math.min.apply(0,all),hi=Math.max.apply(0,all),pad=(hi-lo)*.05||1;lo-=pad;hi+=pad;if(md!='ret'&&lo<0)lo=0;
 var X=function(i){return L+(W-L-Rr)*i/Math.max(1,T.length-1)},Y=function(v){return Tp+(H-Tp-Bt)*(1-(v-lo)/(hi-lo))},fx=function(v){return md=='ret'?(v>0?'+':'')+v.toFixed(0)+'%':v.toFixed(v<100?1:0)},f2=function(v){return v.toFixed(v<1000?2:0)};
 var g="";for(var j=0;j<=4;j++){var v=lo+(hi-lo)*j/4,y=Y(v);g+="<line x1="+L+" x2="+(W-Rr)+" y1="+y+" y2="+y+" stroke='#e6e6e6'/>"+(BD?"<text x="+(L+2)+" y="+(y-3)+" font-size=10 fill='#999'>"+fx(v)+"</text>":(Math.abs(y-Y(A[A.length-1]))<13?'':"<text x="+(W-Rr+4)+" y="+(y+4)+" font-size=11 fill='#666'>"+fx(v)+"</text>"))}
 if(md=='ret'){var y0=Y(0);g+="<line x1="+L+" x2="+(W-Rr)+" y1="+y0+" y2="+y0+" stroke='#999' stroke-dasharray='4 3'/>"}
 var p=function(arr,c,w,da){var d='',on=false;arr.forEach(function(v,i){if(v==null){on=false;return}d+=(on?'L':'M')+X(i).toFixed(1)+','+Y(v).toFixed(1);on=true});return "<path d='"+d+"' fill=none stroke='"+c+"' stroke-width='"+w+"'"+(da?" stroke-dasharray='"+da+"'":"")+"></path>"};
 if(BD){var ly=[];BD.forEach(function(b,k){g+=p(b,BC[k],k==2?1:1.1,k==2?'':'4 3');var z=b[b.length-1];ly.push([Y(z)+4,k,z])});ly.sort(function(a,b){return b[0]-a[0]});for(j=1;j<ly.length;j++)if(ly[j-1][0]-ly[j][0]<12)ly[j][0]=ly[j-1][0]-12;ly.forEach(function(a){g+="<text x="+(W-Rr+4)+" y="+a[0]+" font-size=11 font-weight=700 fill='"+BC[a[1]]+"'>"+BN[a[1]]+' '+(a[2]<100?a[2].toFixed(2):a[2].toFixed(1))+"</text>"})}
 var N=T.length,xl=[0,Math.floor(N/2),N-1].map(function(i,k){return "<text x="+X(i)+" y="+(H-7)+" font-size=11 fill='#666' text-anchor="+['start','middle','end'][k]+">"+ds(T[i])+"</text>"}).join('');
 var last=A[N-1],c1=md=='band'?'#1a5fb4':'#7b3fb0',yr=(Date.parse(T[N-1])-Date.parse(T[0]))/31557600000,tr=V[N-1]/V[0]-1,br=Bb&&Bb[N-1]!=null?Bb[N-1]/100:null,ps=PR[N-1]/PR[0]-1;
 var cap=md=='band'?"<b style='color:#1a5fb4'>━ 週收盤(含息還原)</b>　虛線 = 估值帶(48 週均線 × 近 5 年乖離 ± 1σ / 2σ)":md=='nav'?"<b style='color:#7b3fb0'>━ "+(cur.kind=='ETF'?'每週收盤市價':'每週淨值')+"</b>　"+(ch.p?'股息沒有加回去,除息那天會往下掉;要看真正賺多少,點「含息報酬」':cur.kind=='ETF'?(cur.dv&&cur.dv.e&&cur.dv.e.length?'(這檔沒有另存的除息前價格,這條是含息還原價)':'這檔沒有配息,和含息走勢一樣'):'基金公司公布的淨值'):"<b style='color:#7b3fb0'>━ 這檔(股息再投入)</b>　<b style='color:#777'>┅ "+cur.bm+"</b>";
 var sum="這段期間 "+ds(T[0])+"～"+ds(T[N-1])+":含息 <b>"+f(tr)+"</b>"+(yr>=1?"(平均每年 "+f(Math.pow(1+tr,1/yr)-1)+")":"")+(ch.p?"・只看市價 "+f(ps):"")+(br!=null?"・"+cur.bm+" "+f(br):"");
 $i('fdc').innerHTML="<div style='font-size:12px;color:var(--mut);line-height:1.5;margin-bottom:3px'>"+cap+"</div><svg class=fdsvg style='touch-action:pan-y;background:#fff;border:1px solid #eee;border-radius:8px' viewBox='0 0 "+W+" "+H+"'>"+g+(Bb?p(Bb,'#888',1.4,'5 3'):'')+p(A,c1,2)
  +"<circle cx="+X(N-1)+" cy="+Y(last)+" r=3.5 fill='"+c1+"'/>"+(BD?'':"<rect x="+(W-Rr+1)+" y="+(Y(last)-8)+" width="+(Rr-2)+" height=16 rx=3 fill='"+c1+"'/><text x="+(W-Rr+4)+" y="+(Y(last)+4)+" font-size=11 font-weight=700 fill='#fff'>"+(md=='nav'?f2(last):(last>0?'+':'')+last.toFixed(1)+'%')+"</text>")+xl
  +"<line id=fdhx y1="+Tp+" y2="+(H-Bt)+" stroke='#666' stroke-dasharray='3 2' style='display:none'/><rect x="+L+" y="+Tp+" width="+(W-L-Rr)+" height="+(H-Tp-Bt)+" fill=transparent /></svg>"
  +"<div id=fdtip style='font-size:12.5px;min-height:20px;margin-top:3px'>手指(滑鼠)在圖上滑過,看那一週的數字</div><div style='font-size:12.5px;line-height:1.55'>"+sum+"</div>";
 var sv=document.querySelector('#fdc svg'),hx=$i('fdhx');
 var mv=function(e){var r=sv.getBoundingClientRect(),x=(e.clientX-r.left)*W/r.width,i=Math.round((x-L)/(W-L-Rr)*(N-1));i=Math.max(0,Math.min(N-1,i));
  hx.setAttribute('x1',X(i));hx.setAttribute('x2',X(i));hx.style.display='';
  $i('fdtip').innerHTML="<b>"+ds(T[i])+"</b>　"+(md=='ret'?"這檔 <b>"+f(A[i]/100)+"</b>"+(Bb&&Bb[i]!=null?"・"+cur.bm+" "+f(Bb[i]/100):""):(md=='band'?'含息價 ':cur.kind=='ETF'?'市價 ':'淨值 ')+"<b>"+f2(A[i])+"</b>"+(BD&&BD[2][i]!=null?"・便宜 "+f2(BD[1][i])+"・合理 "+f2(BD[2][i])+"・偏高 "+f2(BD[3][i]):""))};
 sv.addEventListener('pointermove',mv);sv.addEventListener('pointerdown',mv)
}
function fitM(){var v=window.visualViewport,x=$i('fdm').querySelector('.fdmb'),z=v&&v.width<innerWidth*.95;$i('fdm').style.justifyContent=z?'flex-start':'';$i('fdm').style.alignItems=z?'flex-start':'';x.style.width=z?v.width*.96+'px':'';x.style.margin=z?v.offsetTop+'px 0 0 '+(v.offsetLeft+v.width*.02)+'px':'';x.style.maxHeight=z?v.height*.95+'px':''}
if(window.visualViewport){var fT=0;visualViewport.addEventListener('resize',function(){clearTimeout(fT);fT=setTimeout(function(){if($i('fdm').classList.contains('on')&&cur){fitM();chart()}},200)})}
document.querySelectorAll('#fdmm button').forEach(function(b){b.onclick=function(){mode=b.dataset.v;chart()}});
document.querySelectorAll('#fdmr button').forEach(function(b){b.onclick=function(){rg=b.dataset.v;document.querySelectorAll('#fdmr button').forEach(function(x){x.classList.toggle('on',x==b)});chart()}});
$i('fdmp').onclick=function(){openM(LS[LS.indexOf(cur.code)-1])};$i('fdmn').onclick=function(){openM(LS[LS.indexOf(cur.code)+1])};
function closeM(){document.getElementById('fdm').classList.remove('on')}
document.querySelector('#fdm .x').onclick=closeM;document.getElementById('fdm').addEventListener('click',function(e){if(e.target.id=='fdm')closeM()});
var big=document.getElementById('fdbig');
function openB(e){if(e)e.preventDefault();big.classList.add('on');document.body.style.overflow='hidden'}
function closeB(){big.classList.remove('on');document.body.style.overflow=''}
document.querySelectorAll('.fdopen').forEach(function(a){a.onclick=openB});
big.querySelector('.xx').onclick=closeB;big.addEventListener('click',function(e){if(e.target==big)closeB()});
document.addEventListener('keydown',function(e){if(e.key!='Escape')return;if(calT){calClose();return}if(document.getElementById('fdm').classList.contains('on'))closeM();else closeB()});
draw();
})();
"""


def _fvbox2():
    try:
        import fvlamp
        return fvlamp.box_fund()
    except Exception as e:
        print("基金卡:估值頁說明失敗", e); return ""


def _fvbox():
    try:
        import fvlamp
        return "<div id=fdfvb>" + fvlamp.box_fund() + "</div>"
    except Exception as e:
        print("基金卡:估值燈說明失敗", e); return ""


def _since_ann(rows):
    """每檔加上 a = 成立迄今含息年化:v 年化、t 累積、d 起算日、y 年數、p=1 價格資料比成立日晚(只能從有資料那天算)"""
    ch = None
    for r in rows:
        d, t = r.get("d0"), r.get("r0"); late = bool(r.get("since_note"))
        if t is None:                                            # 舊快取沒有起算日 → 用週資料的第一筆
            if r["r"][-1] is not None: d, t = r["since"], r["r"][-1]
            else:
                try:
                    if ch is None: ch = json.load(open(CH_FILE, encoding="utf-8"))
                    q = ch["s"][r["code"]]; d, t = ch["t"][q[0]], q[1][-1] / q[1][0] - 1
                except Exception: continue
        y = (pd.Timestamp(r["d"]) - pd.Timestamp(d)).days / 365.25
        if y <= 0 or t <= -1: continue
        r["a"] = dict(v=(1 + t) ** (1 / y) - 1, t=t, d=d, y=round(y, 2), p=int(late))


DVD_FILE = "data/etf_div_days.json"


def _roc(v):
    """'116年01月07日' / '1160107' / '116/01/07' → '2027-01-07'"""
    t = re.sub(r"\D", "", str(v or ""))
    try:
        return f"{pd.Timestamp(int(t[:3]) + 1911, int(t[3:5]), int(t[5:7])):%Y-%m-%d}" if len(t) == 7 else None
    except ValueError:
        return None


def div_days(today=None):
    """ETF 除息日、收益分配發放日(入帳日):上市 = 證交所 ETF 收益分配,上櫃 = 櫃買中心除權息預告(只有除息日)。{代號: [[除息日, 發放日或 None, 每單位幾元或 None], …]},近 2 年到最新公告"""
    now = pd.Timestamp(today or datetime.now(TPE_TZ).strftime("%Y-%m-%d"))
    try:
        D = json.load(open(DVD_FILE, encoding="utf-8"))["d"]
    except Exception:
        D = {}
    AM = {(c, x[0]): x[2] for c, v in D.items() for x in v if len(x) > 2 and x[2]}; got = {}
    try:
        from exdiv import num
    except Exception as ex:
        print("基金卡:配息金額略過", ex); num = lambda v: None
    for a, b in ((now.year - 2, now.year), (now.year + 1, now.year + 1)):        # 分兩次:明年的還沒公告時,不影響今年的
        try:
            J = json.loads(_get(f"https://www.twse.com.tw/rwd/zh/ETF/etfDiv?startDate={a}&endDate={b}&response=json") or b"{}"); ia = next((i for i, h in enumerate(J.get("fields") or []) if "金額" in str(h)), None)
            for r in J.get("data") or []:
                c, e, p = re.sub("<[^>]+>", "", str(r[0])).strip(), _roc(r[2]), _roc(r[4])
                if c and e: got.setdefault(c, {})[e] = p
                q = num(re.sub("<[^>]+>", "", str(r[ia]))) if ia is not None and ia < len(r) else None
                if c and e and q and q < 100: AM[(c, e)] = q
        except Exception as ex:
            print("基金卡:ETF 收益分配失敗", a, ex)
    n1 = len(got)
    try:
        for r in json.loads(_get("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost") or b"[]"):
            c, e = str(r.get("SecuritiesCompanyCode", "")).strip(), _roc(r.get("ExRrightsExDividendDate"))
            if c.startswith("00") and e:
                got.setdefault(c, {}).setdefault(e, None)
                if num(r.get("CashDividend")): AM[(c, e)] = num(r.get("CashDividend"))
    except Exception as ex:
        print("基金卡:上櫃除息預告失敗", ex)
    if n1 >= 50:                                                 # 上市那份有抓到 → 以最新公告為準(改期會跟著改);只補回這次沒有的代號
        D = {**{c: v for c, v in D.items() if c not in got}, **{c: sorted(([e, p] for e, p in v.items()), key=lambda x: x[0]) for c, v in got.items()}}
    else:
        for c, v in got.items():
            D[c] = sorted(([e, p] for e, p in {**{x[0]: x[1] for x in D.get(c, [])}, **v}.items()), key=lambda x: x[0])
    try:                                                         # 已經除息的:以交易所公布的實際金額為準
        import exdiv
        AM.update({(c, e): v[0] for (c, e, k), v in exdiv.actual(range(now.year - 2, now.year + 1)).items() if k == "息" and c.startswith("00")})
    except Exception as ex:
        print("基金卡:實際配息金額失敗", ex)
    D = {c: [[x[0], x[1], AM.get((c, x[0]))] for x in v] for c, v in D.items()}; na = [x[2] for v in D.values() for x in v]
    print(f"基金卡:配息金額 {sum(1 for z in na if z)}/{len(na)} 筆")
    if got:
        json.dump(dict(at=f"{now:%Y-%m-%d}", d=D), open(DVD_FILE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"基金卡:除息日/發放日 上市 {n1} 檔,共 {len(D)} 檔")
    return D


# 基金公司明講「收益不分配」的 ETF(上市未滿一年、或以前配過後來改掉的,光看配息紀錄判斷不出來):有新的就加在這裡
NODIV = {"009816": "凱基台灣TOP50:收益不分配,股利留在基金裡", "0053": "2026 年 10 月受益人會議通過改為不配息", "00418A": "主動復華台灣新星:收益不分配,股利留在基金裡",
         "009830": "中信金屬及礦業:不配息", "009831": "FT核心AI電力算力:不配息", "009836": "華南永昌娛樂科技:不配息"}


def _attach_dv(rows, D, today=None):
    """r['dv'] = {s: 狀態, e: [[除息日, 發放日, 每單位幾元], …近 120 天起 + 最後一次]}。s:w 有配息(沒有新公告 → 待公告)、n 不配息、x 新上市還沒配過、u 查不到"""
    if not D: return
    now = pd.Timestamp(today or datetime.now(TPE_TZ).strftime("%Y-%m-%d")); lo2, lo1 = f"{now - pd.DateOffset(years=2):%Y-%m-%d}", f"{now - pd.Timedelta(days=120):%Y-%m-%d}"
    for r in rows:
        if r["kind"] != "ETF":
            n = r.get("name") or ""
            r["dv"] = dict(s="n", p=1) if re.search("不配息|累積|累计|累計", n) else dict(s="u"); continue
        if r["code"] in NODIV and not any(x[0] >= f"{now:%Y-%m-%d}" for x in D.get(r["code"], [])):      # 之後又公告除息就照公告
            r["dv"] = dict(s="n", p=1); continue
        ev = D.get(r["code"], []); fq = (r.get("fv") or {}).get("fq") or r.get("_fq")
        if any(x[0] >= lo2 for x in ev) or (fq and fq != "不配息"): s = "w"
        elif r.get("since") and pd.Timestamp(r["since"]) > now - pd.DateOffset(years=1): s = "x"
        else: s = "n"
        r["dv"] = dict(s=s, **({"e": [x for i, x in enumerate(ev) if x[0] >= lo1 or i == len(ev) - 1]} if s == "w" else {}))


def html(data, demo_flag=False, ch_url=None, src=""):
    """ch_url 有給:走勢資料另存檔案,點開時才下載(主頁不變大)"""
    _slim = lambda f: {k: f[k] for k in ("lv", "P", "px", "meth") if k in f} if f else None   # 排名表的估值燈欄只要這幾個
    rows = [dict({k: v for k, v in r.items() if k not in ("ch", "fv")}, **({"fv": _slim(r["fv"])} if r.get("fv") else {})) for r in data] if ch_url else data
    try:
        _since_ann(rows)
    except Exception as e:
        print("基金卡:成立年化失敗", e)
    dvD = {}
    try:
        for a_, b_ in zip(rows, data): a_["_fq"] = (b_.get("fv") or {}).get("fq")
        dvD = div_days(); _attach_dv(rows, dvD)
    except Exception as e:
        print("基金卡:除息日失敗", e)
    for a_ in rows: a_.pop("_fq", None)
    try:
        fvh = value_html(data, dvm=_dv_more({r["code"]: r["dv"] for r in rows if r.get("dv")}, dvD)) if any(r.get("fv") for r in data) else ""
    except Exception as e:
        print("基金卡:估值分頁失敗", e); fvh = ""
    try:
        bsh = base_html(base_load(), day={r["code"]: r["r"][0] for r in rows}, dds={r["code"]: (r["d"], dtol(r)) for r in rows}) if ch_url else ""
    except Exception as e:
        print("基金卡:打底起漲分頁失敗", e); bsh = ""
    js_data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (f"<style>{CSS}{FV_CSS}</style><div class=fdbig id=fdbig><div class=fdb id=fdcard>"
            "<div class=fdh><b class=t>📈 基金 / ETF 績效分析</b>"
            + ("<span class=fvview id=fvview><button data-v=perf class=on>📊 績效排名</button><button data-v=val>💰 估值・股息・存股</button>" + ("<button data-v=base>🚀 打底起漲</button>" if bsh else "") + "</span>" if fvh else "")
            + (f"<span style='background:#fff3d6;color:#9a6700;border-radius:4px;padding:1px 6px;font-size:12px;font-weight:700'>⚠ 示意資料,只看版面</span>" if demo_flag else "")
            + "<span class=fdtab id=fdk>" + "".join(f"<button data-v='{v}'{' class=on' if v == 'ETF' else ''}>{v}</button>" for v in ("ETF", "基金")) + "</span>"
            + "<span class=fdf id=fdv title='槓桿(代號 L,例如正2)/反向(代號 R,例如反1)ETF:預設不含;選「含」一起排名,選「只看」只列槓桿/反向'><button disabled style='cursor:default;color:var(--mut);background:var(--card)'>槓桿/反向</button>" + "".join(f"<button data-v='{v}'{' class=on' if v == '不含' else ''}>{v}</button>" for v in ("不含", "含", "只看")) + "</span>"
            + "<span class=fdf id=fda>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "被動", "主動")) + "</span>"
            + "<span class=fdf id=fdl>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "境內", "境外")) + "</span>"
            + "<span class=fdf id=fdy>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "科技型", "非科技型", "債券型")) + "</span>"
            + "<span class=fdf id=fdg>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "國家型", "區域型", "全球型")) + "</span>"
            + "<span style='font-size:12px;color:var(--mut)'>統計期間</span><span class=fdw id=fdw>" + "".join(f"<button data-v='{v}'{' class=on' if v == '3年' else ''}>{v}</button>" for v in WIN) + "</span>"
            + "<button id=fdreset title='篩選、統計期間、排序、自選區間全部回到預設(保留目前的 ETF / 基金)' style='border:1px solid #7b3fb0;background:var(--bg);color:#7b3fb0;border-radius:6px;padding:3px 10px;font-size:12.5px;font-weight:700;cursor:pointer'>↺ 恢復預設</button>"
            + "<span id=fdqw style='display:inline-flex;align-items:center;gap:4px;flex-wrap:wrap'><input id=fdq type=search placeholder='🔍 搜尋名稱、代號、關鍵字' title='例如 0056、高股息、半導體 台灣(用空格隔開 = 都要符合)' autocomplete=off style='width:min(270px,70vw);box-sizing:border-box;border:1.5px solid #7b3fb0;border-radius:6px;padding:4px 10px;font-size:14px;background:var(--bg);color:var(--fg)'><button type=button id=fdqx style='border:1px solid #c9b3e0;background:var(--bg);color:#7b3fb0;border-radius:6px;padding:3px 9px;font-size:12.5px;cursor:pointer'>清除</button><small id=fdqn style='color:var(--mut)'></small></span>"
            + "<span id=fdcnt style='font-size:12px;color:var(--mut);margin-left:auto'></span><button class=xx title='關閉(Esc)'>✕</button></div>"
            "<div class=fdr><b>📅 自選區間排名</b> 起 " + "".join(f"<span class=fdi><input id={i} placeholder='2026/01/01' inputmode=numeric size=10><button class=pk id={i}b title='開日曆選日期(也可以直接打字)'>🗓</button></span>" + (" 訖 " if i == "fdrs" else "") for i in ("fdrs", "fdre")) +
            "<button class=go id=fdrgo>排名</button><button id=fdrclr>清除</button>"
            "<span style='color:var(--mut)'>快速:</span><span id=fdrq>" + "".join(f"<button data-v='{v}'>{t}</button>" for v, t in (("ytd", "今年以來"), ("1", "近 1 月"), ("3", "近 3 月"), ("6", "近 6 月"), ("12", "近 1 年"))) + "</span>"
            "<span id=fdrmsg style='color:#d9534f'></span></div>"
            "<div class=fdx>ⓘ <b>超額</b> = 這檔在自選區間的報酬 − 同一段期間比較基準的報酬,正數代表贏過基準。比較基準依標的種類自動決定:"
            "<span>投資台股 → <b>加權指數</b>(未含息)</span><span>投資海外 → <b>對應的國家或產業指數</b>(中國 → MSCI 中國、日本 → MSCI 日本、能源 → 全球能源、生技 → 那斯達克生技、石油 → 原油期貨…),對不到才用 <b>MSCI 全球(ACWI)</b>;都是美元計價,每一檔用哪個點進去看</span><span>債券型 → <b>美國綜合債券 ETF(AGG)</b>(美元計價)</span></div>"
            "<div class=fdsc id=fdtb></div>" + _fvbox() + fvh + bsh +
            f"<div class=fdn>報酬為淨值報酬(含息再投入依資料來源而定);含息年化 = 換算成平均每年的報酬;「自 2009/01」= 更早的價格資料抓不到,從那個月算起;未滿 1 年的年化會放大短期漲跌,只列出來參考,排序排在最後。標準差、±1σ、β、夏普、Sortino 依右上「統計期間」計算,±1σ 區間 = 年化報酬 ± 年化標準差(約 68% 的年度落在此範圍);"
            f"{src}β:(海外的用每週報酬算,因為美股比台股晚一天收盤)投資台股對加權指數、海外對各自的國家或產業指數(對不到用 MSCI 全球 ACWI)、債券型對美國綜合債券(AGG);類型:科技型(科技、半導體、AI…)、非科技型(高股息、價值、金融、醫療…)、債券型;市場:國家型(單一國家)、區域型(亞洲、歐洲、新興市場…)、全球型;夏普 = (年化報酬 − 無風險利率 {RF:.1%}) ÷ 標準差;Sortino 把分母換成「只算下跌的波動」,兩個都是越高越好。點標題排序,點一列看走勢圖。自選區間:近 2 年內用每日淨值(從起日收盤算到訖日收盤;遇假日用前一個交易日),更早用週資料;超額 = 本檔區間報酬 − 同期比較基準(台股:加權指數、海外股票:MSCI 全球 ACWI、債券:美國綜合債券 AGG)。</div></div></div>"
            "<div class=fdm id=fdm role=dialog aria-modal=true><div class=fdmb><div class='fdmh fdmst'><span class=fdmnv><button type=button id=fdmp aria-label=上一檔>‹ 上一檔</button><small id=fdmk></small><button type=button id=fdmn aria-label=下一檔>下一檔 ›</button></span><button class=x aria-label=關閉>✕ 關閉</button></div><div id=fdmt style='line-height:1.7;margin-top:4px'></div>"
            "<div class=fdms id=fdms></div>"
            "<div class=fdmh><span class=fdtab id=fdmm><button data-v=band class=on>估值帶</button><button data-v=nav>淨值</button><button data-v=ret>含息報酬</button></span>"
            "<span class=fdf id=fdmr>" + "".join(f"<button data-v='{v}'{' class=on' if v == '5' else ''}>{t}</button>" for v, t in (("1", "1年"), ("3", "3年"), ("5", "5年"), ("10", "10年"), ("all", "成立"))) + "</span></div>"
            "<div id=fdc style='margin-top:6px'></div><div id=fdmx style='margin-top:10px;border-top:1px dashed #d8cdee;padding-top:8px'></div><div class=fdn>歷史統計,不代表未來,也不是投資建議。</div></div></div>"
            + (f"<script>window.FD_CH_URL={json.dumps(ch_url)};</script>" if ch_url else "")
            + f"<script>window.FD_DATA={js_data};</script><script>{JS}</script>"
            + ("<script>(function(){var v=document.getElementById('fvview');if(!v)return;var hide=['.fdr','.fdx','#fdtb','#fdfvb','.fdn','#fdv','#fda','#fdl','#fdy','#fdg','#fdw','#fdreset','#fdk','#fdqw'];"
               "v.onclick=function(e){var b=e.target.closest('button');if(!b)return;var val=b.dataset.v!=='perf',iv=b.dataset.v==='val',fb=document.getElementById('fdbs');if(fb)fb.style.display=b.dataset.v==='base'?'block':'none';[].forEach.call(v.querySelectorAll('button'),function(x){x.classList.toggle('on',x===b)});"
               "hide.forEach(function(s){var el=document.querySelector('#fdcard '+s);if(el)el.style.display=val?'none':''});var w=document.querySelector('#fdcard .fdw');if(w&&w.previousElementSibling)w.previousElementSibling.style.display=val?'none':'';"
               "document.getElementById('fvv').style.display=iv?'block':'none';if(iv&&window.FV_LOAD)window.FV_LOAD()}})();</script>" if fvh else ""))


# ================= 打底起漲燈 =================
BASE_FILE = "data/base_break.json"
B_FLAT, B_UP, B_SIG, B_MK = 0.05, 0.10, 2.0, 0.05     # 急漲前一年漲不到 5%;4 週漲 10% 或 2 倍平常波動;加權 4 週漲 5%
B_HOLD = 26                                          # 抱 26 週
B_KEEP = 4                                           # 到期後再保留 4 週


def base_scan(L, mk, now, asof=None, bench=None):
    """L = [(代號, 名稱, 類別, 週收盤)];只用已經收完的週。
    lit 本週亮燈 / trk 半年內亮過 / bas 打底中,每列 = [代號, 名稱, 類別, ...]"""
    lab = pd.Timestamp(asof) if asof else pd.Timestamp(now.date()) - pd.Timedelta(days=0 if now.hour >= 15 else 1)
    mk = mk[mk.index <= lab].dropna()
    T = mk.index; m4 = mk / mk.shift(4) - 1
    lit, trk, bas, n = [], [], [], 0
    ser, NW = {}, 105                                     # 點開看的走勢:近 2 年週收盤
    sig = lambda v: None if pd.isna(v) else float(f'{v:.5g}')
    bn = {}
    for c, nm, k, w, bm in L:
        bn[c] = bm
        if re.search(r"[LRBUD]$" if k == "ETF" else r"$^", c) or re.search(r"正2|反1|債|貨幣|槓桿|反向|期貨", nm): continue
        x = w.reindex(T).ffill(limit=2)
        if x.notna().sum() < 57 or pd.isna(x.iloc[-1]): continue
        n += 1
        y, u = x / x.shift(52) - 1, x / x.shift(4) - 1
        sd = x.pct_change(fill_method=None).rolling(52, min_periods=52).std()
        th = np.minimum(B_UP, B_SIG * 2 * sd)                 # 4 週波動 = 週波動 × 2
        S = ((y.shift(4) < B_FLAT) & (u >= th) & (m4 >= B_MK)).to_numpy()
        ln = len(x); hit = None; last = -99
        for i in np.flatnonzero(S):
            if i - last >= 13: last = i; hit = i
        px = float(x.iloc[-1])
        if hit is not None and ln - 1 - hit <= B_HOLD + 1 + B_KEEP:
            a = ln - 1 - hit; row = [c, nm, k, f"{T[hit]:%Y-%m-%d}", int(a), round(float(y.iloc[hit - 4]) * 100, 1), round(float(u.iloc[hit]) * 100, 1), None, None, None]
            if a >= 1:
                e = x.iloc[hit + 1:hit + 2 + B_HOLD] / float(x.iloc[hit + 1]) - 1
                row[7:] = [round(float(e.iloc[-1]) * 100, 1), round(float(e.max()) * 100, 1), round(float(e.min()) * 100, 1)]
            (lit if a == 0 else trk).append(row); ser[c] = [sig(v) for v in x.iloc[-NW:]]
        elif y.iloc[-1] < B_FLAT and pd.notna(th.iloc[-1]):
            f = (y < B_FLAT).to_numpy()[::-1]; wk = int(np.argmin(f)) if not f.all() else int(y.notna().sum())
            hi = float(x.iloc[-52:].max()); nx = float(x.iloc[-4]) * (1 + float(th.iloc[-1]))
            bas.append([c, nm, k, round(float(y.iloc[-1]) * 100, 1), wk, round((px / hi - 1) * 100, 1), round(float(u.iloc[-1]) * 100, 1), round(float(th.iloc[-1]) * 100, 1), round((nx / px - 1) * 100, 1)]); ser[c] = [sig(v) for v in x.iloc[-NW:]]
    lit.sort(key=lambda z: -z[6]); trk.sort(key=lambda z: (z[4], -(z[7] or 0))); bas.sort(key=lambda z: z[8])
    return dict(d=f"{T[-1]:%Y-%m-%d}", n=n, m4=round(float(m4.iloc[-1]) * 100, 1), mk=round(float(mk.iloc[-1]), 2), nx=round(float(mk.iloc[-4]) * (1 + B_MK)), lit=lit, trk=trk, bas=bas, t=[f'{t:%Y-%m-%d}' for t in T[-NW:]], mv=[sig(v) for v in mk.iloc[-NW:]], s=ser, bn={c: bn[c] for c in ser},
                bs={k: [sig(v) for v in bench[k].reindex(T).ffill(limit=2).iloc[-NW:]] for k in {bn[c] for c in ser} if bench and k in bench and k != "加權指數"})


def base_load(asof=None):
    """優先讀每天掃描的結果;還沒掃過就用網頁已經有的週資料算(只含名單內的標的)"""
    if not asof and os.path.exists(BASE_FILE):
        return json.load(open(BASE_FILE, encoding="utf-8"))
    if not (os.path.exists(CH_FILE) and os.path.exists(CACHE)): return None
    ch = json.load(open(CH_FILE, encoding="utf-8")); T = pd.to_datetime(ch["t"]); se = lambda q: pd.Series(q[1], index=T[q[0]:q[0] + len(q[1])], dtype=float)
    L = [(r["code"], r["name"], r["kind"], se(ch["s"][r["code"]]), (bm_pick(r["name"], r["area"], r.get("typ", ""), r["code"]) or (0, "加權指數"))[1]) for r in json.load(open(CACHE, encoding="utf-8"))["rows"] if r["code"] in ch["s"] and r.get("typ") != "債券型"]
    b = base_scan(L, se(ch["b"]["加權指數"]), datetime.now(TPE_TZ), asof, {k: se(v) for k, v in ch["b"].items()}); b["part"] = 1
    return b


BASE_CSS = ("#fdbs{font-size:13.5px;line-height:1.6}#fdbs .bsl{border-radius:10px;padding:8px 12px;margin:6px 0 10px;border:1.5px solid #c9ced6;background:#f7f8fa}#fdbs .bsl.on{background:#e60000;border-color:#ffd400;color:#fff}"
            "#fdbs .bsl b.t{font-size:16px}#fdbs .bsc{display:flex;gap:6px 14px;flex-wrap:wrap;margin-top:4px}#fdbs h4{margin:14px 0 4px;font-size:15px}#fdbs .bsw{overflow-x:auto;-webkit-overflow-scrolling:touch}"
            "#fdbs table{border-collapse:collapse;font-size:13px;width:100%}#fdbs th,#fdbs td{padding:5px 8px;border-bottom:1px solid #ece8f5;text-align:right;white-space:nowrap}#fdbs th{background:#f3effb;color:#4a2b86;position:static}"
            "#fdbs table.so th{cursor:pointer}#fdbs th.a::after{content:' ▲'}#fdbs th.d::after{content:' ▼'}#fdbs .l{text-align:left;white-space:normal;min-width:130px}#fdbs .l small{color:#888;display:block}#fdbs .l a{color:#1a5fb4;font-weight:700;text-decoration:none}"
            "#fdbs tr.go{cursor:pointer}#fdbs .nmx{color:#1a5fb4}#fdbs .l small i{font-style:normal;color:#6a3fb5}#fdbs tr.ex>td{padding:0;white-space:normal;text-align:left;background:#fbfaff}#fdbs .exb{position:sticky;left:0;box-sizing:border-box;padding:8px 10px}#fdbs .rd{font-size:13px;line-height:1.55;min-height:42px;font-variant-numeric:tabular-nums}#fdbs .exb svg{display:block;width:100%;height:auto;touch-action:pan-y}#fdbs .exb a{display:inline-block;margin:6px 6px 0 0;border:1.5px solid #1a5fb4;color:#1a5fb4;border-radius:999px;padding:3px 12px;font-weight:700;text-decoration:none;background:#fff;font-size:12.5px}#fdbs .lg{font-size:12px;color:#555}#fdbs tr.pk td{background:#fff6cf}#fdbs .up{color:#d9382f;font-weight:700}#fdbs .dn{color:#1f8a4c;font-weight:700}#fdbs .nt{color:#666;font-size:12.5px}#fdbs details{margin:12px 0;border:1px solid #e0d8f2;border-radius:10px;padding:8px 12px}#fdbs summary{cursor:pointer;font-weight:700;color:#1a5fb4}"
            "#fdbs .bar{display:inline-block;width:56px;height:7px;border-radius:4px;background:#e8e4f2;vertical-align:1px;margin-right:6px;overflow:hidden}#fdbs .bar i{display:block;height:100%;background:#e67e22}")
# 回測(147 檔、2007~2026 週資料、隔週買、扣成本 0.47%):[條件, 筆數, 平均, 勝率, 賺賠比, 最差一成, 2018 以前, 2019 起, 賺 20% 以上]
BASE_BT = [("<b>三個條件都符合</b>", "558|<b>+19.0%</b>|<b>90%</b>|4.00|0%|+10.2%|+21.3%|37%"), ("　扣掉 2025 年那波", "470|+16.0%|89%|3.28|0%|+10.2%|+17.9%|30%"), ("　6/6 持有中", "160|+17.5%|89%|3.61|0%|+6.0%|+19.8%|28%"),
           ("　6/6 出場中", "398|+19.6%|90%|4.18|0%|+11.5%|+21.9%|41%"), ("打底後急漲,大盤沒轉強", "178|+6.8%|60%|1.85|−12%|−1.7%|+12.0%|19%"), ("大盤轉強時買其他的", "3,122|+12.4%|78%|2.12|−6%|+5.6%|+14.5%|25%"),
           ("只有打底", "2,790|+9.7%|75%|1.76|−9%|+4.3%|+13.8%|20%"), ("隨便買", "6,082|+9.4%|69%|1.89|−11%|+3.6%|+13.2%|19%")]
BASE_HD = [("抱 3 個月", "558|+10.3%|86%|1.96|−2%|+3.7%|+12.0%|22%"), ("<b>抱半年</b>", "558|+19.0%|90%|4.00|0%|+10.2%|+21.3%|37%"), ("抱一年", "544|+56.8%|94%|5.92|+8%|+20.2%|+66.7%|75%"), ("抱一年,扣掉 2025 年那波", "456|+39.6%|93%|4.21|+5%|+20.2%|+46.2%|71%"), ("隨便買,抱一年", "5,788|+20.1%|74%|2.55|−12%|+7.9%|+28.9%|39%")]
BASE_EP = [("2008/04", 2, -29.0, 0, -41.0), ("2008/12", 33, 24.7, 100, 26.4), ("2010/07", 2, 12.7, 100, 12.8), ("2011/10", 13, 0.4, 54, -0.9), ("2012/12", 2, 6.1, 100, 5.9), ("2013/05", 7, 1.5, 43, 2.1), ("2014/11", 3, 7.6, 100, 10.4),
           ("2015/09", 26, 5.9, 77, 2.5), ("2016/02", 28, 7.2, 79, 5.6), ("2019/02", 6, 3.8, 67, 7.6), ("2019/11", 5, -4.1, 40, -1.2), ("2020/04", 97, 26.0, 100, 25.8), ("2020/11", 12, 21.2, 92, 17.8), ("2021/06", 2, -2.7, 0, 6.4),
           ("2021/11", 1, -4.4, 0, -13.0), ("2022/08", 114, 10.5, 89, 9.2), ("2023/05", 62, 10.4, 97, 8.4), ("2023/11", 1, 6.9, 100, 18.1), ("2024/03", 9, 7.2, 56, 3.9), ("2024/10", 3, 3.4, 100, -15.8), ("2025/05", 130, 36.2, 95, 30.7)]


# 和加權指數比(同一天買、同一天賣,都扣成本 0.47%;加權指數不含股息):[條件, 筆數, 標的, 大盤, 多賺, 贏大盤機率, 標的勝率, 大盤勝率, 標的賺賠比, 大盤賺賠比, 多賺 2018 以前, 多賺 2019 起]
BASE_VS = [("<b>三個條件都符合,抱半年</b>", "558|+19.0%|+14.9%|<b>+4.1%</b>|64%|90%|91%|4.00|3.25|+0.5%|+5.0%"), ("　扣掉 2025 年那波", "470|+16.0%|+13.1%|+2.9%|63%|89%|89%|3.28|2.95|+0.5%|+3.7%"),
           ("　6/6 持有中", "160|+17.5%|+11.4%|<b>+6.0%</b>|74%|89%|90%|3.61|3.20|+0.7%|+7.1%"), ("　6/6 出場中", "398|+19.6%|+16.2%|+3.3%|60%|90%|91%|4.18|3.22|+0.5%|+4.2%"),
           ("　台股基金", "262|+24.2%|+16.4%|<b>+7.8%</b>|73%|96%|98%|8.36|3.75|+0.1%|+8.9%"), ("　台股 ETF", "108|+16.3%|+15.4%|+0.9%|60%|89%|90%|4.47|5.11|+1.0%|+0.8%"),
           ("　海外,和當地或產業指數比", "184|+13.5%|+11.3%|+2.1%|54%|82%|77%|2.65|2.47|+0.8%|+2.7%"),
           ("抱 3 個月", "558|+10.3%|+7.5%|+2.9%|65%|86%|78%|1.96|2.69|−0.9%|+3.8%"), ("抱一年", "544|+56.8%|+41.9%|+14.9%|68%|94%|95%|5.92|6.24|+2.7%|+18.2%"), ("　扣掉 2025 年那波", "456|+39.6%|+32.4%|+7.1%|66%|93%|94%|4.21|4.89|+2.7%|+8.7%"),
           ("隨便買,抱半年", "6,082|+9.4%|+7.9%|+1.5%|55%|69%|69%|1.89|1.90|+1.3%|+1.6%")]
# 海外標的:條件③該看加權指數還是當地指數(各檔對應的國家/產業指數 ETF)
BASE_OV = [("<b>加權指數 4 週漲 5% 以上</b>(現在的規則)", "184|<b>+13.5%</b>|<b>82%</b>|2.65|−3%|+11.3%|+14.4%"), ("當地指數 4 週漲 5% 以上", "243|+9.7%|70%|1.91|−8%|+5.6%|+11.7%"), ("兩個都漲", "171|+13.5%|83%|2.48|−4%|+11.5%|+14.4%"),
           ("只有當地漲,加權沒漲", "123|+3.4%|55%|1.45|−13%|+0.3%|+5.3%"), ("急漲就買,都不看", "265|+9.7%|71%|1.95|−8%|+5.9%|+11.8%")]
BASE_MK = [-45.8, 28.6, 9.7, -2.3, 3.2, -1.8, 5.5, 4.8, 5.3, 5.2, -4.8, 24.1, 19.9, 2.4, -6.8, 9.3, 2.5, 21.0, 6.1, -17.9, 25.7]     # 對應 BASE_EP 每一波,大盤同期


BASE_JS = r"""
var B=@@D@@,NS='http://www.w3.org/2000/svg';
function op(r){var t=r.closest('table'),was=r.classList.contains('pk');[].forEach.call(R.querySelectorAll('tr.ex'),function(x){x.remove()});[].forEach.call(R.querySelectorAll('tr.pk'),function(x){x.classList.remove('pk')});if(was)return;r.classList.add('pk');
 var c=r.dataset.c,v=B.s&&B.s[c],e=document.createElement('tr'),d=document.createElement('td');e.className='ex';d.colSpan=r.cells.length;e.appendChild(d);r.parentNode.insertBefore(e,r.nextSibling);
 var x=document.createElement('div');x.className='exb';x.style.width=Math.min(t.parentNode.clientWidth,900)+'px';d.appendChild(x);
 if(!v){x.textContent='走勢資料要等下次更新才有。';return}
 var W=x.clientWidth-20,H=W<500?210:250,L=44,Q=8,T=10,M=20,n=v.length,i0=0;while(i0<n&&v[i0]==null)i0++;
 var a=v.map(function(q){return q==null?null:(q/v[i0]-1)*100}),bn=B.bn&&B.bn[c]||'加權指數',MV=B.bs&&B.bs[bn],j0=i0;if(!MV){MV=B.mv;bn='加權指數'}while(j0<n&&MV[j0]==null)j0++;var m=MV.map(function(q,i){return i<j0||q==null?null:((1+a[j0]/100)*q/MV[j0]-1)*100}),th=B.th[c],tp=th!=null&&th>0?v[n-1]*(1+th/100):null,al=a.concat(m).filter(function(q){return q!=null});if(tp)al.push((tp/v[i0]-1)*100);
 var lo=Math.min.apply(0,al),hi=Math.max.apply(0,al),p=(hi-lo)*.06||1;lo-=p;hi+=p;var X=function(i){return L+(W-L-Q)*(i-i0)/Math.max(1,n-1-i0)},Y=function(q){return T+(H-T-M)*(hi-q)/(hi-lo)};
 var rd=document.createElement('div');rd.className='rd';x.appendChild(rd);var s=document.createElementNS(NS,'svg');s.setAttribute('viewBox','0 0 '+W+' '+H);x.appendChild(s);
 function el(k,o,tx){var g=document.createElementNS(NS,k);for(var z in o)g.setAttribute(z,o[z]);if(tx!=null)g.textContent=tx;s.appendChild(g);return g}
 function fl(i){return i>=52&&v[i-52]!=null&&v[i]!=null&&v[i]/v[i-52]-1<.05}
 for(var i=i0;i<n;i++)if(fl(i))el('rect',{x:X(i)-(W-L-Q)/(n-i0)/2,y:T,width:(W-L-Q)/(n-i0)+.6,height:H-T-M,fill:'#fdf0dc'});
 var st=[5,10,20,25,50,100,200,500].filter(function(q){return (hi-lo)/q<=6})[0]||1000;for(var g=Math.ceil(lo/st)*st;g<=hi;g+=st){el('line',{x1:L,x2:W-Q,y1:Y(g),y2:Y(g),stroke:g==0?'#888':'#e6e6ec'});el('text',{x:L-5,y:Y(g)+4,'font-size':11,fill:'#888','text-anchor':'end'},(g>0?'+':'')+g+'%')}
 var lx=-99;for(i=i0;i<n;i++){var k=B.t[i].slice(0,7).replace('-','/');if(i>i0&&B.t[i].slice(5,7)!=B.t[i-1].slice(5,7)&&(+B.t[i].slice(5,7)-1)%(W<500?6:3)==0&&X(i)-lx>54&&X(i)<W-24){lx=X(i);el('text',{x:lx,y:H-5,'font-size':11,fill:'#888','text-anchor':'middle'},k)}}
 function ln(u,o){o.points=u.map(function(q,i){return q==null?'':X(i).toFixed(1)+','+Y(q).toFixed(1)}).filter(Boolean).join(' ');o.fill='none';el('polyline',o)}
 ln(m,{stroke:'#8a94a6','stroke-width':1.6,'stroke-dasharray':'5 3'});ln(a,{stroke:'#6a3fb5','stroke-width':2.2});
 if(tp){var y=Y((tp/v[i0]-1)*100);el('line',{x1:X(Math.max(i0,n-22)),x2:W-Q,y1:y,y2:y,stroke:'#e60000','stroke-width':1.6,'stroke-dasharray':'3 3'})}
 var li=B.li[c],k1=li?B.t.indexOf(li):(r.cells.length==4?n-1:-1);if(k1>=0)el('circle',{cx:X(k1),cy:Y(a[k1]),r:5.5,fill:'#e60000',stroke:'#fff','stroke-width':1.5});
 var cl=el('line',{y1:T,y2:H-M,stroke:'#555','stroke-dasharray':'3 3'}),dt=el('circle',{r:4,fill:'#6a3fb5',stroke:'#fff'});
 function pc(q){return q==null?'—':"<b class="+(q>=0?'up':'dn')+">"+(q>=0?'+':'')+q.toFixed(1)+"%</b>"}
 function sh(i){i=Math.max(i0,Math.min(n-1,i));cl.setAttribute('x1',X(i));cl.setAttribute('x2',X(i));dt.setAttribute('cx',X(i));dt.setAttribute('cy',Y(a[i]));
  rd.innerHTML="<b>"+(B.ld&&B.t[i]>B.ld?B.ld:B.t[i]).replace(/-/g,'/')+"</b>　還原價 <b>"+v[i]+"</b>　4 週 "+pc(i-4>=i0?(v[i]/v[i-4]-1)*100:null)+"　比一年前 "+pc(i-52>=i0?(v[i]/v[i-52]-1)*100:null)+(fl(i)?" 🧱打底":"")+"<br>這段期間 "+pc(a[i])+"　"+bn+" "+pc(m[i])}
 function mv(e){var b=s.getBoundingClientRect(),q=(e.touches?e.touches[0]:e).clientX-b.left;sh(Math.round(i0+(q*W/b.width-L)/(W-L-Q)*(n-1-i0)))}
 s.addEventListener('mousemove',mv);s.addEventListener('touchstart',mv,{passive:true});s.addEventListener('touchmove',mv,{passive:true});s.addEventListener('mouseleave',function(){sh(n-1)});var mh=0;for(i=i0;i<n;i++){sh(i);mh=Math.max(mh,rd.offsetHeight)}rd.style.minHeight=mh+'px';sh(n-1);
 if((window.FD_DATA||[]).some(function(q){return q.code==c})){var fb=document.createElement('button');fb.type='button';fb.textContent='📄 看完整資料(估值帶・淨值・含息報酬)';fb.style.cssText='margin:6px 0;border:1.5px solid #6a3fb5;background:#fff;color:#6a3fb5;border-radius:999px;padding:6px 14px;font-weight:700;cursor:pointer';fb.onclick=function(e){e.stopPropagation();FD_OPEN(c)};x.appendChild(fb)}
 var f=document.createElement('div');f.innerHTML="<div class=lg><b style='color:#6a3fb5'>━ 這檔(含息)</b>　<b style='color:#8a94a6'>┅ "+bn+"</b>　<span style='background:#fdf0dc;padding:0 6px'>打底</span>"+(tp?"　<b style='color:#e60000'>┅ 下週要到 "+(+tp.toPrecision(4))+"</b>":"")+(k1>=0?"　<b style='color:#e60000'>● 亮燈</b>":"")+(bn!='加權指數'?"<br><small>海外標的和當地或同產業的指數 ETF 比(美元計價、含息)</small>":"")+"</div>";x.appendChild(f);
 (r.dataset.k=='ETF'?[['Yahoo 股市','https://tw.stock.yahoo.com/quote/'+c],['MoneyDJ','https://www.moneydj.com/etf/x/basic/basic0004.xdjhtm?etfid='+c+'.tw']]:[['鉅亨網','https://fund.cnyes.com/detail/'+c]]).forEach(function(q){var u=document.createElement('a');u.href=q[1];u.target='_blank';u.rel='noopener';u.textContent=q[0]+' ↗';x.appendChild(u)})}
"""


def _dv_more(dvm, D):
    """打底起漲名單裡、排名表沒有的 ETF:也查一次除息日。查不到除息日的,Yahoo 紀錄近 2 年也沒配過 = 不配息,其餘 = 查不到"""
    try:
        b = base_load() or {}; up = set(b.get("nd") or [])
    except Exception:
        return dvm
    X = [dict(code=str(z[0]), name=z[1], kind="ETF") for k in ("lit", "trk", "bas") for z in b.get(k) or [] if z[2] == "ETF" and str(z[0]) not in dvm]
    _attach_dv(X, D)
    for x in X:
        if x.get("dv"): dvm[x["code"]] = x["dv"] if x["dv"]["s"] != "n" or x["code"] in up else dict(s="u")
    return dvm


def dtol(r):
    """價格日期可以比大盤舊幾個台股交易日,超過才標紅。海外標的會遇到當地休市、淨值也比較晚公布,舊幾天是正常的"""
    tw = r.get("area") == "台灣"
    try: tw = tw and _ck_group((r.get("fv") or {}).get("cat"), r) not in ("海外", "海外股", "債券", "債券・收益", "商品・匯率")      # ARK、非投等債這類,資料裡常被歸在「台灣」
    except Exception: pass
    return (0 if tw else 3) if r.get("kind") == "ETF" else (3 if tw else 8)


_TD = []


def dsmall(d, tol=3):
    """價格日期小字:超過容許天數才標紅;在容許範圍內只寫日期"""
    if not d: return ""
    if not _TD: _TD.extend(_tw_days(12))
    old = len(_TD) > tol and d < f"{_TD[-1 - tol]:%Y-%m-%d}"; t = d[5:].replace("-", "/")
    if old: return f"<small style='color:#c62828;font-weight:700' title='價格比預期舊,可能還沒更新'>{t} 未更新</small>"
    return f"<small style='color:#888' title='價格日期{'(海外市場休市或較晚公布,舊幾天是正常的)' if tol in (3, 8) else ''}'>{t}</small>"


def pxtd(px, day, d, tol=3):
    """價格 + 今日漲跌 + 價格日期(基金是最新淨值日)"""
    if px is None or px != px: return "<td data-v='-9999'>—</td>"
    p = None if day is None or day != day else round(day * 100, 1); c = "#888" if not p else "#c0392b" if p > 0 else "#2e7d32"
    return f"<td data-v='{px:.4f}'><b>{px:,.2f}</b>" + ("" if p is None else f" <small style='color:{c};font-weight:700'>{'0.0' if p == 0 else f'▲{p:.1f}' if p > 0 else f'▼{-p:.1f}'}%</small>") + f"<br>{dsmall(d, tol)}</td>"


PXTH = "<th title='收盤價和當天漲跌;基金是淨值。下面的小字是價格日期'>價格<br><small>漲跌・日期</small></th>"


def dvtd(c):
    """除權息日、入帳日期兩格:先留空,開網頁時由 dvx() 依當天日期填"""
    import html as _h
    return ''.join(f"<td class=dvx data-c='{_h.escape(str(c), quote=True)}' data-k={k}></td>" for k in (0, 1))


def base_html(b, asof="", day=None, dds=None):
    """🚀 打底起漲 分頁"""
    if not b: return ""
    import html as _h
    pc = lambda v, sg=True: "—" if v is None else f"<span class={'up' if v > 0 else 'dn' if v < 0 else 'z'}>{v:+.1f}%</span>"
    nm = lambda z: f"<td class=l data-v='{_h.escape(z[0])}'><b class=nmx>{_h.escape(z[1])}</b><small>{_h.escape(z[0]) if z[2] == 'ETF' else '基金'}・<i>看走勢 ▾</i></small></td>"
    td = lambda v, t=None: f"<td data-v='{-9e9 if v is None else v}'>{pc(v) if t is None else t}</td>"
    tb = lambda hs, rows, cl="so": f"<div class=bsw><table class='{cl}'><tr>" + "".join(f"<th{' class=l' if i == 0 else ''}>{h}</th>" for i, h in enumerate(hs)) + "</tr>" + "".join(rows) + "</table></div>"
    _dv = {**b.get("dy", {}), **{c: round(v * 100, 2) for c, v in (day or {}).items() if v is not None and v == v}}
    _dd = {**{c: (d, 3) for c, d in b.get('dd', {}).items()}, **(dds or {})}
    dy = lambda z: td(_dv.get(z[0]), pc(_dv.get(z[0])).replace('>+', '>▲').replace('>-', '>▼') + (f"<br>{dsmall(*_dd[z[0]])}" if _dd.get(z[0]) else ''))         # 漲跌幅 + 日期
    mok, on = b["m4"] >= B_MK * 100, bool(b["lit"])
    scope = f"掃描 {b['n']} 檔" + ("(目前只有網頁名單內的標的,下次更新起改掃描全部 ETF)" if b.get("part") else "(全部 ETF + 名單內的 100 檔基金)") + ",不含債券、槓桿、反向、期貨"
    o = [f"<style>{BASE_CSS}</style><div id=fdbs style='display:none'>"]
    if asof: o.append(f"<div class=bsl style='background:#fff3d6;border-color:#e0a800'><b>⏪ 歷史重播 {asof}</b>:用真實資料回到那一週,看亮燈時長什麼樣子</div>")
    o.append(f"<div class='bsl{' on' if on else ''}'><b class=t>{'🚀 打底起漲 亮燈:' + str(len(b['lit'])) + ' 檔' if on else '⚪ 打底起漲:目前沒有亮燈'}</b> <span>週線到 {b['d'].replace('-', '/')}</span>"
             "<div class=bsc><span>① 急漲前一年漲不到 5%</span><span>② 4 週漲 10% 以上,或超過平常波動 2 倍</span>"
             f"<span>③ 加權指數 4 週漲 5% 以上 {'✅' if mok else '❌'} 目前 {b['m4']:+.1f}%" + ("" if mok else f",下週收盤要到 <b>{b['nx']:,}</b> 點") + "</span></div></div>")
    o.append("<div class=nt>📌 <b>何時買</b>:三個條件都符合,下一週買。<b style='color:#c62828'>何時賣:買進後抱滿 26 週(半年)就賣,看下表「賣出日」</b>。<b>大盤沒轉強不要追</b>,勝率會從 90% 掉到 60%。6/6 持有中或出場中成績差不多。這個燈主要抓時機,挑哪一檔幫助不大,可以分散買幾檔。<br>🆚 <b>和大盤比</b>:抱半年平均 +19.0%,同一天買大盤 +14.9%,多賺 4.1%,贏大盤機率 64%。台股 ETF 只多 0.9%,買市值型就好。</div>")
    if on:
        o.append(f"<h4>🚀 這週亮燈 {len(b['lit'])} 檔</h4>" + tb(["名稱", "漲跌<br><small>日期</small>", "除權息日", "入帳日期", "急漲前一年", "近 4 週"], [f"<tr class=go data-c='{_h.escape(z[0])}' data-k='{z[2]}'>{nm(z)}{dy(z)}{dvtd(z[0])}{td(z[5])}{td(z[6])}</tr>" for z in b["lit"]]))
    if b["trk"]:
        sday = lambda z: pd.Timestamp(z[3]) + pd.Timedelta(days=7 * (B_HOLD + 1))             # 賣出日 = 買進週 + 26 週(那一週的週五)
        pil = lambda bg, t: f"<span style='display:inline-block;padding:1px 9px;border-radius:999px;background:{bg};color:#fff;font-weight:800;font-size:12px'>{t}</span>"
        def ex(z):
            n_ = B_HOLD + 1 - z[4]; d_ = f"<b style='font-size:14px;color:{'#c62828' if n_ <= 2 else 'inherit'}'>{sday(z):%Y/%m/%d}</b><br>"
            return d_ + (pil("#222", "🚨 該賣了") if n_ == 0 else pil("#6b7280", "已出場") if n_ < 0 else pil("#d95f00", f"⚠ 剩 {n_} 週") if n_ <= 2 else f"<small style='color:#666'>還有 {n_} 週</small>")
        due = [z for z in b["trk"] if z[4] == B_HOLD + 1]; soon = [z for z in b["trk"] if 0 < B_HOLD + 1 - z[4] <= 2]
        if due: o.append("<div class=bsl style='background:#222;border-color:#222;color:#fff'><b class=t>🚨 抱滿半年,該賣了:" + "、".join(f"{_h.escape(z[1])}({_h.escape(z[0])}){'' if z[7] is None else f' {z[7]:+.1f}%'}" for z in due) + "</b></div>")
        if soon: o.append("<div class=bsl style='background:#fff1e0;border-color:#d95f00;color:#8a3c00'><b>⚠ 兩週內到期:" + "、".join(f"{_h.escape(z[1])} {sday(z):%m/%d}" for z in soon) + "</b></div>")
        T_ = b.get("t") or []; bd = lambda z: T_[-z[4]] if 0 < z[4] <= len(T_) else ""        # 買進週 = 亮燈的下一週
        nw = f"{pd.Timestamp(b['d']) + pd.Timedelta(days=7):%m/%d}"
        gn = lambda z: td(None, "<b style='color:#a14a00'>剛買進</b><br><small style='color:#888'>" + nw + " 才有漲跌</small>") + td(None) + td(None) if z[4] <= 1 else td(z[7]) + td(z[8]) + td(z[9])
        o.append(f"<h4>⏱ 半年內亮過 {len(b['trk'])} 檔</h4>" + tb(["名稱", "賣出日", "買進後", "最大漲", "最大跌", "漲跌<br><small>日期</small>", "除權息日", "入帳日期", "亮燈週", "買進週"], [f"<tr class=go data-c='{_h.escape(z[0])}' data-k='{z[2]}'>{nm(z)}{td(-z[4], ex(z))}{gn(z)}{dy(z)}{dvtd(z[0])}{td(z[3].replace('-', ''), z[3].replace('-', '/'))}{td(bd(z).replace('-', ''), bd(z).replace('-', '/') or '—')}</tr>" for z in b["trk"]])
                 + "<div class=nt>日期是那一週的週五。亮燈後的下一週收盤當買價,用還原價格(含息)計算;剛買進那週還沒有漲跌,再下一週才有數字。<b>賣出日</b> = 買進後第 26 週的週五;到期後再保留 4 週,「買進後」算到賣出日。</div>")
    o.append(f"<h4>🧱 打底中 {len(b['bas'])} 檔<small class=nt>(觀察名單,還不能買)・點名稱看走勢</small></h4>")
    if b["bas"]:
        def prg(z):
            p = max(0, min(100, z[6] / z[7] * 100)) if z[7] else 0
            return f"<span class=bar><i style='width:{p:.0f}%'></i></span>" + (f"再漲 {z[8]:.1f}%" if z[8] > 0 else "漲幅夠了,等大盤")
        o.append(tb(["名稱", "漲跌<br><small>日期</small>", "除權息日", "入帳日期", "近一年", "打底多久", "離一年高點", "近 4 週", "下週要亮還差"], [f"<tr class=go data-c='{_h.escape(z[0])}' data-k='{z[2]}'>{nm(z)}{dy(z)}{dvtd(z[0])}{td(z[3])}{td(z[4], f'{z[4]} 週')}{td(z[5])}{td(z[6])}{td(z[8], prg(z))}</tr>" for z in b["bas"]])
                 + "<div class=nt>打底多久 = 連續幾週「比一年前漲不到 5%」。只有打底沒有用,回測成績和隨便買差不多,要等急漲加大盤轉強。</div>")
    else:
        o.append("<div class=nt>目前沒有。</div>")
    bt = lambda L: [f"<tr><td class=l>{a}</td>" + "".join(f"<td>{x}</td>" for x in t.split("|")) + "</tr>" for a, t in L]
    H = ["筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起", "賺 20% 以上"]
    o.append("<details><summary>📊 有沒有用?回測表(點開)</summary>" + tb(["抱半年"] + H, bt(BASE_BT), "") + "<h4>🆚 和大盤比</h4>" + tb(["同一天買賣", "筆數", "標的", "大盤", "多賺", "贏大盤機率", "標的勝率", "大盤勝率", "標的賺賠比", "大盤賺賠比", "多賺 2018 以前", "多賺 2019 起"], bt(BASE_VS), "")
             + "<div class=nt><b>賺的錢大部分是大盤給的</b>:同一天直接買大盤,半年也有 +14.9%。加權指數不含股息,半年大約少算 1~2%,所以實際多賺的比表上再少一點。台股 ETF 幾乎沒有贏大盤,亮燈時買市值型 ETF 就好;要贏大盤,過去主要靠台股主動基金,而且 2019 年以後才明顯。海外標的是和對應的國家或產業指數比(例如中國用 MSCI 中國、能源用全球能源),含息、美元計價;平均多賺 2.1%,但贏的機率只有 54%,差距不大。</div>"
             + "<h4>🌏 海外標的,大盤轉強要看哪一個?</h4>" + tb(["打底急漲後,抱半年", "筆數", "平均", "勝率", "賺賠比", "最差一成", "2018 以前", "2019 起"], bt(BASE_OV), "")
             + "<div class=nt>看加權指數比較準。只有當地漲、加權沒跟上時,勝率只有 55%。台股電子占比高,通常全球資金一起轉強時才會大漲,所以條件③海外也看加權指數。</div>"
             + "<h4>抱多久比較好</h4>" + tb(["三個條件都符合"] + H, bt(BASE_HD), "")
             + "<h4>21 波行情,每一波的成績</h4>" + tb(["開始", "筆數", "平均", "勝率", "大盤同期", "多賺", "同一週其他標的"], [f"<tr><td class=l data-v='{a}'>{a}</td>{td(n, n)}{td(r_)}{td(w, f'{w}%')}{td(m)}{td(round(r_ - m, 1))}{td(q)}</tr>" for (a, n, r_, w, q), m in zip(BASE_EP, BASE_MK)])
             + "<div class=nt style='margin-top:6px'><b>不要太相信 90%</b>:558 筆集中在 21 波行情,17 波賺、4 波賠,2020、2022、2023、2025 四波就占七成。和同一週的其他標的比,平均只多賺 2.1%;只看 ETF 還少 1.2%。抱一年的數字被最近幾年的大多頭拉高。"
               "買進後半年內,最多跌的中位數是 −1%,最差一成是 −9%。<br>資料是網頁名單內的 147 檔 ETF 和基金(2007 年起週資料),名單多半是現在近一年報酬排前面的,成績會偏好看。已扣成本 0.47%,基金實際申購手續費可能更高。以上是歷史統計/回測,不是投資建議。</div></details>")
    o.append(f"<div class=nt>{scope}。每天更新一次,只用已經收完的週線。</div></div>")
    o.append("<script>(function(){var R=document.getElementById('fdbs');if(!R)return;" + BASE_JS.replace('@@D@@', json.dumps({k: b.get(k) or [] for k in ('t', 'mv', 's', 'bn', 'bs')} | {'ld': max((b.get('dd') or {'': ''}).values()), 'th': {z[0]: z[8] for z in b['bas']}, 'li': {z[0]: z[3] if len(z[3:4]) and isinstance(z[3], str) else '' for z in b['lit'] + b['trk']}}, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')) + "R.addEventListener('click',function(e){var h=e.target.closest('table.so th');if(h){var t=h.closest('table'),i=h.cellIndex,d=h.classList.contains('d')?1:-1;"
             "[].forEach.call(t.querySelectorAll('th'),function(x){x.classList.remove('a','d')});h.classList.add(d>0?'a':'d');[].forEach.call(t.querySelectorAll('tr.ex'),function(x){x.remove()});var rs=[].slice.call(t.rows,1);rs.sort(function(a,b){var x=a.cells[i].dataset.v,y=b.cells[i].dataset.v,m=+x,n=+y;"
             "return d*(isNaN(m)||isNaN(n)||i==0?String(x).localeCompare(String(y)):m-n)});rs.forEach(function(r){r.parentNode.appendChild(r)});return}"
             "var r=e.target.closest('tr');if(r&&r.classList.contains('ex'))return;if(r&&r.classList.contains('go')){op(r);return}if(r&&!e.target.closest('a')&&r.rowIndex>0){var w=r.classList.contains('pk');[].forEach.call(r.closest('table').querySelectorAll('.pk'),function(x){x.classList.remove('pk')});if(!w)r.classList.add('pk')}})})();</script>")
    return "".join(o)


def chip(rows=None):
    """標頭用的小按鈕:點下去打開大表。市值型 / 高股息型估值燈「便宜」以下 → 紅色提示(抱 1 年分批買;回測 1 年勝率 93~96%)"""
    cheap = []
    for r in rows or []:
        x = r.get("fv") or {}
        if r.get("lev") or x.get("lv") is None or x["lv"] > 1: continue
        if x.get("cat", _cat(r["code"], r["name"], r.get("kind", "ETF"))) in ("市值型", "高股息型"): cheap.append(r)
    badge = ""
    if cheap:
        try:
            import fvlamp
            badge = fvlamp.buy_badge(f"🔔 便宜可分批買 {len(cheap)} 檔", "市值型 / 高股息型估值燈「便宜」以下(打算抱 1 年、分批買):" + "、".join(f"{r['code']} {r['name']}" for r in cheap)
                                     + "&#10;回測 2011~2026 持有 1 年:市值型 +32.3%、勝率 93%、賺賠比 8.5;高股息型 +25.5%、96%、3.1。便宜後 1 年內平均還會再跌約 12%,要分批")
        except Exception as e:
            print("基金卡:便宜提示失敗", e)
    try:                                                         # 打底起漲燈:亮燈 → 紅色提示(6/6 持有或出場都有效)
        bs = base_load()
        if bs and bs["lit"]:
            import fvlamp
            badge += fvlamp.buy_badge(f"🚀 打底起漲 {len(bs['lit'])} 檔", "打底一年沒漲、4 週忽然變強、大盤也轉強:" + "、".join(f"{x[0]} {x[1]}" for x in bs["lit"][:30])
                                      + "&#10;回測 2008~2025 持有半年 558 筆:平均 +19.0%、勝率 90%、賺賠比 4.00,集中在 21 波行情")
        dn = [z for z in (bs or {}).get("trk") or [] if z[4] == B_HOLD + 1]
        if dn: badge += "<span title='打底起漲抱滿半年,該賣了:" + "、".join(f"{z[0]} {z[1]}" for z in dn) + f"' style='display:inline-block;margin-left:5px;padding:0 8px;border-radius:999px;background:#222;color:#fff;font-size:11.5px;font-weight:800;vertical-align:1px'>🚨 到期 {len(dn)}</span>"
    except Exception as e:
        print("基金卡:打底起漲提示失敗", e)
    return ("<a href='#' class=fdopen style='padding:7px 12px;border-radius:999px;background:#f1ebf7;color:#6a2fb0;font-size:13px;font-weight:600;text-decoration:none' "
            "title='ETF / 基金績效排名:主動/被動、境內/境外、科技/非科技/債券、國家/區域,點開看大表'>📈 ETF / 基金" + badge + "</a>")


if __name__ == "__main__":
    import sys
    tx = None
    try:
        m = pd.read_pickle("/home/claude/lb/m.pkl"); tx = m["台股收盤價"].astype(float)
    except Exception:
        pass
    d = demo(tx)
    open(sys.argv[1] if len(sys.argv) > 1 else "fund_demo.html", "w").write(html(d, True))
    open("chip.html", "w").write(chip())
    print(len(d), "檔")


# ================= 高股息體檢 + 選股邏輯(2026-12-26)=================
# 選股邏輯:整理自投信 / 媒體公開資料(2026-12),指數規則會改版,以公開說明書為準
HD_LOGIC = {
    "0056": "從台灣 50 + 中型 100 成分股,挑「預測未來 1 年現金股利殖利率」最高的 50 檔,依殖利率加權;每半年換股、每次最多換 5 檔,成分股較穩定",
    "00878": "MSCI 台灣指數中先過 ESG 評級與爭議門檻,再挑高股息 30 檔;剔除各年殖利率排名後段的個股,降低景氣循環股波動",
    "00919": "市值前 300 大、流動性達標;5 月看「已宣告股利率」選股,12 月改看「預估股利率 + 前三季 EPS 成長」;依股利率加權,金融股比重較高",
    "00929": "聚焦有規模的高息科技股;2025 年底改版,成分股由 40 檔增為 50 檔,並納入生技醫療、數位雲端、綠能環保等產業",
    "00713": "股利率前 60%(且 < 30%),再看營運穩定度、ROE、價格動能、股利發放品質、獲利、營運現金流與波動度,以「整體波動度最小」配置權重(高息 + 低波)",
    "00918": "依股利率排序取前 33%,再依最近至多 15 次除息的「完成填息比率」排序,選前 30 檔(主打填息)",
    "00701": "上市普通股,看成交量、市值、獲利與現金股利穩定性,依加權波動度選 30 檔低波動股,市值加權,單檔 ≤ 20%、前 5 大 ≤ 60%",
    "00944": "市值前 300 大、流動性檢驗;近 1 年本業獲利、近 3 年有配息、有永續報告書;再依「動能指標」(離 52 週高點越近越好)+ 股利指標選 50 檔",
    "00934": "市值、流動性初篩,再用「股息、成長、品質」三因子綜合分數排序;4 月換股加重股息因子、9 月加重成長因子,並把個股填息能力納入",
    "00936": "聚焦中小型股,兼具高股息與 ESG;依預估股利率與現金股利總額算股利指標選 30 檔,每年 6、12 月調整",
    "00939": "高息 + 動能(方向;細節待補,以公開說明書為準)",
    "00946": "科技高息成長(方向;細節待補)",
    "00940": "價值高息(方向;細節待補)",
    "00900": "高股息,換股較積極、追當年高殖利率(方向;細節待補)",
    "00915": "重視股利品質(方向;細節待補)",
    "00731": "高股息搭配低波動(方向;細節待補)",
}


# 報酬兩項的回測(21 檔高股息 ETF 中當時已上市滿 78 週的,2019/9~2025/12 每 13 週一次,抱 52 週)
HD_RET_BT = [("成立年化 高於中位", "113", "+21.9%", "81%", "6.45", "−4%", "<b>+1.4%</b>", "+16.5%", "+23.8%"), ("成立年化 低於中位", "95", "+19.2%", "84%", "3.04", "−4%", "−1.7%", "+11.2%", "+21.3%"),
             ("近 1 年 高於中位", "113", "+20.0%", "80%", "5.00", "−4%", "<b>−0.5%</b>", "+15.4%", "+21.6%"), ("近 1 年 低於中位", "95", "+21.4%", "86%", "3.79", "−2%", "+0.6%", "+12.8%", "+23.7%"),
             ("全部", "208", "+20.6%", "83%", "4.48", "−4%", "0%", "+14.3%", "+22.6%")]


def hd_check(codes_names, rt=None, pxs=None):
    """高股息體檢:近 2 年(104 週)跌少 / 漲多 / 殖利率 / 穩定 / 填息 / 月賺賠比。回傳 HTML"""
    import html as _h
    import numpy as np
    import pandas as pd
    try:
        CH = json.load(open("docs/funds_ch.json", encoding="utf-8")); D = json.load(open("data/etf_divs.json", encoding="utf-8"))
    except Exception as e:
        print("高股息體檢:讀檔失敗", e); return ""
    T = pd.to_datetime(CH["t"]); b = CH.get("b", {}).get("加權指數")
    if not b: return ""
    B = pd.Series(b[1], index=T[b[0]:b[0] + len(b[1])], dtype=float)
    end = T[-1]; out = []
    for code, nm in codes_names:
        if code not in CH["s"] or code not in D: continue
        st, v = CH["s"][code]; w = pd.Series(v, index=T[st:st + len(v)], dtype=float).dropna()
        if len(w) < 105: continue
        x = w.iloc[-105:]; r4 = x.resample("4W").last().pct_change().dropna()
        m4 = B.reindex(x.index).ffill().resample("4W").last().pct_change().reindex(r4.index)
        up = r4[m4 > 0].mean() / m4[m4 > 0].mean(); dn = r4[m4 < 0].mean() / m4[m4 < 0].mean()
        rm = x.resample("ME").last().pct_change().dropna(); pr = rm[rm > 0].mean() / -rm[rm <= 0].mean() if (rm <= 0).any() else float("nan")
        mdd = float((x / x.cummax() - 1).min()); ret = float(x.iloc[-1] / x.iloc[0] - 1)
        dd = D[code]; dv = pd.Series({pd.Timestamp(a): q for a, q in dd.get("d", [])}, dtype=float)
        raw = pd.Series(dd.get("w", []), index=pd.date_range(dd.get("w0"), periods=len(dd.get("w", [])), freq="W-FRI"), dtype=float)
        ttm = dv[dv.index > end - pd.Timedelta(days=365)].sum() / raw.iloc[-1] if len(raw) else float("nan")
        ys = []
        for k in range(3):
            a, z = end - pd.Timedelta(days=365 * (k + 1)), end - pd.Timedelta(days=365 * k)
            if len(raw) and raw.index[0] <= a: ys.append(dv[(dv.index > a) & (dv.index <= z)].sum() / raw[(raw.index > a) & (raw.index <= z)].mean())
        d3 = dv[dv.index > end - pd.Timedelta(days=365 * 3)]
        cv = (np.std(ys) / np.mean(ys)) if len(ys) >= 2 and np.mean(ys) > 0 else (d3.std() / d3.mean() if len(d3) >= 4 else float("nan"))
        fl = []
        for t, _ in d3.items():
            pre = raw[raw.index < t]
            if len(pre) == 0 or t + pd.Timedelta(weeks=13) > end: continue
            fl.append(bool((raw[(raw.index >= t) & (raw.index <= t + pd.Timedelta(weeks=13))] >= pre.iloc[-1]).any()))
        fill = float(np.mean(fl)) if fl else float("nan")
        out.append(dict(code=code, nm=nm, up=up, dn=dn, pr=pr, mdd=mdd, ret=ret, ttm=ttm, cv=cv, fill=fill, nyr=len(ys)))
    if not out: return ""
    bret = float(B.iloc[-1] / B.reindex(T[-105:]).ffill().iloc[0] - 1)
    ok = lambda c: "<b class=hdok>✔</b>" if c else "<span class=hdno>—</span>"
    for o in out:
        o["k"] = [o["dn"] <= 0.5, o["up"] >= 0.7, o["ttm"] >= 0.07, o["cv"] == o["cv"] and o["cv"] <= 0.25, o["fill"] == o["fill"] and o["fill"] >= 0.9]
        o["n5"] = sum(o["k"])
    # 報酬兩項:成立迄今含息年化、近 1 年含息報酬,和表內高股息 ETF 的中位數比
    nn = lambda v: float("nan") if v is None else float(v)
    for o in out: o["an"], o["r1"], o["yr"] = (nn((rt or {}).get(o["code"], (None, None, 0))[0]), nn((rt or {}).get(o["code"], (None, None, 0))[1]), (rt or {}).get(o["code"], (None, None, 0))[2])
    med = lambda k: float(np.nanmedian([o[k] for o in out])) if any(o[k] == o[k] for o in out) else float("nan")
    man, mr1 = med("an"), med("r1")
    for o in out:
        o["k"] += [o["an"] >= man, o["r1"] >= mr1]; o["n"] = sum(o["k"])
    out.sort(key=lambda o: (-o["n"], o["dn"]))
    f = lambda v, s: "—" if v != v else s.format(v)
    trs = "".join(
        f"<tr><td class=l data-v='{_h.escape(o['nm'])}'><b>{_h.escape(o['nm'])}</b><small> {o['code']}</small></td><td data-v='{o['n'] + o['n5'] / 10}' title='體質 5 項符合 {o['n5']} 項,報酬 2 項符合 {o['n'] - o['n5']} 項'><b>{o['n']}</b>/7<br><small>體質 {o['n5']}・報酬 {o['n'] - o['n5']}</small></td>{pxtd(*(pxs or {}).get(o['code'], (None, None, '')))}{dvtd(o['code'])}"
        f"<td data-v='{-o['dn']:.3f}'>{f(o['dn'] * 100, '{:.0f}%')} {ok(o['k'][0])}</td><td data-v='{o['up']:.3f}'>{f(o['up'] * 100, '{:.0f}%')} {ok(o['k'][1])}</td>"
        f"<td data-v='{o['ttm']:.4f}'>{f(o['ttm'] * 100, '{:.1f}%')} {ok(o['k'][2])}</td><td data-v='{-(o['cv'] if o['cv'] == o['cv'] else 9):.3f}'>{f(o['cv'], '{:.2f}')} {ok(o['k'][3])}</td>"
        f"<td data-v='{o['fill'] if o['fill'] == o['fill'] else -1:.3f}'>{f(o['fill'] * 100, '{:.0f}%')} {ok(o['k'][4])}</td>"
        f"<td data-v='{o['an'] if o['an'] == o['an'] else -9:.4f}'>{f(o['an'] * 100, '{:+.1f}%')} {ok(o['k'][5])}<br><small>{o['yr']:.1f} 年</small></td><td data-v='{o['r1'] if o['r1'] == o['r1'] else -9:.4f}'>{f(o['r1'] * 100, '{:+.1f}%')} {ok(o['k'][6])}</td>"
        f"<td data-v='{o['pr'] if o['pr'] == o['pr'] else 0:.3f}'>{f(o['pr'], '{:.1f}')}</td><td data-v='{o['mdd']:.3f}'>{o['mdd'] * 100:.0f}%</td><td data-v='{o['ret']:.3f}'>{o['ret'] * 100:+.0f}%</td></tr>"
        for o in out)
    return ("<div id=fvhd class=hdbx data-cat=高股息型><div class=hdh>🩺 <b>高股息體檢:漲多、跌少、殖利率高又穩、含息年化又高?</b><small>(近 2 年,{n} 檔;點表頭排序)</small></div>".format(n=len(out))
            + "<div class=hdw><table class='fvtb hdt'><tr><th class=l>名稱</th><th>符合</th>" + PXTH + "<th>除權息日</th><th>入帳日期</th><th title='大盤下跌的月份,這檔平均跌了大盤的幾 %;越低越抗跌(門檻 ≤ 50%)'>跌少<br><small>下跌捕獲</small></th>"
              "<th title='大盤上漲的月份,這檔平均漲了大盤的幾 %;越高越跟得上(門檻 ≥ 70%)'>漲多<br><small>上漲捕獲</small></th><th title='近 12 個月配息 ÷ 現價(門檻 ≥ 7%)'>殖利率<br><small>近一年</small></th>"
              "<th title='近 3 年每年殖利率的變動係數(標準差 ÷ 平均),越小越穩(門檻 ≤ 0.25);不足 2 年改用每次配息金額'>配息<br><small>穩定度</small></th>"
              "<th title='近 3 年除息後 13 週內回到除息前價格的比例(門檻 ≥ 90%)'>填息率</th>"
              f"<th title='成立到現在,含息、換算成平均每年(門檻:高於表內中位數 {man * 100:.1f}%)。成立時間不同,只參考'>成立迄今<br><small>含息年化</small></th><th title='近 1 年含息報酬(門檻:高於表內中位數 {mr1 * 100:.1f}%)'>近 1 年<br><small>含息</small></th>"
              "<th title='近 2 年賺錢月份平均漲幅 ÷ 賠錢月份平均跌幅'>月<br>賺賠比</th><th>最大<br>回撤</th><th>含息<br>2 年</th></tr>"
            + trs + "</table></div>"
            + f"<details class=fvbx><summary>📖 怎麼看・回測驗證 ▾</summary><div><b>怎麼挑</b>:先看<b>跌少</b>和<b>配息穩定度</b>,再看殖利率和填息率;不要只挑殖利率最高或最近漲最多的。"
              "<b>回測驗證</b>(9 檔上市較久的高股息 ETF,2022/1~2024/6 對比 2024/7~2026/12):「跌少」會延續(前後兩段排名相關 0.53,前段跌少的後段最大回撤也較小,相關 −0.65);"
              "「漲多/跌少比」只有一點延續(0.58),但<b>對下一段報酬幾乎沒有預測力</b>(0.20);前一段報酬高的,下一段反而略差(−0.25)。"
              f"所以「漲多又跌少」很少同時成立:近 2 年大盤 {bret * 100:+.0f}%,{len(out)} 檔裡{'沒有一檔' if not sum(o['ret'] > bret for o in out) else f'''只有 {sum(o['ret'] > bret for o in out)} 檔'''}贏大盤。</div>"
              f"<div><b>報酬兩項</b>:成立迄今含息年化、近 1 年含息報酬,高於這 {len(out)} 檔的中位數({man * 100:.1f}%、{mr1 * 100:.1f}%)打 ✔。<b>回測:成立年化高的稍微有用,近 1 年高的沒有用</b>,所以挑的時候先看體質,同分再看成立年化。"
              "<div style='overflow-x:auto'><table style='border-collapse:collapse;font-size:12px;margin:4px 0'><tr>" + "".join(f"<th style='padding:3px 7px;text-align:{'left' if i == 0 else 'right'}'>{h}</th>" for i, h in enumerate(("之後 1 年含息", "筆數", "平均", "勝率", "賺賠比", "最差一成", "比同類", "2021 以前", "2022 起"))) + "</tr>"
              + "".join("<tr>" + "".join(f"<td style='padding:3px 7px;border-top:1px solid #eee;text-align:{'left' if i == 0 else 'right'};white-space:nowrap'>{x}</td>" for i, x in enumerate(r_)) + "</tr>" for r_ in HD_RET_BT)
              + "</table></div>2019/9 起每 13 週看一次,已扣成本 0.47%;各時點期間重疊,實際獨立的次數很少,只能參考。</div>"
              "<div><b>限制</b>:多數高股息 ETF 上市不到 3 年,樣本少;殖利率很高(> 12%)的可能含收益平準金或當年特別高的配息,未必能維持;"
              "體質 5 個門檻是好懂的篩選標準,不是回測最佳化;大盤用加權指數(不含息),上漲 / 下跌捕獲對 ETF 略為有利;只含現在還在交易的 ETF。歷史統計,不是投資建議。</div></details></div>")


# ================= 市值型 / 主動型 / 其他 ETF / 基金 體檢(2026-12-30)=================
# 回測:每 13 週看一次過去 2 年的指標、抱 52 週,和同基準、同時點的同類比(已扣成本 0.47%)。⭐ = 前後兩段都有用的項目
CK_USE = {"基金|台股": ("up", "win", "ex", "an"), "其他ETF|台股": ("up", "win", "ex"), "其他ETF|債券": ("dn", "mdd")}
CK_BT = {
    "基金": [("台股基金 ⭐ 4 項全中", "818", "+22.8%", "72%", "3.16", "−14%", "<b>+3.6%</b>", "+1.6% / +5.6%"), ("台股基金 ⭐ 2 項", "506", "+24.5%", "72%", "3.92", "−11%", "−0.1%", "+0.1% / −0.2%"), ("台股基金 ⭐ 0~1 項", "696", "+23.9%", "75%", "3.43", "−11%", "<b>−3.5%</b>", "−1.3% / −5.4%"),
             ("海外基金 同樣 4 項全中", "222", "+18.3%", "69%", "2.05", "−20%", "+1.9%", "+1.4% / +2.2%"), ("海外基金 0~1 項", "435", "+12.0%", "60%", "1.82", "−23%", "−0.2%", "−0.1% / −0.3%")],
    "其他ETF": [("台股 ⭐ 3 項全中", "89", "+46.8%", "83%", "4.54", "−6%", "<b>+5.0%</b>", "+1.7% / +6.4%"), ("台股 ⭐ 2 項", "51", "+31.4%", "78%", "3.79", "−15%", "+1.7%", "−0.1% / +3.8%"), ("台股 ⭐ 0~1 項", "67", "+35.4%", "84%", "5.33", "−4%", "<b>−7.9%</b>", "−1.7% / −11.8%"),
               ("債券 ⭐ 2 項全中", "102", "+2.1%", "65%", "1.00", "−8%", "<b>+1.7%</b>", "+3.9% / +0.6%"), ("債券 ⭐ 0 項", "100", "−0.7%", "47%", "0.95", "−15%", "<b>−1.3%</b>", "−3.2% / −0.5%")],
    "市值型": [("7 項符合 5 項以上", "178", "+22.1%", "81%", "3.05", "−7%", "−0.4%", "+0.1% / −0.8%"), ("7 項符合 0~2 項", "35", "+21.7%", "83%", "3.30", "−4%", "−1.9%", "−1.0% / −2.8%"), ("全部", "336", "+22.5%", "78%", "3.06", "−11%", "0%", "—")],
}
CK_TX = {
    "市值型": ("市值型體檢:誰最貼近、最能贏大盤?", "<b>市值型彼此差很小</b>:回測符合項目多的,下一年並沒有比較好。長期存就挑<b>規模大、費用低</b>的,不用為了排名換來換去。加權指數不含股息,所以「只贏一點點」不算真的贏。"),
    "主動型": ("主動型體檢:上市以來有沒有真的贏大盤?", "<b>主動型上市都不滿 2 年,沒辦法回測</b>,這張表只看最近半年(26 週),名次會變動很大,<b>只能觀察,不能當買進理由</b>。滿 2 年前先看「成立以來贏不贏基準」。"),
    "其他ETF": ("其他 ETF 體檢:同類裡誰比較強?", "用下面的按鈕切換分組,<b>不同類不能互比</b>。⭐ = 回測有用的項目:<b>台股看「漲多、常贏、贏基準」</b>;<b>債券看「跌少、回撤小」</b>;海外股、商品沒有一項穩定有用,✔ 只當描述。"),
    "基金": ("基金體檢:誰能一直贏大盤?", "⭐ = 回測有用的項目:<b>台股基金看「漲多、常贏、贏基準、成立年化」</b>,四項全中的下一年平均比同類多 3.6%;<b>近 1 年漲最多的沒有用</b>。海外基金差別很小,✔ 只當描述。"),
}


def _ck_group(cat, r):
    if cat == "市值型": return "台股"
    if cat == "主動型": return "債券・收益" if r["code"].endswith("D") else "台股" if r["bm"] == "加權指數" else "海外"
    if r.get("typ") == "債券型": return "債券"
    if r["bm"] == "加權指數": return "台股"
    return "商品・匯率" if re.search(r"期貨|美元指數|日圓", r["bm"]) else "海外" if cat == "基金" else "海外股"


def ck_tables(rs):
    """市值型 / 主動型 / 其他 ETF / 基金 各一張體檢表(切到那一類才顯示)"""
    import html as _h
    CH = json.load(open(CH_FILE, encoding="utf-8")); T = pd.to_datetime(CH["t"]); N = len(T)
    ser = lambda q: pd.Series(q[1], index=range(q[0], q[0] + len(q[1])), dtype=float).reindex(range(N))
    BM = {k: ser(v).ffill() for k, v in CH.get("b", {}).items()}; H = ""
    for cat in ("市值型", "主動型", "其他ETF", "基金"):
        new = cat == "主動型"; W, step = (26, 1) if new else (104, 4); O = []; short = []
        for r in rs:
            if r["fv"].get("cat") != cat or r["code"] not in CH["s"]: continue
            g = _ck_group(cat, r); bn = "美國綜合債券(AGG)" if g == "債券・收益" else r["bm"]; b = BM.get(bn); x = ser(CH["s"][r["code"]]).ffill(limit=3)
            if b is None: continue
            i = x.last_valid_index(); f0 = x.first_valid_index()
            if i - W < f0 or x.loc[i - W:i].isna().any() or b.loc[i - W:i].isna().any(): short.append(r["name"]); continue
            y, m = x.loc[i - W:i], b.loc[i - W:i]; q = y.iloc[::step].pct_change().dropna(); k = m.iloc[::step].pct_change().reindex(q.index); u, d = k > 0, k < 0
            if u.sum() < 3 or d.sum() < 3: short.append(r["name"]); continue
            ls = -q[q <= 0].mean() if (q <= 0).any() else float("nan"); a = r.get("a") or {}; nn = lambda v: float("nan") if v is None else float(v)
            o = dict(code=r["code"], nm=r["name"], g=g, bn=bn, etf=r["kind"] == "ETF", up=q[u].mean() / k[u].mean(), dn=q[d].mean() / k[d].mean(), win=float((q > k).mean()), ret=float(y.iloc[-1] / y.iloc[0] - 1), bret=float(m.iloc[-1] / m.iloc[0] - 1),
                     mdd=float((y / y.cummax() - 1).min()), pr=q[q > 0].mean() / ls, an=nn(a.get("v")), yr=a.get("y", 0), since=a["d"][:7].replace("-", "/") if a.get("p") else "", r1=nn(r["r"][5]))
            o["ex"] = o["ret"] - o["bret"]; o["px"] = (r["fv"].get("px"), r["r"][0], r["d"], dtol(r))
            if new: o["an"] = float(x[i] / x[f0] - 1); o["ax"] = o["an"] - float(b[i] / b[f0] - 1); o["yr"] = (i - f0) / 52
            O.append(o)
        if not O: continue
        for g in {o["g"] for o in O}:
            L = [o for o in O if o["g"] == g]; med = lambda k: float(np.nanmedian([o[k] for o in L])) if any(o[k] == o[k] for o in L) else float("nan"); M = {k: med(k) for k in ("up", "dn", "mdd", "an", "r1", "pr")}; use = CK_USE.get(f"{cat}|{g}", ())
            for o in L:
                o["k"] = dict(up=o["up"] >= M["up"], dn=o["dn"] <= M["dn"], win=o["win"] >= .5, ex=o["ex"] > 0, an=(o["ax"] > 0) if new else o["an"] >= M["an"], r1=(o["pr"] >= M["pr"]) if new else o["r1"] >= M["r1"], mdd=o["mdd"] >= M["mdd"])
                o["n"] = sum(map(bool, o["k"].values())); o["use"] = use; o["u"] = sum(bool(o["k"][k]) for k in use); o["alone"] = len(L) < 3
        gs = [g for g in ("台股", "海外", "海外股", "債券", "債券・收益", "商品・匯率") if any(o["g"] == g for o in O)]; g0 = gs[0]        # 不同組不能互比 → 預設只看第一組
        O.sort(key=lambda o: (-(o["u"] / len(o["use"]) if o["use"] else o["n"] / 7), -o["n"], -(o["an"] if o["an"] == o["an"] else -9)))
        f = lambda v, z: "—" if v != v else z.format(v); dv = lambda v: f"{v if v == v else -99:.4f}"
        def ok(o, k): return "<span class=hdno>—</span>" if not o["k"][k] else "<b title='回測有用的項目'>⭐</b>" if k in o["use"] else "<b class=hdok>✔</b>"
        def tr(o):
            sc = f"<b>{o['n']}</b>/7" + (f"<br><small>⭐ {o['u']}/{len(o['use'])}</small>" if o["use"] else "")
            e = o["ex"] * 100; ec = "#c0392b" if e > 0 else "#2e7d32"
            c = [f"<td class=l data-v='{_h.escape(o['nm'])}'><b>{_h.escape(o['nm'])}</b><small> {o['code']}</small>{f"<br><span class=ckg>{o['g']}</span>" if len(gs) > 1 else ''}{' <small>同組太少,沒得比</small>' if o['alone'] else ''}</td>", f"<td data-v='{(o['u'] / len(o['use']) if o['use'] else 0) * 10 + o['n'] / 10:.3f}'>{sc}</td>"]
            c.append(pxtd(*o["px"]))
            if cat != "基金": c.append(dvtd(o["code"]))
            c += [f"<td data-v='{dv(o['up'])}'>{f(o['up'] * 100, '{:.0f}%')} {ok(o, 'up')}</td>", f"<td data-v='{dv(-o['dn'])}'>{f(o['dn'] * 100, '{:.0f}%')} {ok(o, 'dn')}</td>", f"<td data-v='{dv(o['win'])}'>{o['win'] * 100:.0f}% {ok(o, 'win')}</td>",
                  f"<td data-v='{dv(o['ex'])}' title='比較基準:{_h.escape(o['bn'])},同期 {o['bret'] * 100:+.0f}%'><span style='color:{ec}'>{'贏' if e > 0 else '輸'} {abs(e):.{0 if abs(e) >= 1 else 1}f}%</span> {ok(o, 'ex')}</td>"]
            if new: c.append(f"<td data-v='{dv(o['ax'])}'><span style='color:{'#c0392b' if o['ax'] > 0 else '#2e7d32'}'>{'贏' if o['ax'] > 0 else '輸'} {abs(o['ax']) * 100:.{0 if abs(o['ax']) >= .01 else 1}f}%</span> {ok(o, 'an')}<br><small>本身 {o['an'] * 100:+.0f}%・{o['yr']:.1f} 年</small></td><td data-v='{dv(o['pr'])}'>{f(o['pr'], '{:.1f}')} {ok(o, 'r1')}</td>")
            else: c.append(f"<td data-v='{dv(o['an'])}'>{f(o['an'] * 100, '{:+.1f}%')} {ok(o, 'an')}<br><small>{'自 ' + o['since'] if o['since'] else f"{o['yr']:.1f} 年"}</small></td><td data-v='{dv(o['r1'])}'>{f(o['r1'] * 100, '{:+.1f}%')} {ok(o, 'r1')}</td>")
            c.append(f"<td data-v='{dv(o['mdd'])}'>{o['mdd'] * 100:.0f}% {ok(o, 'mdd')}</td>")
            if not new: c.append(f"<td data-v='{dv(o['pr'])}'>{f(o['pr'], '{:.1f}')}</td>")
            return f"<tr data-g='{o['g']}'{'' if o['g'] == g0 else ' style=display:none'}>" + "".join(c) + f"<td data-v='{dv(o['ret'])}'>{o['ret'] * 100:+.0f}%</td></tr>"
        pd_ = "近半年" if new else "近 2 年"; un = "週" if new else "月"
        th = ("<tr><th class=l>名稱</th><th>符合</th>" + PXTH + ("" if cat == "基金" else "<th>除權息日</th><th>入帳日期</th>") + f"<th title='基準上漲的{un},這檔平均漲了基準的幾 %;高於同組中位數打勾'>漲多<br><small>上漲捕獲</small></th><th title='基準下跌的{un},這檔平均跌了基準的幾 %,越低越抗跌;低於同組中位數打勾'>跌少<br><small>下跌捕獲</small></th>"
              f"<th title='{pd_}有幾成的{un}份贏過比較基準(50% 以上打勾)'>常贏<br><small>贏基準{un}數</small></th><th title='{pd_}含息報酬減掉比較基準(加權指數不含息);滑鼠移到數字上看是跟誰比'>贏基準<br><small>{pd_}</small></th>"
              + ("<th title='從上市到現在,比基準多賺或少賺多少'>成立以來<br><small>贏基準</small></th><th title='賺錢週平均漲幅 ÷ 賠錢週平均跌幅'>週<br>賺賠比</th>" if new else "<th title='成立到現在含息,換算成平均每年;高於同組中位數打勾'>成立迄今<br><small>含息年化</small></th><th title='近 1 年含息;高於同組中位數打勾'>近 1 年<br><small>含息</small></th>")
              + f"<th title='{pd_}從高點最多跌多少(週收盤);跌得比同組中位數少打勾'>最大<br>回撤</th>" + ("" if new else "<th title='賺錢月平均漲幅 ÷ 賠錢月平均跌幅'>月<br>賺賠比</th>") + f"<th>含息<br>{'半年' if new else '2 年'}</th></tr>")
        pl = "" if len(gs) < 2 else "<div class=ckp>" + "".join(f"<b{' class=on' if g == gs[0] else ''} data-g='{g}'>{g} {sum(o['g'] == g for o in O)}</b>" for g in gs) + f"<b data-g=''>全部 {len(O)}</b></div>"
        bt = "" if cat not in CK_BT else ("<div><b>回測:之後抱 1 年</b><div style='overflow-x:auto'><table style='border-collapse:collapse;font-size:12px;margin:4px 0'><tr>" + "".join(f"<th style='padding:3px 7px;text-align:{'left' if i == 0 else 'right'}'>{h}</th>" for i, h in enumerate(("條件", "筆數", "平均", "勝率", "賺賠比", "最差一成", "比同類", "前段 / 後段(比同類)"))) + "</tr>"
              + "".join("<tr>" + "".join(f"<td style='padding:3px 7px;border-top:1px solid #eee;text-align:{'left' if i == 0 else 'right'};white-space:nowrap'>{x}</td>" for i, x in enumerate(z)) + "</tr>" for z in CK_BT[cat])
              + "</table></div>看<b>「比同類」</b>那欄:平均報酬會受買進年份影響,不能直接互比。每 13 週看一次、抱 52 週,已扣成本 0.47%;期間互相重疊,實際獨立的次數不多。" + ("債券的結果主要來自 2021~2025 升息期(短天期跌比較少),降息時可能反過來。" if cat == "其他ETF" else "") + "</div>")
        ti, nt = CK_TX[cat]
        H += (f"<div class=hdbx data-cat={cat}><div class=hdh>🩺 <b>{ti}</b><small>({pd_},{len(O)} 檔;點表頭排序)</small></div><div class=ckn>{nt}</div>{pl}<div class=hdw><table class='fvtb hdt'>{th}{''.join(map(tr, O))}</table></div>"
              + "<details class=fvbx><summary>📖 怎麼看・回測驗證 ▾</summary><div><b>7 項</b>:漲多、跌少、常贏、贏基準、" + ("成立以來贏基準、週賺賠比" if new else "成立年化、近 1 年") + "、回撤小。「漲多、跌少、" + ("賺賠比" if new else "年化、近 1 年") + "、回撤」是和<b>同一組的中位數</b>比,所以一定約有一半打勾,不代表絕對的好壞。</div>" + bt
              + f"<div><b>限制</b>:加權指數不含息,對 ETF、基金略為有利;海外基準是美元計價,會受匯率影響;只含現在還在的,已下市或清算的不在內,結果偏好。" + (f"另有 {len(short)} 檔成立不到{'半年' if new else ' 2 年'},不評分:{_h.escape('、'.join(short[:14]))}{'…' if len(short) > 14 else ''}。" if short else "") + ("槓桿、反向 ETF 不列入。" if cat == "其他ETF" else "") + "歷史統計,不是投資建議。</div></details></div>")
    return H
