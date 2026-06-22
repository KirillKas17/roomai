import asyncio
import httpx
import time
import uuid
import random
import sys

API_BASE = "http://localhost:8000/api/v1"

async def simulate_sse_client(user_id, task_id):
    url = f"{API_BASE}/tasks/{task_id}/stream"
    headers = {"X-User-ID": user_id}

    start_time = time.time()
    events_received = 0

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream("GET", url, headers=headers) as response:
                if response.status_code != 200:
                    print(f"User {user_id}: SSE connection failed with status {response.status_code}")
                    return False

                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        events_received += 1
                        # Check if task completed/failed
                        if "completed" in line or "failed" in line:
                            break

        duration = time.time() - start_time
        print(f"User {user_id}: SSE stream finished. Received {events_received} events in {duration:.2f}s")
        return True
    except Exception as e:
        print(f"User {user_id}: SSE error: {e}")
        return False

async def run_load_test(num_clients=200):
    print(f"Starting load test with {num_clients} concurrent SSE clients...")

    # 1. Create a dummy task first to stream from
    project_id = str(uuid.uuid4())
    user_id = f"load_test_{uuid.uuid4().hex[:8]}"

    # Register user/credits if needed via internal helper or just rely on free credit

    task_payload = {
        "project_id": project_id,
        "user_id": user_id,
        "prompt": "Load test redesign",
        "image_path": "test_assets/input.jpg",
        "variants_count": 1
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{API_BASE}/tasks/", json=task_payload)
        if resp.status_code != 200:
            print(f"Failed to create task: {resp.text}")
            return
        task = resp.json()
        task_id = task["id"]
        print(f"Created task {task_id} for streaming.")

    # 2. Launch concurrent clients
    tasks = []
    for i in range(num_clients):
        tasks.append(simulate_sse_client(f"user_{i}", task_id))

    results = await asyncio.gather(*tasks)
    success_rate = sum(1 for r in results if r) / num_clients * 100
    print(f"Load test completed. Success rate: {success_rate:.1f}%")

if __name__ == "__main__":
    clients = 200
    if len(sys.argv) > 1:
        clients = int(sys.argv[1])
    asyncio.run(run_load_test(clients))
