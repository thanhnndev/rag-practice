import os
from typing import List, Optional, Tuple
from qdrant_client import QdrantClient, models
from src.services.embedder import Embedder
from src.core.logging import get_logger

logger = get_logger(component="faq_store")


class FAQStore:
    def __init__(self, collection_name: str = None):
        self.collection_name = collection_name or os.getenv("FAQ_COLLECTION", "faq_kb_openai")
        self.embedder = Embedder()
        self._collection_vector_size: Optional[int] = None
        
        from qdrant_client import QdrantClient
        os.environ.setdefault("QDRANT_HOST", "http://qdrant:27453")
        qdrant_host = os.getenv("QDRANT_HOST", "http://qdrant:27453")
        url = qdrant_host if qdrant_host.startswith("http") else f"http://{qdrant_host}"
        api_key = os.getenv("QDRANT_API_KEY") or None
        self.client = QdrantClient(url=url, api_key=api_key)
        
        self.thresholds = {
            "CHITCHAT": 0.80,
            "HOWTO": 0.75,
            "CLARIFY": 0.70,
        }

    def _get_collection_vector_size(self) -> Optional[int]:
        if self._collection_vector_size is not None:
            return self._collection_vector_size

        try:
            info = self.client.get_collection(collection_name=self.collection_name)
            vectors = info.config.params.vectors
            if isinstance(vectors, dict):
                vector_config = next(iter(vectors.values()), None)
            else:
                vector_config = vectors
            self._collection_vector_size = getattr(vector_config, "size", None)
        except Exception as e:
            logger.warning(f"FAQ vector size check failed: {e}")
            return None

        return self._collection_vector_size

    def lookup(self, query: str, threshold: float = 0.75) -> Tuple[Optional[str], float]:
        """
        Lookup FAQ by semantic similarity.
        Returns (answer, score) or (None, 0.0) if no match.
        """
        try:
            query_vec = self.embedder.embed_query(query)
            expected_dim = self._get_collection_vector_size()
            if expected_dim is not None and len(query_vec) != expected_dim:
                logger.warning(
                    f"FAQ lookup skipped: vector dimension mismatch "
                    f"(expected {expected_dim}, got {len(query_vec)})"
                )
                return None, 0.0
            
            results = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vec,
                limit=1,
                score_threshold=threshold
            )
            
            if not results or not results.points:
                return None, 0.0
            
            top_result = results.points[0]
            answer = top_result.payload.get("answer")
            intent = top_result.payload.get("intent", "HOWTO")
            
            intent_threshold = self.thresholds.get(intent, threshold)
            if top_result.score < intent_threshold:
                return None, 0.0
            
            return answer, top_result.score
            
        except Exception as e:
            logger.warning(f"FAQ lookup failed: {e}")
            return None, 0.0

    def get_count(self) -> int:
        """Get number of FAQ entries in collection."""
        try:
            info = self.client.get_collection(collection_name=self.collection_name)
            return info.points_count
        except Exception:
            return 0