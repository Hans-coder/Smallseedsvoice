"""Regression cases for event dates and multi-source discovery."""
import unittest
import json
import os
import tempfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from src.scraper.ticketing.indievox_scraper import IndievoxScraper, paginated_url
from src.scraper.ticketing.kktix_scraper import KktixScraper
from src.scraper.ticketing.ticketplus_scraper import TicketPlusScraper
from src.utils.date_parser import next_month_day, parse_taiwan_date
from src.utils.text_cleaners import clean_event_title
from scripts.build_web_data import build_data, clean_title, normalize_venue


class TestSourceCoverage(unittest.TestCase):
    def test_fully_bracketed_event_title_is_not_discarded(self):
        title = '【Damien Rice "O\' 25th Anniversary tour -Taipei】'
        self.assertEqual(clean_title(title), title)

    def test_listing_date_with_time_and_range(self):
        self.assertEqual(parse_taiwan_date('2026/12/20(日) 19:30'), '2026-12-20')
        self.assertEqual(parse_taiwan_date('2026.12.20－2026.12.21'), '2026-12-20')
        self.assertIsNone(parse_taiwan_date('12/20 19:30'))

    def test_yearless_streetvoice_date_rolls_over(self):
        self.assertEqual(next_month_day(1, 8, date(2026, 12, 18)), '2027-01-08')
        self.assertEqual(next_month_day(12, 20, date(2026, 12, 18)), '2026-12-20')

    def test_event_year_remains_visible_and_legacy_id_is_stable(self):
        title = 'SHADOWS x ENTH Presents. -EAZY- WINTER 2026'
        self.assertEqual(clean_event_title(title), title)
        self.assertEqual(clean_event_title(title, preserve_year=False),
                         'SHADOWS x ENTH Presents. -EAZY- WINTER')
        with open('web/data/events.json', encoding='utf-8') as f:
            matching = [event for event in json.load(f)['events'] if 'SHADOWS x ENTH' in event['title']]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]['title'], title)
        self.assertEqual(matching[0]['id'],
                         'indievox_SHADOWS x ENTH Presents. -EAZY- WINTER_2026-12-20')

    def test_kktix_atom_uses_show_date_not_publish_date(self):
        show_date = (datetime.now() + timedelta(days=2)).date().isoformat()
        old_publish_date = (datetime.now() - timedelta(days=300)).date().isoformat()
        xml = f'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>測試樂團 LIVE</title>
          <link href="https://example.kktix.cc/events/show" />
          <published>{old_publish_date}T10:00:00+08:00</published>
          <content type="html">活動時間：{show_date} 19:30</content>
        </entry></feed>'''
        scraper = KktixScraper({})
        scraper.session.get = Mock(return_value=Mock(status_code=200, content=xml.encode()))
        scraper._fetch_detail = Mock(return_value={})
        with patch('src.scraper.ticketing.kktix_scraper.time.sleep'):
            events = scraper.scrape_events_atom('https://kktix.com/events.atom?event_tag_ids_in=1')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['date'], show_date)
        self.assertEqual(events[0]['start_time'], '19:30')

    def test_kktix_atom_can_get_show_date_from_detail(self):
        show_date = (datetime.now() + timedelta(days=3)).date().isoformat()
        xml = '''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <title>另一場演出</title><link href="https://example.kktix.cc/events/another" />
          <published>2025-01-01T10:00:00+08:00</published>
        </entry></feed>'''
        scraper = KktixScraper({})
        scraper.session.get = Mock(return_value=Mock(status_code=200, content=xml.encode()))
        scraper._fetch_detail = Mock(return_value={'date': show_date, 'start_time': '20:00'})
        with patch('src.scraper.ticketing.kktix_scraper.time.sleep'):
            events = scraper.scrape_events_atom('https://kktix.com/events.atom?event_tag_ids_in=1')
        self.assertEqual(events[0]['date'], show_date)
        self.assertIn(show_date, events[0]['activity_id'])

    def test_kktix_detail_reads_structured_show_date(self):
        show_date = (datetime.now() + timedelta(days=3)).date().isoformat()
        html = ('<script type="application/ld+json">'
                '{"@type":"Event","startDate":"' + show_date + 'T20:00:00+08:00",'
                '"location":{"name":"Legacy Taichung"}}</script>' + ' ' * 501)
        scraper = KktixScraper({})
        scraper.session.get = Mock(return_value=Mock(status_code=200, text=html))
        detail = scraper._fetch_detail('https://example.kktix.cc/events/show')
        self.assertEqual(detail['date'], show_date)
        self.assertEqual(detail['start_time'], '20:00')

    def test_kktix_organizer_feed_keeps_main_show_not_vip_upgrade(self):
        show_date = (datetime.now() + timedelta(days=2)).date().isoformat()
        title = 'Atarayo ASIA TOUR 2026『夕立が去ったその後で』in TAIPEI'
        xml = f'''<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><title>【演唱會】{title}</title>
            <link href="https://binliveco.kktix.cc/events/sbgr01" />
            <content type="html">活動時間：{show_date} 19:00 地點：臺北流行音樂中心・表演廳</content></entry>
          <entry><title>【限量VIP Upgrade加購】{title}</title>
            <link href="https://binliveco.kktix.cc/events/sbgr02" />
            <content type="html">活動時間：{show_date} 19:00 地點：臺北流行音樂中心・表演廳</content></entry>
          <entry><title>{title}</title>
            <link href="https://binliveco.kktix.cc/events/kbrte" />
            <content type="html">活動時間：{show_date} 19:00 地點：臺北流行音樂中心・表演廳</content></entry>
        </feed>'''
        scraper = KktixScraper({'max_pages': 1})
        requests = []

        def feed_response(url, timeout=None):
            requests.append(url)
            body = xml if url == 'https://binliveco.kktix.cc/events.atom' else '<feed xmlns="http://www.w3.org/2005/Atom" />'
            return Mock(status_code=200, content=body.encode())

        scraper.session.get = Mock(side_effect=feed_response)
        scraper._fetch_detail = Mock(side_effect=lambda url: {
            'price': 'TWD$3,800 / TWD$2,600' if url.endswith('sbgr01') else 'TWD$1,200',
            'venue_name': '臺北流行音樂中心・表演廳',
        })
        with patch('src.scraper.ticketing.kktix_scraper.time.sleep'):
            events = scraper.scrape_events_atom()
        self.assertEqual(requests[0], 'https://binliveco.kktix.cc/events.atom')
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]['ticket_url'], 'https://binliveco.kktix.cc/events/sbgr01')
        self.assertIn('2,600', events[0]['price'])
        self.assertEqual(events[0]['start_time'], '19:00')

    def test_taipei_music_center_is_not_taipei_arena(self):
        venue = normalize_venue('臺北流行音樂中心・表演廳', '')
        self.assertEqual(venue['venue_id'], 'taipei_music_center')
        self.assertEqual(venue['venue_display'], '臺北流行音樂中心・表演廳')
        self.assertEqual(normalize_venue('台北小巨蛋', '')['venue_id'], 'taipei_arena')

    def test_indievox_pagination_and_duplicate_page(self):
        show_date = (datetime.now() + timedelta(days=2)).date().isoformat()
        html = f'''<div class="thumbnails activity">
          <a href="/activity/detail/example"><div class="multi_ellipsis">測試樂團 LIVE</div></a>
          <div class="date">{show_date}</div></div>'''
        scraper = IndievoxScraper({'indievox_max_pages': 3})
        scraper.fetch_with_selenium = Mock(side_effect=[BeautifulSoup(html, 'html.parser')] * 3)
        events = scraper.scrape_events(with_details=False)
        self.assertEqual(len(events), 1)
        self.assertEqual(scraper.fetch_with_selenium.call_args_list[1].args[0],
                         'https://www.indievox.com/activity?page=2')
        self.assertEqual(paginated_url('https://www.indievox.com/activity?sort=new', 2),
                         'https://www.indievox.com/activity?sort=new&page=2')

    def test_ticketplus_card_without_link_is_not_published(self):
        card = BeautifulSoup('<div class="v-card v-card--link">'
                             '<div class="v-card__title">測試演出</div></div>', 'html.parser')
        self.assertIsNone(TicketPlusScraper({}).parse_event(card))

    def test_web_build_records_published_source_counts(self):
        show_date = (datetime.now() + timedelta(days=2)).date().isoformat()
        with tempfile.TemporaryDirectory() as temp_dir:
            old_dir = os.getcwd()
            try:
                os.chdir(temp_dir)
                os.mkdir('data')
                with open('data/digest_raw.json', 'w', encoding='utf-8') as f:
                    json.dump([{'name': '測試樂團 LIVE', 'date': show_date,
                                'venue_name': 'Legacy Taichung', 'city': '台中市',
                                'ticket_url': 'https://example.com/show',
                                '_sources': ['streetvoice', 'indievox']}], f)
                with open('data/source_report.json', 'w', encoding='utf-8') as f:
                    json.dump({'scraped': {'streetvoice': 1, 'indievox': 1}}, f)
                build_data()
                with open('data/source_report.json', encoding='utf-8') as f:
                    report = json.load(f)
                self.assertEqual(report['published'], {'streetvoice': 1, 'indievox': 1})
                self.assertEqual(report['total_published'], 1)
            finally:
                os.chdir(old_dir)


if __name__ == '__main__':
    unittest.main()
