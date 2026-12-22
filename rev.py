"""上市櫃月營收(公開資訊觀測站舊版 mopsov,每月一頁全部公司)→ data/rev.csv.gz
欄位:ym(2026-11),code(T2330/O5483),rev(當月營收,千元),rev_ly(去年同月),yoy(%)
用法:python rev.py            補歷史(從 2001/1 起,缺的月份;一次最多跑 budget 秒,沒補完再跑一次)
      python rev.py --update   網站每天跑:只補最近 3 個月
"""
import csv, gzip, os, re, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0"}
PATH = "data/rev.csv.gz"
HEAD = ["ym", "code", "rev", "rev_ly", "yoy"]


def _num(s):
    try: return float(re.sub(r"<[^>]*>", "", s).replace(",", "").strip())
    except Exception: return None


def fetch(y, m, mk):
    """mk = sii(上市) / otc(上櫃);回傳 [(code, rev, rev_ly, yoy)];該月沒公布回傳 None"""
    roc = y - 1911
    for suf in (f"{roc}_{m}_0.html", f"{roc}_{m}.html"):
        url = f"https://mopsov.twse.com.tw/nas/t21/{mk}/t21sc03_{suf}"
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()
        except Exception as e:
            if "404" in str(e): continue
            raise
        t = b.decode("big5", "ignore")
        out = []
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S | re.I):
            td = re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)
            if len(td) < 7: continue
            code = re.sub(r"<[^>]*>|\s", "", td[0])
            if not (len(code) == 4 and code.isdigit()): continue
            out.append((code, _num(td[2]), _num(td[4]), _num(td[6])))
        if len(out) > 50: return out
    return None


def load():
    if not os.path.exists(PATH): return []
    with gzip.open(PATH, "rt", encoding="utf-8") as f: return list(csv.DictReader(f))


def save(rows):
    os.makedirs("data", exist_ok=True)
    rows.sort(key=lambda r: (r["ym"], r["code"]))
    with gzip.open(PATH, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEAD); w.writeheader(); w.writerows(rows)


def run(update=False, budget=3000):
    t0 = time.time(); rows = load()
    have = {(r["ym"], r["code"][0]) for r in rows}
    now = datetime.now(TPE).date()
    months = []
    y, m = (2001, 1)
    while (y, m) < (now.year, now.month):
        months.append((y, m)); m += 1
        if m == 13: y, m = y + 1, 1
    if update: months = months[-3:]
    added = 0
    for (y, m) in reversed(months):                                  # 新的先補
        for pre, mk in (("T", "sii"), ("O", "otc")):
            ym = f"{y}-{m:02d}"
            if (ym, pre) in have and not update: continue
            if time.time() - t0 > budget: break
            try:
                r = fetch(y, m, mk)
            except Exception as e:
                print("⚠", ym, mk, e); time.sleep(20); continue
            time.sleep(3)
            if not r: continue
            rows = [x for x in rows if not (x["ym"] == ym and x["code"][0] == pre)]
            rows += [dict(ym=ym, code=pre + c, rev=a, rev_ly=b, yoy=v) for c, a, b, v in r]
            have.add((ym, pre)); added += 1
            print(ym, mk, len(r), "家")
        if added and added % 24 == 0: save(rows)
    save(rows)
    print("月營收:本次", added, "個月份,共", len({r['ym'] for r in rows}), "個月")


if __name__ == "__main__":
    run(update="--update" in sys.argv)
