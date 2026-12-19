"""KKTIX Scraper with Atom feed engine and Playwright fallback"""
from typing import Dict, List, Optional
import time
import re
import json
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from src.scraper.base_scraper import BaseScraper
from src.utils.logger import setup_logger
from src.utils.date_parser import parse_taiwan_date, parse_time
from src.utils.text_cleaners import refine_image_url, clean_event_title

logger = setup_logger(__name__)

DEFAULT_ORGANIZER_FEEDS = (
    "https://binliveco.kktix.cc/events.atom",
)


def _is_ticket_add_on(title: str) -> bool:
    """A VIP upgrade needs an existing concert ticket; it is not a show."""
    return bool(re.search(r'(?:VIP\s*Upgrade|VIP\s*升級|VIP\s*加購|限量[^】]*加購)', title, re.I))


def _event_schedule(text: str) -> tuple:
    """Read a show date from a labeled field, never from Atom publish metadata."""
    lines = BeautifulSoup(text or '', 'html.parser').get_text('\n').splitlines()
    for index, line in enumerate(lines):
        line = line.strip()
        if any(label in line for label in ('售票', '啟售', '販售', '報名')):
            continue
        match = re.search(r'(?:活動|演出|表演|開演)?(?:日期|時間)\s*[:：]\s*(.*)', line)
        if not match:
            continue
        value = match.group(1) or (lines[index + 1].strip() if index + 1 < len(lines) else '')
        date = parse_taiwan_date(value)
        if date:
            return date, parse_time(value)
    return None, None

class KktixScraper(BaseScraper):
    """KKTIX Event Scraper supporting Atom XML feeds and HTML fallback"""
    
    def scrape_events(self, url: str = None) -> List[Dict]:
        """
        Scrape KKTIX music events.
        Uses fast, Cloudflare-immune Atom feed by default, with graceful fallback to Playwright.
        """
        try:
            logger.info("Scraping KKTIX via Atom feeds...")
            events = self.scrape_events_atom(url)
            if events:
                return events
            logger.warning("KKTIX Atom feed returned no events, falling back to HTML scraping...")
        except Exception as e:
            logger.warning(f"KKTIX Atom scraper error: {e}, falling back to HTML scraping...")

        # Fallback to HTML scraping
        try:
            return self.scrape_events_html(url)
        except Exception as e:
            logger.error(f"KKTIX HTML scraping also failed: {e}")
            return []

    def scrape_events_atom(self, url: str = None) -> List[Dict]:
        """
        Scrape KKTIX music events via official Atom XML feeds.
        Bypasses Cloudflare anti-bot checks and runs 10x faster.
        """
        today_dt = datetime.now()
        today = today_dt.strftime("%Y-%m-%d")
        max_date = (today_dt + timedelta(days=180)).strftime("%Y-%m-%d")

        if not url:
            # 1. Main music tag feed (contains up to 100 events per page)
            # 2. Key search queries across subdomains (e.g. binliveco.kktix.cc)
            search_keywords = ["演唱會", "音樂祭", "巡迴", "livehouse", "live house", "流浪祭", "爛泥發芽", "Atarayo"]
            
            # Direct organizer feeds surface subdomain shows even when KKTIX's
            # global tag/search index is incomplete. Fetch them before broad
            # queries so the primary ticket page wins duplicate listings.
            feeds_to_scrape = [(feed, False) for feed in self.config.get('organizer_feeds', DEFAULT_ORGANIZER_FEEDS)]
            feeds_to_scrape.append(("https://kktix.com/events.atom?event_tag_ids_in=1", True))
            for kw in search_keywords:
                kw_encoded = urllib.parse.quote(kw)
                feeds_to_scrape.append(
                    (f"https://kktix.com/events.atom?search={kw_encoded}", False)
                )
        else:
            # Map HTML listing URL to Atom feed
            atom_url = url
            if ".atom" not in atom_url:
                if "/events?" in atom_url:
                    atom_url = atom_url.replace("/events?", "/events.atom?")
                elif "/events" in atom_url:
                    atom_url = atom_url.replace("/events", "/events.atom")
            feeds_to_scrape = [(atom_url, True)]

        all_events = []
        seen_urls = set()
        seen_shows = set()
        max_pages = self.config.get('max_pages', 3)
        ns = {'atom': 'http://www.w3.org/2005/Atom'}

        for base_feed_url, do_pagination in feeds_to_scrape:
            current_max = max_pages if do_pagination else 1
            for page in range(1, current_max + 1):
                if do_pagination and page > 1:
                    delim = '&' if '?' in base_feed_url else '?'
                    page_url = f"{base_feed_url}{delim}page={page}"
                else:
                    page_url = base_feed_url

                logger.info(f"Fetching KKTIX Atom feed: {page_url}...")
                try:
                    resp = self.session.get(page_url, timeout=self.timeout)
                    if resp.status_code != 200:
                        logger.warning(f"KKTIX Atom feed returned status {resp.status_code} for {page_url}")
                        break
                    root = ET.fromstring(resp.content)
                    entries = root.findall('atom:entry', ns)
                    if not entries:
                        break
                except Exception as ex:
                    logger.warning(f"Failed to fetch/parse KKTIX Atom feed {page_url}: {ex}")
                    break

                for entry in entries:
                    event_data = self.parse_atom_entry(entry, ns)
                    if not event_data:
                        continue

                    # Negative keyword filter (classical / lectures / kids)
                    name_check = str(event_data.get('name', '')).lower()
                    is_strict_classical = any(k in name_check for k in ['交響', '管樂', '弦樂', '國樂', '愛樂', '協奏曲', '獨奏', '古典'])
                    if is_strict_classical:
                        continue
                    ignore_keywords = ['音樂劇', '兒童', '合唱', '室內樂', '大師班', '親子', '芭蕾', '舞劇', '講座', '讀劇', '相聲', '脫口秀', '音樂家']
                    if any(k in name_check for k in ignore_keywords) and not 'live' in name_check and not '樂團' in name_check:
                        continue

                    # Dedup within this run
                    ticket_url = event_data['ticket_url']
                    if ticket_url in seen_urls:
                        continue
                    if event_data.get('date') and not today <= event_data['date'] <= max_date:
                        continue
                    # Atom published is the listing's publish date. Resolve the
                    # show date from its content or detail page before filtering.
                    detail = self._fetch_detail(ticket_url)
                    if detail:
                        event_data.update(detail)

                    if not event_data.get('date') or not today <= event_data['date'] <= max_date:
                        continue
                    event_data['activity_id'] = f"kktix_{clean_event_title(event_data['name'], preserve_year=False)}_{event_data['date']}"
                    show_key = (event_data['activity_id'], str(event_data.get('venue_name') or '').casefold())
                    if show_key in seen_shows:
                        continue
                    seen_urls.add(ticket_url)
                    seen_shows.add(show_key)

                    all_events.append(event_data)
                    time.sleep(0.05)

                if not do_pagination:
                    break

        logger.info(f"KKTIX Atom: Scraped {len(all_events)} events")
        return all_events

    def parse_atom_entry(self, entry, ns: Dict[str, str]) -> Optional[Dict]:
        """Parse an <atom:entry> element into an event dictionary"""
        try:
            title = entry.find('atom:title', ns).text or ''
            if _is_ticket_add_on(title):
                return None
            link_el = entry.find('atom:link', ns)
            event_url = link_el.attrib.get('href') if link_el is not None else ''
            content_el = entry.find('atom:content', ns)
            content = content_el.text if content_el is not None else ''
            summary_el = entry.find('atom:summary', ns)
            summary = summary_el.text if summary_el is not None else ''

            if not event_url:
                return None

            name = clean_event_title(title)
            if not name:
                name = title.strip()
            if not name:
                return None

            date_iso, start_time = _event_schedule(content)
            if not date_iso:
                date_iso, start_time = _event_schedule(summary)

            # Location & Venue Name from content
            location = "Unknown"
            venue_name = "Unknown"
            content_text = BeautifulSoup(content or summary, 'html.parser').get_text('\n')
            loc_match = re.search(r'地點：([^\n]+)', content_text)
            if loc_match:
                location = loc_match.group(1).strip()
                venue_name = location.split('/')[0].strip() if '/' in location else location

            # City detection
            city = "Unknown"
            for c in ['台北', '臺北', '新北', '桃園', '台中', '臺中', '台南', '臺南', '高雄', '宜蘭', '新竹', '嘉義', '花蓮', '台東', '臺東', '屏東', '基隆', '苗栗', '彰化', '南投', '雲林']:
                if c in location:
                    city = f"{c}市" if not c.endswith(('市', '縣')) else c
                    break

            activity_id = f"kktix_{clean_event_title(name, preserve_year=False)}_{date_iso}"

            return {
                "activity_id": activity_id,
                "name": name,
                "activity_type": "concert",
                "performers": [],
                "date": date_iso,
                "start_time": start_time,
                "location": venue_name if venue_name != "Unknown" else location,
                "venue_name": venue_name,
                "city": city,
                "price": None,
                "ticket_platform": "KKTIX",
                "ticket_url": event_url,
                "image_url": None,
                "ticket_sale_date": None,
            }
        except Exception as e:
            logger.debug(f"Error parsing Atom entry: {e}")
            return None

    def _fetch_detail(self, url: str) -> Dict:
        """Fetch detail page for venue, price, sale time, and poster image"""
        try:
            soup = None
            # Fast path: try requests first (0.2s, avoids Playwright overhead and timeouts)
            try:
                resp = self.session.get(url, timeout=10)
                if resp.status_code == 200 and len(resp.text) > 500:
                    soup = BeautifulSoup(resp.text, 'html.parser')
            except Exception as req_err:
                logger.debug(f"Direct request failed for {url}: {req_err}")

            # Fallback path: Playwright if requests failed
            if not soup:
                soup = self.fetch_with_selenium(url, wait_time=1)
                
            if not soup:
                return {}
            
            venue = "Unknown"
            sale_date = None
            price = None
            start_time = None
            event_date = None
            performers = []
            
            # 1. Best effort: Extract from JSON-LD structured data first!
            for script in soup.find_all('script', type='application/ld+json'):
                try:
                    ld_data = json.loads(script.string)
                    candidates = ld_data if isinstance(ld_data, list) else [ld_data]
                    candidates += [item for obj in candidates if isinstance(obj, dict) for item in obj.get('@graph', [])]
                    for item in candidates:
                        if not isinstance(item, dict) or 'Event' not in str(item.get('@type', '')):
                            continue
                        location = item.get('location')
                        if isinstance(location, dict) and location.get('name'):
                            venue = location['name']
                        start_date = str(item.get('startDate') or '')
                        event_date = parse_taiwan_date(start_date) or event_date
                        start_time = parse_time(start_date.split('T', 1)[1]) if 'T' in start_date else start_time
                except Exception:
                    pass

            # Fallback 1: Venue and Start Time Extraction via Table info
            if venue == "Unknown" or not start_time or not event_date:
                table_info = soup.find(class_='info')
                if table_info:
                    for row in table_info.find_all('tr'):
                        th = row.find('th')
                        td = row.find('td')
                        if th and td:
                            th_text = th.get_text(strip=True)
                            if "地點" in th_text and venue == "Unknown":
                                venue = td.get_text(' ', strip=True).split('(')[0].strip()
                            elif "時間" in th_text and not start_time and not any(label in th_text for label in ('售票', '販售', '報名', '啟售')):
                                time_text = td.get_text(strip=True)
                                time_match = re.search(r'(\d{2}:\d{2})', time_text)
                                if time_match:
                                    start_time = time_match.group(1)
                            if ("時間" in th_text or "日期" in th_text) and not any(label in th_text for label in ('售票', '販售', '報名', '啟售')):
                                event_date = event_date or parse_taiwan_date(td.get_text(' ', strip=True))

            if not event_date:
                event_date, page_time = _event_schedule(soup.get_text('\n'))
                start_time = start_time or page_time

            # 2. Sale time from tables
            tables = soup.find_all('table')
            for table in tables:
                headers = [th.get_text(strip=True) for th in table.find_all('th')]
                if any("販售時間" in h for h in headers) or any("報名時間" in h for h in headers):
                    target_header = next((h for h in headers if "販售時間" in h or "報名時間" in h), None)
                    if target_header:
                        idx = headers.index(target_header)
                        tbody = table.find('tbody')
                        if tbody:
                            for row in tbody.find_all('tr'):
                                cols = row.find_all('td')
                                if len(cols) > idx:
                                    sale_text = cols[idx].get_text(strip=True)
                                    if sale_text:
                                        clean_date = sale_text.split('~')[0].strip()
                                        clean_date = clean_date.split('(')[0].strip()
                                        if len(clean_date) > 5:
                                            sale_date = clean_date
                                            break
                    if sale_date:
                        break
            
            # Fallback to old "報名開始" logic
            if not sale_date:
                sale_tag = soup.find(string=lambda t: t and ("報名開始" in t or "報名時間" in t))
                if sale_tag:
                    row = sale_tag.find_parent('tr')
                    if row and row.find('td'):
                        sale_date = row.find('td').get_text(strip=True)

            # 3. Price Extraction
            tables = soup.find_all('table')
            for table in tables:
                headers = [th.get_text(strip=True) for th in table.find_all('th')]
                target_h = next((h for h in headers if "售價" in h or "票價" in h), None)
                if target_h:
                    idx = headers.index(target_h)
                    tbody = table.find('tbody')
                    if tbody:
                        rows = tbody.find_all('tr')
                        tier_prices = []
                        for row in rows:
                            row_text = row.get_text(strip=True)
                            # 排除愛心票、身心障礙、輪椅、陪同席等法定半價優惠票種，保留一般大眾票價
                            if any(k in row_text for k in ["愛心", "身障", "身心障礙", "輪椅", "陪同"]):
                                continue
                            cols = row.find_all('td')
                            if len(cols) > idx:
                                raw_p = cols[idx].get_text(strip=True)
                                if raw_p and len(raw_p) < 60:
                                    tier_prices.append(raw_p)
                        if tier_prices:
                            price = " / ".join(tier_prices)
                            break

            if not price:
                full_text = soup.get_text()
                free_keywords = ["此活動為免費", "本活動免費", "免費入場", "無需購票", "自由入場", "0元"]
                if any(k in full_text for k in free_keywords):
                    price = "0"
                else:
                    # 精準比對「票價」附近的金額，避免抓到 ATM 訂單上限 $30,000 等雜訊
                    price_line_match = re.search(r'(?:票價|售價|門票|票券)[^0-9\n]{0,25}((?:NT\$?|TWD\$?|\$)?\s*[\d,]+(?:\s*元)?)', full_text)
                    if price_line_match:
                        price = price_line_match.group(1).strip()
            
            # Extract high-res image from og:image
            og_img = soup.find('meta', property='og:image')
            detail_image = refine_image_url(og_img.get('content')) if og_img else None

            # 4. Performers Extraction from Description
            description_div = soup.find('div', class_='description')
            if description_div:
                desc_text = description_div.get_text(separator='\n')
                match = re.search(r'(?:演出者|卡司|Lineup|Cast|演出陣容|共演)[:：\s]+([^\n]+)', desc_text, re.IGNORECASE)
                if match:
                    raw_performers = match.group(1).replace('、', ',').replace('｜', ',').replace('|', ',').split(',')
                    performers = [p.strip() for p in raw_performers if p.strip()]

            res = {
                "venue_name": venue, 
                "ticket_sale_date": sale_date, 
                "price": price, 
                "image_url": detail_image,
                "start_time": start_time,
                "date": event_date,
                "performers": performers
            }
            # Only return keys that are not None or 'Unknown'
            return {k: v for k, v in res.items() if v is not None and v != "Unknown"}
        except Exception as e:
            logger.warning(f"Failed to fetch detail for {url}: {e}")
            return {}

    def scrape_events_html(self, url: str = None) -> List[Dict]:
        """Fallback method: scrape KKTIX events from HTML pages via Playwright"""
        if not url:
            today_dt = datetime.now()
            today_str = today_dt.strftime("%Y/%m/%d")
            max_date_str = (today_dt + timedelta(days=180)).strftime("%Y/%m/%d")
            start_at = urllib.parse.quote(today_str)
            end_at = urllib.parse.quote(max_date_str)

            main_url = (
                f"https://kktix.com/events?utf8=%E2%9C%93&search=&max_price=&min_price="
                f"&start_at={start_at}&end_at={end_at}&event_tag_ids_in=1"
            )
            search_keywords = ["演唱會", "音樂祭", "巡迴", "livehouse", "live house"]
            search_urls = []
            for kw in search_keywords:
                kw_encoded = urllib.parse.quote(kw)
                search_url = (
                    f"https://kktix.com/events?utf8=%E2%9C%93&search={kw_encoded}"
                    f"&start_at={start_at}&end_at={end_at}"
                )
                search_urls.append((search_url, False))

            urls_to_scrape = [(main_url, True)] + search_urls
        else:
            urls_to_scrape = [(url, True)]
            
        all_events = []
        max_pages = self.config.get('max_pages', 3)
        seen_urls = set()

        for target_url, do_pagination in urls_to_scrape:
            current_max = max_pages if do_pagination else 1
            base_url = target_url
            
            logger.info(f"Scraping KKTIX HTML: {target_url} (Pagination: {do_pagination})")

            for page in range(1, current_max + 1):
                if do_pagination and page > 1:
                    page_url = f"{base_url}&page={page}"
                else:
                    page_url = base_url
                
                logger.info(f"Fetching KKTIX HTML page {page}: {page_url}...")
                try:
                    soup = self.fetch_with_selenium(page_url, wait_time=3)
                except Exception as e:
                    logger.warning(f"Error fetching {page_url}: {e}")
                    soup = None

                if not soup:
                    break
                
                event_items = soup.select('ul.events > li')
                if not event_items:
                    logger.info(f"No more events found on page {page}")
                    break
                    
                page_events = []
                for item in event_items:
                    event_data = self.parse_event(item)
                    if event_data:
                        today_dt = datetime.now()
                        today = today_dt.strftime("%Y-%m-%d")
                        max_date = (today_dt + timedelta(days=180)).strftime("%Y-%m-%d")
                        if event_data.get('date'):
                            if event_data['date'] < today or event_data['date'] > max_date:
                                continue
                            
                        name_check = str(event_data.get('name', '')).lower()
                        is_strict_classical = any(k in name_check for k in ['交響', '管樂', '弦樂', '國樂', '愛樂', '協奏曲', '獨奏', '古典'])
                        if is_strict_classical:
                            continue
                        ignore_keywords = ['音樂劇', '兒童', '合唱', '室內樂', '大師班', '親子', '芭蕾', '舞劇', '講座', '音樂會', '讀劇', '相聲', '脫口秀', '音樂家']
                        if any(k in name_check for k in ignore_keywords) and not 'live' in name_check and not '樂團' in name_check:
                            continue

                        if event_data['ticket_url'] in seen_urls:
                            continue
                        seen_urls.add(event_data['ticket_url'])
                        
                        if event_data.get('ticket_url'):
                            detail = self._fetch_detail(event_data['ticket_url'])
                            if detail:
                                event_data.update(detail)
                        page_events.append(event_data)
                        time.sleep(0.5)
                
                all_events.extend(page_events)
                time.sleep(1)
                
                if not do_pagination:
                    break
            
        logger.info(f"KKTIX HTML: Scraped {len(all_events)} events")
        return all_events

    def parse_event(self, element) -> Optional[Dict]:
        """Parse an HTML event element (used by scrape_events_html)"""
        try:
            link_tag = element.find('a', class_='cover') or element.find('a')
            if not link_tag:
                return None
            
            event_url = link_tag.get('href')
            if event_url and not event_url.startswith('http'):
                event_url = f"https://kktix.com{event_url}"
                
            # Basic Info
            title_container = element.find(class_='event-title')
            raw_title = title_container.find('h2').get_text(strip=True) if title_container else "Unknown"
            name = clean_event_title(raw_title)
            
            # Time & Date (Format: 2025/11/11(二))
            time_tag = element.find(class_='date')
            raw_time = time_tag.get_text(strip=True) if time_tag else ""
            date_iso = parse_taiwan_date(raw_time)
            
            location = "Unknown" 
            city = "Unknown"
            
            img_tag = element.find('img')
            image_url = img_tag.get('src') if img_tag else None
            
            activity_id = f"kktix_{clean_event_title(name, preserve_year=False)}_{date_iso}"
            
            return {
                "activity_id": activity_id,
                "name": name,
                "activity_type": "concert",
                "performers": [],
                "date": date_iso,
                "start_time": None,
                "location": location,
                "city": city,
                "price": None,
                "ticket_platform": "KKTIX",
                "ticket_url": event_url,
                "image_url": image_url,
                "ticket_sale_date": None
            }
        except Exception as e:
            logger.error(f"Error parsing KKTIX HTML item: {e}")
            return None
