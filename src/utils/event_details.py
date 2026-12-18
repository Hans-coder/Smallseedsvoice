"""Extract event logistics only when an official description states them."""

import re
import unicodedata


CITY_NAMES = (
    "基隆市", "台北市", "新北市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
    "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣", "台南市",
    "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣", "澎湖縣",
    "金門縣", "連江縣",
)
CLOCK = r"(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d)"
COMPACT_CLOCK = r"(?<!\d)(?:[01]\d|2[0-3])[0-5]\d(?!\d)"
START_LABEL = re.compile(r"(?:開演(?:時間)?|表演開始|\bSTART\b|\bSHOWTIME\b)", re.I)
TIME_LABEL = re.compile(r"^(?:演出(?:日期及)?時間|活動時間|時間\s*Time|Time)\s*[:|｜]", re.I)
VENUE_LABEL = re.compile(r"^(?:演出地點|活動地點|場地\s*Venue|Venue)\s*[:|｜]\s*(.+)$", re.I)


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", str(value or ""))


def _clock_after_label(value: str) -> str:
    match = re.search(CLOCK, value)
    if match:
        return match.group()
    match = re.search(COMPACT_CLOCK, value)
    if match:
        digits = match.group()
        return f"{digits[:2]}:{digits[2:]}"
    return ""


def extract_start_time(description: str) -> str:
    """Prefer showtime over doors; ignore ticket sale time and schema UTC dates."""
    lines = [_normalize(line).strip() for line in str(description or "").splitlines()]
    lines = [line for line in lines if line]
    for line in lines:
        if "售票時間" in line or "啟售時間" in line:
            continue
        for marker in START_LABEL.finditer(line):
            clock = _clock_after_label(line[marker.end():])
            if clock:
                return clock
    for line in lines:
        if "售票時間" in line or "啟售時間" in line:
            continue
        if TIME_LABEL.search(line):
            clock = re.search(CLOCK, line)
            if clock:
                return clock.group()
    return ""


def extract_city(location_text: str) -> str:
    """Read a city from a venue/address field, never from an event title."""
    normalized = _normalize(location_text).replace("臺", "台")
    return next((city for city in CITY_NAMES if city in normalized), "")


def extract_venue(description: str) -> str:
    for line in str(description or "").splitlines():
        match = VENUE_LABEL.match(_normalize(line).strip())
        if match:
            venue = re.split(r"[（(]", match.group(1), maxsplit=1)[0].strip()
            if venue and venue.lower() not in {"live house", "see details", "unknown"}:
                return venue
    return ""


def extract_city_from_description(description: str) -> str:
    for line in str(description or "").splitlines():
        if VENUE_LABEL.match(_normalize(line).strip()):
            city = extract_city(line)
            if city:
                return city
    return ""
