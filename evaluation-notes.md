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
