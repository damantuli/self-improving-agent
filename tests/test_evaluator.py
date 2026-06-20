import os
import shutil
import tempfile
import unittest
from agent_core.evaluator import CodeEvaluator

class TestCodeEvaluator(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.evaluator = CodeEvaluator(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_execute_code_success(self):
        code = (
            "def calculate_square(n):\n"
            "    return n * n\n"
        )
        
        test_cases = [
            {"code": "assert calculate_square(4) == 16"},
            {"code": "assert calculate_square(0) == 0"}
        ]
        
        res = self.evaluator.execute_code(code, test_cases, "calculate_square")
        self.assertTrue(res["success"])
        self.assertIn("Success! The code executed successfully", res["feedback"])
        self.assertIn("SUMMARY: 2/2 passed", res["stdout"])

    def test_execute_code_failure(self):
        # Code returns wrong answer
        code = (
            "def calculate_square(n):\n"
            "    return n + n\n" # Wrong logic
        )
        
        test_cases = [
            {"code": "assert calculate_square(4) == 16"}
        ]
        
        res = self.evaluator.execute_code(code, test_cases, "calculate_square")
        self.assertFalse(res["success"])
        self.assertIn("Failed!", res["feedback"])
        self.assertIn("AssertionError", res["feedback"])
        
    def test_execute_code_error(self):
        # Code has syntax or runtime error (division by zero)
        code = (
            "def div_num(n):\n"
            "    return n / 0\n"
        )
        
        test_cases = [
            {"code": "assert div_num(4) == 4"}
        ]
        
        res = self.evaluator.execute_code(code, test_cases, "div_num")
        self.assertFalse(res["success"])
        self.assertIn("ZeroDivisionError", res["feedback"])
