# Đánh giá retrieval

45 câu hỏi có đáp án (cấp Điều), top 10.

| Chiến lược | Nhóm | hit@1 | hit@3 | hit@5 | MRR@10 |
|---|---|---|---|---|---|
| dense | tất cả | 0.47 | 0.69 | 0.69 | 0.56 |
| dense | amendment | 0.00 | 0.57 | 0.57 | 0.23 |
| dense | citation | 0.00 | 0.00 | 0.00 | 0.00 |
| dense | semantic | 0.70 | 0.90 | 0.90 | 0.79 |
| hybrid | tất cả | 0.60 | 0.67 | 0.80 | 0.68 |
| hybrid | amendment | 0.29 | 0.43 | 0.86 | 0.48 |
| hybrid | citation | 0.00 | 0.00 | 0.12 | 0.10 |
| hybrid | semantic | 0.83 | 0.90 | 0.97 | 0.89 |
| legal | tất cả | 0.89 | 0.93 | 0.98 | 0.92 |
| legal | amendment | 1.00 | 1.00 | 1.00 | 1.00 |
| legal | citation | 1.00 | 1.00 | 1.00 | 1.00 |
| legal | semantic | 0.83 | 0.90 | 0.97 | 0.89 |
| rerank | tất cả | 0.96 | 1.00 | 1.00 | 0.98 |
| rerank | amendment | 1.00 | 1.00 | 1.00 | 1.00 |
| rerank | citation | 1.00 | 1.00 | 1.00 | 1.00 |
| rerank | semantic | 0.93 | 1.00 | 1.00 | 0.97 |

Số truy vấn thực sự được Cohere rerank: 45/45.
