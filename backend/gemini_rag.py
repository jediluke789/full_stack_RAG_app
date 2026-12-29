import numpy as np
from pathlib import Path
from dotenv import load_dotenv
from google import genai
import os
import psycopg
from pgvector.psycopg import register_vector

from google.genai import types
from pydantic import BaseModel

import time
from google.genai.errors import APIError

# Loads GEMINI_API_KEY from .env
load_dotenv()

client = genai.Client()
EMBED_MODEL = "gemini-embedding-001"
CHAT_MODEL = "gemini-3.5-flash-lite"
DATABASE_URL = os.environ["DATABASE_URL"]

def embed(texts: list[str]) -> np.ndarray:
    """
    Converts a list of text strings into numerical embedding vectors.
    """
    r = client.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
    )
    vectors = []
    for e in r.embeddings:
        # Extras the raw list of float values from each embedding response object
        vectors.append(e.values)
    return np.array(vectors)

def ask_llm(prompt: str) -> str:
    """
    Sends a prompt to the LLM model and returns the respone as a str
    """
    r = client.models.generate_content(
        model=CHAT_MODEL,
        contents=prompt,
    )
    return r.text

def chunk_md_files(folder: str ="docs") -> list[str]:
    """
    Chunks all data in .md files in a given folder, with chunks seperated by paragraph spacers
    """
    chunks = []
    for file in Path(folder).glob("*.md"):
        # Reads each file and seperates by paragraph spacers
        for p in file.read_text(encoding="utf-8").split("\n\n"):
            if p.strip():
                chunks.append(p.strip())

    return chunks

def retrieve(question: str, chunks: list[str], chunk_vectors: np.ndarray, k: int =3) -> list[str]:
    """
    Finds the top k documents that are most similar to a question using cosine similarity
    """
    # Embed the question as a 1-item list, then grab the single vector at index 0
    q = embed([question])[0]
    # Computes cosine similarity between the question vector and every chunk vector
    scores = chunk_vectors @ q / (np.linalg.norm(chunk_vectors, axis=1) * np.linalg.norm(q))
    # Reverses list with [::-1] because argsort sorts lowest to highest but we want highest to lowest
    top_indices = np.argsort(scores)[::-1][:k]

    results = []
    for i in top_indices:
        results.append(chunks[i])
    return results

def answer_question(question:str, chunks: list[str], chunk_vectors: np.ndarray) -> str:
    """
    Retrieves the relevant context based on the question and answers it using LLM
    """
    print("Searching chunks...")
    context = "\n\n".join(retrieve(question, chunks, chunk_vectors))
    print("Asking Gemini...")
    prompt = f"""Answer the question using ONLY the context below.
    If the answer isn't in the context, say "I don't know". 
        
    Context:
    {context}

    Question:
    {question}
    """
    return ("\n" + ask_llm(prompt) + "\n")

class RagResponse(BaseModel):
    answer: str
    used_source_ids: list[int]


def search_db_chunks(question: str, user_id: int, top_k: int = 3) -> list[dict]:
    """Embed the question and fetch the top_k closest chunks for this user from PostgreSQL."""
    q_vector = embed([question])[0].tolist()

    with psycopg.connect(DATABASE_URL) as conn:
        register_vector(conn)
        rows = conn.execute(
            """
            SELECT c.content, d.title, d.id, 1 - (c.embedding <=> %s::vector) AS similarity
            FROM chunks c
            JOIN documents d ON c.document_id = d.id
            WHERE c.user_id = %s
            ORDER BY c.embedding <=> %s::vector
            LIMIT %s
            """,
            (q_vector, user_id, q_vector, top_k),
        ).fetchall()

    return [
        {
            "content": row[0],
            "title": row[1],
            "document_id": row[2],
            "similarity": float(row[3]),
        }
        for row in rows
    ]


def answer_question_from_db(question: str, user_id: int, history: list[dict] | None = None) -> dict:
    """Retrieve matching chunks from Postgres for a user and answer with Gemini."""
    # If this is a follow-up question, include the last user message in the search query
    # so pgvector still matches the right document (e.g., "What about on weekends?").
    search_query = question
    if history:
        last_user = next(
            (m["content"] for m in reversed(history) if m["role"] == "user"),
            "",
        )
        if last_user:
            search_query = f"{last_user} {question}"
    
    matches = search_db_chunks(search_query, user_id=user_id, top_k=5)
    context = "\n\n---\n\n".join(
        f"[Source ID: {m['document_id']} | Title: {m['title']}]\n{m['content']}"
        for m in matches
    )

    history_text = ""
    if history:
        lines = []
        for msg in history:
            label = "User" if msg["role"] == "user" else "Assistant"
            lines.append(f"{label}: {msg['content']}")
        history_text = "\n".join(lines)

    prompt = f"""Answer the user's question clearly and concisely.
Use the conversation history below to understand follow-up questions.
Prioritize the context from the user's uploaded documents below if it is relevant.
If the context is not relevant (for example, a general knowledge or math question), answer normally using your general knowledge.

Return a JSON object with:
- "answer": your answer to the user.
- "used_source_ids": a list of integer Source IDs from the context that you actually used to form your answer.
  - Only include IDs for documents that directly answer the question (for example, if the question asks about Byte Bistro, do NOT include Oak & Bean's Source ID).
  - If you answered from general knowledge and did not use any document, return an empty list [].

Conversation History:
{history_text or "None"}

Context:
{context}

Question: {question}"""

    response = None
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=CHAT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=RagResponse,
                ),
            )
            break
        except APIError as err:
            is_503 = getattr(err, "code", None) == 503 or "503" in str(err)
            if is_503 and attempt < 2:
                time.sleep(1.5 * (attempt + 1))  # waits 1.5s, then 3s
                continue
            raise

    parsed = response.parsed
    answer_text = parsed.answer if parsed else (response.text or "")
    used_ids = set(parsed.used_source_ids) if parsed else set()

    # Keep only documents Gemini actually cited, deduplicated in rank order
    seen = set()
    sources = []
    for m in matches:
        doc_id = m["document_id"]
        if doc_id not in used_ids or doc_id in seen:
            continue
        seen.add(doc_id)
        sources.append({
            "document_id": doc_id,
            "title": m["title"],
            "similarity": round(m["similarity"], 3),
        })

    return {
        "answer": answer_text,
        "sources": sources,
    }

def run() -> None:
    """
    Testing function for initial production which loads local docs, indexes their embeddings, and starts the terminal Q&A loop
    """
    chunks = chunk_md_files("docs")
    chunk_vectors = embed(chunks)
    while True:
        question = input("Ask (or type 'q' to quit): ")
        if question.lower() == "q":
            break
        if question.strip() == '':
            pass
        else:
            print(answer_question(question, chunks, chunk_vectors))
        

if __name__ == "__main__":
    run()
