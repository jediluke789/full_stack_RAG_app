import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from google.genai.errors import APIError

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

    @patch("api.psycopg.connect")
    @patch("api.answer_question_from_db")
    def test_ask_returns_stripped_answer_for_current_user(self, mock_answer_fn, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 42

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = (10,)  # new conversation_id
        mock_connect.return_value.__enter__.return_value = mock_conn

        mock_answer_fn.return_value = {
            "answer": "  Paris is the capital of France.  \n",
            "sources": [{"title": "geography_notes.txt"}],
        }

        response = self.client.post("/ask", json={"question": "What is the capital of France?"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "conversation_id": 10,
                "answer": "Paris is the capital of France.",
                "sources": [{"title": "geography_notes.txt"}],
            },
        )
        mock_answer_fn.assert_called_once_with(
            "What is the capital of France?",
            user_id=42,
            history=[],
        )

    # --- Conversation auth & isolation tests ---
    def test_conversations_endpoints_require_auth(self):
        self.assertEqual(self.client.get("/conversations").status_code, 401)
        self.assertEqual(self.client.get("/conversations/1/messages").status_code, 401)
        self.assertEqual(self.client.delete("/conversations/1").status_code, 401)

    @patch("api.psycopg.connect")
    def test_get_conversation_messages_returns_404_when_not_owned(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 2

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        response = self.client.get("/conversations/999/messages")
        self.assertEqual(response.status_code, 404)

    @patch("api.psycopg.connect")
    def test_delete_conversation_returns_404_when_not_owned(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 2

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        response = self.client.delete("/conversations/999")
        self.assertEqual(response.status_code, 404)

    @patch("api.psycopg.connect")
    def test_ask_with_unowned_conversation_returns_404(self, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 2

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = None
        mock_connect.return_value.__enter__.return_value = mock_conn

        response = self.client.post(
            "/ask",
            json={"question": "Follow up?", "conversation_id": 999},
        )
        self.assertEqual(response.status_code, 404)

    def test_upload_rejects_oversized_file(self):
        app.dependency_overrides[get_current_user_id] = lambda: 1
        oversized = b"a" * (10 * 1024 * 1024 + 1)
        response = self.client.post(
            "/upload",
            files={"file": ("big.txt", oversized, "text/plain")},
        )
        self.assertEqual(response.status_code, 413)

    @patch("api.psycopg.connect")
    @patch("api.answer_question_from_db")
    def test_ask_returns_503_when_gemini_unavailable(self, mock_answer_fn, mock_connect):
        app.dependency_overrides[get_current_user_id] = lambda: 42

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = (10,)
        mock_connect.return_value.__enter__.return_value = mock_conn

        # Simulate a Gemini 503 UNAVAILABLE error
        mock_answer_fn.side_effect = APIError(
            503, {"error": {"message": "The model is overloaded.", "status": "UNAVAILABLE"}}
        )

        response = self.client.post("/ask", json={"question": "What is 8 * 8?"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("temporarily busy", response.json()["detail"])



if __name__ == "__main__":
    unittest.main()