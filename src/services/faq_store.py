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
        
        from src.core.config import QDRANT_HOST, QDRANT_PORT

        url = QDRANT_HOST if "://" in QDRANT_HOST else f"http://{QDRANT_HOST}:{QDRANT_PORT}"
        self.client = QdrantClient(url=url, api_key=os.getenv("QDRANT_API_KEY") or None)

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
            if not self.client.collection_exists(self.collection_name):
                return None, 0.0  # no FAQ loaded: skip the embedding call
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