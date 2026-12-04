import os
import logging
from typing import List, Optional, Dict
from qdrant_client import QdrantClient, AsyncQdrantClient, models

logger = logging.getLogger(__name__)

class QdrantStore:
    def __init__(self, collection_name: str = None):
        from src.core.config import QDRANT_HOST, QDRANT_PORT, QDRANT_CLUSTER_ENDPOINT, QDRANT_COLLECTION
        
        if QDRANT_CLUSTER_ENDPOINT:
            self.url = QDRANT_CLUSTER_ENDPOINT
        elif QDRANT_HOST and "://" in QDRANT_HOST:
            self.url = QDRANT_HOST
        else:
            host = QDRANT_HOST or "localhost"
            self.url = f"http://{host}:{QDRANT_PORT}"
            
        self.api_key = os.getenv("QDRANT_API_KEY") or None
        self.client = QdrantClient(url=self.url, api_key=self.api_key)
        self.async_client = AsyncQdrantClient(url=self.url, api_key=self.api_key)
        self.collection_name = collection_name or QDRANT_COLLECTION

    def ensure_collection(self, vector_size: int = 768):
        """Đảm bảo collection tồn tại với cấu hình vector đúng."""
        try:
            collections = self.client.get_collections().collections
            exists = any(c.name == self.collection_name for c in collections)
            
            if not exists:
                print(f"📡 Creating collection: {self.collection_name} (size={vector_size})")
                self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=vector_size,
                        distance=models.Distance.COSINE
                    )
                )
                try:
                    self.client.create_payload_index(
                        collection_name=self.collection_name,
                        field_name="content",
                        field_schema=models.TextIndexParams(
                            type="text",
                            tokenizer=models.TokenizerType.WORD,
                            min_token_len=2,
                            max_token_len=15,
                            lowercase=True,
                        )
                    )
                except Exception as ex:
                    print(f"[-] Could not create payload index: {ex}")
        except Exception as e:
            print(f"[-] Error ensuring collection: {e}")

    def upsert_points(self, points: List[models.PointStruct]):
        """Upsert points into Qdrant."""
        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
            wait=True
        )

    def hybrid_search(
        self, 
        vector: List[float], 
        query_text: str, 
        limit: int = 5,
        filters: Optional[models.Filter] = None
    ) -> List[models.ScoredPoint]:
        """
        Perform hybrid search using Reciprocal Rank Fusion (RRF).
        """
        try:
            # Fetch more candidates to ensure good fusion
            fetch_limit = max(limit * 2, 30)

            # 1. Semantic Search
            vector_response = self.client.query_points(
                collection_name=self.collection_name,
                query=vector,
                query_filter=filters,
                limit=fetch_limit,
                with_payload=True
            )
            vector_hits = vector_response.points

            # 2. Keyword Search (BM25)
            keyword_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="content",
                        match=models.MatchText(text=query_text)
                    )
                ] + (filters.must if filters and getattr(filters, "must", None) else [])
            )
            if filters:
                if getattr(filters, "should", None):
                    keyword_filter.should = filters.should
                if getattr(filters, "must_not", None):
                    keyword_filter.must_not = filters.must_not
            keyword_response = self.client.query_points(
                collection_name=self.collection_name,
                query=None, # Filter only
                query_filter=keyword_filter,
                limit=fetch_limit,
                with_payload=True
            )
            keyword_hits = keyword_response.points

            # 3. Reciprocal Rank Fusion (RRF) Logic
            # RRF formula: score = sum(1 / (k + rank))
            K = 30 # RRF constant (lower = more discrimination)
            
            all_points: Dict[str, models.ScoredPoint] = {}
            rrf_scores: Dict[str, float] = {}
            
            # Helper to update RRF scores
            def update_rrf(hits):
                for rank, hit in enumerate(hits, start=1):
                    pid = hit.id
                    if pid not in all_points:
                        all_points[pid] = hit
                    
                    if pid not in rrf_scores:
                        rrf_scores[pid] = 0.0
                    rrf_scores[pid] += 1.0 / (K + rank)
            
            update_rrf(vector_hits)
            update_rrf(keyword_hits)
            
            # Create final hits with RRF scores
            fused_results = []
            for pid, score in rrf_scores.items():
                hit = all_points[pid]
                hit.score = score
                fused_results.append(hit)
                
            # Sort by fused score
            fused_results.sort(key=lambda x: x.score, reverse=True)
            return fused_results[:limit]

        except Exception as e:
            print(f"[-] VectorStore Search Error: {e}")
            return []

    async def hybrid_search_async(
        self, 
        vector: List[float], 
        query_text: str, 
        limit: int = 5,
        filters: Optional[models.Filter] = None
    ) -> List[models.ScoredPoint]:
        """
        Perform async hybrid search using RRF.
        """
        try:
            fetch_limit = limit * 2

            # Parallelize vector and keyword search
            vector_task = self.async_client.query_points(
                collection_name=self.collection_name,
                query=vector,
                query_filter=filters,
                limit=fetch_limit,
                with_payload=True
            )
            
            keyword_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="content",
                        match=models.MatchText(text=query_text)
                    )
                ] + (filters.must if filters and getattr(filters, "must", None) else [])
            )
            if filters:
                if getattr(filters, "should", None):
                    keyword_filter.should = filters.should
                if getattr(filters, "must_not", None):
                    keyword_filter.must_not = filters.must_not
            keyword_task = self.async_client.query_points(
                collection_name=self.collection_name,
                query=None,
                query_filter=keyword_filter,
                limit=fetch_limit,
                with_payload=True
            )

            import asyncio
            vector_response, keyword_response = await asyncio.gather(vector_task, keyword_task)
            
            vector_hits = vector_response.points
            keyword_hits = keyword_response.points

            # RRF Logic
            K = 30
            all_points: Dict[str, models.ScoredPoint] = {}
            rrf_scores: Dict[str, float] = {}
            
            def update_rrf(hits):
                for rank, hit in enumerate(hits, start=1):
                    pid = hit.id
                    if pid not in all_points:
                        all_points[pid] = hit
                    rrf_scores[pid] = rrf_scores.get(pid, 0) + 1.0 / (K + rank)
            
            update_rrf(vector_hits)
            update_rrf(keyword_hits)
            
            fused_results = []
            for pid, score in rrf_scores.items():
                hit = all_points[pid]
                hit.score = score
                fused_results.append(hit)
                
            fused_results.sort(key=lambda x: x.score, reverse=True)
            top_score = round(fused_results[0].score, 4) if fused_results else 0
            logger.info("hybrid_search_async", extra={
                "vector_hits": len(vector_hits), "keyword_hits": len(keyword_hits),
                "returned": min(len(fused_results), limit), "top_score": top_score
            })
            return fused_results[:limit]
        except Exception as e:
            logger.error("hybrid_search_async_error", extra={"error": str(e)})
            return []
