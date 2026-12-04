"""
GraphRAG Type Definitions

Type definitions for GraphRAG system components.
"""
from dataclasses import dataclass
from typing import Dict, Any, Optional, List
from datetime import datetime


@dataclass
class RetrievalResult:
    """Represents a single retrieval result"""
    id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    source: str
    vector_score: Optional[float] = None
    graph_score: Optional[float] = None
    rerank_score: Optional[float] = None
    temporal_context: Optional[str] = None


@dataclass
class GraphRelationship:
    """Represents a relationship between legal documents"""
    source_id: str
    target_id: str
    relationship_type: str
    confidence: float
    properties: Optional[Dict[str, Any]] = None


@dataclass
class TemporalContext:
    """Temporal context for legal document queries"""
    target_date: Optional[str] = None
    date_filter_applied: bool = False
    validity_period: Optional[Dict[str, str]] = None
    temporal_notes: Optional[str] = None


@dataclass
class RetrievalStats:
    """Statistics for retrieval operations"""
    query_id: str
    query_text: str
    execution_time: float
    results_returned: int
    vector_results_count: int
    graph_results_count: int
    fused_results_count: int
    cache_hit: bool = False
    error_occurred: bool = False
    error_details: Optional[str] = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()