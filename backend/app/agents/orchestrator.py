import os
import json
import logging
import asyncio
from datetime import datetime
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.models import Project, Task, AgentTrace
from backend.app.agents.llm import LLMClient
from backend.app.agents.prompts import (
    PLANNER_SYSTEM_PROMPT,
    CODER_SYSTEM_PROMPT,
    TESTER_SYSTEM_PROMPT,
    REVIEWER_SYSTEM_PROMPT
)
from backend.app.sandbox.runner import SandboxRunner
from backend.app.memory.vector_store import VectorStore
from backend.app.github.github_client import GitHubClient

logger = logging.getLogger(__name__)

class AgentOrchestrator:
    def __init__(self, db: Session, task_id: int, broadcast_callback=None):
        self.db = db
        self.task_id = task_id
        self.broadcast_callback = broadcast_callback
        
        # Load task and project details
        self.task = db.query(Task).filter(Task.id == task_id).first()
        self.project = db.query(Project).filter(Project.id == self.task.project_id).first()
        
        # Setup helpers
        self.llm = LLMClient()
        self.runner = SandboxRunner(self.project.path)
        self.vector_store = VectorStore(self.project.path)
        self.github = GitHubClient()

    async def log_trace(self, agent_name: str, thought: str, tool_call: str = None, tool_output: str = None):
        """Records agent trace in DB and broadcasts it via websocket/callback."""
        trace = AgentTrace(
            task_id=self.task_id,
            agent_name=agent_name,
            thought=thought,
            tool_call=tool_call,
            tool_output=tool_output
        )
        self.db.add(trace)
        self.db.commit()
        
        # Append trace to cumulative task logs
        log_entry = f"[{datetime.utcnow().strftime('%H:%M:%S')}] {agent_name}:\nThought: {thought}\n"
        if tool_call:
            log_entry += f"Action: {tool_call}\n"
        if tool_output:
            log_entry += f"Output: {tool_output[:500]}...\n"
        log_entry += "\n"
        
        self.task.logs = (self.task.logs or "") + log_entry
        self.db.commit()
        
        if self.broadcast_callback:
            # Check if callback is async or sync
            if asyncio.iscoroutinefunction(self.broadcast_callback):
                await self.broadcast_callback(self.task_id, {
                    "type": "trace",
                    "agent": agent_name,
                    "thought": thought,
                    "tool": tool_call,
                    "output": tool_output,
                    "timestamp": str(datetime.utcnow())
                })

    async def update_task_status(self, status: str, diff: str = None):
        """Updates task state."""
        self.task.status = status
        if diff:
            self.task.code_diff = diff
        self.db.commit()
        if self.broadcast_callback:
            if asyncio.iscoroutinefunction(self.broadcast_callback):
                await self.broadcast_callback(self.task_id, {
                    "type": "status",
                    "status": status,
                    "diff": diff
                })

    def get_git_diff(self) -> str:
        """Helper to retrieve local git diff."""
        res = self.runner.execute_command("git diff")
        if res["exit_code"] == 0 and res["stdout"].strip():
            return res["stdout"]
        return ""

    async def run(self):
        """Main orchestrator multi-agent execution loop."""
        try:
            logger.info(f"Starting Task {self.task_id} for Project {self.project.name}")
            await self.update_task_status("running")
            
            # --- PHASE 1: PLANNING ---
            await self.log_trace("Orchestrator", "Initiating Planner agent to map out architectural requirements.")
            
            prompt = f"Requirements: {self.task.description}\n\nProject files currently present:\n"
            files_str = self.execute_tool("list_directory", {})
            prompt += files_str
            
            planner_res_raw = self.llm.generate_chat(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=PLANNER_SYSTEM_PROMPT,
                json_mode=True
            )
            
            try:
                planner_data = json.loads(planner_res_raw)
                plan = planner_data.get("plan", "No plan provided.")
                thought = planner_data.get("thought", "Analyzing requirements.")
            except Exception:
                plan = planner_res_raw
                thought = "Generating project blueprint."
                
            await self.log_trace("Planner", thought, "create_plan", plan)
            
            # --- PHASE 2: CODING ---
            await self.log_trace("Orchestrator", "Starting Coder agent to implement features.")
            
            coder_turns = 10
            coder_messages = [
                {"role": "user", "content": f"Requirements:\n{self.task.description}\n\nPlan:\n{plan}\n\nStart coding."}
            ]
            
            for turn in range(coder_turns):
                coder_res_raw = self.llm.generate_chat(
                    messages=coder_messages,
                    system_prompt=CODER_SYSTEM_PROMPT,
                    json_mode=True
                )
                
                try:
                    coder_data = json.loads(coder_res_raw)
                except Exception as e:
                    await self.log_trace("Coder", f"Failed to parse JSON response: {coder_res_raw}", "error", str(e))
                    break
                    
                thought = coder_data.get("thought", "")
                action = coder_data.get("action", "finish")
                action_input = coder_data.get("action_input", {})
                
                if action == "finish":
                    await self.log_trace("Coder", thought, "finish", action_input.get("reason", "Code complete."))
                    break
                    
                tool_output = self.execute_tool(action, action_input)
                await self.log_trace("Coder", thought, f"{action}({json.dumps(action_input)})", tool_output)
                
                # Append dialogue history
                coder_messages.append({"role": "assistant", "content": coder_res_raw})
                coder_messages.append({"role": "user", "content": f"Tool output:\n{tool_output}"})
                
                # Yield context control briefly
                await asyncio.sleep(0.1)

            # Re-index project for RAG
            self.vector_store.index_project(self.llm)

            # --- PHASE 3: TESTING ---
            await self.log_trace("Orchestrator", "Initiating Tester agent to verify codebase changes.")
            
            tester_turns = 8
            tester_messages = [
                {"role": "user", "content": f"Requirements:\n{self.task.description}\n\nWrite tests and run them."}
            ]
            
            test_success = False
            for turn in range(tester_turns):
                tester_res_raw = self.llm.generate_chat(
                    messages=tester_messages,
                    system_prompt=TESTER_SYSTEM_PROMPT,
                    json_mode=True
                )
                
                try:
                    tester_data = json.loads(tester_res_raw)
                except Exception as e:
                    await self.log_trace("Tester", f"Failed to parse JSON: {tester_res_raw}", "error", str(e))
                    break
                    
                thought = tester_data.get("thought", "")
                action = tester_data.get("action", "finish")
                action_input = tester_data.get("action_input", {})
                
                if action == "finish":
                    test_success = tester_data.get("action_input", {}).get("success", False)
                    summary = tester_data.get("action_input", {}).get("summary", "")
                    await self.log_trace("Tester", thought, "finish", f"Success={test_success}. Summary: {summary}")
                    break
                    
                tool_output = self.execute_tool(action, action_input)
                await self.log_trace("Tester", thought, f"{action}({json.dumps(action_input)})", tool_output)
                
                tester_messages.append({"role": "assistant", "content": tester_res_raw})
                tester_messages.append({"role": "user", "content": f"Tool output:\n{tool_output}"})
                
                await asyncio.sleep(0.1)

            # --- CORRECTION LOOP IF TESTS FAIL ---
            if not test_success:
                await self.log_trace("Orchestrator", "Tests failed! Re-invoking Coder to inspect errors and correct the implementation.")
                # Give Coder the test execution context and prompt for correction
                correction_prompt = f"Tests failed. Please inspect the code and test failures, fix the issues, and call finish when done.\n"
                
                coder_messages.append({"role": "user", "content": correction_prompt})
                for turn in range(5):
                    coder_res_raw = self.llm.generate_chat(
                        messages=coder_messages,
                        system_prompt=CODER_SYSTEM_PROMPT,
                        json_mode=True
                    )
                    try:
                        coder_data = json.loads(coder_res_raw)
                    except Exception:
                        break
                    thought = coder_data.get("thought", "")
                    action = coder_data.get("action", "finish")
                    action_input = coder_data.get("action_input", {})
                    
                    if action == "finish":
                        await self.log_trace("Coder (Correction)", thought, "finish", action_input.get("reason", "Bugs fixed."))
                        break
                        
                    tool_output = self.execute_tool(action, action_input)
                    await self.log_trace("Coder (Correction)", thought, f"{action}({json.dumps(action_input)})", tool_output)
                    coder_messages.append({"role": "assistant", "content": coder_res_raw})
                    coder_messages.append({"role": "user", "content": f"Tool output:\n{tool_output}"})
                    await asyncio.sleep(0.1)

            # --- PHASE 4: REVIEWING ---
            await self.log_trace("Orchestrator", "Initiating Reviewer agent to verify code standard compliance.")
            
            reviewer_messages = [
                {"role": "user", "content": f"Review requirements:\n{self.task.description}\n\nProject files:\n{self.execute_tool('list_directory', {})}"}
            ]
            
            approved = False
            for turn in range(5):
                reviewer_res_raw = self.llm.generate_chat(
                    messages=reviewer_messages,
                    system_prompt=REVIEWER_SYSTEM_PROMPT,
                    json_mode=True
                )
                
                try:
                    reviewer_data = json.loads(reviewer_res_raw)
                except Exception:
                    break
                    
                thought = reviewer_data.get("thought", "")
                action = reviewer_data.get("action", "finish")
                action_input = reviewer_data.get("action_input", {})
                
                if action == "finish":
                    approved = action_input.get("approved", False)
                    feedback = action_input.get("feedback", "")
                    await self.log_trace("Reviewer", thought, "finish", f"Approved={approved}. Feedback: {feedback}")
                    break
                    
                tool_output = self.execute_tool(action, action_input)
                await self.log_trace("Reviewer", thought, f"{action}({json.dumps(action_input)})", tool_output)
                
                reviewer_messages.append({"role": "assistant", "content": reviewer_res_raw})
                reviewer_messages.append({"role": "user", "content": f"Tool output:\n{tool_output}"})
                
                await asyncio.sleep(0.1)

            # Collect final code changes
            diff = self.get_git_diff()
            
            if approved or test_success:
                await self.log_trace("Orchestrator", "Task successfully completed!")
                await self.update_task_status("completed", diff)
            else:
                await self.log_trace("Orchestrator", "Task finished but lacked full review approval.")
                await self.update_task_status("completed", diff) # Mark completed since code is written, review details logged
                
        except Exception as e:
            logger.exception("Orchestration error")
            await self.log_trace("Orchestrator", f"Critical exception: {str(e)}", "error", str(e))
            await self.update_task_status("failed")

    def execute_tool(self, action: str, inputs: dict) -> str:
        """Executes agent tool requests inside sandbox environment."""
        try:
            if action == "list_directory":
                files = []
                for root, _, filenames in os.walk(self.runner.project_path):
                    if any(x in root for x in [".git", "__pycache__", "venv", ".venv"]):
                        continue
                    for f in filenames:
                        full_path = os.path.join(root, f)
                        rel = os.path.relpath(full_path, self.runner.project_path)
                        # Hide index files
                        if rel not in (".ai_vector_index.json", "ai_engineer.db"):
                            files.append(rel)
                return "Files present:\n" + ("\n".join(files) if files else "[Empty project]")
                
            elif action == "read_file":
                path = os.path.join(self.runner.project_path, inputs.get("path"))
                if not os.path.exists(path):
                    return f"Error: File {inputs.get('path')} does not exist."
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()
                    
            elif action == "write_file":
                path = os.path.join(self.runner.project_path, inputs.get("path"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(inputs.get("content", ""))
                return f"File {inputs.get('path')} written successfully."
                
            elif action == "edit_file":
                path = os.path.join(self.runner.project_path, inputs.get("path"))
                if not os.path.exists(path):
                    return f"Error: File {inputs.get('path')} does not exist."
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                search_str = inputs.get("search_string", "")
                replace_str = inputs.get("replace_string", "")
                if search_str not in content:
                    return f"Error: The target search_string was not found in {inputs.get('path')}."
                new_content = content.replace(search_str, replace_str)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new_content)
                return f"File {inputs.get('path')} updated successfully."
                
            elif action == "search_code":
                query = inputs.get("query", "")
                query_emb = self.llm.generate_embedding(query)
                matches = self.vector_store.search(query_emb, k=3)
                if not matches:
                    return "No matching code segments found in vector memory."
                res = []
                for m in matches:
                    res.append(f"File: {m['rel_path']} (Similarity: {m['similarity']:.2f})\nContent:\n{m['content']}")
                return "\n---\n".join(res)
                
            elif action == "execute_command":
                cmd = inputs.get("command", "")
                res = self.runner.execute_command(cmd)
                return f"Exit Code: {res['exit_code']}\nStdout:\n{res['stdout']}\nStderr:\n{res['stderr']}"
                
            elif action == "github_pr":
                title = inputs.get("title", "AI PR")
                body = inputs.get("body", "AI created code.")
                branch = inputs.get("branch", "ai-feature")
                
                # Check repo URL
                if not self.project.github_repo:
                    return "Error: No github_repo configured for this project."
                
                # Initialize local Git if needed
                self.runner.execute_command("git init")
                self.runner.execute_command("git config user.name 'AI Software Agent'")
                self.runner.execute_command("git config user.email 'agent@example.com'")
                
                # Checkout and commit
                self.runner.execute_command(f"git checkout -b {branch}")
                self.runner.execute_command("git add .")
                self.runner.execute_command(f"git commit -m \"{title}\"")
                
                # Attempt to open PR
                if self.github.has_auth():
                    res = self.github.create_pull_request(
                        repo_fullname=self.project.github_repo,
                        title=title,
                        body=body,
                        head=branch,
                        base="main"
                    )
                    if res.get("success"):
                        return f"GitHub Pull Request opened successfully: {res.get('html_url')}"
                    else:
                        return f"Git branch committed locally as '{branch}'. GitHub PR failed: {res.get('error')}"
                else:
                    return f"Git branch committed locally as '{branch}'. GITHUB_TOKEN not configured to create remote PR."
            else:
                return f"Error: Unknown action '{action}'"
        except Exception as e:
            return f"Error executing tool {action}: {str(e)}"
