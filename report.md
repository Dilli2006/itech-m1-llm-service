# M2 evaluation

All five variants use the same 30 public-document questions and the same deterministic answer matcher. Each call runs with the answer cache disabled. The timings include local retrieval, hosted model calls and any rewrite. CI scores an answerable case only when both the answer and cited page match.

| Metric | baseline | hybrid | reranked | gated | improved |
|---|---:|---:|---:|---:|---:|
| Right page in top 5 / 24 | 24 | 24 | 24 | 24 | 24 |
| Expected page cited / 24 | 24 | 22 | 23 | 22 | 21 |
| Correct answer / 30 | 30 | 28 | 29 | 27 | 27 |
| Correct abstention / 6 | 6 | 6 | 6 | 6 | 6 |
| Wrong abstention / 24 | 0 | 2 | 1 | 2 | 3 |
| Median seconds | 1.1 | 1.02 | 1.23 | 0.94 | 1.01 |
| p95 seconds | 3.17 | 1.57 | 19.41 | 1.53 | 1.79 |
| Reported input tokens / question | 1128.7 | 1128.0 | 1203.0 | 961.4 | 990.2 |
| Reported output tokens / question | 74.4 | 65.1 | 78.4 | 69.8 | 71.8 |
| Paid equivalent USD / question | 0.000525 | 0.000501 | 0.000557 | 0.000463 | 0.000477 |
| Calls missing token usage | 0 | 0 | 0 | 0 | 0 |

The baseline uses vector search. Each subsequent column adds one component: BM25 with RRF, TinyBERT reranking, the calibrated gate, then follow-up rewriting. All variants validate evidence quotes and build page references server-side. A shortfall on an answerable case can reflect abstention, missing facts, or a mismatch with the declared keyword pattern.

The gate was fitted on the ten IDs recorded in corpus/index/gate.json. The full-set scores include those development questions. Three questions use history. Match patterns are disclosed in golden.json; no model judge is used.

The paid equivalent prices all reported usage at the standard Gemini 3.5 Flash-Lite reference tariff of $0.30 input and $2.50 output per million tokens. It is a comparison estimate, not a bill. Missing usage is excluded and counted above. [Google pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.5-flash-lite).

Per-question outputs, providers, page IDs and token counts are in [eval-results.json](evidence/eval-results.json).

## What changed across the five runs

Vector search answered all 30 questions. Adding BM25 and fusion lost two answers. Reranking recovered both but lost one other answer. The evidence gate reduced the total by two more. Rewriting held the score at 27 while changing which questions failed. Different providers and model variability limit what one run can establish.

| Case | Observed failure | Intervention and result |
|---|---|---|
| Q11, autonomy | Fusion found page 11 but the model abstained. | Reranking restored the distinction between manual and fully autonomous operation. |
| Q12, environmental impact | The page 2 passage was available but the answer was withheld. | Reranking recovered the reference to the planet. |
| Q3, risk tolerance | Reranking returned page 3 but produced no answer. | The gated run and final run both answered correctly. The gate alone cannot explain recovery. |
| Q4, diagram | The final rewrite identified the trustworthiness diagram, yet the model abstained with page 4 available. | Rewriting did not recover "valid and reliable". A future test could retain the figure caption alongside the diagram. |
| Q14 and Q18, tables | The final run withheld GOVERN 1.3 and MEASURE 2.2 despite retrieving pages 12 and 14. | Reranking alone answered both. Compare the same provider with the column headings repeated for each row in a future run. |

The gated answer to Q5 described conditions of expected use but missed the required word "representative". The original automatic score stands. For this packet the baseline had the best accuracy. The final pipeline used fewer tokens and had lower median latency, at the cost of three missed answers.

