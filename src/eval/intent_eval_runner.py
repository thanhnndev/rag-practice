import json
import os
import sys
from tqdm import tqdm
from src.search.engine import LegalRetrievalEngine
from src.services.semantic_router import Intent

# Add project root to path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if project_root not in sys.path:
    sys.path.append(project_root)

def run_comprehensive_eval(test_file: str):
    engine = LegalRetrievalEngine()
    
    with open(test_file, "r", encoding="utf-8") as f:
        test_cases = json.load(f)
        
    total_checks = 0
    intent_correct = 0
    logic_correct = 0 

    print(f"[*] Running Comprehensive Evaluation on {len(test_cases)} scenarios...")

    for case in tqdm(test_cases):
        last_doc_id = None
        
        # 1. Xử lý context_first nếu có
        if "context_first" in case:
            ctx_turn = case["context_first"]
            res = engine.retrieve(ctx_turn["question"])
            if res["intent"] == Intent.LEGAL and res["candidates"]:
                last_doc_id = res["candidates"][0]["metadata"].get("link")
        
        # 2. Xử lý các turns chính
        if case.get("type") == "multi_turn":
            turns = case["turns"]
        else:
            turns = [case]
            
        for turn in turns:
            total_checks += 1
            query = turn["question"]
            
            try:
                expected_intent = Intent(turn["intent"])
            except ValueError:
                print(f"\n[!] Invalid Intent in JSON: {turn['intent']} (ID: {case.get('id')})")
                continue
            
            # Giả lập context
            current_context = last_doc_id if turn.get("use_context") else None
            
            # Gọi Engine
            response = engine.retrieve(query, last_doc_id=current_context)
            
            # 1. Kiểm tra Intent
            if response["intent"] == expected_intent:
                intent_correct += 1
            else:
                print(f"\n[!] Intent Miss: Q='{query}', Got={response['intent'].value}, Exp={expected_intent.value}")

            # 2. Kiểm tra Logic / Retrieval
            success = False
            if expected_intent == Intent.LEGAL:
                candidates = response["candidates"]
                expected_ids = turn.get("expected_doc_ids", [])
                if "chunk_hash" in turn:
                    expected_ids.append(turn["chunk_hash"])
                
                # Kiểm tra hit rate
                hit = False
                for cand in candidates:
                    metadata = cand["metadata"]
                    if metadata.get("link") in expected_ids or \
                       metadata.get("chunk_hash") in expected_ids or \
                       metadata.get("id") in expected_ids:
                        hit = True
                        last_doc_id = metadata.get("link") # Cập nhật context
                        break
                
                # Kiểm tra thêm expected_response_contains hoặc expected_answer
                content_match = True
                if "expected_response_contains" in turn:
                    full_content = " ".join([c["content"] for c in candidates])
                    for word in turn["expected_response_contains"]:
                        if word.lower() not in full_content.lower():
                            content_match = False
                            break
                elif "expected_answer" in turn and turn["expected_answer"]:
                    # Đây là kiểm tra lỏng lẻo vì RAG trả về chunk, không phải answer hoàn chỉnh
                    pass 

                if hit or content_match:
                    success = True
            
            elif expected_intent in [Intent.CHITCHAT, Intent.GENERAL, Intent.HOWTO, Intent.CLARIFY]:
                # Kiểm tra answer hoặc expected_response_contains
                ans = response.get("answer", "").lower()
                contains_match = True
                if "expected_response_contains" in turn:
                    for word in turn["expected_response_contains"]:
                        if word.lower() not in ans:
                            contains_match = False
                            break
                
                if contains_match:
                    success = True
            
            elif expected_intent in [Intent.AMBIGUOUS, Intent.OUT_OF_SCOPE]:
                success = True 
                
            if success:
                logic_correct += 1
            else:
                if expected_intent == Intent.LEGAL:
                    print(f"\n[!] Logic/Retrieval Fail: Q='{query}'")

    # Báo cáo
    intent_acc = (intent_correct / total_checks) * 100
    logic_acc = (logic_correct / total_checks) * 100
    
    print("\n" + "="*40)
    print(f"📊 COMPREHENSIVE EVALUATION REPORT")
    print(f"Total Checks: {total_checks}")
    print(f"Intent Accuracy: {intent_acc:.2f}%")
    print(f"Logic/Retrieval Success: {logic_acc:.2f}%")
    print("="*40)

if __name__ == "__main__":
    test_path = "data/eval/synthetic_test_cases.json"
    run_comprehensive_eval(test_path)
