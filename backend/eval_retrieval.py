import os
import psycopg
from pgvector.psycopg import register_vector
from dotenv import load_dotenv

from gemini_rag import embed

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]
# User ID from test account
EVAL_USER_ID = 16  
TOP_K = 5

# Golden dataset: update `expected_title` substrings to match your uploaded titles
EVAL_CASES = [
    # --- Byte Bistro Employee Handbook (literal + paraphrased) ---
    {
        "question": "What is the alarm code to disarm the keypad at Byte Bistro?",
        "expected_title": "handbook.md",
        "expected_keyword": "4417",
    },
    {
        "question": "Are customers allowed to bring pets inside the cafe at Byte Bistro?",
        "expected_title": "handbook.md",
        "expected_keyword": "service animals",
    },
    {
        "question": "How early do I need to let my manager know if I'm sick at Byte Bistro?",
        "expected_title": "handbook.md",
        "expected_keyword": "two hours",
    },
    {
        "question": "What should I check if the espresso machine says pressure is low at Byte Bistro?",
        "expected_title": "handbook.md",
        "expected_keyword": "filtration",
    },
    # --- Oak & Bean Roasters Employee Handbook ---
    {
        "question": "What is the alarm code to disarm the keypad at Oak & Bean?",
        "expected_title": "oak_bean_handbook.txt",
        "expected_keyword": "7829",
    },
    {
        "question": "What is the staff Wi-Fi password for Oak & Bean Roasters?",
        "expected_title": "oak_bean_handbook.txt",
        "expected_keyword": "latteartdaily2026",
    },
    {
        "question": "How early do I need to call out if I'm sick at Oak & Bean?",
        "expected_title": "oak_bean_handbook.txt",
        "expected_keyword": "three hours",
    },
    {
        "question": "What should I check if the Oak & Bean espresso machine shows a Boiler Low warning?",
        "expected_title": "oak_bean_handbook.txt",
        "expected_keyword": "shutoff valve",
    },
    {
        "question": "What day of the week are bi-weekly paychecks issued at Oak & Bean?",
        "expected_title": "oak_bean_handbook.txt",
        "expected_keyword": "thursday",
    },
    # --- Inventory CSV (exact SKUs + semantic/attribute lookups) ---
    {
        "question": "How much does the Ergonomic Standing Desk cost?",
        "expected_title": "sample_inventory.csv",
        "expected_keyword": "549.00",
    },
    {
        "question": "Which supplier provides the Mesh Lumbar Chair?",
        "expected_title": "sample_inventory.csv",
        "expected_keyword": "ergoseat",
    },
    {
        "question": "Which items are stored in the Chicago IL warehouse?",
        "expected_title": "sample_inventory.csv",
        "expected_keyword": "chicago",
    },
    {
        "question": "How many Portable SSD 2TB units are in stock?",
        "expected_title": "sample_inventory.csv",
        "expected_keyword": "37",
    },
    # --- Cascade Cloud Invoice Image ---
    {
        "question": "What is the invoice number for Cascade Cloud Inc.?",
        "expected_title": "test_image.jpeg",
        "expected_keyword": "inv-2048",
    },
    {
        "question": "Who is being billed on the Cascade Cloud invoice?",
        "expected_title": "test_image.jpeg",
        "expected_keyword": "horizon design studio",
    },
    {
        "question": "How much is the total amount due including tax?",
        "expected_title": "test_image.jpeg",
        "expected_keyword": "216.00",
    },
    {
        "question": "When is payment due for the October 2026 invoice?",
        "expected_title": "test_image.jpeg",
        "expected_keyword": "november 14",
    },
]


def retrieve_top_k(conn, query_vector: list[float], user_id: int, k: int) -> list[tuple]:
    """Return top-k (title, content, distance) rows scoped to a single user."""
    sql = """
        SELECT d.title, c.content, (c.embedding <=> %s::vector) AS distance
        FROM chunks c
        JOIN documents d ON c.document_id = d.id
        WHERE c.user_id = %s
        ORDER BY c.embedding <=> %s::vector
        LIMIT %s
    """
    return conn.execute(sql, (query_vector, user_id, query_vector, k)).fetchall()


def find_hit_rank(
    rows: list[tuple], expected_title: str, expected_keyword: str = "") -> int | None:
    """Return the 1-based rank of the first matching chunk, or None on a miss."""
    title_target = expected_title.lower()
    keyword_target = expected_keyword.lower()

    for rank, (title, content, _distance) in enumerate(rows, start=1):
        title_match = title_target in title.lower()
        keyword_match = (not keyword_target) or (keyword_target in content.lower())
        if title_match and keyword_match:
            return rank

    return None


def compute_metrics(ranks: list[int | None]) -> dict[str, float]:
    """Compute Hit Rate and Mean Reciprocal Rank (MRR) from a list of hit ranks."""
    total = len(ranks)
    if total == 0:
        return {"total": 0, "hits": 0, "hit_rate": 0.0, "mrr": 0.0}

    hits = sum(1 for r in ranks if r is not None)
    reciprocal_ranks = [1.0 / r if r is not None else 0.0 for r in ranks]

    return {
        "total": total,
        "hits": hits,
        "hit_rate": (hits / total) * 100.0,
        "mrr": sum(reciprocal_ranks) / total,
    }


def run_eval() -> None:
    ranks: list[int | None] = []

    with psycopg.connect(DATABASE_URL) as conn:
        register_vector(conn)

        for i, case in enumerate(EVAL_CASES, start=1):
            question = case["question"]
            query_vector = embed([question])[0].tolist()
            rows = retrieve_top_k(conn, query_vector, EVAL_USER_ID, TOP_K)

            rank = find_hit_rank(
                rows,
                expected_title=case["expected_title"],
                expected_keyword=case.get("expected_keyword", ""),
            )
            ranks.append(rank)

            if rank is not None:
                print(f"[{i:02d}] PASS | rank={rank} | {question}")
            else:
                top_titles = [r[0] for r in rows]
                print(f"[{i:02d}] MISS | top_{TOP_K}={top_titles} | {question}")

    metrics = compute_metrics(ranks)
    print("\n--- Summary ---")
    print(f"Questions evaluated: {metrics['total']}")
    print(f"Hit Rate@{TOP_K}: {metrics['hits']}/{metrics['total']} ({metrics['hit_rate']:.1f}%)")
    print(f"MRR@{TOP_K}:      {metrics['mrr']:.3f}")


if __name__ == "__main__":
    run_eval()