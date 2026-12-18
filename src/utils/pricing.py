"""Conservative price classification shared by the scraper and publishers."""

import re
import unicodedata


FREE_WORDS = ("免費入場", "自由入場", "免票入場", "免門票", "free entry", "free admission")
PAID_WORDS = ("預售", "售票", "現場票", "ticket price", "tickets:")
POSITIVE_PRICE = re.compile(
    r"(?:NT|HK|TW|US)?\s*\$\s*(?!0(?:\D|$))\d[\d,]*|"
    r"\b(?:NTD|TWD)\s*[1-9][\d,]+|"
    r"(?<!\d)[1-9]\d*[\d,]*\s*元|"
    r"(?:預售|現場票|ADV|DOOR)\s*[^\n\d]{0,12}\s*[1-9]\d{1,5}",
    re.I,
)


def normalize_price_text(value) -> str:
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def price_status(price, is_free=None) -> str:
    """Return free, paid or unknown. Missing evidence never means free."""
    value = normalize_price_text(price)
    lower = value.lower()
    if POSITIVE_PRICE.search(value) or re.fullmatch(r"[1-9]\d{0,5}(?:[,-][1-9]\d{0,5})?", value):
        return "paid"
    if lower in {"0", "0元", "免費", "free", "免費入場", "自由入場", "free entry"}:
        return "free"
    if re.search(r"(?:票價|入場費|ticket price)\s*[:|]\s*(?:免費|free|0元?)(?:\s|$|[，,。;；）)])", lower):
        return "free"
    if any(word in lower for word in FREE_WORDS):
        return "free"
    if any(word in lower for word in PAID_WORDS):
        return "paid"
    if is_free is True:
        return "free"
    return "unknown"


def extract_price_from_description(description: str) -> str:
    """Read explicit price lines from an activity description."""
    lines = [normalize_price_text(line) for line in str(description or "").splitlines()]
    lines = [line for line in lines if line]
    candidates = []
    for index, line in enumerate(lines):
        lower = line.lower()
        if ("票價" in line or "門票價格" in line or "ticket price" in lower
                or lower.startswith("tickets:")):
            candidates.append(line)
            if index + 1 < len(lines) and line.endswith(("：", ":", "Price")):
                candidates.append(lines[index + 1])
        elif re.match(r"^(預售票|現場票|HK\$|NT\$)", line, re.I):
            candidates.append(line)
    for candidate in candidates:
        if POSITIVE_PRICE.search(candidate) or any(word in candidate.lower() for word in FREE_WORDS):
            return candidate
    for candidate in candidates:
        status = price_status(candidate)
        if status != "unknown":
            return candidate
    for line in lines:
        if any(word in line.lower() for word in FREE_WORDS):
            return line
    return ""
