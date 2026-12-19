#!/usr/bin/env python3
"""
build_web_data.py
將爬蟲蒐集的全台音樂活動資料（data/digest_raw.json）清洗、標準化，
並依照「展演空間」、「縣市區域」、「免費/售票」進行多維度彙整，
輸出成靜態前端可直接調用的 web/data/events.json。
"""

import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List
from src.utils.pricing import normalize_price_text, price_status
from src.utils.event_details import extract_city

# 知名展演空間正規化對照表 (Venue Mapping)
KNOWN_VENUES = [
    {"id": "the_wall", "name": "The Wall Live House", "keywords": ["the wall", "這牆"], "city": "台北市", "tagline": "公館地下傳奇搖滾基地", "vibe": "地下殿堂"},
    {"id": "revolver", "name": "Revolver", "keywords": ["revolver"], "city": "台北市", "tagline": "中正・英式街頭酒館與龐克音牆", "vibe": "街頭躁動"},
    {"id": "legacy_tc", "name": "Legacy Taichung", "keywords": ["legacy taichung", "台中legacy", "傳 音樂展演空間 台中"], "city": "台中市", "tagline": "台中專場旗艦地標", "vibe": "中部核心"},
    {"id": "legacy_tera", "name": "Legacy TERA", "keywords": ["legacy tera"], "city": "台北市", "tagline": "南港大型現場空間", "vibe": "大型專場"},
    {"id": "legacy_mini", "name": "Legacy mini", "keywords": ["legacy mini"], "city": "台北市", "tagline": "西門不插電私密近距離舞台", "vibe": "不插電微風"},
    {"id": "legacy_tpe", "name": "Legacy Taipei", "keywords": ["legacy taipei", "傳 音樂展演空間", "華山legacy"], "city": "台北市", "tagline": "華山旗艦中型專場空間", "vibe": "專場指標"},
    {"id": "riverside", "name": "河岸留言", "keywords": ["河岸留言", "西門紅樓展演館", "公館河岸"], "city": "台北市", "tagline": "西門紅樓・創作音樂的孵化搖籃", "vibe": "老字號經典"},
    {"id": "pipe", "name": "PIPE Live Music", "keywords": ["pipe live music", "水管音樂"], "city": "台北市", "tagline": "公館水岸・自來水抽水機房派對", "vibe": "水岸低頻"},
    {"id": "zepp", "name": "Zepp New Taipei", "keywords": ["zepp new taipei", "zepp"], "city": "新北市", "tagline": "新莊宏匯・日系頂規音場專場", "vibe": "頂級音場"},
    {"id": "live_warehouse", "name": "駁二 LIVE WAREHOUSE", "keywords": ["live warehouse", "駁二"], "city": "高雄市", "tagline": "高雄港邊倉庫・南方現場音樂基地", "vibe": "港都浪潮"},
    {"id": "paramount", "name": "百樂門酒館", "keywords": ["百樂門酒館", "paramount bar"], "city": "高雄市", "tagline": "高雄熱血獨立龐克小酒館", "vibe": "南方地下核心"},
    {"id": "kpm", "name": "高流 (高雄流行音樂中心)", "keywords": ["高流", "高雄流行音樂中心", "鯨魚堤岸", "海音館"], "city": "高雄市", "tagline": "真愛碼頭・國際港灣音樂地標", "vibe": "港灣地標"},
    {"id": "taipei_arena", "name": "台北小巨蛋", "keywords": ["小巨蛋"], "city": "台北市", "tagline": "台北大型演唱會場館", "vibe": "殿堂大場"},
    {"id": "taipei_music_center", "name": "臺北流行音樂中心", "keywords": ["北流", "臺北流行音樂中心", "台北流行音樂中心"], "city": "台北市", "tagline": "南港的現場音樂場館", "vibe": "流行音樂現場"},
    {"id": "clapper", "name": "Clapper Studio", "keywords": ["clapper studio", "三創"], "city": "台北市", "tagline": "三創生活・科技聲光展演館", "vibe": "科技聲光"},
    {"id": "corridor", "name": "迴響音樂藝文展演空間", "keywords": ["迴響音樂", "sound live house"], "city": "台中市", "tagline": "台中老字號獨立搖滾溫床", "vibe": "台中搖滾現場"},
    {"id": "tiehua", "name": "鐵花村", "keywords": ["鐵花村"], "city": "台東縣", "tagline": "台東慢市集與草地原聲聚落", "vibe": "東岸原聲"},
]

NON_TAIWAN_CITIES = {"九龍", "香港", "香港島", "新界", "澳門"}

def normalize_venue(venue_raw: str, location_raw: str) -> Dict[str, str]:
    combined = f"{venue_raw} {location_raw}".lower()
    for v in KNOWN_VENUES:
        for kw in v["keywords"]:
            if kw.lower() in combined:
                display = v["name"]
                if v["id"] == "taipei_music_center" and "表演廳" in venue_raw:
                    display = venue_raw.strip()
                return {
                    "venue_id": v["id"],
                    "venue_display": display,
                    "venue_group": v["name"],
                    "city": v["city"],
                    "tagline": v.get("tagline", ""),
                    "vibe": v.get("vibe", "")
                }
    
    # 預設提取
    placeholders = {"unknown", "see details", "未提供", "live house", "場地詳見官網", ""}
    clean_v = next((value.strip() for value in (venue_raw or "", location_raw or "")
                    if value.strip().lower() not in placeholders), "")
    return {"venue_id": "other", "venue_display": clean_v or "場地待確認", "city": "", "tagline": "", "vibe": ""}

def get_region(city: str) -> str:
    city = (city or "").replace("臺", "台")
    if any(c in city for c in ["台北", "新北", "基隆", "桃園", "宜蘭"]):
        return "雙北與北部"
    elif any(c in city for c in ["台中", "彰化", "南投", "苗栗", "雲林"]):
        return "中部"
    elif any(c in city for c in ["台南", "高雄", "屏東", "嘉義"]):
        return "南部"
    elif any(c in city for c in ["花蓮", "台東"]):
        return "東部"
    return "全台其他"

def is_free_event(price_str: str) -> bool:
    return price_status(price_str) == "free"

def format_price_range(raw_price: str) -> str:
    """將單一或多階梯票價正規化為最低至最高價格區間 (如 NT$ 800 - 2,400)"""
    if not raw_price:
        return "售票"
    s = normalize_price_text(raw_price)
    if is_free_event(s):
        return "免費"

    currency = "NT$"
    if "hkd" in s.lower() or "hk$" in s.lower() or "港幣" in s:
        currency = "HK$"
    elif "usd" in s.lower() or "美元" in s:
        currency = "US$"
    elif "jpy" in s.lower() or "日圓" in s or "日幣" in s:
        currency = "JP¥"

    # 排除身心障礙、愛心票、輪椅等法定半價優惠字樣，避免誤把半價當成全票最低價
    # 注意：絕對不可用逗號 split，因為逗號是千分位符號 (如 5,680)
    has_bundle = False
    if "/" in s or "、" in s or "|" in s or "\n" in s:
        parts = re.split(r"[/、|\n]", s)
        has_bundle = any(any(k in p for k in ["雙人", "四人", "雙日", "套票"]) for p in parts)
        valid_parts = [p for p in parts if not any(k in p for k in ["愛心", "身障", "身心", "輪椅", "陪同", "雙人", "四人", "雙日", "套票"])]
        if valid_parts:
            s = " / ".join(valid_parts)

    # 清除小數點與零頭 (如 .0 或 .00)
    cleaned = re.sub(r"\.\d+", "", s)
    # 提取所有代表票價的數值
    raw_nums = re.findall(r"(?<!\d)\d{1,3}(?:,\d{3})+(?!\d)|(?<!\d)\d{2,6}(?!\d)", cleaned)
    numbers = []
    for n in raw_nums:
        try:
            val = int(n.replace(",", ""))
            # 排除非票價的年份或極端數字
            if 80 <= val <= 99999 and val not in [2024, 2025, 2026, 2027]:
                numbers.append(val)
        except ValueError:
            pass

    if not numbers or s.strip() in ['2024', '2025', '2026', '2027', '2028']:
        return "售票"

    min_p = min(numbers)
    max_p = max(numbers)

    if min_p == max_p:
        return f"{currency} {min_p:,} 起" if has_bundle else f"{currency} {min_p:,}"
    else:
        return f"{currency} {min_p:,} - {max_p:,}"

def clean_title(title: str) -> str:
    if not title:
        return ""
    # Only remove a prefix when a usable title remains. Some official pages
    # wrap the entire event name in brackets.
    t = title.strip()
    for pattern in (
        r"^\s*【[^】]+】\s*",
        r"^\s*\[[^\]]+\]\s*",
        r"^\s*\d{1,2}[./-]\d{1,2}(?:\s*\([^)]*\))?\s*",
    ):
        candidate = re.sub(pattern, "", t).strip()
        if candidate:
            t = candidate
    return t.strip()

def build_data():
    raw_path = Path("data/digest_raw.json")
    out_dir = Path("web/data")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "events.json"

    if not raw_path.exists():
        raise FileNotFoundError(f"找不到 {raw_path}，無法更新 Web 活動資料。")

    with open(raw_path, "r", encoding="utf-8") as f:
        events_raw = json.load(f)

    if not isinstance(events_raw, list) or not events_raw:
        raise ValueError(f"{raw_path} 沒有有效活動資料，保留目前 Web 資料。")

    print(f"讀取原始資料共 {len(events_raw)} 筆...")

    normalized_events = []
    published_sources = Counter()
    venues_counter: Dict[str, Dict] = {}

    for idx, e in enumerate(events_raw):
        title = clean_title(e.get("name") or e.get("activity_name") or "")
        date_str = e.get("date") or e.get("time") or ""
        # 排除無效標題或過往無效資料
        if not title or title.lower() in {"unknown", "unknown event", "音樂演出活動"} or title.startswith("http"):
            continue

        # 排除已結束超過一週（7天）的過期活動
        if date_str:
            clean_date_str = date_str.split(" ")[0].strip()
            try:
                ev_date = datetime.strptime(clean_date_str, "%Y-%m-%d").date()
                cutoff_date = datetime.now().date() - timedelta(days=7)
                if ev_date < cutoff_date:
                    continue
            except Exception:
                pass

        venue_info = normalize_venue(e.get("venue_name", ""), e.get("location", ""))
        raw_city = str(e.get("city") or "").strip()
        city = raw_city if raw_city not in ["Unknown", "未知", "未提供"] else ""
        city = city or extract_city(e.get("location") or "") or venue_info["city"] or "地點待確認"
        if city in NON_TAIWAN_CITIES:
            continue
        region = get_region(city)
        price_raw = str(e.get("price") or "").strip()
        status = price_status(price_raw, e.get("is_free"))
        is_free = status == "free"
        price_display = ("免費" if is_free else
                         "票價待確認" if status == "unknown" else
                         format_price_range(price_raw))

        performers = e.get("performers") or []
        if isinstance(performers, str):
            performers = [p.strip() for p in performers.split(",") if p.strip()]

        # 整理單筆活動物件
        ev_item = {
            "id": e.get("activity_id") or f"ev_{idx}",
            "title": title,
            "date": date_str.split(" ")[0] if date_str else "",
            "time": e.get("start_time") or (e.get("time") if re.fullmatch(r"\d{1,2}:\d{2}", str(e.get("time") or "")) else "") or (date_str.split(" ")[1][:5] if " " in date_str else ""),
            "venue": venue_info["venue_display"],
            "venue_id": venue_info["venue_id"],
            "location": e.get("location") or venue_info["venue_display"],
            "city": city,
            "region": region,
            "price": price_display,
            "price_status": status,
            "is_free": is_free,
            "is_hot": e.get("is_hot", False) or ("音樂祭" in title or "音樂節" in title),
            "performers": performers,
            "ticket_platform": e.get("ticket_platform") or e.get("platform") or "官方售票",
            "ticket_url": e.get("ticket_url") or e.get("url") or "",
            "image_url": e.get("image_url") or ""
        }
        normalized_events.append(ev_item)
        published_sources.update(e.get('_sources') or [])

        # 累加展演空間計數
        vid = venue_info["venue_id"]
        vname = venue_info.get("venue_group", venue_info["venue_display"])
        if vid != "other":
            if vid not in venues_counter:
                venues_counter[vid] = {
                    "id": vid,
                    "name": vname,
                    "city": venue_info["city"] or city,
                    "tagline": venue_info.get("tagline", ""),
                    "vibe": venue_info.get("vibe", ""),
                    "count": 0
                }
            venues_counter[vid]["count"] += 1

    # 排序：優先由近到遠
    normalized_events.sort(key=lambda x: x["date"] or "9999-99-99")

    # 排序熱門展演空間
    top_venues = sorted(list(venues_counter.values()), key=lambda x: x["count"], reverse=True)

    if not normalized_events:
        raise ValueError(f"{raw_path} 沒有可發布的有效活動，保留目前 Web 資料。")

    payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_events": len(normalized_events),
        "total_free": sum(1 for e in normalized_events if e["is_free"]),
        "total_hot": sum(1 for e in normalized_events if e["is_hot"]),
        "top_venues": top_venues,
        "events": normalized_events
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    report_path = Path('data/source_report.json')
    if report_path.exists():
        with open(report_path, 'r', encoding='utf-8') as f:
            report = json.load(f)
        report['published'] = dict(published_sources)
        report['total_published'] = len(normalized_events)
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"成功輸出 Web 資料庫: {out_file} (共 {len(normalized_events)} 場活動，{len(top_venues)} 個知名展演空間)")

    # 同步輸出每週 Threads 串文貼文庫至 web/data/digest_posts.json (供遠端行動後台使用)
    posts_path = Path("data/digest_posts.json")
    out_posts = out_dir / "digest_posts.json"
    if posts_path.exists():
        with open(posts_path, "r", encoding="utf-8") as f:
            posts_data = json.load(f)
        if not isinstance(posts_data, list):
            raise ValueError(f"{posts_path} 格式錯誤，預期為清單。")
        with open(out_posts, "w", encoding="utf-8") as f:
            json.dump(posts_data, f, ensure_ascii=False, indent=2)
        print(f"成功輸出 Web 貼文草稿庫: {out_posts} (共 {len(posts_data)} 則貼文)")

    # 同步輸出單場焦點候選至 web/data/spotlight_posts.json
    spotlights_path = Path("data/spotlight_posts.json")
    out_spotlights = out_dir / "spotlight_posts.json"
    if spotlights_path.exists():
        with open(spotlights_path, "r", encoding="utf-8") as f:
            spotlights_data = json.load(f)
        if not isinstance(spotlights_data, list):
            raise ValueError(f"{spotlights_path} 格式錯誤，預期為清單。")
        with open(out_spotlights, "w", encoding="utf-8") as f:
            json.dump(spotlights_data, f, ensure_ascii=False, indent=2)
        print(f"成功輸出 Web 焦點候選庫: {out_spotlights}")

if __name__ == "__main__":
    build_data()
