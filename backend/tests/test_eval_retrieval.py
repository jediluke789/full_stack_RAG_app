import os
import unittest
from unittest.mock import patch

# Provide a dummy DATABASE_URL so importing eval_retrieval doesn't fail in CI/offline runs
with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test:test@localhost:5432/test"}):
    from eval_retrieval import compute_metrics, find_hit_rank


class TestEvalRetrieval(unittest.TestCase):
    def setUp(self):
        self.sample_rows = [
            ("inventory.csv", "Row 2: SKU: NL-102 | Product Name: Ergonomic Standing Desk | Price: 549.00", 0.12),
            ("byte_bistro_handbook.txt", "The store alarm code is 4417.", 0.25),
            ("cascade_invoice.jpg", "Invoice #INV-2048 Bill To: Horizon Design Studio Total Due: $216.00", 0.31),
        ]

    def test_find_hit_rank_matches_title_and_keyword(self):
        rank = find_hit_rank(self.sample_rows, expected_title="bistro", expected_keyword="4417")
        self.assertEqual(rank, 2)

    def test_find_hit_rank_is_case_insensitive(self):
        rank = find_hit_rank(self.sample_rows, expected_title="INVOICE", expected_keyword="inv-2048")
        self.assertEqual(rank, 3)

    def test_find_hit_rank_returns_none_when_keyword_missing(self):
        rank = find_hit_rank(self.sample_rows, expected_title="bistro", expected_keyword="9999")
        self.assertIsNone(rank)

    def test_find_hit_rank_ignores_keyword_when_empty(self):
        rank = find_hit_rank(self.sample_rows, expected_title="inventory")
        self.assertEqual(rank, 1)

    def test_compute_metrics_calculates_hit_rate_and_mrr(self):
        # Ranks: hit@1 (1.0), hit@2 (0.5), miss (0.0), hit@4 (0.25)
        metrics = compute_metrics([1, 2, None, 4])
        self.assertEqual(metrics["total"], 4)
        self.assertEqual(metrics["hits"], 3)
        self.assertAlmostEqual(metrics["hit_rate"], 75.0)
        self.assertAlmostEqual(metrics["mrr"], (1.0 + 0.5 + 0.0 + 0.25) / 4)

    def test_compute_metrics_handles_empty_input(self):
        metrics = compute_metrics([])
        self.assertEqual(metrics, {"total": 0, "hits": 0, "hit_rate": 0.0, "mrr": 0.0})


if __name__ == "__main__":
    unittest.main()