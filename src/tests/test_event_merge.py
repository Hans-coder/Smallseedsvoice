import unittest

from src.utils.text_cleaners import is_same_event, merge_event_details


class TestEventMerge(unittest.TestCase):
    def test_entirely_bracketed_title_matches_plain_title(self):
        official = {'name': '【Damien Rice 25th Anniversary tour】',
                    'date': '2027-03-03', 'venue_name': 'Legacy TERA'}
        listing = {'name': 'Damien Rice 25th Anniversary tour',
                   'date': '2027-03-03', 'venue_name': 'Legacy TERA'}
        self.assertTrue(is_same_event(official, listing))

    def test_generic_streetvoice_title_merges_with_official_performer_title(self):
        listing = {'name': '【美秀集團《等無》巡迴 2026】台北一', 'date': '2026-12-19',
                   'venue_name': 'Legacy TERA', 'start_time': '20:00',
                   'performers': ['美秀集團'], 'ticket_url': 'https://streetvoice.com/gigs/1/'}
        official = {'name': '美秀集團《等無》巡迴 2026', 'date': '2026-12-19',
                    'venue_name': 'Legacy TERA', 'start_time': '20:00',
                    'ticket_url': 'https://www.indievox.com/activity/detail/26_iv04280c7',
                    'source_url': 'https://www.legacy.com.tw/article/page/great/3300',
                    'reliability': 'official'}
        self.assertTrue(is_same_event(listing, official))
        wrong_date = dict(official, date='2026-12-20')
        self.assertFalse(is_same_event(listing, wrong_date))
        wrong_venue = dict(official, venue_name='Legacy Taipei')
        self.assertFalse(is_same_event(listing, wrong_venue))
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['name'], official['name'])
        self.assertEqual(merged['performers'], ['美秀集團'])
        self.assertEqual(merged['ticket_url'], official['ticket_url'])

    def test_official_ticket_details_override_bad_listing(self):
        listing = {
            'venue_name': 'Legacy Taipei',
            'ticket_url': 'https://streetvoice.com/gigs/1/',
            'is_free': 'unknown',
            'city': 'Unknown',
        }
        official = {
            'venue_name': 'Legacy Taichung',
            'ticket_url': 'https://www.indievox.com/activity/detail/1',
            'price': '預售 800元 / 現場 900元',
            'start_time': '19:30',
            'city': '台中市',
        }
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['venue_name'], 'Legacy Taichung')
        self.assertEqual(merged['price'], official['price'])
        self.assertFalse(merged['is_free'])
        self.assertEqual(merged['start_time'], '19:30')
        self.assertEqual(merged['city'], '台中市')

    def test_generic_venue_does_not_replace_known_venue(self):
        listing = {'venue_name': 'The Wall Live House', 'ticket_url': 'https://streetvoice.com/gigs/1/'}
        official = {'venue_name': 'Live House', 'ticket_url': 'https://www.indievox.com/activity/detail/1'}
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['venue_name'], 'The Wall Live House')

    def test_official_venue_replaces_published_placeholder(self):
        listing = {'venue_name': '場地待確認', 'location': '場地待確認',
                   'ticket_url': 'https://www.indievox.com/activity/detail/1'}
        official = {'venue_name': 'Legacy Taichung', 'location': '台中市西屯區安和路117號',
                    'ticket_url': 'https://www.indievox.com/activity/detail/1'}
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['venue_name'], 'Legacy Taichung')

    def test_date_prefixed_listing_matches_official_event(self):
        official = {
            'name': '聲聲不息', 'date': '2026-12-20', 'venue_name': 'SOUND Live House',
        }
        listing = {
            'name': '12.20 聲聲不息', 'date': '2026-12-20', 'venue_name': 'Live House',
        }
        self.assertTrue(is_same_event(official, listing))
        listing['date'] = '2026-12-21'
        self.assertFalse(is_same_event(official, listing))

    def test_truncated_listing_matches_long_title_on_same_date(self):
        official = {
            'name': '《核子風暴NUCLEAR TEMPEST》-輻射馬卡龍 中北巡迴-台中場',
            'date': '2026-12-19', 'venue_name': 'SOUND Live House',
        }
        listing = {
            'name': '12.19 《核子風暴NUCLEAR TEMPEST》-輻射馬...',
            'date': '2026-12-19', 'venue_name': 'Live House',
        }
        self.assertTrue(is_same_event(official, listing))


if __name__ == '__main__':
    unittest.main()
