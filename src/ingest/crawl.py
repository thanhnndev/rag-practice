"""Collect a small corpus of Vietnamese education law for the local demo.

Source: Hugging Face dataset `th1nhng0/vietnamese-legal-documents` (crawled from vbpl.vn).
Downloads are cached by huggingface_hub, so re-runs are fast.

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
from huggingface_hub import hf_hub_download
from markdownify import markdownify

REPO = "th1nhng0/vietnamese-legal-documents"
CORPUS_DIR = Path(__file__).resolve().parents[2] / "data" / "corpus"

DOC_TYPES = {"Luật": 0, "Nghị định": 1, "Thông tư": 2}  # value = priority
STATUSES = ["Còn hiệu lực", "Hết hiệu lực một phần", "Chưa có hiệu lực"]
EXTRA_SEEDS = ["124/2025/QH15"]  # Luật Giáo dục nghề nghiệp 2025 has no sector label in the dataset
# Dataset label -> (Neo4j relationship type, reversed). Edges always point from the newer
# (acting) document to the older one; the "reversed" labels are stated from the older side.
RELATION_TYPES = {
    "Căn cứ": ("BASED_ON", False),
    "Dẫn chiếu": ("REFERENCES", False),
    "Quy định chi tiết, hướng dẫn thi hành": ("GUIDES", False),
    "Thay thế": ("REPLACES", False),
    "Bãi bỏ": ("REVOKES", False),
    "Sửa đổi, bổ sung": ("AMENDS", False),
    "Văn bản HD, QĐ chi tiết": ("GUIDES", True),
    "Văn bản sửa đổi": ("AMENDS", True),
    "Văn bản bổ sung": ("AMENDS", True),
    "Văn bản quy định hết hiệu lực": ("REVOKES", True),
}
EDGE_TYPES = sorted({t for t, _ in RELATION_TYPES.values()})
EXPAND_TYPES = {"GUIDES", "AMENDS", "REPLACES", "REVOKES"}


def _parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(hf_hub_download(REPO, f"data/{name}.parquet", repo_type="dataset"))


def typed_edges(relationships: pd.DataFrame) -> pd.DataFrame:
    """Dataset rows -> (source, target, type) with a consistent direction."""
    frames = []
    for label, (edge, reverse) in RELATION_TYPES.items():
        rows = relationships[relationships["relationship"] == label]
        source, target = ("other_doc_id", "doc_id") if reverse else ("doc_id", "other_doc_id")
        frames.append(pd.DataFrame({"source": rows[source], "target": rows[target], "type": edge}))
    edges = pd.concat(frames).drop_duplicates()
    return edges[edges["source"] != edges["target"]]


def select_candidates(metadata: pd.DataFrame, edges: pd.DataFrame, max_docs: int) -> pd.DataFrame:
    """Education laws in force first, then the documents that guide/amend/replace them,
    then other recent central education documents."""
    m = metadata
    usable = (
        m["pham_vi"].isin(["Trung ương", "Toàn quốc"])
        & m["loai_van_ban"].isin(list(DOC_TYPES))
        & m["tinh_trang_hieu_luc"].isin(STATUSES)
    )
    education = m["nganh"].fillna("").str.contains("Giáo dục", case=False)
    issued = pd.to_datetime(m["ngay_ban_hanh"], format="%d/%m/%Y", errors="coerce")
    pool = m[usable].assign(issued=issued[usable], priority=m["loai_van_ban"][usable].map(DOC_TYPES))

    is_seed = (pool["priority"].eq(0) & education[usable]) | pool["so_ky_hieu"].isin(EXTRA_SEEDS)
    seeds = set(pool.loc[is_seed, "id"])
    related = edges[edges["type"].isin(EXPAND_TYPES)]
    links = pd.concat([
        related.loc[related["target"].isin(seeds), "source"],
        related.loc[related["source"].isin(seeds), "target"],
    ]).value_counts()

    pool = pool.assign(
        tier=2,
        links=pool["id"].map(links).fillna(0),
    )
    pool.loc[pool["links"] > 0, "tier"] = 1
    pool.loc[pool["id"].isin(seeds), "tier"] = 0
    pool = pool[(pool["tier"] < 2) | education[usable]]
    # newest first inside each tier, so recent amendments are always included
    return pool.sort_values(["tier", "issued"], ascending=[True, False]).head(max_docs)


def fetch_contents(ids: set[str]) -> dict[str, str]:
    """Return {id: html}. content.parquet (~785 MB) is downloaded once into the HF cache."""
    path = hf_hub_download(REPO, "data/content.parquet", repo_type="dataset")
    parquet = pq.ParquetFile(path)
    wanted = pc.field("id").isin(list(ids))
    contents: dict[str, str] = {}
    for group in range(parquet.num_row_groups):
        table = parquet.read_row_group(group, columns=["id", "content_html"]).filter(wanted)
        for row in table.to_pylist():
            contents[str(row["id"])] = row["content_html"] or ""
        if len(contents) == len(ids):
            break
    print(f"  found content for {len(contents)}/{len(ids)} documents", flush=True)
    return contents


def html_to_markdown(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    return markdownify(str(soup), strip=["b", "strong", "i", "em", "a", "img"], heading_style="ATX").strip()


def _clean(value) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


def _record(row: dict) -> dict:
    fields = [v for v in (_clean(row["nganh"]), _clean(row["linh_vuc"])) if v and v != "Chưa phân loại"]
    return {
        "id": row["id"],
        "title": _clean(row["title"]),
        "link": f"https://vbpl.vn/van-ban/chi-tiet/--{row['id']}",
        "doc_type": _clean(row["loai_van_ban"]),
        "doc_number": _clean(row["so_ky_hieu"]),
        "issue_date": _clean(row["ngay_ban_hanh"]),
        "effective_date": _clean(row["ngay_co_hieu_luc"]),
        "expiry_date": _clean(row["ngay_het_hieu_luc"]),
        "issuer": _clean(row["co_quan_ban_hanh"]),
        "scope": "Toàn quốc",
        "status": _clean(row["tinh_trang_hieu_luc"]),
        "field_list": fields,
    }


def crawl(max_docs: int) -> None:
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    print("Downloading metadata and relationships ...")
    metadata = _parquet("metadata")
    metadata["id"] = metadata["id"].astype(str)
    edges = typed_edges(_parquet("relationships").astype(str))
    candidates = select_candidates(metadata, edges, max_docs)
    print(f"Selected {len(candidates)} documents; fetching content ...")
    contents = fetch_contents(set(candidates["id"]))

    documents = []
    for row in candidates.to_dict("records"):
        body = html_to_markdown(contents.get(row["id"], ""))
        if len(body) >= 500:
            documents.append({**_record(row), "content_md": body})

    kept = {d["id"] for d in documents}
    edges = edges[edges["source"].isin(kept) | edges["target"].isin(kept)]
    # Documents on the other end of an edge are kept as metadata-only stubs (version history).
    outside = (set(edges["source"]) | set(edges["target"])) - kept
    outside_edges = edges[edges["type"].isin(EXPAND_TYPES)]
    outside &= set(outside_edges["source"]) | set(outside_edges["target"])
    stubs = [_record(r) for r in metadata[metadata["id"].isin(outside)].to_dict("records")]
    known = kept | {s["id"] for s in stubs}
    edges = edges[edges["source"].isin(known) & edges["target"].isin(known)]

    for name, rows in (("documents", documents), ("stubs", stubs), ("relationships", edges.to_dict("records"))):
        with open(CORPUS_DIR / f"{name}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(f"Saved {len(documents)} documents {dict(Counter(d['doc_type'] for d in documents))}, "
          f"{len(stubs)} stubs, {len(edges)} relationships to {CORPUS_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-docs", type=int, default=150)
    crawl(parser.parse_args().max_docs)
