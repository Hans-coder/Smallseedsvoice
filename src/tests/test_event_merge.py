import unittest

from src.utils.text_cleaners import merge_event_details


class TestEventMerge(unittest.TestCase):
    def test_official_ticket_details_override_bad_listing(self):
        listing = {
            'venue_name': 'Legacy Taipei',
            'ticket_url': 'https://streetvoice.com/gigs/1/',
            'is_free': 'unknown',
        }
        official = {
            'venue_name': 'Legacy Taichung',
            'ticket_url': 'https://www.indievox.com/activity/detail/1',
            'price': '預售 800元 / 現場 900元',
        }
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['venue_name'], 'Legacy Taichung')
        self.assertEqual(merged['price'], official['price'])
        self.assertFalse(merged['is_free'])

    def test_generic_venue_does_not_replace_known_venue(self):
        listing = {'venue_name': 'The Wall Live House', 'ticket_url': 'https://streetvoice.com/gigs/1/'}
        official = {'venue_name': 'Live House', 'ticket_url': 'https://www.indievox.com/activity/detail/1'}
        merged = merge_event_details(listing, official)
        self.assertEqual(merged['venue_name'], 'The Wall Live House')


if __name__ == '__main__':
    unittest.main()
