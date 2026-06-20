import os
import difflib
import asyncio
from typing import Dict, Any, Tuple
from google.antigravity import Agent, LocalAgentConfig
from agent_core.memory import MemoryManager

class MetaOptimizer:
    def __init__(self, base_dir: str, memory_manager: MemoryManager):
        self.base_dir = base_dir
        self.memory = memory_manager
        self.instructions_path = os.path.join(base_dir, "config", "custom_instructions.md")
        
        # Ensure config dir exists
        os.makedirs(os.path.dirname(self.instructions_path), exist_ok=True)
        
        # Initialize instructions file if it doesn't exist
        if not os.path.exists(self.instructions_path):
            initial_content = (
                "You are an expert AI Coding Agent. Your goal is to write high-quality, bug-free Python code "
                "to solve programming challenges.\n\n"
                "### Guidelines:\n"
                "- Write clear, modular code.\n"
                "- Ensure all dependencies (like standard library imports) are fully resolved.\n"
                "- Do not include main blocks or test scripts in the solutions unless asked.\n"
            )
            with open(self.instructions_path, "w") as f:
                f.write(initial_content)

    def get_current_instructions(self) -> str:
        """Reads the current system instructions file."""
        if not os.path.exists(self.instructions_path):
            return ""
        with open(self.instructions_path, "r") as f:
            return f.read()

    def save_instructions(self, content: str):
        """Saves new system instructions."""
        with open(self.instructions_path, "w") as f:
            f.write(content)

    async def optimize(self) -> Tuple[bool, str, str]:
        """Analyzes historical task logs and optimizes the system instructions.
        
        Returns:
            A tuple of (success: bool, diff_str: str, message: str)
        """
        old_instructions = self.get_current_instructions()
        logs = self.memory.get_logs()
        
        if not logs:
            return False, "", "No task logs found. Try running some tasks first."
            
        # Format logs for the meta-optimizer prompt
        formatted_logs = []
        for idx, log in enumerate(logs[-10:]):  # Look at last 10 runs
            formatted_logs.append(
                f"### Run {idx + 1}: {log['task_name']} ({log['status'].upper()})\n"
                f"Description: {log['description']}\n"
                f"Feedback: {log['feedbacks'][-1] if log['feedbacks'] else 'None'}\n"
                f"Reflection/Explanation: {log['reflection'][:300]}...\n"
            )
            
        logs_text = "\n".join(formatted_logs)
        
        prompt = f"""
You are a Meta-Cognitive prompt engineer. Your job is to analyze the performance of a coding agent,
inspect what mistakes it is making, and optimize its system instructions to improve its coding accuracy.

### Current System Instructions:
```markdown
{old_instructions}
```

### Recent Execution Logs:
{logs_text}

### Instructions:
1. Examine the logs carefully. Look for compilation errors, import mistakes, incorrect function outputs,
   infinite loop issues, or failure to leverage existing skills.
2. Formulate rules or hints that would have helped the agent avoid these specific bugs.
3. Refactor the current instructions. Keep the core identity and guidelines, but append, update, or reorganize
   the instructions to address these pitfalls. Keep the text concise and actionable.
4. Output ONLY the new, improved system instructions. Do not wrap the output in code blocks or include introductory/concluding remarks.
"""

        # Run optimization using Antigravity
        # Since we are modifying system prompt instructions, we use standard generation
        config = LocalAgentConfig(
            system_instructions="You are an expert meta-agent specializing in prompt engineering and self-improvement of LLMs."
        )
        
        try:
            new_instructions = ""
            async with Agent(config) as agent:
                res = await agent.chat(prompt)
                new_instructions = await res.text()
                
            new_instructions = new_instructions.strip()
            
            # Remove markdown wraps if the model added them
            if new_instructions.startswith("```markdown"):
                new_instructions = new_instructions[11:]
            if new_instructions.startswith("```"):
                new_instructions = new_instructions[3:]
            if new_instructions.endswith("```"):
                new_instructions = new_instructions[:-3]
            new_instructions = new_instructions.strip()
            
            if not new_instructions or len(new_instructions) < 50:
                return False, "", "Optimization returned invalid or empty instructions."
                
            # Compute unified diff
            old_lines = old_instructions.splitlines(keepends=True)
            new_lines = new_instructions.splitlines(keepends=True)
            
            diff_lines = difflib.unified_diff(
                old_lines, 
                new_lines, 
                fromfile="current_instructions.md", 
                tofile="optimized_instructions.md"
            )
            diff_str = "".join(diff_lines)
            
            # Save new instructions
            self.save_instructions(new_instructions)
            
            return True, diff_str, "Successfully optimized and updated system instructions based on experience logs."
            
        except Exception as e:
            return False, "", f"Error during optimization: {str(e)}"
