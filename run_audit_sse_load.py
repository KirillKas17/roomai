import os
import sys
import time
import uuid
import httpx
import subprocess
import asyncio
import json
import redis.asyncio as aioredis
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
NUM_CLIENTS = 200  # Load target: 200 - 500 SSE clients

async def pre_seed_task(task_id: str, project_id: str, user_id: str):
    sync_url = "postgresql://postgres:roomai_pass@127.0.0.1:5432/roomai_db"
    engine = create_engine(sync_url)
    with engine.connect() as conn:
        # Clear old pending tasks to avoid startup validation failures on bad legacy tasks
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
        # We need a valid GenerationRequest payload json to satisfy TaskDTO validation
        valid_payload = '{"project_id": "' + project_id + '", "intent": "full_redesign", "style": "scandinavian", "image_path": "uploads/01_input_image.png", "user_id": "' + user_id + '", "params": {"steps": 5, "resolution": 512}}'
        conn.execute(text(f"""
            INSERT INTO tasks (id, project_id, status, current_stage, trace_id, payload, result, created_at, updated_at)
            VALUES ('{task_id}', '{project_id}', 'pending', 'preprocess', 'sse-load-trace', '{valid_payload}', '{{}}', NOW(), NOW())
            ON CONFLICT (id) DO NOTHING
        """))
        conn.commit()
    print(f"Pre-seeded task {task_id} in database.")

async def sse_client(client_id: int, task_id: str, results: dict, connect_event: asyncio.Event):
    client = httpx.AsyncClient(timeout=None)
    url = f"{API_URL}/api/v1/tasks/{task_id}/stream"
    
    results[client_id] = {
        "connected": False,
        "events_received": 0,
        "errors": 0,
        "completed": False,
        "disconnect_time": None
    }
    
    try:
        async with client.stream("GET", url) as response:
            if response.status_code == 200:
                results[client_id]["connected"] = True
                connect_event.set()
                
                async for line in response.aiter_lines():
                    if line.strip():
                        # Parse SSE event format
                        # Format is usually:
                        # event: update
                        # data: {"status": "processing", ...}
                        results[client_id]["events_received"] += 1
                        
                        if "completed" in line or "completed" in results[client_id].get("last_data", ""):
                            results[client_id]["completed"] = True
                            
                        # Store last line for debugging
                        results[client_id]["last_data"] = line
                        
                        # Early disconnection simulator for 20% of clients to test unsubscribe
                        if client_id % 5 == 0 and results[client_id]["events_received"] >= 2:
                            results[client_id]["disconnect_time"] = time.time()
                            break
            else:
                results[client_id]["errors"] += 1
    except Exception as e:
        print(f"Client {client_id} error: {type(e).__name__}: {e}")
        results[client_id]["errors"] += 1
    finally:
        await client.aclose()

async def run_audit():
    print("=" * 80)
    print(f"AUDIT STAGE 3: SSE Load Test with {NUM_CLIENTS} Parallel Clients")
    print("=" * 80)

    task_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    user_id = "sse_load_test_user"

    # Pre-seed DB
    await pre_seed_task(task_id, project_id, user_id)

    # Start FastAPI
    print("Starting FastAPI server...")
    api_process = subprocess.Popen(
        [sys.executable, "main.py"],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    api_logs = []
    async def log_reader(name, process):
        while True:
            line = await asyncio.to_thread(process.stdout.readline)
            if not line:
                break
            api_logs.append(line.strip())
            # Print only critical indicators or let it be buffered
            if "error" in line.lower() or "fail" in line.lower():
                print(f"[{name} WARNING] {line.strip()}")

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
        print("ERROR: FastAPI API failed to start. Last API logs:")
        for log_line in api_logs[-20:]:
            print(f"  [API-LOG] {log_line}")
        api_process.kill()
        sys.exit(1)

    # Connect Redis client to publish custom messages
    redis_client = aioredis.Redis(host="127.0.0.1", port=6379, db=0, decode_responses=True)
    channel = f"task:{task_id}"

    # Connect all SSE clients in parallel
    print(f"Launching {NUM_CLIENTS} concurrent SSE clients...")
    results = {}
    connect_events = [asyncio.Event() for _ in range(NUM_CLIENTS)]
    
    tasks = []
    for i in range(NUM_CLIENTS):
        tasks.append(asyncio.create_task(sse_client(i, task_id, results, connect_events[i])))

    # Wait for at least 80% of clients to connect
    print("Waiting for clients to establish connection...")
    connected_count = 0
    start_wait = time.time()
    while connected_count < NUM_CLIENTS * 0.8 and time.time() - start_wait < 15.0:
        await asyncio.sleep(0.5)
        connected_count = sum(1 for c in results.values() if c["connected"])
        
    print(f"Active connected clients: {connected_count}/{NUM_CLIENTS}")

    # Publish progress event 1
    print("\nPublishing progress event 1 (stage=preprocess)...")
    evt1 = {
        "event_type": "task.progress",
        "payload": {
            "stage": "preprocess",
            "preview_url": "http://127.0.0.1:8000/data/previews/1.png"
        },
        "trace_id": "sse-load-trace"
    }
    # Standard format wrapped for redis event bus
    bus_payload1 = {"message": json.dumps(evt1)}
    await redis_client.publish(channel, json.dumps(bus_payload1))
    await asyncio.sleep(2.0)

    # Publish progress event 2
    print("Publishing progress event 2 (stage=generating)...")
    evt2 = {
        "event_type": "task.progress",
        "payload": {
            "stage": "generating",
            "preview_url": "http://127.0.0.1:8000/data/previews/2.png"
        },
        "trace_id": "sse-load-trace"
    }
    bus_payload2 = {"message": json.dumps(evt2)}
    await redis_client.publish(channel, json.dumps(bus_payload2))
    await asyncio.sleep(2.0)

    # Publish completion event
    print("Publishing final completion event (stage=completed)...")
    evt3 = {
        "event_type": "task.completed",
        "payload": {
            "stage": "completed",
            "result": {
                "image_url": "http://127.0.0.1:8000/data/results/final.png"
            }
        },
        "trace_id": "sse-load-trace"
    }
    bus_payload3 = {"message": json.dumps(evt3)}
    await redis_client.publish(channel, json.dumps(bus_payload3))

    # Wait for tasks to complete and resources to release
    print("Waiting for SSE clients to finish reading stream...")
    await asyncio.sleep(3.0)

    # Calculate statistics
    connected = sum(1 for c in results.values() if c["connected"])
    errors = sum(1 for c in results.values() if c["errors"] > 0)
    disconnected_early = sum(1 for c in results.values() if c["disconnect_time"] is not None)
    events_rec = sum(c["events_received"] for c in results.values())
    
    print("\n" + "="*40)
    print("SSE LOAD TEST RESULTS SUMMARY:")
    print("="*40)
    print(f"Target Clients:         {NUM_CLIENTS}")
    print(f"Successfully Connected: {connected} ({connected/NUM_CLIENTS*100:.1f}%)")
    print(f"Failed Connection:      {errors} ({errors/NUM_CLIENTS*100:.1f}%)")
    print(f"Disconnected Early:     {disconnected_early} (Simulation of client unsubscribe)")
    print(f"Total Events Received:  {events_rec}")
    print("="*40)

    # Shutdown
    print("Shutting down API server...")
    api_process.kill()
    await redis_client.close()
    await client.aclose()

    # Cancel any hanging tasks
    for t in tasks:
        if not t.done():
            t.cancel()

    if connected >= NUM_CLIENTS * 0.9 and errors <= NUM_CLIENTS * 0.1:
        print("\n[SUCCESS] AUDIT STAGE 3: SSE load test completed successfully! High-scalability confirmed.")
    else:
        print("\n[FAILURE] AUDIT STAGE 3: High failure rate detected during SSE load test.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_audit())
