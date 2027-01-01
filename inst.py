"""三大法人買賣超(證交所 BFI82U)+ 外資台指期未平倉淨口數(期交所 OpenAPI)→ 卡片 HTML。
任何一段抓失敗都只顯示『暫無資料』,不影響頁面更新。"""
import csv
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UP, DOWN = "#d9534f", "#2e9e5b"                       # 台股慣例:買超/多方紅、賣超/空方綠
UA = {"User-Agent": "Mozilla/5.0"}
TWSE = "https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={d}&response=json"
TWSE_OLD = "https://www.twse.com.tw/fund/BFI82U?response=json&dayDate={d}&type=day"
TAIFEX_OI = "https://openapi.taifex.com.tw/v1/DailyMarketReportFut"
TAIFEX = "https://openapi.taifex.com.tw/v1/MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate"
LT_URL = "https://www.taifex.com.tw/cht/3/dlLargeTraderFutDown"     # 期貨大額交易人未沖銷部位(下載,一次最多約 3 個月)
LT_CSV = os.path.join("data", "large_trader.csv")
_LT = None


def _get(url):
    return json.load((tfx.urlopen if "taifex" in url else urllib.request.urlopen)(urllib.request.Request(url, headers=UA), timeout=20))


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("+", "").strip())
    except Exception:
        return None


def parse_twse(js):
    """回傳 (日期字串 YYYYMMDD, {'外資':億元,'投信':億元,'自營商':億元,'合計':億元});非交易日回 None。"""
    if not js or js.get("stat") != "OK" or not js.get("data"):
        return None
    out = {"外資": 0.0, "投信": 0.0, "自營商": 0.0}
    total = None
    for r in js["data"]:
        name, diff = str(r[0]), _num(r[-1])
        if diff is None:
            continue
        if name.startswith("外資"):
            out["外資"] += diff
        elif name.startswith("投信"):
            out["投信"] += diff
        elif name.startswith("自營商"):
            out["自營商"] += diff
        elif name.startswith("合計"):
            total = diff
    out = {k: v / 1e8 for k, v in out.items()}
    out["合計"] = (total if total is not None else sum(out.values()) * 1e8) / 1e8
    return str(js.get("date", "")), out


TWSE_OPEN = "https://openapi.twse.com.tw/v1/exchangeReport/BFI82U"


def parse_twse_open(rows):
    """證交所 OpenAPI(固定回傳最新一日,民國日期 1151106)→ 同 parse_twse 的 (YYYYMMDD, dict)。"""
    if not rows:
        return None
    data = []
    date = ""
    for r in rows:
        date = date or str(r.get("Date", r.get("日期", "")))
        name = r.get("Item", r.get("單位名稱", ""))
        diff = r.get("Difference", r.get("買賣差額", ""))
        data.append([name, "", "", diff])
    if len(date) == 7:                                  # 民國 → 西元
        date = str(int(date[:3]) + 1911) + date[3:]
    return parse_twse({"stat": "OK", "date": date, "data": data})


def fetch_twse(back=7):
    d = datetime.now(TPE)
    best = None
    want = None
    for i in range(back):
        day = d - timedelta(days=i)
        if day.weekday() >= 5:
            continue
        want = want or f"{day:%Y%m%d}"
        for u in (TWSE, TWSE_OLD):
            try:
                js = _get(u.format(d=f"{day:%Y%m%d}"))
                got = parse_twse(js)
                print(f"三大法人 {'新' if u == TWSE else '舊'}API 要求 {day:%Y%m%d} → stat={js.get('stat')} date={js.get('date')}")
                if got:
                    best = got
                    break
            except Exception as e:
                print("三大法人抓取失敗:", e)
        if best:
            break
    if not best or best[0] < (want or ""):                # 舊於預期日 → 再試 OpenAPI,取較新的
        try:
            alt = parse_twse_open(_get(TWSE_OPEN))
            print(f"三大法人(openapi) 回傳 {alt[0] if alt else None}")
            if alt and (not best or alt[0] > best[0]):
                best = alt
        except Exception as e:
            print("三大法人 OpenAPI 失敗:", e)
    return best


def _pick(row, *must, none=()):
    for k, v in row.items():
        lk = str(k).lower()
        if all(m in lk for m in must) and not any(n in lk for n in none):
            return _num(v)
    return None


def _first(*vals):
    return next((v for v in vals if v is not None), None)


import tfx
OLD = {}             # {"fu"/"rt": 是否沿用上次的數字}
old_note = lambda k: "<small style='color:#b35300;font-weight:700'>期交所暫時連不上,先顯示上次抓到的</small>" if OLD.get(k) else ""
FU_HIST = {}         # {YYYYMMDD: {身份: 淨未平倉}},網站 CSV 近 7 天 + data/fut_oi.csv
FU_CSV = os.path.join("data", "fut_oi.csv")
FU_ALL = {}          # 臺股期貨未平倉:{身份: (日期, 淨, 多, 空)},fetch_taifex 時一起存(外資、投信、自營商)
IDENTS = ("外資", "投信", "自營商")


def parse_taifex(rows, ident="外資"):
    """找『臺股期貨』×身份(外資及陸資/投信/自營商)那一列 → (日期, 淨口數, 多, 空)。欄位名稱以關鍵字容錯比對。"""
    for r in rows or []:
        vals = [str(v) for v in r.values()]
        if not any(ident in v for v in vals):
            continue
        if not any(v.strip() in ("臺股期貨", "台股期貨", "TX", "TXF") for v in vals):
            continue
        net = _first(_pick(r, "openinterest", "net", none=("value", "amount")), _pick(r, "未平倉", "淨額", "口數", none=("金額",)))
        lg = _first(_pick(r, "openinterest", "long", none=("value", "amount")), _pick(r, "未平倉", "多方", "口數", none=("金額",)))
        sh = _first(_pick(r, "openinterest", "short", none=("value", "amount")), _pick(r, "未平倉", "空方", "口數", none=("金額",)))
        date = next((str(v) for k, v in r.items() if str(k).lower() in ("date", "日期")), "")
        if net is None and lg is not None and sh is not None:
            net = lg - sh
        if net is not None:
            return date, net, lg, sh
    return None


WEB_INST = "https://www.taifex.com.tw/cht/3/futContractsDateDown"     # 三大法人-區分各期貨契約(下載 CSV,當天 15:00 後就有)
WEB_DAILY = "https://www.taifex.com.tw/cht/3/futDataDown"              # 期貨每日交易行情(下載 CSV)


def _web_csv(url, form, days=7):
    """期交所網站下載 CSV(OpenAPI 常晚半天到一天才更新,網站當天下午就有)→ list[dict]"""
    import csv, io, urllib.parse
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone(timedelta(hours=8)))
    body = urllib.parse.urlencode({**form, "queryStartDate": f"{now - timedelta(days=days):%Y/%m/%d}", "queryEndDate": f"{now:%Y/%m/%d}"}).encode()
    req = urllib.request.Request(url, data=body, headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
    raw = tfx.urlopen(req, timeout=40).read().decode("cp950", "ignore")
    rows = list(csv.reader(io.StringIO(raw)))
    if len(rows) < 2: return []
    hd = [h.strip() for h in rows[0]]
    return [dict(zip(hd, [x.strip() for x in r])) for r in rows[1:] if len(r) >= len(hd) - 1]


def _ymd(d):
    return str(d).replace("/", "").replace("-", "")[:8]


def _col(r, *keys, none=()):
    for k, v in r.items():
        if all(x in k for x in keys) and not any(x in k for x in none):
            return _num(v)
    return None


def fetch_taifex_web():
    """臺股期貨三大法人淨未平倉(期交所網站 CSV)→ {身份: (YYYYMMDD, 淨, 多, 空)}(最新一天);抓不到回 {}"""
    out = {}
    try:
        rows = [r for r in _web_csv(WEB_INST, {"commodityId": "TXF"}) if r.get("商品名稱", "").strip() in ("臺股期貨", "台股期貨")]
        if not rows: return out
        d = max(_ymd(r.get("日期", "")) for r in rows)
        for r in rows:
            idt = next((k for k in IDENTS if k in r.get("身份別", "")), None)
            if not idt: continue
            lg, sh = _col(r, "多方", "未平倉口數"), _col(r, "空方", "未平倉口數")
            net = _col(r, "未平倉口數淨額")
            if net is None and lg is not None and sh is not None: net = lg - sh
            if net is None: continue
            dd = _ymd(r.get("日期", ""))
            FU_HIST.setdefault(dd, {})[idt] = net              # 近 7 天每天淨未平倉(算和前一日的變化)
            if dd == d: out[idt] = (d, net, lg, sh)
    except Exception as e:
        print("台指期三大法人(網站)抓取失敗:", e)
    return out


def fut_backfill(days=105):
    """台指期三大法人淨未平倉:存檔不足 60 天時,向期交所網站分段補近 3 個多月(畫走勢圖用)"""
    import csv
    from datetime import datetime, timedelta, timezone
    try:
        n0 = sum(1 for _ in open(FU_CSV, encoding="utf-8")) - 1 if os.path.exists(FU_CSV) else 0
        if n0 >= 60: return
        now = datetime.now(timezone(timedelta(hours=8)))
        for k in range(0, days, 30):
            e_ = now - timedelta(days=k); b_ = e_ - timedelta(days=29)
            try:
                import urllib.parse
                body = urllib.parse.urlencode({"commodityId": "TXF", "queryStartDate": f"{b_:%Y/%m/%d}", "queryEndDate": f"{e_:%Y/%m/%d}"}).encode()
                raw = tfx.urlopen(urllib.request.Request(WEB_INST, data=body, headers={**UA, "Content-Type": "application/x-www-form-urlencoded"}), timeout=40).read().decode("cp950", "ignore")
                import io
                rr = list(csv.reader(io.StringIO(raw))); hd = [h.strip() for h in rr[0]] if rr else []
                for r in rr[1:]:
                    r = dict(zip(hd, [x.strip() for x in r]))
                    if r.get("商品名稱", "").strip() not in ("臺股期貨", "台股期貨"): continue
                    idt = next((q for q in IDENTS if q in r.get("身份別", "")), None)
                    net = _col(r, "未平倉口數淨額")
                    if idt and net is not None: FU_HIST.setdefault(_ymd(r.get("日期", "")), {})[idt] = net
            except Exception as e:
                print("台指期歷史補抓失敗", f"{b_:%m/%d}~{e_:%m/%d}", e)
            time.sleep(1.5)
        print("台指期三大法人歷史補抓完成,共", len(FU_HIST), "天")
    except Exception as e:
        print("台指期歷史補抓失敗:", e)


def fetch_taifex():
    """回傳外資那筆(舊格式,LINE 與是否重建網頁用);外資、投信、自營商三筆存在 FU_ALL"""
    api = {}
    try:
        rows = _get(TAIFEX)
        for k in IDENTS:
            g = parse_taifex(rows, k)
            if g: api[k] = g
        if "外資" not in api:
            print("外資期貨解析不到;樣本欄位:", list(rows[0].keys()) if rows else rows)
    except Exception as e:
        print("外資期貨抓取失敗:", e)
    web = fetch_taifex_web()                              # OpenAPI 常晚一天 → 網站 CSV 比較新就用網站的
    fut_backfill()
    FU_ALL.clear()
    for k in IDENTS:
        a_, w_ = api.get(k), web.get(k)
        FU_ALL[k] = w_ if w_ and (not a_ or _ymd(w_[0]) > _ymd(a_[0])) else a_
    try:                                                  # 每天的淨未平倉存檔(OpenAPI 只有單日,靠存檔算和前一日的變化)
        import csv
        if os.path.exists(FU_CSV):
            for r in csv.DictReader(open(FU_CSV, encoding="utf-8")):
                for k in IDENTS:
                    if r.get(k) not in (None, ""): FU_HIST.setdefault(r["Date"], {}).setdefault(k, float(r[k]))
        for k, v in FU_ALL.items():
            if v: FU_HIST.setdefault(_ymd(v[0]), {})[k] = v[1]
        os.makedirs("data", exist_ok=True)
        with open(FU_CSV, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh); w.writerow(["Date", *IDENTS])
            for d_ in sorted(FU_HIST)[-500:]: w.writerow([d_] + ["" if FU_HIST[d_].get(k) is None else int(FU_HIST[d_][k]) for k in IDENTS])
    except Exception as e:
        print("台指期未平倉存檔失敗:", e)
    if web.get("外資") and FU_ALL.get("外資") is web.get("外資") and api.get("外資") is not web.get("外資"):
        print(f"台指期三大法人:OpenAPI 只到 {api['外資'][0] if api.get('外資') else '—'},改用期交所網站 {web['外資'][0]}")
    g, OLD["fu"] = tfx.keep("fu", {k: v for k, v in FU_ALL.items() if v} if FU_ALL.get("外資") else None)
    if OLD["fu"]: FU_ALL.update(g); print("台指期三大法人:期交所抓不到,沿用", g["外資"][0])
    return FU_ALL.get("外資")


MTX = ("小型臺指期貨", "小型台指期貨", "MTX")


def parse_retail(inst_rows, mkt_rows):
    """散戶多空比 = −(三大法人小台淨未平倉) ÷ 小台全市場未平倉 → (日期, 比值%, 散戶淨口數, 全市場未平倉)。"""
    net, date, seen = 0.0, "", 0
    for r in inst_rows or []:
        vals = [str(v).strip() for v in r.values()]
        if not any(v in MTX for v in vals):
            continue
        if not any(("外資" in v or "投信" in v or "自營" in v) for v in vals):
            continue
        n = _first(_pick(r, "openinterest", "net", none=("value", "amount")), _pick(r, "未平倉", "淨額", "口數", none=("金額",)))
        if n is None:
            continue
        net += n
        seen += 1
        date = date or next((str(v) for k, v in r.items() if str(k).lower() in ("date", "日期")), "")
    oi = 0.0
    for r in mkt_rows or []:
        vals = [str(v).strip() for v in r.values()]
        if not any(v in MTX for v in vals):
            continue
        month = next((str(v) for k, v in r.items() if "month" in str(k).lower() or "到期" in str(k)), "")
        if "/" in month:                               # 跨月價差單不算
            continue
        o = _first(_pick(r, "openinterest", none=("value", "amount")), _pick(r, "未結算", "契約"), _pick(r, "未平倉"))
        if o:
            oi += o
    if seen < 3 or oi <= 0:
        return None
    return date, -net / oi * 100, -net, oi


def fetch_retail_web():
    """散戶多空比(期交所網站 CSV):三大法人小台淨未平倉 + 小台全市場未沖銷 → 同 parse_retail 的回傳"""
    try:
        ins = [r for r in _web_csv(WEB_INST, {"commodityId": "MXF"}) if r.get("商品名稱", "").strip() in MTX]
        if not ins: return None
        d = max(_ymd(r.get("日期", "")) for r in ins)
        ins = [r for r in ins if _ymd(r.get("日期", "")) == d]
        nets = [_col(r, "未平倉口數淨額") for r in ins]
        if len(ins) < 3 or any(n is None for n in nets): return None
        mk = [r for r in _web_csv(WEB_DAILY, {"down_type": "1", "commodity_id": "MTX"}) if _ymd(r.get("交易日期", "")) == d]
        oi = 0.0
        for r in mk:
            mo = next((v for k, v in r.items() if "到期" in k), "")
            ses = next((v for k, v in r.items() if "交易時段" in k), "一般")
            if "/" in mo or (ses and "盤後" in ses): continue
            o = _col(r, "未沖銷")
            if o: oi += o
        if oi <= 0: return None
        net = sum(nets)
        return d, -net / oi * 100, -net, oi
    except Exception as e:
        print("散戶多空比(網站)抓取失敗:", e)
        return None


def fetch_retail():
    got = None
    try:
        got = parse_retail(_get(TAIFEX), _get(TAIFEX_OI))
        if not got:
            print("散戶多空比解析不到(小台法人或全市場未平倉欄位對不上)")
    except Exception as e:
        print("散戶多空比抓取失敗:", e)
    web = fetch_retail_web()
    if web and (not got or _ymd(web[0]) > _ymd(got[0])):
        print(f"散戶多空比:OpenAPI 只到 {got[0] if got else '—'},改用期交所網站 {web[0]}")
        got = web
    got, OLD["rt"] = tfx.keep("rt", got)
    if OLD["rt"]: print("散戶多空比:期交所抓不到,沿用", got[0])
    return got


HIST = os.path.join("data", "inst_hist.csv")
HCOLS = ["外資", "投信", "自營商", "合計"]


def update_hist(tw, n=66, max_fetch=45):
    """近 n 個交易日三大法人(億)存 data/inst_hist.csv:每天併入最新一日,缺的日子向證交所補(第一次約 30 次請求)。
    回傳 [(YYYYMMDD, dict)] 由舊到新;失敗回已有的資料。"""
    rows = {}
    try:
        with open(HIST, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[r["date"]] = None if r.get("合計", "") in ("", "NA") else {k: float(r[k]) for k in HCOLS}
    except FileNotFoundError:
        pass
    except Exception as e:
        print("法人歷史讀取失敗:", e)
    if tw:
        rows[str(tw[0])] = dict(tw[1])
    today = datetime.now(TPE)
    need, got = [], 0
    for i in range(1, 110):                                # 往回找,直到湊滿 n 個交易日
        day = today - timedelta(days=i)
        ds = f"{day:%Y%m%d}"
        if day.weekday() >= 5:
            continue
        if ds in rows:
            got += rows[ds] is not None
        else:
            need.append(ds)
        if got + len(need) >= n + 5:
            break
    for ds in need[:max_fetch]:
        try:
            js = _get(TWSE.format(d=ds))
            r = parse_twse(js)
            rows[ds] = r[1] if r and r[0] == ds else None    # 非交易日記 NA,下次不再重抓
        except Exception as e:
            print("法人歷史補抓失敗", ds, e)
        time.sleep(2.5)
    keep = sorted(rows)[-140:]
    try:
        os.makedirs("data", exist_ok=True)
        with open(HIST, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(["date"] + HCOLS)
            for ds in keep:
                v = rows[ds]
                w.writerow([ds] + (["NA"] * 4 if v is None else [f"{v[k]:.2f}" for k in HCOLS]))
    except Exception as e:
        print("法人歷史寫檔失敗:", e)
    return [(ds, rows[ds]) for ds in keep if rows[ds] is not None][-n:]


HOVER_JS = ("<script>(function(){if(window._hvInit)return;window._hvInit=1;"
            "function on(w){var svg=w.querySelector('svg'),xs=JSON.parse(w.dataset.x),ts=JSON.parse(w.dataset.t),W=+w.dataset.w,tip=w.querySelector('.hvt'),ln=w.querySelector('.hvl'),last=ts.length-1;"
            "function put(k){tip.innerHTML=ts[k];ln.setAttribute('x1',xs[k]);ln.setAttribute('x2',xs[k]);}"
            "function show(e){var r=svg.getBoundingClientRect(),vx=(e.clientX-r.left)/r.width*W,k=0,b=1e9;for(var i=0;i<xs.length;i++){var d=Math.abs(xs[i]-vx);if(d<b){b=d;k=i}}put(k);ln.style.display='';}"
            "function hide(){put(last);ln.style.display='none'}"
            "svg.addEventListener('pointermove',show);svg.addEventListener('pointerdown',show);svg.addEventListener('pointerleave',hide);hide();}"
            "function go(){document.querySelectorAll('.hvc:not([data-on])').forEach(function(w){w.dataset.on=1;on(w)})}window._hvcGo=go;"
            "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();</script>"
            "<style>.hvc svg{touch-action:pan-y;cursor:crosshair}"
            ".hvc .hvt,.hvc .hvt *{display:inline!important;font-size:11px!important;line-height:1.45!important;font-weight:400!important;margin:0!important;padding:0!important;border:0!important;background:none!important}"
            ".hvc .hvt{display:block!important;min-height:2.9em;margin-top:2px!important;padding:3px 6px!important;background:var(--bg,#f4f6f8)!important;border-radius:5px;color:var(--fg,#333)}"
            ".hvc .hvt em{font-style:normal!important;font-weight:700!important}.hvc .hvt br{display:block!important}</style>")


def _hover(svg, xs, tips, W, H):
    """把 svg 加上滑鼠 / 手指查看:圖下方一條資訊列(預設顯示最新一天),移到圖上就換成那一天,不會遮住圖"""
    import json as _j
    svg = svg.replace("</svg>", f"<line class=hvl x1='0' x2='0' y1='0' y2='{H}' stroke='#555' stroke-width='.6' stroke-dasharray='2 2' style='display:none'/></svg>")
    return (f"<div class=hvc data-w='{W}' data-x='{_j.dumps([round(x, 1) for x in xs])}' data-t='{_j.dumps(tips, ensure_ascii=False).replace(chr(39), '&#39;')}'>"
            f"{svg}<div class=hvt>{tips[-1] if tips else ''}</div></div>{HOVER_JS}")


def retail_chart(hist, px=None, W=300, H=140):
    """近 30 日廣義散戶(含投信)= −(外資+自營商):每日直條(紅買綠賣)+ 累計折線(橘,右軸)+ 加權指數(藍,自身刻度)"""
    if not hist or len(hist) < 5:
        return ""
    ds = [d for d, _ in hist]
    v = [-(o["外資"] + o["自營商"]) for _, o in hist]
    cum, s_ = [], 0.0
    for x in v:
        s_ += x; cum.append(s_)
    L, R, T, B = 30, 44, 16, 14
    pw, ph = W - L - R, H - T - B
    n = len(v); bw = pw / n
    hi, lo = max(max(v), 0), min(min(v), 0)
    pad = (hi - lo) * .08 or 1; hi += pad; lo -= pad
    y = lambda x: T + (hi - x) / (hi - lo) * ph
    ch, cl = max(max(cum), 0), min(min(cum), 0)
    cp = (ch - cl) * .08 or 1; ch += cp; cl -= cp
    yc = lambda x: T + (ch - x) / (ch - cl) * ph
    o = [f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block;max-width:{W}px;margin-top:4px' font-size='9'>",
         f"<text x='{L}' y='10' fill='#888'>近 {n} 日廣義散戶(億)</text><text x='{L + pw}' y='10' text-anchor='end'><tspan fill='#e67e22'>━ 累計 {cum[-1]:+,.0f}</tspan>{'' if px is None else ' <tspan fill=\'#1565c0\'>┅ 加權指數</tspan>'}</text>",
         f"<line x1='{L}' x2='{L + pw}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='#aaa' stroke-width='.7'/>"]
    for i, x in enumerate(v):
        y0, y1 = y(max(x, 0)), y(min(x, 0))
        o.append(f"<rect x='{L + i * bw + bw * .12:.2f}' y='{y0:.1f}' width='{bw * .76:.2f}' height='{max(y1 - y0, .6):.1f}' fill='{UP if x >= 0 else DOWN}' opacity='.85'/>")
    o.append("<polyline points='" + " ".join(f"{L + (i + .5) * bw:.1f},{yc(c):.1f}" for i, c in enumerate(cum))
             + "' fill='none' stroke='#e67e22' stroke-width='1.6'/>")
    o.append(f"<circle cx='{L + (n - .5) * bw:.1f}' cy='{yc(cum[-1]):.1f}' r='2.5' fill='#e67e22'/>")
    tx = []
    if px is not None:
        try:
            import pandas as _pd
            p_ = _pd.Series(px).astype(float); p_.index = _pd.to_datetime(p_.index)
            tx = [float(p_.asof(_pd.Timestamp(fmt_date(d)))) for d in ds]
        except Exception as e:
            print("散戶圖加權指數失敗:", e); tx = []
    if tx and all(t == t for t in tx):
        th, tl = max(tx), min(tx); tp = (th - tl) * .08 or 1
        yt = lambda x: T + (th + tp - x) / (th - tl + 2 * tp) * ph
        o.append("<polyline points='" + " ".join(f"{L + (i + .5) * bw:.1f},{yt(t):.1f}" for i, t in enumerate(tx))
                 + "' fill='none' stroke='#1565c0' stroke-width='1.4' stroke-dasharray='4 2'/>")
        i_h, i_l = tx.index(th), tx.index(tl)
        anc = lambda i: "start" if i < 3 else "end" if i > n - 4 else "middle"   # 靠邊時改對齊,避免壓到左右軸數字
        o.append(f"<text x='{L + (i_h + .5) * bw:.1f}' y='{yt(th) - 3:.1f}' text-anchor='{anc(i_h)}' fill='#1565c0'>{th:,.0f}</text>"
                 f"<text x='{L + (i_l + .5) * bw:.1f}' y='{yt(tl) + 10:.1f}' text-anchor='{anc(i_l)}' fill='#1565c0'>{tl:,.0f}</text>")
    for val in (max(v), min(v)):                           # 左軸:每日最大買、最大賣
        if val:
            o.append(f"<text x='{L - 3}' y='{y(val) + 3:.1f}' text-anchor='end' fill='{UP if val > 0 else DOWN}'>{val:+,.0f}</text>")
    o.append(f"<text x='{L - 3}' y='{y(0) + 3:.1f}' text-anchor='end' fill='#999'>0</text>")
    for val in (max(cum), min(cum)):                       # 右軸:累計最高、最低
        o.append(f"<text x='{L + pw + 3}' y='{yc(val) + 3:.1f}' fill='#e67e22'>{val:+,.0f}</text>")
    o.append(f"<text x='{L}' y='{H - 2}' fill='#999'>{fmt_date(ds[0])[5:]}</text><text x='{L + pw}' y='{H - 2}' text-anchor='end' fill='#999'>{fmt_date(ds[-1])[5:]}</text></svg>")
    tips = []
    for i, (d, o_) in enumerate(hist):
        t = (f"<em>{fmt_date(d)[5:]}</em> 廣義散戶 <em style='color:{UP if v[i] >= 0 else DOWN}'>{v[i]:+,.1f}</em> 億・累計 {cum[i]:+,.0f}"
             + (f"・加權 {tx[i]:,.0f}" if tx else "")
             + f"<br>外資 {o_['外資']:+,.1f}|投信 {o_['投信']:+,.1f}|自營 {o_['自營商']:+,.1f}")
        tips.append(t)
    return _hover("".join(o), [L + (i + .5) * bw for i in range(n)], tips, W, H)


def fmt_date(s):
    s = str(s).replace("/", "").replace("-", "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 else s


def col(v):
    return UP if v > 0 else DOWN if v < 0 else "inherit"


def sec(color, label, body):
    return f"<div class=zsec style='border-left-color:{color}'><i class=zlab style='color:{color}'>{label}</i>{body}</div>"


def fetch():
    return fetch_twse(), fetch_taifex(), fetch_retail()


def parse_large(text):
    """臺股期貨(TX+MTX/4+TMF/20)所有月份合計:前五/前十大交易人買賣、特定法人 → {日期: dict}"""
    out = {}
    for ln in text.splitlines():
        f = [x.strip() for x in ln.split(",")]
        if len(f) < 10 or f[1] != "TX" or f[3] != "999999" or f[4] not in ("0", "1"): continue
        b5, s5, b10, s10, oi = (_num(x) for x in f[5:10])
        if None in (b5, s5, b10, s10, oi): continue
        r = out.setdefault(f[0].replace("/", "-"), {})
        if f[4] == "0": r.update(n5=b5 - s5, n10=b10 - s10, oi=oi)
        else: r.update(n10i=b10 - s10)
    return {d: r for d, r in out.items() if "n10" in r}


def fetch_large(days=85):
    """前十大交易人淨部位:讀 data/large_trader.csv,只補最近缺的日子(期交所下載一次最多 3 個月)"""
    global _LT
    if _LT is not None: return _LT
    rows = {}
    if os.path.exists(LT_CSV):
        for r in csv.DictReader(open(LT_CSV, encoding="utf-8")):
            rows[r["Date"]] = {k: float(v) for k, v in r.items() if k != "Date" and v != ""}
    today = datetime.now(TPE).date()
    start = today - timedelta(days=days)
    if rows: start = max(start, datetime.strptime(max(rows), "%Y-%m-%d").date() + timedelta(days=1))
    try:
        if start <= today:
            import urllib.parse
            body = urllib.parse.urlencode({"queryStartDate": f"{start:%Y/%m/%d}", "queryEndDate": f"{today:%Y/%m/%d}"}).encode()
            req = urllib.request.Request(LT_URL, data=body, headers={**UA, "Content-Type": "application/x-www-form-urlencoded"})
            raw = tfx.urlopen(req, timeout=60).read().decode("cp950", "ignore")
            new = parse_large(raw)
            if new:
                rows.update(new)
                os.makedirs("data", exist_ok=True)
                keep = sorted(rows)[-500:]
                with open(LT_CSV, "w", newline="", encoding="utf-8") as fh:
                    w = csv.writer(fh); w.writerow(["Date", "n10", "n10i", "n5", "oi"])
                    for d in keep: w.writerow([d] + [int(rows[d].get(k, 0)) for k in ("n10", "n10i", "n5", "oi")])
            print("大額交易人:新增", len(new), "天")
    except Exception as e:
        print("大額交易人抓取失敗:", e)
    _LT = [(d, rows[d]) for d in sorted(rows)]
    return _LT


LT_NOTE = ("期交所大額交易人回測 2004~2026(每週):前十大淨部位占未平倉 ≤ −10%(大量做空)時,之後 13 週內加權指數跌 ≥10% 的機率 31%,"
           "平常 21%;≥ +10%(大量做多)時只有 13%。屬於跟著趨勢的指標,只當警示,不當進出規則")


def large_html(rows):
    if not rows: return ""
    d, r = rows[-1]; n10, oi = r["n10"], r["oi"]; ratio = n10 / oi if oi else 0
    loc = n10 - r.get("n10i", n10)
    tag, colr = (("大量做空", DOWN) if ratio <= -0.10 else ("偏空", DOWN) if ratio <= -0.019 else
                 ("大量做多", UP) if ratio >= 0.10 else ("偏多", UP) if ratio >= 0.04 else ("中性", "var(--fg)"))
    warn = ""
    if ratio <= -0.10:
        warn = "<small style='display:block;background:#d9534f;color:#fff;border-radius:4px;padding:1px 5px;margin-top:2px;font-weight:700'>⚠ 前十大大量做空:13 週內大跌 ≥10% 機率 31%(平常 21%)</small>"
    elif ratio >= 0.10:
        warn = "<small style='display:block;color:#d9534f'>前十大大量做多:13 週內大跌 ≥10% 機率只有 13%</small>"
    rr = [x for x in rows[-60:] if x[1].get("oi")]
    ser = [x[1]["n10"] / x[1]["oi"] for x in rr]
    spark = ""
    if len(ser) >= 5:
        W, H = 300, 46; lo_, hi_ = min(min(ser), -0.12), max(max(ser), 0.12)
        X = lambda i: 2 + (W - 4) * i / (len(ser) - 1); Y = lambda v: 3 + (H - 6) * (1 - (v - lo_) / (hi_ - lo_))
        pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(ser))
        spark = (f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block;margin-top:2px'>"
                 f"<line x1='0' x2='{W}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='#999' stroke-width='.6'/>"
                 f"<line x1='0' x2='{W}' y1='{Y(0.10):.1f}' y2='{Y(0.10):.1f}' stroke='{UP}' stroke-width='.6' stroke-dasharray='3 2'/>"
                 f"<line x1='0' x2='{W}' y1='{Y(-0.10):.1f}' y2='{Y(-0.10):.1f}' stroke='{DOWN}' stroke-width='.6' stroke-dasharray='3 2'/>"
                 f"<polyline points='{pts}' fill='none' stroke='#5d4037' stroke-width='1.3'/>"
                 f"<circle cx='{X(len(ser) - 1):.1f}' cy='{Y(ser[-1]):.1f}' r='2.3' fill='{colr}'/></svg>")
        tips = [f"<em>{fmt_date(dd)[5:]}</em> 前十大淨 <em style='color:{UP if q['n10'] >= 0 else DOWN}'>{q['n10']:+,.0f}</em> 口({q['n10'] / q['oi']:+.1%})"
                f"<br>本土大戶 {q['n10'] - q.get('n10i', q['n10']):+,.0f}|全市場未平倉 {q['oi']:,.0f} 口" for dd, q in rr]
        spark = _hover(spark, [X(i) for i in range(len(ser))], tips, W, H)
    return (f"<div style='margin-top:6px;padding-top:4px;border-top:1px dashed var(--mut)'>"
            f"<div style='display:flex;justify-content:space-between;font-size:14px;font-weight:700'><span style='color:var(--fg);cursor:help' title='{LT_NOTE}'>前十大交易人 ⓘ</span>"
            f"<span style='color:{col(n10)}'>{n10:+,.0f} 口</span></div>"
            f"<small>占未平倉 <span style='color:{colr};font-weight:700'>{ratio:+.1%}・{tag}</span>|其中本土大戶 {loc:+,.0f} 口</small>{warn}{spark}"
            f"<small>近 60 日,虛線 = ±10%|資料日 {fmt_date(d)}</small></div>")


def fut_chg(idt):
    """台指期淨未平倉和前一交易日相比的變化 → (資料日 YYYYMMDD, 變化口數, 前一日 YYYYMMDD);沒有資料回 None"""
    v = FU_ALL.get(idt)
    if not v: return None
    prv = [x for x in sorted(FU_HIST) if x < _ymd(v[0]) and FU_HIST[x].get(idt) is not None]
    return (_ymd(v[0]), v[1] - FU_HIST[prv[-1]][idt], prv[-1]) if prv else None


TX_MULT = 200          # 臺股期貨每點 200 元


def _series(hist, pxs):
    """近 3 個月每日:{身份: (現貨, 期貨約當, 合計)}(億);期貨 = 台指期淨未平倉較前日 × 200 × 台指收盤"""
    fd = sorted(FU_HIST); out = []
    for ds, o in hist:
        c_ = pxs.get(ds) if pxs else None
        row = {}
        for k in IDENTS:
            f_ = None
            if c_ and ds in FU_HIST and FU_HIST[ds].get(k) is not None:
                pv = [x for x in fd if x < ds and FU_HIST[x].get(k) is not None]
                if pv: f_ = (FU_HIST[ds][k] - FU_HIST[pv[-1]][k]) * TX_MULT * c_ / 1e8
            row[k] = (o[k], f_, o[k] + (f_ or 0))
        sp = sum(row[k][0] for k in IDENTS); fs = [row[k][1] for k in IDENTS if row[k][1] is not None]
        row["合計"] = (sp, sum(fs) if fs else None, sp + sum(fs))
        out.append((ds, c_, row))
    return out


def _tchart(S, key, title, line="cum"):
    """一張近 3 個月圖:直條 = 每日合計(現貨+期貨,億);線 = 加權指數或累計"""
    W, H, L, R, T, B = 620, 170, 6, 44, 18, 16
    n = len(S); pw, ph = W - L - R, H - T - B
    v = [r[2][key][2] for r in S]; mx = max(1.0, max(abs(x) for x in v))
    X = lambda i: L + (i + .5) * pw / n; bw = max(1.5, pw / n * .7); y0 = T + ph / 2
    Y = lambda x: y0 - x / mx * (ph / 2 - 2)
    if line == "px":
        ln = [r[1] for r in S]; lname, lcol = "加權", "#1a5fb4"
    else:
        acc = 0; ln = []
        for x in v: acc += x; ln.append(acc)
        lname, lcol = "累計", "#e67e22"
    lv = [x for x in ln if x is not None]
    lo, hi = (min(lv), max(lv)) if lv else (0, 1)
    if hi - lo < 1e-9: hi = lo + 1
    YL = lambda x: T + 3 + (hi - x) / (hi - lo) * (ph - 6)
    o = [f"<text x='{L}' y='11' font-size='11' font-weight='700' fill='var(--fg,#333)'>{title}</text>",
         f"<text x='{W - 2}' y='11' font-size='9' text-anchor='end' fill='#888'>直條 = 每日買賣超含期貨(億)・<tspan fill='{lcol}'>線 = {lname}</tspan></text>",
         f"<line x1='{L}' x2='{L + pw}' y1='{y0:.1f}' y2='{y0:.1f}' stroke='#bbb' stroke-width='.6'/>"]
    for i, x in enumerate(v):
        o.append(f"<rect x='{X(i) - bw / 2:.1f}' y='{min(Y(x), y0):.1f}' width='{bw:.1f}' height='{abs(Y(x) - y0):.1f}' fill='{'#e15759' if x >= 0 else '#59a14f'}' opacity='.85'/>")
    pts = " ".join(f"{X(i):.1f},{YL(x):.1f}" for i, x in enumerate(ln) if x is not None)
    o.append(f"<polyline points='{pts}' fill='none' stroke='{lcol}' stroke-width='1.6'/>")
    fmt = (lambda x: f"{x:,.0f}") if line == "px" else (lambda x: f"{x:+,.0f}")
    o.append(f"<text x='{W - 2}' y='{YL(hi) + 3:.1f}' font-size='9' text-anchor='end' fill='{lcol}'>{fmt(hi)}</text>"
             f"<text x='{W - 2}' y='{YL(lo) + 3:.1f}' font-size='9' text-anchor='end' fill='{lcol}'>{fmt(lo)}</text>"
             f"<text x='{L + 2}' y='{Y(mx) + 8:.1f}' font-size='8.5' fill='#e15759' stroke='var(--card,#fff)' stroke-width='2.5' paint-order='stroke'>+{mx:,.0f} 億</text><text x='{L + 2}' y='{Y(-mx) - 1:.1f}' font-size='8.5' fill='#59a14f' stroke='var(--card,#fff)' stroke-width='2.5' paint-order='stroke'>−{mx:,.0f} 億</text>")
    for i in (0, n // 2, n - 1):
        o.append(f"<text x='{X(i):.1f}' y='{H - 3}' font-size='9' text-anchor='middle' fill='#888'>{S[i][0][4:6]}/{S[i][0][6:]}</text>")
    o.append(f"<line class=hvl x1='0' x2='0' y1='{T}' y2='{T + ph}' stroke='#888' stroke-dasharray='2 2' style='display:none'/>")
    xs = [round(X(i), 1) for i in range(n)]; ts = []
    for i, (ds, c_, row) in enumerate(S):
        a_, f_, t_ = row[key]
        cl = lambda x: "#d9534f" if x >= 0 else "#2e9e5b"
        ts.append(f"<em>{ds[:4]}/{ds[4:6]}/{ds[6:]}</em> 現貨 <em style='color:{cl(a_)}'>{a_:+,.1f}</em> + 期貨 "
                  + (f"<em style='color:{cl(f_)}'>{f_:+,.1f}</em>" if f_ is not None else "—") + f" = <em style='color:{cl(t_)}'>{t_:+,.1f} 億</em>"
                  + (f"<br>加權 {c_:,.0f}" if line == "px" and c_ else f"<br>累計 {ln[i]:+,.1f} 億"))
    return (f"<div class=hvc data-x='{json.dumps(xs)}' data-t='{json.dumps(ts, ensure_ascii=False).replace(chr(39), '&#39;')}' data-w='{W}' style='margin:6px 0 10px'>"
            f"<svg viewBox='0 0 {W} {H}' width='100%' style='display:block'>{''.join(o)}</svg><div class=hvt></div></div>")


def trend_html(hist, px):
    """近 3 個月走勢圖彈窗(按鈕 + modal):加權 + 三大法人合計、外資、投信、自營商(都含期貨)"""
    try:
        import pandas as pd
        pxs = {}
        if px is not None and len(px):
            for d_, v_ in px.items(): pxs[pd.Timestamp(d_).strftime("%Y%m%d")] = float(v_)
        S = _series(hist[-63:], pxs)
        if len(S) < 10: return "", ""
        nf = sum(1 for r in S if r[2]["外資"][1] is not None)
        body = (_tchart(S, "合計", "① 加權指數 + 三大法人合計(含期貨)", "px") + _tchart(S, "外資", "② 外資(現貨 + 台指期)")
                + _tchart(S, "投信", "③ 投信(現貨 + 台指期)") + _tchart(S, "自營商", "④ 自營商(現貨 + 台指期)"))
        btn = "<button type=button class=instb onclick=\"document.getElementById('instm').style.display='flex'\" title='近 3 個月走勢圖'>📈 近 3 月</button>"
        modal = ("<div id=instm onclick=\"if(event.target===this)this.style.display='none'\"><div class=instw>"
                 f"<div class=insth><b>三大法人買賣超 + 期貨・近 3 個月</b><small> {S[0][0][:4]}/{S[0][0][4:6]}/{S[0][0][6:]} ~ {S[-1][0][4:6]}/{S[-1][0][6:]}・{len(S)} 個交易日"
                 + (f"(期貨資料 {nf} 天)" if nf < len(S) else "") + "</small>"
                 "<button type=button onclick=\"document.getElementById('instm').style.display='none'\">✕</button></div>"
                 + body + "<small style='color:var(--mut)'>單位:億元。期貨約當 = 台指期淨未平倉較前日口數 × 200 × 當日台指收盤;滑鼠移到圖上(手機點)看每天數字;按 ✕、空白處或 Esc 關閉</small></div></div>"
                 "<style>.instb{float:right;font-size:11px;padding:1px 6px;border:1px solid var(--mut,#aaa);border-radius:5px;background:var(--card,#fff);cursor:pointer;font-style:normal;font-weight:600;color:var(--fg,#333)}"
                 "#instm{display:none;position:fixed;inset:0;z-index:10001;background:rgba(0,0,0,.45);align-items:center;justify-content:center}"
                 "#instm .instw{background:var(--card,#fff);color:var(--fg,#222);width:min(760px,96vw);max-height:94vh;overflow:auto;border-radius:10px;padding:10px 14px}"
                 "#instm .insth{display:flex;align-items:baseline;gap:6px;margin-bottom:4px}#instm .insth small{color:var(--mut)}#instm .insth button{margin-left:auto;border:1px solid #aaa;border-radius:5px;background:none;cursor:pointer;font-size:14px}</style>"
                 "<script>document.addEventListener('keydown',function(e){if(e.key==='Escape'){var m=document.getElementById('instm');if(m)m.style.display='none'}});</script>" + HOVER_JS)
        return btn, modal
    except Exception as e:
        print("法人走勢圖失敗:", e); return "", ""


def html(data=None, px=None):
    tw, fu, rt = data if data else fetch()
    tbtn = ""
    if tw:
        d, o = tw
        pxd = None
        try:
            if px is not None and len(px):
                import pandas as pd
                ps = px.copy(); ps.index = [x.strftime("%Y%m%d") for x in pd.to_datetime(ps.index)]; ps = ps[~ps.index.duplicated(keep="last")]
                pxd = float(ps.get(_ymd(d), ps.iloc[-1]))
        except Exception as e:
            print("台指收盤價讀取失敗:", e)
        F = {}
        for k in ("外資", "投信", "自營商"):
            c_ = fut_chg(k)
            if c_ and c_[0] == _ymd(d) and pxd:
                F[k] = (c_[1] * TX_MULT * pxd / 1e8, c_[1])
        def cell(v, b=False):
            return f"<span style='text-align:right;color:{col(v)};{'font-weight:800' if b else ''}'>{v:+,.1f}</span>" if v is not None else "<span style='text-align:right;color:var(--mut)'>—</span>"
        G = "display:grid;grid-template-columns:3em repeat(3,minmax(0,1fr));column-gap:4px;align-items:baseline"
        hd = (f"<div style='{G};clear:both;white-space:nowrap;font-size:10.5px;color:var(--mut);margin-bottom:1px'><span></span><span style='text-align:right'>現貨</span>"
              f"<span style='text-align:right' title='期貨約當金額 = 台指期淨未平倉較前日變化(口) × 200 × 台指收盤價'>+期貨</span><span style='text-align:right'>=合計</span></div>")
        rows_ = ""
        for k in ("外資", "投信", "自營商"):
            fv = F.get(k)
            tip = f" title='{k}台指期淨未平倉較前日 {fv[1]:+,.0f} 口 × 200 × {pxd:,.0f} = {fv[0]:+,.1f} 億'" if fv else ""
            rows_ += (f"<div style='{G};font-size:14px;font-weight:700'{tip}><span style='color:var(--fg)'>{k}</span>{cell(o[k])}{cell(fv[0] if fv else None)}"
                      f"{cell(o[k] + (fv[0] if fv else 0), True)}</div>")
        fs = sum(v[0] for v in F.values()) if F else None
        tot = (f"<div style='{G};font-size:14px;font-weight:800;border-top:1px solid var(--mut);margin-top:2px;padding-top:2px'><span>合計</span>"
               f"{cell(o['合計'], True)}{cell(fs, True)}{cell(o['合計'] + (fs or 0), True)}</div>")
        note = (f"<small>單位:億元|期貨 = 台指期淨未平倉較前日口數 × 200 × 台指收盤 {pxd:,.0f}|資料日 {fmt_date(d)}</small>" if F
                else f"<small>單位:億元|期貨資料尚未更新到同一天|資料日 {fmt_date(d)}</small>")
        hist = []
        try:
            hist = update_hist(tw)                           # 近 3 個月三大法人(畫走勢圖)
        except Exception as e:
            print("三大法人歷史存檔失敗:", e)
        tbtn, tmod = trend_html(hist, px)
        body = f"{hd}{rows_}{tot}{note}{tmod}"
    else:
        body = "<small>暫時無法取得,下次更新會再試</small>"
    a = sec("#00838f", "三大法人買賣超+期貨" + (tbtn if tw else ""), body)
    a = a.replace("<div class=zsec ", "<div id=instcard class=zsec ", 1)
    def _fu(v):
        if not v: return "<small>暫時無法取得,下次更新會再試</small>"
        d, net, lg, sh = v
        ls = f"<small>多 {lg:,.0f}｜空 {sh:,.0f} 口</small>" if lg is not None and sh is not None else ""
        idt = next((k for k, x in FU_ALL.items() if x is v), "外資")
        c_ = fut_chg(idt); prv = [c_[2]] if c_ else []
        chg = ""
        if prv:
            dv = c_[1]
            chg = (f"<span style='text-align:right;line-height:1.15;white-space:nowrap' title='和前一個交易日({fmt_date(prv[-1])})淨未平倉 {FU_HIST[prv[-1]][idt]:+,.0f} 口相比'>"
                   f"<span style='display:block;font-size:10.5px;color:var(--mut)'>較前日</span><span style='font-size:13.5px;font-weight:700;color:{col(dv)}'>{dv:+,.0f} 口</span></span>")
        return (f"<span style='display:flex;align-items:center;justify-content:space-between;gap:4px'><span style='font-size:20px;font-weight:700;white-space:nowrap;letter-spacing:-.3px;color:{col(net)}'>{net:+,.0f} 口</span>{chg}</span>"
                f"{ls}<small>臺股期貨・淨未平倉(多−空)|資料日 {fmt_date(d)}</small>{old_note('fu')}")
    try:
        fetch_large()                                        # 前十大交易人區塊已移除(2026-12),資料仍照存 data/large_trader.csv
    except Exception as e:
        print("大額交易人抓取失敗:", e)
    b = (sec("#5d4037", "外資台指期未平倉", _fu(fu)) + sec("#8d6e63", "投信台指期未平倉", _fu(FU_ALL.get("投信")))
         + sec("#a1887f", "自營商台指期未平倉", _fu(FU_ALL.get("自營商"))))
    if rt:
        d, pct, net, oi = rt
        body = (f"<span style='display:block;font-size:22px;font-weight:700;color:{col(pct)}'>{pct:+.1f}%</span>"
                f"<small>散戶淨 {net:+,.0f} 口|小台全市場 {oi:,.0f} 口</small><small>正=散戶偏多、負=散戶偏空|資料日 {fmt_date(d)}</small>{old_note('rt')}")
    else:
        body = "<small>暫時無法取得,下次更新會再試</small>"
    return a + b + sec("#6a1b9a", "散戶多空比(小台)", body)


def summary(data):
    """LINE 用:回傳 dict(text, tw, fu);兩段都抓不到回 None。"""
    tw, fu, rt = data
    if not tw and not fu and not rt:
        return None
    lines = []
    if tw:
        d, o = tw
        lines.append(f"三大法人買賣超 {fmt_date(d)}\n    外資 {o['外資']:+,.1f}|投信 {o['投信']:+,.1f}|自營 {o['自營商']:+,.1f}|合計 {o['合計']:+,.1f} 億")
    else:
        lines.append("三大法人買賣超 暫無資料")
    if fu:
        d, net, lg, sh = fu
        ls = f"(多 {lg:,.0f}|空 {sh:,.0f})" if lg is not None and sh is not None else ""
        lines.append(f"外資台指期未平倉 {fmt_date(d)}\n    淨 {net:+,.0f} 口{ls}")
    else:
        lines.append("外資台指期未平倉 暫無資料")
    try:
        lt = fetch_large()
        if lt:
            d, r = lt[-1]; ratio = r["n10"] / r["oi"] if r["oi"] else 0
            lines.append(f"前十大交易人 {fmt_date(d)}\n    淨 {r['n10']:+,.0f} 口(占未平倉 {ratio:+.1%})" + ("⚠ 大量做空" if ratio <= -0.10 else ""))
    except Exception as e:
        print("大額交易人 LINE 失敗:", e)
    if rt:
        lines.append(f"散戶多空比(小台) {fmt_date(rt[0])}\n    {rt[1]:+.1f}%(散戶淨 {rt[2]:+,.0f} 口|全市場 {rt[3]:,.0f} 口)")
    else:
        lines.append("散戶多空比(小台) 暫無資料")
    return dict(text="\n".join(lines), tw=tw, fu=fu, rt=rt)
