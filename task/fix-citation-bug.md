# Task: Fix Citation Bug (Wrong Article Reference)

**Ngày tạo:** 2026-05-08  
**Độ ưu tiên:** High  
**Branch gợi ý:** `fix/citation-accuracy`

---

## Mô Tả Vấn Đề

Khi model trả lời, citation có thể **trỏ sai điều luật**.

**Ví dụ cụ thể:**
- Điều 4 là điều sửa đổi, bổ sung nội dung của Điều 1 và Điều 2.
- Hệ thống retrieve đúng chunk của **Điều 4**.
- Nhưng model cite **Điều 1** — vì nội dung bên trong chunk Điều 4 đề cập nhiều lần "Điều 1 được sửa đổi như sau...".

---

## Phân Tích Gốc Rễ (Root Cause)

### Nguyên nhân 1 — `breadcrumb` bị nhúng vào `content`, không có field riêng 🔴

**File:** `src/ingest/md_chunker.py` — `_create_payload()`

```python
def _create_payload(self, breadcrumb, content, doc_metadata):
    full_text = f"{breadcrumb}\n{content}"  # breadcrumb nằm TRONG content
    return {
        "content": full_text,
        "metadata": {**doc_metadata, "breadcrumb": breadcrumb}
    }
```

**File:** `src/agent/tools.py` — `_format_search_response()`

```python
formatted_output += f"TITLE: {meta.get('title', 'Unknown Title')}\n"
# breadcrumb KHÔNG được hiển thị riêng
formatted_output += f"CONTENT: {content[:1000]}...\n"  # breadcrumb nằm lẫn ở đây
```

LLM nhận được:
```
TITLE: Thông tư 12/2024/TT-BGDĐT
CONTENT: [Thông tư 12/2024] > Chương I > Điều 4
Điều 4. Sửa đổi, bổ sung:
  1. Khoản 1 Điều 1 được sửa đổi như sau: "..."
  2. Điều 2 được bổ sung như sau: "..."
```

→ LLM thấy "Điều 1", "Điều 2" xuất hiện nhiều lần trong body → **cite nhầm Điều 1**.

---

### Nguyên nhân 2 — System prompt không hướng dẫn cite theo SOURCE 🔴

**File:** `src/agent/agent.py` + `src/agent/streaming.py` — `SYSTEM_PROMPT`

```
# Rule 1 hiện tại:
"Chỉ sử dụng tên văn bản và số điều (Ví dụ: [Nghị định 01/2023 > Điều 5])"
```

Không có quy tắc nào nói rõ:
- Cite theo **điều luật nguồn** (điều chứa đoạn trích), không phải điều được nhắc đến bên trong nội dung.
- Khi Điều 4 sửa đổi Điều 1, citation phải là `Điều 4`, không phải `Điều 1`.

---

### Nguyên nhân 3 — Deduplication loại nhầm chunk Điều 4 🟠

**File:** `src/graphrag/fusion_engine.py` — `deduplicate_results()`

```python
contents = [result.content for result in results]   # so sánh TOÀN BỘ content
# ...
if similarity_matrix[i][j] > similarity_threshold:  # 0.8
    if results[i].score >= results[j].score:
        keep_indices.discard(j)
```

**Kịch bản nguy hiểm:**
- Chunk **Điều 4** chứa toàn bộ nội dung mới của Điều 1 và Điều 2 (vì Điều 4 là điều sửa đổi).
- Chunk **Điều 1** (bản gốc) có nội dung tương tự → TF-IDF cosine > 0.8.
- Nếu Điều 1 có score cao hơn → **Điều 4 bị xóa**.
- LLM chỉ thấy Điều 1 → cite Điều 1 dù thông tin mới đang nằm ở Điều 4.

---

## Checklist

- [x] Fix A — `tools.py`: Tách `breadcrumb` thành field `SOURCE` riêng biệt
- [x] Fix B — `agent.py` + `streaming.py`: Cập nhật system prompt rule #1
- [x] Fix C — `fusion_engine.py`: Dedup theo breadcrumb, không dedup khi nguồn điều khác nhau
- [x] Kiểm tra lại streaming.py có SYSTEM_PROMPT riêng không (có — cần cập nhật cả 2)
- [x] Test với query có điều sửa đổi

---

## Fix A — `tools.py`: Tách `SOURCE` ra khỏi `CONTENT`

**File:** `src/agent/tools.py`  
**Hàm:** `_format_search_response()`

```python
def _format_search_response(query: str, response) -> str:
    if not response.results:
        return f"No relevant legal regulations found matching your query: '{query}'"

    formatted_output = (
        f"I found {response.total_results} relevant legal snippets "
        f"for your query: '{query}'\n"
        f"(Search type: {response.search_type}, Time: {response.execution_time:.3f}s)\n\n"
    )

    for i, res in enumerate(response.results):
        meta = res.get("metadata", {})
        content = res.get("content", "")
        score = res.get("score", 0)
        breadcrumb = meta.get("breadcrumb", "")

        # Loại breadcrumb ra khỏi content để tránh lặp và nhầm lẫn cho LLM
        clean_content = content
        if breadcrumb and content.startswith(breadcrumb):
            clean_content = content[len(breadcrumb):].lstrip("\n")

        formatted_output += f"--- RESULT {i+1} (Score: {score:.4f}) ---\n"
        formatted_output += f"TITLE: {meta.get('title', 'Unknown Title')}\n"
        formatted_output += f"SOURCE: {breadcrumb}\n"                          # ← THÊM MỚI
        formatted_output += f"STATUS: {meta.get('status', 'N/A')} | SCOPE: {meta.get('scope', 'N/A')}\n"
        formatted_output += f"URL: {meta.get('link', 'N/A')}\n"
        formatted_output += f"CONTENT: {clean_content[:1000]}...\n\n"          # ← không breadcrumb

    return formatted_output
```

**Lý do:** LLM cần thấy rõ **nguồn của chunk là điều nào** trước khi đọc nội dung, thay vì tự suy đoán từ dòng đầu content.

---

## Fix B — `agent.py` + `streaming.py`: Cập nhật System Prompt

**File:** `src/agent/agent.py` và `src/agent/streaming.py`  
**Vị trí:** Biến `SYSTEM_PROMPT`, **Rule #1**

> [!IMPORTANT]
> Cả 2 file đều định nghĩa `SYSTEM_PROMPT` riêng biệt. Phải cập nhật **cả hai**.

```diff
- 1. TRÍCH DẪN NGHIÊM NGẶT: Mọi thông tin pháp lý bạn cung cấp PHẢI kèm theo trích dẫn
-    chính xác từ công cụ 'search_legal_knowledge'. Chỉ sử dụng tên văn bản và số điều 
-    (Ví dụ: [Nghị định 01/2023 > Điều 5]). TUYỆT ĐỐI KHÔNG chèn Link URL trực tiếp 
-    vào đoạn văn bản trả lời.

+ 1. TRÍCH DẪN NGHIÊM NGẶT: Mọi thông tin pháp lý PHẢI kèm trích dẫn từ kết quả tìm kiếm.
+    - Luôn trích dẫn theo trường SOURCE của kết quả (ví dụ: [Thông tư 12/2024 > Chương I > Điều 4]).
+    - KHÔNG được cite theo điều luật được ĐỀ CẬP BÊN TRONG nội dung — chỉ cite điều luật
+      là NGUỒN của đoạn trích (tức là điều trong trường SOURCE).
+    - Ví dụ quan trọng: Nếu SOURCE là "Điều 4" nhưng CONTENT nói "Điều 1 được sửa đổi 
+      như sau...", thì citation PHẢI là [Văn bản > Điều 4], KHÔNG phải [Văn bản > Điều 1],
+      vì thông tin đang được trích từ Điều 4 (điều sửa đổi), không phải Điều 1 (điều cũ).
+    - TUYỆT ĐỐI KHÔNG chèn URL trực tiếp vào đoạn văn.
```

---

## Fix C — `fusion_engine.py`: Dedup thông minh theo Breadcrumb

**File:** `src/graphrag/fusion_engine.py`  
**Hàm:** `deduplicate_results()`

```python
def deduplicate_results(
    self,
    results: List[RetrievalResult],
    similarity_threshold: float = 0.8
) -> List[RetrievalResult]:
    if len(results) <= 1:
        return results

    # Loại breadcrumb ra trước khi so sánh content
    # Tránh trường hợp chunk "Điều 4 sửa đổi Điều 1" bị coi là trùng với chunk "Điều 1"
    def get_comparable_content(r: RetrievalResult) -> str:
        breadcrumb = r.metadata.get("breadcrumb", "")
        if breadcrumb and r.content.startswith(breadcrumb):
            return r.content[len(breadcrumb):].strip()
        return r.content

    contents = [get_comparable_content(r) for r in results]

    try:
        vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words=None,
            ngram_range=(1, 3),
            max_features=1000
        )
        tfidf_matrix = vectorizer.fit_transform(contents)
        similarity_matrix = cosine_similarity(tfidf_matrix)

        keep_indices = set(range(len(results)))

        for i in range(len(results)):
            if i not in keep_indices:
                continue
            for j in range(i + 1, len(results)):
                if j not in keep_indices:
                    continue

                if similarity_matrix[i][j] > similarity_threshold:
                    # Nếu breadcrumb khác nhau → đây là 2 điều luật khác nhau
                    # dù content tương tự (vd: Điều 4 sửa đổi Điều 1)
                    # → GIỮ CẢ HAI để LLM có đủ context về cả nguồn và nội dung sửa đổi
                    bc_i = results[i].metadata.get("breadcrumb", "")
                    bc_j = results[j].metadata.get("breadcrumb", "")
                    if bc_i != bc_j:
                        continue  # không dedup — điều luật khác nhau

                    # Cùng breadcrumb (thực sự trùng lặp) → loại score thấp hơn
                    if results[i].score >= results[j].score:
                        keep_indices.discard(j)
                    else:
                        keep_indices.discard(i)

        filtered_results = [results[i] for i in sorted(keep_indices)]
        logger.debug(f"Deduplication: {len(results)} -> {len(filtered_results)} results")
        return filtered_results

    except Exception as e:
        logger.warning(f"Deduplication failed: {e}, returning original results")
        return results
```

---

## Files Cần Thay Đổi

| File | Fix | Thay đổi |
|---|---|---|
| `src/agent/tools.py` | A | `_format_search_response()`: thêm field `SOURCE`, tách breadcrumb khỏi content |
| `src/agent/agent.py` | B | `SYSTEM_PROMPT` rule #1: hướng dẫn cite theo SOURCE, không cite điều trong body |
| `src/agent/streaming.py` | B | `SYSTEM_PROMPT` rule #1: cập nhật giống `agent.py` |
| `src/graphrag/fusion_engine.py` | C | `deduplicate_results()`: không dedup khi breadcrumb khác nhau |

---

## Verification

```bash
# Test thủ công với query về điều sửa đổi
uv run python -c "
import asyncio
from src.agent.tools import async_search_legal_knowledge

query = 'Điều kiện thăng hạng giáo viên tiểu học theo thông tư mới nhất'
result = asyncio.run(async_search_legal_knowledge(query))
print(result)
# Kiểm tra: field SOURCE phải xuất hiện trong output
# Kiểm tra: content không bắt đầu bằng breadcrumb nữa
assert 'SOURCE:' in result, 'SOURCE field missing!'
print('OK: SOURCE field present')
"
```

**Kiểm tra thủ công với LLM:**
1. Hỏi về một điều sửa đổi (ví dụ: "Thông tư 01/2021 sửa đổi điều nào của Thông tư 08/2019")
2. Model phải cite theo điều sửa đổi (Điều trong Thông tư 01/2021), không cite điều bị sửa đổi (Điều trong Thông tư 08/2019)
