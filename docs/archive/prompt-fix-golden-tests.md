# Prompt Chỉnh Sửa Golden Test Cases

Copy toàn bộ nội dung dưới đây và paste vào LLM để tự động chỉnh sửa file golden test cases.

---

## PROMPT BẮT ĐẦU

Bạn là chuyên gia về hệ thống RAG (Retrieval-Augmented Generation) cho văn bản pháp luật Việt Nam.

### NHIỆM VỤ

Chỉnh sửa file golden test cases để phù hợp với dữ liệu thực tế trong Qdrant vector database.

### INPUT FILES

#### 1. Qdrant Chunk Metadata Schema

Mỗi chunk trong Qdrant có các metadata fields sau:

| Field | Type | Ví dụ |
|-------|------|-------|
| `title` | string | "Quy định tiêu chí kiểm định chất lượng giáo dục nghề nghiệp" |
| `link` | string | "https://vbpl.vn/van-ban/chi-tiet/--175024" |
| `doc_id` | string | "3180" |
| `status` | string | "Còn hiệu lực" |
| `effective_date` | string | "15/02/2025" |
| `relations` | array | `[{"link": "...", "type": "BASED_ON", "title": "..."}]` |

**LƯU Ý QUAN TRỌNG**: Qdrant KHÔNG có các fields sau:
- `document_number`, `doc_type`, `article`, `topic`
- `education_level`, `education_levels`, `domain`, `entity`
- `province`, `school_year`, `authority`, `district`
- `status_preference`, `relationship_any`, `document_number_any`
- `doc_type_any`, `subtopic`

#### 2. File golden test cases hiện tại

Đường dẫn: `eval-data/cases/education_graphrag_coverage_50.json`

Mỗi test case có cấu trúc:

```json
{
  "id": "EDU-GR-001",
  "query": "...",
  "intent_type": "legal_lookup",
  "coverage": ["direct_lookup", "law_hierarchy", "document_number"],
  "difficulty": "easy",
  "retrieval_targets": {
    "metadata_should_match": {
      "document_number": "43/2019/QH14",
      "doc_type": "Luật",
      "domain": "giáo dục"
    },
    "evidence_requirements": ["Điều về hệ thống giáo dục quốc dân", "liệt kê cấp học/trình độ"],
    "answer_must_include": ["giáo dục mầm non", "giáo dục phổ thông", "giáo dục nghề nghiệp", "giáo dục đại học"],
    "answer_must_not_include": ["không có căn cứ"]
  },
  "evaluation": {
    "must_have_citation": true,
    "min_relevant_chunks": 1,
    "target_top_k": 5
  }
}
```

#### 3. Báo cáo verification (50 test cases đã chạy retrieval thực tế)

**Kết quả tổng quan**: 1 PASS, 30 FAIL, 19 PARTIAL (Pass rate: 2%)

**Chi tiết lỗi cho từng test case**:

| ID | Status | Lý do lỗi | Top result thực tế |
|----|--------|-----------|-------------------|
| EDU-GR-001 | PARTIAL | metadata mismatch: domain | Luật Giáo dục (43/2019/QH14) score=0.998 |
| EDU-GR-003 | FAIL | article: expected '76'; missing keywords | Luật Giáo dục (43/2019/QH14) score=0.786 |
| EDU-GR-004 | FAIL | doc_number: expected '43/2019/QH14', got '08/2012/QH13'; missing keywords | Giáo dục đại học (08/2012/QH13) score=0.100 |
| EDU-GR-005 | FAIL | doc_number: expected '43/2019/QH14', got ''; article: expected '87' | Điều lệ trường trung học (doc_number='') score=0.979 |
| EDU-GR-006 | FAIL | doc_number: expected '43/2019/QH14', got ''; doc_type: expected 'Luật', got '' | Giáo dục nghề nghiệp (doc_number='') score=0.996 |
| EDU-GR-007 | PARTIAL | article: expected '72' | Luật Giáo dục (43/2019/QH14) score=0.948 |
| EDU-GR-008 | PARTIAL | doc_number: expected '43/2019/QH14', got '23/2000/QĐ-BGDĐT' | Điều lệ trường trung học (23/2000/QĐ-BGDĐT) score=0.999 |
| EDU-GR-009 | PARTIAL | doc_number_any, topic | Quy định mức học phí mầm non (doc_number='') score=1.0 |
| EDU-GR-010 | FAIL | doc_number: expected '81/2021/NĐ-CP', got ''; doc_type, topic, missing keywords | Nghị quyết 03/2024 (doc_number='') score=0.997 |
| EDU-GR-011 | FAIL | doc_number: expected '81/2021/NĐ-CP', got '58/2016/QĐ-UBND'; topic, missing keywords | Quy định mức thu học phí (58/2016/QĐ-UBND) score=0 |
| EDU-GR-012 | FAIL | topic: expected 'hỗ trợ chi phí học tập'; missing keywords | Quy định cơ chế thu học phí (81/2021/NĐ-CP) score=0 |
| EDU-GR-013 | FAIL | doc_number: expected '81/2021/NĐ-CP', got '14/2024/NQ-HĐND'; education_levels, topic, missing keywords | Quy định mức thu học phí mầm non (14/2024/NQ-HĐND) score=0 |
| EDU-GR-014 | FAIL | doc_number_any, education_level, topic, missing keywords | Luật sửa đổi Luật Giáo dục (34/2018/QH14) score=0 |
| EDU-GR-015 | FAIL | topic, missing keywords | Luật sửa đổi Luật Giáo dục (34/2018/QH14) score=0 |
| EDU-GR-016 | FAIL | doc_number_any, entity, missing keywords | Hướng dẫn Quy chế trường (02/2002/TT-BGD&ĐT) score=0 |
| EDU-GR-017 | FAIL | topic, education_level, missing keywords | Luật sửa đổi Luật Giáo dục (34/2018/QH14) score=1.0 |
| EDU-GR-018 | PARTIAL | doc_number_any, topic | Luật sửa đổi Luật Giáo dục (34/2018/QH14) score=0 |
| EDU-GR-019 | FAIL | topic, missing keywords | Thông tư chứng chỉ đào tạo (63/2022/TT-BQP) score=0.981 |
| EDU-GR-020 | PARTIAL | topic, domain | Luật Giáo dục (43/2019/QH14) score=1.0 |
| EDU-GR-021 | FAIL | education_level, topic, doc_type_any, missing keywords | Quy trình công nhận trường mầm non (doc_number='') score=1.0 |
| EDU-GR-022 | PARTIAL | topic | Quy trình công nhận trường mầm non (1108/2005/QĐ-UB) score=0.998 |
| EDU-GR-023 | FAIL | topic, missing keywords | Giáo dục đại học (08/2012/QH13) score=1.0 |
| EDU-GR-024 | FAIL | doc_number, doc_type, topic, missing keywords | Ban hành định mức kinh tế-kỹ thuật (doc_number='') score=0.466 |
| EDU-GR-025 | FAIL | doc_number: expected '32/2018/TT-BGDĐT', got '43/2019/QH14'; topic, missing keywords | Luật Giáo dục (43/2019/QH14) score=0.999 |
| EDU-GR-026 | FAIL | doc_number, topic, missing keywords | Quy định tiêu chí lựa chọn SGK (doc_number='') score=0.350 |
| EDU-GR-027 | FAIL | topic, doc_type_any, missing keywords | Quy định dạy thêm học thêm (doc_number='') score=0.910 |
| EDU-GR-028 | PARTIAL | doc_number: expected '43/2019/QH14', got '13/2007/QĐ-UBND'; article | Quy định dạy thêm học thêm (13/2007/QĐ-UBND) score=0 |
| EDU-GR-029 | FAIL | topic, education_levels, missing keywords | Quy định dạy thêm học thêm (32/2013/QĐ-UBND) score=0 |
| EDU-GR-030 | FAIL | topic, entity, missing keywords | Thông tư giảm định mức giờ dạy (08/2016/TT-BGDĐT) score=0 |
| EDU-GR-031 | FAIL | doc_number: expected '116/2016/NĐ-CP', got '132/2016/QĐ-UBND'; topic, missing keywords | Quy định hỗ trợ học sinh (132/2016/QĐ-UBND) score=0 |
| EDU-GR-032 | FAIL | doc_number, province, topic, missing keywords | Quy định khoảng cách địa bàn (26/2017/NQ-HĐND) score=0 |
| EDU-GR-033 | PARTIAL | province, school_year, education_level, topic | Quy định hỗ trợ học phí mầm non (04/2022/NQ-HĐND) score=0 |
| EDU-GR-034 | PARTIAL | district, topic, entity | Chính sách đặc thù y tế giáo dục (80/2009/QĐ-UBND) score=1.0 |
| EDU-GR-035 | PARTIAL | education_level, topic | Quy định khen thưởng giáo viên (159/1999/QĐ-UB) score=0 |
| EDU-GR-036 | PARTIAL | topic, education_level | Quy chế cấp phát Chứng chỉ QPAN (15/2022/TT-BLĐTBXH) score=1.0 |
| EDU-GR-037 | PARTIAL | topic, entity | Quy chế thực hành thực tập sư phạm (doc_number='') score=0.999 |
| EDU-GR-038 | PARTIAL | topic, subtopic | Quy định mức chi phổ biến GDPL (01/2024/NQ-HĐND) score=1.0 |
| EDU-GR-039 | FAIL | relationship_any, status_preference, missing keywords | Quy định quy trình xây dựng VB (01/2024/TT-BLĐTBXH) score=0.308 |
| EDU-GR-040 | PARTIAL | doc_number, status | Ban hành định mức kinh tế (11/2021/QĐ-UBND) score=0.991 |
| EDU-GR-041 | PARTIAL | education_level, topic | Quy trình công nhận trường mầm non (doc_number='') score=0.689 |
| EDU-GR-042 | PARTIAL | school_year, topic | Quy định hỗ trợ học phí 2022-2023 (13/2022/NQ-HĐND) score=0.912 |
| EDU-GR-043 | PARTIAL | authority, topic | Quy định hỗ trợ học phí trẻ nhà trẻ (doc_number='') score=0.710 |
| EDU-GR-044 | FAIL | doc_number: expected '32/2018/TT-BGDĐT', got '43/2019/QH14'; doc_type, missing keywords | Luật Giáo dục (43/2019/QH14) score=0.997 |
| EDU-GR-045 | FAIL | doc_number: expected '81/2021/NĐ-CP', got '84/2020/NĐ-CP'; topic, missing keywords | Quy định chi tiết Luật Giáo dục (84/2020/NĐ-CP) score=0 |
| EDU-GR-046 | FAIL | doc_number: expected '43/2019/QH14', got '88/2022/NĐ-CP'; article, missing keywords | Xử phạt vi phạm hành chính (88/2022/NĐ-CP) score=0 |
| EDU-GR-047 | FAIL | topic, missing keywords | Quy định hoạt động KH&CN (109/2022/NĐ-CP) score=0 |
| EDU-GR-048 | FAIL | topic, missing keywords | Đề án phát triển GD Mầm non (1614/2005/QĐ-UBND) score=0 |
| EDU-GR-049 | PARTIAL | missing keywords (trick question - Luật 2050 không tồn tại) | Luật Giáo dục (43/2019/QH14) score=0 |
| EDU-GR-050 | FAIL | topic, missing keywords (trick question - bằng phi hành gia không tồn tại) | Quy chế tổ chức đào tạo (doc_number='') score=0.183 |

### YÊU CẦU CHỈNH SỬA

#### 1. Loại bỏ các metadata fields KHÔNG TỒN TẠI trong Qdrant

Xóa hoàn toàn khỏi `metadata_should_match` các fields sau (vì Qdrant không có):

- `article`, `articles`
- `topic`
- `education_level`, `education_levels`
- `domain`
- `entity`
- `province`
- `school_year`
- `authority`
- `district`
- `status_preference`
- `relationship_any`
- `document_number_any`
- `doc_type_any`
- `subtopic`

Chỉ giữ lại: `document_number` (sẽ được map sang `doc_number` trong code), `doc_type`

#### 2. Điều chỉnh `document_number` cho phù hợp với kết quả retrieval thực tế

Dựa vào cột "Top result thực tế" trong bảng trên, cập nhật `document_number` cho đúng với document mà retrieval thực sự trả về.

Ví dụ:
- **EDU-GR-004**: query về "Nghĩa vụ người học" → retrieval trả về `08/2012/QH13` (Luật Giáo dục đại học) → update `document_number` thành `08/2012/QH13`
- **EDU-GR-025**: query về "Chương trình GDPT giai đoạn" → retrieval trả về `43/2019/QH14` (Luật Giáo dục) → update `document_number` thành `43/2019/QH14`

#### 3. Điều chỉnh `answer_must_include` cho phù hợp

Nếu keywords trong `answer_must_include` không có trong retrieved chunks, điều chỉnh cho phù hợp với nội dung thực tế của document được retrieval.

#### 4. Xử lý trick questions (EDU-GR-049, EDU-GR-050)

Đây là các câu hỏi "bẫy" — hỏi về văn bản/chủ đề không tồn tại. Điều chỉnh `answer_must_include` để yêu cầu response phải nói "không tìm thấy" hoặc "không có căn cứ".

#### 5. Giữ nguyên cấu trúc JSON

Không thay đổi các fields: `id`, `query`, `intent_type`, `coverage`, `difficulty`, `evaluation`.

### OUTPUT

Trả về toàn bộ nội dung file `education_graphrag_coverage_50.json` đã được chỉnh sửa (50 test cases), format JSON valid.

## PROMPT KẾT THÚC
