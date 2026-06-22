import requests, time

# Create project
r1 = requests.post('http://127.0.0.1:8000/api/v1/projects/', json={'name':'pg_test','description':'PG test'})
pid = r1.json()['id']
print(f'PROJECT: {pid}')

# Create task
r2 = requests.post('http://127.0.0.1:8000/api/v1/tasks/', json={
    'project_id': pid, 'user_id': 'pg_user_1', 'prompt': 'Test on PG', 'fast_mode': False
})
print(f'TASK: status={r2.status_code}')
if r2.status_code == 200:
    data = r2.json()
    task_id = data['id']
    print(f'TASK_ID: {task_id}')
    print(f'STATUS: {data["status"]}')
else:
    print(f'ERROR: {r2.text[:300]}')

# Wait for outbox processing  
time.sleep(2)

# Check PG tables directly
import asyncio, asyncpg

async def check():
    conn = await asyncpg.connect(
        user='postgres', password='roomai_pass',
        host='127.0.0.1', port=5432, database='roomai_db'
    )
    
    # Tasks
    tasks = await conn.fetch('SELECT id, status, trace_id FROM tasks ORDER BY created_at DESC LIMIT 5')
    print('\n=== tasks (PostgreSQL) ===')
    for t in tasks:
        print(f"  id={t['id']} status={t['status']} trace={t['trace_id']}")
    
    # Outbox
    outbox = await conn.fetch('SELECT id, event_type, status, retry_count, processed_at FROM outbox_events ORDER BY created_at DESC LIMIT 5')
    print('\n=== outbox_events (PostgreSQL) ===')
    for o in outbox:
        print(f"  id={o['id']} type={o['event_type']} status={o['status']} retry={o['retry_count']} processed_at={o['processed_at']}")
    
    # pg_stat_activity (baseline)
    conns = await conn.fetch("SELECT count(*) as cnt FROM pg_stat_activity WHERE datname='roomai_db'")
    print(f"\n=== pg_stat_activity (baseline) ===")
    print(f"  Active connections to roomai_db: {conns[0]['cnt']}")
    
    await conn.close()

asyncio.run(check())
