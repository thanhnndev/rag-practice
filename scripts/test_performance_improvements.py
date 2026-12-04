#!/usr/bin/env python3
"""
Test script to validate performance improvements of GraphRAG implementation
"""
import time
import asyncio
import statistics
from typing import List, Dict, Any
from search.engine import LegalRetrievalEngine
from graphrag.retriever import OptimizedGraphRAGRetriever

def format_time(seconds: float) -> str:
    """Format time in seconds to human readable format"""
    if seconds < 1:
        return f"{seconds*1000:.1f}ms"
    return f"{seconds:.3f}s"

def test_current_retrieval():
    """Test the current retrieval engine performance"""
    print("🔍 Testing Current RAG System Performance...")
    
    engine = LegalRetrievalEngine()
    
    test_queries = [
        "học phí đại học",
        "quy định về bằng cấp",
        "chế độ giáo viên",
        "tiêu chuẩn cơ sở giáo dục",
        "quản lý chất lượng giáo dục"
    ]
    
    results = []
    
    for query in test_queries:
        print(f"  Testing query: '{query}'")
        
        # Time multiple runs for statistical significance
        times = []
        for i in range(3):  # Run each query 3 times
            start_time = time.time()
            result = engine.retrieve(query, limit=5)
            elapsed = time.time() - start_time
            times.append(elapsed)
        
        avg_time = statistics.mean(times)
        results.append({
            "query": query,
            "avg_time": avg_time,
            "min_time": min(times),
            "max_time": max(times),
            "result_count": len(result.get('candidates', []))
        })
        
        print(f"    Avg: {format_time(avg_time)}, Min: {format_time(min(times))}, "
              f"Max: {format_time(max(times))}, Results: {len(result.get('candidates', []))}")
    
    return results

async def test_graphrag_retrieval():
    """Test the new GraphRAG retrieval performance"""
    print("\n🔍 Testing GraphRAG System Performance...")
    
    retriever = OptimizedGraphRAGRetriever()
    
    test_queries = [
        "học phí đại học",
        "quy định về bằng cấp",
        "chế độ giáo viên",
        "tiêu chuẩn cơ sở giáo dục",
        "quản lý chất lượng giáo dục"
    ]
    
    results = []
    
    for query in test_queries:
        print(f"  Testing query: '{query}'")
        
        # Time multiple runs for statistical significance
        times = []
        for i in range(3):  # Run each query 3 times
            start_time = time.time()
            result = await retriever.retrieve(query, limit=5)
            elapsed = time.time() - start_time
            times.append(elapsed)
        
        avg_time = statistics.mean(times)
        results.append({
            "query": query,
            "avg_time": avg_time,
            "min_time": min(times),
            "max_time": max(times),
            "result_count": len(result)
        })
        
        print(f"    Avg: {format_time(avg_time)}, Min: {format_time(min(times))}, "
              f"Max: {format_time(max(times))}, Results: {len(result)}")
    
    retriever.close()
    return results

def compare_results(current_results: List[Dict], graphrag_results: List[Dict]):
    """Compare performance between current and GraphRAG systems"""
    print("\n📊 Performance Comparison Results:")
    print("-" * 100)
    print(f"{'Query':<25} {'Current':<12} {'GraphRAG':<12} {'Improvement':<12} {'Results':<10} {'Status'}")
    print("-" * 100)
    
    for curr, graph in zip(current_results, graphrag_results):
        current_avg = curr['avg_time']
        graphrag_avg = graph['avg_time']
        
        if current_avg > 0:
            improvement = ((current_avg - graphrag_avg) / current_avg) * 100
            improvement_str = f"{improvement:+.1f}%"
        else:
            improvement_str = "N/A"
        
        # Determine status based on improvement
        if graphrag_avg < current_avg:
            status = "✅ Faster"
        elif graphrag_avg > current_avg:
            status = "❌ Slower"  
        else:
            status = "➡️  Same"
        
        print(f"{curr['query']:<25} {format_time(current_avg):<12} {format_time(graphrag_avg):<12} "
              f"{improvement_str:<12} {graph['result_count']:<10} {status}")
    
    # Calculate overall stats
    current_times = [r['avg_time'] for r in current_results]
    graphrag_times = [r['avg_time'] for r in graphrag_results]
    
    avg_current = statistics.mean(current_times)
    avg_graphrag = statistics.mean(graphrag_times)
    overall_improvement = ((avg_current - avg_graphrag) / avg_current) * 100 if avg_current > 0 else 0
    
    print("-" * 100)
    print(f"{'Average':<25} {format_time(avg_current):<12} {format_time(avg_graphrag):<12} "
          f"{overall_improvement:+.1f}%{'':<12} {'-':<10} {'Overall'}")

async def main():
    print("🚀 Performance Comparison: Current RAG vs GraphRAG")
    print("=" * 100)
    
    # Test current system
    current_results = test_current_retrieval()
    
    # Test GraphRAG system 
    graphrag_results = await test_graphrag_retrieval()
    
    # Compare results
    compare_results(current_results, graphrag_results)
    
    print("\n💡 Recommendations:")
    print("• If GraphRAG shows significant improvement, proceed with full migration")
    print("• Check Neo4j indexing and connection pooling if performance is poor")
    print("• Review query patterns and optimize graph schema accordingly")

if __name__ == "__main__":
    asyncio.run(main())