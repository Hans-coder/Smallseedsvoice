import unittest

from scripts.audit_event_data import audit_events


class TestAuditEventData(unittest.TestCase):
    def test_missing_details_create_review_queue_without_blocking_publish(self):
        event = {
            'id': 'one', 'title': '測試活動', 'date': '2026-12-19', 'time': '',
            'venue': '場地待確認', 'city': '地點待確認', 'price': '售票',
            'price_status': 'paid', 'is_free': False, 'ticket_url': 'https://example.com/one',
        }
        report = audit_events([event])
        self.assertEqual(report['critical_count'], 0)
        self.assertEqual(report['issue_counts']['缺演出時間'], 1)
        self.assertEqual(report['issue_counts']['缺場館'], 1)
        self.assertEqual(report['issue_counts']['缺城市'], 1)
        self.assertEqual(report['issue_counts']['缺數字票價'], 1)

    def test_false_free_label_and_duplicate_id_block_publish(self):
        event = {
            'id': 'one', 'title': '測試活動', 'date': '2026-12-19', 'time': '19:30',
            'venue': 'Revolver', 'city': '台北市', 'price': '免費',
            'price_status': 'paid', 'is_free': True, 'ticket_url': 'https://example.com/one',
        }
        report = audit_events([event, event])
        self.assertGreaterEqual(report['critical_count'], 2)
        self.assertEqual(report['issue_counts']['重複或缺少活動 ID'], 1)
        self.assertEqual(report['issue_counts']['免費標示矛盾'], 2)


if __name__ == '__main__':
    unittest.main()
