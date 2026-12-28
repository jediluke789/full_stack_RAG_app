import unittest
from unittest.mock import MagicMock, patch
from ingest import chunk_text, extract_text_from_csv, extract_text_from_pdf, extract_text_from_url, extract_text_from_image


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

    def test_chunk_text_exact_boundary(self):
        exact = "a" * 800
        self.assertEqual(len(chunk_text(exact)), 1)

    def test_chunk_text_overlap_preserves_context(self):
        # 1000 distinct-looking chars so we can verify the tail of chunk 0 matches the start of chunk 1
        text = "".join(str(i % 10) for i in range(1000))
        chunks = chunk_text(text, chunk_size=800, overlap=150)

        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0][-150:], chunks[1][:150])

    def test_extract_text_from_csv_formats_headers(self):
        raw_csv = b"Product,Price,Stock\nStanding Desk,$499,14\nLamp,$49,30\n"
        result = extract_text_from_csv(raw_csv)

        self.assertIn("Row 1:", result)
        self.assertIn("Product: Standing Desk", result)
        self.assertIn("Price: $499", result)
        self.assertIn("Stock: 14", result)

    def test_extract_text_from_csv_headers_only(self):
        raw_csv = b"Name,Email,Role\n"
        result = extract_text_from_csv(raw_csv)
        self.assertEqual(result.strip(), "")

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

    @patch("ingest.httpx.Client")
    def test_extract_text_from_url_strips_boilerplate(self, mock_client_cls):
        fake_html = """
        <html>
          <head><title>Sample Docs</title><style>body { color: red; }</style></head>
          <body>
            <nav>Home | About</nav>
            <script>console.log("ignore me");</script>
            <main><p>Vector search uses embeddings.</p></main>
            <footer>Copyright 2026</footer>
          </body>
        </html>
        """
        mock_response = MagicMock()
        mock_response.text = fake_html
        mock_response.raise_for_status.return_value = None

        mock_client = MagicMock()
        mock_client.get.return_value = mock_response
        mock_client_cls.return_value.__enter__.return_value = mock_client

        title, clean_text = extract_text_from_url("https://example.com/docs")

        self.assertEqual(title, "Sample Docs")
        self.assertIn("Vector search uses embeddings.", clean_text)
        self.assertNotIn("console.log", clean_text)
        self.assertNotIn("Home | About", clean_text)
        self.assertNotIn("Copyright 2026", clean_text)

    @patch("ingest.gemini_client.models.generate_content")
    def test_extract_text_from_image_returns_stripped_text(self, mock_generate):
        mock_generate.return_value = MagicMock(text="  Invoice #INV-2048  \n")
        result = extract_text_from_image(b"fake-image-bytes", "image/png")

        self.assertEqual(result, "Invoice #INV-2048")
        mock_generate.assert_called_once()

    def test_extract_text_from_pdf_invalid_bytes_raises(self):
        with self.assertRaises(Exception):
            extract_text_from_pdf(b"not a real pdf")

    @patch("ingest.PdfReader")
    def test_extract_text_from_pdf_joins_pages(self, mock_pdf_reader):
        page_1 = MagicMock()
        page_1.extract_text.return_value = "Page one content."
        page_2 = MagicMock()
        page_2.extract_text.return_value = ""  # Simulate a blank or image-only page
        page_3 = MagicMock()
        page_3.extract_text.return_value = "Page three content."

        mock_pdf_reader.return_value.pages = [page_1, page_2, page_3]

        result = extract_text_from_pdf(b"%PDF-fake-bytes")

        self.assertIn("Page one content.", result)
        self.assertIn("Page three content.", result)
        mock_pdf_reader.assert_called_once()

if __name__ == "__main__":
    unittest.main()