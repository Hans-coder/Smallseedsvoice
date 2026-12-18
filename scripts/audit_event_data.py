#!/usr/bin/env python3
"""Create a review queue for incomplete public event data before publishing."""

import argparse
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path


VENUE_PLACEHOLDERS = {"", "live house", "unknown", "場地待確認", "全台展演空間"}
CITY_PLACEHOLDERS = {"", "unknown", "地點待確認", "台灣"}


def audit_events(events: list[dict]) -> dict:
    issues = Counter()
    review = []
    seen_ids = set()
    critical_count = 0

    for event in events:
        found = []
        event_id = event.get("id")
        if not event_id or event_id in seen_ids:
            found.append("重複或缺少活動 ID")
        seen_ids.add(event_id)
        title = str(event.get("title") or "").strip()
        if title.lower() in {"", "unknown", "unknown event", "音樂演出活動"}:
            found.append("活動標題無效")
        elif title.endswith(("...", "…")):
            found.append("活動標題截斷")
        elif len(title) <= 3:
            found.append("活動標題資訊不足")

        try:
            date.fromisoformat(event.get("date") or "")
        except (TypeError, ValueError):
            found.append("日期無效")
        time_value = event.get("time") or ""
        if not time_value:
            found.append("缺演出時間")
        elif not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", time_value):
            found.append("時間格式無效")
        if str(event.get("venue") or "").lower() in VENUE_PLACEHOLDERS:
            found.append("缺場館")
        if str(event.get("city") or "").lower() in CITY_PLACEHOLDERS:
            found.append("缺城市")
        if not event.get("ticket_url"):
            found.append("缺官方連結")

        status = event.get("price_status")
        display = event.get("price")
        if (status == "free") != (event.get("is_free") is True) or (
            status == "free" and display != "免費"
        ) or (status == "unknown" and display != "票價待確認") or (
            status == "paid" and display in {"免費", "票價待確認", ""}
        ):
            found.append("免費標示矛盾")
        if status == "unknown":
            found.append("票價待確認")
        elif status == "paid" and display == "售票":
            found.append("缺數字票價")
        elif status not in {"free", "paid", "unknown"}:
            found.append("票價狀態無效")

        if found:
            for issue in found:
                issues[issue] += 1
                if issue in {"重複或缺少活動 ID", "活動標題無效", "日期無效", "時間格式無效", "免費標示矛盾", "票價狀態無效"}:
                    critical_count += 1
            review.append({
                "id": event_id,
                "title": event.get("title") or "",
                "date": event.get("date") or "",
                "source_url": event.get("ticket_url") or "",
                "issues": found,
            })

    return {
        "total_events": len(events),
        "critical_count": critical_count,
        "issue_counts": dict(issues),
        "review_queue": review,
    }


def audit_file(input_path: str = "web/data/events.json", output_path: str = "data/quality_review.json") -> dict:
    payload = json.loads(Path(input_path).read_text(encoding="utf-8"))
    result = audit_events(payload["events"])
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"活動資料檢查：{result['total_events']} 場，{result['critical_count']} 項發布阻斷問題；待查核 {len(result['review_queue'])} 場")
    print("缺漏統計：", result["issue_counts"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="web/data/events.json")
    parser.add_argument("--output", default="data/quality_review.json")
    parser.add_argument("--fail-on-critical", action="store_true")
    args = parser.parse_args()
    report = audit_file(args.input, args.output)
    if args.fail_on_critical and report["critical_count"]:
        raise SystemExit(1)
