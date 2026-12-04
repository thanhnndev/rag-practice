"""Cohere reranking. A trial key is rate limited, so failures keep the fused order."""
import asyncio
import logging
import os
import time
from functools import lru_cache
from typing import Any, Dict, List

import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class CohereReranker:
    """External Reranker using Cohere API with retry + backoff."""
    def __init__(self, api_key=None):
        self.api_key = api_key or os.getenv("COHERE_API_KEY")
        self.session = requests.Session()
        self.url = "https://api.cohere.com/v1/rerank"
        self.model = os.getenv("COHERE_RERANKER", "rerank-v4.0-fast")
        self.max_retries = 3
        self.base_delay = 1.0  # seconds

    def rerank(self, query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        if not documents: return []
        
        # Resolve key lazily so import doesn't crash on missing config
        api_key = self.api_key or os.getenv("COHERE_API_KEY")
        if not api_key:
            raise ValueError("COHERE_API_KEY is missing in .env")
            
        headers = {
            "Authorization": f"bearer {api_key}",
            "accept": "application/json",
            "content-type": "application/json"
        }
        
        data = {
            "model": self.model,
            "query": query,
            "documents": [d['content'] for d in documents],
            "top_n": top_n
        }
        
        last_error = None
        for attempt in range(self.max_retries):
            try:
                resp = self.session.post(self.url, headers=headers, json=data, timeout=30)
                
                # Handle 429 Too Many Requests with exponential backoff
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", 0))
                    delay = retry_after if retry_after > 0 else self.base_delay * (2 ** attempt)
                    logger.warning(f"Cohere rate limited (429). Retry {attempt+1}/{self.max_retries} in {delay:.1f}s")
                    time.sleep(delay)
                    last_error = Exception(f"Rate limited: {resp.status_code}")
                    continue
                
                resp.raise_for_status()
                
                results = resp.json()['results']
                reranked = []
                for item in results:
                    idx = item['index']
                    doc = documents[idx]
                    doc['rerank_score'] = item['relevance_score']
                    reranked.append(doc)
                return reranked
                
            except requests.exceptions.Timeout:
                delay = self.base_delay * (2 ** attempt)
                logger.warning(f"Cohere timeout. Retry {attempt+1}/{self.max_retries} in {delay:.1f}s")
                time.sleep(delay)
                last_error = Exception("Timeout")
            except Exception as e:
                last_error = e
                break  # Non-retryable error
        
        # All retries exhausted — fallback to fusion scores
        print(f"[-] Cohere Reranker Error (after {self.max_retries} retries): {last_error}")
        return documents[:top_n]

    async def rerank_async(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = 5,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(self.rerank, query, documents, top_n)


@lru_cache(maxsize=1)
def get_reranker() -> CohereReranker:
    """Return the shared reranker instance."""
    return CohereReranker()


def reset_reranker() -> None:
    get_reranker.cache_clear()


# For backward compatibility
VBPLReranker = get_reranker
