import asyncio
import httpx
import uuid
import sys

API_BASE = "http://localhost:8000/api/v1"

async def test_double_click_billing():
    """Simulates 10 rapid parallel requests from a user with 1 credit."""
    user_id = f"race_test_{uuid.uuid4().hex[:8]}"
    print(f"--- Testing Double-Click Billing (User: {user_id}) ---")

    # 1. Initialize user with 1 credit via admin API
    admin_token = "ROOMAI_PROD_ADMIN_2026"
    headers = {"X-Admin-Token": admin_token, "admin-id": "system_test"}

    async with httpx.AsyncClient() as client:
        # Create user profile first (via status which creates if missing)
        await client.get(f"{API_BASE}/mobile/billing/status?user_id={user_id}")
        # Reset to 1 credit
        await client.post(f"{API_BASE}/admin/users/{user_id}/adjust-credits",
                          json={"amount": -2, "reason": "test setup"}, # Assuming they had 3 free
                          headers=headers)

        status = await client.get(f"{API_BASE}/mobile/billing/status?user_id={user_id}")
        print(f"Initial balance: {status.json()['free_generations_left']} credits.")

        # 2. Parallel Requests
        task_payload = {
            "project_id": str(uuid.uuid4()),
            "user_id": user_id,
            "prompt": "Race test",
            "image_path": "test_assets/input.jpg",
            "variants_count": 1
        }

        requests = [client.post(f"{API_BASE}/tasks/", json=task_payload) for _ in range(10)]
        responses = await asyncio.gather(*requests)

        success = [r for r in responses if r.status_code == 200]
        rejected = [r for r in responses if r.status_code == 402]

        print(f"Results: {len(success)} Successes, {len(rejected)} Rejected (402).")

        if len(success) == 1:
            print("RESULT: PASS - Atomic billing prevented double spend.")
        else:
            print(f"RESULT: FAIL - Found {len(success)} successes!")

async def test_redis_failure_during_creation():
    """This test requires manual Redis intervention or a mock proxy."""
    print("--- Redis Failure Test Instructions ---")
    print("1. Start RoomAI with Redis running.")
    print("2. Run: docker-compose stop redis")
    print("3. Try to create a task.")
    print("4. EXPECTED: Transaction commits Task to DB, but Enqueue fails gracefully.")
    print("5. Check 'outbox_events' table. It should have status 'pending'.")

if __name__ == "__main__":
    asyncio.run(test_double_click_billing())
