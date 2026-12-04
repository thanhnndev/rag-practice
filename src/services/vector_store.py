import os
import logging
from typing import List, Optional, Dict
from qdrant_client import QdrantClient, AsyncQdrantClient, models

from src.services.sparse import SPARSE_VECTOR_NAME, query_vector

logger = logging.getLogger(__name__)

RRF_K = 30  # lower = more weight on the top ranks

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
                    ),
                    sparse_vectors_config={
                        SPARSE_VECTOR_NAME: models.SparseVectorParams(modifier=models.Modifier.IDF)
                    },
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

    def _hybrid_request(self, vector, query_text, limit, filters, sparse: bool) -> dict:
        """Build a query_points request: dense + BM25 prefetch fused with RRF."""
        request = dict(collection_name=self.collection_name, limit=limit, with_payload=True)
        if not sparse:
            return {**request, "query": vector, "query_filter": filters}
        fetch_limit = max(limit * 2, 30)
        return {
            **request,
            "prefetch": [
                models.Prefetch(query=vector, filter=filters, limit=fetch_limit),
                models.Prefetch(
                    query=query_vector(query_text),
                    using=SPARSE_VECTOR_NAME,
                    filter=filters,
                    limit=fetch_limit,
                ),
            ],
            "query": models.RrfQuery(rrf=models.Rrf(k=RRF_K)),
        }

    @staticmethod
    def _has_sparse(info) -> bool:
        sparse = info.config.params.sparse_vectors
        return bool(sparse) and SPARSE_VECTOR_NAME in sparse

    def hybrid_search(
        self,
        vector: List[float],
        query_text: str,
        limit: int = 5,
        filters: Optional[models.Filter] = None
    ) -> List[models.ScoredPoint]:
        """Hybrid search; falls back to dense-only for collections without BM25 vectors."""
        try:
            sparse = self._has_sparse(self.client.get_collection(self.collection_name))
            request = self._hybrid_request(vector, query_text, limit, filters, sparse)
            return self.client.query_points(**request).points
        except Exception as e:
            logger.error("hybrid_search_error", extra={"error": str(e)})
            return []

    async def hybrid_search_async(
        self,
        vector: List[float],
        query_text: str,
        limit: int = 5,
        filters: Optional[models.Filter] = None
    ) -> List[models.ScoredPoint]:
        """Async variant of hybrid_search."""
        try:
            sparse = self._has_sparse(await self.async_client.get_collection(self.collection_name))
            request = self._hybrid_request(vector, query_text, limit, filters, sparse)
            return (await self.async_client.query_points(**request)).points
        except Exception as e:
            logger.error("hybrid_search_async_error", extra={"error": str(e)})
            return []
