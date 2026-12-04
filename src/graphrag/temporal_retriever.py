"""
Temporal Retriever for GraphRAG

Handles temporal reasoning for legal documents, including validity periods,
amendment chains, and document status at specific dates.
"""
import asyncio
import time
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
from dataclasses import dataclass

from src.neo4j.neo4j_connection import get_neo4j_driver
from src.graphrag.retriever import GraphRAGRetriever, RetrievalResult


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class TemporalResult:
    """Temporal result with validity information"""
    id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    temporal_validity: Dict[str, Any]  # Contains validity information
    source: str = "temporal"


class TemporalRetriever:
    """
    Handles temporal reasoning for legal document retrieval
    """
    def __init__(self):
        self.neo4j_driver = get_neo4j_driver()
        self.base_retriever = GraphRAGRetriever()
    
    def parse_date(self, date_str: str) -> Optional[datetime]:
        """
        Parse date string in various Vietnamese legal formats
        
        Args:
            date_str: Date string to parse
            
        Returns:
            Parsed datetime object or None if parsing fails
        """
        if not date_str:
            return None
        
        # Common date formats in Vietnamese legal documents
        formats = [
            '%Y-%m-%d',      # YYYY-MM-DD
            '%d/%m/%Y',      # DD/MM/YYYY
            '%d-%m-%Y',      # DD-MM-YYYY
            '%Y/%m/%d',      # YYYY/MM/DD
            '%d.%m.%Y',      # DD.MM.YYYY
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue
        
        logger.warning(f"Could not parse date: {date_str}")
        return None
    
    def format_date(self, dt: datetime) -> str:
        """
        Format datetime as ISO string
        
        Args:
            dt: Datetime object to format
            
        Returns:
            Formatted date string in YYYY-MM-DD format
        """
        return dt.strftime('%Y-%m-%d') if dt else ""
    
    async def retrieve_with_temporal_context(
        self,
        query: str,
        target_date: str,
        limit: int = 10,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Retrieve documents with temporal context filtering.
        
        Args:
            query: Search query string
            target_date: Target date for temporal filtering (YYYY-MM-DD format)
            limit: Number of results to return
            **kwargs: Additional parameters
            
        Returns:
            Dictionary with temporal search results
        """
        start_time = time.time()
        query_id = f"temporal_{int(start_time * 1000000)}"
        
        # Validate target date format
        try:
            target_dt = self.parse_date(target_date)
            if not target_dt:
                raise ValueError(f"Invalid target date format: {target_date}")
            target_iso = self.format_date(target_dt)
        except ValueError as e:
            logger.error(f"Invalid target date: {e}")
            return {
                "query": query,
                "target_date": target_date,
                "error": f"Invalid date format: {e}",
                "results": [],
                "total_results": 0,
                "execution_time": 0.0,
                "temporal_context_applied": False
            }
        
        # Get base results (without temporal filtering)
        base_results = await self.base_retriever.retrieve_hybrid(query, limit=limit*2, **kwargs)
        
        # Filter results based on temporal validity
        temporal_results = []
        for result in base_results.results:
            doc_id = result.get('metadata', {}).get('doc_id', '')
            if doc_id:
                # Get temporal validity for this document at target date
                validity_info = await self.get_document_validity_at_date(doc_id, target_iso)
                
                # Only include if document was valid at target date
                if validity_info.get('is_valid_at_date', False):
                    temporal_result = {
                        **result,
                        'temporal_validity': validity_info,
                        'temporal_score_modifier': validity_info.get('confidence', 1.0)
                    }
                    temporal_results.append(temporal_result)
        
        # Sort by temporal-adjusted score
        temporal_results.sort(
            key=lambda x: x.get('score', 0) * x.get('temporal_score_modifier', 1.0),
            reverse=True
        )
        
        # Limit to requested number
        final_results = temporal_results[:limit]
        
        execution_time = time.time() - start_time
        
        response = {
            "query": query,
            "target_date": target_iso,
            "results": final_results,
            "total_results": len(final_results),
            "execution_time": execution_time,
            "temporal_context_applied": True,
            "documents_filtered_by_temporal_context": len(base_results.results) - len(final_results),
            "query_id": query_id
        }
        
        logger.info(f"Temporal retrieval completed in {execution_time:.3f}s: {len(final_results)} valid results at {target_iso}")
        return response
    
    async def get_document_validity_at_date(self, doc_id: str, target_date: str) -> Dict[str, Any]:
        """
        Get the validity status of a document at a specific date.
        
        Args:
            doc_id: Document ID to check
            target_date: Target date (YYYY-MM-DD format)
            
        Returns:
            Dictionary with validity information
        """
        try:
            target_dt = self.parse_date(target_date)
            if not target_dt:
                return {
                    "is_valid_at_date": False,
                    "error": "Invalid target date format",
                    "confidence": 0.0
                }
            
            with self.neo4j_driver.session() as session:
                # Query to check document validity at target date
                query = """
                MATCH (doc:Document {id: $doc_id})
                
                // Check if document was issued before or on target date
                WITH doc
                WHERE doc.issue_date IS NULL OR doc.issue_date <= $target_date
                
                // Check if document was effective before or on target date
                WITH doc
                WHERE doc.effective_date IS NULL OR doc.effective_date <= $target_date
                
                // Check if document was not superseded by anything effective before target date
                OPTIONAL MATCH (superseding_doc:Document)-[:SUPERSEDES]->(doc)
                WHERE superseding_doc.effective_date <= $target_date
                
                // Check if document status is Active at the time
                WITH doc, superseding_doc
                WHERE doc.status IN ['Active', 'Còn hiệu lực', 'Con hieu luc'] OR doc.status IS NULL
                  AND superseding_doc IS NULL  // Document was not superseded at target date
                
                // Check for amendments that modified this document at or before target date
                OPTIONAL MATCH (amending_doc:Document)-[:AMENDS|:REVOKES|:SPECIFIES]->(doc)
                WHERE amending_doc.effective_date <= $target_date
                
                RETURN 
                  doc.id AS doc_id,
                  doc.title AS title,
                  doc.status AS status,
                  doc.issue_date AS issue_date,
                  doc.effective_date AS effective_date,
                  doc.doc_type AS doc_type,
                  collect(DISTINCT {
                    id: amending_doc.id,
                    title: amending_doc.title,
                    effective_date: amending_doc.effective_date
                  }) AS amendments_at_date
                """
                
                result = session.run(query, {
                    "doc_id": doc_id,
                    "target_date": target_date
                })
                
                record = result.single()
                if not record:
                    return {
                        "is_valid_at_date": False,
                        "reason": "Document not found or was not valid at target date",
                        "confidence": 0.5
                    }
                
                # Build validity information
                validity_info = {
                    "is_valid_at_date": True,
                    "document_id": record["doc_id"],
                    "title": record["title"],
                    "status": record["status"],
                    "issue_date": record["issue_date"],
                    "effective_date": record["effective_date"],
                    "document_type": record["doc_type"],
                    "amendments_at_date": [a for a in record["amendments_at_date"] if a.get('id')],
                    "confidence": 0.9 if record["amendments_at_date"] else 0.8
                }
                
                return validity_info
        
        except Exception as e:
            logger.error(f"Error checking document validity for {doc_id} at {target_date}: {e}")
            return {
                "is_valid_at_date": False,
                "error": str(e),
                "confidence": 0.0
            }
    
    async def get_amendment_chain(self, doc_id: str) -> Dict[str, Any]:
        """
        Get the amendment chain for a document (past and future amendments).
        
        Args:
            doc_id: Document ID to get amendment chain for
            
        Returns:
            Dictionary with amendment chain information
        """
        try:
            with self.neo4j_driver.session() as session:
                # Query to get full amendment chain
                query = """
                MATCH (doc:Document {id: $doc_id})
                
                // Get all documents that amend/revoke/specify this one (future amendments)
                OPTIONAL MATCH (amending_doc:Document)-[:AMENDS|:REVOKES|:SPECIFIES]->(doc)
                
                // Get all documents that this one amends/revokes/specifies (previous versions)
                OPTIONAL MATCH (doc)-[:AMENDS|:REVOKES|:SPECIFIES]->(amended_doc:Document)
                
                // Get all documents that supersede this one
                OPTIONAL MATCH (superseding_doc:Document)-[:SUPERSEDES]->(doc)
                
                // Get all documents that this one supersedes
                OPTIONAL MATCH (doc)-[:SUPERSEDES]->(superseded_doc:Document)
                
                RETURN 
                  doc.id AS original_doc_id,
                  doc.title AS original_title,
                  doc.status AS original_status,
                  doc.effective_date AS original_date,
                  collect(DISTINCT {
                    id: amending_doc.id,
                    title: amending_doc.title,
                    effective_date: amending_doc.effective_date,
                    status: amending_doc.status
                  }) AS amendments_to_this_doc,
                  collect(DISTINCT {
                    id: amended_doc.id,
                    title: amended_doc.title,
                    effective_date: amended_doc.effective_date,
                    status: amended_doc.status
                  }) AS amendments_by_this_doc,
                  collect(DISTINCT {
                    id: superseding_doc.id,
                    title: superseding_doc.title,
                    effective_date: superseding_doc.effective_date,
                    status: superseding_doc.status
                  }) AS superseding_docs,
                  collect(DISTINCT {
                    id: superseded_doc.id,
                    title: superseded_doc.title,
                    effective_date: superseded_doc.effective_date,
                    status: superseded_doc.status
                  }) AS superseded_docs
                """
                
                result = session.run(query, {"doc_id": doc_id})
                record = result.single()
                
                if not record:
                    return {
                        "doc_id": doc_id,
                        "amendment_chain": [],
                        "error": "Document not found",
                        "chain_type": "not_found"
                    }
                
                # Build amendment chain
                amendment_chain = {
                    "original_document": {
                        "id": record["original_doc_id"],
                        "title": record["original_title"],
                        "status": record["original_status"],
                        "effective_date": record["original_date"]
                    },
                    "amendments_to_this_doc": [a for a in record["amendments_to_this_doc"] if a.get('id')],
                    "amendments_by_this_doc": [a for a in record["amendments_by_this_doc"] if a.get('id')],
                    "superseding_docs": [s for s in record["superseding_docs"] if s.get('id')],
                    "superseded_docs": [s for s in record["superseded_docs"] if s.get('id')],
                    "total_related_docs": (
                        len(record["amendments_to_this_doc"]) +
                        len(record["amendments_by_this_doc"]) +
                        len(record["superseding_docs"]) +
                        len(record["superseded_docs"])
                    )
                }
                
                return amendment_chain
        
        except Exception as e:
            logger.error(f"Error getting amendment chain for {doc_id}: {e}")
            return {
                "doc_id": doc_id,
                "amendment_chain": [],
                "error": str(e),
                "chain_type": "error"
            }
    
    async def get_document_history_at_date(self, query: str, target_date: str, limit: int = 10) -> Dict[str, Any]:
        """
        Get legal documents that were in effect at a specific date.
        
        Args:
            query: Search query for documents that were active
            target_date: Target date to check document validity
            limit: Maximum number of results to return
            
        Returns:
            Dictionary with documents valid at the specified date
        """
        start_time = time.time()
        
        try:
            target_dt = self.parse_date(target_date)
            if not target_dt:
                return {
                    "query": query,
                    "target_date": target_date,
                    "results": [],
                    "total_results": 0,
                    "error": f"Invalid date format: {target_date}",
                    "execution_time": 0.0
                }
            
            # First, get results from base retriever without temporal constraints
            base_results = await self.base_retriever.retrieve_hybrid(query, limit=limit*2)
            
            # Filter results based on validity at target date
            valid_results = []
            for result in base_results.results:
                doc_id = result.get('metadata', {}).get('doc_id', '')
                if doc_id:
                    validity_info = await self.get_document_validity_at_date(doc_id, target_date)
                    if validity_info.get('is_valid_at_date', False):
                        # Include temporal validity info in result
                        temporal_result = {
                            **result,
                            "temporal_validity": validity_info
                        }
                        valid_results.append(temporal_result)
            
            # Sort by score (with temporal context)
            valid_results.sort(key=lambda x: x.get('score', 0), reverse=True)
            
            # Limit results
            final_results = valid_results[:limit]
            
            execution_time = time.time() - start_time
            
            response = {
                "query": query,
                "target_date": target_date,
                "results": final_results,
                "total_results": len(final_results),
                "execution_time": execution_time,
                "total_documents_considered": len(base_results.results),
                "documents_filtered_by_temporal_context": len(base_results.results) - len(final_results)
            }
            
            logger.info(f"Document history retrieval completed in {execution_time:.3f}s: {len(final_results)} valid documents at {target_date}")
            return response
            
        except Exception as e:
            logger.error(f"Error in document history retrieval: {e}")
            execution_time = time.time() - start_time
            return {
                "query": query,
                "target_date": target_date,
                "results": [],
                "total_results": 0,
                "error": str(e),
                "execution_time": execution_time
            }
    
    async def get_document_status_timeline(self, doc_ids: List[str]) -> Dict[str, Any]:
        """
        Get the status timeline for multiple documents.
        
        Args:
            doc_ids: List of document IDs to get timeline for
            
        Returns:
            Dictionary with status timelines for each document
        """
        try:
            with self.neo4j_driver.session() as session:
                query = """
                UNWIND $doc_ids AS doc_id
                MATCH (doc:Document {id: doc_id})
                
                // Get related amendment/supersession events
                OPTIONAL MATCH (doc)<-[r:AMENDS|:REVOKES|:SPECIFIES|:SUPERSEDES]-(modifier:Document)
                
                RETURN 
                  doc.id AS doc_id,
                  doc.title AS title,
                  doc.status AS current_status,
                  doc.issue_date AS issue_date,
                  doc.effective_date AS effective_date,
                  doc.doc_type AS doc_type,
                  collect(DISTINCT {
                    id: modifier.id,
                    title: modifier.title,
                    effective_date: modifier.effective_date,
                    status: modifier.status,
                    relationship_type: type(r)
                  }) AS modification_events
                ORDER BY doc_id
                """
                
                result = session.run(query, {"doc_ids": doc_ids})
                
                timelines = {}
                for record in result:
                    doc_id = record["doc_id"]
                    
                    # Sort modification events by date
                    mod_events = [e for e in record["modification_events"] if e.get('id')]
                    mod_events.sort(key=lambda x: x.get('effective_date', ''), reverse=True)
                    
                    timelines[doc_id] = {
                        "document_info": {
                            "title": record["title"],
                            "current_status": record["status"],
                            "issue_date": record["issue_date"],
                            "effective_date": record["effective_date"],
                            "doc_type": record["doc_type"]
                        },
                        "timeline": mod_events,
                        "total_modifications": len(mod_events)
                    }
                
                return {
                    "document_timelines": timelines,
                    "requested_count": len(doc_ids),
                    "found_count": len(timelines)
                }
        
        except Exception as e:
            logger.error(f"Error getting document status timeline: {e}")
            return {
                "document_timelines": {},
                "requested_count": len(doc_ids),
                "found_count": 0,
                "error": str(e)
            }
    
    def close(self):
        """
        Close resources
        """
        if hasattr(self, 'neo4j_driver'):
            self.neo4j_driver.close()


def get_temporal_retriever() -> TemporalRetriever:
    """
    Factory function to get TemporalRetriever instance
    
    Returns:
        TemporalRetriever instance
    """
    return TemporalRetriever()


# Example usage and testing
if __name__ == "__main__":
    import asyncio
    
    async def test_temporal_retriever():
        """
        Test the temporal retriever functionality
        """
        logger.info("Testing Temporal Retriever...")
        
        temporal_retriever = TemporalRetriever()
        
        # Test temporal search
        query = "học phí đại học"
        target_date = "2023-06-01"
        
        try:
            # Test temporal retrieval
            temporal_results = await temporal_retriever.retrieve_with_temporal_context(
                query, target_date, limit=5
            )
            
            logger.info(f"Temporal search for '{query}' at {target_date}: {temporal_results['total_results']} results")
            
            for i, result in enumerate(temporal_results['results'][:3]):
                validity = result.get('temporal_validity', {})
                logger.info(f"  {i+1}. Doc: {result.get('metadata', {}).get('title', 'N/A')[:50]}... "
                           f"Valid at {target_date}: {validity.get('is_valid_at_date', False)}")
            
            # Test amendment chain
            if temporal_results['results']:
                sample_doc_id = temporal_results['results'][0].get('metadata', {}).get('doc_id')
                if sample_doc_id:
                    amendment_chain = await temporal_retriever.get_amendment_chain(sample_doc_id)
                    logger.info(f"Amendment chain for {sample_doc_id[:10]}...: {amendment_chain.get('total_related_docs', 0)} related docs")
            
            # Test document history at date
            history_results = await temporal_retriever.get_document_history_at_date(
                "quy định giáo dục", "2022-01-01", limit=3
            )
            logger.info(f"History search at 2022-01-01: {history_results['total_results']} results")
            
            # Test document status timeline
            if temporal_results['results']:
                sample_doc_ids = [r.get('metadata', {}).get('doc_id') 
                                 for r in temporal_results['results'][:3] 
                                 if r.get('metadata', {}).get('doc_id')]
                timeline = await temporal_retriever.get_document_status_timeline(sample_doc_ids)
                logger.info(f"Status timeline for {len(sample_doc_ids)} docs retrieved")
        
        except Exception as e:
            logger.error(f"Temporal retriever test failed: {e}")
            import traceback
            traceback.print_exc()
        finally:
            temporal_retriever.close()
    
    # Run the test
    asyncio.run(test_temporal_retriever())