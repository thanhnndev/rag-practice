import pytest

from src.services import legal_retrieval as lr

LAWS = (
    ("Luật Giáo dục số 43/2019/QH14", "43/2019/QH14", "14/06/2019"),
    ("Luật Giáo dục đại học số 125/2025/QH15", "125/2025/QH15", "10/12/2025"),
    ("Luật Giáo dục đại học", "08/2012/QH13", "18/06/2012"),
    ("Luật sửa đổi, bổ sung một số điều của Luật Giáo dục đại học", "34/2018/QH14", "19/11/2018"),
)


@pytest.fixture(autouse=True)
def catalogue(monkeypatch):
    rows = tuple({"title": t, "doc_number": n, "issue_date": d, "doc_type": "Luật", "id": n} for t, n, d in LAWS)
    monkeypatch.setattr(lr, "_catalogue", lambda: rows)


@pytest.mark.parametrize("query, numbers, article", [
    ("Điều 6 Luật Giáo dục 2019 quy định gì?", ["43/2019/QH14"], "6"),
    ("Luật Giáo dục đại học quy định gì về tự chủ?", ["125/2025/QH15"], None),
    ("Điều 32 Luật Giáo dục đại học 2012", ["08/2012/QH13"], "32"),
    ("Luật Giáo dục đại học 2018 sửa gì?", ["34/2018/QH14", "08/2012/QH13"], None),
    ("Khoản 2 điều 5 của 43/2019/QH14", ["43/2019/QH14"], "5"),
])
def test_analyze_query(query, numbers, article):
    info = lr.analyze_query(query)
    assert (info["doc_numbers"], info["article"]) == (numbers, article)


def test_point_in_time_picks_the_law_issued_by_then():
    info = lr.analyze_query("Theo Luật Giáo dục đại học tại thời điểm năm 2015")
    assert info["doc_numbers"] == ["08/2012/QH13"] and info["as_of"] == 20151231
