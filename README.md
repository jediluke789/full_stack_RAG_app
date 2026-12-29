## Retrieval Evaluation

To measure search quality objectively rather than relying on spot-checks in the UI, this project includes an offline retrieval evaluation script (`backend/eval_retrieval.py`) backed by unit tests for its scoring logic (`backend/tests/test_eval_retrieval.py`).

### Metrics
* **Hit Rate@K:** The percentage of test questions where the expected document and keyword appear anywhere in the top `K` retrieved chunks.
* **MRR@K (Mean Reciprocal Rank):** Measures how high the right chunk is ranked (`1.0` for Rank 1, `0.5` for Rank 2, `0.33` for Rank 3, and `0.0` on a miss), averaged across all questions.

### Test Corpus & Methodology
The golden dataset (`17` questions across `4` documents) was built to exercise every supported ingestion format while testing **entity disambiguation**:
* **Two competing employee handbooks** (*Byte Bistro* and *Oak & Bean Roasters*) covering nearly identical topics—hours, alarm codes, Wi-Fi, pet policies, espresso maintenance, sick leave, and payroll—to prevent easy keyword matching.
* **An inventory CSV** (*SKU, product, price, stock, warehouse location, supplier*) testing structured row retrieval.
* **An invoice image** (*Cascade Cloud Inc.*) processed via Gemini Vision to validate multimodal ingestion end to end.

Each benchmark run adjusts one variable at a time (`TOP_K`, `chunk_size`/`overlap`, or title-prefixed embeddings) and queries PostgreSQL (`pgvector`) scoped to a single `user_id`.

### Key Takeaways
* **Distractor documents reveal real ranking pressure:** On the initial 3-document corpus, `chunk_size=800, overlap=150` at `TOP_K=3` achieved `12/12` (100.0%) Hit Rate and `0.958` MRR. Adding the second, nearly identical handbook dropped `MRR@3` to `0.882` and surfaced 1 miss (`16/17`, `94.1%`).
* **Increasing `TOP_K` recovered the miss:** Moving from `TOP_K=3` to `TOP_K=5` restored `17/17` (`100.0%`) Hit Rate and raised MRR to `0.897`.
* **Smaller chunks lost document context:** Lowering `chunk_size` from `800` to `400` (`overlap=80`) kept `100.0%` Hit Rate@5 but dropped `MRR@5` from `0.897` to `0.721`, as chunks from later sections no longer contained the business name.
* **Title-prefixed embeddings fixed disambiguation:** Prepending `Document: {title}` to each chunk text before generating embeddings improved `400/80` by **+0.147 MRR** (`0.721` → `0.868`) and brought `800/150` to the best overall result of **`0.912` MRR@5** (`+0.015` over the plain baseline).

> **Note:** Because this benchmark runs on a small 4-document corpus, the numbers primarily validate the ingestion, chunking, and `pgvector` ranking pipeline rather than large-scale retrieval performance.

### Running the Evaluation
```bash
cd backend

# Run the live retrieval benchmark (requires DATABASE_URL and uploaded test docs)
python eval_retrieval.py

# Run offline unit tests for the scoring and ranking helpers
python -m unittest discover -s tests -v
```

## Retrieval Evaluation Results

| Corpus | Configuration | Questions | Hit Rate | MRR |
| :--- | :--- | :---: | :---: | :---: |
| 3 docs (no distractor) | `chunk=800, overlap=150`, `TOP_K=3` | 12 | 12/12 (100.0%) | 0.958 |
| 4 docs (with distractor) | `chunk=800, overlap=150`, `TOP_K=3` | 17 | 16/17 (94.1%) | 0.882 |
| 4 docs (with distractor) | `chunk=800, overlap=150`, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.897 |
| 4 docs (with distractor) | `chunk=400, overlap=80`, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.721 |
| 4 docs (with distractor) | `chunk=400, overlap=80` + title prefix, `TOP_K=5` | 17 | 17/17 (100.0%) | 0.868 |
| 4 docs (with distractor) | **`chunk=800, overlap=150` + title prefix, `TOP_K=5`** | **17** | **17/17 (100.0%)** | **0.912** |

```mermaid
xychart-beta
    title "MRR Comparison (4-Document Distractor Corpus, 17 Questions)"
    x-axis ["800/150 (K=3)", "800/150 (K=5)", "400/80 (K=5)", "400/80+Title(K=5)", "800/150+Title(K=5)"]
    y-axis "MRR" 0.6 --> 1.0
    bar [0.882, 0.897, 0.721, 0.868, 0.912]
```