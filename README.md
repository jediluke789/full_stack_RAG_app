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
    x-axis ["800/150 (K=3)", "800/150 (K=5)", "400/80 (K=5)", "400/80 + Title (K=5)", "   800/150 + Title (K=5)"]
    y-axis "MRR" 0.6 --> 1.0
    bar [0.882, 0.897, 0.721, 0.868, 0.912]
```