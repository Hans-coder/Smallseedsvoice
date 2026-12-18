import json
import unittest
from pathlib import Path

from src import __version__


ROOT = Path(__file__).resolve().parents[2]


class TestVersion(unittest.TestCase):
    def test_public_version_matches_package_and_is_displayed(self):
        version = json.loads((ROOT / 'web/version.json').read_text(encoding='utf-8'))['version']
        self.assertRegex(version, r'^\d+\.\d+\.\d+-preview\.\d+$')
        self.assertEqual(version, __version__)

        for page in ('index.html', 'admin.html'):
            with self.subTest(page=page):
                markup = (ROOT / 'web' / page).read_text(encoding='utf-8')
                self.assertIn('src="version.js"', markup)
                self.assertIn('data-app-version', markup)


if __name__ == '__main__':
    unittest.main()
