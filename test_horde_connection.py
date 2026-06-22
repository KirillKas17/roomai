"""
Быстрый тест AI Horde провайдера — проверяет подключение и статус аккаунта.
Запуск: python test_horde_connection.py
"""
import asyncio
import sys
import os

sys.path.insert(0, r"C:\Users\1\Desktop\roomai")

# Загрузка .env
from dotenv import load_dotenv
load_dotenv(r"C:\Users\1\Desktop\roomai\.env")

import httpx

API_KEY = os.getenv("AI_HORDE_API_KEY", "0000000000")
HEADERS = {
    "apikey": API_KEY,
    "Client-Agent": "roomai:2.0:antigravity"
}

async def test_status():
    print(f"\n=== AI Horde Connection Test ===")
    print(f"API Key: {API_KEY[:8]}...")

    # 1. Проверка аккаунта
    async with httpx.AsyncClient(trust_env=False, timeout=10.0) as client:
        res = await client.get("https://aihorde.net/api/v2/find_user", headers=HEADERS)
    if res.status_code == 200:
        data = res.json()
        print(f"\n[ACCOUNT STATUS]")
        print(f"  Username: {data.get('username', 'anonymous')}")
        print(f"  Kudos:    {data.get('kudos', 0):.0f}")
        print(f"  Trusted:  {data.get('trusted', False)}")
    else:
        print(f"[ACCOUNT ERROR] HTTP {res.status_code}: {res.text[:100]}")

    # 2. Список активных воркеров Juggernaut XL
    async with httpx.AsyncClient(trust_env=False, timeout=10.0) as client:
        res = await client.get("https://aihorde.net/api/v2/workers", headers=HEADERS)
    if res.status_code == 200:
        workers = res.json()
        jxl_workers = [w for w in workers if w.get("online") and any("Juggernaut" in m for m in w.get("models", []))]
        print(f"\n[WORKERS] Juggernaut XL online workers: {len(jxl_workers)}")
        if jxl_workers:
            w = jxl_workers[0]
            print(f"  Example worker: {w.get('name')}, requests_fulfilled={w.get('requests_fulfilled', 0)}")
    else:
        print(f"[WORKERS ERROR] HTTP {res.status_code}")

    # 3. Проверка очереди
    async with httpx.AsyncClient(trust_env=False, timeout=10.0) as client:
        res = await client.get("https://aihorde.net/api/v2/status/performance", headers=HEADERS)
    if res.status_code == 200:
        perf = res.json()
        print(f"\n[HORDE PERFORMANCE]")
        print(f"  Queued requests:    {perf.get('queued_requests', 0)}")
        print(f"  Worker count:       {perf.get('worker_count', 0)}")
        print(f"  Past minute images: {perf.get('past_minute_megapixelsteps', 0):.1f} MPixelsteps")
        print(f"  Avg wait time:      {perf.get('queued_megapixelsteps', 0):.1f} MPixelsteps queued")
    else:
        print(f"[PERFORMANCE ERROR] HTTP {res.status_code}")

    print("\n[OK] Connection test complete.")


if __name__ == "__main__":
    asyncio.run(test_status())
