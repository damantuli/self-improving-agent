import os
import asyncio
from typing import List, Dict, Any, Callable
from google.antigravity import Agent, LocalAgentConfig
from agent_core.memory import MemoryManager
from agent_core.evaluator import CodeEvaluator

class AgentWorkflowManager:
    def __init__(self, base_dir: str, memory_manager: MemoryManager, evaluator: CodeEvaluator):
        self.base_dir = base_dir
        self.memory = memory_manager
        self.evaluator = evaluator
        
        # Current task state (updated before launching the agent for each task)
        self.current_tests = []
        self.current_entrypoint = ""
        self.current_code = ""
        self.log_callback: Optional[Callable[[str, str], None]] = None

    def _log(self, level: str, msg: str):
        """Sends logs back to the dashboard if a callback is registered."""
        if self.log_callback:
            self.log_callback(level, msg)
        else:
            print(f"[{level}] {msg}")

    # --- Tool Definitions ---

    def write_code(self, code: str) -> str:
        """Writes the python code containing your solution to the workspace.
        
        You must call this tool to save your solution before running any tests.
        Define the entrypoint function inside this code. Do not include testing blocks here.
        
        Args:
            code: The complete python source code containing your solution.
        """
        self._log("TOOL", f"Agent called write_code (length: {len(code)} chars)")
        self.current_code = code
        return "Code successfully saved to workspace. You can now execute 'run_tests' to verify it."

    def run_tests(self) -> str:
        """Runs the test suite against the code currently saved in the workspace.
        
        Returns a detailed report showing pass/fail status, standard output, and tracebacks if any errors occurred.
        """
        self._log("TOOL", "Agent called run_tests")
        if not self.current_code:
            return "Error: No code has been saved to the workspace yet. Please call write_code first."
            
        res = self.evaluator.execute_code(
            self.current_code, 
            self.current_tests, 
            self.current_entrypoint
        )
        
        status = "PASSED" if res["success"] else "FAILED"
        self._log("TOOL_RESULT", f"Tests finished with status: {status}")
        return res["feedback"]

    def save_skill_to_library(self, skill_name: str, code: str) -> str:
        """Saves a generic, reusable python function or class to the Skill Library.
        
        Only call this tool AFTER the code has successfully passed all tests.
        Do not save solution-specific code. Save only modular, general helper utilities
        (e.g., 'parse_date', 'custom_formatter') that could be useful in future tasks.
        
        Args:
            skill_name: The exact function or class name (e.g. 'regex_parse_data').
            code: The python source code containing only this helper function/class.
        """
        self._log("TOOL", f"Agent called save_skill_to_library (skill_name: {skill_name})")
        try:
            saved_name = self.memory.save_skill(skill_name, code)
            return f"Success! Skill '{saved_name}' has been saved to the library and can be imported in subsequent tasks."
        except Exception as e:
            return f"Error saving skill: {str(e)}"

    def query_skill_library(self) -> str:
        """Retrieves details of all verified skills currently available in your library.
        
        Returns names, docstrings, and usage examples of existing skills.
        """
        self._log("TOOL", "Agent called query_skill_library")
        return self.memory.get_skills_prompt_format()


class CodingAgentRunner:
    def __init__(self, base_dir: str, memory_manager: MemoryManager, evaluator: CodeEvaluator):
        self.base_dir = base_dir
        self.memory = memory_manager
        self.evaluator = evaluator
        self.workflow_manager = AgentWorkflowManager(base_dir, memory_manager, evaluator)

    async def solve_task(self, task: Dict[str, Any], system_instructions: str, log_callback: Optional[Callable[[str, str], None]] = None) -> Dict[str, Any]:
        """Runs the Antigravity agent to solve a programming task.
        
        Args:
            task: A dictionary containing: id, name, description, entrypoint, tests.
            system_instructions: Evolving instructions updated by the meta-optimizer.
            log_callback: Callback to stream logs in real time.
            
        Returns:
            A dictionary with the task execution outcome.
        """
        # Register log callback
        self.workflow_manager.log_callback = log_callback
        
        # Reset task state
        self.workflow_manager.current_tests = task["tests"]
        self.workflow_manager.current_entrypoint = task["entrypoint"]
        self.workflow_manager.current_code = ""
        
        self.workflow_manager._log("INFO", f"Starting Task: {task['name']}")
        
        # Append available skills to the prompt
        skills_prompt = self.memory.get_skills_prompt_format()
        
        prompt = f"""
You have been assigned the following programming task:

**Task Name**: {task['name']}
**Description**: {task['description']}
**Required Entrypoint Function**: `{task['entrypoint']}`

---
{skills_prompt}
---

### Instructions:
1. Carefully write your Python code and call `write_code` to save it.
2. Call `run_tests` to verify your solution against the test suite.
3. If the tests fail, inspect the standard output and exception tracebacks, refine your code, write it again, and run tests. Continue this loop until they pass or you cannot improve it further.
4. If your solution passes and you wrote any modular, reusable helper functions that could help solve future programming tasks, call `save_skill_to_library` to store it. Do not save the entire task solution as a skill, only general utilities.
5. Provide a short explanation of your final solution once you are finished.
"""

        # Configure the Google Antigravity Agent
        # We append our custom tools: write_code, run_tests, save_skill_to_library, query_skill_library
        config = LocalAgentConfig(
            system_instructions=system_instructions,
            tools=[
                self.workflow_manager.write_code,
                self.workflow_manager.run_tests,
                self.workflow_manager.save_skill_to_library,
                self.workflow_manager.query_skill_library
            ]
        )
        
        attempts = []
        feedbacks = []
        
        # We wrap the tool execution feedback loop. 
        # The agent runs autonomously using tool calls. We will capture its response.
        final_text = ""
        try:
            async with Agent(config) as agent:
                response = await agent.chat(prompt)
                
                # Stream thoughts and final content
                self.workflow_manager._log("THOUGHT_START", "")
                async for thought in response.thoughts:
                    if log_callback:
                        log_callback("THOUGHT", thought)
                        
                self.workflow_manager._log("TEXT_START", "")
                async for chunk in response:
                    final_text += chunk
                    if log_callback:
                        log_callback("TEXT", chunk)
                        
            # After agent completes, check if final code in workflow passed
            is_success = False
            last_code = self.workflow_manager.current_code
            
            if last_code:
                attempts.append(last_code)
                eval_res = self.evaluator.execute_code(
                    last_code, 
                    task["tests"], 
                    task["entrypoint"]
                )
                feedbacks.append(eval_res["feedback"])
                is_success = eval_res["success"]
            else:
                feedbacks.append("No code was written or saved to the workspace.")
                
            status = "success" if is_success else "failed"
            self.workflow_manager._log("INFO", f"Task finished with status: {status.upper()}")
            
            # Extract agent's self-reflection/explanation from final text
            reflection = final_text
            
            # Log the run
            log_entry = self.memory.log_run(
                task_id=task["id"],
                task_name=task["name"],
                description=task["description"],
                status=status,
                attempts=attempts,
                feedbacks=feedbacks,
                reflection=reflection
            )
            
            return {
                "task_id": task["id"],
                "success": is_success,
                "code": last_code,
                "feedback": feedbacks[-1],
                "explanation": reflection
            }
            
        except Exception as e:
            self.workflow_manager._log("ERROR", f"Agent runtime exception: {str(e)}")
            log_entry = self.memory.log_run(
                task_id=task["id"],
                task_name=task["name"],
                description=task["description"],
                status="failed",
                attempts=attempts,
                feedbacks=feedbacks + [f"Exception occurred: {str(e)}"],
                reflection=f"Runtime error: {str(e)}"
            )
            return {
                "task_id": task["id"],
                "success": False,
                "code": "",
                "feedback": str(e),
                "explanation": "Runtime error occurred during execution."
            }
