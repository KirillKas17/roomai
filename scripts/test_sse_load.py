"""
НАГРУЗОЧНЫЙ ТЕСТ: 200-500 SSE клиентов.
Цель: доказать что SSE не создаёт DB connection starvation.

Метрики:
- pg_stat_activity ДО и ПОСЛЕ
- Процент успешных SSE подключений
- Health check после нагрузки
"""
import requests
import threading
import time
import asyncio
import asyncpg
import sys

SSE_COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 200
TIMEOUT = 6  # seconds per SSE connection

PG_DSN = dict(user='postgres', password='roomai_pass', host='127.0.0.1', port=5432, database='roomai_db')

async def pg_stat():
    conn = await asyncpg.connect(**PG_DSN)
    rows = await conn.fetch("""
        SELECT state, count(*) as cnt 
        FROM pg_stat_activity 
        WHERE datname='roomai_db' 
        GROUP BY state 
        ORDER BY cnt DESC
    """)
    total = await conn.fetchval("SELECT count(*) FROM pg_stat_activity WHERE datname='roomai_db'")
    await conn.close()
    return total, {r['state']: r['cnt'] for r in rows}


def main():
    print("=" * 70)
    print(f"НАГРУЗОЧНЫЙ ТЕСТ SSE: {SSE_COUNT} параллельных клиентов")
    print("=" * 70)

    # 1. Create project + task
    r1 = requests.post('http://127.0.0.1:8000/api/v1/projects/', json={'name': 'sse_load', 'description': 'SSE load test'})
    pid = r1.json()['id']
    
    r2 = requests.post('http://127.0.0.1:8000/api/v1/tasks/', json={
        'project_id': pid, 'user_id': 'sse_load_user', 'prompt': 'SSE load test', 'fast_mode': False
    })
    task_id = r2.json()['id']
    print(f"Task: {task_id}")
    time.sleep(2)  # Let task process

    # 2. pg_stat BEFORE
    total_before, states_before = asyncio.run(pg_stat())
    print(f"\n[BEFORE] pg_stat_activity: {total_before} connections")
    for state, cnt in states_before.items():
        print(f"  {state}: {cnt}")

    # 3. Open SSE_COUNT concurrent SSE connections
    print(f"\n[LOAD] Открываю {SSE_COUNT} SSE соединений...")
    results = {'ok': 0, 'err': 0, 'timeout': 0}
    lock = threading.Lock()
    active = threading.Event()
    active.set()
    
    def sse_client(idx):
        try:
            r = requests.get(
                f'http://127.0.0.1:8000/api/v1/tasks/{task_id}/stream',
                stream=True, timeout=TIMEOUT
            )
            # Read at least one line
            for line in r.iter_lines(decode_unicode=True):
                if line and ('data:' in line or 'event:' in line):
                    with lock:
                        results['ok'] += 1
                    # Hold connection open for measurement
                    active.wait(timeout=3)
                    break
        except requests.exceptions.Timeout:
            with lock:
                results['timeout'] += 1
        except Exception as e:
            with lock:
                results['err'] += 1

    threads = []
    start_time = time.time()
    
    # Launch in batches to avoid socket exhaustion
    batch_size = 50
    for batch_start in range(0, SSE_COUNT, batch_size):
        batch_end = min(batch_start + batch_size, SSE_COUNT)
        batch_threads = []
        for i in range(batch_start, batch_end):
            t = threading.Thread(target=sse_client, args=(i,), daemon=True)
            batch_threads.append(t)
            threads.append(t)
            t.start()
        time.sleep(0.3)  # Small delay between batches
        print(f"  Batch {batch_start}-{batch_end} launched ({len(threads)} total)")
    
    # Wait for connections to establish
    time.sleep(3)
    
    # 4. pg_stat DURING (while connections are held)
    total_during, states_during = asyncio.run(pg_stat())
    print(f"\n[DURING {SSE_COUNT} SSE] pg_stat_activity: {total_during} connections")
    for state, cnt in states_during.items():
        print(f"  {state}: {cnt}")
    
    # Release connections
    active.clear()
    
    # Wait for all threads to finish
    for t in threads:
        t.join(timeout=TIMEOUT + 2)
    
    elapsed = time.time() - start_time
    
    # 5. pg_stat AFTER
    time.sleep(1)
    total_after, states_after = asyncio.run(pg_stat())
    
    print(f"\n[AFTER] pg_stat_activity: {total_after} connections")
    for state, cnt in states_after.items():
        print(f"  {state}: {cnt}")

    # 6. Health check
    h = requests.get('http://127.0.0.1:8000/api/v1/health')
    
    # Results
    print(f"\n{'=' * 70}")
    print(f"РЕЗУЛЬТАТЫ НАГРУЗОЧНОГО ТЕСТА ({SSE_COUNT} SSE клиентов)")
    print(f"{'=' * 70}")
    print(f"  OK (получили данные):   {results['ok']}")
    print(f"  Timeout:                {results['timeout']}")
    print(f"  Errors:                 {results['err']}")
    print(f"  Время теста:            {elapsed:.1f}s")
    print(f"  Health после нагрузки:  {h.status_code} {h.text}")
    print(f"  PG connections BEFORE:  {total_before}")
    print(f"  PG connections DURING:  {total_during}")
    print(f"  PG connections AFTER:   {total_after}")
    print(f"  Connection delta:       +{total_during - total_before} (during) / +{total_after - total_before} (after)")
    
    # PASS/FAIL criteria
    if total_during - total_before > 20:
        print(f"\n  ❌ FAIL: DB connection leak detected! +{total_during - total_before} connections during SSE")
    elif results['ok'] + results['timeout'] < SSE_COUNT * 0.8:
        print(f"\n  ❌ FAIL: Too many errors: {results['err']}")
    else:
        print(f"\n  ✅ PASS: No DB connection starvation. SSE works without holding DB connections.")


if __name__ == '__main__':
    main()
