import asyncio
import os
import time
import logging
import requests
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class JinaReranker:
    """External Reranker using Jina AI API"""
    def __init__(self, api_key=None):
        self.api_key = api_key or os.getenv("JINA_API_KEY", "dummy")
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})
        self.url = "https://api.jina.ai/v1/rerank"

    def rerank(self, query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        if not documents: return []
        
        data = {
            "model": "jina-reranker-v2-base-multilingual",
            "query": query,
            "documents": [d['content'] for d in documents],
            "top_n": top_n
        }
        
        try:
            resp = self.session.post(self.url, json=data, timeout=30)
            resp.raise_for_status()
            
            results = resp.json()['results']
            reranked = []
            for item in results:
                idx = item['index']
                doc = documents[idx]
                doc['rerank_score'] = item['relevance_score']
                reranked.append(doc)
            return reranked
        except Exception as e:
            print(f"[-] Jina Reranker Error: {e}")
            return documents[:top_n]

    async def rerank_async(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = 5,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(self.rerank, query, documents, top_n)


class CohereReranker:
    """External Reranker using Cohere API with retry + backoff."""
    def __init__(self, api_key=None):
        self.api_key = api_key or os.getenv("COHERE_API_KEY")
        self.session = requests.Session()
        self.url = "https://api.cohere.com/v1/rerank"
        self.model = os.getenv("COHERE_RERANKER", "rerank-multilingual-v3.0")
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



class DashScopeReranker:
    """External Reranker using DashScope API (Qwen models)"""
    def __init__(self, api_key=None, model_name=None):
        self.api_key = api_key or os.getenv("DASHSCOPE_API_KEY")
        if not self.api_key:
            raise ValueError("DASHSCOPE_API_KEY is missing in .env")
        self.model_name = model_name or os.getenv("DASHSCOPE_RERANKER", "qwen3-rerank")
        import requests
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        })
        self.url = "https://dashscope-intl.aliyuncs.com/compatible-api/v1/reranks"

    def rerank(self, query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        if not documents: return []
        
        data = {
            "model": self.model_name,
            "query": query,
            "documents": [d['content'] for d in documents],
            "top_n": min(top_n, len(documents))
        }
        
        try:
            resp = self.session.post(self.url, json=data, timeout=30)
            resp.raise_for_status()
            
            results = resp.json().get('results', [])
            reranked = []
            for item in results:
                idx = item['index']
                doc = documents[idx]
                doc['rerank_score'] = item['relevance_score']
                reranked.append(doc)
            return reranked
        except Exception as e:
            print(f"[-] DashScope Reranker Error: {e}")
            return documents[:top_n]

    async def rerank_async(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = 5,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        import asyncio
        return await asyncio.to_thread(self.rerank, query, documents, top_n)


class _VBPLReranker:
    """Internal Local Reranker specialized for Vietnamese Legal Documents"""
    def __init__(self, model_name="wanderer2k1/M3-re-reranker-vbpl"):
        from sentence_transformers import CrossEncoder
        import torch
        
        if torch.cuda.is_available():
            gpu_memory_mb = torch.cuda.get_device_properties(0).total_memory / 1024 / 1024
            device = 'cuda' if gpu_memory_mb >= 4096 else 'cpu'
        else:
            device = 'cpu'
        
        self.model = CrossEncoder(
            model_name, 
            device=device,
            trust_remote_code=True
        )
        self.model.model.eval()
        self.device = device

    def rerank(self, query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        if not documents: return []
        
        import torch
        pairs = [[query, d['content']] for d in documents]
        
        try:
            with torch.no_grad():
                scores = self.model.predict(pairs, batch_size=4, show_progress_bar=False)
            
            for i, score in enumerate(scores):
                documents[i]['rerank_score'] = float(score)
            
            reranked = sorted(documents, key=lambda x: x['rerank_score'], reverse=True)
            return reranked[:top_n]
        except Exception as e:
            print(f"[-] Local Reranker Error: {e}")
            return documents[:top_n]

    async def rerank_async(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = 5,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        if not documents:
            return []

        import torch
        pairs = [[query, d["content"]] for d in documents]

        try:
            scores = await asyncio.to_thread(
                self.model.predict,
                pairs,
                batch_size=batch_size,
                show_progress_bar=False,
            )

            with torch.no_grad():
                pass

            for i, score in enumerate(scores):
                documents[i]["rerank_score"] = float(score)

            reranked = sorted(documents, key=lambda x: x["rerank_score"], reverse=True)
            return reranked[:top_n]
        except Exception as e:
            print(f"[-] Local Reranker Async Error: {e}")
            return documents[:top_n]

    def cleanup(self):
        """Free GPU memory and clean up model resources"""
        try:
            import torch
            import gc
            
            # Move model to CPU first
            if hasattr(self, 'model'):
                self.model.model.to('cpu')
                del self.model
            
            # Force garbage collection
            gc.collect()
            
            # Clear CUDA cache
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
                
            print("[+] Local Reranker resources cleaned up.")
        except Exception as e:
            print(f"[-] Reranker cleanup error: {e}")


class OpenAIReranker:
    """External Reranker using OpenAI LLM (gpt-4o-mini) to evaluate relevance"""
    def __init__(self):
        from openai import OpenAI
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is missing in .env")
        self.client = OpenAI(api_key=self.api_key)
        self.model = os.getenv("OPENAI_RERANK_MODEL", "gpt-4o-mini")

    def rerank(self, query: str, documents: List[Dict[str, Any]], top_n: int = 5) -> List[Dict[str, Any]]:
        if not documents:
            return []
            
        import json
        
        system_prompt = (
            "You are an expert Vietnamese legal document ranker.\n"
            "Your task is to evaluate the relevance of several legal document snippets to a user's query.\n"
            "For each document, output a floating-point score between 0.0 (completely irrelevant) and 1.0 (highly relevant, contains the exact answer).\n"
            "You must output a valid JSON object in the exact format: { \"scores\": [ { \"index\": 0, \"score\": 0.95 }, { \"index\": 1, \"score\": 0.12 } ] }\n"
            "Evaluate objectively and carefully, prioritizing exact match of legal provisions, keywords, and context."
        )
        
        user_content = f"Query: {query}\n\n"
        for idx, doc in enumerate(documents):
            user_content += f"--- DOCUMENT {idx} ---\n{doc['content']}\n\n"
            
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content}
                ],
                response_format={"type": "json_object"},
                temperature=0.0,
                max_tokens=1000
            )
            
            res_data = json.loads(response.choices[0].message.content)
            scores_list = res_data.get("scores", [])
            
            scores_map = {item["index"]: item["score"] for item in scores_list if "index" in item and "score" in item}
            
            for idx, doc in enumerate(documents):
                doc["rerank_score"] = float(scores_map.get(idx, 0.0))
                
            reranked = sorted(documents, key=lambda x: x.get("rerank_score", 0.0), reverse=True)
            return reranked[:top_n]
        except Exception as e:
            print(f"[-] OpenAI Reranker Error: {e}")
            # Fallback to current order if API fails
            for idx, doc in enumerate(documents):
                doc["rerank_score"] = 0.0
            return documents[:top_n]

    async def rerank_async(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: int = 5,
        batch_size: int = 16,
    ) -> List[Dict[str, Any]]:
        # Run synchronous completion in a separate thread cleanly
        return await asyncio.to_thread(self.rerank, query, documents, top_n)


class RerankerManager:
    """Singleton manager for reranking models"""
    _instance = None
    _reranker = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RerankerManager, cls).__new__(cls)
        return cls._instance

    def get_reranker(self, model_type: str = None):
        if self._reranker is None:
            model_type = model_type or os.getenv("RERANKER_TYPE", "DASHSCOPE")
            model_type = model_type.upper()
            if model_type == "JINA":
                self._reranker = JinaReranker()
            elif model_type == "OPENAI":
                self._reranker = OpenAIReranker()
            elif model_type == "COHERE":
                self._reranker = CohereReranker()
            elif model_type == "LOCAL":
                self._reranker = _VBPLReranker()
            else:
                self._reranker = DashScopeReranker()
        return self._reranker

    def reset_reranker(self):
        """Clean up and reset the reranker instance"""
        if self._reranker is not None:
            if hasattr(self._reranker, 'cleanup'):
                self._reranker.cleanup()
            self._reranker = None
            print("[+] Reranker instance reset.")


def get_reranker(model_type: str = None):
    """Factory function to get the shared reranker instance"""
    return RerankerManager().get_reranker(model_type)


def reset_reranker():
    """Reset the global reranker singleton"""
    RerankerManager().reset_reranker()

# For backward compatibility
VBPLReranker = get_reranker
