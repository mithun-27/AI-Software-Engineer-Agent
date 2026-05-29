import os
import subprocess
import time
from typing import Dict, Any

class SandboxRunner:
    def __init__(self, project_path: str):
        """
        Initializes the sandbox runner with a specific project path.
        All commands will execute inside this directory.
        """
        self.project_path = os.path.abspath(project_path)
        os.makedirs(self.project_path, exist_ok=True)

    def execute_command(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        """
        Executes a shell command inside the sandbox.
        Ensures execution halts if timeout (seconds) is exceeded.
        """
        start_time = time.time()
        
        # Clean command inputs if running on Windows vs POSIX
        # On Windows, we inherit standard system environment pathing
        env = os.environ.copy()
        # Force python output to be unbuffered so we get real-time lines in execution logs
        env["PYTHONUNBUFFERED"] = "1"
        
        try:
            process = subprocess.Popen(
                command,
                shell=True,
                cwd=self.project_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env
            )
            
            try:
                stdout, stderr = process.communicate(timeout=timeout)
                duration = time.time() - start_time
                return {
                    "exit_code": process.returncode,
                    "stdout": stdout,
                    "stderr": stderr,
                    "duration": round(duration, 3),
                    "timeout": False
                }
            except subprocess.TimeoutExpired:
                # Force kill process and children
                process.kill()
                stdout, stderr = process.communicate()
                duration = time.time() - start_time
                return {
                    "exit_code": -1,
                    "stdout": stdout,
                    "stderr": stderr + f"\n[Process killed: execution exceeded timeout of {timeout}s]",
                    "duration": round(duration, 3),
                    "timeout": True
                }
        except Exception as e:
            duration = time.time() - start_time
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Exception thrown in sandbox execution: {str(e)}",
                "duration": round(duration, 3),
                "timeout": False
            }
