"""Legacy official programme parsing and discovery regressions."""
import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from src.scraper.discovery.legacy_scraper import LegacyScraper
from src.utils.pricing import price_status
from src.utils.text_cleaners import is_same_event, merge_event_details


def listing(name, date, url, venue='Legacy Taichung', address='臺中市西屯區安和路117號'):
    return f'''<table><tr><td class="program_search_title"><a href="{url}">{name}</a></td>
      <td>演出場地：{venue}</td><td>演出地址：{address}</td>
      <td>演出日期：{date}</td></tr></table>'''


DETAIL = '''<table>
<tr><td>演出日期：</td><td>2026/12/20(日)</td></tr>
<tr><td>演出場地：</td><td>Legacy Taichung</td></tr>
<tr><td>演出地址：</td><td>臺中市西屯區安和路117號</td></tr>
<tr><td>演出開始：</td><td>18:30</td></tr>
<tr><td>演出票價：</td><td>預售票 1500元 / 現場票 1700元 / 身障票 750元</td></tr>
<tr><td>網路購票：</td><td><a href="https://www.indievox.com/activity/detail/26_iv04243d9">購票</a></td></tr>
</table>'''


class TestLegacyScraper(unittest.TestCase):
    def test_official_listing_and_detail_include_verified_fields(self):
        scraper = LegacyScraper({})
        html = listing('SHADOWS x ENTH Presents. -EAZY- WINTER 2026',
                       '2026/12/20(日)', '/article/page/taichung/3309')
        event = scraper.parse_event(BeautifulSoup(html, 'html.parser').select_one('td.program_search_title'))
        scraper.fetch_page = Mock(return_value=BeautifulSoup(DETAIL, 'html.parser'))
        event.update(scraper._fetch_detail(event['ticket_url']))
        self.assertEqual(event['date'], '2026-12-20')
        self.assertEqual(event['start_time'], '18:30')
        self.assertEqual(event['city'], '台中市')
        self.assertEqual(event['ticket_platform'], 'Indievox')
        self.assertEqual(event['ticket_url'], 'https://www.indievox.com/activity/detail/26_iv04243d9')
        self.assertEqual(event['source_url'], 'https://www.legacy.com.tw/article/page/taichung/3309')
        self.assertEqual(price_status(event['price']), 'paid')

    def test_missing_detail_keeps_known_date_and_unknown_price(self):
        scraper = LegacyScraper({})
        event = scraper.parse_event(BeautifulSoup(
            listing('測試樂團 LIVE', '2026/12/20', '/article/page/taichung/9000'),
            'html.parser').select_one('td.program_search_title'))
        scraper.fetch_page = Mock(return_value=None)
        self.assertEqual(scraper._fetch_detail(event['ticket_url']), {})
        self.assertEqual(event['date'], '2026-12-20')
        self.assertEqual(price_status(event['price']), 'unknown')

    def test_invalid_purchase_href_falls_back_to_official_article(self):
        scraper = LegacyScraper({})
        detail = DETAIL.replace(
            'https://www.indievox.com/activity/detail/26_iv04243d9',
            '回聲樂團 Echo of Your Soul 靈魂的回聲 台中歲末場')
        scraper.fetch_page = Mock(return_value=BeautifulSoup(detail, 'html.parser'))
        url = 'https://www.legacy.com.tw/article/page/taichung/3291'
        self.assertEqual(scraper._fetch_detail(url)['ticket_url'], url)

    def test_scrape_filters_old_and_non_music_listings(self):
        scraper = LegacyScraper({'legacy_max_pages_per_month': 2})
        html = ''.join([
            listing('測試樂團 LIVE', '2026/12/20', '/article/page/taichung/9000'),
            listing('喜劇脫口秀', '2026/12/21', '/article/page/taichung/9001'),
            listing('過往活動', '2026/12/01', '/article/page/taichung/9002'),
        ])
        scraper.fetch_page = Mock(side_effect=lambda url: BeautifulSoup(
            DETAIL if '/article/' in url else html, 'html.parser'))
        with patch('src.scraper.discovery.legacy_scraper.datetime') as clock, \
             patch('src.scraper.discovery.legacy_scraper.months_in_range', return_value=[(2026, 12)]):
            clock.now.return_value = datetime(2026, 12, 18)
            events = scraper.scrape_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(scraper.stats['outside_window'], 1)
        self.assertEqual(scraper.stats['non_music'], 1)
        self.assertEqual(scraper.stats['pages'], 1)
        self.assertEqual(events[0]['activity_id'], 'legacy_9000_2026-12-20')

    def test_official_details_merge_into_existing_card(self):
        existing = {
            'name': 'SHADOWS x ENTH Presents. -EAZY- WINTER 2026',
            'date': '2026-12-20', 'venue_name': 'Legacy Taichung',
            'ticket_url': 'https://www.indievox.com/activity/detail/26_iv04243d9',
            'price': None, 'start_time': None,
        }
        official = {
            'name': existing['name'], 'date': existing['date'],
            'venue_name': existing['venue_name'],
            'ticket_url': existing['ticket_url'], 'price': '預售票 1500元',
            'start_time': '18:30',
        }
        self.assertTrue(is_same_event(existing, official))
        merged = merge_event_details(existing, official)
        self.assertEqual(price_status(merged['price']), 'paid')
        self.assertEqual(merged['start_time'], '18:30')


if __name__ == '__main__':
    unittest.main()
