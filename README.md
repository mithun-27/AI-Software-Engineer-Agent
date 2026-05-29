# AI Software Engineer Agent

A complete, state-of-the-art **AI Software Engineer Agent** backend. The system orchestrates a multi-agent team (Planner, Coder, Tester, Reviewer) to design, code, test, and package features in an isolated sandbox environment.

## 🚀 Key Features

*   **FastAPI Backend Engine**: Robust REST endpoints for projects, tasks, user authentication (JWT), file explorers, and task execution logs.
*   **Multi-Agent Orchestrator**: Async ReAct-style loop that delegates tasks to specialized agents:
    *   **Planner**: Architecting implementation blueprints.
    *   **Coder**: Writing, reading, and editing workspace files.
    *   **Tester**: Auto-generating test cases and executing them inside the sandbox.
    *   **Reviewer**: Evaluating execution outcomes and code standards before approval.
*   **Isolated Code Sandbox**: Runs executions, builds, and test runs using a python subprocess engine with runtime constraints (timeouts and environment isolation).
*   **Local RAG Vector Memory**: Pure-python/NumPy similarity database that chunks and indexes code modules to enable codebase semantic search.
*   **GitHub Integration**: Built-in HTTP client supporting remote pull request creation and git branch commits.
*   **Developer CLI Client**: Interactive terminal helper to manage projects, start tasks, and subscribe to WebSocket streams to monitor agent thoughts and code execution logs live.

---

## 🛠️ System Architecture

```mermaid
graph TD
    A[CLI Tool / Swagger Docs] <-->|REST & WebSockets| B[FastAPI Backend]
    B --> C[Auth & DB Manager]
    B --> D[Multi-Agent System]
    B --> E[Sandbox Runner]
    B --> F[Vector Memory & RAG]
    B --> G[GitHub Integration]
    
    D -->|Orchestrator| D1[Planner]
    D -->|Orchestrator| D2[Coder]
    D -->|Orchestrator| D3[Tester]
    D -->|Orchestrator| D4[Reviewer]
```

---

## 📦 Getting Started

### 1. Requirements Installation
```bash
pip install -r requirements.txt pytest
```

### 2. Run FastAPI Backend
```bash
python -m uvicorn backend.app.main:app --port 8000 --host 127.0.0.1
```
Interactive API playground is hosted at: `http://127.0.0.1:8000/docs`

### 3. CLI Helper Usage

*   **Register a user**:
    ```bash
    python cli.py register --email dev@example.com --password devsecure
    ```
*   **Login**:
    ```bash
    python cli.py login --email dev@example.com --password devsecure
    ```
*   **Create Project Workspace**:
    ```bash
    python cli.py create-project --name "Calculator" --description "FastAPI Math service"
    ```
*   **Instruct Agent Team**:
    ```bash
    python cli.py add-task --project-id 1 --title "Endpoint setup" --description "Create a file app.py with a calculator service. Write tests in test_app.py using pytest, and execute pytest to verify."
    ```
*   **Stream Live Agent Logs (WebSocket)**:
    ```bash
    python cli.py monitor-task --task-id <TASK_ID>
    ```

---

## 🧪 Running Automated Tests

Run the test suite checking API endpoints, vector storage, and sandbox limits:
```bash
python -m pytest backend/tests/test_components.py
```
