# Đánh giá câu trả lời (end-to-end)

50 câu golden set, mô hình trả lời và chấm: deepseek-flash.
Điểm correctness/faithfulness do LLM tự chấm, chưa được người kiểm duyệt.

| Nhóm | Số câu | retrieval_hit | citation_hit | amendment_hit | correctness | faithfulness | giây/câu |
|---|---|---|---|---|---|---|---|
| tất cả | 50 | 1.00 | 0.98 | 1.00 | 0.98 | 0.98 | 5.00 |
| amendment | 7 | 1.00 | 1.00 | 1.00 | 0.86 | 0.86 | 5.40 |
| citation | 8 | 1.00 | 1.00 | - | 1.00 | 1.00 | 6.54 |
| out_of_scope | 5 | - | - | - | 1.00 | 1.00 | 2.62 |
| semantic | 30 | 1.00 | 0.97 | - | 1.00 | 1.00 | 4.90 |

## Câu chưa đạt

- **semantic-10** — Con tôi học hết lớp 12 nhưng không dự thi tốt nghiệp trung học phổ thông thì cháu có được giấy tờ gì để sau này đi học nghề không?  
  correctness 1.0, citation False: Câu trả lời nêu đúng giấy chứng nhận hoàn thành chương trình giáo dục phổ thông và mục đích sử dụng để học giáo dục nghề nghiệp, phù hợp đáp án tham chiếu và đều có căn cứ trong ngữ cảnh (Luật 123/2025/QH15, Điều 1, Khoản 9).
- **amendment-40** — Quy định về "Đào tạo, bồi dưỡng nhà giáo" tại Điều 73 Luật Giáo dục 43/2019/QH14 đã được sửa đổi, bổ sung như thế nào?  
  correctness 0.0, citation True: Đáp án tham chiếu nêu Điều 73 được sửa đổi, bổ sung bởi Điều 1 văn bản 123/2025/QH15, nhưng câu trả lời lại khẳng định Điều 73 bị bãi bỏ toàn bộ và không ghi nhận nội dung sửa đổi — trái với đáp án tham chiếu; đồng thời câu trả lời còn bịa thêm chi tiết 'khoản 31 Điều 1 Luật 123/2025/QH15 quy định bãi bỏ Điều 73' trong khi ngữ cảnh chỉ ghi 'Bãi bỏ Điều 73' mà không nêu rõ cơ chế/vị trí như vậy.
