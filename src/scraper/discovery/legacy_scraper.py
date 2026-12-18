"""Legacy's own programme listing, independent of ticketing aggregators."""
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

from src.scraper.base_scraper import BaseScraper
from src.utils.date_parser import parse_taiwan_date, parse_time
from src.utils.event_details import extract_city
from src.utils.logger import setup_logger


logger = setup_logger(__name__)
BASE_URL = 'https://www.legacy.com.tw/page/programlist/'
NON_MUSIC = ('音樂劇', '舞台劇', '兒童劇', '脫口秀', '講座', '戲劇',
             '粉絲見面會', 'fan meeting', 'musical', 'talk show', 'comedy')


def months_in_range(start, end):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        month += 1
        if month == 13:
            year, month = year + 1, 1


class LegacyScraper(BaseScraper):
    """Read public Legacy Taipei, Taichung, mini and TERA programmes."""

    def scrape_events(self, url: str = BASE_URL) -> List[Dict]:
        today = datetime.now(ZoneInfo('Asia/Taipei')).date()
        end = today + timedelta(days=180)
        events = []
        seen_urls = set()
        self.stats = {'pages': 0, 'candidates': 0, 'outside_window': 0,
                      'non_music': 0, 'missing_detail': 0}
        max_pages = self.config.get('legacy_max_pages_per_month', 8)

        for year, month in months_in_range(today, end):
            for page in range(max_pages):
                query = f'?year={year}&month={month}&area_id=&per_page={page * 10}'
                soup = self.fetch_page(url + query)
                if not soup:
                    logger.warning('Legacy: listing unavailable for %s-%02d page %s', year, month, page + 1)
                    break
                self.stats['pages'] += 1
                cells = soup.select('td.program_search_title')
                if not cells:
                    break

                new_on_page = 0
                for cell in cells:
                    event = self.parse_event(cell)
                    if not event or event['ticket_url'] in seen_urls:
                        continue
                    new_on_page += 1
                    seen_urls.add(event['ticket_url'])
                    self.stats['candidates'] += 1
                    if not event.get('date') or not today.isoformat() <= event['date'] <= end.isoformat():
                        self.stats['outside_window'] += 1
                        continue
                    if any(term in event['name'].lower() for term in NON_MUSIC):
                        self.stats['non_music'] += 1
                        continue

                    detail = self._fetch_detail(event['ticket_url'])
                    if detail:
                        event.update({key: value for key, value in detail.items() if value})
                    else:
                        self.stats['missing_detail'] += 1
                    if event.get('date') and today.isoformat() <= event['date'] <= end.isoformat():
                        # The ticketing partner can change; the official article URL is stable.
                        event['activity_id'] = self._event_id(event['source_url'], event['date'])
                        events.append(event)

                if not new_on_page or len(cells) < 10:
                    break
            else:
                logger.warning('Legacy: reached %s-page limit for %s-%02d', max_pages, year, month)

        logger.info('Legacy: %s events from %s candidate listings across %s pages',
                    len(events), self.stats['candidates'], self.stats['pages'])
        return events

    @staticmethod
    def _event_id(url: str, date: str) -> str:
        article_id = urlparse(url).path.rstrip('/').rsplit('/', 1)[-1]
        return f'legacy_{article_id}_{date}'

    def parse_event(self, element) -> Optional[Dict]:
        link = element.find('a', href=True)
        table = element.find_parent('table')
        if not link or not table:
            return None
        name = link.get_text(' ', strip=True)
        event_url = urljoin('https://www.legacy.com.tw/', link['href'])
        if not name or urlparse(event_url).netloc != 'www.legacy.com.tw':
            return None
        fields = {}
        for cell in table.select('td'):
            text = cell.get_text(' ', strip=True)
            if '：' in text:
                label, value = text.split('：', 1)
                fields[label.strip()] = value.strip()
        date = parse_taiwan_date(fields.get('演出日期', ''))
        image = table.select_one('img.program_search_pic')
        image_url = urljoin('https://www.legacy.com.tw/', image['src']) if image and image.get('src') else None
        address = fields.get('演出地址', '')
        venue = fields.get('演出場地', '')
        return {
            'activity_id': self._event_id(event_url, date or ''),
            'name': name,
            'date': date,
            'start_time': None,
            'venue_name': venue,
            'location': address or venue,
            'city': extract_city(address) or 'Unknown',
            'price': None,
            'performers': [],
            'ticket_platform': 'Legacy',
            'ticket_url': event_url,
            'source_url': event_url,
            'image_url': image_url,
            'reliability': 'official',
        }

    def _fetch_detail(self, url: str) -> Dict:
        soup = self.fetch_page(url)
        if not soup:
            return {}
        fields = {}
        for row in soup.select('tr'):
            cells = row.find_all('td', recursive=False)
            if len(cells) < 2:
                continue
            label = cells[0].get_text(' ', strip=True).rstrip('：: ')
            if label in {'演出日期', '演出場地', '演出地址', '演出開始', '演出票價', '網路購票'}:
                fields[label] = cells[1]

        if not fields:
            return {}

        value = lambda label: fields[label].get_text(' ', strip=True) if label in fields else ''
        date = parse_taiwan_date(value('演出日期'))
        start_time = parse_time(value('演出開始'))
        venue = value('演出場地')
        address = value('演出地址')
        price = value('演出票價')
        purchase_link = fields.get('網路購票')
        link = purchase_link.find('a', href=True) if purchase_link else None
        href = link['href'].strip() if link else ''
        # Some official pages put display text in href. Keep the verified
        # article link rather than publishing a broken purchase URL.
        ticket_url = urljoin(url, href).strip() if href.startswith(('http://', 'https://', '/')) else url
        host = urlparse(ticket_url).netloc.lower()
        platform = ('Indievox' if 'indievox.com' in host else
                    'KKTIX' if 'kktix' in host else
                    'tixCraft' if 'tixcraft.com' in host else
                    'Ticket Plus' if 'ticketplus.com' in host else
                    'Legacy' if 'legacy.com.tw' in host else '官方售票')
        return {
            'date': date,
            'start_time': start_time,
            'venue_name': venue,
            'location': address or venue,
            'city': extract_city(address),
            'price': price,
            'ticket_url': ticket_url,
            'ticket_platform': platform,
        }
