import os
import psycopg
from pgvector.psycopg import register_vector
from dotenv import load_dotenv
from gemini_rag import chunk_md_files, embed

# Loads GEMINI_API_KEY and DATABASE_URL from .env
load_dotenv()
DATABASE_URL = os.environ["DATABASE_URL"]

# 1. Chunk and embed your existing handbook.md file
chunks = chunk_md_files("docs")
vectors = embed(chunks)
print(f"Prepared {len(chunks)} chunks with {vectors.shape[1]} dimensions each.")

# 2. Connect to PostgreSQL and register the pgvector type
with psycopg.connect(DATABASE_URL) as conn:
    register_vector(conn)

    # Create a temporary test user (or grab its id if it already exists)
    row = conn.execute(
        """
        INSERT INTO users (username, password_hash)
        VALUES (%s, %s)
        ON CONFLICT (username) DO UPDATE SET username = EXCLUDED.username
        RETURNING id
        """,
        ("test_user", "temp_not_real_hash"),
    ).fetchone()
    user_id = row[0]

    # Create a document record for handbook.md
    doc_id = conn.execute(
        """
        INSERT INTO documents (user_id, title, source_type)
        VALUES (%s, %s, %s)
        RETURNING id
        """,
        (user_id, "handbook.md", "md"),
    ).fetchone()[0]

    # Insert every chunk and its embedding vector into the chunks table
    for content, vector in zip(chunks, vectors):
        conn.execute(
            """
            INSERT INTO chunks (document_id, user_id, content, embedding)
            VALUES (%s, %s, %s, %s)
            """,
            (doc_id, user_id, content, vector.tolist()),
        )

    conn.commit()
    print(f"Saved {len(chunks)} chunks to PostgreSQL under document_id={doc_id}!")