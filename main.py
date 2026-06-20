import os
import sys
import json
import asyncio
import argparse
from typing import Dict, Any
from agent_core.memory import MemoryManager
from agent_core.evaluator import CodeEvaluator
from agent_core.agent import CodingAgentRunner
from agent_core.meta_optimizer import MetaOptimizer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

async def run_terminal_loop():
    """Runs the self-improvement coding agent loop directly in the terminal."""
    print("==============================================================")
    print("  Initializing Terminal Self-Improving Coding Agent Loop  ")
    print("==============================================================")
    
    # Check for GEMINI_API_KEY
    if not os.environ.get("GEMINI_API_KEY"):
        print("\n[ERROR] GEMINI_API_KEY environment variable is not set!")
        print("To resolve this, obtain an API key from Google AI Studio:")
        print("https://aistudio.google.com/app/api-keys")
        print("Set it in your terminal: export GEMINI_API_KEY='your_key'")
        sys.exit(1)

    # Initialize components
    memory = MemoryManager(BASE_DIR)
    evaluator = CodeEvaluator(BASE_DIR)
    runner = CodingAgentRunner(BASE_DIR, memory, evaluator)
    optimizer = MetaOptimizer(BASE_DIR, memory)

    # Load tasks
    tasks_file = os.path.join(BASE_DIR, "tasks", "task_definitions.json")
    if not os.path.exists(tasks_file):
        print(f"[ERROR] Task definitions not found at {tasks_file}!")
        sys.exit(1)
        
    with open(tasks_file, "r") as f:
        tasks = json.load(f)
        
    print(f"Loaded {len(tasks)} tasks.")
    print("Starting execution...\n")

    def terminal_log(level: str, msg: str):
        if level in ["INFO", "ERROR", "WARNING"]:
            print(f"\n[{level}] {msg}")
        elif level == "TOOL":
            print(f"  * {msg}")
        elif level == "TOOL_RESULT":
            print(f"    -> Result: {msg[:100]}...")
        elif level == "THOUGHT":
            print(msg, end="", flush=True)
        elif level == "TEXT":
            print(msg, end="", flush=True)
        elif level == "THOUGHT_START":
            print("\n[Agent Monologue] ", end="", flush=True)
        elif level == "TEXT_START":
            print("\n[Agent Response] ", end="", flush=True)

    for task in tasks:
        print("\n" + "="*60)
        print(f"Task: {task['name']}")
        print(f"Description: {task['description']}")
        print("="*60)
        
        system_instructions = optimizer.get_current_instructions()
        
        result = await runner.solve_task(
            task=task,
            system_instructions=system_instructions,
            log_callback=terminal_log
        )
        
        status_str = "SUCCESS" if result["success"] else "FAILED"
        print(f"\nTask End Status: {status_str}")
        print("Waiting 3 seconds before next task...")
        await asyncio.sleep(3)

    print("\n" + "="*60)
    print("All tasks processed. Invoking prompt optimization...")
    print("="*60)
    
    success, diff, msg = await optimizer.optimize()
    if success:
        print(f"\nOptimization Successful: {msg}")
        print("\nInstructions Prompt Diff:")
        print(diff)
    else:
        print(f"\nOptimization Skipped/Failed: {msg}")

def start_dashboard():
    """Launches the FastAPI web server dashboard."""
    import uvicorn
    # Check for GEMINI_API_KEY warning (but don't exit, let dashboard display it)
    if not os.environ.get("GEMINI_API_KEY"):
        print("\n[WARNING] GEMINI_API_KEY environment variable is not set!")
        print("Set it before running tasks on the dashboard.\n")
        
    print("Starting Web Dashboard at http://localhost:8000")
    uvicorn.run("dashboard.server:app", host="127.0.0.1", port=8000, reload=False)

def main():
    parser = argparse.ArgumentParser(description="Self-Improving Coding Agent Runner")
    parser.add_argument(
        "mode", 
        choices=["run", "dashboard"], 
        help="Choose 'run' to execute in the terminal, or 'dashboard' to launch the web dashboard."
    )
    
    args = parser.parse_args()
    
    if args.mode == "run":
        try:
            asyncio.run(run_terminal_loop())
        except KeyboardInterrupt:
            print("\nLoop terminated by user.")
    elif args.mode == "dashboard":
        start_dashboard()

if __name__ == "__main__":
    main()
