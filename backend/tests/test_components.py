import os
import shutil
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.sandbox.runner import SandboxRunner
from backend.app.memory.vector_store import VectorStore, cosine_similarity
from backend.app.database import get_db, Base, engine
from backend.app.models import User
from backend.app.auth import get_password_hash

client = TestClient(app)

# Create a temporary sandbox directory for test runs
TEST_DIR = "test_workspace_runs"

@pytest.fixture(scope="module", autouse=True)
def setup_test_db_and_dir():
    # Setup test folder
    os.makedirs(TEST_DIR, exist_ok=True)
    yield
    # Clean up test folder
    if os.path.exists(TEST_DIR):
        shutil.rmtree(TEST_DIR)


# --- SANDBOX RUNNER TESTS ---
def test_sandbox_execution():
    runner = SandboxRunner(os.path.join(TEST_DIR, "sandbox_run"))
    
    # Standard python output test
    res = runner.execute_command('python -c "print(\'Hello Sandbox\')"')
    assert res["exit_code"] == 0
    assert "Hello Sandbox" in res["stdout"]
    assert res["timeout"] is False
    
    # Error test
    res_err = runner.execute_command('python -c "raise ValueError(\'test error\')"')
    assert res_err["exit_code"] != 0
    assert "ValueError" in res_err["stderr"]

def test_sandbox_timeout():
    runner = SandboxRunner(os.path.join(TEST_DIR, "sandbox_timeout"))
    
    # Command sleep with tight timeout
    res = runner.execute_command('python -c "import time; time.sleep(10)"', timeout=1)
    assert res["exit_code"] == -1
    assert res["timeout"] is True
    assert "timeout" in res["stderr"]


# --- VECTOR STORE & RAG TESTS ---
def test_cosine_similarity():
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    v3 = [0.0, 1.0, 0.0]
    
    assert cosine_similarity(v1, v2) == pytest.approx(1.0)
    assert cosine_similarity(v1, v3) == pytest.approx(0.0)

def test_vector_store_operations():
    store_dir = os.path.join(TEST_DIR, "vector_store")
    os.makedirs(store_dir, exist_ok=True)
    
    # Create simple script
    file_path = os.path.join(store_dir, "app.py")
    with open(file_path, "w") as f:
        f.write("def calculate_addition(a, b):\n    return a + b\n")
        
    store = VectorStore(store_dir)
    
    # Add manual chunks
    emb_add = [0.9, 0.1, 0.0]
    store.add_chunk(file_path, "def calculate_addition(a, b)", emb_add)
    store.save_index()
    
    # Verify index loaded
    new_store = VectorStore(store_dir)
    assert len(new_store.entries) == 1
    
    # Search
    query_emb = [0.85, 0.15, 0.05]
    results = new_store.search(query_emb, k=1)
    assert len(results) == 1
    assert results[0]["rel_path"] == "app.py"
    assert results[0]["similarity"] > 0.90


# --- FASTAPI API INTEGRATION TESTS ---
def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    assert "running" in response.json()["message"]

def test_user_auth_flow():
    # Make email unique for test run
    import random
    rand_email = f"test_{random.randint(1000, 9999)}@example.com"
    
    # Register
    reg_response = client.post("/api/auth/register", json={
        "email": rand_email,
        "password": "securepassword123"
    })
    assert reg_response.status_code == 201
    assert reg_response.json()["email"] == rand_email
    
    # Register Duplicate (should fail)
    dup_response = client.post("/api/auth/register", json={
        "email": rand_email,
        "password": "securepassword123"
    })
    assert dup_response.status_code == 400
    
    # Login
    login_response = client.post("/api/auth/login", data={
        "username": rand_email,
        "password": "securepassword123"
    })
    assert login_response.status_code == 200
    assert "access_token" in login_response.json()
    assert login_response.json()["token_type"] == "bearer"
