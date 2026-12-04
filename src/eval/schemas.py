from pydantic import BaseModel, Field
from typing import List, Optional, Union

class Turn(BaseModel):
    question: str
    intent: str
    expected_answer: Optional[str] = None
    expected_doc_ids: Optional[List[str]] = Field(default_factory=list)
    use_context: bool = False
    expected_response_contains: Optional[List[str]] = None

class TestCase(BaseModel):
    question: Optional[str] = None # Optional for multi_turn
    expected_answer: Optional[str] = None
    reference_doc: Optional[str] = None
    expected_doc_ids: Optional[List[str]] = Field(default_factory=list)
    evaluation_criteria: Optional[str] = None
    supporting_excerpt: Optional[str] = None
    chunk_breadcrumb: Optional[str] = None
    chunk_hash: Optional[str] = None
    intent: Optional[str] = "legal"
    type: Optional[str] = "single_turn"
    
    # Advanced fields
    id: Optional[str] = None
    category: Optional[str] = None
    expected_response_contains: Optional[List[str]] = None
    confidence_threshold: Optional[float] = None
    context_first: Optional[dict] = None
    turns: Optional[List[dict]] = None

class EvalResult(BaseModel):
    question: str
    expected_answer: str
    actual_response: Optional[str] = None
    # Retrieval metrics
    hit_rate: Optional[float] = None
    mrr: Optional[float] = None
    retrieved_ids: List[Union[str, int]] = Field(default_factory=list)
    # LLM metrics (optional)
    faithfulness: int = 0
    relevance: int = 0
    citation: int = 0
    judge_comment: str = ""
    metadata: Optional[dict] = None

class BenchmarkSummary(BaseModel):
    total_cases: int
    avg_hit_rate: float = 0.0
    avg_mrr: float = 0.0
    avg_faithfulness: float = 0.0
    avg_relevance: float = 0.0
    avg_citation: float = 0.0
    results: List[EvalResult]
