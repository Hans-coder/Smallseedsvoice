import unittest

from scripts.build_web_data import clean_title, normalize_venue
from src.utils.event_details import (
    extract_city,
    extract_city_from_description,
    extract_start_time,
    extract_venue,
)
from src.utils.pricing import extract_price_from_description


class TestEventDetails(unittest.TestCase):
    def test_streetvoice_description_uses_local_showtime_not_schema_offset(self):
        description = (
            '演出時間：2026/12/18 (五) 20:00\n'
            '演出地點：Legacy TERA (台北市南港區市民大道八段99號)\n'
            '票價：$2,100'
        )
        self.assertEqual(extract_start_time(description), '20:00')
        self.assertEqual(extract_venue(description), 'Legacy TERA')
        self.assertEqual(extract_city_from_description(description), '台北市')

    def test_indievox_showtime_wins_over_doors_and_sale_time(self):
        description = (
            '售票時間：2026/11/14 12:00 開始販售\n'
            '時間Time: 入場DOORS 2000/ 開演START 2030\n'
            'Tickets: 預售ADV 400/ 現場DOOR 500'
        )
        self.assertEqual(extract_start_time(description), '20:30')
        self.assertEqual(extract_price_from_description(description), 'Tickets: 預售ADV 400/ 現場DOOR 500')

    def test_indievox_split_description_and_address(self):
        description = (
            '演出日期及時間：2026/12/26 (六) 19:30\n'
            '演出地點：PIPE Live Music(臺北市中正區思源街1號)\n'
            '票價：預售票 800元 / 雙人預售票 1400元 / 現場票 900元'
        )
        self.assertEqual(extract_start_time(description), '19:30')
        self.assertEqual(extract_venue(description), 'PIPE Live Music')
        self.assertEqual(extract_city_from_description(description), '台北市')

    def test_do_not_infer_city_or_venue_without_evidence(self):
        self.assertEqual(extract_city('台北場'), '')
        self.assertEqual(extract_start_time('售票時間：2026/11/14 12:00'), '')
        self.assertEqual(normalize_venue('Live House', 'Live House')['venue_display'], '場地待確認')
        self.assertEqual(clean_title('12.20 (Sun.) 聲聲不息'), '聲聲不息')


if __name__ == '__main__':
    unittest.main()
