# Unified Pipeline Evaluation Summary

**Date**: 2026-05-14T10:20:17.520625
**Test Cases**: 50 (50 successful, 0 failed)
**Case File**: /home/kuokdavinci/A20-App-036/eval/cases/retrieval_benchmark_small.json

## Quality Metrics

| Metric | All Cases | Valid Retrieval Cases Only |
|--------|:-----------:|:--------------------------:|
| **Hit@1** | 52.00% | **52.00%** |
| **Hit@3** | 58.00% | **58.00%** |
| **Hit@5** | 64.00% | **64.00%** |
| **Hit@10** | 64.00% | **64.00%** |
| **MRR** | 0.564 | **0.564** |
| **Precision@5** | 0.180 | *N/A* |
| **Recall** | 45.00% | **45.00%** |
| **Avg Hard Negatives** | 0.34 | *N/A* |

## Performance Metrics

| Metric | Value |
|--------|-------|
| Mean Latency | 2.712s |
| Median Latency | 2.830s |
| P95 Latency | 4.537s |
| P99 Latency | 7.270s |
| Min Latency | 0.265s |
| Max Latency | 7.270s |

## Pipeline Behavior

| Metric | Value |
|--------|-------|
| Graph Usage Rate | 82.00% |
| Rerank Usage Rate | 100.00% |
| FAQ Shortcuts | 2 |
| Avg Qdrant top_k | 10.0 |
| Avg Graph Limit | 9.5 |

## Intent Distribution

| Intent | Count |
|--------|-------|
| legal_edu | 36 |
| ambiguous | 5 |
| chitchat | 4 |
| out_of_scope | 3 |
| clarify | 2 |

## Category Breakdown

| Category | Count | Hit@5 | MRR | Avg Latency |
|----------|-------|-------|-----|-------------|
| tai_chinh | 6 | 66.67% | 0.583 | 3.144s |
| dao_tao | 4 | 100.00% | 1.000 | 2.738s |
| danh_gia | 3 | 100.00% | 1.000 | 3.246s |
| khenthuong | 3 | 66.67% | 0.667 | 3.223s |
| daotao | 3 | 100.00% | 0.583 | 2.950s |
| tuyen_sinh | 3 | 100.00% | 1.000 | 3.443s |
| can_bo | 7 | 57.14% | 0.571 | 3.000s |
| gdqp_an | 3 | 100.00% | 1.000 | 3.443s |
| thutuc | 2 | 0.00% | 0.000 | 2.965s |
| hoc_phi | 1 | 100.00% | 1.000 | 5.165s |
| mam_non | 1 | 100.00% | 0.200 | 4.001s |
| quan_ly | 1 | 100.00% | 1.000 | 2.836s |
| chuantrinh | 1 | 100.00% | 0.250 | 7.270s |
| greeting | 1 | 0.00% | 0.000 | 0.354s |
| thanks | 1 | 0.00% | 0.000 | 0.457s |
| capability | 1 | 0.00% | 0.000 | 0.265s |
| out_of_scope | 3 | 0.00% | 0.000 | 0.608s |
| vague | 1 | 0.00% | 0.000 | 2.064s |
| need_clarification | 2 | 100.00% | 0.750 | 2.224s |
| procedure | 2 | 0.00% | 0.000 | 0.494s |
| request_clarification | 1 | 0.00% | 0.000 | 0.284s |

## Difficulty Breakdown

| Difficulty | Count | Hit@5 | MRR |
|------------|-------|-------|-----|
| medium | 34 | 79.41% | 0.697 |
| easy | 14 | 28.57% | 0.250 |
| hard | 2 | 50.00% | 0.500 |

## Per-Query Results

| ID | Query | Hit@5 | MRR | Latency | Intent | Graph | Rerank |
|----|-------|-------|-----|---------|--------|-------|--------|
| legal_01 | Căn cứ nào được sử dụng để quy định mức chi tập hu... | ✓ | 1.00 | 2.824s | legal_edu | ✓ | ✓ |
| legal_02 | Cán bộ làm công tác đưa người lao động đi làm việc... | ✓ | 1.00 | 2.153s | legal_edu | ✓ | ✓ |
| legal_03 | Yêu cầu đối với bài kiểm tra thực hành bao gồm nhữ... | ✓ | 1.00 | 3.678s | legal_edu | ✓ | ✓ |
| legal_04 | Ai có thể được khen thưởng trong công tác phổ biến... | ✓ | 1.00 | 2.714s | legal_edu | ✓ | ✓ |
| legal_05 | Viên chức nào được hỗ trợ chế độ đào tạo, bồi dưỡn... | ✓ | 1.00 | 3.327s | legal_edu | ✓ | ✓ |
| legal_06 | Tuổi dự tuyển của người học vào lớp mười THPT là b... | ✓ | 1.00 | 4.502s | legal_edu | ✓ | ✓ |
| legal_07 | Giáo viên dự bị đại học cần đáp ứng điều kiện gì đ... | ✓ | 1.00 | 2.514s | legal_edu | ✓ | ✓ |
| legal_08 | Ai là cơ quan chủ trì quản lý và hướng dẫn chương ... | ✓ | 1.00 | 3.360s | legal_edu | ✓ | ✓ |
| legal_09 | Giáo viên mầm non hạng II cần có bao nhiêu năm côn... | ✗ | 0.00 | 2.844s | legal_edu | ✓ | ✓ |
| legal_10 | Mức chi thù lao cho hòa giải viên là bao nhiêu đồn... | ✓ | 0.50 | 3.399s | legal_edu | ✓ | ✓ |
| legal_11 | Quyết định này có hiệu lực sau bao lâu kể từ ngày ... | ✗ | 0.00 | 3.217s | ambiguous | ✓ | ✓ |
| legal_12 | Mức thu học phí tại các cơ sở giáo dục mầm non bán... | ✓ | 1.00 | 5.165s | legal_edu | ✓ | ✓ |
| legal_13 | Học sinh tại các trường mầm non công lập được hưởn... | ✓ | 0.20 | 4.001s | legal_edu | ✓ | ✓ |
| legal_14 | Ai chịu trách nhiệm thi hành quyết định về chế độ ... | ✓ | 1.00 | 2.646s | legal_edu | ✓ | ✓ |
| legal_15 | Sở Giáo dục và Đào tạo có trách nhiệm gì trong việ... | ✓ | 1.00 | 2.836s | legal_edu | ✓ | ✓ |
| legal_16 | Quy định nào được ban hành để quản lý hoạt động gi... | ✓ | 0.25 | 7.270s | legal_edu | ✓ | ✓ |
| legal_17 | Mục đích của hoạt động thực hành, thực tập sư phạm... | ✓ | 1.00 | 3.470s | legal_edu | ✓ | ✓ |
| chitchat_01 | Xin chào, bạn là ai? | ✗ | 0.00 | 0.354s | chitchat | ✗ | ✓ |
| chitchat_02 | Cảm ơn bạn đã giúp đỡ! | ✗ | 0.00 | 0.457s | chitchat | ✗ | ✓ |
| chitchat_03 | Bạn có thể làm gì? | ✗ | 0.00 | 0.265s | chitchat | ✗ | ✓ |
| oos_01 | Thời tiết hôm nay thế nào? | ✗ | 0.00 | 0.546s | out_of_scope | ✗ | ✓ |
| oos_02 | Làm thế nào để nấu cơm? | ✗ | 0.00 | 0.829s | out_of_scope | ✗ | ✓ |
| oos_03 | Cho tôi hỏi về thủ tục xin cấp giấy phép xây dựng. | ✗ | 0.00 | 0.450s | out_of_scope | ✗ | ✓ |
| ambiguous_01 | Cho tôi hỏi về luật giáo dục. | ✗ | 0.00 | 2.064s | ambiguous | ✓ | ✓ |
| ambiguous_02 | Học bổng cho sinh viên đại học. | ✓ | 1.00 | 1.963s | ambiguous | ✓ | ✓ |
| ambiguous_03 | Quy định về tiền lương công chức giáo viên. | ✓ | 0.50 | 2.484s | ambiguous | ✓ | ✓ |
| howto_01 | Làm thế nào để xin miễn giảm học phí? | ✗ | 0.00 | 0.599s | clarify | ✗ | ✓ |
| howto_02 | Làm thế nào để xin nghỉ phép cho giáo viên? | ✗ | 0.00 | 0.389s | clarify | ✗ | ✓ |
| clarify_01 | Bạn có thể tư vấn cho tôi về vấn đề này được không... | ✗ | 0.00 | 0.284s | chitchat | ✗ | ✓ |
| legal_01_para | Dựa vào quy định nào được sử dụng để quy định mức ... | ✗ | 0.00 | 2.467s | legal_edu | ✓ | ✓ |
| legal_01_para_v2 | Vui lòng cho biết bồi dưỡng giáo viên và cán bộ qu... | ✗ | 0.00 | 4.053s | legal_edu | ✓ | ✓ |
| legal_02_para | Bạn cho biết cán bộ làm công tác đưa người lao độn... | ✓ | 1.00 | 3.141s | legal_edu | ✓ | ✓ |
| legal_02_para_v2 | Vui lòng cho biết cán bộ làm công tác đưa người la... | ✓ | 1.00 | 2.190s | legal_edu | ✓ | ✓ |
| legal_03_para | Bạn cho biết yêu cầu đối với bài kiểm tra thực hàn... | ✓ | 1.00 | 3.184s | legal_edu | ✓ | ✓ |
| legal_03_para_v2 | Cho hỏi Theo quy định thì yêu cầu đối với bài kiểm... | ✓ | 1.00 | 2.877s | legal_edu | ✓ | ✓ |
| legal_04_para | Những đối tượng nào được được khen thưởng trong cô... | ✓ | 1.00 | 2.636s | legal_edu | ✓ | ✓ |
| legal_04_para_v2 | Vui lòng cho biết giáo dục pháp luật? | ✗ | 0.00 | 4.318s | legal_edu | ✓ | ✓ |
| legal_05_para | Bạn cho biết viên chức nào được hỗ trợ chế độ đào ... | ✓ | 0.50 | 2.912s | legal_edu | ✓ | ✓ |
| legal_05_para_v2 | Vui lòng cho biết bồi dưỡng theo quy định? | ✓ | 0.25 | 2.610s | legal_edu | ✓ | ✓ |
| legal_06_para | Tuổi dự tuyển của người học vào lớp mười THPT là m... | ✓ | 1.00 | 2.709s | legal_edu | ✓ | ✓ |
| legal_06_para_v2 | Cho hỏi Tuổi dự tuyển của người học vào lớp mười T... | ✓ | 1.00 | 3.119s | legal_edu | ✓ | ✓ |
| legal_07_para | Theo quy định thì giáo viên dự bị đại học cần đáp ... | ✓ | 1.00 | 3.709s | legal_edu | ✓ | ✓ |
| legal_07_para_v2 | Vui lòng cho biết giáo viên dự bị đại học cần đáp ... | ✓ | 1.00 | 2.227s | legal_edu | ✓ | ✓ |
| legal_08_para | Cho mình hỏi, ai là cơ quan chủ trì quản lý và hướ... | ✓ | 1.00 | 3.925s | legal_edu | ✓ | ✓ |
| legal_08_para_v2 | Vui lòng cho biết ai là cơ quan chủ trì quản lý và... | ✓ | 1.00 | 3.044s | legal_edu | ✓ | ✓ |
| legal_09_para | Giáo viên mầm non hạng II cần có mức nào năm công ... | ✗ | 0.00 | 4.537s | legal_edu | ✓ | ✓ |
| legal_09_para_v2 | Cho hỏi Giáo viên mầm non hạng II cần có mức nào n... | ✗ | 0.00 | 2.519s | legal_edu | ✓ | ✓ |
| legal_10_para | Mức chi thù lao cho hòa giải viên là mức nào đồng ... | ✓ | 1.00 | 3.004s | legal_edu | ✓ | ✓ |
| legal_10_para_v2 | Vui lòng cho biết việc hòa giải thành? | ✓ | 1.00 | 3.115s | legal_edu | ✓ | ✓ |
| legal_11_para | Cho mình hỏi, quyết định này có hiệu lực sau bao l... | ✗ | 0.00 | 2.712s | ambiguous | ✓ | ✓ |
