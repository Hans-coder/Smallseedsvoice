import unittest

from src.utils.pricing import extract_price_from_description, price_status
from scripts.build_web_data import format_price_range, get_region, normalize_venue


class TestPricing(unittest.TestCase):
    def test_missing_price_is_not_free(self):
        self.assertEqual(price_status(None, 'unknown'), 'unknown')
        self.assertEqual(price_status(''), 'unknown')
        self.assertEqual(price_status('票價待確認', False), 'unknown')

    def test_explicit_free_and_paid(self):
        self.assertEqual(price_status('票價：自由入場'), 'free')
        self.assertEqual(price_status('票價：免費'), 'free')
        self.assertEqual(price_status('票價：$2,100 / 身障席 $1,050'), 'paid')
        self.assertEqual(price_status('票價：免費入場，VIP 500元'), 'paid')
        self.assertEqual(price_status('Free Standing'), 'unknown')

    def test_streetvoice_description(self):
        description = '門票價格 / Ticket Price\nHK$880 (全場企位 Free Standing)'
        self.assertEqual(extract_price_from_description(description), 'HK$880 (全場企位 Free Standing)')
        self.assertEqual(price_status(extract_price_from_description(description)), 'paid')

    def test_unicode_price(self):
        price = extract_price_from_description('票價：單人單日票 $𝟭,𝟮𝟬𝟬 / 雙人票 $𝟯,𝟱𝟬𝟬')
        self.assertEqual(price_status(price), 'paid')

    def test_ntd_price_from_official_venue(self):
        price = 'NTD 6,280 / NTD 5,480 / NTD 4,680 / 身障席 NTD 2,340'
        self.assertEqual(price_status(price), 'paid')
        self.assertEqual(format_price_range(price), 'NT$ 4,680 - 6,280')

    def test_currency_and_bundle_are_not_misleading(self):
        self.assertEqual(format_price_range('HK$880 (全場企位)'), 'HK$ 880')
        self.assertEqual(format_price_range('單人預售票 $800 / 四人套票 $3,000 / 現場票 $1,000元'), 'NT$ 800 - 1,000')
        self.assertEqual(format_price_range('預售票 $1,500 / 現場票 $1,800 / 身心票 $750'), 'NT$ 1,500 - 1,800')

    def test_taiwan_city_spelling(self):
        self.assertEqual(get_region('臺北市'), '雙北與北部')
        self.assertEqual(get_region('臺中市'), '中部')

    def test_legacy_taichung_is_not_mapped_to_taipei(self):
        self.assertEqual(normalize_venue('Legacy Taichung  傳 音樂展演空間',
                                         '台中市西屯區安和路117號')['venue_display'],
                         'Legacy Taichung')
        self.assertEqual(normalize_venue('Legacy TERA', '台北市南港區')['venue_display'],
                         'Legacy TERA')


if __name__ == '__main__':
    unittest.main()
