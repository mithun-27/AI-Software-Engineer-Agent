from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import logging

from backend.app.database import engine, Base
from backend.app.routes import auth, projects, tasks
from backend.app.websocket_manager import manager

# Setup logger configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Auto-create tables (for rapid local deployment)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Software Engineer Agent API",
    description="A multi-agent development backend including sandbox, RAG vector memory, and GitHub integration.",
    version="1.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include sub-routers
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(tasks.router)

@app.get("/")
def read_root():
    return {
        "message": "AI Software Engineer Agent API is running.",
        "documentation": "/docs"
    }

@app.websocket("/ws/tasks/{task_id}")
async def websocket_endpoint(websocket: WebSocket, task_id: int):
    """
    WebSocket endpoint for streaming agent steps and status updates.
    """
    await manager.connect(task_id, websocket)
    try:
        while True:
            # We just need to keep connection open and listen to prevent disconnects.
            # No client-to-server messaging is strictly required.
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(task_id, websocket)
    except Exception as e:
        logger.error(f"WebSocket connection error on task {task_id}: {e}")
        manager.disconnect(task_id, websocket)
