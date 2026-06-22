import sqlite3
conn = sqlite3.connect('roomai.db')
print("rustore_purchases schema:")
print(conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='rustore_purchases'").fetchone()[0])
print("user_subscriptions schema:")
print(conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='user_subscriptions'").fetchone()[0])
conn.close()
