import os
import sys
import json
import time
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Any
from qdrant_client import QdrantClient
from dotenv import load_dotenv

# Add project root to path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

load_dotenv()

class ChunkQualityAnalyzer:
    def __init__(self, collection_name: str = "legal_docs"):
        self.url = os.getenv("QDRANT_URL", "http://localhost:27453")
        self.api_key = os.getenv("QDRANT_API_KEY")
        self.client = QdrantClient(url=self.url, api_key=self.api_key)
        self.collection_name = collection_name
        
        # Ensure eval_results exists
        self.results_dir = os.path.join(project_root, "eval_results")
        os.makedirs(self.results_dir, exist_ok=True)

    def fetch_all_metadata(self) -> List[Dict[str, Any]]:
        """Fetch all payloads from Qdrant without vectors for speed."""
        print(f"🚀 Fetching all chunks from {self.collection_name}...")
        all_metadata = []
        next_page = None
        
        start_time = time.time()
        while True:
            response, next_page = self.client.scroll(
                collection_name=self.collection_name,
                limit=1000,
                with_payload=True,
                with_vectors=False,
                offset=next_page
            )
            for point in response:
                payload = point.payload
                # Get length from metadata, fallback to actual content length if missing
                reported_len = payload.get("chunk_len") or payload.get("chunklen")
                content = payload.get("content", "")
                actual_len = len(content)
                
                all_metadata.append({
                    "id": point.id,
                    "reported_len": reported_len,
                    "actual_len": actual_len,
                    "doc_type": payload.get("doc_type", "unknown"),
                    "year": payload.get("year", "unknown"),
                    "link": payload.get("link", "unknown")
                })
            
            if next_page is None:
                break
        
        print(f"✅ Fetched {len(all_metadata)} chunks in {time.time() - start_time:.2f}s")
        return all_metadata

    def run_analysis(self):
        data = self.fetch_all_metadata()
        if not data:
            print("❌ No data found.")
            return

        df = pd.DataFrame(data)
        
        # Prefer reported_len if available, otherwise use actual_len
        df['effective_len'] = df['reported_len'].fillna(df['actual_len'])
        
        # Core stats
        stats = {
            "total_chunks": int(len(df)),
            "mean_length": float(df['effective_len'].mean()),
            "p50_length": float(df['effective_len'].median()),
            "p95_length": float(df['effective_len'].quantile(0.95)),
            "p99_length": float(df['effective_len'].quantile(0.99)),
            "min_length": int(df['effective_len'].min()),
            "max_length": int(df['effective_len'].max()),
            "std_dev": float(df['effective_len'].std()),
        }

        # Discrepancy check
        discrepancies = df[df['reported_len'].notna() & (df['reported_len'] != df['actual_len'])]
        stats["discrepancy_count"] = int(len(discrepancies))

        # Distribution analysis
        bins = [0, 200, 500, 1000, 2000, 5000, float('inf')]
        labels = ['0-200', '201-500', '501-1000', '1001-2000', '2001-5000', '5000+']
        df['len_range'] = pd.cut(df['effective_len'], bins=bins, labels=labels)
        dist = df['len_range'].value_counts().sort_index().to_dict()
        stats["distribution"] = {str(k): int(v) for k, v in dist.items()}

        # Group by doc_type if available
        if 'doc_type' in df.columns:
            type_stats = df.groupby('doc_type')['effective_len'].agg(['mean', 'count']).to_dict(orient='index')
            stats["by_doc_type"] = type_stats

        # Summary and Recommendations
        recommendations = []
        if stats["p95_length"] > 1500:
            recommendations.append("P95 is high (>1500 chars). Consider smaller chunks for better precision.")
        if stats["min_length"] < 50:
            recommendations.append("Some chunks are very short (<50 chars). Check for noise or headers.")
        if stats["discrepancy_count"] > 0:
            recommendations.append(f"Found {stats['discrepancy_count']} chunks where reported chunk_len doesn't match actual content.")
        
        stats["recommendations"] = recommendations

        # Final Report
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(self.results_dir, f"chunk_analysis_{timestamp}.json")
        
        report = {
            "timestamp": datetime.now().isoformat(),
            "collection": self.collection_name,
            "results": stats
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        print("\n" + "="*40)
        print("📊 CHUNK QUALITY SUMMARY")
        print("="*40)
        print(f"Total Chunks: {stats['total_chunks']}")
        print(f"Mean Length:  {stats['mean_length']:.2f}")
        print(f"P50 (Median): {stats['p50_length']:.2f}")
        print(f"P95 Length:   {stats['p95_length']:.2f}")
        print(f"Max Length:   {stats['max_length']}")
        print(f"Std Dev:      {stats['std_dev']:.2f}")
        print("-" * 40)
        print("Distribution:")
        for k, v in stats["distribution"].items():
            print(f"  {k:10}: {v} ({v/stats['total_chunks']*100:.1f}%)")
        print("="*40)
        print(f"✅ Report saved to: {output_path}")
        
        return report

if __name__ == "__main__":
    analyzer = ChunkQualityAnalyzer()
    analyzer.run_analysis()
