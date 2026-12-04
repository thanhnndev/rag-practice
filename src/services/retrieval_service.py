"""
Retrieval Service Layer

Abstracts retrieval logic and provides a unified interface for both legacy and GraphRAG implementations.
"""
import os
import asyncio
from typing import List, Dict, Any, Optional, Union
from datetime import datetime
import logging

from src.core.config import GRAPHRAG_ENABLED, GRAPHRAG_DEFAULT, GRAPHRAG_VECTOR_WEIGHT, GRAPHRAG_GRAPH_WEIGHT
from src.search.engine import LegalRetrievalEngine  # Legacy engine
from src.graphrag.retriever import GraphRAGRetriever
from src.graphrag.integration_layer import LegacyAdapter
from src.graphrag.performance_monitor import get_global_performance_monitor


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RetrievalService:
    """
    Service layer that abstracts retrieval logic and can switch between legacy and GraphRAG implementations
    """
    def __init__(self):
        self.legacy_engine = LegalRetrievalEngine()
        self.graphrag_retriever = None
        self.legacy_adapter = None
        
        # Use global performance monitor
        self.performance_monitor = get_global_performance_monitor()
        
        # Check if GraphRAG is enabled
        self.use_graphrag = GRAPHRAG_ENABLED
        if not self.use_graphrag:
            logger.info("GraphRAG is disabled, using legacy retrieval")
        else:
            logger.info("GraphRAG is enabled")
        
        # Whether to default to GraphRAG when both are available
        self.default_to_graphrag = GRAPHRAG_DEFAULT
    
    def get_retriever_instance(self, force_legacy: bool = False, force_graphrag: bool = False):
        """
        Get the appropriate retriever instance based on configuration and flags
        """
        if force_graphrag or (self.use_graphrag and (self.default_to_graphrag or force_graphrag)):
            if self.graphrag_retriever is None:
                try:
                    self.graphrag_retriever = GraphRAGRetriever(
                        vector_weight=GRAPHRAG_VECTOR_WEIGHT,
                        graph_weight=GRAPHRAG_GRAPH_WEIGHT
                    )
                    logger.info("GraphRAG retriever initialized")
                except Exception as e:
                    logger.error(f"Failed to initialize GraphRAG retriever: {e}")
                    if not force_graphrag:
                        logger.info("Falling back to legacy engine")
                        return self.legacy_engine
                    else:
                        raise e
            return self.graphrag_retriever
        
        elif force_legacy or not self.use_graphrag:
            return self.legacy_engine
        else:
            return self.legacy_engine
    
    async def retrieve(self, 
                      query: str, 
                      limit: int = 10, 
                      use_graphrag: Optional[bool] = None,
                      target_date: Optional[str] = None,
                      **kwargs) -> List[Dict[str, Any]]:
        """
        Unified retrieval method that can use either legacy or GraphRAG engine
        
        Args:
            query: Search query string
            limit: Maximum number of results
            use_graphrag: Whether to use GraphRAG (overrides default)
            target_date: Target date for temporal reasoning (GraphRAG only)
            **kwargs: Additional parameters
            
        Returns:
            List of search results
        """
        start_time = datetime.now()
        query_id = f"retrieval_{int(start_time.timestamp() * 1000000)}"
        
        # Determine which engine to use
        if use_graphrag is None:
            use_graphrag = self.use_graphrag and self.default_to_graphrag
        
        cache_hit = kwargs.get('use_cache', True)  # Assume cache was checked
        
        try:
            if use_graphrag and self.use_graphrag:
                # Use GraphRAG engine
                retriever = self.get_retriever_instance(force_graphrag=True)
                
                if target_date:
                    # Use temporal reasoning
                    results = await retriever.retrieve_hybrid(
                        query,
                        limit=limit,
                        target_date=target_date,
                        **kwargs
                    )
                else:
                    results = await retriever.retrieve_hybrid(query, limit=limit, **kwargs)

                # Convert GraphRAGResponse to List[Dict] format
                if hasattr(results, 'results'):
                    results = results.results

                # Track metrics
                self.performance_monitor.track_query_performance(
                    query_id=query_id,
                    query_text=query,
                    execution_start_time=start_time.timestamp(),
                    cache_hit=False,
                    vector_results_count=len(results),
                    graph_results_count=len(results),
                    fused_results_count=len(results)
                )

                logger.info(f"GraphRAG retrieval completed for query: {query[:50]}..., got {len(results)} results")
                return results
            
            else:
                # Use legacy engine
                retriever = self.get_retriever_instance(force_legacy=True)
                
                # Convert to legacy format
                legacy_result = retriever.retrieve(query, limit=limit, **kwargs)
                
                # Convert legacy format to new format for consistency
                if isinstance(legacy_result, dict) and 'candidates' in legacy_result:
                    candidates = legacy_result.get('candidates', [])
                    converted_results = []
                    
                    for candidate in candidates:
                        content = candidate.get('content', '')
                        metadata = candidate.get('metadata', {})
                        
                        converted_result = {
                            'id': metadata.get('id', ''),
                            'content': content,
                            'metadata': metadata,
                            'score': candidate.get('score', 0.0),
                            'source': 'legacy',
                            'vector_score': candidate.get('score', 0.0),
                            'graph_score': None
                        }
                        converted_results.append(converted_result)
                    
                    results = converted_results
                else:
                    # Handle other legacy result formats
                    results = []
                    if isinstance(legacy_result, list):
                        for item in legacy_result:
                            if isinstance(item, dict):
                                results.append({
                                    'id': item.get('id', ''),
                                    'content': item.get('content', ''),
                                    'metadata': item.get('metadata', {}),
                                    'score': item.get('score', 0.0),
                                    'source': 'legacy',
                                    'vector_score': item.get('score', 0.0),
                                    'graph_score': None
                                })
                
                # Track metrics
                self.performance_monitor.track_query_performance(
                    query_id=query_id,
                    query_text=query,
                    execution_start_time=start_time.timestamp(),
                    cache_hit=cache_hit,
                    vector_results_count=len(results),
                    graph_results_count=0,  # Legacy doesn't use graph
                    fused_results_count=len(results)
                )
                
                logger.info(f"Legacy retrieval completed for query: {query[:50]}..., got {len(results)} results")
                return results
        
        except Exception as e:
            logger.error(f"Retrieval error: {e}")
            
            # Track error
            self.performance_monitor.track_query_performance(
                query_id=query_id,
                query_text=query,
                execution_start_time=start_time.timestamp(),
                cache_hit=cache_hit,
                error_occurred=True,
                error_message=str(e)
            )
            
            # Return empty results on error
            return []
    
    async def retrieve_with_relationships(self, query: str, limit: int = 10) -> Dict[str, Any]:
        """
        Retrieve with related documents based on graph relationships (GraphRAG only)
        """
        if not self.use_graphrag:
            logger.warning("Relationship retrieval requested but GraphRAG is disabled")
            # Fall back to legacy retrieval
            results = await self.retrieve(query, limit=limit)
            return {
                "main_results": results,
                "related_documents": [],
                "relationships_available": False
            }
        
        try:
            retriever = self.get_retriever_instance(force_graphrag=True)
            result = await retriever.retrieve_with_relationships(query, limit=limit)
            return result
        except Exception as e:
            logger.error(f"Relationship retrieval error: {e}")
            # Fall back to regular retrieval
            results = await self.retrieve(query, limit=limit)
            return {
                "main_results": results,
                "related_documents": [],
                "relationships_available": False,
                "error": str(e)
            }
    
    async def retrieve_with_temporal_context(self, query: str, target_date: str, limit: int = 10) -> Dict[str, Any]:
        """
        Retrieve with temporal context (GraphRAG only)
        """
        if not self.use_graphrag:
            logger.warning("Temporal retrieval requested but GraphRAG is disabled")
            # Fall back to legacy retrieval
            results = await self.retrieve(query, limit=limit)
            return {
                "query": query,
                "target_date": target_date,
                "results": results,
                "temporal_context_applied": False
            }
        
        try:
            # Use the temporal retriever directly
            from src.graphrag.temporal_retriever import TemporalRetriever
            temporal_retriever = TemporalRetriever()
            
            result = await temporal_retriever.retrieve_with_temporal_context(
                query, target_date=target_date, limit=limit
            )
            temporal_retriever.close()
            
            return result
        except Exception as e:
            logger.error(f"Temporal retrieval error: {e}")
            # Fall back to regular retrieval
            results = await self.retrieve(query, limit=limit)
            return {
                "query": query,
                "target_date": target_date,
                "results": results,
                "temporal_context_applied": False,
                "error": str(e)
            }
    
    async def get_amendment_chain(self, doc_id: str) -> List[Dict[str, Any]]:
        """
        Get the amendment chain for a document (GraphRAG only)
        """
        if not self.use_graphrag:
            logger.warning("Amendment chain requested but GraphRAG is disabled")
            return []
        
        try:
            retriever = self.get_retriever_instance(force_graphrag=True)
            return await retriever.get_amendment_chain(doc_id)
        except Exception as e:
            logger.error(f"Amendment chain retrieval error: {e}")
            return []
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform health check of retrieval systems
        """
        health_status = {
            "timestamp": datetime.now().isoformat(),
            "services": {
                "legacy_engine": False,
                "graphrag_engine": False if not self.use_graphrag else None
            },
            "performance_metrics": self.performance_monitor.get_current_metrics()
        }
        
        # Check legacy engine
        try:
            # Simple test query
            test_result = self.legacy_engine.retrieve("test", limit=1)
            health_status["services"]["legacy_engine"] = True
        except Exception as e:
            logger.error(f"Legacy engine health check failed: {e}")
            health_status["services"]["legacy_engine"] = False
        
        # Check GraphRAG engine if enabled
        if self.use_graphrag:
            try:
                retriever = self.get_retriever_instance(force_graphrag=True)
                # Just test that we can get the instance without error
                health_status["services"]["graphrag_engine"] = True
            except Exception as e:
                logger.error(f"GraphRAG engine health check failed: {e}")
                health_status["services"]["graphrag_engine"] = False
        
        return health_status
    
    def close(self):
        """
        Clean up resources
        """
        if self.graphrag_retriever:
            self.graphrag_retriever.close()
        if self.legacy_adapter:
            self.legacy_adapter.close()


def get_retrieval_service() -> RetrievalService:
    """
    Factory function to get retrieval service instance
    """
    return RetrievalService()


# Global instance for easy access
_global_retrieval_service = None


def get_global_retrieval_service() -> RetrievalService:
    """
    Get the global retrieval service instance
    """
    global _global_retrieval_service
    if _global_retrieval_service is None:
        _global_retrieval_service = RetrievalService()
    return _global_retrieval_service


# Example usage
if __name__ == "__main__":
    import asyncio
    
    async def test_retrieval_service():
        service = RetrievalService()
        
        # Test basic retrieval
        results = await service.retrieve("học phí đại học", limit=5)
        print(f"Retrieved {len(results)} results")
        
        for i, result in enumerate(results[:2]):
            print(f"\n{i+1}. Score: {result.get('score', 0):.3f}")
            print(f"   Content: {result.get('content', '')[:100]}...")
        
        # Test health check
        health = await service.health_check()
        print(f"\nHealth check: {health['services']}")
        
        service.close()
    
    # Run test
    asyncio.run(test_retrieval_service())