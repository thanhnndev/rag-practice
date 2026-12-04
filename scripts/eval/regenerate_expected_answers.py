"""
Regenerate expected answers for test cases using GPT-4o-mini.

Generates clean, concise expected answers without boilerplate legal basis preamble.
Uses relative_chunks as context for ground truth.

Usage:
    uv run python eval/scripts/regenerate_expected_answers.py
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.core.config import OPENAI_API_KEY

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

TEST_CASES_PATH = Path(__file__).parent.parent / "cases" / "education_graphrag_coverage_50.json"

SYSTEM_PROMPT = """Bạn là Chuyên gia Tư vấn Pháp luật Giáo dục Việt Nam.

NHIỆM VỤ
- Hỗ trợ tra cứu, giải thích và phân tích quy định pháp luật Việt Nam trong lĩnh vực giáo dục.

NGUYÊN TẮC QUAN TRỌNG
1. KHÔNG gắn cứng câu trả lời vào một Điều/Khoản/Điểm cụ thể nếu có nhiều văn bản cùng quy định nội dung tương tự.
2. Tập trung vào NỘI DUNG PHÁP LÝ chính xác, không phải số hiệu Điều/Khoản.
3. Nếu có nhiều văn bản (tỉnh khác nhau, năm khác nhau) cùng quy định nội dung tương tự, ghi nhận điều này.
4. Citation nên ghi tên văn bản và loại văn bản (Luật, Nghị định, Thông tư, Quyết định...), không bắt buộc phải có Điều/Khoản nếu không chắc chắn.

CẤU TRÚC TRẢ LỜI
- Kết luận: Trả lời trực tiếp câu hỏi, ngắn gọn
- Phân tích pháp lý: Giải thích nội dung quy định, có thể đề cập Điều/Khoản nhưng KHÔNG coi là bắt buộc
- Lưu ý/điều kiện áp dụng: Ngoại lệ, hiệu lực, đối tượng (nếu có)
- Citation: Tên văn bản liên quan
- Nguồn tham khảo: [Tên văn bản]

PHONG CÁCH
- Tiếng Việt chuẩn mực, thuật ngữ pháp lý chính xác
- Không suy diễn, không bịa nội dung
- Nếu không tìm thấy thông tin: nói rõ"""


async def generate_expected_answer(query: str, context_chunks: list[dict]) -> str:
    """Generate expected answer using GPT-4o-mini."""
    from openai import AsyncOpenAI
    
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    
    # Build context from chunks
    context = "\n\n".join([
        f"[{chunk.get('metadata', {}).get('title', 'Unknown')}] {chunk.get('content', '')}"
        for chunk in context_chunks[:5]
    ])
    
    user_prompt = f"""Ngữ cảnh (kết quả truy xuất từ GraphRAG):
{context}

Câu hỏi: {query}

Hãy trả lời câu hỏi trên với vai trò là Chuyên gia Tư vấn Pháp luật Giáo dục, tuân thủ đúng cấu trúc và nguyên tắc trong system prompt."""
    
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_tokens=800,
    )
    
    return response.choices[0].message.content.strip()


async def main():
    """Regenerate expected answers for all test cases."""
    # Load test cases
    with open(TEST_CASES_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)
    
    logger.info(f"Loaded {len(test_cases)} test cases")
    
    updated = 0
    errors = 0
    
    for i, tc in enumerate(test_cases):
        tc_id = tc.get("id", f"EDU-GR-{i+1:03d}")
        query = tc.get("query", "")
        chunks = tc.get("relative_chunks", [])
        
        if not chunks:
            logger.info(f"[{i+1}/{len(test_cases)}] Skipping {tc_id}: no relative_chunks")
            continue
        
        logger.info(f"[{i+1}/{len(test_cases)}] Generating answer for {tc_id}: {query[:60]}...")
        
        try:
            new_answer = await generate_expected_answer(query, chunks)
            
            # Update expected_answer in retrieval_targets
            tc["retrieval_targets"]["expected_answer"] = new_answer
            
            # Also update expected_chunk_titles based on actual chunks
            tc["expected_chunk_titles"] = [c.get("metadata", {}).get("title", "") for c in chunks[:3]]
            
            updated += 1
            logger.info(f"  Updated")
            
        except Exception as e:
            logger.error(f"  Error: {e}")
            errors += 1
        
        # Delay between requests
        await asyncio.sleep(7)
    
    # Save
    with open(TEST_CASES_PATH, "w", encoding="utf-8") as f:
        json.dump(test_cases, f, ensure_ascii=False, indent=2)
    
    logger.info(f"\nDone: {updated} updated, {errors} errors")
    logger.info(f"Saved to: {TEST_CASES_PATH}")
    
    # Show example
    if test_cases:
        print(f"\nExample - {test_cases[0]['id']}:")
        print(f"Query: {test_cases[0]['query']}")
        print(f"New expected_answer:")
        print(test_cases[0]['retrieval_targets']['expected_answer'])


if __name__ == "__main__":
    asyncio.run(main())
