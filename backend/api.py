import os
import psycopg
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, status, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from pydantic import BaseModel
import uuid
import jwt
import json

# Load variables from .env BEFORE importing auth or gemini_rag, because those files
# immediately read os.environ["JWT_SECRET_KEY"] and os.environ["DATABASE_URL"].
load_dotenv()

from auth import (
    create_access_token,
    get_current_user_id,
    hash_password,
    verify_password,
)

from gemini_rag import answer_question_from_db
from google.genai.errors import APIError

from pathlib import Path
from fastapi import File, UploadFile
from urllib.parse import urlparse
from ingest import (
    extract_text_from_csv,
    extract_text_from_image,
    extract_text_from_pdf,
    extract_text_from_url,
    save_document_and_chunks,
)


DATABASE_URL = os.environ["DATABASE_URL"]

app = FastAPI()

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
#app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB limit

# CORS middleware: tells the browser it's safe for your React app (port 5173)
# to make requests to this FastAPI backend (port 8000).

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic models: define the exact JSON shape FastAPI expects in request bodies.
# If a client sends missing fields or the wrong type, FastAPI automatically returns 422.
class AuthRequest(BaseModel):
    username: str
    password: str


class QuestionRequest(BaseModel):
    question: str
    conversation_id: int | None = None

class UrlUploadRequest(BaseModel):
    url: str


@app.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(body: AuthRequest) -> dict[str, str]:
    # Strip accidental leading/trailing spaces from the username
    username = body.username.strip()

    # Basic input validation before touching the database
    if len(username) < 3 or len(body.password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Username must be at least 3 chars and password at least 6 chars.",
        )

    # Convert the raw password into an Argon2 hash (never save body.password directly)
    hashed = hash_password(body.password)

    try:
        # "with" opens a DB connection and closes it automatically when this block exits
        with psycopg.connect(DATABASE_URL) as conn:
            # %s placeholders safely parameterize values (prevents SQL injection)
            row = conn.execute(
                """
                INSERT INTO users (username, password_hash)
                VALUES (%s, %s)
                RETURNING id
                """,
                (username, hashed),
            ).fetchone()
            conn.commit()  # Save the new row permanently in PostgreSQL
    except psycopg.errors.UniqueViolation:
        # PostgreSQL raises UniqueViolation because username has a UNIQUE constraint
        raise HTTPException(
            status_code=409,  # HTTP 409 Conflict
            detail="That username is already taken.",
        )

    user_id = row[0]
    # Log the user in right away by issuing a JWT so they don't have to sign in twice
    token = create_access_token(user_id=user_id, username=username)
    return {"access_token": token, "token_type": "bearer", "username": username}


@app.post("/login")
def login(body: AuthRequest) -> dict[str, str]:
    username = body.username.strip()

    with psycopg.connect(DATABASE_URL) as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = %s",
            (username,),
        ).fetchone()

    # Return the same generic error whether the username doesn't exist OR the password
    # is wrong, so attackers can't guess which usernames are registered.
    if not row or not verify_password(body.password, row[1]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
        )

    user_id = row[0]
    token = create_access_token(user_id=user_id, username=username)
    return {"access_token": token, "token_type": "bearer", "username": username}


@app.post("/guest", status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def create_guest(request: Request) -> dict[str, str]:
    """Create a temporary guest user row and return a JWT for it."""
    guest_username = f"guest_{uuid.uuid4().hex[:12]}"
    # Guests never log in with a password, so store a random unusable hash
    random_hash = hash_password(uuid.uuid4().hex)

    with psycopg.connect(DATABASE_URL) as conn:
        row = conn.execute(
            """
            INSERT INTO users (username, password_hash)
            VALUES (%s, %s)
            RETURNING id
            """,
            (guest_username, random_hash),
        ).fetchone()
        conn.commit()

    user_id = row[0]
    token = create_access_token(user_id=user_id, username=guest_username)
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": guest_username,
        "is_guest": "true",
    }


@app.post("/guest/cleanup")
def cleanup_guest(body: dict[str, str]) -> dict[str, str]:
    """
    Delete a guest user and all of their cascaded documents/chunks.
    Uses POST with the token in the JSON body so navigator.sendBeacon() can call it.
    """
    token = body.get("token", "")
    try:
        payload = jwt.decode(
            token, os.environ["JWT_SECRET_KEY"], algorithms=["HS256"]
        )
        user_id = int(payload["sub"])
        username = payload.get("username", "")
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")

    # Safety check: only ever allow deleting temporary guest accounts here
    if not username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Not a guest account")

    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()

    return {"status": "deleted"}


HISTORY_WINDOW = 8  # Last 8 messages (4 user/assistant turns) sent as context

@app.post("/ask")
@limiter.limit("15/minute")
def ask(request: Request, body: QuestionRequest, user_id: int = Depends(get_current_user_id)) -> dict:
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    with psycopg.connect(DATABASE_URL) as conn:
        if body.conversation_id is not None:
            # Verify this conversation exists and belongs to this user
            convo = conn.execute(
                """
                SELECT id FROM conversations
                WHERE id = %s AND user_id = %s
                """,
                (body.conversation_id, user_id),
            ).fetchone()
            if not convo:
                raise HTTPException(status_code=404, detail="Conversation not found.")
            conversation_id = convo[0]

            # Fetch the most recent messages, then reverse to oldest -> newest order
            history_rows = conn.execute(
                """
                SELECT role, content
                FROM messages
                WHERE conversation_id = %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (conversation_id, HISTORY_WINDOW),
            ).fetchall()
            history = [
                {"role": row[0], "content": row[1]}
                for row in reversed(history_rows)
            ]
        else:
            # Start a new conversation titled with the start of the first question
            title = question[:60] + ("..." if len(question) > 60 else "")
            convo = conn.execute(
                """
                INSERT INTO conversations (user_id, title)
                VALUES (%s, %s)
                RETURNING id
                """,
                (user_id, title),
            ).fetchone()
            conversation_id = convo[0]
            history = []

        # Save the user's message first
        conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content)
            VALUES (%s, 'user', %s)
            """,
            (conversation_id, question),
        )
        conn.commit()

    # Run RAG outside the open transaction while calling Gemini
    # Run RAG outside the open transaction while calling Gemini
    try:
        result = answer_question_from_db(question, user_id=user_id, history=history)
    except APIError as err:
        code = getattr(err, "code", None)
        msg = str(err)
        origin = request.headers.get("origin")
        headers = {}
        if origin in allowed_origins:
            headers["Access-Control-Allow-Origin"] = origin
            headers["Access-Control-Allow-Credentials"] = "true"

        if code == 503 or "503" in msg or "UNAVAILABLE" in msg:
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "The AI service is temporarily busy. Please try again in a few seconds."
                },
                headers=headers,
            )
        if code == 429 or "429" in msg:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "The AI service is temporarily rate-limited. Please wait a moment and try again."
                },
                headers=headers,
            )
        return JSONResponse(
            status_code=502,
            content={"detail": "Could not get a response from the AI service. Please try again."},
            headers=headers,
        )
    answer_text = result["answer"].strip()
    sources = result["sources"]

    # Save the assistant's reply + cited sources JSON
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, sources)
            VALUES (%s, 'assistant', %s, %s::jsonb)
            """,
            (conversation_id, answer_text, json.dumps(sources)),
        )
        conn.commit()

    return {
        "conversation_id": conversation_id,
        "answer": answer_text,
        "sources": sources,
    }


@app.get("/conversations")
def list_conversations(user_id: int = Depends(get_current_user_id)) -> list[dict]:
    """Return all conversations belonging to the logged-in user, newest first."""
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            """
            SELECT id, title, created_at
            FROM conversations
            WHERE user_id = %s
            ORDER BY id DESC
            """,
            (user_id,),
        ).fetchall()

    return [
        {
            "id": row[0],
            "title": row[1],
            "created_at": row[2].isoformat() if row[2] else None,
        }
        for row in rows
    ]


@app.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> list[dict]:
    """Return all messages in a conversation owned by the logged-in user."""
    with psycopg.connect(DATABASE_URL) as conn:
        convo = conn.execute(
            """
            SELECT id FROM conversations
            WHERE id = %s AND user_id = %s
            """,
            (conversation_id, user_id),
        ).fetchone()
        if not convo:
            raise HTTPException(status_code=404, detail="Conversation not found.")

        rows = conn.execute(
            """
            SELECT id, role, content, sources, created_at
            FROM messages
            WHERE conversation_id = %s
            ORDER BY id ASC
            """,
            (conversation_id,),
        ).fetchall()

    return [
        {
            "id": row[0],
            "role": row[1],
            "content": row[2],
            "sources": row[3] or [],
            "created_at": row[4].isoformat() if row[4] else None,
        }
        for row in rows
    ]


@app.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    user_id: int = Depends(get_current_user_id),
) -> dict[str, str]:
    """Delete a conversation and cascade-delete all of its messages."""
    with psycopg.connect(DATABASE_URL) as conn:
        deleted = conn.execute(
            """
            DELETE FROM conversations
            WHERE id = %s AND user_id = %s
            RETURNING id
            """,
            (conversation_id, user_id),
        ).fetchone()
        conn.commit()

    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    return {"status": "deleted"}

IMAGE_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".csv", *IMAGE_MIME_TYPES.keys()}


@app.post("/upload", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def upload_file(request: Request, file: UploadFile = File(...), user_id: int = Depends(get_current_user_id)) -> dict:
    """Receive a .txt, .md, .pdf, or .csv file, extract text, and store chunks in Postgres."""
    filename = file.filename or "untitled.txt"
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{extension}'. Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Read 1 byte past the limit so we can reject oversized files without loading everything into RAM
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File too large. Maximum allowed size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    
    # Route the raw bytes to the right extractor based on the file extension
    try:
        if extension == ".pdf":
            text = extract_text_from_pdf(raw_bytes)
        elif extension == ".csv":
            text = extract_text_from_csv(raw_bytes)
        elif extension in IMAGE_MIME_TYPES:
            text = extract_text_from_image(raw_bytes, IMAGE_MIME_TYPES[extension])
        else:
            # .txt and .md are already plain text
            text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Could not read file as UTF-8 text.",
        )
    except Exception as err:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse {extension} file: {err}",
        )

    source_type = extension.lstrip(".")

    try:
        result = save_document_and_chunks(
            user_id=user_id,
            title=filename,
            source_type=source_type,
            text=text,
            file_size_bytes=len(raw_bytes)
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    return result




@app.post("/upload-url", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def upload_url(
    request: Request,
    body: UrlUploadRequest,
    user_id: int = Depends(get_current_user_id),
) -> dict:
    """Fetch a public webpage, extract its readable text, and save chunks to Postgres."""
    url = body.url.strip()
    parsed = urlparse(url)

    # Basic validation: allow only http:// or https:// URLs
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid URL starting with http:// or https://",
        )

    try:
        page_title, text = extract_text_from_url(url)
    except Exception as err:
        raise HTTPException(
            status_code=400,
            detail=f"Could not fetch webpage: {err}",
        )

    try:
        result = save_document_and_chunks(
            user_id=user_id,
            title=page_title,
            source_type="url",
            text=text,
            file_size_bytes=len(text.encode("utf-8")),
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    return result

@app.get("/documents")
def list_documents(
    user_id: int = Depends(get_current_user_id),
) -> list[dict]:
    """Return all documents belonging to the logged-in user."""
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            """
            SELECT id, title, source_type, file_size_bytes
            FROM documents
            WHERE user_id = %s
            ORDER BY id DESC
            """,
            (user_id,),
        ).fetchall()

    return [
        {
            "id": row[0],
            "title": row[1],
            "source_type": row[2],
            "file_size_bytes": row[3],
        }
        for row in rows
    ]

@app.get("/documents/{doc_id}")
def get_document(doc_id: int, user_id: int = Depends(get_current_user_id)) -> dict:
    """Return a single document's metadata and its stored text chunks for viewing."""
    with psycopg.connect(DATABASE_URL) as conn:
        # Always check BOTH id AND user_id so one user can never peek at another user's file.
        doc = conn.execute(
            """
            SELECT id, title, source_type
            FROM documents
            WHERE id = %s AND user_id = %s
            """,
            (doc_id, user_id),
        ).fetchone()

        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        # Ordering by c.id keeps the chunks in the original document order.
        chunk_rows = conn.execute(
            """
            SELECT content
            FROM chunks
            WHERE document_id = %s AND user_id = %s
            ORDER BY id ASC
            """,
            (doc_id, user_id),
        ).fetchall()

    return {
        "id": doc[0],
        "title": doc[1],
        "source_type": doc[2],
        "content": "\n\n---\n\n".join(row[0] for row in chunk_rows),
    }


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: int, user_id: int = Depends(get_current_user_id)) -> dict[str, str]:
    """Delete a user's document and automatically cascade-delete all of its chunks."""
    with psycopg.connect(DATABASE_URL) as conn:
        # RETURNING id tells us whether a matching row actually existed and belonged to this user.
        deleted = conn.execute(
            """
            DELETE FROM documents
            WHERE id = %s AND user_id = %s
            RETURNING id
            """,
            (doc_id, user_id),
        ).fetchone()
        conn.commit()

    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")

    return {"status": "deleted"}

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    origin = request.headers.get("origin")
    headers = {}
    if origin in allowed_origins:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Credentials"] = "true"

    return JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Please wait a minute and try again."},
        headers=headers,
    )