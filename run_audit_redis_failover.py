import os
import sys
import time
import uuid
import httpx
import subprocess
import asyncio
from sqlalchemy import create_engine, text

# Clean proxy environment variables to avoid httpx ValueError with SOCKS proxy
for k in list(os.environ.keys()):
    if k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_HTTPX_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(k, None)
os.environ["NO_PROXY"] = "*"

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

def stop_redis():
    print("Stopping Redis server via taskkill...")
    subprocess.run(["taskkill", "/F", "/IM", "redis-server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)

def start_redis():
    print("Starting Redis server...")
    subprocess.Popen(
        ["C:\\Users\\1\\Desktop\\roomai\\redis-win\\redis-server.exe", "C:\\Users\\1\\Desktop\\roomai\\redis-win\\redis.windows.conf"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    time.sleep(2.0)

async def check_outbox_status(task_id: str) -> str:
    sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        # Check outbox status
        result = conn.execute(text(f"""
            SELECT status, retry_count FROM outbox_events 
            WHERE (payload->>'task_id')::text = '{task_id}'
        """)).fetchone()
        if result:
            return result[0], result[1]
    return "not_found", 0

async def run_audit():
    print("=" * 80)
    print("AUDIT STAGE 2: Redis Outage during Task Creation")
    print("=" * 80)

    # 1. Stop Redis to simulate outage
    stop_redis()

    # Pre-seed project/subscription
    user_id = "test_failover_user"
    project_id = str(uuid.uuid4())
    try:
        sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
        engine = create_engine(sync_url)
        with engine.connect() as conn:
            conn.execute(text("DELETE FROM tasks WHERE status = 'pending'"))
            conn.execute(text(f"""
                INSERT INTO user_subscriptions (user_id, free_generations_left, is_pro, created_at, updated_at)
                VALUES ('{user_id}', 100, 1, NOW(), NOW())
                ON CONFLICT (user_id) DO UPDATE SET free_generations_left = 100
            """))
            conn.execute(text(f"""
                INSERT INTO projects (id, name, created_at)
                VALUES ('{project_id}', 'Audit Failover Project', NOW())
                ON CONFLICT (id) DO NOTHING
            """))
            conn.commit()
    except Exception as e:
        print(f"Pre-seed warning: {e}")

    # 2. Start FastAPI Server (Redis is down!)
    print("Starting FastAPI server...")
    api_process = subprocess.Popen(
        [sys.executable, "main.py"],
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

    # Wait for API health check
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
        print("ERROR: FastAPI API failed to start.")
        api_process.kill()
        sys.exit(1)

    # 3. Create Task via API (Redis is DOWN!)
    print("\nSending task creation request to API (while Redis is down)...")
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
        assert resp.status_code in (200, 201), f"Task creation failed: {resp.text}"
        
        task_data = resp.json()
        task_id = task_data.get("id")
        print(f"Created Task ID: {task_id}")
        print(f"Task Status: {task_data.get('status')}")
    except Exception as e:
        print(f"HTTP Post Request failed: {e}")
        api_process.kill()
        sys.exit(1)

    # Verify task exists in Postgres and outbox event is 'pending' with failure logs from OutboxProcessor
    print("\nChecking outbox event status (should be 'pending' due to Redis failure)...")
    await asyncio.sleep(3.0) # Wait a bit for outbox processor to run and fail
    
    status, retry_count = await check_outbox_status(task_id)
    print(f"Outbox Event Status in DB: status='{status}', retry_count={retry_count}")
    
    if status == "pending" and retry_count > 0:
        print("[OK] Outbox event is correctly in 'pending' status and has retried. Failover mechanism working!")
    else:
        print(f"[WARNING] Outbox status is '{status}', retry_count={retry_count}. Expected status='pending' and retry_count > 0")

    # 4. Bring Redis back up!
    print("\nBringing Redis back online...")
    start_redis()

    # Wait for Redis and check if outbox processor recovers
    print("Waiting for Outbox Processor to recover and send event to Redis/Celery...")
    sent_successfully = False
    for i in range(15):
        await asyncio.sleep(1.0)
        status, retry_count = await check_outbox_status(task_id)
        if status == "sent":
            print(f"Outbox Event status updated to 'sent' after {i+1} seconds!")
            sent_successfully = True
            break
            
    if not sent_successfully:
        print(f"ERROR: Outbox event status did not change to 'sent'. Current is '{status}'")
        api_process.kill()
        sys.exit(1)

    # 5. Start Celery Worker to process the task
    print("\nStarting Celery worker to execute the recovered task...")
    worker_process = subprocess.Popen(
        ["celery", "-A", "core.queue.celery_app", "worker", "--loglevel=info", "-P", "solo"],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    asyncio.create_task(log_reader("Worker", worker_process))

    # 6. Monitor Task execution
    print("\nMonitoring task status...")
    task_completed = False
    for step in range(30):
        await asyncio.sleep(1.0)
        try:
            resp = await client.get(f"{API_URL}/api/v1/tasks/{task_id}")
            if resp.status_code == 200:
                task_status = resp.json().get("status")
                print(f"Step {step+1}: status = {task_status}")
                if task_status == "completed":
                    task_completed = True
                    break
                elif task_status in ("failed", "cancelled"):
                    print(f"Task failed. Details: {resp.json().get('error')}")
                    break
        except Exception as e:
            print(f"Connection error: {e}")

    await client.aclose()

    # Shutdown processes
    print("\nShutting down processes...")
    api_process.kill()
    worker_process.kill()

    if task_completed:
        print("\n[SUCCESS] AUDIT STAGE 2: Redis outage failover test completed successfully!")
    else:
        print("\n[FAILURE] AUDIT STAGE 2: Task did not complete after Redis recovery.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_audit())
