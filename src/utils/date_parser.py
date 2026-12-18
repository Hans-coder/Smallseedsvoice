import re
from datetime import datetime, date
from typing import Optional

def parse_taiwan_date(date_str: str) -> Optional[str]:
    """
    Parse date strings common in Taiwan ticketing sites to ISO format (YYYY-MM-DD).
    Supported formats:
    - 2025/11/11(二)
    - 2025/11/11
    - 2025.11.11
    - 2025年11月11日
    - 2025/11/11 19:30 or 2025/11/11-2025/11/12 (first date)
    """
    if not date_str:
        return None
        
    try:
        # Listing dates often include a weekday, time, or an end date. Use the
        # first complete date only; never infer a year from a month/day label.
        match = re.search(r'(?<!\d)(\d{4})\s*(?:[/.-]|年)\s*(\d{1,2})\s*(?:[/.-]|月)\s*(\d{1,2})(?:日)?(?!\d)', date_str)
        if not match:
            return None
        dt = datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def next_month_day(month: int, day: int, today: Optional[date] = None) -> Optional[str]:
    """Resolve a yearless upcoming listing date across December/January."""
    today = today or date.today()
    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            return None
        if candidate >= today:
            return candidate.isoformat()
    return None

def parse_time(time_str: str) -> Optional[str]:
    """
    Parse time string to HH:MM format.
    """
    if not time_str:
        return None
    try:
        clean_str = time_str.strip().replace('：', ':')
        # Handle 19:30 cases
        match = re.search(r'(\d{1,2}:\d{2})', clean_str)
        if match:
            return match.group(1)
        return None
    except:
        return None
