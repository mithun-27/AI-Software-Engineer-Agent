import os
import sys
import json
import argparse
import requests
import asyncio
import websockets

BASE_URL = "http://127.0.0.1:8000"
TOKEN_FILE = ".cli_token"

def get_headers():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "r") as f:
            token = f.read().strip()
        return {"Authorization": f"Bearer {token}"}
    return {}

def register(args):
    url = f"{BASE_URL}/api/auth/register"
    data = {"email": args.email, "password": args.password}
    try:
        response = requests.post(url, json=data)
        if response.status_code == 201:
            print(f"User {args.email} registered successfully.")
        else:
            print(f"Registration failed: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def login(args):
    url = f"{BASE_URL}/api/auth/login"
    data = {"username": args.email, "password": args.password}
    try:
        response = requests.post(url, data=data)
        if response.status_code == 200:
            token = response.json()["access_token"]
            with open(TOKEN_FILE, "w") as f:
                f.write(token)
            print("Login successful. Authentication token saved locally.")
        else:
            print(f"Login failed: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def create_project(args):
    url = f"{BASE_URL}/api/projects"
    data = {"name": args.name, "description": args.description, "github_repo": args.github_repo}
    try:
        response = requests.post(url, json=data, headers=get_headers())
        if response.status_code == 201:
            project = response.json()
            print(f"Project created successfully!")
            print(f"ID: {project['id']}")
            print(f"Name: {project['name']}")
            print(f"Sandbox Path: {project['path']}")
        else:
            print(f"Failed to create project: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def list_projects(args):
    url = f"{BASE_URL}/api/projects"
    try:
        response = requests.get(url, headers=get_headers())
        if response.status_code == 200:
            projects = response.json()
            if not projects:
                print("No projects found.")
                return
            print(f"{'ID':<5} | {'Name':<20} | {'GitHub Repo':<25} | {'Sandbox Path'}")
            print("-" * 80)
            for p in projects:
                repo = p["github_repo"] or "N/A"
                print(f"{p['id']:<5} | {p['name']:<20} | {repo:<25} | {p['path']}")
        else:
            print(f"Failed to list projects: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def delete_project(args):
    url = f"{BASE_URL}/api/projects/{args.project_id}"
    try:
        response = requests.delete(url, headers=get_headers())
        if response.status_code == 204:
            print(f"Project {args.project_id} deleted successfully.")
        else:
            print(f"Failed to delete project: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def add_task(args):
    url = f"{BASE_URL}/api/projects/{args.project_id}/tasks"
    data = {"title": args.title, "description": args.description}
    try:
        response = requests.post(url, json=data, headers=get_headers())
        if response.status_code == 201:
            task = response.json()
            print(f"Task created and agent orchestration scheduled.")
            print(f"Task ID: {task['id']}")
            print(f"Title: {task['title']}")
            print(f"Status: {task['status']}")
            print(f"\nTo monitor task output in real-time, run:")
            print(f"  python cli.py monitor-task --task-id {task['id']}")
        else:
            print(f"Failed to create task: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def list_tasks(args):
    url = f"{BASE_URL}/api/projects/{args.project_id}/tasks"
    try:
        response = requests.get(url, headers=get_headers())
        if response.status_code == 200:
            tasks = response.json()
            if not tasks:
                print("No tasks found.")
                return
            print(f"{'ID':<5} | {'Title':<20} | {'Status':<12} | {'Created At'}")
            print("-" * 60)
            for t in tasks:
                print(f"{t['id']:<5} | {t['title']:<20} | {t['status']:<12} | {t['created_at']}")
        else:
            print(f"Failed to list tasks: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def view_files(args):
    url = f"{BASE_URL}/api/projects/{args.project_id}/files"
    try:
        response = requests.get(url, headers=get_headers())
        if response.status_code == 200:
            files = response.json()
            if not files:
                print("No files present in project sandbox.")
                return
            print("Project Files:")
            for f in files:
                print(f"  - {f}")
        else:
            print(f"Failed to retrieve files: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

def view_file_content(args):
    url = f"{BASE_URL}/api/projects/{args.project_id}/files/content"
    params = {"path": args.path}
    try:
        response = requests.get(url, params=params, headers=get_headers())
        if response.status_code == 200:
            data = response.json()
            print(f"--- File Content: {args.path} ---")
            print(data["content"])
            print("-" * 40)
        else:
            print(f"Failed to get file content: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"Error: {e}")

async def monitor_websocket(task_id):
    ws_url = f"ws://127.0.0.1:8000/ws/tasks/{task_id}"
    print(f"Connecting to Task WebSocket stream at: {ws_url} ...")
    try:
        async with websockets.connect(ws_url) as websocket:
            print("Successfully connected. Listening for real-time agent thoughts & logs...\n")
            while True:
                message_raw = await websocket.recv()
                msg = json.loads(message_raw)
                
                if msg["type"] == "status":
                    print(f"\n>>> Task Status Changed: {msg['status'].upper()} <<<\n")
                    if msg.get("diff"):
                        print(f"Code Changes (Diff):\n{msg['diff']}")
                
                elif msg["type"] == "trace":
                    agent = msg["agent"]
                    thought = msg["thought"]
                    tool = msg.get("tool")
                    output = msg.get("output")
                    
                    print(f"=== {agent.upper()} AGENT ===")
                    print(f"Thought: {thought}")
                    if tool:
                        print(f"Action: {tool}")
                    if output:
                        # Limit large tool output sizes in console
                        snippet = output[:400] + ("\n...[truncated]" if len(output) > 400 else "")
                        print(f"Result: {snippet}")
                    print("-" * 50)
                    
    except websockets.exceptions.ConnectionClosed:
        print("\nWebSocket server closed the connection.")
    except Exception as e:
        print(f"\nWebSocket monitor error: {e}")

def monitor_task(args):
    try:
        asyncio.run(monitor_websocket(args.task_id))
    except KeyboardInterrupt:
        print("\nExiting monitor.")

def main():
    parser = argparse.ArgumentParser(description="AI Software Engineer CLI Tool")
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Register
    reg_parser = subparsers.add_parser("register", help="Register a new developer user")
    reg_parser.add_key = reg_parser.add_argument("--email", required=True, help="Developer email")
    reg_parser.add_argument("--password", required=True, help="Developer password")

    # Login
    login_parser = subparsers.add_parser("login", help="Log in and retrieve auth token")
    login_parser.add_argument("--email", required=True, help="Email")
    login_parser.add_argument("--password", required=True, help="Password")

    # Create Project
    cp_parser = subparsers.add_parser("create-project", help="Create a code sandbox project")
    cp_parser.add_argument("--name", required=True, help="Project name")
    cp_parser.add_argument("--description", help="Project description")
    cp_parser.add_argument("--github-repo", help="Optional github repo name (owner/repo)")

    # List Projects
    subparsers.add_parser("list-projects", help="List all workspace projects")

    # Delete Project
    del_parser = subparsers.add_parser("delete-project", help="Delete a workspace project and delete sandbox files")
    del_parser.add_argument("--project-id", required=True, type=int, help="Project ID")

    # Add Task
    at_parser = subparsers.add_parser("add-task", help="Instruct multi-agent to execute a new requirements task")
    at_parser.add_argument("--project-id", required=True, type=int, help="Project ID")
    at_parser.add_argument("--title", required=True, help="Task title")
    at_parser.add_argument("--description", required=True, help="Detailed requirements prompt")

    # List Tasks
    lt_parser = subparsers.add_parser("list-tasks", help="List all tasks for a project")
    lt_parser.add_argument("--project-id", required=True, type=int, help="Project ID")

    # View Files
    vf_parser = subparsers.add_parser("view-files", help="List files in a project's workspace")
    vf_parser.add_argument("--project-id", required=True, type=int, help="Project ID")

    # View File Content
    vfc_parser = subparsers.add_parser("view-file-content", help="Print file contents")
    vfc_parser.add_argument("--project-id", required=True, type=int, help="Project ID")
    vfc_parser.add_argument("--path", required=True, help="Relative file path")

    # Monitor Task
    mt_parser = subparsers.add_parser("monitor-task", help="Open WebSocket connection and stream agent steps in real-time")
    mt_parser.add_argument("--task-id", required=True, type=int, help="Task ID")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    # Command Router
    commands = {
        "register": register,
        "login": login,
        "create-project": create_project,
        "list-projects": list_projects,
        "delete-project": delete_project,
        "add-task": add_task,
        "list-tasks": list_tasks,
        "view-files": view_files,
        "view-file-content": view_file_content,
        "monitor-task": monitor_task
    }

    commands[args.command](args)

if __name__ == "__main__":
    main()
