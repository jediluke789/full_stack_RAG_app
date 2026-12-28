import unittest
from ingest import chunk_text, extract_text_from_csv, extract_text_from_pdf


class TestIngestHelpers(unittest.TestCase):
    def test_chunk_text_empty_and_whitespace(self):
        self.assertEqual(chunk_text(""), [])
        self.assertEqual(chunk_text("   \n\t  "), [])

    def test_chunk_text_splits_long_input(self):
        long_text = "word " * 400
        chunks = chunk_text(long_text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk.strip() for chunk in chunks))

    def test_correct_num_chunks(self):
        text_1 = "a" * 799
        self.assertEqual(len(chunk_text(text_1)), 1)

        text_2 = "a" * 801
        self.assertEqual(len(chunk_text(text_2)), 2)

        # With chunk_size=800 and overlap=150 (step=650):
        # 2 chunks cover up to 800 + 650 = 1450 chars, so 1456 chars needs 3 chunks.
        text_3 = "a" * 1456
        self.assertEqual(len(chunk_text(text_3)), 3)

    def test_extract_text_from_csv_formats_headers(self):
        raw_csv = b"Product,Price,Stock\nStanding Desk,$499,14\nLamp,$49,30\n"
        result = extract_text_from_csv(raw_csv)

        self.assertIn("Row 1:", result)
        self.assertIn("Product: Standing Desk", result)
        self.assertIn("Price: $499", result)
        self.assertIn("Stock: 14", result)

    def test_extract_text_from_csv_strips_utf8_bom(self):
        # Excel often prepends a UTF-8 BOM (\xef\xbb\xbf) to exported CSVs
        raw_csv = b"\xef\xbb\xbfName,Role\nAlice,Engineer\n"
        result = extract_text_from_csv(raw_csv)

        self.assertNotIn("\ufeff", result)
        self.assertIn("Name: Alice | Role: Engineer", result)

    def test_keywords_extracted_from_txt_files(self):
        words = "The weather today is 55 degrees farenheight. I am 6 feet tall."
        result = chunk_text(words)
        self.assertTrue(any("55" in chunk for chunk in result))
        self.assertTrue(any("6 feet" in chunk for chunk in result))

if __name__ == "__main__":
    unittest.main()