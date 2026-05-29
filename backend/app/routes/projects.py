import os
import shutil
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from backend.app.database import get_db
from backend.app.models import Project, User
from backend.app.schemas import ProjectCreate, ProjectResponse
from backend.app.auth import get_current_user
from backend.app.config import settings

router = APIRouter(prefix="/api/projects", tags=["Projects"])

@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    project_in: ProjectCreate, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project_uuid = str(uuid.uuid4())[:8]
    sanitized_name = "".join(c for c in project_in.name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
    project_dir = f"{sanitized_name}_{project_uuid}"
    project_path = os.path.abspath(os.path.join(settings.WORKSPACE_DIR, project_dir))
    
    os.makedirs(project_path, exist_ok=True)

    project = Project(
        name=project_in.name,
        description=project_in.description,
        github_repo=project_in.github_repo,
        path=project_path,
        user_id=current_user.id
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project

@router.get("", response_model=List[ProjectResponse])
def list_projects(
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    return db.query(Project).filter(Project.user_id == current_user.id).all()

@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project

@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    
    # Clean up physical directory
    if os.path.exists(project.path):
        try:
            shutil.rmtree(project.path)
        except Exception:
            pass

    db.delete(project)
    db.commit()
    return

@router.get("/{project_id}/files", response_model=List[str])
def list_project_files(
    project_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    if not os.path.exists(project.path):
        return []

    files = []
    exclude_dirs = [".git", "__pycache__", "venv", ".venv", "node_modules"]
    for root, dirs, filenames in os.walk(project.path):
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for f in filenames:
            if f not in (".ai_vector_index.json", "ai_engineer.db"):
                full_path = os.path.join(root, f)
                files.append(os.path.relpath(full_path, project.path))
    return files

@router.get("/{project_id}/files/content")
def get_file_content(
    project_id: int, 
    path: str, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    project = db.query(Project).filter(Project.id == project_id, Project.user_id == current_user.id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")

    # Prevent directory traversal attacks
    target_path = os.path.abspath(os.path.join(project.path, path))
    if not target_path.startswith(os.path.abspath(project.path)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Access denied.")

    if not os.path.exists(target_path) or not os.path.isfile(target_path):
        raise HTTPException(status_code=404, detail="File not found.")

    try:
        with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
            return {"path": path, "content": f.read()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {str(e)}")
