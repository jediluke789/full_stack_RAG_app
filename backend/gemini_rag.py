import numpy as np
from pathlib import Path
from dotenv import load_dotenv
from google import genai
import os
import psycopg
from pgvector.psycopg import register_vector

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

def search_db_chunks(question: str, user_id: int, top_k: int = 3) -> list[dict]:
    """Embed the question and fetch the top_k closest chunks for this user from PostgreSQL."""
    # Embed the single question and grab the 1D vector as a Python list
    q_vector = embed([question])[0].tolist()

    with psycopg.connect(DATABASE_URL) as conn:
        register_vector(conn)
        rows = conn.execute(
            """
            SELECT c.content, d.title, 1 - (c.embedding <=> %s::vector) AS similarity
            FROM chunks c
            JOIN documents d ON c.document_id = d.id
            WHERE c.user_id = %s
            ORDER BY c.embedding <=> %s::vector
            LIMIT %s
            """,
            (q_vector, user_id, q_vector, top_k),
        ).fetchall()

    return [
        {"content": row[0], "title": row[1], "similarity": float(row[2])}
        for row in rows
    ]

def answer_question_from_db(question: str, user_id: int) -> str:
    """Retrieve matching chunks from Postgres for a user and answer with Gemini."""
    matches = search_db_chunks(question, user_id=user_id, top_k=3)
    context = "\n\n---\n\n".join(
        f"[Source: {m['title']}]\n{m['content']}" for m in matches
    )

    prompt = f"""Answer the user's question clearly and concisely.
Prioritize the context from the user's uploaded documents below if it is relevant.
If the context is not relevant (for example, a general knowledge or math question), answer normally using your general knowledge.

Context:
{context}

Question: {question}"""

    response = client.models.generate_content(
        model=CHAT_MODEL,
        contents=prompt,
    )
    return response.text or ""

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
