import os
import sys
import time
import uuid
import httpx
import subprocess
import asyncio
from sqlalchemy import create_engine, text

# Setup environment variables for local PostgreSQL, Redis and Celery
# Clean proxy environment variables to avoid httpx ValueError with SOCKS proxy
for k in list(os.environ.keys()):
    if k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_HTTPX_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(k, None)
os.environ["NO_PROXY"] = "*"

# Setup environment variables for local PostgreSQL, Redis and Celery
ENV = {
    **os.environ,
    "APP_ENV": "local",
    "APP_MOCK_MODE": "true",
    "DATABASE_URL": "postgresql+asyncpg://postgres:roomai_pass@127.0.0.1:5432/roomai_db",
    "QUEUE_PROVIDER": "celery",
    "REDIS_ENABLED": "true",
    "REDIS_HOST": "127.0.0.1",
    "REDIS_PORT": "6379",
    "REDIS_URL": "redis://127.0.0.1:6379/0",
    "EVENT_BUS_TYPE": "redis",
    "STORAGE_PROVIDER": "local"
}

API_PORT = 8000
API_URL = f"http://127.0.0.1:{API_PORT}"

async def init_database():
    """Ensure project and subscription exist in PG for the test user."""
    sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
    engine = create_engine(sync_url)
    user_id = "test_audit_user"
    project_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        try:
            conn.execute(text("SELECT 1 FROM user_subscriptions LIMIT 1"))
        except Exception:
            print("Database tables will be initialized by the FastAPI lifespan.")
            return user_id, project_id
            
        conn.execute(text("DELETE FROM tasks WHERE status = 'pending'"))
        conn.execute(text(f"""
            INSERT INTO user_subscriptions (user_id, free_generations_left, is_pro, created_at, updated_at)
            VALUES ('{user_id}', 100, 1, NOW(), NOW())
            ON CONFLICT (user_id) DO UPDATE SET free_generations_left = 100
        """))
        conn.execute(text(f"""
            INSERT INTO projects (id, name, created_at)
            VALUES ('{project_id}', 'Audit Project', NOW())
            ON CONFLICT (id) DO NOTHING
        """))
        conn.commit()
        print(f"Pre-seeded database: user_id={user_id}, project_id={project_id}")
    return user_id, project_id

async def run_audit():
    print("=" * 80)
    print("AUDIT STAGE 1: Full Launch on PostgreSQL + Redis + Celery")
    print("=" * 80)
    
    try:
        user_id, project_id = await init_database()
    except Exception as e:
        print(f"Warning during DB pre-seed: {e}. Running tables creation via API is expected.")
        user_id = "test_audit_user"
        project_id = str(uuid.uuid4())

    from PIL import Image
    os.makedirs("data/uploads", exist_ok=True)
    img = Image.new("RGB", (512, 512), color="white")
    img.save("data/uploads/01_input_image.png")

    print("Starting FastAPI server...")
    api_process = subprocess.Popen(
        [sys.executable, "main.py"],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    
    print("Starting Celery worker (solo pool for Windows)...")
    worker_process = subprocess.Popen(
        ["celery", "-A", "core.queue.celery_app", "worker", "--loglevel=info", "-P", "solo"],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    async def log_reader(name, process):
        while True:
            line = await asyncio.to_thread(process.stdout.readline)
            if not line:
                break
            print(f"[{name}] {line.strip()}")

    asyncio.create_task(log_reader("API", api_process))
    asyncio.create_task(log_reader("Worker", worker_process))

    print("Waiting for API healthcheck...")
    client = httpx.AsyncClient()
    api_ready = False
    for i in range(15):
        await asyncio.sleep(1.0)
        try:
            resp = await client.get(f"{API_URL}/api/v1/health")
            if resp.status_code == 200:
                print("API Health Check: OK!")
                api_ready = True
                break
        except Exception:
            pass
            
    if not api_ready:
        print("ERROR: FastAPI API failed to start or pass health check in 15 seconds.")
        api_process.kill()
        worker_process.kill()
        sys.exit(1)

    try:
        sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
        engine = create_engine(sync_url)
        with engine.connect() as conn:
            conn.execute(text(f"""
                INSERT INTO user_subscriptions (user_id, free_generations_left, is_pro, created_at, updated_at)
                VALUES ('{user_id}', 100, 1, NOW(), NOW())
                ON CONFLICT (user_id) DO UPDATE SET free_generations_left = 100
            """))
            conn.execute(text(f"""
                INSERT INTO projects (id, name, created_at)
                VALUES ('{project_id}', 'Audit Project', NOW())
                ON CONFLICT (id) DO NOTHING
            """))
            conn.commit()
            print(f"Database pre-seeded after API initialization.")
    except Exception as e:
        print(f"DB seed failed: {e}")

    print("\nSending generation request to API...")
    payload = {
        "project_id": project_id,
        "intent": "full_redesign",
        "style": "scandinavian",
        "image_path": "uploads/01_input_image.png",
        "user_id": user_id,
        "params": {"steps": 5, "resolution": 512}
    }
    
    try:
        resp = await client.post(f"{API_URL}/api/v1/tasks/", json=payload, timeout=10.0)
        print(f"Create Task Response Status: {resp.status_code}")
        if resp.status_code not in (200, 201):
            print(f"Error creating task: {resp.text}")
            api_process.kill()
            worker_process.kill()
            sys.exit(1)
            
        task_data = resp.json()
        task_id = task_data.get("id")
        print(f"Created Task ID: {task_id}")
        print(f"Initial Task Status: {task_data.get('status')}")
    except Exception as e:
        print(f"HTTP Post Request failed: {e}")
        api_process.kill()
        worker_process.kill()
        sys.exit(1)

    print("\nMonitoring task status...")
    task_completed = False
    for step in range(30):
        await asyncio.sleep(1.0)
        try:
            resp = await client.get(f"{API_URL}/api/v1/tasks/{task_id}")
            if resp.status_code == 200:
                task_status = resp.json().get("status")
                stage = resp.json().get("current_stage")
                print(f"Step {step+1}: status = {task_status}, stage = {stage}")
                if task_status == "completed":
                    task_completed = True
                    print(f"Task completed successfully! Result: {resp.json().get('result')}")
                    break
                elif task_status in ("failed", "cancelled"):
                    print(f"Task failed or was cancelled. Details: {resp.json().get('error')}")
                    break
            else:
                print(f"Failed to fetch task status. HTTP Status: {resp.status_code}")
        except Exception as e:
            print(f"Connection error: {e}")

    await client.aclose()

    print("\nShutting down API and Worker processes...")
    api_process.kill()
    worker_process.kill()
    
    if task_completed:
        print("\n[SUCCESS] AUDIT STAGE 1: Full end-to-end launch on PostgreSQL + Redis + Celery completed successfully!")
    else:
        print("\n[FAILURE] AUDIT STAGE 1: Task did not complete successfully.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_audit())
