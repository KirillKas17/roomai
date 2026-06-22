import os
import sys
import time
import uuid
# Clean proxy environment variables to avoid httpx ValueError with SOCKS proxy
for k in list(os.environ.keys()):
    if k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_HTTPX_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(k, None)
os.environ["NO_PROXY"] = "*"

import httpx
import subprocess
import asyncio
from sqlalchemy import create_engine, text

# Setup env as production to enable billing checks
ENV = {
    **os.environ,
    "APP_ENV": "production",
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

async def prepare_database():
    sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
    engine = create_engine(sync_url)
    user_id = "billing_limit_user"
    project_id = str(uuid.uuid4())
    
    with engine.connect() as conn:
        # Clear database tasks and subscriptions first to keep clean count
        conn.execute(text("DELETE FROM tasks"))
        conn.execute(text("DELETE FROM user_subscriptions"))
        conn.execute(text("DELETE FROM projects"))
        
        # Insert subscription with exactly 1 generation credit
        conn.execute(text(f"""
            INSERT INTO user_subscriptions (user_id, free_generations_left, is_pro, created_at, updated_at)
            VALUES ('{user_id}', 1, 1, NOW(), NOW())
        """))
        # Insert project
        conn.execute(text(f"""
            INSERT INTO projects (id, name, created_at)
            VALUES ('{project_id}', 'Billing Project', NOW())
        """))
        conn.commit()
        
    print(f"[Prep] DB configured. User = {user_id} with free_generations_left = 1")
    return user_id, project_id

async def send_request(client, user_id, project_id, results_list):
    payload = {
        "project_id": project_id,
        "intent": "full_redesign",
        "style": "scandinavian",
        "image_path": "uploads/01_input_image.png",
        "mask_id": "test_mask",
        "user_id": user_id,
        "params": {
            "steps": 5, 
            "resolution": 512,
            "depth": "some_depth_data"
        }
    }
    try:
        resp = await client.post(f"{API_URL}/api/v1/tasks/", json=payload, timeout=10.0)
        results_list.append(resp.status_code)
    except Exception as e:
        results_list.append(f"error: {str(e)}")

async def run_billing_audit():
    print("=" * 80)
    print("AUDIT STAGE 2: Billing Concurrent Request Test (1 Credit vs 100 Requests)")
    print("=" * 80)
    
    user_id, project_id = await prepare_database()
    
    # Create dummy image to make sure upload path matches
    os.makedirs("data/uploads", exist_ok=True)
    with open("data/uploads/01_input_image.png", "wb") as f:
        f.write(b"dummy image data")

    # Start FastAPI Server in Production env
    print("Starting FastAPI server in PRODUCTION environment...")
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
            # Print warnings and info
            if "error" in line.lower() or "blocked" in line.lower() or "atomic" in line.lower():
                print(f"[{name}] {line.strip()}")

    asyncio.create_task(log_reader("API", api_process))

    # Wait for API health check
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

    # Trigger 100 concurrent requests
    print(f"\nSending 100 concurrent requests for user {user_id}...")
    results = []
    tasks = []
    for _ in range(100):
        tasks.append(asyncio.create_task(send_request(client, user_id, project_id, results)))
        
    await asyncio.gather(*tasks)
    
    # Calculate response status codes
    success_count = sum(1 for r in results if r == 200)
    payment_req_count = sum(1 for r in results if r == 402)
    other_count = len(results) - success_count - payment_req_count
    
    print("\n" + "="*40)
    print("CONCURRENT BILLING TEST RESULTS:")
    print("="*40)
    print(f"Total Requests Sent: {len(results)}")
    print(f"HTTP 200 (Success):  {success_count}")
    print(f"HTTP 402 (Blocked):  {payment_req_count}")
    print(f"Other statuses/err: {other_count}")
    print("="*40)

    # Check Database state
    sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        task_count = conn.execute(text("SELECT COUNT(*) FROM tasks")).scalar()
        balance_left = conn.execute(text(f"SELECT free_generations_left FROM user_subscriptions WHERE user_id = '{user_id}'")).scalar()
        outbox_count = conn.execute(text("SELECT COUNT(*) FROM outbox_events WHERE status = 'pending'")).scalar()
        
    print(f"Database Verification:")
    print(f"  Tasks Created in DB:         {task_count} (Expected: 1)")
    print(f"  User Balance Left in DB:     {balance_left} (Expected: 0)")
    print(f"  Pending Outbox Events in DB: {outbox_count} (Expected: 1)")
    print("="*40)

    # Shutdown API
    print("Shutting down API server...")
    api_process.kill()
    await client.aclose()

    if success_count == 1 and task_count == 1 and balance_left == 0:
        print("\n[SUCCESS] AUDIT STAGE 2: Billing concurrency test passed with flying colors!")
    else:
        print("\n[FAILURE] AUDIT STAGE 2: Billing concurrency verification failed.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_billing_audit())
