from src.ingest.legal_parser import chunk_article, date_int, find_amendments, parse_articles

DOC = """QUỐC HỘI

Chương I

NHỮNG QUY ĐỊNH CHUNG

Điều 1. Sửa đổi, bổ sung một số điều của Luật Giáo dục số 43/2019/QH14

1. Sửa đổi, bổ sung khoản 2 Điều 5 như sau:

“2. Nội dung mới.”.

2. Bổ sung Điều 66a vào sau Điều 66 như sau:

“Điều 66a. Cán bộ quản lý

1. Khoản trong ngoặc kép.”.

Điều 2. Hiệu lực thi hành

1. Luật này có hiệu lực từ ngày 01 tháng 01 năm 2026:

a) Điểm a;

b) Điểm b.

CHỦ TỊCH QUỐC HỘI

(Đã ký)
"""


def test_quoted_articles_stay_inside_the_amending_article():
    articles = parse_articles(DOC)
    assert [a.number for a in articles] == ["1", "2"]
    assert [c.number for c in articles[0].clauses] == ["1", "2"]
    assert articles[0].chapter == "Chương I. NHỮNG QUY ĐỊNH CHUNG"
    assert articles[1].clauses[0].points == ["a", "b"]
    assert "Đã ký" not in articles[1].text


def test_amendment_directives_target_the_named_law():
    found = find_amendments(parse_articles(DOC)[0], "Luật sửa đổi", "123/2025/QH15")
    assert ("Sửa đổi, bổ sung", "43/2019/QH14", "5", "2") in {
        (f["action"], f["target_number"], f["target_article"], f["clauses"]) for f in found
    }


def test_long_articles_split_by_clause_and_keep_position():
    article = parse_articles("Điều 3. Dài\n" + "\n".join(f"{i}. " + "nội dung " * 60 for i in range(1, 7)))[0]
    chunks = chunk_article(article, "[Luật X]")
    assert len(chunks) > 1
    assert all(c["breadcrumb"].startswith("[Luật X] > Điều 3. Dài > Khoản") for c in chunks)
    assert [n for c in chunks for n in c["clauses"]] == [str(i) for i in range(1, 7)]


def test_article_title_on_the_following_line():
    first, second = parse_articles("Điều 4.\nNguyên tắc hoạt động\n1. Một.\nĐiều 5\nSửa đổi các điều sau:\n1. Hai.")
    assert first.title == "Nguyên tắc hoạt động" and first.intro == []
    assert second.title == "" and second.intro == ["Sửa đổi các điều sau:"]


def test_date_int():
    assert date_int("05/09/2025") == 20250905
    assert date_int("") is None
