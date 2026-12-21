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


def _stats(s, b, years):
    end = s.index[-1]; st = end - pd.DateOffset(years=years)
    if s.index[0] > st + pd.Timedelta(days=7):
        return None
    x = s[s.index >= st]
    r = x.pct_change().dropna()
    n = (x.index[-1] - x.index[0]).days / 365.25
    ann = float((x.iloc[-1] / x.iloc[0]) ** (1 / n) - 1)
    sd = float(r.std() * np.sqrt(252))
    beta = None
    if b is not None:
        rb = b.reindex(x.index).ffill().pct_change()
        j = pd.concat([r, rb], axis=1, sort=True).dropna()
        if len(j) > 60 and j.iloc[:, 1].var() > 0:
            beta = float(j.iloc[:, 0].cov(j.iloc[:, 1]) / j.iloc[:, 1].var())
    return dict(ann=ann, sd=sd, lo=ann - sd, hi=ann + sd, beta=beta, sharpe=(ann - RF) / sd if sd else None)


def analyse(items, bench):
    """items: [dict(code,name,kind(ETF/基金),act(主動/被動),loc(境內/境外),bm(基準名),nav=Series)]"""
    out = []
    for it in items:
        s = it["nav"].dropna()
        b = bench.get(it["bm"])
        row = dict(code=it["code"], name=it["name"], kind=it["kind"], act=it["act"], loc=it["loc"], bm=it["bm"],
                   typ=it.get("typ", ""), geo=it.get("geo", ""), area=it.get("area", ""),
                   since=f"{s.index[0]:%Y-%m-%d}", nav=float(s.iloc[-1]), d=f"{s.index[-1]:%Y-%m-%d}",
                   r=[_ret(s, m) for _, m in PER], st={k: _stats(s, b, y) for k, y in WIN.items()})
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


def _etf_class(code, name):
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


def _cnyes_nav(cid):
    b = _get(f"https://fund.api.cnyes.com/fund/api/v1/funds/{urllib.request.quote(cid, safe=',')}/nav?format=chart")
    if not b: return None, {}
    try:
        it = json.loads(b)["items"]
        x = pd.Series(it["nav"], index=pd.to_datetime(it["tradeDate"], unit="s", utc=True).tz_convert("Asia/Taipei").tz_localize(None).normalize(), dtype=float)
        x = x[~x.index.duplicated()].sort_index().dropna()
        return (x[x > 0] if len(x) > 20 else None), it
    except Exception:
        return None, {}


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


def update(force=False):
    """每天抓一次:ETF(證交所清單 + Yahoo 含息價格)、基金(鉅亨網);各取近 1 年報酬前 100 名。回傳 analyse() 結果"""
    today = datetime.now(TPE_TZ).strftime("%Y-%m-%d")
    if not force and os.path.exists(CACHE):
        try:
            c = json.load(open(CACHE, encoding="utf-8"))
            if c.get("day") == today and c.get("rows"):
                return c["rows"]
        except Exception:
            pass
    t0 = time.time()
    bench = _bench()
    bm_of = lambda typ, area: "美國綜合債券(AGG)" if typ == "債券型" else "加權指數" if area == "台灣" else "MSCI 全球(ACWI)"
    items = []
    # ---- ETF ----
    try:
        b = _get("https://mis.twse.com.tw/stock/data/all_etf.txt")
        lst = {}
        for blk in json.loads(b)["a1"]:
            for m in blk.get("msgArray", []):
                lst[m["a"]] = m["b"]
        meta = {}
        b2 = _get("https://www.twse.com.tw/rwd/zh/ETFortune/ajaxProductsResult?response=json")
        if b2:
            for d in json.loads(b2).get("data", []):
                meta[d["stockNo"]] = d
        cand = []
        for code, name in lst.items():
            name = re.sub(r"\s*[\(（][^\)）]*(配息|收益平準金|保證|原名稱)[^\)）]*[\)）]?\s*$", "", name).strip()
            if code[-1] == "K" and code[:-1] in lst: continue    # 同一檔的外幣交易單位(例如 00657K)
            s = _yahoo(code + ".TW")
            if s is None: s = _yahoo(code + ".TWO")
            if s is None or (pd.Timestamp(today) - s.index[-1]).days > 20: continue      # 抓不到或已下市
            r1 = _ret(s, 12)
            cand.append((r1 if r1 is not None else -9, code, name, s, "槓桿" if code[-1] == "L" else "反向" if code[-1] == "R" else ""))
            time.sleep(0.15)
        cand.sort(key=lambda x: -x[0])
        norm = [c for c in cand if not c[4]]; levs = [c for c in cand if c[4]]
        for r1, code, name, s, lev in norm[:N_TOP] + levs:          # 一般 ETF 取前 100;槓桿/反向全部另外附上(預設不顯示,按鈕切換)
            act, loc, typ, geo, area = _etf_class(code, name)
            md = meta.get(code, {})
            lst_d = md.get("listingDate", "").replace(".", "-")
            items.append(dict(code=code, name=name, kind="ETF", act=act, loc=loc, typ=typ, geo=geo, area=area, bm=bm_of(typ, area), nav=s,
                              listed=lst_d, lev=lev))
        print(f"基金卡:ETF 清單 {len(lst)} 檔,有價格 {len(cand)} 檔,一般取前 {min(N_TOP, len(norm))} + 槓桿/反向 {len(levs)} 檔")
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
                                  bm=bm_of(typ, area), nav=s, cur=it.get("classCurrencyLocal") or "", cat=it.get("categoryAbbr") or "",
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
                r["r"][-1] = None; r["since_note"] = "走勢資料自 " + r["ch"]["t"][0] + " 起,成立迄今報酬不計"
        if it.get("cur"): r["cur"] = it["cur"]
        if it.get("ncls", 1) > 1: r["ncls"] = it["ncls"]
        if it.get("lev"): r["lev"] = it["lev"]
    os.makedirs("data", exist_ok=True); os.makedirs("docs", exist_ok=True)
    json.dump(dict(day=today, at=datetime.now(TPE_TZ).strftime("%Y-%m-%d %H:%M"), rows=[{k: v for k, v in r.items() if k != "ch"} for r in rows]),
              open(CACHE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(compact_ch(rows, bench, {it["code"]: it["nav"] for it in items}), open(CH_FILE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"基金卡:完成 {len(rows)} 檔,{time.time() - t0:.0f} 秒")
    return rows


def compact_ch(rows, bench, navs=None, days=760):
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
    return chip(), html(rows, False, "funds_ch.json", src)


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
.fdt .u{color:#d9534f}.fdt .d{color:#2e9e5b}.fdt .na{color:#bbb}
.fdr{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:6px;font-size:12.5px;background:#f6f1fb;border-radius:6px;padding:4px 8px}
.fdr input{font-size:12.5px;padding:1px 4px;border:1px solid #c9b3e0;border-radius:4px;background:var(--bg);color:var(--fg)}
.fdx{margin-top:4px;font-size:12px;color:var(--mut);background:#fbf8ff;border-left:3px solid #c9b3e0;border-radius:4px;padding:3px 8px;line-height:1.6}
.fdx span{display:inline-block;margin-left:10px;white-space:nowrap}.fdx b{color:var(--fg)}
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
.fdbig .fdb{width:min(1900px,98vw);margin:0;box-shadow:0 8px 30px rgba(0,0,0,.3)}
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
.fdsvg{width:100%;height:auto;display:block}
"""

JS = r"""
(function(){
var D=window.FD_DATA||[],DEF={kind:'ETF',lev:'不含',act:'全部',loc:'全部',typ:'全部',geo:'全部',w:'3年',sort:5,dir:-1,rs:'',re:''},st=JSON.parse(JSON.stringify(DEF));
var CHL=0;function loadCh(cb){if(D.every(function(r){return r.ch}))return cb();var m=document.getElementById('fdrmsg');if(m)m.textContent='讀取走勢資料中…';
 if(CHL)return;CHL=1;fetch((window.FD_CH_URL||'funds_ch.json')).then(function(x){return x.json()}).then(function(j){
  D.forEach(function(r){if(!j.t){r.ch=j[r.code]||null;return}var a=j.s[r.code];if(!a){r.ch=null;return}var i0=a[0],v=a[1],t=j.t.slice(i0,i0+v.length),bb=j.b[r.bm],b=null;
   if(bb)b=t.map(function(_,k){var q=i0+k-bb[0];return q>=0&&q<bb[1].length?bb[1][q]:null});r.ch={t:t,v:v,b:b};
   var c2=j.ds&&j.ds[r.code];if(c2){var d0=c2[0],dv=c2[1],dt=j.dt.slice(d0,d0+dv.length),db=j.db[r.bm],dbv=null;if(db)dbv=dt.map(function(_,k){var q=d0+k-db[0];return q>=0&&q<db[1].length?db[1][q]:null});r.dd={t:dt,v:dv,b:dbv}}});CHL=0;if(m)m.textContent='';cb()}).catch(function(){CHL=0;if(m)m.textContent='走勢資料讀取失敗,請重新整理'})}
function ds(x){return (x||'').replace(/-/g,'/')}
function pd_(x){var m=(x||'').trim().match(/^(\d{4})[\/\-.](\d{1,2})[\/\-.](\d{1,2})$/);if(!m)return '';return m[1]+'-'+('0'+m[2]).slice(-2)+'-'+('0'+m[3]).slice(-2)}
function idx(t,d){var k=-1;for(var i=0;i<t.length;i++){if(t[i]<=d)k=i;else break}return k}
function src(r){return r.dd&&st.rs>=r.dd.t[0]?r.dd:r.ch}
function rr(r){if(!st.rs||!st.re||!r.ch)return null;if(st.rs<r.ch.t[0])return null;var c=src(r),t=c.t,a=idx(t,st.rs),b=idx(t,st.re);if(a<0||b<=a)return null;return c.v[b]/c.v[a]-1}
function rb(r){if(!st.rs||!st.re||!r.ch)return null;var c=src(r);if(!c.b)return null;var t=c.t,a=idx(t,st.rs),b=idx(t,st.re);if(a<0||b<=a||!c.b[a]||c.b[b]==null)return null;return c.b[b]/c.b[a]-1}
var P=['今日','1月','3月','6月','9月','1年','2年','3年','5年','10年','成立'];
function pc(v,c){if(v==null)return "<td class='na"+(c||'')+"'>—</td>";return "<td class='"+(v>0?'u':v<0?'d':'')+(c||'')+"'>"+(v>0?'+':'')+(v*100).toFixed(1)+"%</td>"}
function nm(v,dg){return v==null?"<td class=na>—</td>":"<td>"+v.toFixed(dg)+"</td>"}
function rows(){return D.filter(function(r){return r.kind==st.kind&&(st.act=='全部'||r.act==st.act)&&(st.loc=='全部'||r.loc==st.loc)&&(st.typ=='全部'||r.typ==st.typ)&&(st.geo=='全部'||r.geo==st.geo)&&(st.lev=='含'||(st.lev=='只看'?!!r.lev:!r.lev))})}
function key(r,i){if(i==99)return rr(r);if(i<11)return r.r[i];var s=r.st[st.w];if(!s)return null;return [s.ann,s.sd,s.lo,s.beta,s.sharpe][i-11]}
function draw(){
 var lv=document.getElementById('fdv');if(lv)lv.style.display=st.kind=='ETF'?'':'none';
 var R=rows().slice();var i=st.sort;R.sort(function(a,b){var x=key(a,i),y=key(b,i);if(x==null)return 1;if(y==null)return -1;return (x-y)*st.dir});
 var cus=!!(st.rs&&st.re);
 var h="<table class=fdt><tr><th data-i=-1 style='width:22px'>#</th><th data-i=-1>名稱</th>"+(cus?"<th data-i=99 class=cus>自選區間"+(st.sort==99?(st.dir<0?' ▼':' ▲'):'')+"<small>"+ds(st.rs)+"~"+ds(st.re)+"</small></th><th data-i=-1 class=cus title='超額 = 本檔自選區間報酬 − 同期比較基準報酬。比較基準:投資台股 → 加權指數;海外股票 → MSCI 全球(ACWI);債券型 → 美國綜合債券(AGG)。正數 = 贏基準'>超額<small>vs 基準 ⓘ</small></th>":"")+P.map(function(p,k){return "<th data-i="+k+(k==0||k==5?" class=sep":"")+">"+p+(st.sort==k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')
  +["年化","標準差","±1σ 區間","β","夏普"].map(function(p,k){return "<th data-i="+(11+k)+(k==0?" class=sep":"")+">"+p+(st.sort==11+k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')+"</tr>";
 R.forEach(function(r,ix){var s=r.st[st.w],q=cus?rr(r):null,qb=cus?rb(r):null;
  h+="<tr class=r data-c='"+r.code+"'><td style='color:var(--mut);text-align:center'>"+(key(r,st.sort)==null?'':ix+1)+"</td><td title='"+r.name+(r.ncls?"(共 "+r.ncls+" 個級別,顯示歷史最長的一個)":"")+(r.since_note?"・"+r.since_note:"")+"'>"+r.name+"<small>"+r.code+"<span class='tg "+(r.act=='主動'?'a':'p')+"'>"+r.act+"</span><span class='tg "+(r.loc=='境內'?'i':'o')+"'>"+r.loc+"</span>"+(r.lev?"<span class='tg "+(r.lev=='槓桿'?'lv':'iv')+"'>"+r.lev+"</span>":"")+(r.typ?"<span class='tg t"+({'科技型':'1','非科技型':'2','債券型':'3'}[r.typ]||'')+"'>"+r.typ.replace('型','')+"</span>":"")+(r.area?"<span class='tg g'>"+r.area+"</span>":"")+"</small></td>"
   +(cus?(q==null?"<td class='na cus'>"+(r.ch&&st.rs<r.ch.t[0]?'未成立':'—')+"</td><td class=na>—</td>":pc(q,' cus b')+pc(qb==null?null:q-qb,' cus')):'')
   +r.r.map(function(v,k){return pc(v,k==0||k==5?' sep':'')}).join('')
   +(s?pc(s.ann,' sep')+"<td>"+(s.sd*100).toFixed(1)+"%</td><td>"+(s.lo>0?'+':'')+(s.lo*100).toFixed(1)+"% ~ "+(s.hi>0?'+':'')+(s.hi*100).toFixed(1)+"%</td>"+nm(s.beta,2)+nm(s.sharpe,2)
      :"<td class='na sep'>—</td><td class=na>—</td><td class=na>成立未滿 "+st.w+"</td><td class=na>—</td><td class=na>—</td>")+"</tr>"});
 if(!R.length)h+="<tr><td colspan=20 style='text-align:center;color:var(--mut)'>這個分類目前沒有標的</td></tr>";
 document.getElementById('fdtb').innerHTML=h+"</table>";
 document.getElementById('fdcnt').textContent=R.length+" 檔";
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
bind('#fdk','kind');bind('#fdv','lev');bind('#fda','act');bind('#fdl','loc');bind('#fdy','typ');bind('#fdg','geo');bind('#fdw','w');
document.getElementById('fdtb').addEventListener('click',function(e){var th=e.target.closest('th');if(th){var i=+th.dataset.i;if(i<0)return;if(st.sort==i)st.dir=-st.dir;else{st.sort=i;st.dir=-1}draw();return}
 var tr=e.target.closest('tr.r');if(tr){var c=tr.dataset.c;loadCh(function(){openM(c)})}});
// ---- 彈窗 ----
var cur=null,mode='nav',rg='3';
function openM(c){cur=D.filter(function(r){return r.code==c})[0];if(!cur)return;document.getElementById('fdm').classList.add('on');
 document.getElementById('fdmt').innerHTML="<b style='font-size:16px'>"+cur.name+"</b> <span style='color:var(--mut)'>"+cur.code+"・"+cur.kind+"・"+cur.act+"・"+cur.loc+"・成立 "+ds(cur.since)+"・"+(cur.typ||'')+"・"+(cur.area||'')+"・比較基準 "+cur.bm+"</span>";
 var s=cur.st[st.w];
 document.getElementById('fdms').innerHTML=[["最新淨值",cur.nav.toFixed(2)+" <small>("+ds(cur.d)+")</small>"],["近 1 年",f(cur.r[5])],["成立迄今",f(cur.r[10])],[st.w+" 年化",s?f(s.ann):'—'],[st.w+" 標準差",s?(s.sd*100).toFixed(1)+'%':'—'],["±1σ 區間",s?f(s.lo)+" ~ "+f(s.hi):'—'],["β",s&&s.beta!=null?s.beta.toFixed(2):'—'],["夏普",s&&s.sharpe!=null?s.sharpe.toFixed(2):'—']]
  .map(function(a){return "<div>"+a[0]+"<b>"+a[1]+"</b></div>"}).join('');
 chart()}
function f(v){return v==null?'—':"<span style='color:"+(v>0?'#d9534f':v<0?'#2e9e5b':'inherit')+"'>"+(v>0?'+':'')+(v*100).toFixed(1)+"%</span>"}
function chart(){
 var ch=cur.ch;if(!ch){document.getElementById('fdc').innerHTML="<div style='padding:40px;text-align:center;color:var(--mut)'>這檔沒有走勢資料</div>";return}var n=ch.t.length,k0=0;
 if(rg!='all'){var lim=new Date(ch.t[n-1]);lim.setFullYear(lim.getFullYear()-(+rg));var ls=lim.toISOString().slice(0,10);while(k0<n-1&&ch.t[k0]<ls)k0++}
 var T=ch.t.slice(k0),V=ch.v.slice(k0),B=ch.b?ch.b.slice(k0):null,A,Bb=null;
 if(mode=='nav'){A=V}else{A=V.map(function(v){return (v/V[0]-1)*100});if(B&&B[0])Bb=B.map(function(v){return v==null?null:(v/B[0]-1)*100})}
 var W=940,H=340,L=8,Rr=62,Tp=14,Bt=26,all=A.concat(Bb?Bb.filter(function(v){return v!=null}):[]);
 var lo=Math.min.apply(0,all),hi=Math.max.apply(0,all),pad=(hi-lo)*.06||1;lo-=pad;hi+=pad;
 var X=function(i){return L+(W-L-Rr)*i/Math.max(1,T.length-1)},Y=function(v){return Tp+(H-Tp-Bt)*(1-(v-lo)/(hi-lo))};
 var g="";for(var j=0;j<=4;j++){var v=lo+(hi-lo)*j/4,y=Y(v);g+="<line x1="+L+" x2="+(W-Rr)+" y1="+y+" y2="+y+" stroke='#e3e3e3'/><text x="+(W-Rr+4)+" y="+(y+4)+" font-size=11 fill='#666'>"+(mode=='nav'?v.toFixed(2):v.toFixed(0)+'%')+"</text>"}
 if(mode!='nav'){var y0=Y(0);g+="<line x1="+L+" x2="+(W-Rr)+" y1="+y0+" y2="+y0+" stroke='#999' stroke-dasharray='4 3'/>"}
 var p=function(arr,c,w,da){var d='',on=false;arr.forEach(function(v,i){if(v==null){on=false;return}d+=(on?'L':'M')+X(i).toFixed(1)+','+Y(v).toFixed(1);on=true});return "<path d='"+d+"' fill=none stroke='"+c+"' stroke-width='"+w+"'"+(da?" stroke-dasharray='"+da+"'":"")+"></path>"};
 var xl=[0,Math.floor(T.length/2),T.length-1].map(function(i,k){return "<text x="+X(i)+" y="+(H-8)+" font-size=11 fill='#666' text-anchor="+['start','middle','end'][k]+">"+ds(T[i])+"</text>"}).join('');
 var last=A[A.length-1];
 var svg="<svg class=fdsvg viewBox='0 0 "+W+" "+H+"'>"+g+(Bb?p(Bb,'#999',1.4,'5 3'):'')+p(A,'#7b3fb0',2)
  +"<text x="+(W-Rr+4)+" y="+(Y(last)+4)+" font-size=11 font-weight=700 fill='#7b3fb0'>"+(mode=='nav'?last.toFixed(2):(last>0?'+':'')+last.toFixed(1)+'%')+"</text>"+xl
  +"<line id=fdhx y1="+Tp+" y2="+(H-Bt)+" stroke='#888' stroke-dasharray='3 2' style='display:none'/><rect id=fdhr x="+L+" y="+Tp+" width="+(W-L-Rr)+" height="+(H-Tp-Bt)+" fill=transparent /></svg>"
  +"<div id=fdtip style='font-size:12px;color:var(--mut);min-height:16px'>"+(mode=='nav'?'淨值走勢':'累積報酬(紫=本檔、灰虛線='+cur.bm+')')+",滑鼠移到圖上看數字</div>";
 document.getElementById('fdc').innerHTML=svg;
 var sv=document.querySelector('#fdc svg'),hx=document.getElementById('fdhx');
 sv.addEventListener('mousemove',function(e){var r=sv.getBoundingClientRect(),x=(e.clientX-r.left)*W/r.width,i=Math.round((x-L)/(W-L-Rr)*(T.length-1));i=Math.max(0,Math.min(T.length-1,i));
  hx.setAttribute('x1',X(i));hx.setAttribute('x2',X(i));hx.style.display='';
  document.getElementById('fdtip').innerHTML=ds(T[i])+"・"+(mode=='nav'?"淨值 <b>"+V[i].toFixed(2)+"</b>":"本檔 <b>"+(A[i]>0?'+':'')+A[i].toFixed(1)+"%</b>"+(Bb&&Bb[i]!=null?"・"+cur.bm+" "+(Bb[i]>0?'+':'')+Bb[i].toFixed(1)+"%":""))})
}
document.querySelectorAll('#fdmm button').forEach(function(b){b.onclick=function(){mode=b.dataset.v;document.querySelectorAll('#fdmm button').forEach(function(x){x.classList.toggle('on',x==b)});chart()}});
document.querySelectorAll('#fdmr button').forEach(function(b){b.onclick=function(){rg=b.dataset.v;document.querySelectorAll('#fdmr button').forEach(function(x){x.classList.toggle('on',x==b)});chart()}});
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


def html(data, demo_flag=False, ch_url=None, src=""):
    """ch_url 有給:走勢資料另存檔案,點開時才下載(主頁不變大)"""
    rows = [{k: v for k, v in r.items() if k != "ch"} for r in data] if ch_url else data
    js_data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (f"<style>{CSS}</style><div class=fdbig id=fdbig><div class=fdb id=fdcard>"
            "<div class=fdh><b class=t>📈 基金 / ETF 績效分析</b>"
            + (f"<span style='background:#fff3d6;color:#9a6700;border-radius:4px;padding:1px 6px;font-size:12px;font-weight:700'>⚠ 示意資料,只看版面</span>" if demo_flag else "")
            + "<span class=fdtab id=fdk>" + "".join(f"<button data-v='{v}'{' class=on' if v == 'ETF' else ''}>{v}</button>" for v in ("ETF", "基金")) + "</span>"
            + "<span class=fdf id=fdv title='槓桿(代號 L,例如正2)/反向(代號 R,例如反1)ETF:預設不含;選「含」一起排名,選「只看」只列槓桿/反向'><button disabled style='cursor:default;color:var(--mut);background:var(--card)'>槓桿/反向</button>" + "".join(f"<button data-v='{v}'{' class=on' if v == '不含' else ''}>{v}</button>" for v in ("不含", "含", "只看")) + "</span>"
            + "<span class=fdf id=fda>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "被動", "主動")) + "</span>"
            + "<span class=fdf id=fdl>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "境內", "境外")) + "</span>"
            + "<span class=fdf id=fdy>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "科技型", "非科技型", "債券型")) + "</span>"
            + "<span class=fdf id=fdg>" + "".join(f"<button data-v='{v}'{' class=on' if v == '全部' else ''}>{v}</button>" for v in ("全部", "國家型", "區域型", "全球型")) + "</span>"
            + "<span style='font-size:12px;color:var(--mut)'>統計期間</span><span class=fdw id=fdw>" + "".join(f"<button data-v='{v}'{' class=on' if v == '3年' else ''}>{v}</button>" for v in WIN) + "</span>"
            + "<button id=fdreset title='篩選、統計期間、排序、自選區間全部回到預設(保留目前的 ETF / 基金)' style='border:1px solid #7b3fb0;background:var(--bg);color:#7b3fb0;border-radius:6px;padding:3px 10px;font-size:12.5px;font-weight:700;cursor:pointer'>↺ 恢復預設</button>"
            + "<span id=fdcnt style='font-size:12px;color:var(--mut);margin-left:auto'></span><button class=xx title='關閉(Esc)'>✕</button></div>"
            "<div class=fdr><b>📅 自選區間排名</b> 起 " + "".join(f"<span class=fdi><input id={i} placeholder='2026/01/01' inputmode=numeric size=10><button class=pk id={i}b title='開日曆選日期(也可以直接打字)'>🗓</button></span>" + (" 訖 " if i == "fdrs" else "") for i in ("fdrs", "fdre")) +
            "<button class=go id=fdrgo>排名</button><button id=fdrclr>清除</button>"
            "<span style='color:var(--mut)'>快速:</span><span id=fdrq>" + "".join(f"<button data-v='{v}'>{t}</button>" for v, t in (("ytd", "今年以來"), ("1", "近 1 月"), ("3", "近 3 月"), ("6", "近 6 月"), ("12", "近 1 年"))) + "</span>"
            "<span id=fdrmsg style='color:#d9534f'></span></div>"
            "<div class=fdx>ⓘ <b>超額</b> = 這檔在自選區間的報酬 − 同一段期間比較基準的報酬,正數代表贏過基準。比較基準依標的種類自動決定:"
            "<span>投資台股 → <b>加權指數</b>(未含息)</span><span>投資海外股票 → <b>MSCI 全球指數 ETF(ACWI)</b>(美元計價)</span><span>債券型 → <b>美國綜合債券 ETF(AGG)</b>(美元計價)</span></div>"
            "<div class=fdsc id=fdtb></div>"
            f"<div class=fdn>報酬為淨值報酬(含息再投入依資料來源而定);年化、標準差、β、夏普依右上「統計期間」計算,±1σ 區間 = 年化報酬 ± 年化標準差(約 68% 的年度落在此範圍);"
            f"{src}β:投資台股對加權指數、海外股票對 MSCI 全球(ACWI)、債券型對美國綜合債券(AGG);類型:科技型(科技、半導體、AI…)、非科技型(高股息、價值、金融、醫療…)、債券型;市場:國家型(單一國家)、區域型(亞洲、歐洲、新興市場…)、全球型;夏普無風險利率 {RF:.1%}。點標題排序,點一列看走勢圖。自選區間:近 2 年內用每日淨值(從起日收盤算到訖日收盤;遇假日用前一個交易日),更早用週資料;超額 = 本檔區間報酬 − 同期比較基準(台股:加權指數、海外股票:MSCI 全球 ACWI、債券:美國綜合債券 AGG)。</div></div></div>"
            "<div class=fdm id=fdm><div class=fdmb><div class=fdmh><span id=fdmt></span><button class=x>✕</button></div>"
            "<div class=fdms id=fdms></div>"
            "<div class=fdmh><span class=fdtab id=fdmm><button data-v=nav class=on>淨值</button><button data-v=ret>累積報酬</button></span>"
            "<span class=fdf id=fdmr>" + "".join(f"<button data-v='{v}'{' class=on' if v == '3' else ''}>{t}</button>" for v, t in (("1", "1年"), ("3", "3年"), ("5", "5年"), ("10", "10年"), ("all", "成立"))) + "</span></div>"
            "<div id=fdc></div></div></div>"
            + (f"<script>window.FD_CH_URL={json.dumps(ch_url)};</script>" if ch_url else "")
            + f"<script>window.FD_DATA={js_data};</script><script>{JS}</script>")


def chip():
    """標頭用的小按鈕:點下去打開大表"""
    return ("<a href='#' class=fdopen style='padding:7px 12px;border-radius:999px;background:#f1ebf7;color:#6a2fb0;font-size:13px;font-weight:600;text-decoration:none' "
            "title='ETF / 基金績效排名:主動/被動、境內/境外、科技/非科技/債券、國家/區域,點開看大表'>📈 ETF / 基金</a>")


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
