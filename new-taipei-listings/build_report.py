"""由 listings_raw.json 產生 house_report.html（資料為自包含，可直接開啟）。"""
import json, pathlib, re, shutil, sys
sys.stdout.reconfigure(encoding="utf-8")

D = pathlib.Path(__file__).parent
raw = json.loads((D / "listings_raw.json").read_text(encoding="utf-8"))
prev_path = D / "listings_raw_prev.json"
PREV_IDS = {x["i"] for x in json.loads(prev_path.read_text(encoding="utf-8"))} if prev_path.exists() else None
OK_USE = {"住家用", "集合住宅", "國民住宅"}
BAD_USE = re.compile("事務所|辦公|商業|工業|住商|住工|零售|店鋪")
TS_COMM = {"明日城御風", "佳鋐運", "文華閱", "武泰臻和", "坤滿楓江路華廈", "晶華城", "台北花園廣場", "一品特區"}
TS_ROAD = {"信華五街", "信華六街", "莊泰路", "楓江路", "全興路", "泰林路二段"}
XZ_EXCL_ROAD = {"龍安路", "民安西路", "中正路", "後港一路"}

def num(s):
    m = re.search(r"[\d.]+", (s or "").replace(",", ""))
    return float(m.group()) if m else None

def base_rule(x):
    """區域／車位／用途／屋齡的基本篩選，回傳排除原因或 None。"""
    if x.get("par") != "有車位":
        return "無車位"
    if BAD_USE.search((x.get("u") or "").strip()):
        return "用途非住宅"
    if x["d"] == "新莊" and (x["r"] in XZ_EXCL_ROAD or re.search("迴龍|輔大", x["t"])):
        return "新莊迴龍輔大"
    if x["d"] == "泰山" and not (x["c"] in TS_COMM or x.get("kw") or x["r"] in TS_ROAD):
        return "泰山非塭仔圳"
    return None

rows = []
base_dropped = {}
for x in raw:
    why = base_rule(x)
    if why:
        base_dropped[why] = base_dropped.get(why, 0) + 1
        continue
    age = num(x.get("ag")) if num(x.get("ag")) is not None else num(x.get("a0"))
    if "個月" in (x.get("a0") or "") or "個月" in (x.get("ag") or ""):
        age = round((age or 0) / 12, 2)  # 屋齡「約6個月」換算成年
    x["a"] = age if age is not None else 0
    rows.append(x)
print("基本篩選排除", base_dropped)

import re
def excluded(r):
    """回傳排除原因，None 表示保留。"""
    name = (r["c"] or "") + r["t"]
    if re.match(r"^(1房|開放式|1廳1衛)", r["l"]) or re.search(r"一房|(?<![\d+＋])1房|套房", r["t"]):  # 「2+1房」「3+1房」是多房，不算一房
        return "一房屋型"
    if r["d"] in ("板橋", "新莊") and "超級城市" in name:
        return "超級城市"
    if r["d"] == "板橋" and "威尼斯" in name:
        return "威尼斯"
    if r["d"] == "土城" and re.search("金城舞|紅布朗", name):
        return "金城舞／紅布朗"
    if r["d"] == "土城" and r["r"] == "中央路三段" and "帝寶" in name:
        return "土城四季花園／大同莊園／世界花園／金城帝寶"  # 標題只寫「帝寶」的金城帝寶物件
    if r["d"] == "土城" and re.search("四季花園|大同莊園|世界花園|金城帝寶", name):
        return "土城四季花園／大同莊園／世界花園／金城帝寶"
    if r["d"] == "樹林" and (r["r"].startswith("學") or re.search("北大", name)):
        return "樹林北大"
    if r["d"] == "樹林" and r["r"].startswith(("佳園路", "柑園街", "大義路", "田尾街", "桃子腳路")):
        return "樹林佳園路／柑園街／大義路／田尾街／桃子腳路"
    return None

dropped = {}
kept = []
for r in rows:
    why = excluded(r)
    if why:
        dropped[why] = dropped.get(why, 0) + 1
    else:
        kept.append(r)
rows = kept
print("排除", dropped)

# 同一物件常被多位房仲重複刊登：同區、同社區（無社區則同路）、同樓層、同坪數、同格局、同屋齡、同車位、同朝向視為同一戶
groups = {}
for r in rows:
    k = (r["d"], r["c"] or r["r"], r.get("f"), r.get("ta"), r.get("ma"), r.get("l"))
    groups.setdefault(k, []).append(r)

def same_unit(a, b):
    """屋齡差 0.4 年內；朝向、車位坪數若兩邊都有寫則需相同。"""
    return (abs(a["a"] - b["a"]) <= 0.4
            and (not a.get("dr") or not b.get("dr") or a["dr"] == b["dr"])
            and (not a.get("ps") or not b.get("ps") or a["ps"] == b["ps"]))

merged = []
for g in groups.values():
    clusters = []
    for r in sorted(g, key=lambda x: x["a"]):
        for c in clusters:
            if same_unit(c[0], r):
                c.append(r)
                break
        else:
            clusters.append([r])
    for c in clusters:
        c.sort(key=lambda x: x["p"])  # 保留最低價的刊登
        best = c[0]
        best["n"] = len(c)
        best["pmax"] = c[-1]["p"] if c[-1]["p"] != best["p"] else None
        # 整戶所有刊登 id 都不在上次快照中，才算「新增」；換房仲重刊不算新增
        best["isNew"] = 1 if PREV_IDS is not None and all(x["i"] not in PREV_IDS for x in c) else 0
        merged.append(best)
print("重複合併", len(rows), "->", len(merged))
rows = merged
for r in rows:
    if r["ta"] and (not r["up"] or abs(r["up"] - r["p"] / r["ta"]) > 0.25 * r["p"] / r["ta"]):
        r["up"] = round(r["p"] / r["ta"], 2)  # 樂屋單價欄位偶有錯誤，改以總價/總建坪重算
    r["ok"] = 1 if r["u"] in OK_USE else 0  # 1=用途確認為住宅；0=用途未載明

import datetime
# 擷取時間 = 原始資料檔的寫入時間（台灣時間）
fetched = datetime.datetime.fromtimestamp((D / "listings_raw.json").stat().st_mtime).strftime("%Y-%m-%d %H:%M")
prev_fetched = (
    datetime.datetime.fromtimestamp(prev_path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    if prev_path.exists() else ""
)
# 每次擷取的原始資料另存一份帶時間的快照（只留本機），供日後回頭查當初的開價
SNAP = D / "snapshots"
SNAP.mkdir(exist_ok=True)
for src in (D / "listings_raw.json", prev_path):
    if src.exists():
        dest = SNAP / ("listings_" + datetime.datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y%m%d_%H%M") + ".json")
        if not dest.exists():
            shutil.copy2(src, dest)
            print("已存快照 ->", dest.relative_to(D))
TEMPLATE = (D / "report_template.html").read_text(encoding="utf-8")

# 舊報告存檔：不覆蓋前一版，改存到 archive/report_YYYYMMDD_HHMM.html，並在其上加「返回最新版」連結
out = D / "house_report.html"
ARCHIVE = D / "archive"
prev_link = ""
if out.exists():
    m = re.search(r"擷取時間 (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)", out.read_text(encoding="utf-8"))
    if m and "-".join(m.groups()[:3]) + " " + ":".join(m.groups()[3:]) != fetched:
        ARCHIVE.mkdir(exist_ok=True)
        name = "report_%s%s%s_%s%s.html" % m.groups()
        dest = ARCHIVE / name
        if not dest.exists():
            old = out.read_text(encoding="utf-8")
            banner = '<p class="sub" style="color:var(--accent)">這是歷史版本（擷取於 %s-%s-%s %s:%s），<a href="../index.html">前往最新版報告</a></p>' % m.groups()
            old = old.replace('PREV_LINK="archive/', 'PREV_LINK="')  # 存檔頁位於 archive/ 內，上一版連結改用同資料夾相對路徑
            dest.write_text(old.replace("</h1>", "</h1>" + chr(10) + banner, 1), encoding="utf-8")
            print("已存檔前一版報告 ->", dest.relative_to(D))
        prev_link = "archive/" + name
    elif m:  # 同一份資料重建：沿用既有的上一版存檔連結
        cands = sorted(ARCHIVE.glob("report_*.html")) if ARCHIVE.exists() else []
        prev_link = "archive/" + cands[-1].name if cands else ""

html = (TEMPLATE.replace("{{FETCHED}}", fetched).replace("{{PREV_FETCHED}}", prev_fetched)
        .replace("{{PREV_LINK}}", prev_link)
        .replace("/*DATA*/[]", json.dumps(rows, ensure_ascii=False, separators=(",", ":"))))
# 與江翠成交資料報告保持互相連結：模板若遺失連結，產出時補回。
LINK_CSS = '.links{margin:-8px 0 18px;font-weight:600}.links a{color:var(--accent)}'
LINK_NAV = '<nav class="links"><a href="https://thebigcoco.github.io/real-estate/">成交資料</a></nav>'
if '<a href="https://thebigcoco.github.io/real-estate/">成交資料</a>' not in html:
    html = html.replace(".sub{color:var(--mute);margin:0 0 18px}", ".sub{color:var(--mute);margin:0 0 18px}\n" + LINK_CSS, 1)
    html = re.sub(r'(<p class="sub">資料來源.*?</p>\n)', lambda m: m.group(1) + LINK_NAV + "\n", html, count=1, flags=re.S)
out.write_text(html, encoding="utf-8")
(D / "index.html").write_text(html, encoding="utf-8")  # 與 GitHub Pages 目錄結構一致，讓存檔頁的「最新版」連結也能在本機使用
n_new = sum(r.get("isNew", 0) for r in rows)
print("rows", len(rows), "verified", sum(r["ok"] for r in rows), "new" if PREV_IDS is not None else "(no prev snapshot)", n_new)
