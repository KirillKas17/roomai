import asyncio
import asyncpg

async def setup():
    conn = await asyncpg.connect(user='postgres', host='127.0.0.1', port=5432, database='postgres')
    
    # Set password
    await conn.execute("ALTER USER postgres PASSWORD 'roomai_pass'")
    print('Password set')
    
    # Create DB
    dbs = await conn.fetch('SELECT datname FROM pg_database')
    db_names = [d['datname'] for d in dbs]
    if 'roomai_db' not in db_names:
        await conn.execute('CREATE DATABASE roomai_db')
        print('DB roomai_db created')
    else:
        print('DB roomai_db already exists')
    
    await conn.close()

asyncio.run(setup())
