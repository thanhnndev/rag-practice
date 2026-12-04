"""Collect a small corpus of Vietnamese education law for the local demo.

Source: Hugging Face dataset `th1nhng0/vietnamese-legal-documents` (crawled from vbpl.vn).
Only the content row groups that are needed get downloaded.

    uv run python -m src.ingest.crawl --max-docs 150

Output: data/corpus/documents.jsonl and data/corpus/relationships.jsonl
"""
import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq
from bs4 import BeautifulSoup
from huggingface_hub import HfFileSystem, hf_hub_download
from markdownify import markdownify

REPO = "th1nhng0/vietnamese-legal-documents"
CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "corpus"

DOC_TYPES = {"Luật": 0, "Nghị định": 1, "Thông tư": 2}  # value = priority
STATUSES = ["Còn hiệu lực", "Hết hiệu lực một phần"]
# Dataset relationship label -> Neo4j relationship type (source = doc_id, target = other_doc_id)
RELATION_TYPES = {
    "Căn cứ": "BASED_ON",
    "Dẫn chiếu": "REFERENCES",
    "Quy định chi tiết, hướng dẫn thi hành": "GUIDES",
    "Thay thế": "REPLACES",
    "Bãi bỏ": "REVOKES",
    "Sửa đổi, bổ sung": "AMENDS",
}


def _parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(hf_hub_download(REPO, f"data/{name}.parquet", repo_type="dataset"))


def select_candidates(metadata: pd.DataFrame, max_docs: int) -> pd.DataFrame:
    """Central-government education documents still in force: laws first, newest first."""
    m = metadata
    mask = (
        m["nganh"].fillna("").str.contains("Giáo dục", case=False)
        & m["pham_vi"].isin(["Trung ương", "Toàn quốc"])
        & m["loai_van_ban"].isin(list(DOC_TYPES))
        & m["tinh_trang_hieu_luc"].isin(STATUSES)
    )
    picked = m[mask].assign(
        priority=m["loai_van_ban"].map(DOC_TYPES),
        issued=pd.to_datetime(m["ngay_ban_hanh"], format="%d/%m/%Y", errors="coerce"),
    )
    return picked.sort_values(["priority", "issued"], ascending=[True, False]).head(max_docs)


def fetch_contents(ids: set[str]) -> dict[str, str]:
    """Return {id: html}, reading only the row groups that contain a requested id."""
    source = HfFileSystem().open(f"datasets/{REPO}/data/content.parquet")
    parquet = pq.ParquetFile(source)
    wanted = pc.field("id").isin(list(ids))
    contents: dict[str, str] = {}
    for group in range(parquet.num_row_groups):
        group_ids = parquet.read_row_group(group, columns=["id"]).column("id").to_pylist()
        if not ids.intersection(map(str, group_ids)):
            continue
        table = parquet.read_row_group(group, columns=["id", "content_html"]).filter(wanted)
        for row in table.to_pylist():
            contents[str(row["id"])] = row["content_html"] or ""
        print(f"  row group {group + 1}/{parquet.num_row_groups}: {len(contents)}/{len(ids)} documents")
        if len(contents) == len(ids):
            break
    return contents


def html_to_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    return markdownify(str(soup), strip=["b", "strong", "i", "em", "a", "img"], heading_style="ATX").strip()


def _clean(value) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def crawl(max_docs: int) -> None:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    print("Downloading metadata and relationships ...")
    candidates = select_candidates(_parquet("metadata"), max_docs)
    candidates = candidates.assign(id=candidates["id"].astype(str))
    print(f"Selected {len(candidates)} documents; fetching content ...")
    contents = fetch_contents(set(candidates["id"]))

    documents = []
    for row in candidates.to_dict("records"):
        body = html_to_markdown(contents.get(row["id"], ""))
        if len(body) < 500:
            continue
        fields = [v for v in (_clean(row["nganh"]), _clean(row["linh_vuc"])) if v and v != "Chưa phân loại"]
        documents.append({
            "id": int(row["id"]),
            "title": _clean(row["title"]),
            "link": f"https://vbpl.vn/van-ban/chi-tiet/--{row['id']}",
            "doc_type": _clean(row["loai_van_ban"]),
            "doc_number": _clean(row["so_ky_hieu"]),
            "issue_date": _clean(row["ngay_ban_hanh"]),
            "effective_date": _clean(row["ngay_co_hieu_luc"]),
            "scope": "Toàn quốc",
            "status": _clean(row["tinh_trang_hieu_luc"]),
            "field_list": fields,
            "content_md": body,
        })

    kept = {str(d["id"]) for d in documents}
    rel = _parquet("relationships").astype(str)
    rel = rel[rel["doc_id"].isin(kept) & rel["other_doc_id"].isin(kept) & rel["relationship"].isin(list(RELATION_TYPES))]
    relationships = [
        {"source": int(r.doc_id), "target": int(r.other_doc_id), "type": RELATION_TYPES[r.relationship]}
        for r in rel.drop_duplicates().itertuples()
    ]

    for name, rows in (("documents", documents), ("relationships", relationships)):
        with open(CORPUS_DIR / f"{name}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(f"Saved {len(documents)} documents {dict(Counter(d['doc_type'] for d in documents))}, "
          f"{len(relationships)} relationships to {CORPUS_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-docs", type=int, default=150)
    crawl(parser.parse_args().max_docs)
