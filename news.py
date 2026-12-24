"""國內外重點財經新聞:建網頁時抓標題(鉅亨網 API,失敗改 Google 新聞 RSS),產生標頭按鈕 + 彈窗。
抓不到時用上次存的 data/news.json;都沒有就不顯示按鈕。"""
import html as _h
import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

TPE = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
CACHE = os.path.join("data", "news.json")
N = 10
# 鉅亨網分類:台股 / 國際股 + 國際政經
CNYES = {"國內": ["tw_stock", "tw_macro"], "國外": ["wd_stock", "wd_macro"]}
GNEWS = {"國內": "台股 OR 加權指數 OR 台積電 OR 央行 when:2d", "國外": "美股 OR 聯準會 OR 道瓊 OR 那斯達克 OR 輝達 when:2d"}


def _get(url, timeout=20):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def from_cnyes(cats):
    out = []
    for c in cats:
        try:
            js = json.loads(_get(f"https://api.cnyes.com/media/api/v1/newslist/category/{c}?limit=20&page=1"))
            for it in js.get("items", {}).get("data", []):
                t = (it.get("title") or "").strip(); nid = it.get("newsId")
                if t and nid:
                    out.append(dict(t=t, u=f"https://news.cnyes.com/news/id/{nid}", ts=int(it.get("publishAt") or 0), src="鉅亨網"))
        except Exception as e:
            print("新聞(鉅亨)失敗", c, e)
    return out


def from_gnews(q):
    out = []
    try:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q, "hl": "zh-TW", "gl": "TW", "ceid": "TW:zh-Hant"})
        root = ET.fromstring(_get(url))
        for it in root.iter("item"):
            t = (it.findtext("title") or "").strip(); u = (it.findtext("link") or "").strip()
            src = (it.findtext("source") or "").strip()
            if src and t.endswith(" - " + src): t = t[: -len(src) - 3]
            try:
                ts = int(datetime.strptime(it.findtext("pubDate") or "", "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc).timestamp())
            except Exception:
                ts = 0
            if t and u.startswith("https://"): out.append(dict(t=t, u=u, ts=ts, src=src or "Google 新聞"))
    except Exception as e:
        print("新聞(Google)失敗", q, e)
    return out


def _pick(items):
    seen, out = set(), []
    for it in sorted(items, key=lambda x: -x["ts"]):
        k = it["t"][:18]
        if k in seen: continue
        seen.add(k); out.append(it)
        if len(out) >= N: break
    return out


def fetch():
    data = {}
    for k in ("國內", "國外"):
        items = _pick(from_cnyes(CNYES[k]))
        if len(items) < 5: items = _pick(items + from_gnews(GNEWS[k]))
        data[k] = items
    if all(len(v) >= 3 for v in data.values()):
        data["at"] = int(time.time())
        try:
            os.makedirs("data", exist_ok=True); json.dump(data, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception as e:
            print("新聞存檔失敗", e)
        return data
    try:
        old = json.load(open(CACHE, encoding="utf-8")); print("新聞抓不到,用上次的資料"); return old
    except Exception:
        return None


def page_html(data=None):
    """回傳 (標頭按鈕, 彈窗 HTML)"""
    try:
        data = data or fetch()
        if not data: return "", ""
        at = datetime.fromtimestamp(data.get("at", time.time()), TPE)
        def lst(k):
            li = []
            for i, it in enumerate(data.get(k, [])[:N], 1):
                tm = datetime.fromtimestamp(it["ts"], TPE).strftime("%m/%d %H:%M") if it.get("ts") else ""
                li.append(f"<li><a href='{_h.escape(it['u'], quote=True)}' target=_blank rel='noopener noreferrer'>{_h.escape(it['t'])}</a>"
                          f"<small>{_h.escape(it.get('src', ''))}{'・' + tm if tm else ''}</small></li>")
            return "<ol>" + "".join(li) + "</ol>" if li else "<p class=nwe>暫時抓不到新聞</p>"
        chip = ("<a href='#' class=nwopen onclick=\"var m=document.getElementById('nwm');if(m){if(m.parentNode!==document.body)document.body.appendChild(m);m.style.display='flex'}return false\" "
                "title='國內、國外重點財經股市新聞各 10 條(建網頁時抓取)' style='display:inline-flex;align-items:center;gap:4px;padding:7px 12px;border-radius:999px;"
                "background:#fff4e5;color:#b35c00;border:1px solid #f0c080;font-size:13px;font-weight:700;text-decoration:none'>📰 財經新聞</a>")
        modal = ("<div id=nwm onclick=\"if(event.target===this)this.style.display='none'\"><div class=nwb>"
                 "<div class=nwh><b style='font-size:16px'>📰 重點財經股市新聞</b><span class=nwt><button type=button data-k=0 class=on>🇹🇼 國內</button><button type=button data-k=1>🌏 國外</button></span>"
                 f"<small style='color:var(--mut)'>更新 {at:%m/%d %H:%M}</small><button type=button class=nwx onclick=\"document.getElementById('nwm').style.display='none'\">✕</button></div>"
                 f"<div class=nwp>{lst('國內')}</div><div class=nwp style='display:none'>{lst('國外')}</div>"
                 "<small style='color:var(--mut)'>點標題開新分頁看原文。標題隨網站更新(每天兩次),來源:鉅亨網 / Google 新聞。紀律 ⑤:新聞只當資訊,不要因為新聞改變計畫。</small></div></div>"
                 "<style>#nwm{display:none;position:fixed;inset:0;z-index:10001;background:rgba(0,0,0,.45);align-items:center;justify-content:center}"
                 "#nwm .nwb{background:var(--card,#fff);color:var(--fg,#222);width:min(760px,95vw);max-height:90vh;overflow:auto;border-radius:10px;padding:12px 16px}"
                 "#nwm .nwh{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}#nwm .nwx{margin-left:auto;border:1px solid #aaa;border-radius:5px;background:none;cursor:pointer;font-size:14px}"
                 "#nwm .nwt button{font-size:13px;margin-right:4px;padding:3px 12px;border:1px solid #ccc;border-radius:999px;background:var(--bg,#f4f6f8);cursor:pointer;font-weight:600}"
                 "#nwm .nwt button.on{background:#b35c00;color:#fff;border-color:#b35c00}"
                 "#nwm ol{margin:4px 0 8px;padding-left:24px}#nwm li{padding:6px 0;border-bottom:1px dashed var(--line,#e3e3e3);line-height:1.45}"
                 "#nwm li a{color:var(--fg,#1a3d6d);text-decoration:none;font-weight:600;font-size:14.5px}#nwm li a:hover{text-decoration:underline;color:#b35c00}"
                 "#nwm li small{display:block;color:var(--mut);font-size:11.5px;margin-top:1px}</style>"
                 "<script>(function(){var m=document.getElementById('nwm');if(!m)return;var bs=m.querySelectorAll('.nwt button'),ps=m.querySelectorAll('.nwp');"
                 "bs.forEach(function(b){b.addEventListener('click',function(){bs.forEach(function(x){x.classList.remove('on')});b.classList.add('on');ps.forEach(function(p,i){p.style.display=(i==b.dataset.k)?'':'none'})})});"
                 "document.addEventListener('keydown',function(e){if(e.key==='Escape')m.style.display='none'})})();</script>")
        return chip, modal
    except Exception as e:
        print("新聞區塊失敗", e); return "", ""


if __name__ == "__main__":
    c, m = page_html()
    open("/tmp/news_preview.html", "w", encoding="utf-8").write("<html><head><meta charset=utf8></head><body>" + c + m + "</body></html>")
    print(len(c), len(m))
