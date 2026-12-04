"""
Seed FAQ collection with common legal education queries.

Creates semantic FAQ entries in Qdrant for fast shortcut responses.
Covers chitchat, howto, and common legal education queries.

Usage:
    uv run python eval/scripts/seed_faq_collection.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from qdrant_client import QdrantClient, models
from src.services.embedder import Embedder

FAQ_COLLECTION = os.getenv("FAQ_COLLECTION", "faq_kb_openai")

FAQ_ENTRIES = [
    # Chitchat
    {
        "question": "Xin chào, bạn là ai?",
        "answer": "Xin chào! Tôi là Trợ lý Tư vấn Pháp luật Giáo dục Việt Nam. Tôi có thể hỗ trợ bạn tra cứu, giải thích và phân tích các quy định pháp luật trong lĩnh vực giáo dục. Bạn cần hỗ trợ gì?",
        "intent": "CHITCHAT",
    },
    {
        "question": "Cảm ơn bạn đã giúp đỡ!",
        "answer": "Không có gì! Nếu bạn còn câu hỏi nào khác về pháp luật giáo dục, đừng ngần ngại hỏi tôi nhé.",
        "intent": "CHITCHAT",
    },
    {
        "question": "Bạn có thể làm gì?",
        "answer": "Tôi có thể hỗ trợ bạn:\n- Tra cứu văn bản pháp luật giáo dục (Luật, Nghị định, Thông tư, Quyết định)\n- Giải thích quy định về học phí, tuyển sinh, bằng cấp, giáo viên\n- Phân tích chính sách học sinh sinh viên\n- Tư vấn về xử phạt trong giáo dục\n\nBạn cần hỗ trợ vấn đề gì?",
        "intent": "CHITCHAT",
    },
    # Howto / Procedure
    {
        "question": "Làm thế nào để xin miễn giảm học phí?",
        "answer": "Để xin miễn giảm học phí, bạn cần:\n1. Xác định đối tượng: Học sinh thuộc diện hộ nghèo, cận nghèo, khuyết tật, hoặc thuộc diện chính sách\n2. Chuẩn bị hồ sơ: Đơn xin miễn giảm, giấy xác nhận đối tượng (giấy hộ nghèo, giấy khuyết tật...)\n3. Nộp hồ sơ tại cơ sở giáo dục nơi theo học\n4. Cơ sở giáo dục xét duyệt và trình cơ quan có thẩm quyền phê duyệt\n\nCăn cứ: Nghị định 81/2021/NĐ-CP và các văn bản hướng dẫn.",
        "intent": "HOWTO",
    },
    {
        "question": "Làm thế nào để xin nghỉ phép cho giáo viên?",
        "answer": "Giáo viên xin nghỉ phép cần:\n1. Làm đơn xin nghỉ phép gửi Hiệu trưởng\n2. Nêu rõ lý do và thời gian nghỉ\n3. Bàn giao công tác giảng dạy (nếu nghỉ dài ngày)\n4. Chờ phê duyệt\n\nCăn cứ: Bộ luật Lao động 2019 và Quy chế tổ chức hoạt động của cơ sở giáo dục.",
        "intent": "HOWTO",
    },
    {
        "question": "Thủ tục thành lập trường tư thục?",
        "answer": "Thủ tục thành lập trường tư thục gồm:\n1. Lập hồ sơ đề án thành lập trường\n2. Nộp hồ sơ tại Sở GD&ĐT (mầm non, phổ thông) hoặc Bộ GD&ĐT (đại học)\n3. Thẩm định điều kiện: đất đai, cơ sở vật chất, đội ngũ giáo viên, tài chính\n4. Quyết định cho phép thành lập\n\nCăn cứ: Luật Giáo dục 2019, Nghị định 46/2017/NĐ-CP.",
        "intent": "HOWTO",
    },
    # Common legal queries
    {
        "question": "Luật Giáo dục 2019 có hiệu lực từ khi nào?",
        "answer": "Luật Giáo dục số 43/2019/QH14 được Quốc hội thông qua ngày 14/6/2019 và có hiệu lực thi hành từ ngày 01/7/2020.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Học sinh tiểu học có phải đóng học phí không?",
        "answer": "Học sinh tiểu học trường công lập KHÔNG phải đóng học phí. Đây là chính sách miễn học phí cho giáo dục tiểu học công lập theo Luật Giáo dục 2019.\n\nTuy nhiên, phụ huynh có thể phải đóng các khoản phí khác như: tiền bán trú, tiền đồng phục, tiền hoạt động ngoài giờ...",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Giáo viên hợp đồng có được hưởng chế độ như viên chức không?",
        "answer": "Giáo viên hợp đồng KHÔNG được hưởng đầy đủ chế độ như viên chức. Tuy nhiên, giáo viên hợp đồng vẫn được:\n- Hưởng lương theo thỏa thuận trong hợp đồng\n- Đóng BHXH, BHYT, BHTN theo quy định\n- Tham gia đào tạo, bồi dưỡng\n\nCăn cứ: Luật Viên chức 2010, Bộ luật Lao động 2019.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Văn bản pháp luật giáo dục nào cao nhất?",
        "answer": "Trong hệ thống văn bản pháp luật giáo dục, thứ tự hiệu lực pháp lý từ cao xuống thấp:\n1. Luật Giáo dục (Quốc hội ban hành)\n2. Nghị định của Chính phủ\n3. Thông tư của Bộ trưởng Bộ GD&ĐT\n4. Quyết định của UBND tỉnh/thành phố\n5. Văn bản của Sở GD&ĐT\n\nVăn bản cấp dưới không được trái với văn bản cấp trên.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Nghị định 81 về học phí có hiệu lực không?",
        "answer": "Nghị định 81/2021/NĐ-CP về học phí có hiệu lực từ ngày 15/10/2021. Tuy nhiên, một số nội dung đã được sửa đổi, bổ sung bởi các văn bản sau này. Bạn cần kiểm tra tính cập nhật của văn bản tại thời điểm áp dụng.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Điều kiện để trở thành giáo viên tiểu học?",
        "answer": "Theo Luật Giáo dục 2019, tiêu chuẩn giáo viên tiểu học:\n1. Có bằng cử nhân sư phạm tiểu học trở lên\n2. Đạt chuẩn chức danh nghề nghiệp\n3. Có sức khỏe, lý lịch rõ ràng\n4. Có phẩm chất, đạo đức tốt\n\nCăn cứ: Điều 72 Luật Giáo dục 2019.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Dạy thêm có bị cấm không?",
        "answer": "Dạy thêm KHÔNG bị cấm hoàn toàn, nhưng phải tuân thủ quy định:\n1. Phải có đăng ký với cơ quan quản lý giáo dục\n2. Không dạy thêm nội dung đã học chính khóa\n3. Không ép buộc học sinh học thêm\n4. Không dạy thêm trong giờ học chính khóa\n5. Mức thu học thêm theo quy định của địa phương\n\nCăn cứ: Thông tư 17/2012/TT-BGDĐT và các văn bản địa phương.",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Bằng đại học có giá trị vĩnh viễn không?",
        "answer": "Bằng đại học do cơ sở giáo dục đại học cấp có giá trị sử dụng vĩnh viễn trên toàn quốc. Tuy nhiên, chứng chỉ hành nghề, chứng chỉ bồi dưỡng có thể có thời hạn hiệu lực.\n\nCăn cứ: Luật Giáo dục đại học 2012 (sửa đổi 2018).",
        "intent": "LEGAL_EDU",
    },
    {
        "question": "Chính sách hỗ trợ học sinh vùng dân tộc thiểu số?",
        "answer": "Học sinh vùng dân tộc thiểu số được hưởng:\n1. Miễn giảm học phí\n2. Hỗ trợ chi phí học tập (Nghị định 116/2016/NĐ-CP)\n3. Hỗ trợ tiền ăn, ở nội trú\n4. Ưu tiên tuyển sinh\n5. Học bổng khuyến khích\n\nCăn cứ: Nghị định 116/2016/NĐ-CP, Luật Giáo dục 2019.",
        "intent": "LEGAL_EDU",
    },
]


def seed_faq_collection():
    """Seed FAQ collection with common legal education queries."""
    qdrant_host = os.getenv("QDRANT_HOST", "http://qdrant:27453")
    url = qdrant_host if qdrant_host.startswith("http") else f"http://{qdrant_host}"
    api_key = os.getenv("QDRANT_API_KEY") or None

    client = QdrantClient(url=url, api_key=api_key)
    embedder = Embedder()

    # Create collection if not exists
    try:
        client.get_collection(FAQ_COLLECTION)
        print(f"Collection '{FAQ_COLLECTION}' exists. Clearing...")
        client.delete_collection(FAQ_COLLECTION)
    except Exception:
        pass

    # Create collection
    vector_size = len(embedder.embed_query("test"))
    client.create_collection(
        collection_name=FAQ_COLLECTION,
        vectors_config=models.VectorParams(
            size=vector_size,
            distance=models.Distance.COSINE,
        ),
    )
    print(f"Created collection '{FAQ_COLLECTION}' with vector size {vector_size}")

    # Insert FAQ entries
    points = []
    for i, entry in enumerate(FAQ_ENTRIES):
        question_vec = embedder.embed_query(entry["question"])
        points.append(
            models.PointStruct(
                id=i + 1,
                vector=question_vec,
                payload={
                    "question": entry["question"],
                    "answer": entry["answer"],
                    "intent": entry["intent"],
                },
            )
        )

    client.upsert(collection_name=FAQ_COLLECTION, points=points)
    print(f"Inserted {len(points)} FAQ entries")

    # Verify
    info = client.get_collection(FAQ_COLLECTION)
    print(f"Collection points count: {info.points_count}")


if __name__ == "__main__":
    seed_faq_collection()
