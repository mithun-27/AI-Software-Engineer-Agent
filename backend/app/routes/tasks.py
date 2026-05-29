from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List

from backend.app.database import get_db, SessionLocal
from backend.app.models import Project, Task, User, AgentTrace
from backend.app.schemas import TaskCreate, TaskResponse, TaskDetailsResponse
from backend.app.auth import get_current_user
from backend.app.agents.orchestrator import AgentOrchestrator
from backend.app.websocket_manager import manager

router = APIRouter(tags=["Tasks"])

async def run_agent_task_async(task_id: int):
    """Background task runner with isolated DB session."""
    db = SessionLocal()
    try:
        orchestrator = AgentOrchestrator(db, task_id, broadcast_callback=manager.broadcast)
        await orchestrator.run()
    except Exception as e:
        # Fallback logging
        pass
    finally:
        db.close()


@router.post("/api/projects/{project_id}/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    project_id: int,
    task_in: TaskCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Verify project ownership
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    # Create task record
    task = Task(
        project_id=project_id,
        title=task_in.title,
        description=task_in.description,
        status="pending"
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Launch background orchestration thread
    background_tasks.add_task(run_agent_task_async, task.id)
    
    return task


@router.get("/api/projects/{project_id}/tasks", response_model=List[TaskResponse])
def list_project_tasks(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
        
    return db.query(Task).filter(Task.project_id == project_id).all()


@router.get("/api/tasks/{task_id}", response_model=TaskDetailsResponse)
def get_task_details(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Fetch task and verify user owns the parent project
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
        
    project = db.query(Project).filter(Project.id == task.project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    # Fetch ordered agent traces
    traces = db.query(AgentTrace).filter(AgentTrace.task_id == task_id).order_by(AgentTrace.timestamp.asc()).all()
    
    # Pack response
    response_data = TaskDetailsResponse.from_attributes(task)
    response_data.traces = traces
    return response_data
