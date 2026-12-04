import asyncio
import os
import sys
import time
from typing import Optional, List, Any
from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.core.logging import get_logger

load_dotenv()
logger = get_logger(component="embedder")

class GoogleEmbedder:
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            raise ValueError("GOOGLE_API_KEY is missing in .env")
        
        self.client = genai.Client(api_key=self.api_key)
        self.model = os.getenv("GOOGLE_AI_MODEL", "gemini-embedding-001")
        self.vector_size = int(os.getenv("QDRANT_VECTOR_SIZE", 768))

    def embed_text(self, text: str, task_type: str = "retrieval_document") -> List[float]:
        try:
            response = self.client.models.embed_content(
                model=self.model,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.vector_size
                )
            )
            return response.embeddings[0].values
        except Exception as e:
            raise RuntimeError(f"Google Embedder Error: {e}")

    def embed_batch(self, texts: List[str], task_type: str = "retrieval_document") -> List[List[float]]:
        try:
            response = self.client.models.embed_content(
                model=self.model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=self.vector_size
                )
            )
            return [emb.values for emb in response.embeddings]
        except Exception as e:
            raise RuntimeError(f"Google Embedder Error for batch: {e}")

    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text, task_type="retrieval_query")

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
        
    def embed_text(self, text: str) -> List[float]:
        response = self.client.embeddings.create(input=text, model=self.model_name)
        return response.data[0].embedding
        
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        # Remove empty strings to avoid OpenAI API errors
        texts = [t if t.strip() else " " for t in texts]
        response = self.client.embeddings.create(input=texts, model=self.model_name)
        return [data.embedding for data in response.data]
        
    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text)
        
    async def embed_query_async(self, text: str) -> List[float]:
        response = await self.async_client.embeddings.create(input=text, model=self.model_name)
        return response.data[0].embedding
        
    async def embed_batch_async(self, texts: List[str]) -> List[List[float]]:
        texts = [t if t.strip() else " " for t in texts]
        response = await self.async_client.embeddings.create(input=texts, model=self.model_name)
        return [data.embedding for data in response.data]

class HuggingFaceEmbedder:
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        import torch
        from huggingface_hub import login

        hf_token = os.getenv("HF_TOKEN")
        if hf_token:
            try:
                login(token=hf_token)
            except Exception as e:
                print(f"[!] Hugging Face login failed: {e}")

        # Device selection logic based on HF_DEVICE environment variable (from profile)
        hf_device_env = os.getenv("HF_DEVICE", "auto").lower()
        if hf_device_env == "cpu":
            device = 'cpu'
        else:  # "cuda" or "auto" - both must satisfy the old VRAM memory constraint
            if torch.cuda.is_available():
                gpu_memory_mb = torch.cuda.get_device_properties(0).total_memory / 1024 / 1024
                device = 'cuda' if gpu_memory_mb >= 4096 else 'cpu'
            else:
                device = 'cpu'

        self.model_name = os.getenv("HF_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        self.model = SentenceTransformer(self.model_name, device=device)
        self.device = device
        
        get_dim = getattr(self.model, "get_embedding_dimension", None) or getattr(
            self.model, "get_sentence_embedding_dimension", None
        )
        self.vector_size = int(get_dim()) if callable(get_dim) else None

    def embed_text(self, text: str) -> List[float]:
        return self.model.encode(text).tolist()

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return self.model.encode(texts).tolist()

    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text)

    async def embed_query_async(self, text: str) -> List[float]:
        result = await asyncio.to_thread(self.model.encode, text)
        return result.tolist()

    async def embed_batch_async(self, texts: List[str]) -> List[List[float]]:
        result = await asyncio.to_thread(self.model.encode, texts)
        return result.tolist()


class OpenAIEmbedder:
    def __init__(self):
        from openai import OpenAI, AsyncOpenAI
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is missing in .env")
        
        self.client = OpenAI(api_key=self.api_key)
        self.async_client = AsyncOpenAI(api_key=self.api_key)
        self.model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        # Match the existing OpenAI-ingested Qdrant collection dimension.
        self.vector_size = int(os.getenv("QDRANT_VECTOR_SIZE", 1536))

    def embed_text(self, text: str) -> List[float]:
        try:
            kwargs = {}
            if "text-embedding-3" in self.model:
                kwargs["dimensions"] = self.vector_size
                
            response = self.client.embeddings.create(
                model=self.model,
                input=text,
                **kwargs
            )
            return response.data[0].embedding
        except Exception as e:
            raise RuntimeError(f"OpenAI Embedder Error: {e}")

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            kwargs = {}
            if "text-embedding-3" in self.model:
                kwargs["dimensions"] = self.vector_size
                
            response = self.client.embeddings.create(
                model=self.model,
                input=texts,
                **kwargs
            )
            return [data.embedding for data in response.data]
        except Exception as e:
            raise RuntimeError(f"OpenAI Embedder Error for batch: {e}")

    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text)

    async def embed_query_async(self, text: str) -> List[float]:
        try:
            kwargs = {}
            if "text-embedding-3" in self.model:
                kwargs["dimensions"] = self.vector_size
                
            response = await self.async_client.embeddings.create(
                model=self.model,
                input=text,
                **kwargs
            )
            return response.data[0].embedding
        except Exception as e:
            raise RuntimeError(f"OpenAI Async Embedder Error: {e}")

    async def embed_batch_async(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            kwargs = {}
            if "text-embedding-3" in self.model:
                kwargs["dimensions"] = self.vector_size
                
            response = await self.async_client.embeddings.create(
                model=self.model,
                input=texts,
                **kwargs
            )
            return [data.embedding for data in response.data]
        except Exception as e:
            raise RuntimeError(f"OpenAI Async Embedder Error for batch: {e}")


class CohereEmbedder:
    def __init__(self):
        from openai import OpenAI, AsyncOpenAI
        self.api_key = os.getenv("COHERE_API_KEY")
        if not self.api_key:
            raise ValueError("COHERE_API_KEY is missing in .env")
        
        cohere_base = "https://api.cohere.ai/compatibility/v1"
        self.client = OpenAI(api_key=self.api_key, base_url=cohere_base)
        self.async_client = AsyncOpenAI(api_key=self.api_key, base_url=cohere_base)
        self.model = os.getenv("COHERE_EMBED_MODEL", "embed-multilingual-v3.0")
        self.vector_size = int(os.getenv("QDRANT_VECTOR_SIZE", 768))

    def embed_text(self, text: str) -> List[float]:
        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=text,
            )
            return response.data[0].embedding
        except Exception as e:
            raise RuntimeError(f"Cohere Embedder Error: {e}")

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=texts,
            )
            return [data.embedding for data in response.data]
        except Exception as e:
            raise RuntimeError(f"Cohere Embedder Error for batch: {e}")

    def embed_query(self, text: str) -> List[float]:
        return self.embed_text(text)

    async def embed_query_async(self, text: str) -> List[float]:
        try:
            response = await self.async_client.embeddings.create(
                model=self.model,
                input=text,
            )
            return response.data[0].embedding
        except Exception as e:
            raise RuntimeError(f"Cohere Async Embedder Error: {e}")

    async def embed_batch_async(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        try:
            response = await self.async_client.embeddings.create(
                model=self.model,
                input=texts,
            )
            return [data.embedding for data in response.data]
        except Exception as e:
            raise RuntimeError(f"Cohere Async Embedder Error for batch: {e}")


class EmbedderManager:
    """Singleton manager for the embedding model"""
    _instance = None
    _embedder = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(EmbedderManager, cls).__new__(cls)
        return cls._instance

    def get_embedder(self):
        if self._embedder is None:
            model_type = os.getenv("EMBEDDING_MODEL", "OPENAI").upper()
            if model_type == "GOOGLE":
                self._embedder = GoogleEmbedder()
            elif model_type == "OPENAI":
                self._embedder = OpenAIEmbedder()
            elif model_type == "COHERE":
                self._embedder = CohereEmbedder()
            elif model_type == "HF":
                self._embedder = HuggingFaceEmbedder()
            else:
                self._embedder = OpenAIEmbedder()
        return self._embedder


def get_embedder():
    """Factory function to get the shared embedder instance"""
    return EmbedderManager().get_embedder()


def preload_embedder():
    """Load and return the shared embedder, logging useful startup metadata.

    For API-based embedders (OpenAI, Google, Cohere) this is a no-op —
    no local model weights to preload. Only HF/local embedders trigger
    actual model loading.
    """
    model_type = os.getenv("EMBEDDING_MODEL", "HF")
    if model_type.upper() in ("OPENAI", "GOOGLE", "COHERE"):
        logger.info(
            "embedder_preload_skipped",
            model_type=model_type,
            reason="api_based_no_local_weights",
        )
        return None

    start = time.perf_counter()
    embedder = get_embedder()
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        "embedding_model_loaded",
        model_name=getattr(embedder, "model_name", getattr(embedder, "model", "unknown")),
        device=getattr(embedder, "device", "remote"),
        vector_size=getattr(embedder, "vector_size", None),
        elapsed_ms=elapsed_ms,
    )
    return embedder

# For backward compatibility
Embedder = get_embedder

if __name__ == "__main__":
    # Simple test to verify embedding works
    hf_embedder = HuggingFaceEmbedder()
    
    test_text = "This is a test document for embedding."
    
    hf_embedding = hf_embedder.embed_text(test_text)
    
    print("Hugging Face Embedding:", hf_embedding[:5], "...")
