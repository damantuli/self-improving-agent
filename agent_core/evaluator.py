import os
import subprocess
import time
from typing import List, Dict, Any

class CodeEvaluator:
    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.venv_python = os.path.join(base_dir, "venv", "bin", "python")
        if not os.path.exists(self.venv_python):
            # Fallback if venv is not structured standardly
            self.venv_python = "python3"

    def execute_code(self, code_str: str, test_cases: List[Dict[str, str]], entrypoint: str) -> Dict[str, Any]:
        """Runs the generated python code against test assertions.
        
        Args:
            code_str: The python source code written by the agent.
            test_cases: List of test cases, each containing a "code" key with assertion code.
            entrypoint: Name of the entrypoint function/class to import and test.
            
        Returns:
            A dict with: success (bool), feedback (str), stdout (str), stderr (str).
        """
        # Create a workspace file for execution
        run_file = os.path.join(self.base_dir, "run_workspace.py")
        
        # Build the test harness code
        harness = []
        harness.append("# --- AGENT SOURCE CODE ---")
        harness.append(code_str)
        harness.append("\n# --- TEST HARNESS ---")
        harness.append("import sys")
        harness.append("import traceback")
        harness.append("\npassed_tests = 0")
        harness.append("total_tests = 0")
        
        for idx, test in enumerate(test_cases):
            test_code = test["code"]
            harness.append(f"\ntotal_tests += 1")
            harness.append(f"try:")
            harness.append(f"    # Running test {idx + 1}")
            harness.append(f"    {test_code}")
            harness.append(f"    print('TEST {idx + 1}: PASSED')")
            harness.append(f"    passed_tests += 1")
            harness.append(f"except AssertionError as e:")
            harness.append(f"    print('TEST {idx + 1}: FAILED (AssertionError)')")
            # Try to get the failed line content or evaluate context
            harness.append(f"    print('Failed assertion: {test_code.replace(chr(39), chr(34))}')")
            harness.append(f"    traceback.print_exc(file=sys.stdout)")
            harness.append(f"    sys.exit(1)")
            harness.append(f"except Exception as e:")
            harness.append(f"    print('TEST {idx + 1}: ERROR ({{type(e).__name__}}):', str(e))")
            harness.append(f"    traceback.print_exc(file=sys.stdout)")
            harness.append(f"    sys.exit(2)")
            
        harness.append("\nprint(f'SUMMARY: {passed_tests}/{total_tests} passed')")
        harness.append("sys.exit(0)")
        
        full_script = "\n".join(harness)
        
        # Write script to run_workspace.py
        with open(run_file, "w") as f:
            f.write(full_script)
            
        start_time = time.time()
        
        # Prepare environment: set PYTHONPATH so skills can be imported
        env = os.environ.copy()
        env["PYTHONPATH"] = self.base_dir
        
        try:
            # Execute in subprocess
            res = subprocess.run(
                [self.venv_python, "run_workspace.py"],
                cwd=self.base_dir,
                capture_output=True,
                text=True,
                env=env,
                timeout=10 # 10s execution timeout
            )
            
            elapsed = time.time() - start_time
            stdout = res.stdout
            stderr = res.stderr
            return_code = res.returncode
            
            # Clean up run file
            if os.path.exists(run_file):
                os.remove(run_file)
                
            success = (return_code == 0)
            
            # Construct feedback
            feedback_parts = []
            if success:
                feedback_parts.append(f"Success! The code executed successfully and passed all {len(test_cases)} tests.")
                feedback_parts.append(f"Execution time: {elapsed:.3f}s")
                feedback_parts.append(f"Output:\n{stdout}")
            else:
                feedback_parts.append(f"Failed! The code execution failed or returned errors.")
                feedback_parts.append(f"Return code: {return_code}")
                if stdout:
                    feedback_parts.append(f"Standard Output:\n{stdout}")
                if stderr:
                    feedback_parts.append(f"Standard Error / Traceback:\n{stderr}")
                
            return {
                "success": success,
                "feedback": "\n".join(feedback_parts),
                "stdout": stdout,
                "stderr": stderr,
                "elapsed_time": elapsed
            }
            
        except subprocess.TimeoutExpired:
            if os.path.exists(run_file):
                os.remove(run_file)
            return {
                "success": False,
                "feedback": "Execution timed out! Ensure your code does not contain infinite loops.",
                "stdout": "",
                "stderr": "TimeoutExpired",
                "elapsed_time": 10.0
            }
        except Exception as e:
            if os.path.exists(run_file):
                os.remove(run_file)
            return {
                "success": False,
                "feedback": f"An error occurred launching the sandbox: {str(e)}",
                "stdout": "",
                "stderr": str(e),
                "elapsed_time": 0.0
            }
