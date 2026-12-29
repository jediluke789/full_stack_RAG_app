import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from api import app, get_current_user_id


class TestApiEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    # --- Auth protection tests (no dependency override) ---
    def test_ask_requires_auth(self):
        response = self.client.post("/ask", json={"question": "Hello?"})
        self.assertEqual(response.status_code, 401)

    def test_list_documents_requires_auth(self):
        response = self.client.get("/documents")
        self.assertEqual(response.status_code, 401)

    # --- Input validation tests ---
    def test_upload_rejects_unsupported_extension(self):
        app.dependency_overrides[get_current_user_id] = lambda: 1
        response = self.client.post(
            "/upload",
            files={"file": ("malware.exe", b"binary data", "application/octet-stream")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported file type", response.json()["detail"])

    def test_upload_url_rejects_invalid_scheme(self):
        app.dependency_overrides[get_current_user_id] = lambda: 1
        response = self.client.post("/upload-url", json={"url": "ftp://example.com"})
        self.assertEqual(response.status_code, 400)

    # --- Multi-tenant isolation tests (mocked DB) ---
    @patch("api.psycopg.connect")
    def test_get_document_returns_404_when_not_owned(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 2

        # Simulate Postgres finding no row matching both doc_id and user_id
        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        response = self.client.get("/documents/999")
        self.assertEqual(response.status_code, 404)

    @patch("api.psycopg.connect")
    def test_delete_document_returns_404_when_not_owned(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 2

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        response = self.client.delete("/documents/999")
        self.assertEqual(response.status_code, 404)

    def test_mutating_endpoints_require_auth(self):
        self.assertEqual(self.client.delete("/documents/1").status_code, 401)
        self.assertEqual(
            self.client.post("/upload-url", json={"url": "https://example.com"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/upload",
                files={"file": ("notes.txt", b"hello", "text/plain")},
            ).status_code,
            401,
        )

    @patch("api.psycopg.connect")
    def test_get_document_scopes_query_to_user(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 42

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        self.client.get("/documents/7")

        sql, params = mock_conn.execute.call_args[0]
        self.assertIn("user_id", sql.lower())
        self.assertIn(42, params)

    @patch("api.answer_question_from_db")
    def test_ask_returns_stripped_answer_for_current_user(self, mock_answer_fn):
        app.dependency_overrides[get_current_user_id] = lambda: 42
        mock_answer_fn.return_value = {
            "answer": "  Paris is the capital of France.  \n",
            "sources": [{"title": "geography_notes.txt"}],
        }

        response = self.client.post("/ask", json={"question": "What is the capital of France?"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "answer": "Paris is the capital of France.",
                "sources": [{"title": "geography_notes.txt"}],
            },
        )
        mock_answer_fn.assert_called_once_with(
            "What is the capital of France?",
            user_id=42,
        )


if __name__ == "__main__":
    unittest.main()