"""
GraphRAG API Endpoints

Provides new API endpoints specifically for GraphRAG functionality
while maintaining compatibility with existing API structure.
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime

from src.services.retrieval_service import get_global_retrieval_service, RetrievalService
from src.core.config import GRAPHRAG_ENABLED


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Pydantic models for request/response
class GraphRAGSearchRequest(BaseModel):
    """Request model for GraphRAG search"""
    query: str = Field(..., description="Search query string", min_length=1, max_length=1000)
    limit: int = Field(default=10, ge=1, le=100, description="Maximum number of results to return")
    target_date: Optional[str] = Field(None, description="Target date for temporal reasoning (YYYY-MM-DD)")
    use_cache: bool = Field(default=True, description="Whether to use caching")
    vector_weight: Optional[float] = Field(None, ge=0.0, le=1.0, description="Weight for vector search results")
    graph_weight: Optional[float] = Field(None, ge=0.0, le=1.0, description="Weight for graph search results")


class SearchResult(BaseModel):
    """Model for individual search results"""
    id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    source: str
    vector_score: Optional[float] = None
    graph_score: Optional[float] = None


class GraphRAGSearchResponse(BaseModel):
    """Response model for GraphRAG search"""
    query: str
    results: List[SearchResult]
    total_results: int
    execution_time: float
    search_type: str = "graphrag"
    temporal_context: Optional[str] = None


class AmendmentChainRequest(BaseModel):
    """Request model for amendment chain retrieval"""
    doc_id: str = Field(..., description="Document ID to get amendment chain for")


class AmendmentChainResponse(BaseModel):
    """Response model for amendment chain"""
    doc_id: str
    amendment_chain: List[Dict[str, Any]]
    chain_length: int


# Initialize router
router = APIRouter(prefix="/graphrag", tags=["GraphRAG"])


@router.post("/search", response_model=GraphRAGSearchResponse)
async def graphrag_search(
    request: GraphRAGSearchRequest,
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> GraphRAGSearchResponse:
    """
    Perform hybrid search using GraphRAG capabilities.
    
    This endpoint combines vector search (for semantic similarity) with graph search
    (for relationship-based retrieval) to provide more comprehensive results.
    """
    if not GRAPHRAG_ENABLED:
        raise HTTPException(status_code=503, detail="GraphRAG is not enabled")
    
    start_time = datetime.now()
    
    try:
        # Perform retrieval with GraphRAG
        results = await retrieval_service.retrieve(
            query=request.query,
            limit=request.limit,
            use_graphrag=True,
            target_date=request.target_date,
            use_cache=request.use_cache,
            vector_weight=request.vector_weight,
            graph_weight=request.graph_weight
        )
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        # Convert results to response format
        search_results = []
        for result in results:
            search_result = SearchResult(
                id=result.get('id', ''),
                content=result.get('content', ''),
                metadata=result.get('metadata', {}),
                score=result.get('score', 0.0),
                source=result.get('source', 'unknown'),
                vector_score=result.get('vector_score'),
                graph_score=result.get('graph_score')
            )
            search_results.append(search_result)
        
        response = GraphRAGSearchResponse(
            query=request.query,
            results=search_results,
            total_results=len(search_results),
            execution_time=execution_time,
            temporal_context=request.target_date
        )
        
        logger.info(f"GraphRAG search completed: {request.query[:50]}... in {execution_time:.3f}s")
        return response
        
    except Exception as e:
        logger.error(f"GraphRAG search error: {e}")
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")


@router.post("/search-with-relationships", response_model=Dict[str, Any])
async def graphrag_search_with_relationships(
    request: GraphRAGSearchRequest,
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> Dict[str, Any]:
    """
    Perform search with related documents based on graph relationships.
    
    This endpoint returns both main search results and related documents
    connected through graph relationships like amendments, supersessions, etc.
    """
    if not GRAPHRAG_ENABLED:
        raise HTTPException(status_code=503, detail="GraphRAG is not enabled")
    
    start_time = datetime.now()
    
    try:
        result = await retrieval_service.retrieve_with_relationships(
            query=request.query,
            limit=request.limit
        )
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        result["execution_time"] = execution_time
        result["query"] = request.query
        
        logger.info(f"GraphRAG relationship search completed: {request.query[:50]}... in {execution_time:.3f}s")
        return result
        
    except Exception as e:
        logger.error(f"GraphRAG relationship search error: {e}")
        raise HTTPException(status_code=500, detail=f"Relationship search error: {str(e)}")


@router.post("/search-temporal", response_model=Dict[str, Any])
async def graphrag_search_temporal(
    request: GraphRAGSearchRequest,
    target_date: str = Query(..., description="Target date for temporal reasoning (YYYY-MM-DD)"),
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> Dict[str, Any]:
    """
    Perform search with temporal context to find documents valid at a specific date.
    
    This endpoint filters results by document validity periods, showing only documents
    that were active at the specified date.
    """
    if not GRAPHRAG_ENABLED:
        raise HTTPException(status_code=503, detail="GraphRAG is not enabled")
    
    start_time = datetime.now()
    
    try:
        result = await retrieval_service.retrieve_with_temporal_context(
            query=request.query,
            target_date=target_date,
            limit=request.limit
        )
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        result["execution_time"] = execution_time
        
        logger.info(f"GraphRAG temporal search completed: {request.query[:50]}... at {target_date} in {execution_time:.3f}s")
        return result
        
    except Exception as e:
        logger.error(f"GraphRAG temporal search error: {e}")
        raise HTTPException(status_code=500, detail=f"Temporal search error: {str(e)}")


@router.post("/amendment-chain", response_model=AmendmentChainResponse)
async def get_amendment_chain(
    request: AmendmentChainRequest,
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> AmendmentChainResponse:
    """
    Get the amendment chain for a specific document.
    
    This endpoint retrieves all documents that have amended or been amended by
    the specified document, showing the complete amendment history.
    """
    if not GRAPHRAG_ENABLED:
        raise HTTPException(status_code=503, detail="GraphRAG is not enabled")
    
    start_time = datetime.now()
    
    try:
        amendment_chain = retrieval_service.get_amendment_chain(request.doc_id)
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        response = AmendmentChainResponse(
            doc_id=request.doc_id,
            amendment_chain=amendment_chain,
            chain_length=len(amendment_chain)
        )
        
        logger.info(f"Amendment chain retrieved for {request.doc_id} in {execution_time:.3f}s")
        return response
        
    except Exception as e:
        logger.error(f"Amendment chain retrieval error: {e}")
        raise HTTPException(status_code=500, detail=f"Amendment chain error: {str(e)}")


@router.get("/health", response_model=Dict[str, Any])
async def graphrag_health(
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> Dict[str, Any]:
    """
    Health check for GraphRAG components.
    
    Returns the status of GraphRAG services and performance metrics.
    """
    try:
        health = await retrieval_service.health_check()
        health["graphrag_enabled"] = GRAPHRAG_ENABLED
        health["endpoint"] = "graphrag"
        
        logger.info("GraphRAG health check completed")
        return health
        
    except Exception as e:
        logger.error(f"GraphRAG health check error: {e}")
        return {
            "status": "error",
            "error": str(e),
            "graphrag_enabled": GRAPHRAG_ENABLED,
            "endpoint": "graphrag"
        }


@router.get("/features", response_model=Dict[str, Any])
async def graphrag_features() -> Dict[str, Any]:
    """
    Get available GraphRAG features.
    
    Returns information about what GraphRAG features are available and enabled.
    """
    features = {
        "enabled": GRAPHRAG_ENABLED,
        "endpoints": [
            "/search",
            "/search-with-relationships", 
            "/search-temporal",
            "/amendment-chain",
            "/health",
            "/features"
        ],
        "capabilities": [
            "Hybrid vector-graph search",
            "Temporal reasoning",
            "Document relationship discovery",
            "Amendment chain tracking",
            "Multi-tier caching",
            "Performance monitoring"
        ],
        "timestamp": datetime.now().isoformat()
    }
    
    return features


# Legacy compatibility endpoints
@router.post("/legacy-search", response_model=Dict[str, Any])
async def legacy_compatible_search(
    request: GraphRAGSearchRequest,
    retrieval_service: RetrievalService = Depends(get_global_retrieval_service)
) -> Dict[str, Any]:
    """
    Legacy-compatible search endpoint that uses GraphRAG under the hood.
    
    This endpoint maintains the legacy API contract while using GraphRAG technology.
    """
    if not GRAPHRAG_ENABLED:
        raise HTTPException(status_code=503, detail="GraphRAG is not enabled")
    
    start_time = datetime.now()
    
    try:
        # Use retrieval service which can handle both legacy and GraphRAG
        results = await retrieval_service.retrieve(
            query=request.query,
            limit=request.limit,
            use_graphrag=True,  # Force GraphRAG
            target_date=request.target_date,
            use_cache=request.use_cache
        )
        
        execution_time = (datetime.now() - start_time).total_seconds()
        
        # Format response in a legacy-compatible way
        legacy_formatted_results = []
        for result in results:
            legacy_result = {
                "id": result.get('id', ''),
                "content": result.get('content', ''),
                "metadata": result.get('metadata', {}),
                "score": result.get('score', 0.0),
                "similarity_score": result.get('score', 0.0),
                "source": result.get('source', 'graphrag'),
                "vector_score": result.get('vector_score'),
                "graph_score": result.get('graph_score'),
                "original_graphrag_result": result  # Preserve original for new clients
            }
            legacy_formatted_results.append(legacy_result)
        
        response = {
            "query": request.query,
            "results": legacy_formatted_results,
            "total_results": len(legacy_formatted_results),
            "execution_time": execution_time,
            "search_type": "graphrag_legacy_compatible",
            "temporal_context": request.target_date,
            "features_used": ["graphrag", "hybrid_search", "temporal_reasoning"]
        }
        
        logger.info(f"Legacy-compatible search completed: {request.query[:50]}... in {execution_time:.3f}s")
        return response
        
    except Exception as e:
        logger.error(f"Legacy-compatible search error: {e}")
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")


logger.info("GraphRAG API endpoints initialized")