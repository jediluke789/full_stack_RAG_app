import os
import psycopg
from pgvector.psycopg import register_vector
import csv
import io
from pypdf import PdfReader
import httpx
from bs4 import BeautifulSoup
from google import genai
from google.genai import types

from gemini_rag import embed

DATABASE_URL = os.environ["DATABASE_URL"]
gemini_client = genai.Client()


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """Split raw text into overlapping character chunks for embedding."""
    # Remove leading/trailing whitespace and normalize line endings
    cleaned = text.strip()
    if not cleaned:
        return []

    chunks = []
    start = 0
    step = chunk_size - overlap  # How far forward we slide the window each loop

    while start < len(cleaned):
        end = start + chunk_size
        piece = cleaned[start:end].strip()

        if piece:
            chunks.append(piece)

        if end >= len(cleaned):
            break

        # Move forward by `step` so the next chunk overlaps the end of this one
        start += step

    return chunks

def extract_text_from_pdf(raw_bytes: bytes) -> str:
    """Extract selectable text from a PDF held in memory."""
    # PdfReader expects a file-like object, not raw bytes.
    # io.BytesIO wraps the uploaded bytes so Python treats them like an open file
    # without ever writing a temp file to your hard drive.
    reader = PdfReader(io.BytesIO(raw_bytes))

    pages_text: list[str] = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            # Tagging the page number gives Gemini helpful context when answering
            pages_text.append(f"[Page {page_num}]\n{text.strip()}")

    return "\n\n".join(pages_text)


def extract_text_from_csv(raw_bytes: bytes) -> str:
    """Convert CSV rows into readable 'Column: Value' lines for chunking."""
    # "utf-8-sig" handles normal UTF-8 AND automatically strips the invisible BOM
    # character that Excel sometimes adds at the start of exported CSV files.
    decoded = raw_bytes.decode("utf-8-sig")

    # io.StringIO turns the string into a file-like object for csv.DictReader.
    # DictReader uses the first row as column headers so every row stays self-explanatory.
    reader = csv.DictReader(io.StringIO(decoded))

    rows_text: list[str] = []
    for row_num, row in enumerate(reader, start=1):
        # Join each non-empty column as "Header: Value" separated by " | "
        pairs = [
            f"{key.strip()}: {val.strip()}"
            for key, val in row.items()
            if key and val and val.strip()
        ]
        if pairs:
            rows_text.append(f"Row {row_num}: " + " | ".join(pairs))

    return "\n".join(rows_text)

def extract_text_from_image(raw_bytes: bytes, mime_type: str) -> str:
    """Use Gemini Vision to transcribe text and describe key details from an image."""
    prompt = (
        "Extract all readable text verbatim from this image. "
        "Then briefly describe any important visual elements, charts, tables, or diagrams "
        "so this image can be searched in a Q&A system."
    )

    response = gemini_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=[
            types.Part.from_bytes(data=raw_bytes, mime_type=mime_type),
            prompt,
        ],
    )
    return (response.text or "").strip()


def extract_text_from_url(url: str) -> tuple[str, str]:
    """Fetch a webpage, strip boilerplate tags, and return (page_title, clean_text)."""
    # Follow redirects (e.g., http -> https) and fail cleanly if the site hangs
    headers = {"User-Agent": "Mozilla/5.0 (compatible; RAGAssistantBot/1.0)"}
    with httpx.Client(follow_redirects=True, timeout=15.0, headers=headers) as client:
        response = client.get(url)
        response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # Grab the HTML <title> if present, otherwise fall back to the URL itself
    title = soup.title.string.strip() if soup.title and soup.title.string else url

    # Remove non-content elements so navigation menus and scripts don't pollute search results
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()

    # Join readable text blocks with newlines and drop blank lines
    lines = [line.strip() for line in soup.get_text(separator="\n").splitlines()]
    clean_text = "\n".join(line for line in lines if line)

    return title, clean_text

def save_document_and_chunks(user_id: int, title: str, source_type: str, text: str, file_size_bytes: int | None = None,) -> dict:
    """Chunk text, embed it with Gemini, and save both document and chunks to Postgres."""
    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("No readable text found in the uploaded content.")

    #vectors = embed(chunks)
    chunks_with_title = [f"Document: {title}\n{chunk}" for chunk in chunks]
    vectors = embed(chunks_with_title)

    with psycopg.connect(DATABASE_URL) as conn:
        register_vector(conn)

        doc_row = conn.execute(
            """
            INSERT INTO documents (user_id, title, source_type, file_size_bytes)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, title, source_type, file_size_bytes),
        ).fetchone()
        doc_id = doc_row[0]

        for content, vector in zip(chunks, vectors):
            conn.execute(
                """
                INSERT INTO chunks (document_id, user_id, content, embedding)
                VALUES (%s, %s, %s, %s)
                """,
                (doc_id, user_id, content, vector.tolist()),
            )

        conn.commit()

    return {
        "document_id": doc_id,
        "title": title,
        "source_type": source_type,
        "file_size_bytes": file_size_bytes,
    }

