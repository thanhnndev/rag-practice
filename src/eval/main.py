import os
import sys
from dotenv import load_dotenv

# Ensure the root project directory is in the path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

load_dotenv()

from src.eval.runner import BenchmarkRunner

def main():
    test_cases = os.getenv("EVAL_TEST_CASES", "data/eval/synthetic_test_cases.json")
    results_dir = os.getenv("EVAL_RESULTS_DIR", "eval_results")
    
    runner = BenchmarkRunner(test_cases_path=test_cases, results_dir=results_dir)
    runner.run()

if __name__ == "__main__":
    main()
