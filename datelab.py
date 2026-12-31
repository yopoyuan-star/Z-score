"""表頭的「今日」一律改成「漲跌・日期」;實際日期寫在每一檔的價格下面(個股 fvlamp.dts、ETF/基金 fundcard.dsmall),一眼看得出有沒有更新"""
import re


def put(page, d, last):
    n = 0
    for pat, rep in ((r"(收盤(?:<i>⇅</i>)?<br><small>)今日(</small>)", r"\g<1>漲跌・日期\2"), (r"(現價<br><small>)今日漲跌(</small>)", r"\g<1>漲跌・日期\2"),
                     (r"(<th[^<>]*>現價(?:<i>⇅</i>)?)(</th>)", r"\g<1><br><small>日期</small>\2")):
        page, k = re.subn(pat, rep, page); n += k
    a = "\">今日 '+(v>0?"; page = page.replace(a, f"\">{d[5:].replace('-', '/') if d else ''} '+(v>0?")
    print(f"表頭日期:{n} 個欄位 → {d}(大盤 {last})"); return page
