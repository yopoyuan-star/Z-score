"""試抓 FactSet Earnings Insight 最新一期 PDF,存到 data/fs_probe/(給 Claude 檢查產業本益比圖能不能讀出數字)"""
import os, urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_{}.pdf"
os.makedirs("data/fs_probe", exist_ok=True)
d0 = datetime.now(timezone(timedelta(hours=-5))).date()
got = []
for k in range(0, 21):
    d = d0 - timedelta(days=k)
    for suf in ("A", ""):
        name = f"{d:%m%d%y}{suf}"
        try:
            req = urllib.request.Request(BASE.format(name), headers={"User-Agent": "Mozilla/5.0"})
            b = urllib.request.urlopen(req, timeout=30).read()
            if b[:4] == b"%PDF":
                open(f"data/fs_probe/EarningsInsight_{name}.pdf", "wb").write(b)
                got.append((name, len(b))); print("✔", name, len(b))
                break
        except Exception as e:
            print("✘", name, str(e)[:60])
    if len(got) >= 2:
        break
try:
    import pypdf
    for name, _ in got[:1]:
        r = pypdf.PdfReader(f"data/fs_probe/EarningsInsight_{name}.pdf")
        txt = "\n".join(f"===== page {i + 1} =====\n" + (p.extract_text() or "") for i, p in enumerate(r.pages))
        open("data/fs_probe/text.txt", "w", encoding="utf-8").write(txt)
        print("頁數", len(r.pages))
except Exception as e:
    print("文字擷取失敗", e)
open("data/fs_probe/result.txt", "w").write("\n".join(f"{n} {s}" for n, s in got) or "沒有抓到")
