import os
import sys
import time
import re

# Windows encoding fix
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

# Add project root to path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

from src.services.embedder import Embedder
from src.services.reranker import VBPLReranker
from src.services.vector_store import QdrantStore
from src.services.query_analyzer import QueryFilterExtractor, QueryFilterGate, QdrantFilterBuilder, GateState
from src.services.semantic_router import SemanticRouter, Intent
from src.services.query_rewriter import QueryRewriter
from src.core.logging import get_logger
from src.core.langfuse_tracing import observe, get_current_span

logger = get_logger(component="retrieval_engine")


def _inject_engine_metadata(result, start_time):
    """Inject engine-level retrieval metadata into the current Langfuse span."""
    try:
        span = get_current_span()
        if span is None:
            return
        candidates = result.get("candidates", [])
        span.update(metadata={
            "result_count": len(candidates),
            "path": result.get("path", "unknown"),
            "latency_ms": (time.time() - start_time) * 1000,
        })
    except Exception:
        pass  # Never break retrieval if tracing fails


class LegalRetrievalEngine:
    def __init__(self, collection_name=None, faq_collection=None):
        self.embedder = Embedder()
        self.reranker = VBPLReranker()
        
        from src.core.config import QDRANT_COLLECTION as DEFAULT_QDRANT_COLLECTION
        col_name = collection_name or os.getenv("QDRANT_COLLECTION", DEFAULT_QDRANT_COLLECTION)
        faq_col = faq_collection or os.getenv("FAQ_COLLECTION", "faq_kb_openai")
        
        self.store = QdrantStore(collection_name=col_name)
        self.faq_store = QdrantStore(collection_name=faq_col)
        
        # Metadata Filtering components
        self.extractor = QueryFilterExtractor()
        self.gate = QueryFilterGate()
        self.filter_builder = QdrantFilterBuilder()
        
        # Semantic Router
        self.router = SemanticRouter()
        
        # Query Rewriter (HyDE)
        self.rewriter = QueryRewriter()

    def search_faq(self, query_vector, limit=1):
        """Tìm kiếm trong kho câu hỏi thường gặp sử dụng API mới nhất của Qdrant"""
        try:
            response = self.faq_store.client.query_points(
                collection_name=self.faq_store.collection_name,
                query=query_vector,
                limit=limit
            )
            if response.points:
                hit = response.points[0]
                return {
                    "question": hit.payload.get("question"),
                    "answer": hit.payload.get("answer"),
                    "score": hit.score
                }
        except Exception as e:
            logger.error("faq_search_error", error=str(e))
        return None

    @observe(name='retrieve_async', as_type='retriever')
    async def retrieve_async(self, query, limit=3, use_rerank=True, use_hyde=False, use_prf=True, filters=None, last_doc_id=None):
        """
        Phiên bản ASYNC của Pipeline - Hỗ trợ xử lý song song các khâu độc lập.
        """
        start_time = time.time()
        import asyncio
        
        # --- STEP 0: NORMALIZE (Cost ≈ 0) ---
        q_norm = self.rewriter.normalize_query(query)
        
        # --- STEP 1 & 2: PARALLEL (Intent + Vector Search) ---
        # Chạy song song khâu Router và Embedding/FAQ
        # Lưu ý: router.route hiện là local nên chưa cần async thực thụ, nhưng ta vẫn bọc lại
        async def get_intent():
            return self.router.route(q_norm, has_context=(last_doc_id is not None))
            
        async def get_initial_vector_and_faq():
            q_vec = self.embedder.embed_query(q_norm)
            faq = self.search_faq(q_vec)
            return q_vec, faq

        intent_task = asyncio.create_task(get_intent())
        vector_task = asyncio.create_task(get_initial_vector_and_faq())
        
        # Đợi Intent xong trước (thường rất nhanh vì local)
        intent, intent_score, _ = await intent_task
        
        # Chặn nếu OOS ngay lập tức
        if intent in [Intent.NON_LEGAL, Intent.CLARIFY] and intent_score > 0.75:
            logger.info("classifier_gate_block", intent=intent.value, score=intent_score, query=q_norm)
            result = {"intent": intent, "is_shortcut": True, "candidates": [], "latency": time.time() - start_time}
            _inject_engine_metadata(result, start_time)
            return result

        # Đợi kết quả vector
        query_vector, faq_match = await vector_task
        
        # --- STEP 3: FAQ & KNOWLEDGE GATE ---
        if faq_match and faq_match["score"] > 0.88:
            logger.info("faq_hit", score=faq_match["score"])
            result = {"intent": Intent.LEGAL_EDU, "is_shortcut": True, "answer": faq_match["answer"], "latency": time.time() - start_time}
            _inject_engine_metadata(result, start_time)
            return result

        # Knowledge Gate (Check tri thức sơ bộ)
        light_response = self.store.client.query_points(
            collection_name=self.store.collection_name,
            query=query_vector,
            limit=5
        )
        scores = [p.score for p in light_response.points]
        score_max = scores[0] if scores else 0.0
        word_count = len(q_norm.split())

        # --- STEP 4: ADAPTIVE ROUTING (Simple vs Complex) ---
        is_complex = (
            False or 
            word_count > 10 or 
            any(kw in q_norm for kw in [" và ", " hoặc ", "so sánh", "khác biệt", "liên quan"]) or
            intent == Intent.AMBIGUOUS or
            score_max < 0.55
        )
        
        # FAST PATH
        if not is_complex and score_max > 0.75:
            candidates = []
            for p in light_response.points:
                meta = p.payload or {}
                meta["id"] = p.id
                candidates.append({"content": meta.get("content"), "metadata": meta, "score": p.score})
            if use_rerank:
                candidates = self.reranker.rerank(q_norm, candidates, top_n=limit)
            result = {"intent": intent, "is_shortcut": False, "candidates": candidates[:limit], "latency": time.time() - start_time, "path": "simple"}
            _inject_engine_metadata(result, start_time)
            return result

        # --- STEP 5: SPECULATIVE PARALLEL (Paraphrase + Original Search) ---
        # Chạy song song khâu gọi LLM Paraphrase và khâu Search Hybrid cho câu gốc
        bm25_query = self.rewriter.expand_keywords(q_norm)
        
        async def get_paraphrases():
            if use_hyde and (is_complex or score_max < 0.5):
                return await self.rewriter.generate_paraphrases_async(q_norm, n=2)
            return []

        async def get_original_search():
            # Build filters
            extracted_fields = self.extractor.extract(q_norm)
            gate_state = self.gate.decide(extracted_fields)
            active_filter = filters
            if not active_filter:
                if last_doc_id:
                    active_filter = self.filter_builder.build({"link": last_doc_id})
                elif gate_state != GateState.SKIP:
                    active_filter = self.filter_builder.build(extracted_fields, soft=(gate_state == GateState.SOFT))
            
            return await self.store.hybrid_search_async(
                vector=query_vector, 
                query_text=bm25_query, 
                limit=30,
                filters=active_filter
            ), active_filter

        paraphrase_task = asyncio.create_task(get_paraphrases())
        original_search_task = asyncio.create_task(get_original_search())
        
        # SPECULATIVE: Nếu search gốc xong trước và điểm quá cao -> Trả luôn
        orig_hits, active_filter = await original_search_task
        
        if orig_hits and score_max > 0.75:
            # Hủy task paraphrase nếu còn đang chạy (tiết kiệm token/time)
            paraphrase_task.cancel()
            final_hits = orig_hits
            prf_active = False
        else:
            # Nếu điểm chưa đủ cao, đợi paraphrase xong để search thêm
            paraphrases = await paraphrase_task
            if paraphrases:
                # Chạy song song search cho các câu paraphrase
                search_tasks = [
                    self.store.hybrid_search_async(
                        vector=self.embedder.embed_query(p),
                        query_text=self.rewriter.expand_keywords(p),
                        limit=30,
                        filters=active_filter
                    ) for p in paraphrases
                ]
                all_para_hits = await asyncio.gather(*search_tasks)
                
                # Trộn kết quả (Fusion nhẹ nhàng)
                seen_ids = {h.id for h in orig_hits}
                final_hits = list(orig_hits)
                for para_hits in all_para_hits:
                    for h in para_hits:
                        if h.id not in seen_ids:
                            final_hits.append(h)
                            seen_ids.add(h.id)
                # Sắp xếp lại theo score
                final_hits.sort(key=lambda x: x.score, reverse=True)
            else:
                final_hits = orig_hits
            
            prf_active = False
            # (Phần PRF logic)
            if len(final_hits) >= 5:
                gap = final_hits[0].score - final_hits[4].score
                if use_prf and gap < 0.015 and is_complex:
                    prf_active = True
                    prf_context = " ".join([h.payload.get("content", "")[:200] for h in final_hits[:2]])
                    refined_query = self.rewriter.extract_prf_keywords(q_norm, prf_context)
                    final_hits = await self.store.hybrid_search_async(
                        vector=query_vector,
                        query_text=refined_query,
                        limit=20,
                        filters=active_filter
                    )

        # Convert and Rerank
        candidates = []
        for h in final_hits:
            meta = h.payload or {}
            meta["id"] = h.id
            candidates.append({"content": meta.get("content"), "metadata": meta, "score": h.score})
        
        if use_rerank and candidates:
            candidates = self.reranker.rerank(q_norm, candidates, top_n=limit)

        result = {
            "intent": intent,
            "is_shortcut": False,
            "candidates": candidates[:limit],
            "latency": time.time() - start_time,
            "prf_active": prf_active,
            "path": "complex_async"
        }
        _inject_engine_metadata(result, start_time)
        return result

    def retrieve(self, query, limit=3, use_rerank=True, use_hyde=False, use_prf=True, filters=None, last_doc_id=None):
        """Wrapper đồng bộ cho retrieve_async."""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        return loop.run_until_complete(
            self.retrieve_async(query, limit, use_rerank, use_hyde, use_prf, filters, last_doc_id)
        )
