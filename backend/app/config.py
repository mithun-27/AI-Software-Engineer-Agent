import os
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    DATABASE_URL: str = Field(default="sqlite:///./ai_engineer.db")
    JWT_SECRET: str = Field(default="8f9b2d8e4f1a2c3b5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c")
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=1440)
    
    # LLM Settings
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434")
    OLLAMA_MODEL: str = Field(default="qwen2.5-coder:7b")
    
    # Github Integration
    GITHUB_TOKEN: str = Field(default="")
    
    # Workspace sandbox base directory
    WORKSPACE_DIR: str = Field(default="workspace_runs")

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()

# Ensure workspaces dir exists
os.makedirs(settings.WORKSPACE_DIR, exist_ok=True)
