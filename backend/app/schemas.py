from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime

# --- AUTH SCHEMAS ---
class UserCreate(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: EmailStr
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str


# --- PROJECT SCHEMAS ---
class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None
    github_repo: Optional[str] = None

class ProjectResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    github_repo: Optional[str]
    path: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- TASK SCHEMAS ---
class TaskCreate(BaseModel):
    title: str
    description: str

class TaskResponse(BaseModel):
    id: int
    project_id: int
    title: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime
    code_diff: Optional[str] = None

    class Config:
        from_attributes = True


# --- TRACE SCHEMAS ---
class TraceResponse(BaseModel):
    id: int
    task_id: int
    agent_name: str
    thought: str
    tool_call: Optional[str]
    tool_output: Optional[str]
    timestamp: datetime

    class Config:
        from_attributes = True


# --- TASK DETAIL WITH TRACES & LOGS ---
class TaskDetailsResponse(TaskResponse):
    logs: str
    traces: List[TraceResponse] = []

    class Config:
        from_attributes = True
