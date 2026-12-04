"""
Fusion Engine for GraphRAG

Combines vector search results with graph search results using weighted scoring,
Reciprocal Rank Fusion (RRF), and content-based deduplication.
"""
import numpy as np
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import logging
import hashlib
from datetime import datetime
import re


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """Data class for retrieval results"""
    id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    source: str
    vector_score: float = None
    graph_score: float = None
    rerank_score: float = None
    temporal_context: str = None


class FusionEngine:
    """
    Fuses vector and graph search results with sophisticated algorithms
    """
    def __init__(self, vector_weight: float = 0.6, graph_weight: float = 0.4, rrf_k: int = 20):
        self.vector_weight = vector_weight
        self.graph_weight = graph_weight
        self.rrf_k = rrf_k  # Constant for Reciprocal Rank Fusion
    
    def fuse_results(
        self, 
        vector_results: List[RetrievalResult], 
        graph_results: List[RetrievalResult], 
        limit: int = 10,
        vector_weight: float = None,
        graph_weight: float = None
    ) -> List[RetrievalResult]:
        """
        Fuse vector and graph search results with weighted scoring and RRF.
        
        Args:
            vector_results: Results from vector search
            graph_results: Results from graph search
            limit: Number of results to return
            vector_weight: Override default vector weight
            graph_weight: Override default graph weight
            
        Returns:
            Fused list of results sorted by combined score
        """
        v_weight = vector_weight or self.vector_weight
        g_weight = graph_weight or self.graph_weight
        
        # Normalize weights to sum to 1
        total_weight = v_weight + g_weight
        if total_weight > 0:
            v_weight = v_weight / total_weight
            g_weight = g_weight / total_weight
        
        # Create a mapping of all results by ID to combine scores
        all_results = {}
        
        # Add vector results with their scores
        for i, result in enumerate(vector_results):
            result_id = result.id
            if result_id not in all_results:
                all_results[result_id] = {
                    'result': result,
                    'vector_rank': i + 1,
                    'vector_score': result.score,
                    'graph_rank': None,
                    'graph_score': None,
                    'combined_score': 0.0
                }
            else:
                # Update existing result with vector information
                all_results[result_id]['vector_rank'] = i + 1
                all_results[result_id]['vector_score'] = result.score
        
        # Add graph results with their scores
        for i, result in enumerate(graph_results):
            result_id = result.id
            if result_id not in all_results:
                all_results[result_id] = {
                    'result': result,
                    'vector_rank': None,
                    'vector_score': None,
                    'graph_rank': i + 1,
                    'graph_score': result.score,
                    'combined_score': 0.0
                }
            else:
                # Update existing result with graph information
                all_results[result_id]['graph_rank'] = i + 1
                all_results[result_id]['graph_score'] = result.score
        
        # Calculate max scores for normalization to ensure both distributions map to [0, 1]
        max_vector_score = max([abs(r.score) for r in vector_results]) if vector_results else 1.0
        max_graph_score = max([abs(r.score) for r in graph_results]) if graph_results else 1.0
        
        if max_vector_score == 0:
            max_vector_score = 1.0
        if max_graph_score == 0:
            max_graph_score = 1.0

        # Calculate combined scores using weighted fusion with normalized scores
        for result_id, data in all_results.items():
            raw_vector_score = data['vector_score'] or 0
            raw_graph_score = data['graph_score'] or 0
            
            # Max-score normalization
            vector_score = raw_vector_score / max_vector_score
            graph_score = raw_graph_score / max_graph_score
            
            # Combine scores using configured weights
            combined_score = (vector_score * v_weight) + (graph_score * g_weight)
            
            # Boost score if result appears in both vector and graph results (indicates high relevance)
            if data['vector_rank'] and data['graph_rank']:
                combined_score *= 1.2  # Boost for cross-confirmation
            
            data['combined_score'] = combined_score
        
        # Sort by combined score in descending order
        sorted_results = sorted(
            all_results.values(),
            key=lambda x: x['combined_score'],
            reverse=True
        )
        
        # Create final results with fused scores
        final_results = []
        for data in sorted_results[:limit]:
            original_result = data['result']
            # Create new result with fused score
            fused_result = RetrievalResult(
                id=original_result.id,
                content=original_result.content,
                metadata=original_result.metadata,
                score=data['combined_score'],
                source="hybrid",
                vector_score=data['vector_score'],
                graph_score=data['graph_score'],
                rerank_score=original_result.rerank_score,
                temporal_context=original_result.temporal_context
            )
            final_results.append(fused_result)
        
        return final_results
    
    def compute_rrf_score(self, rank: int, k: int = 20) -> float:
        """
        Compute Reciprocal Rank Fusion score for a given rank.
        
        Args:
            rank: Position in the ranked list (1-indexed)
            k: Smoothing constant
            
        Returns:
            RRF score (between 0 and 1)
        """
        return 1.0 / (k + rank)
    
    def rrf_fusion(
        self, 
        vector_results: List[RetrievalResult], 
        graph_results: List[RetrievalResult], 
        limit: int = 10,
        vector_weight: float = 0.4,
        graph_weight: float = 0.6,
        k: int = 20
    ) -> List[RetrievalResult]:
        """
        Perform Weighted Reciprocal Rank Fusion (RRF) to combine results.
        
        Args:
            vector_results: Results from vector search
            graph_results: Results from graph search
            limit: Number of results to return
            vector_weight: Weight for vector rank
            graph_weight: Weight for graph rank (default 0.6 to boost highly specific graph results)
            k: Smoothing constant for RRF (default 20 to emphasize top ranked docs)
            
        Returns:
            RRF-fused list of results sorted by weighted RRF score
        """
        # Create a mapping of all results to their RRF scores
        rrf_scores = {}
        
        # Calculate RRF scores for vector results
        for i, result in enumerate(vector_results):
            result_id = result.id
            rrf_score = vector_weight * self.compute_rrf_score(i + 1, k=k)
            
            if result_id not in rrf_scores:
                rrf_scores[result_id] = {
                    'result': result,
                    'rrf_score': rrf_score,
                    'sources': ['vector']
                }
            else:
                rrf_scores[result_id]['rrf_score'] += rrf_score
                rrf_scores[result_id]['sources'].append('vector')
        
        # Calculate RRF scores for graph results
        for i, result in enumerate(graph_results):
            result_id = result.id
            rrf_score = graph_weight * self.compute_rrf_score(i + 1, k=k)
            
            if result_id not in rrf_scores:
                rrf_scores[result_id] = {
                    'result': result,
                    'rrf_score': rrf_score,
                    'sources': ['graph']
                }
            else:
                rrf_scores[result_id]['rrf_score'] += rrf_score
                rrf_scores[result_id]['sources'].append('graph')
        
        # Sort by RRF score in descending order
        sorted_results = sorted(
            rrf_scores.values(),
            key=lambda x: x['rrf_score'],
            reverse=True
        )
        
        # Create final results with RRF scores
        final_results = []
        for data in sorted_results[:limit]:
            original_result = data['result']
            # Create new result with RRF score
            rrf_result = RetrievalResult(
                id=original_result.id,
                content=original_result.content,
                metadata=original_result.metadata,
                score=data['rrf_score'],
                source=f"rrf_{'_'.join(data['sources'])}",
                vector_score=getattr(original_result, 'vector_score', None),
                graph_score=getattr(original_result, 'graph_score', None),
                rerank_score=getattr(original_result, 'rerank_score', None),
                temporal_context=getattr(original_result, 'temporal_context', None)
            )
            final_results.append(rrf_result)
        
        return final_results
    
    def deduplicate_results(
        self, 
        results: List[RetrievalResult], 
        similarity_threshold: float = 0.8
    ) -> List[RetrievalResult]:
        """
        Remove duplicate or highly similar results using TF-IDF and cosine similarity.
        
        Args:
            results: List of results to deduplicate
            similarity_threshold: Threshold for considering results similar (0-1)
            
        Returns:
            Deduplicated list of results
        """
        if len(results) <= 1:
            return results
            
        def get_comparable_content(r: RetrievalResult) -> str:
            breadcrumb = r.metadata.get("breadcrumb", "")
            if breadcrumb and r.content.startswith(breadcrumb):
                return r.content[len(breadcrumb):].strip()
            return r.content

        contents = [get_comparable_content(r) for r in results]
        
        try:
            vectorizer = TfidfVectorizer(
                lowercase=True,
                stop_words=None,
                ngram_range=(1, 3),
                max_features=1000
            )
            tfidf_matrix = vectorizer.fit_transform(contents)
            similarity_matrix = cosine_similarity(tfidf_matrix)
            
            keep_indices = set(range(len(results)))
            
            for i in range(len(results)):
                if i not in keep_indices:
                    continue
                for j in range(i + 1, len(results)):
                    if j not in keep_indices:
                        continue
                        
                    if similarity_matrix[i][j] > similarity_threshold:
                        # Cross-document guard: NEVER dedup chunks from different documents
                        doc_id_i = results[i].metadata.get("doc_id") or results[i].metadata.get("title")
                        doc_id_j = results[j].metadata.get("doc_id") or results[j].metadata.get("title")
                        if doc_id_i != doc_id_j:
                            continue  # Different documents — keep both
                        
                        bc_i = results[i].metadata.get("breadcrumb", "")
                        bc_j = results[j].metadata.get("breadcrumb", "")
                        if bc_i != bc_j:
                            continue  # khác nhau điều/khoản — không dedup
                            
                        if results[i].score >= results[j].score:
                            keep_indices.discard(j)
                        else:
                            keep_indices.discard(i)
            
            filtered_results = [results[i] for i in sorted(keep_indices)]
            logger.debug(f"Deduplication: {len(results)} -> {len(filtered_results)} results")
            return filtered_results
            
        except Exception as e:
            logger.warning(f"Deduplication failed: {e}, returning original results")
            return results
    
    def temporal_fusion(
        self,
        results: List[RetrievalResult],
        target_date: str = None,
        date_decay_factor: float = 0.9
    ) -> List[RetrievalResult]:
        """
        Apply temporal scoring adjustment based on document dates.
        
        Args:
            results: List of results to apply temporal scoring to
            target_date: Target date for temporal context (YYYY-MM-DD)
            date_decay_factor: Factor for date-based score adjustment
            
        Returns:
            Results with temporal scoring adjustments
        """
        if not target_date:
            return results
        
        try:
            from datetime import datetime
            target_dt = datetime.strptime(target_date, "%Y-%m-%d")
            
            temporal_results = []
            for result in results:
                # Get document date from metadata
                doc_date_str = result.metadata.get('effective_date') or result.metadata.get('issue_date')
                
                if doc_date_str:
                    try:
                        doc_dt = datetime.strptime(doc_date_str, "%Y-%m-%d")
                        # Calculate days difference
                        days_diff = abs((target_dt - doc_dt).days)
                        
                        # Apply temporal decay based on date proximity
                        # More recent documents (closer to target date) get higher scores
                        temporal_adjustment = date_decay_factor ** (days_diff / 365.0)  # Annual decay
                        
                        # Adjust score based on temporal relevance
                        adjusted_score = result.score * temporal_adjustment
                        
                        # Create new result with adjusted score
                        temporal_result = RetrievalResult(
                            id=result.id,
                            content=result.content,
                            metadata=result.metadata,
                            score=adjusted_score,
                            source=result.source,
                            vector_score=result.vector_score,
                            graph_score=result.graph_score,
                            rerank_score=result.rerank_score,
                            temporal_context=target_date
                        )
                        temporal_results.append(temporal_result)
                    except ValueError:
                        # If date parsing fails, keep original score
                        temporal_results.append(result)
                else:
                    # If no date available, keep original result
                    temporal_results.append(result)
            
            # Re-sort by adjusted temporal scores
            temporal_results.sort(key=lambda x: x.score, reverse=True)
            return temporal_results
            
        except Exception as e:
            logger.warning(f"Temporal fusion failed: {e}, returning original results")
            return results


def create_default_fusion_engine() -> FusionEngine:
    """
    Create a default fusion engine with standard configuration.
    
    Returns:
        Configured FusionEngine instance
    """
    return FusionEngine(
        vector_weight=0.6,
        graph_weight=0.4,
        rrf_k=60
    )


# Example usage and testing
if __name__ == "__main__":
    # Example of how to use the fusion engine
    fusion_engine = create_default_fusion_engine()
    
    # Create sample results
    vector_results = [
        RetrievalResult(
            id="vec1",
            content="Content about university tuition fees",
            metadata={"title": "Tuition Regulation", "date": "2023-01-01"},
            score=0.8,
            source="vector"
        ),
        RetrievalResult(
            id="vec2", 
            content="Content about teacher salary regulations",
            metadata={"title": "Salary Regulation", "date": "2022-06-15"},
            score=0.7,
            source="vector"
        )
    ]
    
    graph_results = [
        RetrievalResult(
            id="graph1",
            content="Content about university tuition fees and related amendments",
            metadata={"title": "Tuition Amendment", "date": "2023-05-01"},
            score=0.9,
            source="graph"
        ),
        RetrievalResult(
            id="vec1",  # Same as vector result
            content="Content about university tuition fees",
            metadata={"title": "Tuition Regulation", "date": "2023-01-01"},
            score=0.8,
            source="graph"
        )
    ]
    
    # Test fusion
    fused_results = fusion_engine.fuse_results(vector_results, graph_results, limit=5)
    print(f"Fused results: {len(fused_results)}")
    for result in fused_results:
        print(f"  ID: {result.id}, Score: {result.score:.3f}, Source: {result.source}")
    
    # Test RRF fusion
    rrf_results = fusion_engine.rrf_fusion(vector_results, graph_results, limit=5)
    print(f"\nRRF results: {len(rrf_results)}")
    for result in rrf_results:
        print(f"  ID: {result.id}, Score: {result.score:.3f}, Sources: {result.source}")
    
    # Test deduplication
    dedup_results = fusion_engine.deduplicate_results(fused_results, similarity_threshold=0.8)
    print(f"\nDeduplicated results: {len(dedup_results)}")
    
    # Test temporal fusion
    temporal_results = fusion_engine.temporal_fusion(fused_results, target_date="2023-03-01")
    print(f"\nTemporal results: {len(temporal_results)}")