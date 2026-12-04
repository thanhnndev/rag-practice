import argparse
import hashlib
import json
import os
import re
import sys
import uuid
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional, List

import pandas as pd

# Ensure project root is in path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.eval.schemas import TestCase
from src.ingest.md_chunker import MarkdownLegalChunker

try:
    from src.services.vector_store import QdrantStore
except Exception:
    QdrantStore = None

@dataclass
class AuditFinding:
    index: int
    id: Optional[str]
    question: str
    intent: str
    status: str
    reason: str
    reference_doc: Optional[str] = None
    matched_doc_id: Optional[str] = None
    matched_title: Optional[str] = None
    expected_doc_ids: Optional[list[str]] = None
    chunk_breadcrumb: Optional[str] = None

class TestCaseAuditor:
    def __init__(
        self,
        test_cases_path: str,
        collection_name: Optional[str] = None,
        faq_collection: str = "faq_kb_openai",
        parquet_path: str = "data/vbpl_temp.parquet",
    ):
        self.test_cases_path = test_cases_path
        self.parquet_path = parquet_path
        self.chunker = MarkdownLegalChunker()
        self.collection_name = collection_name
        self.faq_collection = faq_collection
        self.qdrant = None
        self._local_index: dict[str, dict[str, Any]] = {}
        
        if QdrantStore is not None:
            try:
                self.qdrant = QdrantStore(collection_name=collection_name)
            except Exception:
                self.qdrant = None
                
        if Path(self.parquet_path).exists():
            self._build_local_index()

    @staticmethod
    def _normalize(text: str) -> str:
        if not text: return ""
        return re.sub(r"\s+", " ", text).strip().lower()

    @staticmethod
    def _content_hash(content: str) -> str:
        digest = hashlib.md5(content.encode("utf-8")).hexdigest()
        return str(uuid.UUID(digest))

    def load_cases(self) -> list[TestCase]:
        with open(self.test_cases_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [TestCase(**item) for item in data]

    def _build_local_index(self) -> None:
        if not Path(self.parquet_path).exists(): return
        df = pd.read_parquet(self.parquet_path)
        for _, row in df.iterrows():
            title = str(row.get("Tiêu đề", "")).strip()
            content_md = row.get("markdown_content")
            doc_id = str(row.get("id", "")).strip()
            if not title or not isinstance(content_md, str) or not content_md.strip():
                continue
            chunks = self.chunker.chunk_document({"id": doc_id, "title": title}, content_md)
            for chunk in chunks:
                chunk_id = self._content_hash(chunk["content"])
                self._local_index[chunk_id] = {
                    "id": chunk_id,
                    "title": title,
                    "content": chunk["content"],
                    "breadcrumb": chunk["metadata"].get("breadcrumb"),
                }

    def _find_qdrant_match(self, intent: str, query: str, expected_ids: List[str]) -> Optional[dict[str, Any]]:
        if self.qdrant is None: return None
        
        target_collection = self.collection_name if intent == "legal" else self.faq_collection
        if not target_collection: return None

        try:
            # Check by IDs first
            if expected_ids:
                points = self.qdrant.client.retrieve(
                    collection_name=target_collection,
                    ids=expected_ids,
                    with_payload=True
                )
                if points:
                    p = points[0]
                    return {
                        "id": str(p.id),
                        "title": p.payload.get("title") or p.payload.get("question"),
                        "content": p.payload.get("content") or p.payload.get("answer")
                    }
            
            # Check by text match in payload (simulated audit)
            # In a real audit, we might want to do a search
        except Exception:
            pass
        return None

    def audit_turn(self, turn_data: dict, index: int, parent_id: str) -> AuditFinding:
        question = turn_data.get("question", "")
        intent = turn_data.get("intent", "legal")
        expected_ids = turn_data.get("expected_doc_ids", [])
        
        # Check Qdrant
        match = self._find_qdrant_match(intent, question, expected_ids)
        
        if intent == "legal" and not match:
            # Check local index
            for eid in expected_ids:
                if eid in self._local_index:
                    match = self._local_index[eid]
                    break

        if not match and intent == "legal":
            return AuditFinding(
                index=index, id=parent_id, question=question, intent=intent,
                status="mismatch", reason="Expected Document ID not found in Qdrant or Local Index",
                expected_doc_ids=expected_ids
            )
            
        if intent in ["chitchat", "oos", "ambiguous"]:
            # These don't necessarily need a grounded doc, but we check if intent is clear
            return AuditFinding(index=index, id=parent_id, question=question, intent=intent, status="ok", reason="Shortcut intent")

        return AuditFinding(
            index=index, id=parent_id, question=question, intent=intent,
            status="ok", reason="Grounded in knowledge base",
            matched_doc_id=match["id"] if match else None,
            matched_title=match["title"] if match else None
        )

    def run(self, output_path: Optional[str] = None) -> dict[str, Any]:
        cases = self.load_cases()
        all_findings = []
        
        print(f"[*] Auditing {len(cases)} test scenarios...")
        
        for idx, case in enumerate(cases):
            case_id = case.id or f"case_{idx}"
            
            if case.type == "multi_turn":
                # Check context_first
                if case.context_first:
                    all_findings.append(self.audit_turn(case.context_first, idx, f"{case_id}_ctx"))
                
                # Check turns
                for t_idx, turn in enumerate(case.turns or []):
                    all_findings.append(self.audit_turn(turn, idx, f"{case_id}_t{t_idx}"))
            else:
                all_findings.append(self.audit_turn(case.dict(), idx, case_id))

        total = len(all_findings)
        ok_count = sum(1 for item in all_findings if item.status == "ok")
        
        report = {
            "total_checks": total,
            "ok_count": ok_count,
            "mismatch_count": total - ok_count,
            "findings": [asdict(item) for item in all_findings]
        }

        if output_path:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)

        print(f"Audit Complete: {ok_count}/{total} OK")
        return report

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-cases", default="data/eval/synthetic_test_cases.json")
    parser.add_argument("--output", default="eval_results/test_case_audit_v2.json")
    parser.add_argument("--collection", default="legal_docs")
    args = parser.parse_args()

    auditor = TestCaseAuditor(test_cases_path=args.test_cases, collection_name=args.collection)
    auditor.run(output_path=args.output)

if __name__ == "__main__":
    main()
