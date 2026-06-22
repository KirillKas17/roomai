import asyncio, asyncpg

async def check():
    conn = await asyncpg.connect(user='postgres', password='roomai_pass', host='127.0.0.1', port=5432, database='roomai_db')
    
    total = await conn.fetchval("SELECT count(*) FROM pg_stat_activity WHERE datname='roomai_db'")
    print(f"Total connections: {total}")
    
    rows = await conn.fetch("""
        SELECT state, wait_event_type, left(query, 80) as q, count(*) as cnt 
        FROM pg_stat_activity 
        WHERE datname='roomai_db' 
        GROUP BY state, wait_event_type, left(query, 80)
        ORDER BY cnt DESC
    """)
    for r in rows:
        print(f"  state={r['state']}  wait={r['wait_event_type']}  cnt={r['cnt']}  query={r['q']}")
    
    await conn.close()

asyncio.run(check())
