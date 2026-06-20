import os
import shutil
import tempfile
import unittest
from agent_core.memory import MemoryManager

class TestMemoryManager(unittest.TestCase):
    def setUp(self):
        # Create a temporary directory for tests
        self.test_dir = tempfile.mkdtemp()
        self.memory = MemoryManager(self.test_dir)

    def tearDown(self):
        # Remove temporary directory after tests
        shutil.rmtree(self.test_dir)

    def test_save_and_get_skill(self):
        skill_name = "math_add"
        code = (
            "def math_add(a: int, b: int) -> int:\n"
            "    \"\"\"Adds two numbers together.\n"
            "    \n"
            "    Args:\n"
            "        a: first number\n"
            "        b: second number\n"
            "    \"\"\"\n"
            "    return a + b\n"
        )
        
        # Save skill
        saved = self.memory.save_skill(skill_name, code)
        self.assertEqual(saved, skill_name)
        
        # Check files exist
        skill_file = os.path.join(self.test_dir, "skills", f"{skill_name}.py")
        self.assertTrue(os.path.exists(skill_file))
        
        # Get all skills
        all_skills = self.memory.get_all_skills()
        self.assertEqual(len(all_skills), 1)
        self.assertEqual(all_skills[0]["name"], skill_name)
        self.assertTrue(all_skills[0]["docstring"].startswith("Adds two numbers together."))
        self.assertEqual(all_skills[0]["parameters"], ["a", "b"])

    def test_log_run_and_stats(self):
        self.memory.log_run(
            task_id="task_1",
            task_name="Test Task",
            description="A simple test",
            status="success",
            attempts=["def test(): pass"],
            feedbacks=["Success!"],
            reflection="Worked well"
        )
        
        logs = self.memory.get_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["task_id"], "task_1")
        self.assertEqual(logs[0]["status"], "success")
        
        stats = self.memory.get_stats()
        self.assertEqual(stats["total_tasks_attempted"], 1)
        self.assertEqual(stats["successful_tasks"], 1)
        self.assertEqual(stats["success_rate_percent"], 100.0)
