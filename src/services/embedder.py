"""OpenAI embeddings, shared as a process-wide singleton."""
import os
from functools import lru_cache
from typing import List

from dotenv import load_dotenv

from src.core.langfuse_tracing import observe, record_generation

load_dotenv()


class OpenAIEmbedder:
    def __init__(self):
        from openai import OpenAI, AsyncOpenAI
        
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is missing in .env")
            
        self.client = OpenAI(api_key=self.api_key)
        self.async_client = AsyncOpenAI(api_key=self.api_key)
        self.model_name = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        self.vector_size = 1536
        self.device = "cloud"
        
    def _record(self, response) -> None:
        usage = getattr(response, "usage", None)
        tokens = getattr(usage, "total_tokens", None)
        record_generation(model=self.model_name,
                          usage_details={"input": tokens} if isinstance(tokens, int) else None)

    @observe(name="embedding", as_type="embedding", capture_output=False)
    def embed_text(self, text: str) -> List[float]:
        response = self.client.embeddings.create(input=text, model=self.model_name)
        self._record(response)
        return response.data[0].embedding
        
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        # Remove empty strings to avoid OpenAI API errors
        texts = [t if t.strip() else " " for t in texts]
        response = self.client.embeddings.create(input=texts, model=self.model_name)
        return [data.embedding for data in response.data]
        
    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text)
        
    @observe(name="embedding", as_type="embedding", capture_output=False)
    async def embed_query_async(self, text: str) -> List[float]:
        response = await self.async_client.embeddings.create(input=text, model=self.model_name)
        self._record(response)
        return response.data[0].embedding
        
    async def embed_batch_async(self, texts: List[str]) -> List[List[float]]:
        texts = [t if t.strip() else " " for t in texts]
        response = await self.async_client.embeddings.create(input=texts, model=self.model_name)
        return [data.embedding for data in response.data]


@lru_cache(maxsize=1)
def get_embedder() -> OpenAIEmbedder:
    """Return the shared embedder instance."""
    return OpenAIEmbedder()


def preload_embedder():
    """API-based embeddings have no local weights to load."""
    return None


# For backward compatibility
Embedder = get_embedder
