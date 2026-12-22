import unittest

from src.core.catalog.versions import version_is_newer


class VersionOrderTests(unittest.TestCase):
    def test_only_a_newer_offer_is_an_update(self) -> None:
        for offered, installed, expected in [
            ("20260201", "20251025", True),
            ("20251025", "20260201", False),
            ("20260201", "20260201", False),
            ("1.10", "1.9", True),
            ("1.9", "1.10", False),
            ("1.2a", "1.2", True),
            ("1.2", "1.2a", False),
            ("2.0", "1.99.9", True),
            ("v2", "V2", False),
            ("", "1", False),
            ("1", "", False),
            ("1", None, False),
            ("---", "1", True),
        ]:
            with self.subTest(offered=offered, installed=installed):
                self.assertEqual(version_is_newer(offered, installed), expected)
