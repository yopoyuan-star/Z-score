"""上市櫃每季綜合損益表(公開資訊觀測站 t163sb04 彙總表,2013 起 IFRS)→ data/fin.csv.gz
欄位:yq(2026Q3)、code(T/O+代號)、rev 營收、gp 營業毛利、op 營業利益、ni 本期淨利、nip 歸屬母公司淨利、eps 基本每股盈餘
金額單位:千元,為「當年累計」(Q3 = 1~9 月);單季 = 本季累計 − 上季累計
用法:python fin.py            補缺的季度 + 重抓最近 3 季(可重複執行,接著補)
"""
import csv, gzip, io, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
PATH = "data/fin.csv.gz"
HEAD = ["yq", "code", "rev", "gp", "op", "ni", "nip", "eps"]
URL = "https://mopsov.twse.com.tw/mops/web/ajax_t163sb04"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
      "Content-Type": "application/x-www-form-urlencoded", "Referer": "https://mopsov.twse.com.tw/mops/web/t163sb04"}
SLEEP = 5
COLS = {"rev": [("營業收入",), ("淨收益",), ("收益",)],                 # 依序找,第一個符合的欄位
        "gp": [("營業毛利（毛損）淨額",), ("營業毛利（毛損）",)],
        "op": [("營業利益",)],
        "ni": [("本期淨利（淨損）",), ("本期稅後淨利（淨損）",)],
        "nip": [("歸屬於母公司業主",)],
        "eps": [("基本每股盈餘",)]}
_cell = lambda c: re.sub(r"<[^>]+>|&nbsp;", "", c).strip()


def _num(s):
    s = s.replace(",", "").strip()
    if s in ("", "--", "-"): return ""
    try: return float(s)
    except ValueError: return ""


def _map(hd):
    m = {}
    if any("利息淨收益" in h for h in hd) and any("利息以外淨損益" in h for h in hd):   # 銀行:淨收益 = 利息淨收益 + 利息以外淨損益
        m["rev"] = ("bank", hd.index(next(h for h in hd if "利息淨收益" in h)), hd.index(next(h for h in hd if "利息以外淨損益" in h)))
    for k, pats in COLS.items():
        if k in m: continue
        for (p,) in pats:
            hit = [i for i, h in enumerate(hd) if p in h and not (k == "nip" and "綜合損益" in h) and not (k == "rev" and "成本" in h)]
            if hit: m[k] = hit[0]; break
    return m


def parse(html, pre):
    out, hd, m = {}, None, {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I):
        cs = [_cell(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, flags=re.S | re.I)]
        if not cs: continue
        if cs[0].replace(" ", "") == "公司代號": hd = [c.replace(" ", "") for c in cs]; m = _map(hd); continue
        if hd is None or not re.fullmatch(r"\d{4,6}[A-Z]?", cs[0]) or len(cs) < len(hd): continue
        r = {}
        for k in HEAD[2:]:
            j = m.get(k)
            if j is None: r[k] = ""
            elif isinstance(j, tuple):
                a, b = _num(cs[j[1]]), _num(cs[j[2]]); r[k] = (a or 0) + (b or 0) if a != "" or b != "" else ""
            else: r[k] = _num(cs[j])
        out[pre + cs[0]] = r
    return out


def fetch(typ, roc, s):
    body = urllib.parse.urlencode(dict(encodeURIComponent=1, step=1, firstin=1, off=1, isQuery="Y", TYPEK=typ, year=roc, season=f"{s:02d}")).encode()
    for k in range(4):
        try:
            b = urllib.request.urlopen(urllib.request.Request(URL, data=body, headers=UA), timeout=90).read().decode("utf-8", "ignore")
            if "查詢過於頻繁" in b or "Overrun" in b: print("  太頻繁,等 60 秒"); time.sleep(60); continue
            return b
        except Exception as e:
            print("  ⚠", typ, roc, s, e); time.sleep(15 * (k + 1))
    return ""


def load():
    if not os.path.exists(PATH): return {}
    with gzip.open(PATH, "rt", encoding="utf-8") as f:
        return {(r["yq"], r["code"]): r for r in csv.DictReader(f)}


def save(D):
    rows = sorted(D.values(), key=lambda r: (r["yq"], r["code"]))
    with gzip.open(PATH, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, HEAD); w.writeheader()
        for r in rows: w.writerow({k: (int(v) if isinstance(v, float) and v.is_integer() else v) for k, v in r.items()})


def run(budget=3000):
    t0 = time.time(); D = load(); have = {k[0] for k in D}
    now = datetime.now(TPE).date(); qs = []
    for y in range(2013, now.year + 1):
        for s in range(1, 5):
            if (now.year, (now.month - 1) // 3 + 1) <= (y, s): continue           # 本季還沒結束
            qs.append((y, s))
    recent = set(qs[-3:])
    todo = [q for q in reversed(qs) if q in recent or f"{q[0]}Q{q[1]}" not in have]
    print("要抓", len(todo), "季", todo[:6], "…")
    for y, s in todo:
        if time.time() - t0 > budget: print("時間到,下次接著補"); break
        yq = f"{y}Q{s}"; n = 0
        for typ, pre in (("sii", "T"), ("otc", "O")):
            got = parse(fetch(typ, y - 1911, s), pre); time.sleep(SLEEP)
            for code, r in got.items(): D[(yq, code)] = dict(yq=yq, code=code, **r)
            n += len(got)
            if got and typ == "sii" and "T2330" in got: print("   ", yq, "台積電", got["T2330"])
        print(yq, n, "家", f"{time.time() - t0:.0f}s", flush=True)
        if n: save(D)
    save(D)
    print("共", len(D), "筆,季度", len({k[0] for k in D}))


if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    run(int(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 3000)
