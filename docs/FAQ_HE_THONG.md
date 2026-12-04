# FAQ hệ thống EduRAG

Câu hỏi thường gặp khi bảo vệ dự án. Số liệu lấy từ [evals/retrieval_report.md](../evals/retrieval_report.md)
(45 câu, mỗi câu có đúng một Điều đúng).

## A. Tổng quan

**RAG là gì, vì sao không hỏi thẳng LLM?**
LLM không biết chắc văn bản mới, hay nhớ nhầm số Điều và không đưa được nguồn. RAG tìm đoạn luật liên quan
trước, rồi yêu cầu mô hình chỉ trả lời dựa trên đoạn đó và trích dẫn.

**"Advanced RAG" ở đây khác RAG cơ bản chỗ nào?**
RAG cơ bản: cắt theo độ dài, embedding, lấy top-k, đưa vào LLM. Hệ thống này thêm: chunk theo cấu trúc luật,
phân tích truy vấn, tìm lai dense + BM25, rerank, mở rộng lên cả Điều, mở rộng theo đồ thị sửa đổi.

## B. Chunking và dữ liệu

**Vì sao chunk theo Điều/Khoản mà không cắt cố định?**
Điều, Khoản là đơn vị nghĩa và đơn vị trích dẫn. Cắt cố định dễ chặt đôi một Khoản hoặc trộn hai Điều, khiến
trích dẫn sai.

**Chunk lớn bao nhiêu? Có overlap không?**
Mục tiêu tối đa khoảng 1.500 ký tự phần nội dung (thêm đường dẫn vị trí ở đầu). Điều ngắn giữ nguyên; Điều dài
chia theo nhóm Khoản; Khoản quá dài mới chia nhỏ tiếp. Không dùng overlap kiểu cửa sổ trượt: ngữ cảnh được giữ
bằng đường dẫn vị trí, câu dẫn lặp lại và việc lấy lại cả Điều.

**Cha–con (small-to-big) là gì?**
Tìm trên đơn vị nhỏ (nhóm Khoản) cho chính xác, nhưng đưa cho LLM đơn vị lớn (cả Điều) cho đủ ý. Điều dài quá
4.000 ký tự thì chỉ đưa chunk tìm được.

**Vì sao chỉ khoảng 1.100 chunk?**
Mục đích demo, tiết kiệm token. Luật giáo dục được ưu tiên, sau đó đến văn bản liên quan.

## C. Embedding, BM25, hybrid

**Dense (embedding) làm gì?**
Biến câu và đoạn luật thành vector 1.536 chiều (`text-embedding-3-small`), so độ gần bằng cosine. Tìm được theo
nghĩa: "giáo viên được làm gì" khớp với "Quyền của nhà giáo" dù khác chữ.

**Dense yếu ở đâu?**
Ký hiệu cần khớp chính xác như "Điều 42", "124/2025/QH15". Ở nhóm câu trích dẫn, dense đạt hit@5 = 0.

**BM25 (sparse) làm gì?**
Chấm điểm theo từ khoá: từ xuất hiện nhiều trong đoạn và hiếm trong toàn kho thì điểm cao; đoạn dài bị chuẩn
hoá (k1 = 1,2; b = 0,75). Tiếng Việt được tách theo âm tiết và cặp âm tiết, ví dụ "giáo", "dục", "giáo dục",
nên không cần bộ tách từ riêng.

**Vì sao hybrid?**
Hai cách bù cho nhau: dense hiểu nghĩa, BM25 bắt đúng thuật ngữ. Trên golden set, hit@1 tăng 0,47 → 0,60,
hit@5 tăng 0,69 → 0,80; riêng câu ngữ nghĩa hit@1 tăng 0,70 → 0,83. Lưu ý: hit@3 toàn bộ gần như không đổi
(0,69 → 0,67), hybrid không thắng ở mọi chỉ số.

**RRF là gì, sao không cộng điểm?**
Điểm cosine và BM25 khác thang đo. Reciprocal Rank Fusion chỉ dùng thứ hạng: mỗi danh sách cộng 1/(k + hạng).
Ở đây k = 30; k nhỏ thì các hạng đầu được trọng số cao hơn.

**Chỉ hybrid đã đủ với câu trích dẫn chưa?**
Chưa (hit@5 = 0,12). Phải phân tích truy vấn: nhận ra số hiệu, tên luật, số Điều rồi lọc theo metadata. Bước này
đưa hit@1 toàn bộ từ 0,60 lên 0,89.

## D. Top-k và rerank

**Các con số top-k trong hệ thống?**

| Giai đoạn | Số lượng |
|---|---|
| Mỗi nhánh dense và BM25 lấy trước khi hợp nhất | 60 |
| Ứng viên sau RRF | 30 (thêm tối đa 15 nếu câu hỏi nêu rõ văn bản) |
| Điều được trích dẫn đích danh, ghim lên đầu | tối đa 3 chunk |
| Giữ lại sau rerank (gồm cả chunk ghim) | 10 |
| Gộp theo Điều, đưa vào LLM | 5 Điều |

**Vì sao đưa 5 Điều cho LLM?**
Với rerank, hit@3 và hit@5 đều đạt 1,00 trên golden set, nên 5 là mức có dư cho câu hỏi cần nhiều Điều. Nhiều
hơn thì tốn token và thêm nhiễu.

**Vì sao 30 ứng viên, k = 30 của RRF?**
Chọn theo kinh nghiệm, **chưa tối ưu bằng thực nghiệm**. Hướng làm tiếp: chạy quét nhiều giá trị trên golden set.

**Vì sao lấy 10 rồi gộp còn 5?**
Nhiều chunk có thể thuộc cùng một Điều. Lấy dư để sau khi gộp vẫn đủ 5 Điều khác nhau.

**Rerank làm gì, khác embedding thế nào?**
Embedding mã hoá câu hỏi và đoạn luật riêng rẽ: nhanh, tìm được trên toàn kho. Reranker (cross-encoder) đọc
cả cặp cùng lúc: chính xác hơn nhưng chậm, nên chỉ chạy trên vài chục ứng viên. hit@1 tăng 0,89 → 0,96.

**Cohere lỗi hoặc hết lượt thì sao?**
Giữ nguyên thứ tự hybrid, hệ thống vẫn trả lời.

## E. Chỉ số đánh giá

Ví dụ: Điều đúng nằm ở hạng 2 trong 5 kết quả.

| Chỉ số | Nghĩa | Ví dụ |
|---|---|---|
| hit@k | Có ít nhất một kết quả đúng trong k đầu | hit@1 = 0, hit@3 = 1 |
| Recall@k | Tỉ lệ kết quả đúng tìm được trong tổng số đúng | recall@5 = 1/1 |
| Precision@k | Tỉ lệ kết quả đúng trong k kết quả trả về | precision@5 = 1/5 |
| MRR | Trung bình của 1/hạng kết quả đúng đầu tiên | 1/2 = 0,5 |

**Precision của hệ thống là bao nhiêu?**
Mỗi câu chỉ có một Điều đúng nên recall@k = hit@k và precision@k = hit@k / k:

| Chiến lược | Recall@5 | Precision@5 (tối đa 0,20) |
|---|---|---|
| Dense | 0,69 | 0,14 |
| Hybrid | 0,80 | 0,16 |
| Phân tích truy vấn | 0,98 | 0,20 |
| Rerank | 1,00 | 0,20 |

Precision@1 bằng hit@1 (0,96 khi có rerank).

**Precision@5 chỉ 0,20 có thấp không?**
Đó là mức trần khi chỉ có một đáp án trong 5 vị trí. Các Điều còn lại có thể vẫn liên quan nhưng golden set
không gán nhãn, nên ở đây hit@k và MRR phản ánh tốt hơn.

**Faithfulness, answer relevancy, context precision?**
Là chỉ số chất lượng câu trả lời và ngữ cảnh (kiểu RAGAS). Faithfulness đã đo: 0,98 trên 50 câu golden set, và
được chấm tự động cho từng câu trả lời khi chat. Answer relevancy và context precision **chưa đo**.

**Hệ thống có tự kiểm tra câu trả lời không?**
Có. Sau khi trả lời xong, một lượt gọi LLM chạy nền đối chiếu câu trả lời với ngữ cảnh đã truy xuất, chấm
faithfulness (0 / 0,5 / 1) kèm lý do và ghi vào Langfuse. Người dùng không phải chờ. Giới hạn: chỉ ghi nhận,
không sửa hay chặn câu trả lời; cùng một mô hình vừa trả lời vừa chấm; câu chào hỏi, từ chối không được chấm.

**Golden set tạo thế nào?**
50 câu: câu ngữ nghĩa do DeepSeek viết từ một Điều cụ thể; câu trích dẫn và sửa đổi tạo theo mẫu từ dữ liệu và
đồ thị; 5 câu ngoài phạm vi. Chưa có người am hiểu luật duyệt, nên số liệu dùng để so sánh chiến lược.

## F. Pháp luật: đồ thị, hiệu lực, sửa đổi

**Neo4j dùng làm gì khi đã có vector?**
Vector không biết "A sửa đổi B". Đồ thị lưu quan hệ giữa văn bản và giữa các Điều, nên khi lấy một Điều đã bị
sửa, hệ thống kèm luôn nội dung sửa đổi.

**Quan hệ được trích xuất bằng kỹ thuật gì?**
Graph-augmented retrieval: đồ thị được dựng từ metadata và luật trích xuất theo cấu trúc pháp lý, nên kiểm chứng
được và không tốn token. Quan hệ giữa văn bản lấy từ metadata của bộ dữ liệu (thu thập từ vbpl.vn); quan hệ giữa
các Điều do regex đọc câu lệnh "Sửa đổi, bổ sung / Thay thế / Bãi bỏ … điểm, khoản, Điều" ngoài phần trích trong
ngoặc kép, rồi xác định văn bản bị sửa từ số hiệu, tiêu đề điều hoặc tên văn bản. Không dùng LLM.

**Xử lý văn bản hết hiệu lực?**
Tình trạng và ngày hiệu lực đi kèm mỗi kết quả; prompt yêu cầu ghi chú khi hết hiệu lực. Câu hỏi "tại thời điểm
năm 2018" chỉ lấy văn bản đã có hiệu lực trước thời điểm đó. Hạn chế: bộ lọc chưa xét ngày hết hiệu lực.

**Vì sao ba cơ sở dữ liệu?**
Qdrant tìm kiếm, PostgreSQL giữ toàn văn Điều và dữ liệu ứng dụng, Neo4j giữ quan hệ.

## G. LLM, agent, vận hành

**Làm sao hạn chế bịa đặt?**
Prompt chỉ cho dùng kết quả tìm kiếm, bắt buộc trích dẫn, từ chối ngoài phạm vi, cảnh báo khi văn bản được hỏi
không có trong dữ liệu. Giảm rủi ro nhưng không loại bỏ hoàn toàn.

**Agent làm gì?**
Pydantic AI điều khiển DeepSeek: gọi công cụ `search_legal_knowledge`, giữ lịch sử hội thoại, stream câu trả lời.

**Hệ thống có FAQ cache trả lời sẵn không?**
Mã có sẵn đường tắt FAQ, nhưng hiện **chưa nạp dữ liệu FAQ** nên không hoạt động; mọi câu hỏi pháp luật đều đi qua
truy xuất.

**Theo dõi hệ thống bằng gì?**
Langfuse: mỗi câu hỏi là một trace gốc `chat` gồm định tuyến, truy xuất, gọi mô hình và tự kiểm tra; kèm độ trễ,
token, điểm faithfulness và phản hồi người dùng.

**Vì sao không fine-tune?**
Luật thay đổi liên tục: RAG chỉ cần nạp lại dữ liệu và trích dẫn được nguồn.
