"""個股除權息日、現金股利發放日(入帳日)→ data/stk_div_days.json
來源:公開資訊觀測站 t108sb27 股利分派公告彙總表(除息交易日、除權交易日、現金股利發放日);
     證交所 TWT48U_ALL、櫃買中心 tpex_exright_prepost 除權息預告表(補上剛公告、彙總表還沒收錄的)
顯示:還沒到 = 藍色日期;已除息、還沒入帳 = 紫色日期;入帳過了、下一次還沒公告 = 待公告;近 2 年沒配過 = 不配息"""
import json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser

TPE = timezone(timedelta(hours=8))
FILE = "data/stk_div_days.json"
MOPS = "https://mopsov.twse.com.tw/mops/web/ajax_t108sb27"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
_D = None
LIMIT = 240
VER = 2                                                                    # 2 = 加上金額/股數


def num(v):
    try:
        x = float(str(v).replace(",", "").strip()); return x if x > 0 else None
    except ValueError:
        return None                                                        # 尚未公告、註4、空白


def fm(x):
    """金額:最多 3 位小數(小於 0.1 元取 4 位),去掉尾巴的 0"""
    return f"{x:,.{4 if x < .1 else 3}f}".rstrip("0").rstrip(".")


def actual(years):
    """交易所除權息計算結果表(已經除過的,每天補進 data/stk/xr)→ {(代號, 日期, 種類): [數字, 認購價?]},ETF 也在裡面"""
    out = {}
    for y in years:
        try:
            J = json.load(open(f"data/stk/xr/{y}.json", encoding="utf-8"))
        except Exception:
            continue
        for k in ("tw_div", "otc_div_old", "otc_div"):
            v = J.get(k) or {}; t = (v.get("tables") or [{}])[0]; F = v.get("fields") or t.get("fields") or []; R = v.get("data") or t.get("data") or []
            g = lambda r, w: r[F.index(w)] if w in F and F.index(w) < len(r) else None
            for r in R:
                c = str(g(r, "股票代號") or g(r, "代號") or "").strip(); d = roc(g(r, "資料日期") or g(r, "除權息日期")); q = str(g(r, "權/息") or "")
                if not c or not d: continue
                if k == "tw_div":
                    if q == "息" and num(g(r, "權值+息值")): out[(c, d, "息")] = [num(g(r, "權值+息值"))]
                else:
                    if num(g(r, "現金股利")): out[(c, d, "息")] = [num(g(r, "現金股利"))]
                    if num(g(r, "每仟股無償配股")): out[(c, d, "權")] = [num(g(r, "每仟股無償配股"))]
                    if num(g(r, "按持股比例仟股認購")): out[(c, d, "增")] = [num(g(r, "按持股比例仟股認購")), num(g(r, "現金增資認購價"))]
    return out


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


class _Rows(HTMLParser):
    """把網頁裡所有表格列依序收成 [(全是表頭?, [(文字, colspan, rowspan), …]), …];沒寫結尾標籤也沒關係,一次掃完"""
    def __init__(self):
        super().__init__(convert_charrefs=True); self.rows = []; self.row = None; self.cell = None

    def _endc(self):
        if self.cell is not None: self.row[1].append((re.sub(r"\s+", "", "".join(self.cell[0])), *self.cell[1:])); self.cell = None

    def _endr(self):
        self._endc()
        if self.row and self.row[1]: self.rows.append((self.row[0], self.row[1]))
        self.row = None

    def handle_starttag(self, tag, at):
        if tag in ("tr", "table"):
            self._endr()
            if tag == "tr": self.row = [True, []]
        elif tag in ("td", "th"):
            if self.row is None: self.row = [True, []]
            self._endc(); a = dict(at); n = lambda k: max(1, min(60, int((re.findall(r"\d+", a.get(k) or "") or ["1"])[0])))
            if tag == "td": self.row[0] = False
            self.cell = ([], n("colspan"), n("rowspan"))

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.row is not None: self._endc()
        elif tag in ("tr", "table"): self._endr()

    def handle_data(self, d):
        if self.cell is not None: self.cell[0].append(d)


def parse(html):
    """彙總表 → [(代號, 除息日, 除權日, 發放日, 每股現金, 每張配股)]。表頭有合併儲存格,先攤平再用欄名找位置"""
    P = _Rows(); P.feed(html); P._endr()
    out, hold, idx, am = [], {}, None, ([], [])
    for head, cells in P.rows:
        if head or any(c[0] == "公司代號" for c in cells):                 # 表頭(可能兩列)
            row, q = [], list(cells)
            if any(c[0] == "公司代號" for c in cells): hold = {}
            while q or hold.get(len(row), (0, ""))[0] > 0:
                k = len(row)
                if hold.get(k, (0, ""))[0] > 0:
                    n, t = hold[k]; hold[k] = (n - 1, t); row.append(t); continue
                t, cs, rs = q.pop(0)
                for _ in range(cs):
                    if rs > 1: hold[len(row)] = (rs - 1, t)
                    row.append(t)
            f = lambda w: next((i for i, h in enumerate(row) if w in h), None)
            z = (f("公司代號"), f("除息交易日"), f("除權交易日"), f("現金股利發放日"))
            cs_ = [i for i, h in enumerate(row) if "現金" in h and "元/股" in h.replace("/", "/").replace("(", "(") and "特別股" not in h and "增資" not in h.replace("轉增資", "")]; st_ = [i for i, h in enumerate(row) if "轉增資配股" in h]
            if z[0] is not None and z[1] is not None: idx, am = z, (cs_, st_)
            continue
        v = [c[0] for c in cells]
        if idx is None or len(v) <= max(i for i in idx if i is not None) or not re.fullmatch(r"\d{4}[0-9A-Z]{0,2}", v[idx[0]]): continue
        g = lambda i: roc(v[i]) if i is not None else None
        q = [sum(num(v[i]) or 0 for i in ii if i < len(v)) or None for ii in am]
        out.append((v[idx[0]], g(idx[1]), g(idx[2]), g(idx[3]), q[0], q[1] and round(q[1] * 100, 4)))   # 配股 1 元 = 面額 10 元的 1/10 → 每張(1,000 股)配 100 股
    return out


def _read():
    J = json.load(open(FILE, encoding="utf-8")); return {**J["d"], "_ok": bool(J.get("ok"))}


def load(today=None):
    """整理好的資料。抓資料放在另一個程序、限時 LIMIT 秒:網站再怎麼慢或卡住,都不會拖住整個網頁更新(改用上次存的)"""
    global _D
    if _D is None:
        try:
            subprocess.run([sys.executable, "-u", os.path.abspath(__file__)], timeout=LIMIT, check=False)
        except subprocess.TimeoutExpired:
            print(f"除權息:超過 {LIMIT} 秒,先用已經抓到的", flush=True)
        except Exception as e:
            print("除權息:抓取程序失敗", e, flush=True)
        try:
            _D = _read()
        except Exception as e:
            print("除權息:還沒有資料,這次留空", e, flush=True); _D = {"_ok": False}
    return _D


def _save(D, at, ok, ver=VER):
    os.makedirs("data", exist_ok=True); tmp = FILE + ".tmp"
    json.dump(dict(at=at, ok=ok, v=ver, d=D), open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); os.replace(tmp, FILE)


def _load(today=None):
    """抓資料 → 存檔。{代號: [[日期, 發放日或 None, 種類 息/權/增, 數字, 認購價?], …]};數字:息 = 每股幾元、權 = 每張配幾股、增 = 每張可認購幾股"""
    now = today or datetime.now(TPE).date()
    try:
        J = json.load(open(FILE, encoding="utf-8"))
    except Exception:
        J = {}
    D = {c: {(x[0], x[2]): x[1] for x in v} for c, v in J.get("d", {}).items()}; n0 = 0
    A = {(c, x[0], x[2]): x[3:] for c, v in J.get("d", {}).items() for x in v if len(x) > 3}; old_v = J.get("v") != VER; at0 = "" if old_v else J.get("at", "")
    y = now.year - 1911; yrs = (y - 1, y) if J.get("ok") and not old_v else (y - 2, y - 1, y); good = 0
    if at0 != now.isoformat() or not J.get("ok"):                 # 彙總表一天抓一次就好(手動重跑不重抓)
        fail = 0
        for yy in yrs:
            for mk in ("sii", "otc"):
                if fail >= 2: break                                        # 網站連不上就先放棄,下次再抓
                try:
                    R = parse(_http(MOPS, dict(encodeURIComponent=1, step=1, firstin=1, off=1, TYPEK=mk, year=yy, month="", b_date="", e_date="", type="")))
                    new = {}
                    for c, ex, er, pay, ca, sh in R:
                        if ex: new.setdefault(c, {})[(ex, "息")] = pay or new.get(c, {}).get((ex, "息"))
                        if er: new.setdefault(c, {})[(er, "權")] = None
                        if ex and ca: A[(c, ex, "息")] = [ca]
                        if er and sh: A[(c, er, "權")] = [sh]
                    for c, v in new.items():
                        d = D.setdefault(c, {})
                        for k, p in v.items():
                            if not (k[1] == "權" and (k[0], "增") in d): d[k] = p or d.get(k)
                    n0 += len(R); good += len(new) >= 100
                    print(f"除權息:觀測站 {yy} 年 {mk} {len(R)} 筆", flush=True)
                    _save(_pack(D, now, A), J.get("at", ""), bool(J.get("ok")), J.get("v"))            # 抓到一張先存一張,逾時也不會白抓
                except Exception as e:
                    fail += 1; print("除權息:觀測站失敗", yy, mk, e)
                time.sleep(3)
    ok = bool(J.get("ok")) or good >= 4; A.update(actual(range(now.year - 2, now.year + 1)))        # 已經除過的:以交易所公布的實際數字為準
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
                        k = "增" if k == "權" and not free else k
                        up.setdefault(c, set()).add((d, k)); n1 += 1
                        sub = num(r.get("StockHoldingRatio") or r.get("SubscribedProRataInThousandShares")); fr = num(r.get("StockDividendRatio"))
                        z = [num(r.get("CashDividend"))] if k == "息" else [fr and fr * 1000] if k == "權" else [sub, num(r.get("SubscriptionPricePerShare"))]
                        if z[0]: A[(c, d, k)] = z
        except Exception as e:
            print("除權息:預告表失敗", e)
    td = now.isoformat()
    for c, v in up.items():
        d = D.setdefault(c, {})
        for dt, k in v:
            if k == "增" and (dt, "權") not in v: d.pop((dt, "權"), None)     # 觀測站把現金增資也列在「除權交易日」:配股率是 0 就以預告表為準
            old = [x for x in d if x[1] == k and x[0] >= td and x[0] != dt and abs((date.fromisoformat(x[0]) - date.fromisoformat(dt)).days) <= 45 and x not in v]
            for x in old: d[(dt, k)] = d.get((dt, k)) or d.pop(x)          # 除息日改期:以預告表為準
            d.setdefault((dt, k), None)
    P = _pack(D, now, A); done = good >= 2 or at0 == now.isoformat()
    if n0 or n1: _save(P, now.isoformat() if done else J.get("at", ""), ok, VER if done or not old_v else J.get("v"))
    CF = [x for v in P.values() for x in v if x[2] == "息"]; print(f"除權息:現金股利 {len(CF)} 筆,有金額 {sum(len(x) > 3 for x in CF)} 筆", flush=True)
    print(f"除權息:個股 {len(P)} 檔(觀測站 {n0} 筆、預告 {n1} 筆){'' if ok else ',彙總表還沒抓齊'}", flush=True)


def _pack(D, now, A={}):
    lim = (now - timedelta(days=760)).isoformat()
    P = {c: sorted(([a, p, k] + [round(z, 6) if z else z for z in A.get((c, a, k), [])] for (a, k), p in v.items() if a >= lim), key=lambda x: (x[0], x[2])) for c, v in D.items()}
    return {c: v for c, v in P.items() if v}


HOT = 8                                                                    # 單次除權息占股價 ≥ 8% → 警示
_R = None


def _ratio():
    """→ (最新收盤 {代號: 價}, 已除過的占比 {(代號, 日期): %})"""
    global _R
    if _R is None:
        try:
            Q = {c: v[1] for c, v in json.load(open("data/quotes.json", encoding="utf-8")).items()}
        except Exception:
            Q = {}
        H = {}; y = datetime.now(TPE).year
        for yy in (y - 1, y):
            try:
                J = json.load(open(f"data/stk/xr/{yy}.json", encoding="utf-8"))
            except Exception:
                continue
            for k in ("tw_div", "otc_div_old", "otc_div"):
                v = J.get(k) or {}
                for q in v.get("data") or (v.get("tables") or [{}])[0].get("data") or []:
                    a, b, d = num(q[3]), num(q[4]), roc(q[0])
                    if a and b and d: H[(str(q[1]).strip(), d)] = (1 - b / a) * 100
        _R = (Q, H)
    return _R


def pct(c, evs, td):
    """這次除權息(現金 + 配股)占股價幾 %;現金增資不算"""
    if not evs or any(x[2] == "增" for x in evs): return None
    Q, H = _ratio()
    if evs[0][0] < td or (c, evs[0][0]) in H: return H.get((c, evs[0][0]))
    if not Q.get(c) or any(len(x) < 4 or not x[3] for x in evs): return None
    ca = sum(x[3] for x in evs if x[2] == "息"); sh = sum(x[3] for x in evs if x[2] == "權") / 1000
    return (1 - (Q[c] - ca) / (1 + sh) / Q[c]) * 100


def hot(v):
    return "" if v is None else f"<br>占股價 {v:.1f}%" if v < HOT else f"<br><b style='background:#c0392b;color:#fff;border-radius:999px;padding:0 6px'>⚠ 占股價 {v:.1f}%</b>"


HOT_TIP = "⚠ 單次占股價 8% 以上:除權息當天買、抱 60 個交易日,2010~2026 共 1,207 筆,平均 −5.5%、勝率 31%、賺賠比 0.96、比同期其他股票少 3.7%,不建議除息當天搶進"


def amt(evs):
    """同一天的權、息 → (格子裡的短字, 說明)"""
    a, b = [], []
    for x in sorted(evs, key=lambda x: "息權增".index(x[2])):
        z = x[3] if len(x) > 3 else None
        if x[2] == "息": a.append(f"每股 {fm(z)} 元" if z else "金額待公告"); b.append(f"現金股利每股 {fm(z)} 元,一張(1,000 股)約 {z * 1000:,.0f} 元" if z else "現金股利金額還沒公告")
        elif x[2] == "權": a.append(f"每張配 {z:,.1f} 股".replace(".0 股", " 股") if z else "配股數待公告"); b.append(f"配股:一張(1,000 股)配 {z:,.2f} 股,免費" if z else "配股數還沒公告")
        else:
            q = x[4] if len(x) > 4 else None
            a.append((f"每張可認 {z:,.1f} 股".replace(".0 股", " 股") if z else "認購股數待公告") + (f"<br>認購價 {fm(q)} 元" if q else "<br>認購價待公告")); b.append("現金增資" + (f":一張(1,000 股)可認購約 {z:,.1f} 股" if z else "") + (f",認購價每股 {fm(q)} 元" if q else ",認購價還沒公告") + ",要另外繳錢")
    return "<br>".join(a), ";".join(b)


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
        gp = [y for y in fut if y[0] == x[0]]; am = amt(gp); pv = pct(c, gp, td); a = (s(x[0]), k + "<br>" + am[0] + hot(pv), "#1a5fb4", f"{s(x[0])} {k}。{am[1]}。要在前一個交易日(含)以前買進才算數" + (";現增 = 現金增資除權,要另外繳錢認購新股,不是發股利" if "增" in ks else "") + (";" + HOT_TIP if pv and pv >= HOT else ""), x[0])
    elif wait:
        pv = pct(c, [y for y in ev if y[0] == wait[0]], td); am = amt([wait]) if len(wait) > 3 else ("", ""); a = (s(wait[0]), "已除息" + ("<br>" + am[0] if am[0] else "") + hot(pv), "#8e44ad", f"{s(wait[0])} 已經除息" + (f"({am[1]})" if am[1] else "") + "," + (f"{s(wait[1])} 入帳" if wait[1] else "入帳日還查不到") + (";" + HOT_TIP if pv and pv >= HOT else ""), wait[0])
    else:
        l_ = [y for y in ev if y[0] == ev[-1][0]]; am = amt(l_); has = all(len(y) > 3 for y in l_)
        pv = pct(c, l_, td) if (date.fromisoformat(td) - date.fromisoformat(l_[0][0])).days <= 90 else None; pv = pv if pv and pv >= HOT else None       # 除完 90 天內(約 60 個交易日)占比太高的繼續提醒
        a = ("待公告", ("上次 " + am[0] if has else f"{s(l_[0][0])[5:]} 除權息" if pv else "") + hot(pv), "#9a6700", f"上一次 {s(ev[-1][0])},已經過了" + (f"({am[1]})" if has else "") + ";下一次還沒公告" + (";" + HOT_TIP if pv else ""), None)
    if pay:
        am = amt([pay]) if len(pay) > 3 else ("", ""); b = (s(pay[1]), f"{s(pay[0])[5:]} 除息" + ("<br>" + am[0] if am[0] else "") if fut and fut[0][0] != pay[0] else "", "#1a5fb4", f"除息日 {s(pay[0])} 那次" + (f"({am[1]})" if am[1] else "") + f",{s(pay[1])} 入帳", pay[1])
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


TIP = ("下一次除權息日。藍色 = 還沒到;紫色 = 已除息、錢還沒入帳;入帳過了、下一次還沒公告 = 待公告;近 2 年沒配過 = 不配息。小字是每股配多少現金、每張配幾股;待公告的顯示上次的數字", "現金股利發放日(入帳日)")


def ths(attr="title", cls="", tail=""):
    c = f" class='{cls}'" if cls else ""
    return f"<th{c} {attr}='{TIP[0]}'>除權息日{tail}</th><th{c} {attr}='{TIP[1]}'>入帳日期{tail}</th>"


if __name__ == "__main__":
    import faulthandler
    faulthandler.dump_traceback_later(LIMIT - 30, exit=False)                # 快逾時還沒跑完 → 印出卡在哪一行
    _load()
    faulthandler.cancel_dump_traceback_later()
