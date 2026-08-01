import sqlite3

# Connect to n8n database
conn = sqlite3.connect('C:/Users/User/.n8n/database.sqlite')
cursor = conn.cursor()

# Get all tables
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = cursor.fetchall()
print("Tables:", [t[0] for t in tables])

# Count workflows
try:
    cursor.execute("SELECT COUNT(*) FROM workflow_entity")
    count = cursor.fetchone()[0]
    print(f"Workflows: {count}")
except:
    print("workflow_entity table not found")

# Check for API keys
try:
    cursor.execute("SELECT name FROM sqlite_master WHERE name LIKE '%api%' OR name LIKE '%key%'")
    api_tables = cursor.fetchall()
    print("API-related tables:", [t[0] for t in api_tables])
except:
    pass

conn.close()
