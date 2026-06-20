import os
import json
import asyncio
import logging
from typing import Optional
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from agent_core.memory import MemoryManager
from agent_core.evaluator import CodeEvaluator
from agent_core.agent import CodingAgentRunner
from agent_core.meta_optimizer import MetaOptimizer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("server")

app = FastAPI(title="Self-Improving AI Agent Dashboard")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Core Component Instances
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
memory = MemoryManager(BASE_DIR)
evaluator = CodeEvaluator(BASE_DIR)
runner = CodingAgentRunner(BASE_DIR, memory, evaluator)
optimizer = MetaOptimizer(BASE_DIR, memory)

# SSE Event Broadcaster
class EventBroadcaster:
    def __init__(self):
        self.queues = set()

    def subscribe(self) -> asyncio.Queue:
        q = asyncio.Queue()
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue):
        if q in self.queues:
            self.queues.remove(q)

    async def broadcast(self, event_type: str, data: any):
        payload = f"event: {event_type}\ndata: {json.dumps(data)}\n\n"
        for q in list(self.queues):
            try:
                await q.put(payload)
            except Exception:
                pass

broadcaster = EventBroadcaster()
running_task: Optional[asyncio.Task] = None
latest_diff: str = ""

# Main background loop running the self-improving sequence
async def self_improvement_loop():
    global latest_diff
    try:
        await broadcaster.broadcast("status", {"running": True, "message": "Loading tasks..."})
        
        # Load tasks
        tasks_file = os.path.join(BASE_DIR, "tasks", "task_definitions.json")
        if not os.path.exists(tasks_file):
            await broadcaster.broadcast("status", {"running": False, "message": "Error: tasks file not found."})
            return
            
        with open(tasks_file, "r") as f:
            tasks = json.load(f)
            
        await broadcaster.broadcast("status", {"running": True, "message": f"Loaded {len(tasks)} tasks."})
        
        # Check API Key
        if not os.environ.get("GEMINI_API_KEY"):
            await broadcaster.broadcast("console", {
                "level": "ERROR", 
                "message": "GEMINI_API_KEY environment variable is not set. Please set it in your environment and restart."
            })
            await broadcaster.broadcast("status", {"running": False, "message": "Missing API Key"})
            return

        # Run tasks one by one
        for task in tasks:
            await broadcaster.broadcast("task_start", {
                "id": task["id"],
                "name": task["name"],
                "description": task["description"]
            })
            
            # Helper callback to forward agent logs to web clients
            def agent_log_callback(level: str, msg: str):
                asyncio.run_coroutine_threadsafe(
                    broadcaster.broadcast("console", {"level": level, "message": msg}),
                    asyncio.get_event_loop()
                )
                
            # Get current system instructions
            system_instructions = optimizer.get_current_instructions()
            
            # Execute the coding agent
            result = await runner.solve_task(
                task=task,
                system_instructions=system_instructions,
                log_callback=agent_log_callback
            )
            
            await broadcaster.broadcast("task_end", {
                "id": task["id"],
                "success": result["success"],
                "code": result["code"],
                "feedback": result["feedback"],
                "explanation": result["explanation"],
                "stats": memory.get_stats()
            })
            
            # Small break between tasks
            await asyncio.sleep(2)

        # Trigger prompt optimization
        await broadcaster.broadcast("console", {"level": "INFO", "message": "All tasks completed. Launching Prompt Meta-Optimizer..."})
        await broadcaster.broadcast("status", {"running": True, "message": "Optimizing instructions..."})
        
        success, diff, msg = await optimizer.optimize()
        
        if success:
            latest_diff = diff
            await broadcaster.broadcast("console", {"level": "INFO", "message": f"Optimizer complete: {msg}"})
            await broadcaster.broadcast("optimization_complete", {
                "diff": diff,
                "message": msg,
                "new_instructions": optimizer.get_current_instructions()
            })
        else:
            await broadcaster.broadcast("console", {"level": "WARNING", "message": f"Optimizer skipped or failed: {msg}"})
            
        await broadcaster.broadcast("status", {"running": False, "message": "Self-improvement session finished."})
        
    except asyncio.CancelledError:
        await broadcaster.broadcast("status", {"running": False, "message": "Loop stopped."})
        await broadcaster.broadcast("console", {"level": "WARNING", "message": "Execution loop cancelled by user."})
    except Exception as e:
        logger.exception("Error in self-improvement loop")
        await broadcaster.broadcast("status", {"running": False, "message": f"Error: {str(e)}"})
        await broadcaster.broadcast("console", {"level": "ERROR", "message": f"Critical execution error: {str(e)}"})

# --- REST APIs ---

@app.post("/api/start")
async def start_loop():
    global running_task
    if running_task and not running_task.done():
        raise HTTPException(status_code=400, detail="Improvement loop is already running.")
    running_task = asyncio.create_task(self_improvement_loop())
    return {"status": "started"}

@app.post("/api/stop")
async def stop_loop():
    global running_task
    if not running_task or running_task.done():
        raise HTTPException(status_code=400, detail="Improvement loop is not running.")
    running_task.cancel()
    return {"status": "stopping"}

@app.get("/api/status")
async def get_status():
    running = running_task is not None and not running_task.done()
    return {
        "running": running,
        "message": "Loop is active" if running else "Idle"
    }

@app.get("/api/skills")
async def get_skills():
    return memory.get_all_skills()

@app.get("/api/logs")
async def get_logs():
    return memory.get_logs()

@app.get("/api/prompt")
async def get_prompt():
    return {
        "instructions": optimizer.get_current_instructions(),
        "latest_diff": latest_diff
    }

@app.get("/api/stats")
async def get_stats():
    return memory.get_stats()

# SSE Stream Endpoint
@app.get("/api/stream")
async def sse_endpoint(request: Request):
    q = broadcaster.subscribe()
    
    async def sse_generator():
        try:
            # Send initial state
            yield f"event: init\ndata: {json.dumps({'stats': memory.get_stats(), 'instructions': optimizer.get_current_instructions(), 'latest_diff': latest_diff})}\n\n"
            while True:
                # Keepalive connection check
                if await request.is_disconnected():
                    break
                # Wait for next event broadcasted
                try:
                    event = await asyncio.wait_for(q.get(), timeout=15)
                    yield event
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            broadcaster.unsubscribe(q)
            
    return StreamingResponse(sse_generator(), media_type="text/event-stream")

# Mount Static Files Dashboard UI
static_dir = os.path.join(BASE_DIR, "dashboard", "static")
if os.path.exists(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
else:
    logger.warning(f"Static directory not found at {static_dir}. Make sure to build the UI files.")
