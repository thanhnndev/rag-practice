#!/usr/bin/env python3
"""Create a LangSmith evaluation dataset with Vietnamese legal QA pairs.

Loads ≥20 Vietnamese education law question-answer pairs into a LangSmith dataset
named "luat-giao-duc-qa-v1" for RAG pipeline quality evaluation.

Usage:
    python scripts/create_eval_dataset.py

Exits 0 on success. Exits 0 with a message if LANGSMITH_API_KEY is not set.
"""

import os
import sys

# ---------------------------------------------------------------------------
# QA Pairs — diverse Vietnamese education law topics
# ---------------------------------------------------------------------------
QA_PAIRS: list[dict] = [
    # --- Học phí (Tuition fees) ---
    {
        "inputs": {"question": "Quy định về mức thu học phí đối với giáo dục đại học công lập được thực hiện như thế nào?"},
        "outputs": {"expected_answer": (
            "Mức thu học phí đối với cơ sở giáo dục đại học công lập được thực hiện theo "
            "nguyên tắc tự chủ tài chính. Các cơ sở giáo dục đại học tự xác định mức thu học "
            "phí trên cơ sở đảm bảo chi phí đào tạo, phù hợp với chất lượng đào tạo và khả "
            "năng chi trả của người học, đồng thời công khai minh bạch. Mức học phí cụ thể "
            "do Hội đồng trường hoặc Hiệu trưởng quyết định theo quy định của Luật Giáo dục "
            "2019 và Nghị định 81/2021/NĐ-CP về cơ chế thu, quản lý học phí."
        )},
    },
    {
        "inputs": {"question": "Những đối tượng nào được miễn giảm học phí theo Luật Giáo dục?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019 và Nghị định 81/2021/NĐ-CP, các đối tượng được miễn "
            "học phí bao gồm: trẻ em mẫu giáo 5 tuổi; học sinh tiểu học trường công lập; "
            "học sinh, sinh viên là người dân tộc thiểu số thuộc hộ nghèo, hộ cận nghèo; "
            "học sinh, sinh viên là con liệt sĩ, con thương binh, con bệnh binh; học sinh "
            "trường chuyên biệt, trường phổ thông dân tộc nội trú. Ngoài ra, các đối tượng "
            "thuộc diện hưởng chính sách ưu đãi người có công cũng được hưởng chế độ miễn "
            "giảm học phí theo quy định."
        )},
    },
    {
        "inputs": {"question": "Học phí giáo dục mầm non được quy định ra sao?"},
        "outputs": {"expected_answer": (
            "Học phí giáo dục mầm non do HĐND cấp tỉnh quyết định trên cơ sở đề xuất của "
            "UBND cùng cấp, đảm bảo bù đắp chi phí thường xuyên gồm chi trả lương, các khoản "
            "phụ cấp cho giáo viên và chi phí phục vụ đào tạo. Mức thu học phí giữa trường "
            "công lập và ngoài công lập có thể khác nhau, nhưng trường công lập phải tuân thủ "
            "khung quy định của Chính phủ. Trẻ em mẫu giáo 5 tuổi tại vùng có điều kiện kinh "
            "tế - xã hội đặc biệt khó khăn được miễn học phí theo chính sách phổ cập."
        )},
    },
    # --- Bằng cấp, chứng chỉ (Diplomas / Certificates) ---
    {
        "inputs": {"question": "Văn bằng giáo dục đại học có mấy loại và khác nhau như thế nào?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019, văn bằng giáo dục đại học bao gồm: bằng cử nhân, bằng "
            "kỹ sư, bằng kiến trúc sư, bằng bác sĩ, bằng dược sĩ và các văn bằng trình độ "
            "đại học khác; bằng thạc sĩ; bằng tiến sĩ. Bằng cử nhân được cấp sau khi hoàn "
            "thành chương trình đào tạo đại học từ 3–4 năm tùy ngành. Bằng thạc sĩ được cấp "
            "sau chương trình đào tạo thạc sĩ từ 1–2 năm. Bằng tiến sĩ được cấp sau khi bảo "
            "vệ thành công luận án tiến sĩ. Tất cả văn bằng đều do cơ sở giáo dục đại học "
            "có thẩm quyền cấp và được Bộ Giáo dục và Đào tạo quản lý thống nhất."
        )},
    },
    {
        "inputs": {"question": "Điều kiện để được cấp chứng chỉ nghiệp vụ sư phạm là gì?"},
        "outputs": {"expected_answer": (
            "Chứng chỉ nghiệp vụ sư phạm được cấp cho người có đủ các điều kiện: có trình độ "
            "từ cao đẳng trở lên; hoàn thành chương trình đào tạo nghiệp vụ sư phạm theo quy "
            "định; có kết quả thực tập sư phạm đạt yêu cầu; và không thuộc diện bị cấm hành "
            "nghề giáo dục. Chương trình đào tạo nghiệp vụ sư phạm bao gồm các môn học về "
            "tâm lý học giáo dục, phương pháp giảng dạy, thực tập sư phạm. Chứng chỉ này là "
            "điều kiện bắt buộc đối với người muốn hành nghề giáo viên tại các cơ sở giáo "
            "dục phổ thông."
        )},
    },
    {
        "inputs": {"question": "Giá trị pháp lý của văn bằng do nước ngoài cấp được công nhận tại Việt Nam như thế nào?"},
        "outputs": {"expected_answer": (
            "Văn bằng do cơ sở giáo dục nước ngoài cấp được công nhận tại Việt Nam khi đáp "
            "ứng các điều kiện: chương trình đào tạo đã được kiểm định chất lượng hoặc được "
            "công nhận tại nước cấp bằng; văn bằng đã được cơ quan nhà nước có thẩm quyền "
            "của nước đó công nhận; và được Bộ Giáo dục và Đào tạo Việt Nam công nhận tương "
            "đương theo quy định. Người sở hữu văn bằng nước ngoài phải làm thủ tục công "
            "nhận văn bằng tại cơ quan có thẩm quyền trước khi sử dụng tại Việt Nam. Văn "
            "bằng nước ngoài hợp pháp hóa lãnh sự cũng cần được dịch thuật công chứng sang "
            "tiếng Việt."
        )},
    },
    # --- Chế độ giáo viên (Teacher regulations) ---
    {
        "inputs": {"question": "Tiêu chuẩn chức danh nghề nghiệp giáo viên tiểu học hạng II là gì?"},
        "outputs": {"expected_answer": (
            "Giáo viên tiểu học hạng II (mã số V.07.03.08) cần đáp ứng các tiêu chuẩn: có "
            "bằng cử nhân giáo dục tiểu học hoặc bằng cử nhân chuyên ngành kèm chứng chỉ "
            "nghiệp vụ sư phạm; đã được công nhận chức danh giáo viên tiểu học hạng III hoặc "
            "tương đương và có ít nhất 6 năm giữ chức danh này; có năng lực chuyên môn, "
            "nghiệp vụ tốt; hoàn thành các khóa bồi dưỡng theo tiêu chuẩn chức danh nghề "
            "nghiệp hạng II; có uy tín cao trong đồng nghiệp và phụ huynh. Ngoài ra, giáo "
            "viên phải có phẩm chất đạo đức tốt, chấp hành nghiêm chỉnh pháp luật."
        )},
    },
    {
        "inputs": {"question": "Những hành vi nào giáo viên bị nghiêm cấm thực hiện theo Luật Giáo dục?"},
        "outputs": {"expected_answer": (
            "Theo Điều 87 Luật Giáo dục 2019, các hành vi bị nghiêm cấm đối với nhà giáo "
            "bao gồm: xúc phạm danh dự, nhân phẩm, xâm phạm thân thể của người học; gian "
            "lận trong tuyển sinh, đào tạo, thi cử, kiểm tra, đánh giá kết quả giáo dục; "
            "xuyên tạc nội dung giáo dục, dạy học sai sự thật, trái với đường lối, chính "
            "sách của Đảng và pháp luật Nhà nước; lợi dụng hoạt động giáo dục để tuyên "
            "truyền chống phá Nhà nước; ép buộc người học học thêm để thu tiền; và các hành "
            "vi khác vi phạm đạo đức nhà giáo. Vi phạm có thể bị xử lý kỷ luật, xử phạt "
            "hành chính hoặc truy cứu trách nhiệm hình sự tùy mức độ."
        )},
    },
    {
        "inputs": {"question": "Chế độ tiền lương và phụ cấp của giáo viên được quy định như thế nào?"},
        "outputs": {"expected_answer": (
            "Giáo viên hưởng lương theo bảng lương viên chức sự nghiệp giáo dục, được xếp "
            "theo hạng chức danh nghề nghiệp (hạng IV, III, II, I). Ngoài lương cơ bản, "
            "giáo viên còn được hưởng các khoản phụ cấp: phụ cấp thâm niên (5% sau 5 năm "
            "công tác và tăng thêm mỗi 5 năm); phụ cấp ưu đãi nghề (theo vùng miền, mức "
            "cao nhất ở vùng đặc biệt khó khăn); phụ cấp đứng lớp; và các khoản phụ cấp "
            "khác theo quy định của Chính phủ. Giáo viên công tác ở vùng có điều kiện kinh "
            "tế - xã hội đặc biệt khó khăn còn được hưởng chính sách nhà ở, hỗ trợ chi phí "
            "đi lại và các chế độ ưu đãi khác."
        )},
    },
    {
        "inputs": {"question": "Quy định về giờ dạy chuẩn của giáo viên phổ thông là bao nhiêu tiết/tuần?"},
        "outputs": {"expected_answer": (
            "Theo quy định hiện hành, định mức tiết dạy của giáo viên phổ thông như sau: "
            "giáo viên tiểu học là 23 tiết/tuần; giáo viên THCS là 19 tiết/tuần; giáo viên "
            "THPT là 17 tiết/tuần. Đây là định mức tiết dạy trực tiếp trên lớp, chưa bao gồm "
            "các hoạt động giáo dục khác như chủ nhiệm, bồi dưỡng học sinh giỏi, phụ đạo học "
            "sinh yếu. Số tiết vượt định mức được tính hưởng chế độ dạy vượt giờ theo quy "
            "định của Bộ Tài chính và Bộ GD&ĐT. Ngoài giờ dạy trên lớp, giáo viên còn có "
            "nghĩa vụ tham gia sinh hoạt chuyên môn, bồi dưỡng thường xuyên."
        )},
    },
    # --- Tiêu chuẩn cơ sở giáo dục (Education standards) ---
    {
        "inputs": {"question": "Điều kiện thành lập trường đại học theo Luật Giáo dục 2019 là gì?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019 và Nghị định 99/2019/NĐ-CP, điều kiện thành lập trường "
            "đại học bao gồm: có đề án thành lập khả thi, xác định rõ mục tiêu, quy mô, cơ "
            "cấu tổ chức, chương trình đào tạo; có đội ngũ giảng viên đủ số lượng và chất "
            "lượng theo định mức (tối thiểu 15% giảng viên có trình độ tiến sĩ); có cơ sở "
            "vật chất, thiết bị đáp ứng yêu cầu đào tạo; có nguồn lực tài chính đảm bảo hoạt "
            "động trong 5 năm đầu; và có sự chấp thuận của cơ quan quản lý nhà nước có thẩm "
            "quyền. Thủ tướng Chính phủ quyết định thành lập hoặc cho phép thành lập trường "
            "đại học công lập và tư thục."
        )},
    },
    {
        "inputs": {"question": "Kiểm định chất lượng giáo dục được thực hiện theo những tiêu chí nào?"},
        "outputs": {"expected_answer": (
            "Kiểm định chất lượng giáo dục được thực hiện theo bộ tiêu chuẩn do Bộ Giáo dục "
            "và Đào tạo ban hành, bao gồm các nhóm tiêu chí: mục tiêu đào tạo và chuẩn đầu "
            "ra; chương trình đào tạo và phương pháp giảng dạy; đội ngũ giảng viên (về số "
            "lượng, trình độ, cơ cấu); cơ sở vật chất và trang thiết bị phục vụ đào tạo; "
            "công tác quản lý và tổ chức; kết quả đầu ra và tỷ lệ việc làm của người học; "
            "hoạt động nghiên cứu khoa học và hợp tác quốc tế. Cơ sở giáo dục đạt kiểm định "
            "được cấp chứng nhận kiểm định chất lượng có giá trị 5 năm và phải định kỳ "
            "đăng ký kiểm định lại."
        )},
    },
    {
        "inputs": {"question": "Yêu cầu về chương trình giáo dục phổ thông mới là gì?"},
        "outputs": {"expected_answer": (
            "Chương trình giáo dục phổ thông mới ban hành theo Thông tư 32/2018/TT-BGDĐT "
            "được xây dựng theo định hướng phát triển phẩm chất và năng lực người học, gồm "
            "giai đoạn giáo dục cơ bản (lớp 1–9) và giai đoạn giáo dục định hướng nghề "
            "nghiệp (lớp 10–12). Chương trình gồm các môn học bắt buộc, môn học tự chọn và "
            "hoạt động trải nghiệm. Nội dung chương trình đảm bảo tính liên thông, thống "
            "nhất từ lớp 1 đến lớp 12; tích hợp ở các lớp dưới và phân hóa ở các lớp trên. "
            "Chương trình được thực hiện trên toàn quốc bắt đầu từ năm học 2020–2021."
        )},
    },
    # --- Quyền và nghĩa vụ người học (Student rights / policies) ---
    {
        "inputs": {"question": "Học sinh có những quyền gì theo Luật Giáo dục 2019?"},
        "outputs": {"expected_answer": (
            "Theo Điều 76 Luật Giáo dục 2019, người học có các quyền chính: được nhà trường "
            "tôn trọng và đối xử bình đẳng, cung cấp đầy đủ thông tin về việc học tập và rèn "
            "luyện; học trước tuổi, học vượt lớp, học rút ngắn thời gian, học kéo dài thời "
            "gian theo quy định; học song song nhiều chương trình; được cấp văn bằng, chứng "
            "chỉ sau khi tốt nghiệp; được hưởng chính sách ưu tiên, hỗ trợ về học phí, học "
            "bổng; được tham gia hoạt động đoàn thể, tổ chức chính trị - xã hội; được khiếu "
            "nại, tố cáo các quyết định xử lý; và các quyền khác theo quy định pháp luật. "
            "Nhà trường có trách nhiệm đảm bảo và tạo điều kiện để người học thực hiện các "
            "quyền này."
        )},
    },
    {
        "inputs": {"question": "Học sinh có những nghĩa vụ gì khi tham gia giáo dục phổ thông?"},
        "outputs": {"expected_answer": (
            "Theo Điều 77 Luật Giáo dục 2019, người học có các nghĩa vụ: thực hiện nhiệm vụ "
            "học tập, rèn luyện theo chương trình, kế hoạch giáo dục của nhà trường; tuân "
            "thủ nội quy, điều lệ nhà trường; chấp hành pháp luật về giáo dục; tôn trọng nhà "
            "giáo, cán bộ, nhân viên nhà trường và đoàn kết với bạn bè; bảo vệ, giữ gìn tài "
            "sản nhà trường; tham gia lao động và hoạt động công ích theo quy định; góp phần "
            "xây dựng và bảo vệ nhà trường; và các nghĩa vụ khác theo quy định của pháp luật. "
            "Việc không thực hiện nghĩa vụ có thể dẫn đến xử lý kỷ luật theo quy định của Bộ "
            "GD&ĐT."
        )},
    },
    {
        "inputs": {"question": "Chính sách hỗ trợ chi phí học tập cho học sinh vùng dân tộc thiểu số được quy định ra sao?"},
        "outputs": {"expected_answer": (
            "Theo Nghị định 81/2021/NĐ-CP và Nghị định 116/2016/NĐ-CP, học sinh là người "
            "dân tộc thiểu số thuộc hộ nghèo, hộ cận nghèo được hưởng các chính sách: miễn "
            "học phí ở tất cả các cấp học; hỗ trợ chi phí học tập (tương đương 60% mức học "
            "phí cơ sở của giáo dục đại học); hỗ trợ tiền ăn, tiền ở ký túc xá đối với học "
            "sinh trường phổ thông dân tộc nội trú; hỗ trợ sách giáo khoa và đồ dùng học tập. "
            "Học sinh thuộc diện này còn được ưu tiên xét tuyển vào các trường phổ thông dân "
            "tộc nội trú, trường dự bị đại học."
        )},
    },
    # --- Luật Giáo dục tổng quát (General education law) ---
    {
        "inputs": {"question": "Luật Giáo dục 2019 quy định hệ thống giáo dục quốc dân gồm những cấp học nào?"},
        "outputs": {"expected_answer": (
            "Luật Giáo dục 2019 quy định hệ thống giáo dục quốc dân gồm: giáo dục mầm non "
            "(nhà trẻ và mẫu giáo); giáo dục phổ thông (tiểu học 5 năm, THCS 4 năm, THPT "
            "3 năm); giáo dục nghề nghiệp (trình độ sơ cấp, trung cấp, cao đẳng); và giáo "
            "dục đại học (đại học, thạc sĩ, tiến sĩ). Ngoài ra còn có giáo dục thường xuyên "
            "bao gồm xóa mù chữ, giáo dục đáp ứng yêu cầu người học, cập nhật kiến thức kỹ "
            "năng, và đào tạo thường xuyên. Hệ thống giáo dục quốc dân là hệ thống giáo dục "
            "mở, liên thông giữa các trình độ và các phương thức giáo dục."
        )},
    },
    {
        "inputs": {"question": "Nguyên lý giáo dục được quy định như thế nào trong Luật Giáo dục?"},
        "outputs": {"expected_answer": (
            "Theo Điều 4 Luật Giáo dục 2019, nguyên lý giáo dục là: học đi đôi với hành, "
            "lý luận gắn liền với thực tiễn, giáo dục nhà trường kết hợp với giáo dục gia "
            "đình và giáo dục xã hội. Nguyên lý này được quán triệt trong tất cả các cấp "
            "học, ngành học và phương thức giáo dục. Nội dung giáo dục phải đảm bảo tính "
            "cơ bản, toàn diện, thiết thực, hiện đại và có hệ thống. Phương pháp giáo dục "
            "phát huy tính tích cực, tự giác, chủ động, tư duy sáng tạo của người học; bồi "
            "dưỡng năng lực tự học và ý thức học tập suốt đời."
        )},
    },
    {
        "inputs": {"question": "Ai có trách nhiệm quản lý nhà nước về giáo dục theo Luật Giáo dục 2019?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019, Chính phủ thống nhất quản lý nhà nước về giáo dục. "
            "Bộ Giáo dục và Đào tạo chịu trách nhiệm trước Chính phủ thực hiện quản lý nhà "
            "nước về giáo dục, bao gồm: xây dựng chiến lược, quy hoạch, kế hoạch, chính sách "
            "phát triển giáo dục; ban hành và tổ chức thực hiện văn bản quy phạm pháp luật; "
            "quản lý chất lượng giáo dục, kiểm định chất lượng; quản lý đội ngũ nhà giáo và "
            "cán bộ quản lý; quản lý tài chính, tài sản; hợp tác quốc tế. Bộ GD&ĐT phối hợp "
            "với các bộ, ngành liên quan và UBND các cấp trong quản lý giáo dục. UBND cấp "
            "tỉnh, huyện, xã thực hiện quản lý nhà nước về giáo dục tại địa phương theo "
            "phân cấp."
        )},
    },
    {
        "inputs": {"question": "Giáo dục thường xuyên bao gồm những hình thức nào?"},
        "outputs": {"expected_answer": (
            "Theo Điều 62 Luật Giáo dục 2019, giáo dục thường xuyên bao gồm: xóa mù chữ và "
            "giáo dục tiếp tục sau khi biết chữ; giáo dục đáp ứng yêu cầu của người học, cập "
            "nhật kiến thức, kỹ năng, đào tạo nghề nghiệp; và chương trình giáo dục thường "
            "xuyên cấp tiểu học, THCS, THPT. Giáo dục thường xuyên được thực hiện bằng các "
            "hình thức: vừa làm vừa học; học từ xa; tự học có hướng dẫn; và các hình thức "
            "tự học khác. Người học có thể tích lũy tín chỉ để liên thông lên trình độ cao "
            "hơn theo quy định. Cơ sở giáo dục thường xuyên bao gồm trung tâm giáo dục nghề "
            "nghiệp - giáo dục thường xuyên cấp huyện, trung tâm giáo dục thường xuyên cấp "
            "tỉnh, và các cơ sở khác có chức năng giáo dục thường xuyên."
        )},
    },
    {
        "inputs": {"question": "Điều kiện để trẻ em được vào học lớp 1 theo Luật Giáo dục là gì?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019, trẻ em 6 tuổi được vào học lớp 1. Tuổi của trẻ em "
            "tính theo năm. Trẻ em bị tàn tật, khuyết tật, trẻ em ở vùng có điều kiện kinh "
            "tế - xã hội đặc biệt khó khăn, trẻ em người dân tộc thiểu số, trẻ em mồ côi, "
            "trẻ em lang thang, trẻ em có hoàn cảnh đặc biệt khó khăn có thể được học lớp 1 "
            "ở độ tuổi từ 7 đến 9 tuổi. Trách nhiệm phổ cập giáo dục tiểu học thuộc về gia "
            "đình, nhà trường và toàn xã hội. Cha mẹ hoặc người giám hộ có trách nhiệm cho "
            "con em đủ tuổi vào học lớp 1 theo quy định."
        )},
    },
    {
        "inputs": {"question": "Trách nhiệm tài chính của cha mẹ học sinh được quy định như thế nào?"},
        "outputs": {"expected_answer": (
            "Theo Luật Giáo dục 2019, cha mẹ hoặc người giám hộ người học có trách nhiệm "
            "thực hiện nghĩa vụ tài chính theo quy định, bao gồm đóng học phí và các khoản "
            "thu dịch vụ khác theo thỏa thuận (như ăn bán trú, đưa đón, học thêm). Trường "
            "công lập không được thu các khoản ngoài quy định của pháp luật. Nhà trường phải "
            "công khai các khoản thu, chi và giải trình trước cha mẹ học sinh. Các khoản đóng "
            "góp tự nguyện không được bắt buộc. Cha mẹ học sinh có quyền giám sát việc thu "
            "chi và khiếu nại nếu phát hiện sai phạm. Cơ quan quản lý giáo dục có trách nhiệm "
            "thanh tra, kiểm tra việc thực hiện nghĩa vụ tài chính tại các cơ sở giáo dục."
        )},
    },
]

# ---------------------------------------------------------------------------
# Main — create dataset on LangSmith
# ---------------------------------------------------------------------------

DATASET_NAME = "luat-giao-duc-qa-v1"


def main() -> int:
    api_key = os.getenv("LANGSMITH_API_KEY", "")
    if not api_key:
        print(
            "LANGSMITH_API_KEY is not set. Skipping dataset creation.\n"
            "Set the environment variable and re-run to load examples."
        )
        return 0

    try:
        from langsmith import Client
    except ImportError:
        print("Error: langsmith package is not installed. Install with: pip install langsmith")
        return 1

    client = Client()

    # Create (or get existing) dataset
    try:
        dataset = client.create_dataset(
            dataset_name=DATASET_NAME,
            description=(
                "Vietnamese education law QA pairs for RAG pipeline evaluation. "
                "Covers tuition fees, diplomas, teacher regulations, education "
                "standards, student rights, and general education law."
            ),
        )
        print(f"Created dataset: {DATASET_NAME}")
    except Exception:
        # Dataset may already exist — fetch it instead
        datasets = list(client.list_datasets(dataset_name=DATASET_NAME))
        if datasets:
            dataset = datasets[0]
            print(f"Dataset already exists: {DATASET_NAME} (id={dataset.id})")
        else:
            raise

    # Bulk create examples
    examples = [
        {"inputs": pair["inputs"], "outputs": pair["outputs"]}
        for pair in QA_PAIRS
    ]
    client.create_examples(inputs=[e["inputs"] for e in examples],
                           outputs=[e["outputs"] for e in examples],
                           dataset_id=dataset.id)

    print(f"Loaded {len(QA_PAIRS)} evaluation examples into dataset '{DATASET_NAME}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
