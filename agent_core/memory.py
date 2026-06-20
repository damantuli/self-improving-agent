import os
import json
import ast
import re
from datetime import datetime
from typing import List, Dict, Any, Optional

class MemoryManager:
    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.skills_dir = os.path.join(base_dir, "skills")
        self.db_dir = os.path.join(base_dir, "db")
        self.logs_file = os.path.join(self.db_dir, "logs.json")
        
        # Ensure directories exist
        os.makedirs(self.skills_dir, exist_ok=True)
        os.makedirs(self.db_dir, exist_ok=True)
        
        # Initialize logs file if not present
        if not os.path.exists(self.logs_file):
            with open(self.logs_file, "w") as f:
                json.dump([], f)

    def save_skill(self, name: str, code: str) -> str:
        """Saves a reusable skill code to the skills/ directory.
        
        Args:
            name: The clean function or module name (e.g. 'fetch_webpage').
            code: The complete python code containing the function.
        """
        # Clean the name to prevent directory traversal
        clean_name = re.sub(r'[^a-zA-Z0-9_]', '', name)
        if not clean_name:
            raise ValueError("Invalid skill name.")
            
        file_path = os.path.join(self.skills_dir, f"{clean_name}.py")
        
        # Write code to file
        with open(file_path, "w") as f:
            f.write(code)
            
        return clean_name

    def get_all_skills(self) -> List[Dict[str, Any]]:
        """Parses all Python files in the skills directory to extract metadata.
        
        Returns:
            A list of dicts with: name, docstring, parameters, code.
        """
        skills = []
        if not os.path.exists(self.skills_dir):
            return skills
            
        for file in os.listdir(self.skills_dir):
            if not file.endswith(".py") or file == "__init__.py":
                continue
                
            file_path = os.path.join(self.skills_dir, file)
            skill_name = file[:-3]
            
            try:
                with open(file_path, "r") as f:
                    code_content = f.read()
                    
                # Parse AST to extract docstring and details
                tree = ast.parse(code_content)
                docstring = "No docstring provided."
                params = []
                
                for node in ast.iter_child_nodes(tree):
                    if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                        # Look for function/class matching the file name
                        if node.name == skill_name:
                            node_doc = ast.get_docstring(node)
                            if node_doc:
                                docstring = node_doc
                            
                            if isinstance(node, ast.FunctionDef):
                                params = [arg.arg for arg in node.args.args]
                            break
                else:
                    # If no function matches, check first function def in file
                    for node in ast.iter_child_nodes(tree):
                        if isinstance(node, ast.FunctionDef):
                            node_doc = ast.get_docstring(node)
                            if node_doc:
                                docstring = node_doc
                            params = [arg.arg for arg in node.args.args]
                            break
                            
                skills.append({
                    "name": skill_name,
                    "docstring": docstring,
                    "parameters": params,
                    "code": code_content,
                    "import_statement": f"from skills.{skill_name} import {skill_name}"
                })
            except Exception as e:
                # Fallback in case of AST parse issues
                skills.append({
                    "name": skill_name,
                    "docstring": f"Error parsing skill: {str(e)}",
                    "parameters": [],
                    "code": code_content if 'code_content' in locals() else "",
                    "import_statement": f"from skills.{skill_name} import {skill_name}"
                })
                
        return skills

    def get_skills_prompt_format(self) -> str:
        """Returns a string description of all skills formatted for the agent's prompt."""
        skills = self.get_all_skills()
        if not skills:
            return "No custom skills acquired yet. You must write standard python modules for now."
            
        prompt_lines = ["You have access to the following previously verified skills/modules in your skill library:"]
        for skill in skills:
            prompt_lines.append(f"\n- **Skill Name**: {skill['name']}")
            prompt_lines.append(f"  **Docstring**: {skill['docstring'].strip()}")
            prompt_lines.append(f"  **How to use**: Add `{skill['import_statement']}` in your script to reuse this functionality.")
            
        return "\n".join(prompt_lines)

    def log_run(self, task_id: str, task_name: str, description: str, status: str, 
                attempts: List[str], feedbacks: List[str], reflection: str) -> Dict[str, Any]:
        """Appends a new task run log entry to db/logs.json."""
        log_entry = {
            "task_id": task_id,
            "task_name": task_name,
            "description": description,
            "status": status,  # "success" or "failed"
            "attempts": attempts,
            "feedbacks": feedbacks,
            "reflection": reflection,
            "timestamp": datetime.now().isoformat()
        }
        
        logs = []
        if os.path.exists(self.logs_file):
            try:
                with open(self.logs_file, "r") as f:
                    logs = json.load(f)
            except Exception:
                logs = []
                
        logs.append(log_entry)
        
        with open(self.logs_file, "w") as f:
            json.dump(logs, f, indent=2)
            
        return log_entry

    def get_logs(self) -> List[Dict[str, Any]]:
        """Returns all logged experience runs."""
        if not os.path.exists(self.logs_file):
            return []
        try:
            with open(self.logs_file, "r") as f:
                return json.load(f)
        except Exception:
            return []

    def get_stats(self) -> Dict[str, Any]:
        """Calculates running stats for the dashboard."""
        logs = self.get_logs()
        skills = self.get_all_skills()
        
        total_runs = len(logs)
        successes = sum(1 for log in logs if log["status"] == "success")
        failures = total_runs - successes
        success_rate = (successes / total_runs * 100) if total_runs > 0 else 0
        
        return {
            "total_tasks_attempted": total_runs,
            "successful_tasks": successes,
            "failed_tasks": failures,
            "success_rate_percent": round(success_rate, 1),
            "skills_acquired_count": len(skills),
            "skills_list": [s["name"] for s in skills]
        }
