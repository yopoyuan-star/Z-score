"""美股產業預估本益比(FactSet《Earnings Insight》每週五免費 PDF,第 30~33 頁的「S&P 500 Sector-Level Forward 12-Month P/E Ratios」圖)

圖下方有數據表(Fwd P/E、5-Yr Avg、10-Yr Avg),用 tesseract 逐格 OCR 讀出 11 個產業 + S&P 500。
資料存 data/sector_pe.csv(date,sector,fwd,avg5,avg10);第一次執行會往回補約兩年的週資料。
需要:pip install pypdf pillow;apt-get install tesseract-ocr(daily workflow 已加)
"""
import csv, io, os, re, subprocess, time, urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np

PATH = "data/sector_pe.csv"
GPATH = "data/sector_growth.csv"               # 各產業 CY 當年/明年 預估獲利成長率(%)
BASE = "https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
ET = timezone(timedelta(hours=-5))
UA = {"User-Agent": "Mozilla/5.0"}
SEC = [("Disc", "非必需消費"), ("Stap", "必需消費"), ("Indus", "工業"), ("Health", "醫療保健"), ("Real", "房地產"), ("Comm", "通訊服務"),
       ("500", "標普500"), ("Util", "公用事業"), ("Mater", "原物料"), ("Info", "資訊科技"), ("Financ", "金融"), ("Energ", "能源")]
ORDER = [z for _, z in SEC]


def _name(lab):
    s = re.sub(r"\s", "", lab)
    for k, z in SEC:
        if k.lower() in s.lower(): return z
    if "Tech" in s: return "資訊科技"
    if "S&P" in s or "SP5" in s: return "標普500"
    return None


def _ocr(img, num=False, psm=7):
    from PIL import Image, ImageOps
    img = img.resize((img.width * 5, img.height * 5), Image.LANCZOS)
    img = ImageOps.autocontrast(img.convert("L")).point(lambda v: 255 if v > 150 else 0)
    img = ImageOps.expand(img, border=20, fill=255)
    buf = "/tmp/_spc.png"; img.save(buf)
    args = ["tesseract", buf, "-", "--psm", str(psm)]
    if num: args += ["-c", "tessedit_char_whitelist=0123456789.-%"]
    return subprocess.run(args, capture_output=True, text=True, timeout=60).stdout.strip()


def _grid(data, title=False):
    """圖片 bytes → [(產業, [每列數字字串...])];圖下數據表的格線偵測後逐格 OCR。title=True 另回傳圖標題文字"""
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGB")
    g = np.array(im).astype(int).mean(2); H, W = g.shape
    if W < 600 or H < 400: return ([], "") if title else []
    d = g < 200
    Y = []
    for y in range(int(H * 0.6), H - 3):
        if d[y].sum() > W * 0.85 and (not Y or y - Y[-1] > 2): Y.append(y)
    blk = [Y[-1]] if Y else []
    for y in reversed(Y[:-1]):
        if blk[0] - y < 40: blk.insert(0, y)
        else: break
    out = []
    if len(blk) >= 3:
        cs = d[blk[0]:blk[-1]].sum(0)
        X = []
        for x in range(W):
            if cs[x] > (blk[-1] - blk[0]) * 0.8 and (not X or x - X[-1] > 2): X.append(x)
        lab_y0, lab_y1, vr = blk[0] + 2, blk[1] - 1, blk[1:]               # 第一格是產業名稱,下面每列是數字
        for ci in range(len(X) - 1):
            x0, x1 = X[ci] + 2, X[ci + 1] - 1
            if x1 - x0 < 20: continue
            nm = _name(_ocr(im.crop((x0, lab_y0, x1, lab_y1)), psm=6).replace("\n", " "))
            if not nm: continue
            out.append((nm, [_ocr(im.crop((x0, vr[r] + 2, x1, vr[r + 1] - 1)), num=True) for r in range(len(vr) - 1)]))
    if title:
        return out, _ocr(im.crop((0, 0, W, int(H * 0.06))), psm=7)
    return out


def _num(t):
    try: return float(t.replace("%", "").replace("−", "-"))
    except Exception: return None


def _table(data):
    """本益比圖 → {產業: (fwd, avg5, avg10)}"""
    out = {}
    for nm, v in _grid(data):
        v = [_num(x) for x in v] + [None] * 3
        if v[0] is not None and 3 <= v[0] <= 80: out[nm] = tuple(v[:3])
    return out


def parse_growth(b):
    """CY 當年/明年 各產業獲利成長率 → {年: {產業: (今天, 9/30 時)}}"""
    import pypdf
    r = pypdf.PdfReader(io.BytesIO(b)); res = {}
    for p in r.pages:
        t = p.extract_text() or ""
        m = re.search(r"CY\s*(20\d\d):\s*Growth", t)
        if not m: continue
        for im in sorted(p.images, key=lambda z: -len(z.data))[:3]:
            grid, ttl = _grid(im.data, title=True)
            if "Earn" not in ttl and "EPS" not in ttl: continue
            yr = re.search(r"20\d\d", ttl); yr = yr.group(0) if yr else m.group(1)
            tb = {}
            for nm, v in grid:
                v = [_num(x) for x in v] + [None, None]
                if v[0] is not None and -100 < v[0] < 1000: tb[nm] = (v[0], v[1])
            if len(tb) >= 11 and "標普500" in tb: res[yr] = tb
    return res


def parse_pdf(b):
    import pypdf
    r = pypdf.PdfReader(io.BytesIO(b))
    for p in r.pages:
        t = p.extract_text() or ""
        if "Sector Level" not in t or "P/E" not in t or "Trailing" in t.split("Sector Level")[0][-40:]:
            continue
        for im in sorted(p.images, key=lambda z: -len(z.data)):
            tb = _table(im.data)
            if len(tb) >= 11 and "標普500" in tb: return tb
    return {}


def _get(name):
    try:
        b = urllib.request.urlopen(urllib.request.Request(BASE.format(name), headers=UA), timeout=40).read()
        return b if b[:4] == b"%PDF" else None
    except Exception:
        return None


def load():
    if not os.path.exists(PATH): return []
    return list(csv.DictReader(open(PATH, encoding="utf-8")))


def save(rows):
    os.makedirs("data", exist_ok=True)
    rows = sorted({(r["date"], r["sector"]): r for r in rows}.values(), key=lambda r: (r["date"], ORDER.index(r["sector"]) if r["sector"] in ORDER else 99))
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "sector", "fwd", "avg5", "avg10"]); w.writeheader(); w.writerows(rows)


def _fetch_week(friday):
    """某一週的報告(週五,遇假日改週四;檔名可能多 A)→ (日期, 表)"""
    for d in (friday, friday - timedelta(days=1), friday + timedelta(days=1)):
        for suf in ("A", ""):
            b = _get(f"{d:%m%d%y}{suf}")
            if b:
                tb = parse_pdf(b)
                if tb:
                    try: gr = parse_growth(b)
                    except Exception as e: print("FactSet 獲利成長:讀取失敗", e); gr = {}
                    return d, tb, gr
                print("FactSet 產業本益比:讀不到表", d, suf)
    return None, {}, {}


def gload():
    if not os.path.exists(GPATH): return []
    return list(csv.DictReader(open(GPATH, encoding="utf-8")))


def gsave(rows):
    rows = sorted({(r["date"], r["year"], r["sector"]): r for r in rows}.values(), key=lambda r: (r["date"], r["year"], ORDER.index(r["sector"]) if r["sector"] in ORDER else 99))
    with open(GPATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "year", "sector", "eg", "eg_ref"]); w.writeheader(); w.writerows(rows)


def update(budget=240, back_weeks=104):
    t0 = time.time()
    rows = load(); have = sorted({r["date"] for r in rows})
    today = datetime.now(ET).date()
    fri = today - timedelta(days=(today.weekday() - 4) % 7)              # 最近一個週五(美東)
    last = datetime.strptime(have[-1], "%Y-%m-%d").date() if have else None
    weeks = [fri - timedelta(weeks=k) for k in range(0, back_weeks if len(have) < 20 else 2)]
    added = 0; grows = gload(); gdates = {r["date"] for r in grows}
    if have and have[-1] not in gdates and len(have) >= 1:             # 舊版只存本益比:最新一週補抓獲利成長
        weeks = [fri] + [w_ for w_ in weeks if w_ != fri]
    for f in weeks:
        if time.time() - t0 > budget: break
        done_pe = any(abs((datetime.strptime(h, "%Y-%m-%d").date() - f).days) <= 1 for h in have)
        done_g = any(abs((datetime.strptime(h, "%Y-%m-%d").date() - f).days) <= 1 for h in gdates)
        if done_pe and (done_g or f != fri): continue
        if last and f < last and len(have) >= 20: continue
        d, tb, gr = _fetch_week(f)
        for yr, t in (gr or {}).items():
            for nm, (a, b0) in t.items():
                grows.append(dict(date=f"{d:%Y-%m-%d}", year=yr, sector=nm, eg=a, eg_ref="" if b0 is None else b0))
        if gr: gdates.add(f"{d:%Y-%m-%d}"); gsave(grows)
        if tb and not done_pe:
            for nm, (a, b5, b10) in tb.items():
                rows.append(dict(date=f"{d:%Y-%m-%d}", sector=nm, fwd=a, avg5=b5 if b5 is not None else "", avg10=b10 if b10 is not None else ""))
            have.append(f"{d:%Y-%m-%d}"); added += 1
    if added: save(rows)
    print(f"美股產業本益比:新增 {added} 週,共 {len(set(r['date'] for r in rows))} 週")
    return load()


def _f(v):
    try: return float(v)
    except Exception: return None


def _hv(x0, x1, w, labels):
    import html as _h, json as _j
    return ' data-hv="' + _h.escape(_j.dumps({"x0": round(x0, 1), "x1": round(x1, 1), "w": w, "d": labels}, ensure_ascii=False)) + '"'


def _spark(vals, W=90, H=22, days=None, nm=""):
    v = [x for x in vals if x is not None]
    if len(v) < 3: return ""
    lo, hi = min(v), max(v); rg = (hi - lo) or 1
    pts = " ".join(f"{i * (W - 4) / (len(vals) - 1) + 2:.1f},{H - 3 - ((x - lo) / rg) * (H - 6):.1f}" for i, x in enumerate(vals) if x is not None)
    lx, ly = pts.split(" ")[-1].split(",")
    tip = _hv(2, W - 2, W, [f"{nm} {d.replace('-', '/')}\n預估本益比 {'—' if x is None else f'{x:.1f} 倍'}" for d, x in zip(days, vals)]) if days else ""
    return f"<svg width={W} height={H} viewBox='0 0 {W} {H}' style='vertical-align:middle'{tip}><polyline points='{pts}' fill=none stroke='#1a5fb4' stroke-width=1.4 /><circle cx={lx} cy={ly} r=2.2 fill='#c0392b'/></svg>"


def page_html():
    rows = update()
    if not rows: return "", ""
    dates = sorted({r["date"] for r in rows}); last = dates[-1]; prev = dates[-2] if len(dates) > 1 else None
    by = {}
    for r in rows: by.setdefault(r["sector"], {})[r["date"]] = r
    cur = sorted([(s, by[s][last]) for s in by if last in by[s]], key=lambda z: -_f(z[1]["fwd"]))
    hist = dates[-52:]
    G = gload(); gd = sorted({r["date"] for r in G}); gl = gd[-1] if gd else None
    gyrs = sorted({r["year"] for r in G if r["date"] == gl}) if gl else []
    gmap = {(r["year"], r["sector"]): r for r in G if r["date"] == gl}
    ST = "<b style='color:#e6a100'>★</b>"
    def gcell(yr, s_):
        r_ = gmap.get((yr, s_))
        if not r_: return "<td></td>"
        v = _f(r_["eg"]); rf = _f(r_["eg_ref"])
        pr = gmap.get((str(int(yr) - 1), s_))                            # 明年成長 > 今年 → 打星號
        star = ST if pr is not None and _f(pr["eg"]) is not None and v > _f(pr["eg"]) else ""
        c_ = "#d9534f" if v > 0 else "#2e9e5b" if v < 0 else "inherit"
        tt = f" title='9/30 時預估 {rf:+.1f}%'" if rf is not None else ""
        return f"<td{tt} style='color:{c_}'>{star}{v:+.1f}%</td>"
    trs = ""
    for s, r in cur:
        fwd, a5, a10 = _f(r["fwd"]), _f(r["avg5"]), _f(r["avg10"])
        pv = _f(by[s][prev]["fwd"]) if prev and prev in by[s] else None
        rel = (fwd / a5 - 1) * 100 if a5 else None
        rc = "#c0392b" if rel is not None and rel > 5 else "#2e9e5b" if rel is not None and rel < -5 else "inherit"
        ch = "" if pv is None else f"<span style='color:{'#d9534f' if fwd > pv else '#2e9e5b' if fwd < pv else 'inherit'}'>{fwd - pv:+.1f}</span>"
        sp = _spark([_f(by[s][d]["fwd"]) if d in by[s] else None for d in hist], days=hist, nm=s)
        trs += (f"<tr{' class=spx' if s == '標普500' else ''}><td class=l>{s}</td><td><b>{fwd:.1f}</b>倍</td><td>{ch}</td><td>{'' if a5 is None else (ST if fwd < a5 else '') + f'{a5:.1f}'}</td>"
                f"<td>{'' if a10 is None else (ST if fwd < a10 else '') + f'{a10:.1f}'}</td><td style='color:{rc};font-weight:700'>{'' if rel is None else f'{rel:+.0f}%'}</td>"
                + "".join(gcell(yr, s) for yr in gyrs) + f"<td>{sp}</td></tr>")
    # 長條圖:目前 vs 5 年平均
    W, H, P = 860, 230, 30
    n = len(cur); bw = (W - P - 10) / n
    mx = max(max(_f(r["fwd"]) or 0, _f(r["avg5"]) or 0, _f(r["avg10"]) or 0) for _, r in cur) * 1.12
    y = lambda v: H - 40 - v / mx * (H - 60)
    bars = ""
    for i, (s, r) in enumerate(cur):
        x = P + i * bw
        for k, (key, col) in enumerate((("fwd", "#1a2b4c"), ("avg5", "#29a9e0"), ("avg10", "#8cc63f"))):
            v = _f(r[key])
            if v is None: continue
            bars += f"<rect x={x + 6 + k * (bw - 12) / 3:.1f} y={y(v):.1f} width={(bw - 12) / 3 - 1:.1f} height={H - 40 - y(v):.1f} fill='{col}'></rect>"
        bars += f"<text x={x + bw / 2:.1f} y={y(max(_f(r[q]) or 0 for q in ('fwd', 'avg5', 'avg10'))) - 4:.1f} font-size=11 text-anchor=middle fill='#1a2b4c' font-weight=700>{_f(r['fwd']):.1f}</text>"
        bars += f"<text x={x + bw / 2:.1f} y={H - 24} font-size=11.5 text-anchor=middle fill='{'#c0392b' if s == '標普500' else '#555'}'>{s}</text>"
    _n1 = lambda r, k: "—" if _f(r[k]) is None else f"{_f(r[k]):.1f} 倍"
    tip = _hv(P + bw / 2, P + (n - .5) * bw, W, [f"{s}\n預估本益比 {_n1(r, 'fwd')}\n5 年平均 {_n1(r, 'avg5')}\n10 年平均 {_n1(r, 'avg10')}" + (f"\n比 5 年平均 {(_f(r['fwd']) / _f(r['avg5']) - 1) * 100:+.0f}%" if _f(r['avg5']) else "") for s, r in cur])
    svg = (f"<div style='position:relative'><svg viewBox='0 0 {W} {H}' style='width:100%;height:auto;display:block'{tip}><line x1={P} x2={W - 10} y1={H - 40} y2={H - 40} stroke='#999'/>{bars}"
           f"<rect x={P} y={H - 14} width=10 height=10 fill='#1a2b4c'/><text x={P + 14} y={H - 5} font-size=11>預估本益比</text>"
           f"<rect x={P + 100} y={H - 14} width=10 height=10 fill='#29a9e0'/><text x={P + 114} y={H - 5} font-size=11>5 年平均</text>"
           f"<rect x={P + 190} y={H - 14} width=10 height=10 fill='#8cc63f'/><text x={P + 204} y={H - 5} font-size=11>10 年平均</text></svg></div>")
    spx = by.get("標普500", {}).get(last)
    css = ("<style>.spm{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9998;display:none;align-items:center;justify-content:center}.spm.on{display:flex}"
           ".spb{background:var(--bg,#fff);color:var(--txt,#222);width:min(900px,97vw);max-height:94vh;overflow:auto;border-radius:10px;padding:12px 16px;box-sizing:border-box;box-shadow:0 6px 30px rgba(0,0,0,.35);font-size:13.5px;line-height:1.45}"
           ".spb h3{margin:0 0 4px;font-size:17px}.spx_{float:right;border:1.5px solid #1a5fb4;color:#1a5fb4;background:var(--bg,#fff);border-radius:6px;padding:2px 10px;font-weight:700;cursor:pointer}"
           ".spb table{border-collapse:collapse;width:100%;margin-top:6px}.spb th,.spb td{border-bottom:1px solid var(--line,#e5e5e5);padding:4px 6px;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}"
           ".spb th{font-size:12px;color:var(--mut,#777)}.spb td.l,.spb th.l{text-align:left}.spb tr.spx td{background:#fff8d6}.spb .sm{font-size:12px;color:var(--mut,#777)}.spt{overflow-x:auto}</style>")
    body = (f"<div class=spm id=spm><div class=spb><button class=spx_>✕</button><h3>🇺🇸 美股產業預估本益比</h3>"
            f"<div class=sm>資料日 {last.replace('-', '/')}(FactSet,每週五更新)" + (f"・標普500 {_f(spx['fwd']):.1f} 倍,5 年平均 {_f(spx['avg5']):.1f}、10 年平均 {_f(spx['avg10']):.1f}" if spx else "") + "</div>"
            f"{svg}<div class=spt><table><tr><th class=l>產業</th><th>預估本益比</th><th>比上週</th><th>5 年平均</th><th>10 年平均</th><th>相對 5 年平均</th>" + "".join(f"<th>{y} 年<br>獲利成長</th>" for y in gyrs) + f"<th>近一年走勢</th></tr>{trs}</table></div>"
            "<div class=sm style='margin-top:6px'>預估本益比 = 股價 ÷ 未來 12 個月預估每股盈餘(FactSet 分析師共識)。獲利成長 = 該年度預估盈餘比前一年成長多少(分析師共識,滑鼠移上去看 9/30 時的預估)。<b style='color:#e6a100'>★</b> = 預估本益比低於該平均(比歷史便宜)/ 明年獲利成長高於今年(成長加速)。相對 5 年平均 &gt; +5% 標紅(偏貴)、&lt; −5% 標綠(偏便宜)。"
            "資料來源:FactSet《Earnings Insight》每週報告的產業本益比圖,自動辨識圖下數據表;和 Yardeni 等其他來源的數字會略有不同。本益比高低不代表短期漲跌,不是投資建議。</div></div></div>"
            "<script>(function(){var m=document.getElementById('spm');if(!m)return;document.addEventListener('click',function(e){var o=e.target.closest&&e.target.closest('.spopen');"
            "if(o){e.preventDefault();m.classList.add('on');return}if(e.target===m||e.target.classList.contains('spx_'))m.classList.remove('on')});"
            "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.classList.remove('on')})})();</script>")
    chip = ("<a href='#' class=spopen style='padding:7px 12px;border-radius:999px;background:#eef1f5;color:#1a5fb4;font-size:13px;font-weight:600;text-decoration:none' "
            f"title='美股 11 個產業 + 標普500 的預估本益比,和 5 年、10 年平均比較(FactSet,{last})'>🇺🇸 產業本益比" + (f" {_f(spx['fwd']):.1f}" if spx else "") + "</a>")
    return chip, css + body


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1].endswith(".pdf"):
        print(parse_pdf(open(sys.argv[1], "rb").read()))
    else:
        c, h = page_html()
        open("/tmp/sp_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + c + h + "<script>document.getElementById('spm').classList.add('on')</script></body></html>")
        print(c)
