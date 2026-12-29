"""個股除權息日、現金股利發放日(入帳日)→ data/stk_div_days.json
來源:公開資訊觀測站 t108sb27 股利分派公告彙總表(除息交易日、除權交易日、現金股利發放日);
     證交所 TWT48U_ALL、櫃買中心 tpex_exright_prepost 除權息預告表(補上剛公告、彙總表還沒收錄的)
顯示:還沒到 = 藍色日期;已除息、還沒入帳 = 紫色日期;入帳過了、下一次還沒公告 = 待公告;近 2 年沒配過 = 不配息"""
import html as _h, json, os, re, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
FILE = "data/stk_div_days.json"
MOPS = "https://mopsov.twse.com.tw/mops/web/ajax_t108sb27"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
_D = None


def roc(v):
    n = re.findall(r"\d+", str(v or ""))
    if len(n) == 1 and len(n[0]) in (6, 7): n = [n[0][:-4], n[0][-4:-2], n[0][-2:]]
    try:
        return date(int(n[0]) + (1911 if int(n[0]) < 1911 else 0), int(n[1]), int(n[2])).isoformat() if len(n) >= 3 else None
    except ValueError:
        return None


def _http(url, form=None, tries=3):
    for i in range(tries):
        try:
            hd = dict(UA, **({"Content-Type": "application/x-www-form-urlencoded", "Referer": "https://mopsov.twse.com.tw/mops/web/t108sb27"} if form else {}))
            with urllib.request.urlopen(urllib.request.Request(url, data=urllib.parse.urlencode(form).encode() if form else None, headers=hd), timeout=60) as r:
                return r.read().decode("utf-8-sig", "replace")
        except Exception as e:
            err = e; time.sleep(4 * (i + 1))
    raise err


def parse(html):
    """彙總表 → [(代號, 除息日, 除權日, 發放日)]。表頭有合併儲存格,先攤平再用欄名找位置"""
    out = []
    for tb in re.findall(r"<table.*?</table>", html, flags=re.S | re.I):
        if "公司代號" not in tb or "</tr>" not in tb.lower(): continue
        grid, hold, idx = [], {}, None
        for tr in re.findall(r"<tr.*?</tr>", tb, flags=re.S | re.I):
            cells = re.findall(r"<t([hd])\b([^>]*)>(.*?)(?=<t[hd]\b|</tr>)", tr, flags=re.S | re.I)
            txt = lambda c: re.sub(r"\s+|&nbsp;", "", re.sub(r"<[^>]+>", "", c))
            if cells and all(c[0].lower() == "h" for c in cells):          # 表頭列(可能兩列)
                row, k = [], 0
                def put():
                    nonlocal k
                    while hold.get(k, (0, ""))[0] > 0:
                        n, t = hold[k]; hold[k] = (n - 1, t); row.append(t); k += 1
                for _, at, c in cells:
                    put(); t = _h.unescape(txt(c))
                    cs = int((re.search(r"colspan\D{0,3}(\d+)", at, re.I) or [0, 1])[1]); rs = int((re.search(r"rowspan\D{0,3}(\d+)", at, re.I) or [0, 1])[1])
                    for _ in range(cs):
                        if rs > 1: hold[k] = (rs - 1, t)
                        row.append(t); k += 1
                put(); grid.append(row)
                f = lambda *w: next((i for i, h in enumerate(row) if any(x in h for x in w)), None)
                q = (f("公司代號"), f("除息交易日"), f("除權交易日"), f("現金股利發放日"))
                if q[0] is not None and q[1] is not None: idx = q
                continue
            if idx is None: continue
            v = [_h.unescape(txt(c[2])) for c in cells]
            if len(v) <= max(i for i in idx if i is not None) or not re.fullmatch(r"\d{4}[0-9A-Z]{0,2}", v[idx[0]]): continue
            g = lambda i: roc(v[i]) if i is not None else None
            out.append((v[idx[0]], g(idx[1]), g(idx[2]), g(idx[3])))
    return out


def load(today=None):
    """整理好的資料;不管成功或失敗,同一次執行只抓一次(失敗就留空,不會每一格都重抓)"""
    global _D
    if _D is None:
        try:
            _load(today)
        except Exception as e:
            import traceback; traceback.print_exc(); print("除權息:整理失敗,這次留空", e)
            _D = {"_ok": False}
    return _D


def _load(today=None):
    """{代號: [[日期, 發放日或 None, '息'/'權'], …]}(同一支程式只抓一次)"""
    global _D
    now = today or datetime.now(TPE).date()
    try:
        J = json.load(open(FILE, encoding="utf-8"))
    except Exception:
        J = {}
    D = {c: {(x[0], x[2]): x[1] for x in v} for c, v in J.get("d", {}).items()}; n0 = 0
    y = now.year - 1911; yrs = (y - 1, y) if J.get("ok") else (y - 2, y - 1, y); good = 0
    if J.get("at") != now.isoformat() or not J.get("ok"):                 # 彙總表一天抓一次就好(手動重跑不重抓)
        fail = 0
        for yy in yrs:
            for mk in ("sii", "otc"):
                if fail >= 2: break                                        # 網站連不上就先放棄,下次再抓
                try:
                    R = parse(_http(MOPS, dict(encodeURIComponent=1, step=1, firstin=1, off=1, TYPEK=mk, year=yy, month="", b_date="", e_date="", type="")))
                    new = {}
                    for c, ex, er, pay in R:
                        if ex: new.setdefault(c, {})[(ex, "息")] = pay or new.get(c, {}).get((ex, "息"))
                        if er: new.setdefault(c, {})[(er, "權")] = None
                    for c, v in new.items():
                        d = D.setdefault(c, {})
                        for k, p in v.items(): d[k] = p or d.get(k)
                    n0 += len(R); good += len(new) >= 100
                    print(f"除權息:觀測站 {yy} 年 {mk} {len(R)} 筆")
                except Exception as e:
                    fail += 1; print("除權息:觀測站失敗", yy, mk, e)
                time.sleep(3)
    ok = bool(J.get("ok")) or good >= 4
    n1 = 0; seen = set(); up = {}
    for url, kc, kd, kt in (("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL", "Code", "Date", "Exdividend"),
                            ("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost", "SecuritiesCompanyCode", "ExRrightsExDividendDate", "ExRrightsExDividend")):
        try:
            for r in json.loads(_http(url)):
                c, d, t = str(r.get(kc, "")).strip(), roc(r.get(kd)), str(r.get(kt, ""))
                if not re.fullmatch(r"\d{4}[0-9A-Z]{0,2}", c) or c.startswith("00") or not d: continue
                try: free = float(str(r.get("StockDividendRatio") or 0).replace(",", "") or 0) > 0
                except ValueError: free = True                              # 「待公告」之類的文字 = 有配股、比率還沒定
                for k in "息權":
                    if k in t:                                              # 除權分兩種:權 = 配股(免費)、增 = 現金增資(要繳錢認購)
                        k = "增" if k == "權" and not free and (d, "權") not in D.get(c, {}) else k
                        up.setdefault(c, set()).add((d, k)); n1 += 1
        except Exception as e:
            print("除權息:預告表失敗", e)
    td = now.isoformat()
    for c, v in up.items():
        d = D.setdefault(c, {})
        for dt, k in v:
            old = [x for x in d if x[1] == k and x[0] >= td and x[0] != dt and abs((date.fromisoformat(x[0]) - date.fromisoformat(dt)).days) <= 45 and x not in v]
            for x in old: d[(dt, k)] = d.get((dt, k)) or d.pop(x)          # 除息日改期:以預告表為準
            d.setdefault((dt, k), None)
    lim = (now - timedelta(days=760)).isoformat()
    _D = {c: sorted(([a, p, k] for (a, k), p in v.items() if a >= lim), key=lambda x: (x[0], x[2])) for c, v in D.items()}
    _D = {c: v for c, v in _D.items() if v}
    _D["_ok"] = ok
    if n0 or n1:
        os.makedirs("data", exist_ok=True)
        json.dump(dict(at=now.isoformat() if good >= 2 or J.get("at") == now.isoformat() else J.get("at", ""), ok=ok, d={c: v for c, v in _D.items() if c != "_ok"}),
                  open(FILE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"除權息:個股 {len(_D) - 1} 檔(觀測站 {n0} 筆、預告 {n1} 筆){'' if ok else ',彙總表還沒抓齊'}")
    return _D


def info(code, today=None):
    """→ (除權息日格, 入帳日格),每格 = (文字, 小字, 顏色, 說明, 排序日期或 None)"""
    td = (today or datetime.now(TPE).date()).isoformat(); D = load(today); c = code[1:] if code[:1] in "TO" else code
    ev = D.get(c); s = lambda d: d.replace("-", "/")
    if not ev:
        z = ("不配息", "", "#999", "近 2 年沒有配過股利", None) if D.get("_ok") else ("—", "", "#bbb", "資料還沒抓到", None)
        return z, z
    NM = {"息": "除息", "權": "配股", "增": "現增"}
    fut = [x for x in ev if x[0] >= td]; cash = [x for x in ev if x[2] == "息"]
    if not cash and not fut:
        z = ("不配息", "", "#999", "近 2 年沒有現金股利", None); return z, z
    pay = min((x for x in cash if x[1] and x[1] >= td), key=lambda x: x[1], default=None)
    last = cash[-1] if cash else None; lately = (date.fromisoformat(td) - timedelta(days=60)).isoformat()
    wait = pay if pay and pay[0] < td else last if last and lately <= last[0] < td and not last[1] else None        # 已除息、還沒入帳(或入帳日沒查到)
    if fut:
        x = fut[0]; ks = {y[2] for y in fut if y[0] == x[0]}; k = "除權息" if ks == {"息", "權"} else "+".join(NM[q] for q in "息權增" if q in ks)
        a = (s(x[0]), k, "#1a5fb4", f"{s(x[0])} {k}。要在前一個交易日(含)以前買進才算數" + (";現增 = 現金增資除權,要另外繳錢認購新股,不是發股利" if "增" in ks else ""), x[0])
    elif wait:
        a = (s(wait[0]), "已除息", "#8e44ad", f"{s(wait[0])} 已經除息," + (f"{s(wait[1])} 入帳" if wait[1] else "入帳日還查不到"), wait[0])
    else:
        a = ("待公告", "", "#9a6700", f"上一次 {s(ev[-1][0])},已經過了;下一次還沒公告", None)
    if pay:
        b = (s(pay[1]), f"{s(pay[0])[5:]} 除息" if fut and fut[0][0] != pay[0] else "", "#1a5fb4", f"除息日 {s(pay[0])} 那次的現金股利,{s(pay[1])} 入帳", pay[1])
    elif not cash:
        b = ("沒有現金", f"{s(fut[0][0])[5:]} 除權・{'只配股' if fut[0][2] == '權' else '現金增資'}", "#999", f"{s(fut[0][0])} 是" + ("配股除權,發的是股票;股票入帳日官方沒有統一公布" if fut[0][2] == "權" else "現金增資除權,要繳錢認購新股") + ",近 2 年沒有現金股利", None)
    else:
        b = ("待公告", "", "#9a6700", "下一次現金股利發放日還沒公告", None)
    return a, b


def tds(code):
    """兩格 <td>。表格第一次點表頭是由大到小 → 排序值用負的日期,最近的排最前面"""
    try:
        Z = info(code)
    except Exception as e:
        print("除權息:格子失敗", code, e); return "<td>—</td><td>—</td>"
    return "".join(f"<td data-v='{-date.fromisoformat(d).toordinal() if d else -9e6:.0f}' title='{tip}' style='color:{col};white-space:nowrap{';font-weight:700' if d else ''}'>{t}"
                   + (f"<br><small style='font-weight:400'>{sm}</small>" if sm else "") + "</td>" for t, sm, col, tip, d in Z)


TIP = ("下一次除權息日。藍色 = 還沒到;紫色 = 已除息、錢還沒入帳;入帳過了、下一次還沒公告 = 待公告;近 2 年沒配過 = 不配息", "現金股利發放日(入帳日)")


def ths(attr="title", cls="", tail=""):
    c = f" class='{cls}'" if cls else ""
    return f"<th{c} {attr}='{TIP[0]}'>除權息日{tail}</th><th{c} {attr}='{TIP[1]}'>入帳日期{tail}</th>"
