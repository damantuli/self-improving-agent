// Global state
let eventSource = null;
let tasks = [];
let currentThoughtBubble = null;
let activeTab = "tab-prompt";

// Initialize UI elements
document.addEventListener("DOMContentLoaded", () => {
    // Icons
    lucide.createIcons();
    
    // Connect SSE Stream
    connectSSE();
    
    // Register action listeners
    document.getElementById("start-btn").addEventListener("click", startLoop);
    document.getElementById("stop-btn").addEventListener("click", stopLoop);
    document.getElementById("clear-console-btn").addEventListener("click", clearConsole);
    
    // Tab switching
    document.querySelectorAll(".tab-btn").forEach(btn => {
        btn.addEventListener("click", (e) => {
            switchTab(e.target.dataset.tab);
        });
    });
    
    // Modal controls
    document.getElementById("modal-close").addEventListener("click", closeModal);
    document.getElementById("modal-overlay").addEventListener("click", closeModal);
    
    // Fetch initial REST data
    fetchInitialData();
});

// Switch Tabs
function switchTab(tabId) {
    activeTab = tabId;
    document.querySelectorAll(".tab-btn").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.tab === tabId);
    });
    document.querySelectorAll(".tab-content").forEach(content => {
        content.classList.toggle("active", content.id === tabId);
    });
}

// REST Fetch for initial skills, stats and config
async function fetchInitialData() {
    try {
        const [skillsRes, statsRes, promptRes] = await Promise.all([
            fetch("/api/skills"),
            fetch("/api/stats"),
            fetch("/api/prompt")
        ]);
        
        if (skillsRes.ok) updateSkillsLibrary(await skillsRes.json());
        if (statsRes.ok) updateStats(await statsRes.json());
        if (promptRes.ok) {
            const data = await promptRes.json();
            updatePromptAndDiff(data.instructions, data.latest_diff);
        }
        
        // Fetch task definitions to show in queue
        const tasksRes = await fetch("/tasks/task_definitions.json");
        if (tasksRes.ok) {
            tasks = await tasksRes.json();
            renderTaskQueue();
        }
    } catch (err) {
        console.error("Error loading initial data", err);
    }
}

// SSE Connection
function connectSSE() {
    if (eventSource) {
        eventSource.close();
    }
    
    eventSource = new EventSource("/api/stream");
    
    eventSource.addEventListener("init", (e) => {
        const data = JSON.parse(e.data);
        updateStats(data.stats);
        updatePromptAndDiff(data.instructions, data.latest_diff);
    });
    
    eventSource.addEventListener("status", (e) => {
        const data = JSON.parse(e.data);
        updateLoopStatus(data.running, data.message);
    });
    
    eventSource.addEventListener("task_start", (e) => {
        const data = JSON.parse(e.data);
        handleTaskStart(data);
    });
    
    eventSource.addEventListener("console", (e) => {
        const data = JSON.parse(e.data);
        appendConsoleLine(data.level, data.message);
    });
    
    eventSource.addEventListener("task_end", (e) => {
        const data = JSON.parse(e.data);
        handleTaskEnd(data);
    });
    
    eventSource.addEventListener("optimization_complete", (e) => {
        const data = JSON.parse(e.data);
        updatePromptAndDiff(data.new_instructions, data.diff);
        switchTab("tab-diff");
    });
    
    eventSource.onerror = (err) => {
        console.error("SSE connection error", err);
        updateLoopStatus(false, "Connection Lost. Reconnecting...");
        setTimeout(connectSSE, 3000);
    };
}

// API Post Requests
async function startLoop() {
    try {
        const res = await fetch("/api/start", { method: "POST" });
        if (res.ok) {
            appendConsoleLine("INFO", "Self-improvement task loop starting...");
            document.getElementById("start-btn").classList.add("hidden");
            document.getElementById("stop-btn").classList.remove("hidden");
        } else {
            const err = await res.json();
            alert("Error: " + err.detail);
        }
    } catch (e) {
        alert("Failed to connect to backend server.");
    }
}

async function stopLoop() {
    try {
        const res = await fetch("/api/stop", { method: "POST" });
        if (res.ok) {
            appendConsoleLine("INFO", "Cancellation requested. Waiting for agent to abort...");
        }
    } catch (e) {
        alert("Failed to send stop command.");
    }
}

// Update Loop Status Badge & Button States
function updateLoopStatus(running, message) {
    const badge = document.getElementById("status-badge");
    const text = document.getElementById("status-text");
    const startBtn = document.getElementById("start-btn");
    const stopBtn = document.getElementById("stop-btn");
    
    text.innerText = message || (running ? "Running" : "Idle");
    
    if (running) {
        badge.classList.add("active");
        startBtn.classList.add("hidden");
        stopBtn.classList.remove("hidden");
    } else {
        badge.classList.remove("active");
        startBtn.classList.remove("hidden");
        stopBtn.classList.add("hidden");
    }
}

// Render Task List Queue
function renderTaskQueue(activeTaskId = null, statuses = {}) {
    const taskList = document.getElementById("task-list");
    taskList.innerHTML = "";
    
    if (tasks.length === 0) {
        taskList.innerHTML = `
            <div class="empty-state">
                <i data-lucide="info" class="empty-icon"></i>
                <p>Click "Start Learning Loop" to initialize tasks.</p>
            </div>
        `;
        lucide.createIcons();
        return;
    }
    
    tasks.forEach(task => {
        const item = document.createElement("div");
        item.className = "task-item";
        
        let status = statuses[task.id] || "pending";
        if (activeTaskId === task.id) {
            status = "running";
        }
        
        item.innerHTML = `
            <div class="task-details">
                <span class="task-name">${task.name}</span>
                <span class="task-desc">${task.description}</span>
            </div>
            <span class="task-status-badge ${status}">${status}</span>
        `;
        
        // Clicking task item shows its description
        item.addEventListener("click", () => {
            showTaskDetails(task, status);
        });
        
        taskList.appendChild(item);
    });
    
    lucide.createIcons();
}

let taskStatuses = {};

function handleTaskStart(data) {
    currentThoughtBubble = null;
    renderTaskQueue(data.id, taskStatuses);
    appendConsoleLine("INFO", `========================================`);
    appendConsoleLine("INFO", `TASK ASSIGNED: ${data.name}`);
    appendConsoleLine("INFO", `${data.description}`);
    appendConsoleLine("INFO", `========================================`);
}

function handleTaskEnd(data) {
    taskStatuses[data.id] = data.success ? "success" : "failed";
    renderTaskQueue(null, taskStatuses);
    
    updateStats(data.stats);
    fetch("/api/skills")
        .then(res => res.json())
        .then(skills => updateSkillsLibrary(skills));
        
    appendConsoleLine("INFO", `TASK COMPLETED. Success: ${data.success}`);
}

// Append Lines to Console
function appendConsoleLine(level, message) {
    const terminal = document.getElementById("terminal-body");
    
    // Check if it's a sub-thought streaming token
    if (level === "THOUGHT") {
        if (!currentThoughtBubble) {
            createThoughtBubble(terminal);
        }
        const thoughtContent = currentThoughtBubble.querySelector(".thought-content");
        thoughtContent.innerText += message;
        terminal.scrollTop = terminal.scrollHeight;
        return;
    } else {
        // Break out of active thought bubble
        currentThoughtBubble = null;
    }
    
    const line = document.createElement("div");
    line.className = `console-line console-${level.toLowerCase()}`;
    
    if (level === "THOUGHT_START") {
        createThoughtBubble(terminal);
        return;
    }
    
    if (level === "TEXT_START") {
        return;
    }
    
    if (level === "TEXT") {
        // Stream dialogues
        line.innerText = message;
    } else if (level === "TOOL") {
        line.innerHTML = `<i data-lucide="wrench" style="width:14px;height:14px;vertical-align:middle;margin-right:4px;"></i> ${message}`;
    } else if (level === "TOOL_RESULT") {
        line.className = "console-line console-tool-result";
        line.innerText = message;
    } else {
        line.innerText = `> [${level}] ${message}`;
    }
    
    terminal.appendChild(line);
    terminal.scrollTop = terminal.scrollHeight;
    lucide.createIcons();
}

function createThoughtBubble(terminal) {
    const bubble = document.createElement("div");
    bubble.className = "console-thought-wrapper";
    bubble.innerHTML = `
        <div class="thought-header">
            <i data-lucide="brain-circuit" style="width:14px;height:14px;"></i>
            <span>Inner Monologue</span>
        </div>
        <div class="thought-content"></div>
    `;
    terminal.appendChild(bubble);
    currentThoughtBubble = bubble;
    terminal.scrollTop = terminal.scrollHeight;
    lucide.createIcons();
}

function clearConsole() {
    const terminal = document.getElementById("terminal-body");
    terminal.innerHTML = "";
    currentThoughtBubble = null;
}

// Update Skill Cards
function updateSkillsLibrary(skills) {
    const grid = document.getElementById("skills-grid");
    grid.innerHTML = "";
    
    if (skills.length === 0) {
        grid.innerHTML = `
            <div class="empty-state">
                <p>No skills acquired yet. Once a task succeeds, reusable components will appear here.</p>
            </div>
        `;
        return;
    }
    
    skills.forEach(skill => {
        const card = document.createElement("div");
        card.className = "skill-card";
        
        card.innerHTML = `
            <div>
                <div class="skill-header">
                    <i data-lucide="code"></i>
                    <span>${skill.name}</span>
                </div>
                <p class="skill-doc">${skill.docstring}</p>
            </div>
            <button class="btn btn-secondary btn-small">View Source</button>
        `;
        
        card.querySelector("button").addEventListener("click", () => {
            showSkillDetails(skill);
        });
        
        grid.appendChild(card);
    });
    
    lucide.createIcons();
}

// Update Stats values
function updateStats(stats) {
    if (!stats) return;
    
    document.getElementById("stat-success-rate").innerText = `${stats.success_rate_percent}%`;
    document.getElementById("success-progress").style.width = `${stats.success_rate_percent}%`;
    
    document.getElementById("stat-tasks-completed").innerText = `${stats.successful_tasks} / ${stats.total_tasks_attempted}`;
    document.getElementById("stat-tasks-details").innerText = `${stats.failed_tasks} failed runs`;
    
    document.getElementById("stat-skills-count").innerText = stats.skills_acquired_count;
    
    const skillsList = stats.skills_list.join(", ") || "No skills acquired yet";
    document.getElementById("stat-skills-list").innerText = skillsList;
}

// Update system prompt and unified diff
function updatePromptAndDiff(prompt, diff) {
    const promptCode = document.getElementById("prompt-content");
    const diffCode = document.getElementById("diff-content");
    
    promptCode.innerText = prompt || "No instructions loaded.";
    Prism.highlightElement(promptCode);
    
    if (diff) {
        renderDiff(diff);
    } else {
        diffCode.innerText = "No optimization runs performed yet.";
    }
}

// Diff text formatting
function renderDiff(diffText) {
    const diffCode = document.getElementById("diff-content");
    diffCode.innerHTML = "";
    
    const lines = diffText.split("\n");
    lines.forEach(line => {
        const span = document.createElement("span");
        if (line.startsWith("+")) {
            span.className = "diff-ins";
        } else if (line.startsWith("-")) {
            span.className = "diff-del";
        } else if (line.startsWith("@@")) {
            span.className = "diff-head";
        }
        span.innerText = line + "\n";
        diffCode.appendChild(span);
    });
}

// Modal View Details
function showSkillDetails(skill) {
    const modal = document.getElementById("detail-modal");
    const title = document.getElementById("modal-title");
    const textContent = document.getElementById("modal-text-content");
    const codeWrapper = document.getElementById("modal-code-wrapper");
    const codeContent = document.getElementById("modal-code-content");
    
    title.innerText = `Skill: ${skill.name}.py`;
    textContent.innerHTML = `
        <p style="margin-bottom: 0.5rem;"><strong>Imports:</strong> <code>${skill.import_statement}</code></p>
        <p style="color: var(--text-secondary); font-style: italic;">${skill.docstring}</p>
    `;
    
    codeContent.innerText = skill.code;
    codeWrapper.classList.remove("hidden");
    
    modal.classList.remove("hidden");
    Prism.highlightElement(codeContent);
}

// Modal View Task Details
async function showTaskDetails(task, status) {
    const modal = document.getElementById("detail-modal");
    const title = document.getElementById("modal-title");
    const textContent = document.getElementById("modal-text-content");
    const codeWrapper = document.getElementById("modal-code-wrapper");
    const codeContent = document.getElementById("modal-code-content");
    
    title.innerText = `Task: ${task.name}`;
    textContent.innerHTML = `
        <p style="margin-bottom: 1rem;">${task.description}</p>
        <p><strong>Required Signature:</strong> <code>def ${task.entrypoint}(...)</code></p>
        <p style="margin-top: 0.5rem;"><strong>Current Status:</strong> <span class="task-status-badge ${status}">${status}</span></p>
    `;
    
    // If the task completed, try to fetch the logged run details
    try {
        const res = await fetch("/api/logs");
        if (res.ok) {
            const logs = await res.json();
            const log = logs.find(l => l.task_id === task.id);
            if (log && log.attempts && log.attempts.length > 0) {
                // Show the latest code saved
                codeContent.innerText = log.attempts[log.attempts.length - 1];
                codeWrapper.classList.remove("hidden");
                
                textContent.innerHTML += `
                    <div style="margin-top: 1rem; border-top: 1px solid var(--border-color); padding-top: 1rem;">
                        <h4 style="margin-bottom: 0.5rem;">Self-Reflection / Explanation:</h4>
                        <p style="color: var(--text-secondary); font-size: 0.9rem; background: rgba(255,255,255,0.02); padding: 0.75rem; border-radius: 8px; font-style: italic;">
                            ${log.reflection.replace(/\n/g, "<br>")}
                        </p>
                    </div>
                `;
                
                Prism.highlightElement(codeContent);
            } else {
                codeWrapper.classList.add("hidden");
            }
        }
    } catch (e) {
        codeWrapper.classList.add("hidden");
    }
    
    modal.classList.remove("hidden");
}

function closeModal() {
    document.getElementById("detail-modal").classList.add("hidden");
}
