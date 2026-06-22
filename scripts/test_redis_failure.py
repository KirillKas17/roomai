"""
ТЕСТ: Отказ Redis во время создания задачи.

Сценарий:
1. Остановить Redis (redis-server)
2. Отправить POST /tasks/ — задача ДОЛЖНА создаться (Outbox pattern)
3. Проверить: tasks row exists, outbox_events.status = 'pending' (не sent, т.к. enqueue упадёт)
4. Запустить Redis обратно
5. Подождать outbox_processor retry
6. Проверить: outbox_events.status = 'sent'
"""
import requests
import time
import subprocess
import signal
import os
import asyncio
import asyncpg
import psutil

PG_DSN = 'postgresql+asyncpg://postgres:roomai_pass@127.0.0.1:5432/roomai_db'

async def pg_query(sql):
    conn = await asyncpg.connect(
        user='postgres', password='roomai_pass',
        host='127.0.0.1', port=5432, database='roomai_db'
    )
    rows = await conn.fetch(sql)
    await conn.close()
    return rows

def stop_redis():
    """Kill redis-server process."""
    for proc in psutil.process_iter(['name', 'pid']):
        if proc.info['name'] and 'redis-server' in proc.info['name'].lower():
            print(f"  Killing Redis PID={proc.info['pid']}")
            proc.kill()
            proc.wait(timeout=5)
            return True
    return False

def start_redis():
    """Start redis-server in background."""
    proc = subprocess.Popen(
        [r'redis-win\redis-server.exe', '--port', '6379'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=r'C:\Users\1\Desktop\roomai'
    )
    time.sleep(2)
    return proc

def main():
    print("=" * 60)
    print("ТЕСТ: Отказ Redis при создании задачи")
    print("=" * 60)
    
    # 0. Baseline: create project
    r = requests.post('http://127.0.0.1:8000/api/v1/projects/', json={'name':'redis_fail_test','description':'Redis failure test'})
    pid = r.json()['id']
    print(f"\n[1] Проект создан: {pid}")
    
    # 1. Stop Redis
    print("\n[2] Останавливаю Redis...")
    stopped = stop_redis()
    print(f"  Redis остановлен: {stopped}")
    time.sleep(1)
    
    # Verify Redis is dead
    import redis
    try:
        rc = redis.Redis(host='localhost', port=6379, socket_timeout=1)
        rc.ping()
        print("  FAIL: Redis still alive!")
        return
    except Exception as e:
        print(f"  Redis подтверждённо мёртв: {type(e).__name__}")
    
    # 2. Create task while Redis is down
    print("\n[3] Создаю задачу при мёртвом Redis...")
    r2 = requests.post('http://127.0.0.1:8000/api/v1/tasks/', json={
        'project_id': pid,
        'user_id': 'redis_fail_user',
        'prompt': 'Test during Redis outage',
        'fast_mode': False
    })
    print(f"  HTTP Status: {r2.status_code}")
    
    if r2.status_code == 200:
        task_id = r2.json()['id']
        print(f"  Task ID: {task_id}")
    else:
        print(f"  Response: {r2.text[:200]}")
        task_id = None
    
    # 3. Check DB state with Redis down
    print("\n[4] Проверяю состояние БД (Redis мёртв)...")
    time.sleep(2)  # Give outbox processor time to try and fail
    
    rows = asyncio.run(pg_query(
        "SELECT id, status FROM tasks ORDER BY created_at DESC LIMIT 3"
    ))
    print("  Tasks:")
    for r in rows:
        print(f"    id={r['id']} status={r['status']}")
    
    outbox = asyncio.run(pg_query(
        "SELECT id, event_type, status, retry_count FROM outbox_events ORDER BY created_at DESC LIMIT 3"
    ))
    print("  Outbox events:")
    for o in outbox:
        print(f"    id={o['id']} type={o['event_type']} status={o['status']} retry={o['retry_count']}")
    
    # 4. Restart Redis
    print("\n[5] Перезапускаю Redis...")
    redis_proc = start_redis()
    
    # Verify Redis is alive
    try:
        rc = redis.Redis(host='localhost', port=6379, socket_timeout=1)
        print(f"  Redis PING: {rc.ping()}")
    except Exception as e:
        print(f"  Redis still dead: {e}")
        return
    
    # 5. Wait for outbox processor to retry
    print("\n[6] Ожидаю outbox_processor retry (5 секунд)...")
    time.sleep(5)
    
    # 6. Check final state
    print("\n[7] Финальное состояние после восстановления Redis:")
    outbox_final = asyncio.run(pg_query(
        "SELECT id, event_type, status, retry_count, processed_at FROM outbox_events ORDER BY created_at DESC LIMIT 3"
    ))
    print("  Outbox events:")
    for o in outbox_final:
        print(f"    id={o['id']} type={o['event_type']} status={o['status']} retry={o['retry_count']} processed_at={o['processed_at']}")
    
    tasks_final = asyncio.run(pg_query(
        "SELECT id, status FROM tasks ORDER BY created_at DESC LIMIT 3"
    ))
    print("  Tasks:")
    for t in tasks_final:
        print(f"    id={t['id']} status={t['status']}")
    
    print("\n" + "=" * 60)
    print("ТЕСТ ЗАВЕРШЁН")
    print("=" * 60)

if __name__ == '__main__':
    main()
