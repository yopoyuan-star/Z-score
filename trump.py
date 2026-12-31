"""川普發言雷達 → docs/trump.html(獨立一頁,trump.yml 每 3 小時跑一次)
貼文:CNN 的 Truth Social 公開貼文庫(每 5 分鐘更新),失敗改用 trumpstruth.org RSS。只存分類、對象、數字和連結,不存原文。
統計:同類發言 5 個交易日內只算第一次,看台股大盤和各產業之後的漲跌。受益 / 受害名單是人工依產業關係推論,不是推薦"""
import html
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

SRC = "https://ix.cnn.io/data/truth-social/truth_archive.json"; RSS = "https://www.trumpstruth.org/feed?limit=500"
STORE, OUT, T0 = "data/trump/posts.json", "docs/trump.html", pd.Timestamp("2025-01-20", tz="UTC"); TPE = timezone(timedelta(hours=8))

# ── 分類規則
C=lambda p,f=re.I:re.compile(p,f)
# 主題:(代號, 名稱, 必須出現, 排除)。同一篇可以符合好幾個主題
DN=C(r"(paus\w*|suspend\w*|delay\w*|extend\w*|exempt\w*|reduc\w*|lower\w*|remov\w*|eliminat\w*|postpon\w*|not be (imposing|charging)).{0,40}tariff|tariff.{0,40}(paus|suspend|delay|exempt|will be reduced|will be lowered|postpon|extension)|(trade|full|great|massive|complete|new) (trade )?(deal|agreement) (with|between|has been)|agreed to a.{0,30}(deal|agreement)|DEAL WITH \w+ IS DONE|our trade agreement with|90 day")
THR=C(r"(will|shall|am|be|hereby|may).{0,60}(impos|charg|rais|increas|putting|additional|substantial).{0,60}tariff|tariff of \d+|\d+ ?% tariff|\d+% .{0,20}tariff|pay a.{0,25}tariff|tariffs? on .{0,60}(from|to) \d+%")
TOP=[
 ("tup","加徵關稅",lambda x:THR.search(x) and not DN.search(x)),
 ("tdn","關稅暫緩・達成貿易協議",lambda x:DN.search(x) and re.search(r"tariff|trade",x,re.I) and not re.search(r"suspend.{0,30}(program|constitution)|worst trade",x,re.I)),
 ("chip","半導體關稅・晶片回美國製造",lambda x:re.search(r"semiconductor|\bchips?\b|TSMC",x,re.I)),
 ("steel","鋼鋁銅關稅",lambda x:re.search(r"\bsteel|alumin|\bcopper",x,re.I) and re.search(r"tariff",x,re.I)),
 ("auto","汽車關稅",lambda x:re.search(r"\b(cars?|autos?|automobiles?|trucks?)\b",x,re.I) and re.search(r"tariff",x,re.I)),
 ("pharma","藥價・藥品關稅",lambda x:re.search(r"pharma|drug pric|prescription drug|favored nation",x,re.I)),
 ("oil","壓低油價・石油制裁",lambda x:re.search(r"drill,? baby|keep.{0,20}oil price|oil prices? (down|must|should|too)|opec|(iranian|russian|venezuela\w*) oil",x,re.I)),
 ("war","伊朗・中東軍事升高",lambda x:re.search(r"\biran|houthi|hormuz",x,re.I) and re.search(r"(we|will|i have|i am|just|our|united states|u\.s\.|military).{0,120}(bomb|attack|strik|struck|hit (them|iran|it)|launch|destroy|obliterat|blockade|shoot|sunk)|will be hit|all hell|surrender",x,re.I) and not re.search(r"cease ?fire|cease fire|peace|agreed to|productive|good (talk|conversation|meeting)|good news|democrats|new york times|wall street journal|\bcnn\b|obama",x,re.I)),
 ("peace","停火・和平談判",lambda x:re.search(r"ceasefire|cease fire|peace (deal|agreement|talks)|end the war",x,re.I)),
 ("cnbad","對中國強硬",lambda x:re.search(r"\bchina\b",x,re.I) and (THR.search(x) or re.search(r"export control|rare earth|hostile|violat|retaliat",x,re.I)) and not DN.search(x) and not re.search(r"\b(great|good|productive) (meeting|call|conversation|relationship)|democrats|new york times",x,re.I)),
 ("cngood","對中國緩和",lambda x:re.search(r"\bchina\b|president xi",x,re.I) and re.search(r"deal|agree|very good|respect|great (call|meeting)|meet|friend|relationship",x,re.I) and not re.search(r"hostile|violat|retaliat|additional tariff",x,re.I)),
 ("fed","要求聯準會降息",lambda x:re.search(r"powell|federal reserve|interest rate|\bthe fed\b|“too late”|\"too late\"",x,re.I) and re.search(r"(lower|cut|drop|reduc|bring|too high|down).{0,60}rate|rates?.{0,60}(lower|cut|drop|down|too high|reduc)",x,re.I)),
 ("crypto","支持加密貨幣",lambda x:re.search(r"crypto|bitcoin|stablecoin|digital asset",x,re.I)),
 ("def","國防・造船・飛彈防禦",lambda x:re.search(r"golden dome|shipbuild|battleship|fighter jet|f-35|f-47|defense spending|defense contractor|5% of gdp",x,re.I)),
 ("ai","AI・資料中心・核電",lambda x:re.search(r"\bA\.?I\.?\b",x) or re.search(r"artificial intelligence|data center|nuclear energy|nuclear power|reactor|nvidia",x,re.I)),
 ("wind","反對風電太陽能",lambda x:re.search(r"windmill|wind farm|wind power|\bsolar\b|wind and solar",x,re.I)),
 ("rare","稀土・關鍵礦物",lambda x:re.search(r"rare earth|critical mineral|magnets?\b",x,re.I)),
]
SKIP=C(r"^(RT |https?:|[“\"'‘].{0,400}https?:)|nominat|complete and total endorsement|will be the next|next (senator|governor|congress)|has my complete|congressman|congresswoman|\bsenator\b|radical left|fake news|my interview|interviewed by")
def tag(x):
    y = re.sub(r"https?://\S+", " ", x).strip()
    if len(y) < 30 or ("http" in x and len(y) < 260) or SKIP.search(x[:600]) or re.match(r"[^“\"]{0,60}: [“\"]", x) or re.match(r"[A-Z][A-Z .'-]{5,30}: ", x) or x[0] in "“\"\u2018'": return []
    return [k for k, _, f in TOP if f(y[:420])]                # 只看開頭 420 字:長文後面常順便罵別的事



CTY = [("中國", r"\bchina\b|chinese|president xi"), ("台灣", r"taiwan|\bTSMC\b"), ("日本", r"japan"), ("韓國", r"south korea|republic of korea"), ("印度", r"\bindia\b"), ("越南", r"vietnam"), ("印尼", r"indonesia"), ("歐盟", r"european union|(?-i:\bE\.?U\.?\b)"),
       ("英國", r"united kingdom|(?-i:\bU\.?K\.?\b)"), ("德國", r"germany"), ("法國", r"france"), ("瑞士", r"switzerland"), ("加拿大", r"canad"), ("墨西哥", r"mexic"), ("巴西", r"brazil"), ("俄羅斯", r"russia|putin"), ("烏克蘭", r"ukrain|zelensk"),
       ("伊朗", r"\biran"), ("以色列", r"israel"), ("沙烏地", r"saudi"), ("委內瑞拉", r"venezuel"), ("聯準會", r"powell|federal reserve|\bthe fed\b|too late")]
COM = r"\b(Apple|Nvidia|Intel|TSMC|Boeing|Tesla|Ford|General Motors|Walmart|Amazon|Google|Microsoft|Pfizer|Eli Lilly|US Steel|U\.S\. Steel|Lockheed|Micron|AMD|Samsung|Exxon|Chevron|Coinbase)\b"


def who(x):
    x = x[:900]; a = [n for n, p in CTY if re.search(p, x, re.I)][:4]
    return "、".join(a + sorted({m[0].upper() if len(m[0]) < 5 and m[0].isupper() else m[0].title() for m in re.finditer(COM, x, re.I)})[:3])


def rate(x):
    return "、".join(dict.fromkeys(m[1] + "%" for m in re.finditer(r"(\d+(?:\.\d+)?) ?%", x[:900]) if re.search(r"tariff|rate|cut|reduc|lower|price", x[max(0, m.start() - 90):m.end() + 90], re.I)))[:24]


# ── 2026/12/31 以前逐篇挑過的發言(UTC 時間)
EV={
"tup":["25-01-31 01:27","25-02-01 22:42","25-02-13 19:34","25-02-27 13:46","25-03-13 11:58","25-03-24 14:37","25-04-07 15:14","25-05-23 11:43","25-05-30 23:16","25-07-07 02:24","25-07-30 12:09","25-09-25 22:51","25-10-10 20:50"],
"tdn":["25-02-03 15:41","25-04-09 17:18","25-05-08 14:59","25-05-10 23:12","25-05-25 22:15","25-06-11 12:04","25-07-02 14:25","25-07-22 23:12","25-07-30 22:16","25-08-12 00:00","25-10-12 16:43"],
"cnbad":["25-02-01 22:42","25-02-27 13:46","25-04-07 15:14","25-05-30 12:09","25-10-10 14:57"],
"cngood":["25-05-10 23:12","25-06-05 14:46","25-06-11 12:04","25-08-12 00:00","25-09-15 12:15","25-10-12 16:43"],
"steel":["25-02-25 23:05","25-05-30 23:16","25-07-10 00:29"],
"auto":["25-03-27 15:24","25-09-25 22:51","25-10-06 17:44"],
"pharma":["25-05-11 22:22","25-09-25 23:24"],
"war":["25-03-15 18:29","25-06-13 09:56","25-06-22 00:13"],
"peace":["25-02-12 16:53","25-03-18 18:49","25-05-19 17:33","25-06-23 22:02","25-08-16 08:46","25-10-04 20:02"],
"rare":["25-04-25 18:32","25-06-11 12:04","25-10-10 14:57"],
"crypto":["25-03-02 15:24","25-05-22 21:20","25-06-19 00:01","25-07-15 15:29"],
"wind":["25-05-23 09:59","25-06-21 19:21","25-07-30 14:39","25-08-20 13:51","25-09-07 17:08"],
"def":["25-05-21 22:26","25-06-02 22:45","25-09-19 17:58"],
"ai":["25-04-15 11:36","25-07-24 17:44"],
"chip":["25-08-22 21:04","25-08-26 00:31"],
"oil":["25-06-23 13:35","25-05-01 18:20","25-08-04 14:50"],
}

for _k, _v in {
"tup": ["26-01-12 21:46", "26-01-24 13:57", "26-01-26 21:57", "26-02-20 23:39", "26-05-01 15:50", "26-06-26 16:20", "26-08-24 13:38", "26-12-25 00:07"],
"tdn": ["25-10-29 21:19", "26-01-21 19:27", "26-02-02 16:58", "26-04-30 18:30", "26-08-19 02:15", "26-11-18 07:44"],
"cngood": ["25-10-30 08:09", "25-11-24 17:39", "25-12-08 21:29", "26-02-04 15:38", "26-05-11 21:55", "26-09-25 12:46", "26-12-27 21:26"],
"steel": ["26-08-24 13:38"],
"auto": ["26-05-01 15:50", "26-08-24 13:38"],
"pharma": ["25-11-29 13:17", "26-07-21 22:54"],
"war": ["26-03-01 05:25", "26-03-06 13:50", "26-03-13 22:54", "26-03-21 23:44", "26-04-03 02:41", "26-04-13 04:43", "26-04-23 12:45", "26-06-11 12:22", "26-07-13 14:16", "26-07-22 12:56", "26-08-19 22:59", "26-09-01 17:25", "26-10-13 16:04"],
"peace": ["26-01-16 00:47", "26-03-23 11:23", "26-04-01 12:44", "26-04-16 15:36", "26-05-08 18:00", "26-06-08 10:34", "26-06-14 21:29", "26-10-11 14:16", "26-12-11 17:04", "26-12-23 23:33"],
"rare": ["25-10-27 01:36"],
"crypto": ["26-03-03 22:02", "26-05-27 22:42"],
"wind": ["25-12-30 22:44"],
"def": ["25-10-29 22:03"],
"ai": ["25-12-08 21:29", "26-07-15 16:39", "26-08-31 13:59", "26-09-14 13:58", "26-10-21 05:37", "26-12-16 23:49"],
"chip": ["26-01-08 21:12", "26-06-18 04:29", "26-07-17 19:30", "26-10-14 16:39", "26-12-04 18:26"],
"oil": ["26-02-02 16:58"],
}.items(): EV[_k] = EV[_k] + _v
REV = "2026-12-31 03:00"                                        # 這個時間以前只用上面挑過的(聯準會除外),之後用自動分類

M = {
"tup":("加徵關稅","⬆️",(["食品","金融保險","建材營造"],["1216","2412","3045"],"Nucor、Cleveland-Cliffs","美國本土製造業"),(["半導體","電腦週邊","通信網路"],["2330","2382","1476","9910"],"Apple、Nike、Walmart","被點名的國家、出口占比高的台灣、韓國、越南")),
"tdn":("關稅暫緩・達成貿易協議","🤝",(["半導體","電機機械","紡織"],["2330","2317","1476","9910"],"Apple、Nike、Boeing","達成協議的國家(日本、韓國、越南、歐盟)"),(["金融保險","食品"],["2412","1216"],"靠關稅保護的美國鋼鋁業","還沒談成的國家")),
"cnbad":("對中國強硬","🐉",(["食品","金融保險"],["2412","1216"],"MP Materials(美國稀土)","印度、越南、墨西哥(轉單)"),(["半導體","電子零組件","電腦週邊"],["2317","4938","2330"],"Apple、Nvidia、美國大豆農","中國、供應鏈在中國的台灣")),
"cngood":("對中國緩和","🕊",(["半導體","航運"],["2317","2603","2609"],"Apple、Nvidia、Boeing、美國大豆農","中國、對中國出口多的國家"),(["橡膠"],["8033"],"MP Materials(稀土替代)","印度、越南(轉單減少)")),
"fed":("要求聯準會降息","🏦",(["建材營造","金融保險"],["2881","2882","5522"],"D.R. Horton、Lennar、黃金礦商","新興市場、美元負債多的國家"),([],[],"靠利差的美國銀行","日本出口商(日圓容易升值)")),
"peace":("停火・和平談判","☮️",(["鋼鐵","電器電纜","塑膠"],["2002","1605","2618"],"航空公司","歐洲、烏克蘭、進口能源的國家"),(["油電燃氣"],["2634","8033"],"Lockheed Martin、RTX、油商","產油國")),
"war":("伊朗・中東軍事升高","⚠️",(["航運"],["2634","6505","8033"],"Lockheed Martin、RTX、Exxon","中東以外的產油國"),(["觀光餐旅","塑膠"],["2618","2610"],"Delta、United 等航空","進口原油的台灣、日本、韓國、印度")),
"wind":("反對風電太陽能","🌬",(["油電燃氣"],[],"天然氣、煤炭、核電公司","美國產油氣州"),(["綠能環保"],["3708","9958","6443"],"Ørsted、Vestas、Enphase","丹麥、德國、中國")),
"crypto":("支持加密貨幣","🪙",(["電腦週邊"],["2376","2377","6150"],"Coinbase、Strategy、Circle","—"),([],[],"靠存款的傳統銀行","—")),
"steel":("鋼鋁銅關稅","🔩",(["電器電纜"],["2027"],"Nucor、Freeport-McMoRan","美國"),(["鋼鐵"],["2002"],"用鋼鋁多的 Ford、GM、可樂罐商","加拿大、墨西哥、智利(銅)、韓國")),
"auto":("汽車・卡車關稅","🚚",([],[],"PACCAR、Ford、GM(重卡)","美國"),(["汽車"],["1319","1536"],"Toyota、Volvo、Daimler Truck","日本、德國、韓國、墨西哥")),
"pharma":("藥價・藥品關稅","💊",([],["6472"],"已在美國設廠的藥廠","美國"),(["生技醫療"],[],"沒在美國設廠的原廠藥廠","瑞士、愛爾蘭、德國")),
"rare":("稀土・關鍵礦物","🧲",([],[],"MP Materials、Lynas","美國、澳洲、烏克蘭(依協議)"),(["電機機械","汽車"],["1504","1503"],"Tesla、Ford","用中國磁鐵的日本、歐洲")),
"def":("國防・造船・飛彈防禦","🛡",(["電機機械"],["2634","6753","8033"],"Lockheed Martin、RTX、HII","韓國、日本造船業"),([],[],"—","要增加軍費的盟國")),
"ai":("AI・資料中心・核電","🤖",(["電腦週邊","電子零組件","半導體"],["2330","2382","6669","2308"],"Nvidia、Broadcom、Constellation","美國、台灣"),([],[],"—","晶片出口受限的國家")),
"chip":("半導體・晶片美國製造","💾",(["半導體"],["2330","2404"],"Intel、Micron、GlobalFoundries","美國"),([],["2303","5347"],"沒在美國設廠的晶片廠","韓國、馬來西亞")),
"oil":("壓低油價・石油制裁","🛢",(["塑膠"],["1301","1303","2618"],"航空、化工","進口原油的國家"),(["油電燃氣"],["6505"],"美國頁岩油商","伊朗、俄羅斯、買俄油的印度")),
}
S = {  # 逐篇中文摘要(對象, 數字, 摘要)
"25-01-31 01:27":("金磚國家","100%","警告金磚國家別想取代美元,否則課 100% 關稅"),
"25-02-01 22:42":("墨西哥、加拿大、中國","25%/10%","對墨西哥、加拿大課 25%,中國加徵 10%"),
"25-02-13 19:34":("全球","對等","決定課「對等關稅」,別國收多少就收多少"),
"25-02-27 13:46":("墨西哥、加拿大、中國","再加 10%","關稅照原定日期生效,中國再加 10%"),
"25-03-13 11:58":("歐盟","200%","揚言對歐洲葡萄酒、香檳課 200%"),
"25-03-24 14:37":("委內瑞拉","次級關稅","買委內瑞拉石油的國家要付額外關稅"),
"25-04-07 15:14":("中國","再加 50%","中國若不撤回 34% 報復關稅,再加 50%"),
"25-05-23 11:43":("歐盟","50%","談判沒進展,建議 6/1 起對歐盟課 50%"),
"25-05-30 23:16":("全球鋼鋁","25%→50%","鋼鋁關稅從 25% 提高到 50%,6/4 生效"),
"25-07-07 02:24":("靠攏金磚的國家","再加 10%","跟著金磚反美政策的國家,再加 10%"),
"25-07-30 12:09":("印度","25%","8/1 起對印度課 25%,再加罰則"),
"25-09-25 22:51":("全球重型卡車","25%","10/1 起進口重型卡車課 25%"),
"25-10-10 20:50":("中國","再加 100%","回應中國出口管制,再加 100%"),
"25-02-03 15:41":("墨西哥","暫緩","和墨西哥總統談好,關稅先暫緩"),
"25-04-09 17:18":("全球;中國除外","90 天","對等關稅暫緩 90 天、先降到 10%;中國升到 125%"),
"25-05-08 14:59":("英國","10%","和英國達成第一個貿易協議"),
"25-05-10 23:12":("中國","—","瑞士會談很順利,雙方關係重新來過"),
"25-05-25 22:15":("歐盟","延期","同意歐盟把 50% 關稅期限往後延"),
"25-06-11 12:04":("中國","55%/10%","和中國談成,中國先供應稀土和磁鐵"),
"25-07-02 14:25":("越南","—","宣布和越南達成貿易協議"),
"25-07-22 23:12":("日本","15%","和日本談成,關稅 15%,日本投資 5,500 億美元"),
"25-07-30 22:16":("韓國","15%","和韓國談成,關稅 15%,韓國投資 3,500 億美元"),
"25-08-12 00:00":("中國","再延 90 天","對中國的關稅暫緩再延 90 天"),
"25-10-12 16:43":("中國","—","說不用擔心中國,一切會沒事"),
"25-05-30 12:09":("中國","—","指中國違反先前談好的協議"),
"25-10-10 14:57":("中國","—","批評中國擴大稀土出口管制"),
"25-06-05 14:46":("中國","—","和習近平通話,談稀土和貿易協議細節"),
"25-09-15 12:15":("中國","—","美中歐洲貿易會談進行得很好"),
"25-02-25 23:05":("全球銅","調查","下令調查進口銅,準備課關稅"),
"25-07-10 00:29":("全球銅","50%","8/1 起進口銅課 50%"),
"25-10-06 17:44":("全球卡車","25%","11/1 起中、重型卡車課 25%"),
"25-05-11 22:22":("藥廠","降 30~80%","要把美國處方藥價格降 30%~80%"),
"25-09-25 23:24":("原廠藥","100%","10/1 起原廠藥課 100%,在美國蓋廠的除外"),
"25-03-15 18:29":("葉門胡塞","—","下令對葉門胡塞武裝發動攻擊"),
"25-06-13 09:56":("伊朗","—","以色列空襲後,要伊朗快點談判"),
"25-06-22 00:13":("伊朗","—","宣布已攻擊伊朗核設施"),
"25-02-12 16:53":("俄羅斯","—","和普丁通話,同意開始談停戰"),
"25-03-18 18:49":("俄羅斯","—","和普丁通話,同意先停打能源設施"),
"25-05-19 17:33":("俄羅斯、烏克蘭","—","和普丁談兩小時,說會馬上開始談停火"),
"25-06-23 22:02":("以色列、伊朗","—","宣布以色列和伊朗全面停火"),
"25-08-16 08:46":("俄羅斯","—","阿拉斯加會面後,主張直接談和平協議"),
"25-10-04 20:02":("以色列、哈瑪斯","—","以色列同意初步撤軍線"),
"26-01-12 21:46": ("和伊朗做生意的國家", "25%", "和伊朗做生意的國家,一律課 25%"),
"26-01-24 13:57": ("加拿大", "100%", "加拿大若幫中國貨轉口到美國,課 100%"),
"26-01-26 21:57": ("韓國", "15%→25%", "嫌韓國協議執行太慢,關稅從 15% 調高到 25%"),
"26-02-20 23:39": ("全球", "10%", "最高法院判決後,改簽全球 10% 關稅"),
"26-05-01 15:50": ("歐盟汽車", "25%", "指歐盟沒遵守協議,提高歐洲汽車和卡車關稅"),
"26-06-26 16:20": ("開徵數位稅的歐洲國家", "100%", "歐洲國家若開徵數位稅,課 100%"),
"26-08-24 13:38": ("加拿大", "50%", "2027/1/1 起,加拿大的汽車、卡車、零件和鋼鐵課 50%"),
"26-12-25 00:07": ("進口無煙煤", "100%", "進口無煙煤課 100%"),
"25-10-29 21:19": ("韓國", "3,500 億美元", "韓國付 3,500 億美元,換取調降關稅"),
"26-01-21 19:27": ("歐洲", "取消", "格陵蘭談出初步架構,取消原定 2/1 的關稅"),
"26-02-02 16:58": ("印度", "25%→18%", "印度答應停買俄羅斯石油,關稅降到 18%"),
"26-04-30 18:30": ("英國", "取消", "取消英國威士忌的關稅和限制"),
"26-08-19 02:15": ("加拿大", "暫緩", "和加拿大談成,50% 關稅先暫緩三天"),
"26-11-18 07:44": ("菲律賓", "—", "和菲律賓達成新的貿易協議"),
"25-10-30 08:09": ("中國", "—", "和習近平見面,說很多事情都談好了"),
"25-11-24 17:39": ("中國", "—", "和習近平通話,談大豆和烏克蘭"),
"25-12-08 21:29": ("中國、Nvidia", "—", "允許 Nvidia 的 H200 晶片賣給中國核准客戶"),
"26-02-04 15:38": ("中國", "—", "和習近平通話,內容包含貿易和台灣"),
"26-05-11 21:55": ("中國", "—", "期待訪問中國,稱讚習近平"),
"26-09-25 12:46": ("中國", "—", "習近平訪美,說會談很有成果"),
"26-11-18 07:44": ("菲律賓", "—", "和菲律賓達成新的貿易協議"),
"26-12-27 21:26": ("中國", "—", "不簽出口管制新法,說會傷害美中關係"),
"26-08-24 13:38": ("加拿大", "50%", "2027/1/1 起,加拿大的汽車、卡車、零件和鋼鐵課 50%"),
"26-05-01 15:50": ("歐盟汽車", "25%", "指歐盟沒遵守協議,提高歐洲汽車和卡車關稅"),
"25-11-29 13:17": ("藥廠", "—", "宣稱最惠國待遇讓美國藥價大降"),
"26-07-21 22:54": ("學名藥", "0%→100%→200%", "學名藥關稅兩年內 0%,之後調到 100%、再到 200%"),
"26-03-01 05:25": ("伊朗", "—", "警告伊朗別再攻擊,否則會打得更重"),
"26-03-06 13:50": ("伊朗", "—", "除非伊朗無條件投降,否則不談"),
"26-03-13 22:54": ("伊朗", "—", "宣布大規模轟炸伊朗軍事目標"),
"26-03-21 23:44": ("伊朗", "48 小時", "限伊朗 48 小時內開放荷莫茲海峽,否則炸電廠"),
"26-04-03 02:41": ("伊朗", "—", "揚言接著炸橋和電廠"),
"26-04-13 04:43": ("伊朗", "—", "宣布封鎖進出伊朗港口的船"),
"26-04-23 12:45": ("荷莫茲海峽", "—", "下令海軍擊沉布雷的小船"),
"26-06-11 12:22": ("伊朗", "—", "宣布將猛烈攻擊伊朗"),
"26-07-13 14:16": ("伊朗、所有航運", "20%", "重新封鎖伊朗航運,並向過海峽的貨物收 20% 費用"),
"26-07-22 12:56": ("伊朗", "—", "伊朗再對船開火,就會反擊"),
"26-08-19 22:59": ("伊朗", "—", "宣布對伊朗最嚴厲的經濟行動,幫伊朗的國家也會受罰"),
"26-09-01 17:25": ("伊朗", "—", "宣布正在攻擊荷莫茲附近的伊朗目標"),
"26-10-13 16:04": ("葉門胡塞", "—", "警告胡塞武裝又開始攻擊"),
"26-01-16 00:47": ("加薩", "—", "加薩和平計畫進入第二階段"),
"26-03-23 11:23": ("伊朗", "—", "說和伊朗談了兩天,進展很好"),
"26-04-01 12:44": ("伊朗", "—", "說伊朗要求停火,等海峽開放再考慮"),
"26-04-16 15:36": ("以色列、黎巴嫩", "10 天", "以色列和黎巴嫩停火 10 天"),
"26-05-08 18:00": ("俄羅斯、烏克蘭", "3 天", "俄烏停火三天"),
"26-06-08 10:34": ("伊朗、以色列", "—", "說雙方都想馬上停火"),
"26-06-14 21:29": ("伊朗", "—", "宣布和伊朗達成協議,荷莫茲海峽開放"),
"26-10-11 14:16": ("俄羅斯、烏克蘭", "—", "俄烏停打能源設施"),
"26-12-11 17:04": ("俄羅斯、烏克蘭", "—", "普丁同意年底假期停火"),
"26-12-23 23:33": ("俄羅斯、烏克蘭", "—", "俄烏聖誕節停火到 12/26"),
"25-10-27 01:36": ("馬來西亞、泰國", "—", "亞洲行簽下貿易和稀土協議"),
"26-03-03 22:02": ("美國銀行業", "—", "批評銀行阻擋穩定幣法案"),
"26-05-27 22:42": ("—", "—", "宣稱美國已是加密貨幣中心"),
"25-12-30 22:44": ("—", "—", "再次批評風力發電"),
"25-10-29 22:03": ("韓國", "—", "韓國將在費城造核動力潛艦"),
"25-12-08 21:29": ("中國、Nvidia", "—", "允許 Nvidia 的 H200 晶片賣給中國核准客戶"),
"26-07-15 16:39": ("—", "—", "稱讚資料中心帶來就業"),
"26-08-31 13:59": ("—", "—", "鼓勵各地接受資料中心"),
"26-09-14 13:58": ("—", "—", "反對過度管制 AI"),
"26-10-21 05:37": ("資料中心", "—", "要求大型資料中心自己發電"),
"26-12-16 23:49": ("Google、Nvidia", "—", "說和科技公司的 AI 協議很成功"),
"26-01-08 21:12": ("Intel", "—", "和 Intel 執行長見面,稱讚新處理器"),
"26-06-18 04:29": ("台灣、Intel", "—", "說晶片工廠被台灣等地拿走,要搬回美國做"),
"26-07-17 19:30": ("台灣、台積電", "—", "談晶片製造搬回美國,提到台積電"),
"26-10-14 16:39": ("GlobalFoundries", "210 億美元", "GlobalFoundries 在美國投資 210 億美元"),
"26-12-04 18:26": ("台積電", "—", "出席台積電亞利桑那動土"),
"26-02-02 16:58": ("印度", "25%→18%", "印度答應停買俄羅斯石油,關稅降到 18%"),
}


def fx(s):
    s = s or ""
    try: s = s.encode("latin1").decode("utf8")
    except Exception: s = re.sub(r"[\u00c2-\u00f4][\u0080-\u00bf]+", lambda m: m[0].encode("latin1").decode("utf8", "ignore"), s)
    return re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", " ", s))).strip()


def _get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=180).read()


def fetch():
    """回傳 [[UTC 時間, 連結, 標籤, 對象, 數字]…](只留有分類到的)。抓不到就用上次存的"""
    old = json.load(open(STORE, encoding="utf-8")) if os.path.exists(STORE) else dict(p=[], at="")
    P = []
    try:
        s = os.environ.get("TRUMP_SRC"); J = json.loads(open(s, "rb").read() if s else _get(SRC))
        P = [(x["created_at"], x.get("url") or "", fx(x.get("content"))) for x in J]
        print(f"貼文庫 {len(P)} 篇,最新 {max(p[0] for p in P)}")
    except Exception as e:
        print("CNN 貼文庫失敗,改用 RSS:", repr(e)[:200])
        try:
            import xml.etree.ElementTree as ET
            from email.utils import parsedate_to_datetime
            for it in ET.fromstring(_get(RSS)).iter("item"):
                P.append((parsedate_to_datetime(it.findtext("pubDate")).isoformat(), it.findtext("link") or "", fx(it.findtext("description") or it.findtext("title"))))
            print(f"RSS {len(P)} 篇")
        except Exception as e2:
            print("RSS 也失敗,用上次的資料:", repr(e2)[:200])
    if not P: return old["p"], old["at"]
    H = {}
    for t, u, x in P:
        t = pd.Timestamp(t); t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
        if t < T0: continue
        y = f"{t:%Y-%m-%d %H:%M}"; k = [z for z in tag(x) if z in M]
        if y < REV: k = [z for z in EV if y[2:] in EV[z]] + (["fed"] if "fed" in k else [])
        if k: H[y] = [y, u if u.startswith("https://") else "", k, who(x), rate(x)]; H[y].append(x)
        elif y[2:] in S: H[y] = [y, u if u.startswith("https://") else "", [], who(x), rate(x), x]
    if os.environ.get("TRUMP_LOG"):
        for y in sorted(H):
            if y >= os.environ["TRUMP_LOG"]: print("#", y, ",".join(H[y][2]), "|", H[y][3], "|", H[y][4], "|", H[y][5][:700])
    new = {y: v[:5] for y, v in H.items()}; keep = {r[0]: r for r in old["p"]}
    if len(P) < 2000: keep.update(new); new = keep                # RSS 只有最近幾百篇 → 併進舊的
    elif len(new) < len(keep) * .7: print("這次分類到的太少,保留上次"); return old["p"], old["at"]
    p = [new[y] for y in sorted(new)]; at = f"{datetime.now(TPE):%Y/%m/%d %H:%M}"
    os.makedirs(os.path.dirname(STORE), exist_ok=True); json.dump(dict(p=p, at=at), open(STORE, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return p, at


def build(p, at):
    import nkcard
    A_ = nkcard.load(years=max(1, datetime.now(TPE).year - 2025)); C = A_["c"]; C = C[C.index >= "2025-01-01"]; AM = A_["amt"].reindex_like(C)
    ind = json.load(open("data/stk/industry.json", encoding="utf-8")); NM = json.load(open("data/stk/names.json", encoding="utf-8")); NM["T2330"] = "台積電"
    T = pd.read_csv("data/taiex.csv", parse_dates=["Date"]).set_index("Date").Close.reindex(C.index).ffill(); ix = C.index; L = len(ix); tv = T.values
    ok = [c for c in C if c in ind and AM[c].mean() > 2e7]; ALL = C.pct_change(fill_method=None).clip(-.11, .11); R = ALL[ok]; G = pd.Series({c: ind[c] for c in ok}); n = G.value_counts()
    I = R.T.groupby(G).mean().T; I = I[[g for g in I if n[g] >= 5]]; A = R.mean(axis=1); X = I.sub(A, axis=0); TR = T.pct_change().values
    f = lambda v: None if v is None or not np.isfinite(v) else round(float(v) * 100, 1); fw = lambda i, h: tv[i + h] / tv[i] - 1 if i + h < L else None; mean = lambda a: float(np.mean(a)) if len(a) else None
    rows = {r[0]: r for r in p}

    def day(y):
        t = pd.Timestamp(y, tz="UTC").tz_convert("Asia/Taipei"); d = pd.Timestamp(t.date())
        if t.hour * 60 + t.minute >= 810: d += pd.Timedelta(days=1)          # 台股 13:30 收盤後的發言算下一個交易日
        return int(ix.searchsorted(d))

    def evs(k):
        a = [y for y, r in rows.items() if k in r[2] and (y >= REV or k == "fed")] + ["20" + s for s in EV.get(k, [])]; o = []
        for y in sorted(set(a)):
            i = day(y)
            if i < L and (not o or i - o[-1][1] > 5): o.append((y, i))
        return o

    def st(Z):
        if not Z: return None
        r = np.array([z[1] for z in Z]) * 100 - .47; y = np.array([z[0] for z in Z]); w, l = r[r > 0], r[r <= 0]; q = lambda a: round(float(a.mean()), 1) if len(a) else None
        return [len(r), q(r), int(round((r > 0).mean() * 100)), round(float(w.mean() / -l.mean()), 2) if len(w) and len(l) else None, round(float(np.percentile(r, 10)), 1), q(r[y == 2025]), q(r[y >= 2026])]
    key = lambda c: "T" + c if "T" + c in C else "O" + c if "O" + c in C else None; out = []
    for k, (nm, ic, g, b) in M.items():
        o = evs(k); E = [i for _, i in o]; m = len(E)
        if not m: out.append(dict(k=k, n=nm, ic=ic, c=0, d=[None] * 3, up=0, g=[[], [], g[2], g[3]], b=[[], [], b[2], b[3]], top=[], bot=[], e=[], s5=None, s20=None)); continue

        def inds(Z, s): return [[a, f(v.mean()), int((v * s > 0).sum()), len(v)] for a in Z if a in X for v in [X[a].iloc[E].dropna()] if len(v)]
        def cos(Z, s): return [[c, NM.get(key(c), c), f(v.mean()), int((v * s > 0).sum()), len(v)] for c in Z if key(c) for v in [(ALL[key(c)] - A).iloc[E].dropna()] if len(v)]
        F = {h: [(ix[i].year, fw(i, h)) for i in E if fw(i, h) is not None] for h in (5, 20)}; d1 = X.iloc[E].mean().dropna().sort_values()
        ev = []
        for y, i in o[::-1]:
            r = rows.get(y, [y, "", [], "", ""]); s = S.get(y[2:]); ev.append([f"{ix[i]:%Y/%m/%d}", s[0] if s else r[3] or "—", s[1] if s else r[4] or "—", s[2] if s else (r[4] and "數字 " + r[4]) or nm, f(TR[i]), f(fw(i, 5)), r[1] or "https://truthsocial.com/@realDonaldTrump"])
        out.append(dict(k=k, n=nm, ic=ic, c=m, d=[f(mean(TR[E])), f(mean([v for _, v in F[5]])), f(mean([v for _, v in F[20]]))], up=int((TR[E] > 0).sum()), g=[inds(g[0], 1), cos(g[1], 1), g[2], g[3]], b=[inds(b[0], -1), cos(b[1], -1), b[2], b[3]],
                        top=[[a, f(d1[a])] for a in d1.index[::-1][:5]], bot=[[a, f(d1[a])] for a in d1.index[:5]], e=ev, s5=st(F[5]), s20=st(F[20])))
    a = int(ix.searchsorted(pd.Timestamp("2025-02-03"))); B = {h: st([(ix[i].year, fw(i, h)) for i in range(a, L - h)]) for h in (5, 20)}
    tw = lambda y: f"{pd.Timestamp(y, tz='UTC').tz_convert('Asia/Taipei'):%Y/%m/%d %H:%M}"
    new = [[tw(r[0]), r[2], r[3], r[4], r[1] or "https://truthsocial.com/@realDonaldTrump", (S.get(r[0][2:]) or ["", "", ""])[2]] for r in p[::-1] if r[2]][:60]
    D = json.dumps(dict(t=out, base=dict(s5=B[5], s20=B[20]), new=new), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    pg = PAGE.replace("@F@", "2025/01").replace("@TO@", f"{ix[-1]:%Y/%m/%d}").replace("@AT@", at).replace("@D@", D)
    os.makedirs("docs", exist_ok=True); open(OUT, "w", encoding="utf-8").write(pg)
    print("寫出", OUT, len(pg) // 1024, "KB;", "、".join(f"{x['n']} {x['c']}" for x in out))


PAGE = r"""<!doctype html><html lang=zh-Hant><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>川普發言雷達</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f9;color:#1d2733;font:15px/1.6 system-ui,"Noto Sans TC",sans-serif}main{max-width:1000px;margin:auto;padding:12px 12px 40px}h1{font-size:22px;margin:4px 0}h2{font-size:17px;margin:0 0 6px}.s{color:#66717f;font-size:13px}.c{background:#fff;border:1px solid #dde3ea;border-radius:12px;padding:12px 14px;margin-top:12px}
.pv{background:#fff8e1;border:2px solid #e0a800;border-radius:12px;padding:8px 13px;font-size:13.5px;color:#4a3b00}.u{color:#c0392b}.d{color:#1e7d45}.p{border-left:4px solid #1a5fb4;padding:3px 0 3px 10px;margin:9px 0}.t{display:inline-block;background:#e8f0fb;color:#1a5fb4;border-radius:99px;padding:0 9px;font-size:12.5px;font-weight:700}
.t[data-k]{cursor:pointer}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px 6px;border-bottom:1px solid #e8ecf1;text-align:right;white-space:nowrap}th{font-size:12.5px;color:#66717f;cursor:pointer}th:first-child,td:first-child{text-align:left;white-space:normal}#m tbody tr{cursor:pointer}#m tr.on td{background:#fff6da}
#x{scroll-margin-top:8px;border:2px solid #1a5fb4}.g2{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px}.bx{border-radius:10px;padding:9px 11px;border:1.5px solid}.bx.a{background:#fff5f4;border-color:#eeb4ae}.bx.b{background:#f2faf5;border-color:#a9d7ba}.bx h3{margin:0 0 4px;font-size:15.5px}.bx b.l{display:block;font-size:12.5px;color:#66717f;margin-top:6px}
.i{display:flex;justify-content:space-between;gap:8px;border-bottom:1px dashed #e3e6ea;padding:2px 0;font-size:14px}.i span:last-child{white-space:nowrap;font-size:13px}.k{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin:8px 0}.k div{background:#f4f7fc;border-radius:9px;padding:5px 9px}.k b{display:block;font-size:19px}.k small{color:#66717f;font-size:12px}
.br{display:grid;grid-template-columns:76px 1fr 1fr 52px;align-items:center;font-size:13px;height:23px}.br i{height:13px;display:block}.br .n{display:flex;justify-content:flex-end}.w{overflow-x:auto}details summary{cursor:pointer;font-weight:700;color:#1a5fb4}.q{display:inline-block;border-radius:99px;font-size:12px;font-weight:700;padding:0 8px;background:#e9edf3;color:#4a5665}.q.y{background:#dff3e4;color:#1a7f37}.q.n{background:#fde2e1;color:#b3261e}
.bh{display:flex;gap:6px;margin:6px 0}.bh button{font:700 13px/1.7 inherit;font-family:inherit;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:1px 12px;cursor:pointer}.bh button.on{background:#1a5fb4;color:#fff}#b th.on{color:#1a5fb4;font-weight:800}#b td:first-child,#b th:first-child{position:sticky;left:0;background:#fff;z-index:1}#b tr.z td{background:#f1f4f8}
@media(max-width:640px){.g2{grid-template-columns:1fr}body{font-size:14.5px}th,td{padding:7px 3px}#m td:first-child,#b td:first-child{min-width:122px;font-size:13.5px}#m th:last-child,#m td:last-child{display:none}}</style></head><body><main>
<div class=pv>⚠️ <b>個人研究紀錄,不是投資建議。</b>受益、受害名單是依產業關係推論,不是推薦買賣,也不代表任何政治立場。<a href=zscore.html>← 回 6/6 網站</a></div>
<h1>📣 川普發言雷達</h1><div class=s>他說了什麼 → 誰可能受益、誰可能受害 → 過去講完之後,股價真的有這樣走嗎<br>統計 @F@~@TO@・貼文抓到 @AT@</div>
<div class=c><h2>🆕 最新發言</h2><div id=n></div><div class=s>台灣時間。只列和產業有關的發言,由關鍵字自動分類,大約七、八成準,請點「原文」確認。點標籤看這類發言過去的影響。</div></div>
<div class=c><h2>📊 各類發言之後,台股怎麼走</h2><div class=s>點一列看受益者和受害者・點表頭可排序</div><div class=w><table id=m><thead></thead><tbody></tbody></table></div><div class=s style="margin-top:6px">當天 = 發言後第一個台股交易日。後 5 日、後 20 日從當天收盤起算。<b>灰字 = 不到 5 次,先當參考。</b></div></div>
<div class=c id=x></div>
<div class=c><h2>📖 講完當天收盤買大盤,回測</h2><div class=s>點表頭可排序,再點一次反過來</div><div class=bh id=bh><button data-h=0>全部</button><button data-h=5>只看抱 5 日</button><button data-h=20>只看抱 20 日</button></div><div class=w><table id=b></table></div><div class=s id=bn style="margin-top:6px"></div></div>
<div class=c><h2>怎麼算的</h2><div class=s>・只算他本人寫的內容,轉貼新聞、提名、選舉背書都排除。2026/12/31 以前的發言是逐篇挑過的,之後的新發言和「要求聯準會降息」這類用關鍵字自動挑,會有少數分錯。<br>・同類發言 5 個交易日內只算第一次。<br>・「比大家多」= 該產業漲跌 − 全體股票平均(成交量夠的股票,每檔權重相同)。<br>・✔ 相符 = 5 次以上,而且七成以上方向正確;✘ 不符 = 四成五以下方向正確。<br>・同一天常有其他消息,漲跌不能全算在一篇發言上。</div></div>
</main><script>const D=@D@,$=i=>document.getElementById(i),f=(v,u="%")=>(v>0?"+":v<0?"−":"")+Math.abs(v).toFixed(1)+u,c=v=>v==null?"—":`<span class=${v>0?"u":v<0?"d":""}>${f(v)}</span>`;let cur="tup",sk=1,sd=1;
let more=6;function news(){$("n").innerHTML=D.new.slice(0,more).map(r=>`<div class=p><span class=s>${r[0]}</span> ${r[1].map(k=>{const t=D.t.find(z=>z.k==k);return t?`<span class=t data-k=${k}>${t.ic} ${t.n} ▸</span>`:""}).join(" ")}<br><b>對象:${r[2]||"沒有點名"}</b>${r[3]?"・數字 <b>"+r[3]+"</b>":""}・<a href="${r[4]}" target=_blank rel=noopener>原文 ↗</a>${r[5]?"<br>"+r[5]:""}</div>`).join("")+(more<D.new.length?"<button id=mo style='font:inherit;border:1.5px solid #1a5fb4;color:#1a5fb4;background:#fff;border-radius:99px;padding:3px 16px;margin:4px 0 8px'>看更多</button>":"")}news();
const G=[t=>t.n,t=>t.c,t=>t.d[0],t=>t.d[1],t=>t.d[2],t=>t.up/t.c];
function tab(){const R=[...D.t].sort((a,b)=>{const x=G[sk](a),y=G[sk](b);return (x<y?1:x>y?-1:0)*sd});$("m").tHead.innerHTML="<tr>"+["發言類型","次數","當天","後5日","後20日","當天上漲"].map((h,i)=>`<th data-i=${i}>${h}${i==sk?(sd>0?" ▼":" ▲"):""}`).join("");
$("m").tBodies[0].innerHTML=R.map(t=>`<tr data-k=${t.k} class="${t.k==cur?"on":""}" style="${t.c<5?"color:#8a94a0":""}"><td><b>${t.ic} ${t.n}</b><td>${t.c}<td><b>${c(t.d[0])}</b><td>${c(t.d[1])}<td>${c(t.d[2])}<td>${t.up}/${t.c}`).join("")}
function v(h,n){if(n<5)return "<span class=q>樣本少</span>";const p=h/n;return p>=.7?"<span class='q y'>✔ 相符</span>":p<=.45?"<span class='q n'>✘ 不符</span>":"<span class=q>△ 不一定</span>"}
function side(s,cl,tt,w){const it=s[0].map(a=>`<div class=i><span>${a[0]}</span><span>${c(a[1])}・${a[2]}/${a[3]} 次 ${v(a[2],a[3])}</span></div>`).join(""),co=s[1].map(a=>`<div class=i><span>${a[0]} ${a[1]}</span><span>${a[2]==null?"—":c(a[2])}・${a[3]}/${a[4]} 次 ${v(a[3],a[4])}</span></div>`).join("");
return `<div class="bx ${cl}"><h3>${tt}</h3><b class=l>台股產業(${w})</b>${it||"沒有明顯對應"}<b class=l>台股相關公司</b>${co||"沒有明顯對應"}<b class=l>海外公司(推論)</b>${s[2]}<b class=l>國家・地區(推論)</b>${s[3]}</div>`}
function bars(L,mx){return L.map(a=>{const w=Math.abs(a[1])/mx*100;return `<div class=br><span>${a[0]}</span><span class=n>${a[1]<0?`<i style="width:${w}%;background:#3a9a63"></i>`:""}</span><span>${a[1]>=0?`<i style="width:${w}%;background:#d9534f"></i>`:""}</span><span style="text-align:right">${c(a[1])}</span></div>`}).join("")}
function det(){const t=D.t.find(z=>z.k==cur);if(!t.c){$("x").innerHTML=`<h2>${t.ic} ${t.n}</h2>還沒有資料`;return}const mx=Math.max(...t.top.concat(t.bot).map(a=>Math.abs(a[1])));$("x").innerHTML=`<h2>${t.ic} ${t.n}</h2><div class=k><div><small>發言後當天 大盤</small><b>${c(t.d[0])}</b></div><div><small>之後 5 日</small><b>${c(t.d[1])}</b></div><div><small>之後 20 日</small><b>${c(t.d[2])}</b></div></div>
${t.c<5?`<div class=pv>只有 ${t.c} 次,不足以下結論。</div>`:""}<div class=g2>${side(t.g,"a","👍 可能受益","當天比大家多,走強次數")}${side(t.b,"b","👎 可能受害","當天比大家多,走弱次數")}</div>
<h2 style="margin-top:14px">實際走最強和最弱的產業</h2><div class=s>發言後當天,比全體股票平均多漲或少漲</div>${bars(t.top.concat([...t.bot].reverse()),mx)}
<details style="margin-top:10px"><summary>看這 ${t.c} 次發言(點表頭可排序)</summary><div class=w><table><tr><th>台股反應日<th style="text-align:left">對象<th style="text-align:left">內容<th>當天<th>後5日</tr>${t.e.map(e=>`<tr><td>${e[0]}<td style="text-align:left;white-space:normal">${e[1]}<td style="text-align:left;white-space:normal;min-width:150px">${e[3]||e[2]} <a href="${e[6]}" target=_blank rel=noopener>原文</a><td>${c(e[4])}<td>${e[5]==null?"還沒到":c(e[5])}`).join("")}</table></div></details>`}
function pick(k,g){cur=k;tab();det();if(g)$("x").scrollIntoView({behavior:"smooth"})}
$("m").onclick=e=>{const h=e.target.closest("th");if(h){const i=+h.dataset.i;i==sk?sd=-sd:(sk=i,sd=1);tab();return}const r=e.target.closest("tr[data-k]");if(r)pick(r.dataset.k,1)};$("n").onclick=e=>{if(e.target.id=="mo"){more+=12;news();return}const k=e.target.dataset.k;if(k)pick(k,1)};
const BH=["買進時機","抱","筆數","平均","勝率","賺賠比","最差一成","2025 年","2026 年起"],BR=[];D.t.filter(t=>t.s5&&t.s5[0]>=5).sort((a,b)=>b.s5[1]-a.s5[1]).forEach(t=>{BR.push([t.n,5,t.s5]);if(t.s20)BR.push([t.n,20,t.s20])});
let bk=0,bd=1,bh=0;const bv=(r,i)=>i==1?r[1]:i==5?(r[2][3]==null?(r[2][2]==100?1e9:null):r[2][3]):r[2][i-2],rw=(r,z)=>{const s=r[2];return `<tr${z?" class=z":""}><td><b>${r[0]}</b><td>${r[1]} 日<td>${s[0]}<td>${c(s[1])}<td>${s[2]}%<td>${s[3]==null?(s[2]==100?"沒虧過":"—"):s[3].toFixed(2)}<td>${c(s[4])}<td>${c(s[5])}<td>${c(s[6])}`};
function bt(){const F=r=>!bh||r[1]==bh;let R=BR.filter(F);if(bk)R=R.map((r,i)=>[r,i]).sort((a,b)=>{const x=bv(a[0],bk),y=bv(b[0],bk);return x==null||y==null?(x==null)-(y==null)||a[1]-b[1]:(y-x)*bd||a[1]-b[1]}).map(a=>a[0]);
$("b").innerHTML="<tr>"+BH.map((h,i)=>`<th data-i=${i}${i==bk&&i?" class=on":""}>${h}${i==bk&&i?(bd>0?" ▼":" ▲"):""}`).join("")+"</tr>"+R.map(r=>rw(r)).join("")+[["對照:每天都買",5,D.base.s5],["對照:每天都買",20,D.base.s20]].filter(F).map(r=>rw(r,1)).join("");document.querySelectorAll("#bh button").forEach(b=>b.classList.toggle("on",+b.dataset.h==bh))}
$("b").onclick=e=>{const h=e.target.closest("th");if(!h)return;const i=+h.dataset.i;i&&i==bk?bd=-bd:(bk=i,bd=1);bt()};$("bh").onclick=e=>{const b=e.target.closest("button");if(b){bh=+b.dataset.h;bt()}};bt();
$("x").onclick=e=>{const h=e.target.closest("th");if(!h)return;const T=h.closest("table"),i=h.cellIndex,d=h.dataset.d=="1"?-1:1,V=r=>{const x=r.cells[i].innerText.trim(),n=parseFloat(x.replace("−","-").replace("+",""));return i>2?(isNaN(n)?null:n):x};[...T.rows[0].cells].forEach(x=>{x.textContent=x.textContent.replace(/ [▼▲]$/,"");if(x!=h)delete x.dataset.d});h.dataset.d=d;h.textContent+=d>0?" ▼":" ▲";[...T.rows].slice(1).sort((a,b)=>{const x=V(a),y=V(b);return x===null||y===null?(x===null)-(y===null):(x<y?1:x>y?-1:0)*d}).forEach(r=>T.tBodies[0].append(r))};
$("bn").innerHTML="「對照:每天都買」固定放最下面,拿來比較。抱 20 日的平均本來就比較高,要跟對照的 20 日比。<br>買加權指數,已扣成本 0.47%。最右邊兩欄是 2025 年和 2026 年起的平均,兩段差很多就不可靠。不同發言常在同一週,互相重疊。歷史統計/回測,不是投資建議。";
tab();det()</script></body></html>"""

if __name__ == "__main__":
    build(*fetch())
