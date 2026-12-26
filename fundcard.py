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
            if c.get("day") == today and c.get("ver") == CACHE_VER and c.get("rows"):
                return c["rows"]
        except Exception:
            pass
    t0 = time.time()
    bench = _bench()
    bm_of = lambda typ, area: "美國綜合債券(AGG)" if typ == "債券型" else "加權指數" if area == "台灣" else "MSCI 全球(ACWI)"
    items = []; prem = {}; units = {}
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
        cand = []
        for code, name in lst.items():
            name = re.sub(r"\s*[\(（][^\)）]*(配息|收益平準金|保證|原名稱)[^\)）]*[\)）]?\s*$", "", name).strip()
            if code[-1] == "K" and code[:-1] in lst: continue    # 同一檔的外幣交易單位(例如 00657K)
            s, cl, dv = _yahoo_full(code + ".TW")
            if s is None: s, cl, dv = _yahoo_full(code + ".TWO")
            if s is None or (pd.Timestamp(today) - s.index[-1]).days > 20: continue      # 抓不到或已下市
            r1 = _ret(s, 12)
            cand.append((r1 if r1 is not None else -9, code, name, s, "槓桿" if code[-1] == "L" else "反向" if code[-1] == "R" else "", cl, dv))
            time.sleep(0.15)
        cand.sort(key=lambda x: -x[0])
        norm = [c for c in cand if not c[4]]; levs = [c for c in cand if c[4]]
        top = norm[:N_TOP]; have = {c[1] for c in top}
        extra = [c for c in norm[N_TOP:] if _cat(c[1], c[2]) in ("市值型", "高股息型", "主動型") and c[1] not in have]   # 市值型 / 高股息型 / 主動型一律列入,不受前 100 名限制
        for r1, code, name, s, lev, cl, dv in top + extra + levs:   # 一般 ETF 取前 100;槓桿/反向全部另外附上(預設不顯示,按鈕切換)
            act, loc, typ, geo, area = _etf_class(code, name)
            md = meta.get(code, {})
            lst_d = md.get("listingDate", "").replace(".", "-")
            items.append(dict(code=code, name=name, kind="ETF", act=act, loc=loc, typ=typ, geo=geo, area=area, bm=bm_of(typ, area), nav=s,
                              listed=lst_d, lev=lev, close=cl, divs=dv))
        print(f"基金卡:ETF 清單 {len(lst)} 檔,有價格 {len(cand)} 檔,一般取前 {min(N_TOP, len(norm))} + 三類補列 {len(extra)} + 槓桿/反向 {len(levs)} 檔")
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
    json.dump(dict(day=today, ver=CACHE_VER, at=datetime.now(TPE_TZ).strftime("%Y-%m-%d %H:%M"), rows=[{k: v for k, v in r.items() if k != "ch"} for r in rows]),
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
    return chip(rows), html(rows, False, "funds_ch.json", src)



# ================= 估值・股息・存股(ETF 分市值型 / 高股息型 / 主動型)=================
CACHE_VER = 4                                # 改了計算方式就 +1,當天快取會重抓(例如分割還原)
MKR = re.compile(r"台灣50|臺灣50|台50|領袖50|ESG永續|公司治理|加權|中型100|智慧50|低碳50|Smart|市值")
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


def _desplit(x, lo=0.55, hi=1.8):
    """Yahoo 有時沒有還原分割(例如 0053 分割後價格從 214 變 23):單日漲跌超過 ×1.8 / ×0.55 視為分割,把之前的價格除以倍數。回傳 (還原後序列, [(日期, 倍數)])"""
    if x is None or len(x) < 3: return x, []
    r = (x.shift(1) / x).dropna(); ev = [(d, float(v)) for d, v in r.items() if v >= hi or v <= lo]
    if not ev: return x, []
    y = x.copy()
    for d, k in ev:
        y[y.index < d] = y[y.index < d] / k
    return y, ev


def _yahoo_full(sym):
    """含息價格(報酬用)+ 原始收盤(殖利率/填息用)+ 股息紀錄"""
    b = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2={int(time.time()) + 86400}&interval=1d&events=div")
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
        if not re.search(r"[LR]\.TWO?$", sym):                   # 槓桿/反向不處理(本來就會大漲大跌)
            x, _ = _desplit(x); cl, ev = _desplit(cl)
            for d, k in ev:                                       # 分割前的股息也要跟著除
                if len(dvs): dvs[dvs.index < d] = dvs[dvs.index < d] / k
            if ev: print(f"基金卡:{sym} 偵測到分割 " + "、".join(f"{d:%Y-%m-%d} ×{k:.2f}" for d, k in ev) + ",已還原")
        return (x if len(x) > 20 else None), cl, dvs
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
    """受益權單位數:每天存一次,算近 1 個月(約 20 個交易日)變化"""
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
        if len(a) >= 21 and a[-21][1]: out[c] = (a[-1][1] / a[-21][1] - 1) * 100
    return out


FV_LV = [("很便宜", "#0a7d32", "#fff", "適合分批加碼"), ("便宜", "#d9f2df", "#0a6b2c", "適合分批加碼"), ("合理", "#eef0f3", "#555", "照常持有"),
         ("偏高", "#fff0dd", "#b35300", "不追、不加碼"), ("非常高", "#ffd9b3", "#a04500", "不追、不加碼")]


def value_html(rows):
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
    rs = [r for r in rows if r.get("fv") and not r.get("lev")]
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
        HDX = hd_check([(r["code"], r["name"]) for r in rs if r["fv"].get("cat") == "高股息型"])
    except Exception as e:
        print("高股息體檢失敗", e); HDX = ""
    HDX = ("<style>.hdbx{display:none;margin:6px 0 8px;border:2px solid #e8590c;border-radius:12px;background:#fffaf5;padding:6px 10px}.hdh{font-size:14px;color:#b34700;margin-bottom:4px}.hdh small{color:#888;font-weight:400}"
           ".hdw{overflow-x:auto;-webkit-overflow-scrolling:touch}.hdt{border-collapse:collapse;font-size:12.5px;width:100%}.hdt th{cursor:pointer;background:#fdebd9;padding:3px 6px;white-space:nowrap;font-size:12px}"
           ".hdt td{padding:3px 6px;border-bottom:1px solid #f1e3d3;text-align:right;white-space:nowrap}.hdt td.l,.hdt th.l{text-align:left}.hdt small{color:#888}.hdok{color:#1e8e3e}.hdno{color:#ccc}</style>"
           + HDX + "<script>(function(){var t=document.querySelector('.hdt');if(!t)return;[].forEach.call(t.rows[0].cells,function(h,i){h.onclick=function(){var rs=[].slice.call(t.rows,1),d=h.dataset.d=h.dataset.d==='1'?'-1':'1';"
           "rs.sort(function(a,b){var x=a.cells[i].dataset.v,y=b.cells[i].dataset.v,nx=parseFloat(x),ny=parseFloat(y);return (isNaN(nx)||isNaN(ny)?String(x).localeCompare(y):nx-ny)*(d==='1'?-1:1)});"
           "rs.forEach(function(r){t.tBodies[0].appendChild(r)})}})})()</script>") if HDX else ""
    def premc(p):
        if p is None or p != p: return "<td data-v='-9999'><small class=fvmut>—</small></td>"
        col, tag = ("#c0392b", "<br><small style='color:#c0392b'>溢價偏高</small>") if p > 1 else ("#1e8e3e", "<br><small style='color:#1e8e3e'>折價</small>") if p < -1 else ("#555", "")
        return f"<td data-v='{p:.3f}' style='color:{col};font-weight:{700 if abs(p) > 1 else 400}'>{p:+.2f}%{tag}</td>"
    TC = {"市值型": "tm", "高股息型": "th", "主動型": "ta", "其他ETF": "to", "基金": "tf"}
    FQV = {"月": 12, "雙月": 6, "季": 4, "半年": 2, "年": 1, "不配息": 0}
    tr = ""; cnt = {}; cheap = {}; dear = {}
    for r in sorted(rs, key=lambda z: (CAT_ORDER[z["fv"]["cat"]], -(z["r"][5] or -9))):
        x = r["fv"]; e = r["kind"] == "ETF"; cat = x["cat"]; lv = x.get("lv")
        cnt[cat] = cnt.get(cat, 0) + 1
        if lv in (0, 1): cheap[cat] = cheap.get(cat, 0) + 1
        if lv in (3, 4): dear[cat] = dear.get(cat, 0) + 1
        P = x.get("P")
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
                f"<td data-v='{x['px']:.4f}'><b>{x['px']:,.2f}</b></td>{premc(x.get('prem') if e else None)}{lvc}{fair}"
                + (num(x.get("yl"), "{:.1f}%") if e else "<td data-v='-9999'>—</td>")
                + (f"<td data-v='{FQV.get(fq, -1)}'>{(fq + '配') if fq and fq != '不配息' else (fq or '—')}</td>" if e else "<td data-v='-9999'>—</td>")
                + pc(R[5]) + pc(R[7]) + vs(v3)
                + ("<td data-v='-9999'>—</td>" if dh is None else f"<td data-v='{dh:.3f}' style='color:{'#c0392b' if dh > -0.5 else '#1a5fb4'}'>{'新高' if dh > -0.5 else f'{dh:.0f}%'}</td>")
                + "<td class=fvar>▾</td></tr>")
        # ---- 細項(點一下展開)----
        it = []
        if P:
            it.append(("估值價格(年線乖離)", " / ".join(f"{n} {'—' if p is None else f'{p:,.2f}'}" for (n, _, _, _), p in zip(FV_LV, P))))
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
            if yrs: it.append(("近 5 年股息(元)", "、".join(f"{y}:{v:.2f}" for y, v in yrs) + f"・平均 {x.get('avg', 0):.2f}"))
            if x.get("ylo") is not None: it.append(("殖利率區間 μ±1σ", f"{x['ylo']:.1f}% ~ {x['yhi']:.1f}%"))
            if x.get("exd"):
                it.append(("除息 / 填息", f"上次 {x['exd'][5:].replace('-', '/')}・" + (f"{x['fill']} 天填息" if x.get("fill") is not None else f"尚未填息({x.get('fill_wait', 0)} 天)")
                           + (f"・下次約 {x['nxm']} 月" if x.get("nxm") else "")))
            if v1 is not None: it.append(("vs 0050 1 年", f"{'贏' if v1 > 0 else '輸'} {abs(v1):.1f}%"))
            if x.get("prem") is not None: it.append(("折溢價", f"{x['prem']:+.2f}%" + ("  ⚠ 溢價 >1%,買貴了" if x["prem"] > 1 else "")))
            it.append(("資金流入(1 月)", "累積中(滿 1 個月才有)" if x.get("flow") is None else f"{x['flow']:+.1f}%"))
        it.append(("含息報酬 5 年 / 年化", ("—" if R[8] is None or R[8] != R[8] else f"{R[8] * 100:+.1f}%") + " / " + ("—" if a5 is None else f"{a5:.1f}%")))
        st3 = (r.get("st") or {}).get("3年") or (r.get("st") or {}).get("1年")
        it.append(("風險", f"最大回檔 {x.get('mdd', 0):.0f}%" + (f"・夏普 {st3['sharpe']:.2f}・波動 {st3['sd'] * 100:.0f}%" if st3 else "")))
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
        kch = f"<div class=fvk data-c='{r['code']}'><small class=fvmut>走勢圖載入中…</small></div><div class=fvlk>{lk}</div>"
        det = ("<tr class=fvd style='display:none'><td colspan=12>" + kch + "<div class=fvdg>"
               + f"<div class=fvdi style='grid-column:1/-1'><b style='font-size:14px;font-weight:800'>{nm_}</b> <small style='color:#888'>{r['code'] if e else _h.escape(r.get('cur', ''))}</small></div>"
               + "".join(f"<div class=fvdi><span>{a}</span><b>{b if a == '選股邏輯' else _h.escape(b)}</b></div>" for a, b in it) + hs + "</div></td></tr>")
        tr += main + det
    calc_codes = [r["code"] for r in sorted(rs, key=lambda z: (CAT_ORDER[z["fv"]["cat"]], z["code"])) if r["fv"]["cat"] in ("市值型", "高股息型", "主動型")]
    nmap = {r["code"]: r["name"] for r in rs}
    yl = {r["code"]: round(r["fv"].get("yl") or 0, 3) for r in rs if r["kind"] == "ETF"}
    opts = "".join(f"<option value='{c}'{' selected' if c == '0050' else ''}>{c} {_h.escape(nmap[c])}</option>" for c in calc_codes)
    lvl = "".join(f"<span class=fvlv style='background:{b};color:{f};font-size:11.5px;margin-right:4px'>{t}</span><small style='margin-right:10px'>{a}</small>" for t, b, f, a in FV_LV)
    # 高股息 vs 0050(3 年):讓提醒文字跟著資料走
    hd3 = [(r["r"][7] - b50[7]) * 100 for r in rs if r["fv"]["cat"] == "高股息型" and b50 and r["r"][7] is not None and b50[7] is not None]
    hdn = (f"近 3 年有資料的 {len(hd3)} 檔高股息 ETF," + (f"全部輸 0050(差 {-max(hd3):.0f}~{-min(hd3):.0f} 個百分點)" if hd3 and max(hd3) < 0 else f"{sum(1 for v in hd3 if v < 0)} 檔輸 0050")
           + ";回測 0056 從 2007 年起任選 3 年,只有約 4 成贏過 0050。高股息適合要穩定現金流、怕波動的人。") if hd3 else ""
    js = ("(function(){var CNT=" + json.dumps(cnt) + ",CH=" + json.dumps(cheap) + ",DR=" + json.dumps(dear) + ",YL=" + json.dumps(yl) + ",PICK=['0050','0056','00878'].filter(function(c){return YL[c]!==undefined}),"
          "COL=['#6a3fb5','#e8590c','#1a7f37','#1a5fb4','#c2255c','#8a6d00'],D=null;"
          "function q(s){return document.querySelector(s)}function qa(s){return [].slice.call(document.querySelectorAll(s))}"
          "function sh(f){var hb=document.getElementById('fvhd');if(hb)hb.style.display=(f==='高股息型')?'block':'none';var et=['市值型','高股息型','主動型','其他ETF'];qa('#fvt tr.fvd').forEach(function(r){r.style.display='none'});qa('#fvt tr.fvm').forEach(function(r){r.classList.remove('op')});F=f;var w=(q('#fvq').value||'').trim().toLowerCase().split(/\\s+/).filter(Boolean),n=0;qa('#fvt tr[data-t]').forEach(function(r){var t=r.dataset.t,s=r.dataset.s||'',ok=w.length?w.every(function(x){return s.indexOf(x)>=0}):(f==='ETF'?et.indexOf(t)>=0:t===f);r.style.display=ok?'':'none';if(ok)n++});q('#fvqn').textContent=w.length?(n?'找到 '+n+' 檔(搜尋全部類型)':'找不到符合的,試試代號或名稱的一部分'):'';q('#fvtabs').classList.toggle('dim',w.length>0);"
          "var ks=f==='ETF'?et:[f],a=0,b=0;ks.forEach(function(k){a+=CH[k]||0;b+=DR[k]||0});"
          "q('#fvsum').innerHTML=\"<span style='background:#0a7d32;color:#fff'>🟢 偏便宜・適合分批加碼 \"+a+\" 檔</span><span style='background:#fff0dd;color:#b35300;border:1px solid #f2c27a'>🟠 偏高・不追 \"+b+\" 檔</span><span style='background:#eef0f3;color:#555'>點「估值燈」表頭可以把便宜的排到最前面</span>\";"
          "q('#fvhdn').style.display=f==='高股息型'&&q('#fvhdn').textContent.length>3?'block':'none'}"
          "var F='ETF';q('#fvq').oninput=function(){sh(F)};q('#fvqx').onclick=function(){q('#fvq').value='';sh(F);q('#fvq').focus()};q('#fvtabs').onclick=function(e){var b=e.target.closest('b');if(!b)return;q('#fvq').value='';qa('#fvtabs b').forEach(function(x){x.classList.toggle('on',x===b)});sh(b.dataset.f)};sh('ETF');"
          "q('#fvt').onclick=function(e){if(e.target.closest('a,summary,details,.fvk'))return;var m=e.target.closest('tr.fvm');if(m){var d=m.nextElementSibling;var o=d.style.display!=='none';d.style.display=o?'none':'table-row';m.classList.toggle('op',!o);if(!o)kd(d.querySelector('.fvk'));return}};"
          # 細項走勢圖:近 5 年週收盤 + 48 週均線 + 估值帶(很便宜 ~ 非常高)
          "function kd(el){if(!el)return;if(!D){window.FV_LOAD&&window.FV_LOAD();el._w=1;return}var c=el.dataset.c,s=D.s[c];if(!s){el.innerHTML='<small class=fvmut>沒有走勢資料</small>';return}"
          "var T=D.t,v=s[1],t=T.slice(s[0],s[0]+v.length),n=v.length,ma=[],dev=[];for(var i=0;i<n;i++){if(i>=47){var a=0;for(var j=i-47;j<=i;j++)a+=v[j];a/=48;ma.push(a);dev.push(v[i]/a-1)}else ma.push(null)}"
          "var dv=dev.slice(-260),mu=0,sd=0;dv.forEach(function(x){mu+=x});mu/=dv.length||1;dv.forEach(function(x){sd+=(x-mu)*(x-mu)});sd=Math.sqrt(sd/(dv.length||1));"
          "var sm=window.innerWidth<700,st=Math.max(0,n-261),W=sm?520:900,H=sm?300:250,L=sm?40:48,Rm=sm?84:86,Tp=10,B=22,vv=v.slice(st),tt=t.slice(st),mm=ma.slice(st),N=vv.length,lo=1e9,hi=-1e9,ok=dv.length>=104;"
          "var bands=[-2,-1,0,1,2].map(function(k){return mm.map(function(m){return m==null?null:m*(1+mu+k*sd)})});"
          "vv.forEach(function(x){lo=Math.min(lo,x);hi=Math.max(hi,x)});if(ok)bands.forEach(function(b){b.forEach(function(x){if(x!=null){lo=Math.min(lo,x);hi=Math.max(hi,x)}})});lo*=0.97;hi*=1.03;"
          "var X=function(i){return L+i*(W-L-Rm)/Math.max(1,N-1)},Y=function(x){return Tp+(H-Tp-B)*(hi-x)/(hi-lo)};"
          "var P=function(a){var d='',f=0;a.forEach(function(x,i){if(x==null){f=0;return}d+=(f?'L':'M')+X(i).toFixed(1)+','+Y(x).toFixed(1);f=1});return d},g='';"
          "for(var k=0;k<=4;k++){var y=Tp+(H-Tp-B)*k/4,val=hi-(hi-lo)*k/4;g+=\"<line x1='\"+L+\"' x2='\"+(W-Rm)+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#f0f0f0'></line><text x='\"+(L-4)+\"' y='\"+(y+4)+\"' text-anchor='end' font-size='10' fill='#999'>\"+val.toFixed(val<100?1:0)+\"</text>\"}"
          "for(var i=1;i<N;i++)if(tt[i].slice(0,4)!==tt[i-1].slice(0,4))g+=\"<line x1='\"+X(i)+\"' x2='\"+X(i)+\"' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#eee'></line><text x='\"+(X(i)+2)+\"' y='\"+(H-6)+\"' font-size='10' fill='#999'>\"+tt[i].slice(0,4)+\"</text>\";"
          "var BC=['#0a7d32','#6cc28a','#999','#f2a65a','#d9480f'],BN=['很便宜','便宜','合理','偏高','非常高'];"
          "if(ok){g+=\"<path d='\"+P(bands[0])+'L'+P(bands[1]).slice(1).split('L').reverse().join('L')+\"' fill='rgba(10,125,50,.06)'></path>\";"
          "bands.forEach(function(b,k){g+=\"<path d='\"+P(b)+\"' fill='none' stroke='\"+BC[k]+\"' stroke-width='1' stroke-dasharray='\"+(k==2?'0':'4 3')+\"'></path>\";var lv=b[N-1];if(lv!=null)g+=\"<text x='\"+(W-Rm+4)+\"' y='\"+(Y(lv)+3)+\"' font-size='10' fill='\"+BC[k]+\"'>\"+BN[k]+' '+lv.toFixed(lv<100?2:1)+\"</text>\"})}"
          "else g+=\"<path d='\"+P(mm)+\"' fill='none' stroke='#999' stroke-width='1'></path>\";"
          "g+=\"<path d='\"+P(vv)+\"' fill='none' stroke='#1a5fb4' stroke-width='1.8'></path><circle cx='\"+X(N-1)+\"' cy='\"+Y(vv[N-1])+\"' r='3.5' fill='#1a5fb4'></circle><line class=kv x1='0' x2='0' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#bbb' visibility='hidden'></line>\";"
          "el.innerHTML=\"<div style='position:relative'><div style='font-size:11.5px;color:#666;margin-bottom:2px'><b style='color:#1a5fb4'>━ 週收盤(含息)</b>　虛線 = 估值帶(48 週均線 × 近 5 年乖離 ± 1σ / 2σ)\"+(ok?'':'(資料不足 2 年,只畫均線)')+\"</div><svg viewBox='0 0 \"+W+\" \"+H+\"' style='width:100%;height:auto;display:block;background:#fff;border:1px solid #eee;border-radius:8px'>\"+g+\"</svg><div class=fvtp></div></div>\";"
          "var sv=el.querySelector('svg'),tp=el.querySelector('.fvtp'),kv=el.querySelector('.kv');sv.onmousemove=function(ev){var b=sv.getBoundingClientRect(),x=(ev.clientX-b.left)*W/b.width,i=Math.round((x-L)/(W-L-Rm)*(N-1));if(i<0||i>=N){tp.style.display='none';return}"
          "kv.setAttribute('x1',X(i));kv.setAttribute('x2',X(i));kv.setAttribute('visibility','visible');var h='<b>'+tt[i]+'</b>　'+vv[i].toFixed(2);if(ok&&bands[2][i]!=null)h+='<br>合理 '+bands[2][i].toFixed(2)+'・便宜 '+bands[1][i].toFixed(2)+'・偏高 '+bands[3][i].toFixed(2);"
          "tp.innerHTML=h;tp.style.display='block';tp.style.left=Math.min(b.width-200,(ev.clientX-b.left)+10)+'px';tp.style.top='18px'};sv.onmouseleave=function(){tp.style.display='none';kv.setAttribute('visibility','hidden')}}"
          "q('#fvt tr').onclick=function(e){var th=e.target.closest('th');if(!th||!th.querySelector('i'))return;e.stopPropagation();var c=[].indexOf.call(this.cells,th),tb=q('#fvt'),rs=qa('#fvt tr.fvm'),dn=th.dataset.s!=='dn';"
          "qa('#fvt th').forEach(function(h){h.dataset.s='';var i=h.querySelector('i');if(i)i.textContent='⇅'});th.dataset.s=dn?'dn':'up';var i=th.querySelector('i');if(i)i.textContent=dn?'▼':'▲';"
          "rs.sort(function(a,b){var x=a.cells[c].dataset.v,y=b.cells[c].dataset.v,nx=parseFloat(x),ny=parseFloat(y);var r=(isNaN(nx)||isNaN(ny))?String(x).localeCompare(String(y)):nx-ny;return dn?-r:r});rs.forEach(function(r){var d=r.nextElementSibling;tb.tBodies[0].appendChild(r);tb.tBodies[0].appendChild(d)})};"
          # 存股試算:走勢資料點開時才下載(同一份 funds_ch.json)
          "function nm(c){var o=qa('#fvcs option').filter(function(x){return x.value===c})[0];return o?o.textContent:c}"
          "function ser(c){if(!D||!D.s[c])return null;var s=D.s[c],T=D.t,n=T.length,cut=n-261;var i0=Math.max(s[0],cut),v=s[1].slice(i0-s[0]);return{off:i0-cut,v:v}}"
          "function sim(c,a){var s=ser(c);if(!s)return null;var sh_=0,inv=0,V=[];for(var i=0;i<s.v.length;i++){if(i%4===0){sh_+=a/s.v[i];inv+=a}V.push(sh_*s.v[i])}return{off:s.off,V:V,val:sh_*s.v[s.v.length-1],inv:inv}}"
          "function calc(){if(!D){q('#fvcl').innerHTML='<small>走勢資料載入中…</small>';return}var a=+q('#fvca').value||0,f=function(x){return Math.round(x).toLocaleString()},"
          "h=\"<div class='fvcrow h'><span></span><span>ETF</span><span>投入本金</span><span>現在市值</span><span>報酬</span><span>每年股息(估)</span><span>每月約</span><span></span></div>\",R=[];"
          "PICK.forEach(function(c,k){var r=sim(c,a);if(!r)return;R.push([c,r,COL[k%6]]);var yl=YL[c]||0;"
          "h+=\"<div class=fvcrow style='--sw:\"+COL[k%6]+\"'><span class=sw style='background:\"+COL[k%6]+\"'></span><span><b style='font-size:13px'>\"+nm(c)+\"</b>\"+(r.off>0?\"<br><small>上市後才開始算</small>\":\"\")+\"</span><span data-l='投入本金'>\"+f(r.inv)+\"</span><span data-l='現在市值'><b>\"+f(r.val)+\"</b></span><span data-l='報酬' style='color:\"+(r.val>=r.inv?\"#c0392b\":\"#2e7d32\")+\";font-weight:800'>\"+((r.val/r.inv-1)*100).toFixed(1)+\"%</span><span data-l='每年股息(估)'>\"+f(r.val*yl/100)+\"</span><span data-l='每月約'>\"+f(r.val*yl/1200)+\"</span><button class=x data-c='\"+c+\"' title='移除'>×</button></div>\"});"
          "q('#fvcl').innerHTML=h;draw(R,a)}"
          "function draw(R,a){var T=D.t.slice(-261),W=1000,H=300,L=70,Rm=110,Tp=14,B=28,N=T.length,mx=0;R.forEach(function(x){x[1].V.forEach(function(v){mx=Math.max(mx,v)})});var invMax=(Math.floor((N-1)/4)+1)*a;mx=Math.max(mx,invMax)*1.05||1;"
          "var X=function(i){return L+i*(W-L-Rm)/(N-1)},Y=function(v){return Tp+(H-Tp-B)*(1-v/mx)},g='';for(var k=0;k<=4;k++){var v=mx*k/4,y=Y(v);g+=\"<line x1='\"+L+\"' x2='\"+(W-Rm)+\"' y1='\"+y+\"' y2='\"+y+\"' stroke='#eee'></line><text x='\"+(L-6)+\"' y='\"+(y+4)+\"' text-anchor='end' font-size='11' fill='#888'>\"+(v>=1e4?Math.round(v/1e4)+' 萬':Math.round(v))+\"</text>\"}"
          "for(var i=1;i<N;i++)if(T[i].slice(0,4)!==T[i-1].slice(0,4))g+=\"<line x1='\"+X(i)+\"' x2='\"+X(i)+\"' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#f0f0f0'></line><text x='\"+(X(i)+3)+\"' y='\"+(H-B+15)+\"' font-size='11' fill='#888'>\"+T[i].slice(0,4)+\"</text>\";"
          "var inv='';for(var i=0;i<N;i++){inv+=(i?'L':'M')+X(i).toFixed(1)+','+Y((Math.floor(i/4)+1)*a).toFixed(1)}"
          "g+=\"<path d='\"+inv+\"' fill='none' stroke='#999' stroke-width='1.5' stroke-dasharray='5 4'></path><text x='\"+(W-Rm+6)+\"' y='\"+(Y(invMax)+4)+\"' font-size='11' fill='#888'>投入本金</text>\";"
          "var ends=[];R.forEach(function(x){var r=x[1],d='';r.V.forEach(function(v,j){d+=(j?'L':'M')+X(j+r.off).toFixed(1)+','+Y(v).toFixed(1)});g+=\"<path d='\"+d+\"' fill='none' stroke='\"+x[2]+\"' stroke-width='2.2'></path>\";ends.push([Y(r.val),x])});"
          "ends.sort(function(p,q_){return p[0]-q_[0]});var ly=-99;ends.forEach(function(e){var y=Math.max(e[0],ly+14);ly=y;g+=\"<text x='\"+(W-Rm+6)+\"' y='\"+(y+4)+\"' font-size='11.5' font-weight='800' fill='\"+e[1][2]+\"'>\"+e[1][0]+' '+Math.round(e[1][1].val/1e4)+\" 萬</text>\"});"
          "g+=\"<line id=fvcv x1='0' x2='0' y1='\"+Tp+\"' y2='\"+(H-B)+\"' stroke='#bbb' visibility='hidden'></line>\";"
          "q('#fvch').innerHTML=\"<div style='position:relative'><svg viewBox='0 0 \"+W+\" \"+H+\"' id=fvsv style='width:100%;height:auto;display:block;background:#fff;border:1px solid #eee;border-radius:8px'>\"+g+\"</svg><div class=fvtp id=fvtp></div></div>\";"
          "var sv=q('#fvsv'),tp=q('#fvtp'),cv=q('#fvcv');sv.onmousemove=function(e){var b=sv.getBoundingClientRect(),x=(e.clientX-b.left)*W/b.width,i=Math.round((x-L)/(W-L-Rm)*(N-1));if(i<0||i>=N){tp.style.display='none';return}"
          "cv.setAttribute('x1',X(i));cv.setAttribute('x2',X(i));cv.setAttribute('visibility','visible');var t='<b>'+T[i]+'</b>　投入 '+Math.round((Math.floor(i/4)+1)*a).toLocaleString();"
          "R.forEach(function(x){var j=i-x[1].off;if(j>=0&&j<x[1].V.length)t+=\"<br><span style='color:\"+x[2]+\"'>■</span> \"+x[0]+' '+Math.round(x[1].V[j]).toLocaleString()});tp.innerHTML=t;tp.style.display='block';"
          "tp.style.left=Math.min(b.width-190,(e.clientX-b.left)+12)+'px';tp.style.top='10px'};sv.onmouseleave=function(){tp.style.display='none';cv.setAttribute('visibility','hidden')}}"
          "q('#fvadd').onclick=function(){var c=q('#fvcs').value;if(PICK.indexOf(c)<0&&PICK.length<6){PICK.push(c);calc()}};"
          "q('#fvcl').onclick=function(e){var b=e.target.closest('.x');if(!b)return;PICK=PICK.filter(function(c){return c!==b.dataset.c});calc()};q('#fvca').oninput=calc;"
          "function dn(j){D=j;calc();qa('#fvt tr.fvd').forEach(function(r){if(r.style.display!=='none')kd(r.querySelector('.fvk'))})}"
          "window.FV_LOAD=function(){if(D){calc();return}if(window.FD_CH_DATA){dn(window.FD_CH_DATA);return}calc();fetch(window.FD_CH_URL||'funds_ch.json').then(function(r){return r.json()}).then(function(j){D=j;calc();qa('#fvt tr.fvd').forEach(function(r){if(r.style.display!=='none')kd(r.querySelector('.fvk'))})}).catch(function(){q('#fvcl').innerHTML='<small>走勢資料載入失敗</small>';qa('.fvk').forEach(function(e){e.innerHTML='<small class=fvmut>走勢資料載入失敗,請重新整理</small>'})})};"
          "})();")
    head = ("<tr><th class=l>名稱<i>⇅</i></th><th>收盤<i>⇅</i></th><th title='市價 ÷ 證交所盤中預估淨值 − 1。正 = 溢價(買貴),負 = 折價(買便宜);超過 ±1% 會標色'>折溢價<i>⇅</i></th><th>估值燈<i>⇅</i></th><th>合理價<i>⇅</i><br><small>便宜 ~ 偏高</small></th>"
            "<th>殖利率<i>⇅</i></th><th>配息<i>⇅</i></th><th>含息<br>1 年<i>⇅</i></th><th>含息<br>3 年<i>⇅</i></th><th title='同期含息報酬相減:這檔 − 0050'>vs 0050<br>3 年<i>⇅</i></th><th>距一年高<i>⇅</i></th><th></th></tr>")
    tabs = "".join(f"<b{' class=on' if f == 'ETF' else ''} data-f='{f}'>{t} <small>{n}</small></b>" for f, t, n in
                   (("ETF", "ETF 全部", sum(cnt.get(k, 0) for k in ("市值型", "高股息型", "主動型", "其他ETF"))), ("市值型", "市值型", cnt.get("市值型", 0)), ("高股息型", "高股息型", cnt.get("高股息型", 0)),
                    ("主動型", "主動型", cnt.get("主動型", 0)), ("其他ETF", "其他 ETF", cnt.get("其他ETF", 0)), ("基金", "基金", cnt.get("基金", 0))))
    return ("<div id=fvv style='display:none'>"
            f"<div class=fvtabs id=fvtabs>{tabs}</div><div class=fvsum id=fvsum></div>" + HDX +
            f"<div class=fvhdn id=fvhdn>⚠ {_h.escape(hdn)}</div>"
            + _fvbox2() +
            "<div class=fvcalc>🧮 <b>存股試算・多檔比較</b>(過去 5 年,每月定期定額、股息再投入)　每月 <input id=fvca type=number value=10000 step=1000 style='width:90px'> 元"
            "<div id=fvcl style='margin-top:6px'></div>"
            f"<div style='margin-top:4px'><select id=fvcs>{opts}</select> <button id=fvadd class=fvbtn>＋ 加入比較</button> <small>最多 6 檔</small></div><div id=fvch style='margin-top:8px'></div>"
            "<small>用含息價格回算,每 4 週投入一次(約每月);上市不滿 5 年的從上市日開始算。「每年股息(估)」= 現在市值 × 近 12 月殖利率。歷史試算不代表未來。</small></div>"
            f"<div class=fvnote><b>估值燈</b> {lvl}<br>所有類型的主燈與 5 個價格都用 <b>年線乖離法</b>;高股息另外附上 <b>殖利率法</b>(近 12 個月殖利率對比自己近 5 年 μ ± σ)當第二意見。"
            "年線乖離法 = 價格距 48 週均線的乖離,近 5 年平均 ± 1σ / 2σ。資料不足 2 年不亮燈。"
            "<b>高股息回測(11 檔、真實股息 2009 起)</b>:年線乖離「便宜」1 年後 +22%、上漲 97%;<b>兩法都便宜 1 年後 +23.8%、上漲 100%</b>(60 次);但<b>只有殖利率便宜</b>半年後只有 +3.4%、59%,殖利率高常是股價跌、配息之後也會跟著降(殖利率陷阱)。<br>"
            "回測(大盤指數 2006 起):「便宜」時買進 1 年後上漲機率 86%(平均 74%),可以當加碼參考;<b>「偏高」不是賣出訊號</b>(非常高之後 1 年仍 +11.7%),只提醒不追、不加碼,賣不賣看 6/6。"
            "股息、配息、填息:Yahoo 除息紀錄;折溢價:證交所 ETF 預估淨值;資金流入:受益權單位數(每天記錄,滿 1 個月才有數字)。點表頭排序,<b>點一列展開細項</b>(5 個估值價格、近 5 年股息、除息填息、折溢價、資金流入、風險、成分股)。</div>"
            f"<div class=fvsrch>🔍 <input id=fvq type=search placeholder='輸入代號或名稱搜尋,例如 0056、高股息、半導體' autocomplete=off><button id=fvqx class=fvbtn>清除</button><small id=fvqn></small></div><div class=fvwrap><table id=fvt>{head}{tr}</table></div><div class=fvnote>以上是歷史統計/回測,不是投資建議。</div></div>"
            f"<script>{js}</script>")


FV_CSS = (".fvview{display:inline-flex;border:1.5px solid #6a3fb5;border-radius:999px;overflow:hidden;margin-right:6px}.fvview button{border:none;background:#fff;color:#6a3fb5;padding:4px 12px;font-weight:800;cursor:pointer;font-size:13px}.fvview button.on{background:#6a3fb5;color:#fff}"
          "#fvv{font-size:13px}.fvtabs{display:inline-flex;flex-wrap:wrap;border:1.5px solid #6a3fb5;border-radius:10px;overflow:hidden;margin:6px 0 8px}.fvtabs b{padding:5px 13px;cursor:pointer;color:#6a3fb5;font-size:14px}.fvtabs b.on{background:#6a3fb5;color:#fff}.fvtabs b small{color:inherit;opacity:.75}"
          ".fvsrch{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:0 0 8px;font-size:14px}.fvsrch input{flex:1;min-width:200px;max-width:420px;font-size:15px;padding:6px 10px;border:1.5px solid #6a3fb5;border-radius:10px}.fvsrch small{color:#6a3fb5;font-weight:700}.fvtabs.dim{opacity:.45}.fvsum{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 8px}.fvsum span{padding:4px 12px;border-radius:999px;font-weight:800;font-size:13.5px}"
          ".fvnote{font-size:12.5px;color:#555;background:#f7f4fc;border-radius:8px;padding:6px 10px;margin:0 0 8px;line-height:1.6}"
          ".fvhdn{display:none;background:#fff3e6;border:1.5px solid #f2a65a;color:#8a3d00;border-radius:8px;padding:6px 10px;font-size:13px;font-weight:700;margin:0 0 8px}"
          ".fvcalc{border:1.5px solid #c9b8ec;border-radius:10px;padding:8px 12px;margin:0 0 10px;background:#fcfaff;font-size:13.5px}.fvcalc select,.fvcalc input{font-size:14px;padding:3px 6px;border:1px solid #bbb;border-radius:6px}"
          "#fvcl{overflow-x:auto;-webkit-overflow-scrolling:touch}.fvcalc{overflow:hidden}.fvcrow{min-width:680px;box-sizing:border-box;font-variant-numeric:tabular-nums;display:grid;grid-template-columns:18px minmax(150px,1.6fr) repeat(5,minmax(80px,1fr)) 26px;gap:6px;align-items:center;background:#fff;border:1px solid #e6def7;border-radius:8px;padding:5px 8px;margin:4px 0}"
          ".fvcrow.h{background:none;border:none;font-size:11.5px;color:#777;padding:0 8px}@media(max-width:700px){#cl,#fvcl{overflow:visible}.crow,.fvcrow{min-width:0;grid-template-columns:repeat(3,1fr);row-gap:2px;border-left:5px solid var(--sw,#ccc)}.crow.h,.fvcrow.h{display:none}.crow .sw,.fvcrow .sw{display:none}.crow>span:nth-child(2),.fvcrow>span:nth-child(2){grid-column:1/3}.crow>.x,.fvcrow>.x{grid-column:3;grid-row:1;justify-self:end}.crow>span[data-l]::before,.fvcrow>span[data-l]::before{content:attr(data-l);display:block;font-size:10.5px;color:#888;font-weight:400}}.fvcrow b{font-size:15px}.fvcrow .sw{width:14px;height:14px;border-radius:3px}"
          ".fvcrow .x{border:none;background:#f3f0fa;color:#6a3fb5;border-radius:6px;cursor:pointer;font-weight:800}.fvbtn{border:1.5px solid #6a3fb5;background:#6a3fb5;color:#fff;border-radius:999px;padding:3px 12px;font-weight:800;cursor:pointer}"
          ".fvtp{position:absolute;pointer-events:none;background:rgba(30,30,30,.92);color:#fff;font-size:12px;padding:5px 8px;border-radius:6px;display:none;white-space:nowrap;line-height:1.5}"
          ".fvwrap{overflow:auto;max-height:78vh}#fvt{border-collapse:collapse;font-size:13px;width:100%;min-width:760px}"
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
var FVN=[['很便宜','#0a7d32','#fff'],['便宜','#d9f2df','#0a6b2c'],['合理','#eef0f3','#555'],['偏高','#fff0dd','#b35300'],['非常高','#ffd9b3','#a04500']];function fvl(r){var f=r.fv;if(!f||f.lv==null||!f.P)return "<td class=na style='text-align:center' title='"+((f&&f.meth)||'資料不足 2 年')+"'>—</td>";var n=FVN[f.lv],P=f.P,dg=P[2]<100?2:1;return "<td style='text-align:center;white-space:nowrap' title='很便宜 "+(P[0]==null?'—':P[0].toFixed(dg))+"・便宜 "+(P[1]==null?'—':P[1].toFixed(dg))+"・合理 "+P[2].toFixed(dg)+"・偏高 "+(P[3]==null?'—':P[3].toFixed(dg))+"・非常高 "+(P[4]==null?'—':P[4].toFixed(dg))+"'><span style='display:inline-block;padding:0 8px;border-radius:999px;font-weight:800;font-size:12px;background:"+n[1]+";color:"+n[2]+"'>"+n[0]+"</span><small style='display:block;font-size:10px;color:var(--mut);margin:0'>合理 "+P[2].toFixed(dg)+"</small></td>"}function nm(v,dg){return v==null?"<td class=na>—</td>":"<td>"+v.toFixed(dg)+"</td>"}
function rows(){return D.filter(function(r){return r.kind==st.kind&&(st.act=='全部'||r.act==st.act)&&(st.loc=='全部'||r.loc==st.loc)&&(st.typ=='全部'||r.typ==st.typ)&&(st.geo=='全部'||r.geo==st.geo)&&(st.lev=='含'||(st.lev=='只看'?!!r.lev:!r.lev))})}
function key(r,i){if(i==98){var f=r.fv;if(!f||f.lv==null||!f.P||!f.P[2])return null;return (4-f.lv)+(1-f.px/f.P[2])*0.1}if(i==99)return rr(r);if(i<11)return r.r[i];var s=r.st[st.w];if(!s)return null;return [s.ann,s.sd,s.lo,s.beta,s.sharpe][i-11]}
function draw(){
 var lv=document.getElementById('fdv');if(lv)lv.style.display=st.kind=='ETF'?'':'none';
 var R=rows().slice();var i=st.sort;R.sort(function(a,b){var x=key(a,i),y=key(b,i);if(x==null)return 1;if(y==null)return -1;return (x-y)*st.dir});
 var cus=!!(st.rs&&st.re);
 var h="<table class=fdt><tr><th data-i=-1 style='width:22px'>#</th><th data-i=-1>名稱</th><th data-i=98 title='估值燈(年線乖離法):週收盤距 48 週均線的乖離,對比自己近 5 年平均 ± 1σ / 2σ。點表頭便宜的排前面;詳細看「💰 估值・股息・存股」'>估值燈"+(st.sort==98?(st.dir<0?' ▼':' ▲'):'')+"</th>"+(cus?"<th data-i=99 class=cus>自選區間"+(st.sort==99?(st.dir<0?' ▼':' ▲'):'')+"<small>"+ds(st.rs)+"~"+ds(st.re)+"</small></th><th data-i=-1 class=cus title='超額 = 本檔自選區間報酬 − 同期比較基準報酬。比較基準:投資台股 → 加權指數;海外股票 → MSCI 全球(ACWI);債券型 → 美國綜合債券(AGG)。正數 = 贏基準'>超額<small>vs 基準 ⓘ</small></th>":"")+P.map(function(p,k){return "<th data-i="+k+(k==0||k==5?" class=sep":"")+">"+p+(st.sort==k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')
  +["年化","標準差","±1σ 區間","β","夏普"].map(function(p,k){return "<th data-i="+(11+k)+(k==0?" class=sep":"")+">"+p+(st.sort==11+k?(st.dir<0?' ▼':' ▲'):'')+"</th>"}).join('')+"</tr>";
 R.forEach(function(r,ix){var s=r.st[st.w],q=cus?rr(r):null,qb=cus?rb(r):null;
  h+="<tr class=r data-c='"+r.code+"'><td style='color:var(--mut);text-align:center'>"+(key(r,st.sort)==null?'':ix+1)+"</td><td title='"+r.name+(r.ncls?"(共 "+r.ncls+" 個級別,顯示歷史最長的一個)":"")+(r.since_note?"・"+r.since_note:"")+"'>"+r.name+"<small>"+r.code+"<span class='tg "+(r.act=='主動'?'a':'p')+"'>"+r.act+"</span><span class='tg "+(r.loc=='境內'?'i':'o')+"'>"+r.loc+"</span>"+(r.lev?"<span class='tg "+(r.lev=='槓桿'?'lv':'iv')+"'>"+r.lev+"</span>":"")+(r.typ?"<span class='tg t"+({'科技型':'1','非科技型':'2','債券型':'3'}[r.typ]||'')+"'>"+r.typ.replace('型','')+"</span>":"")+(r.area?"<span class='tg g'>"+r.area+"</span>":"")+"</small></td>"
   +fvl(r)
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


def html(data, demo_flag=False, ch_url=None, src=""):
    """ch_url 有給:走勢資料另存檔案,點開時才下載(主頁不變大)"""
    _slim = lambda f: {k: f[k] for k in ("lv", "P", "px", "meth") if k in f} if f else None   # 排名表的估值燈欄只要這幾個
    rows = [dict({k: v for k, v in r.items() if k not in ("ch", "fv")}, **({"fv": _slim(r["fv"])} if r.get("fv") else {})) for r in data] if ch_url else data
    try:
        fvh = value_html(data) if any(r.get("fv") for r in data) else ""
    except Exception as e:
        print("基金卡:估值分頁失敗", e); fvh = ""
    js_data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (f"<style>{CSS}{FV_CSS}</style><div class=fdbig id=fdbig><div class=fdb id=fdcard>"
            "<div class=fdh><b class=t>📈 基金 / ETF 績效分析</b>"
            + ("<span class=fvview id=fvview><button data-v=perf class=on>📊 績效排名</button><button data-v=val>💰 估值・股息・存股</button></span>" if fvh else "")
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
            "<div class=fdsc id=fdtb></div>" + _fvbox() + fvh +
            f"<div class=fdn>報酬為淨值報酬(含息再投入依資料來源而定);年化、標準差、β、夏普依右上「統計期間」計算,±1σ 區間 = 年化報酬 ± 年化標準差(約 68% 的年度落在此範圍);"
            f"{src}β:投資台股對加權指數、海外股票對 MSCI 全球(ACWI)、債券型對美國綜合債券(AGG);類型:科技型(科技、半導體、AI…)、非科技型(高股息、價值、金融、醫療…)、債券型;市場:國家型(單一國家)、區域型(亞洲、歐洲、新興市場…)、全球型;夏普無風險利率 {RF:.1%}。點標題排序,點一列看走勢圖。自選區間:近 2 年內用每日淨值(從起日收盤算到訖日收盤;遇假日用前一個交易日),更早用週資料;超額 = 本檔區間報酬 − 同期比較基準(台股:加權指數、海外股票:MSCI 全球 ACWI、債券:美國綜合債券 AGG)。</div></div></div>"
            "<div class=fdm id=fdm><div class=fdmb><div class=fdmh><span id=fdmt></span><button class=x>✕</button></div>"
            "<div class=fdms id=fdms></div>"
            "<div class=fdmh><span class=fdtab id=fdmm><button data-v=nav class=on>淨值</button><button data-v=ret>累積報酬</button></span>"
            "<span class=fdf id=fdmr>" + "".join(f"<button data-v='{v}'{' class=on' if v == '3' else ''}>{t}</button>" for v, t in (("1", "1年"), ("3", "3年"), ("5", "5年"), ("10", "10年"), ("all", "成立"))) + "</span></div>"
            "<div id=fdc></div></div></div>"
            + (f"<script>window.FD_CH_URL={json.dumps(ch_url)};</script>" if ch_url else "")
            + f"<script>window.FD_DATA={js_data};</script><script>{JS}</script>"
            + ("<script>(function(){var v=document.getElementById('fvview');if(!v)return;var hide=['.fdr','.fdx','#fdtb','#fdfvb','.fdn','#fdv','#fda','#fdl','#fdy','#fdg','#fdw','#fdreset','#fdk'];"
               "v.onclick=function(e){var b=e.target.closest('button');if(!b)return;var val=b.dataset.v==='val';[].forEach.call(v.querySelectorAll('button'),function(x){x.classList.toggle('on',x===b)});"
               "hide.forEach(function(s){var el=document.querySelector('#fdcard '+s);if(el)el.style.display=val?'none':''});var w=document.querySelector('#fdcard .fdw');if(w&&w.previousElementSibling)w.previousElementSibling.style.display=val?'none':'';"
               "document.getElementById('fvv').style.display=val?'block':'none';if(val&&window.FV_LOAD)window.FV_LOAD()}})();</script>" if fvh else ""))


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


def hd_check(codes_names):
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
        o["n"] = sum(o["k"])
    out.sort(key=lambda o: (-o["n"], o["dn"]))
    f = lambda v, s: "—" if v != v else s.format(v)
    trs = "".join(
        f"<tr><td class=l data-v='{_h.escape(o['nm'])}'><b>{_h.escape(o['nm'])}</b><small> {o['code']}</small></td><td data-v='{o['n']}'><b>{o['n']}</b>/5</td>"
        f"<td data-v='{-o['dn']:.3f}'>{f(o['dn'] * 100, '{:.0f}%')} {ok(o['k'][0])}</td><td data-v='{o['up']:.3f}'>{f(o['up'] * 100, '{:.0f}%')} {ok(o['k'][1])}</td>"
        f"<td data-v='{o['ttm']:.4f}'>{f(o['ttm'] * 100, '{:.1f}%')} {ok(o['k'][2])}</td><td data-v='{-(o['cv'] if o['cv'] == o['cv'] else 9):.3f}'>{f(o['cv'], '{:.2f}')} {ok(o['k'][3])}</td>"
        f"<td data-v='{o['fill'] if o['fill'] == o['fill'] else -1:.3f}'>{f(o['fill'] * 100, '{:.0f}%')} {ok(o['k'][4])}</td>"
        f"<td data-v='{o['pr'] if o['pr'] == o['pr'] else 0:.3f}'>{f(o['pr'], '{:.1f}')}</td><td data-v='{o['mdd']:.3f}'>{o['mdd'] * 100:.0f}%</td><td data-v='{o['ret']:.3f}'>{o['ret'] * 100:+.0f}%</td></tr>"
        for o in out)
    return ("<div id=fvhd class=hdbx><div class=hdh>🩺 <b>高股息體檢:漲多、跌少、殖利率高又穩?</b><small>(近 2 年,{n} 檔;點表頭排序)</small></div>".format(n=len(out))
            + "<div class=hdw><table class='fvtb hdt'><tr><th class=l>名稱</th><th>符合</th><th title='大盤下跌的月份,這檔平均跌了大盤的幾 %;越低越抗跌(門檻 ≤ 50%)'>跌少<br><small>下跌捕獲</small></th>"
              "<th title='大盤上漲的月份,這檔平均漲了大盤的幾 %;越高越跟得上(門檻 ≥ 70%)'>漲多<br><small>上漲捕獲</small></th><th title='近 12 個月配息 ÷ 現價(門檻 ≥ 7%)'>殖利率<br><small>近一年</small></th>"
              "<th title='近 3 年每年殖利率的變動係數(標準差 ÷ 平均),越小越穩(門檻 ≤ 0.25);不足 2 年改用每次配息金額'>配息<br><small>穩定度</small></th>"
              "<th title='近 3 年除息後 13 週內回到除息前價格的比例(門檻 ≥ 90%)'>填息率</th><th title='近 2 年賺錢月份平均漲幅 ÷ 賠錢月份平均跌幅'>月<br>賺賠比</th><th>最大<br>回撤</th><th>含息<br>2 年</th></tr>"
            + trs + "</table></div>"
            + f"<details class=fvbx><summary>📖 怎麼看・回測驗證 ▾</summary><div><b>怎麼挑</b>:先看<b>跌少</b>和<b>配息穩定度</b>,再看殖利率和填息率;不要只挑殖利率最高或最近漲最多的。"
              "<b>回測驗證</b>(9 檔上市較久的高股息 ETF,2022/1~2024/6 對比 2024/7~2026/12):「跌少」會延續(前後兩段排名相關 0.53,前段跌少的後段最大回撤也較小,相關 −0.65);"
              "「漲多/跌少比」只有一點延續(0.58),但<b>對下一段報酬幾乎沒有預測力</b>(0.20);前一段報酬高的,下一段反而略差(−0.25)。"
              f"所以「漲多又跌少」很少同時成立:近 2 年大盤漲 {bret * 100:+.0f}%,沒有一檔高股息 ETF 贏大盤。</div>"
              "<div><b>限制</b>:多數高股息 ETF 上市不到 3 年,樣本少;殖利率很高(> 12%)的可能含收益平準金或當年特別高的配息,未必能維持;"
              "5 個門檻是好懂的篩選標準,不是回測最佳化;大盤用加權指數(不含息),上漲 / 下跌捕獲對 ETF 略為有利;只含現在還在交易的 ETF。歷史統計,不是投資建議。</div></details></div>")
