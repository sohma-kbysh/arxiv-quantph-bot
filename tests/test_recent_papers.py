from datetime import datetime, timezone
import unittest

from scripts.export_recent_papers import recent_papers


class RecentPapersTests(unittest.TestCase):
    def test_selects_by_discord_post_time_and_deduplicates_versions(self):
        now = datetime(2026, 12, 8, 0, tzinfo=timezone.utc)
        common = {
            "title": "A paper",
            "authors": "Alice Example, Bob Example and Carla Example",
            "abstract_en": "The original abstract",
        }
        rows = [
            {**common, "id": "2612.00001v1", "posted_at": "2026-12-05T00:00:00Z",
             "published_at": "2026-12-01T12:00:00Z", "genre_id": "crypto"},
            {**common, "id": "2612.00001v2", "posted_at": "2026-12-07T23:00:00Z",
             "genre_ids": ["complexity"], "target_genre_ids": ["qec"]},
            {**common, "id": "2612.00002", "posted_at": "2026-12-08T00:00:00Z"},
            {**common, "id": "2612.00003", "posted_at": "2026-12-04T23:59:59Z"},
            {**common, "id": "2612.00004", "posted_at": "2026-12-08T00:00:01Z"},
            {**common, "id": "2612.00005", "posted_at": "invalid"},
        ]

        papers = recent_papers(rows, now)

        self.assertEqual([paper["arxiv_id"] for paper in papers],
                         ["2612.00002", "2612.00001"])
        self.assertIsNone(papers[0]["published_at"])
        self.assertEqual(papers[1], {
            "arxiv_id": "2612.00001",
            "title": "A paper",
            "authors": ["Alice Example", "Bob Example", "Carla Example"],
            "published_at": "2026-12-01T12:00:00Z",
            "abstract": "The original abstract",
            "genre_ids": ["complexity", "crypto"],
        })
