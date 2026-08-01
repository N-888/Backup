import sqlite3
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

# Создаём папку для полного бэкапа
timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
backup_dir = Path(f"backup/full_{timestamp}")
backup_dir.mkdir(parents=True, exist_ok=True)

print(f"Creating full backup: {backup_dir}")
print("=" * 60)

# 1. Копируем базу n8n
print("1. Copying n8n database...")
src_db = "C:/Users/User/.n8n/database.sqlite"
dst_db = backup_dir / "n8n_database.sqlite"
shutil.copy2(src_db, str(dst_db))
print(f"   OK: {dst_db.stat().st_size / 1024:.1f} KB")

# 2. Копируем конфигурацию (ключ шифрования)
print("2. Copying config (encryption key)...")
src_config = "C:/Users/User/.n8n/config"
dst_config = backup_dir / "n8n_config"
shutil.copy2(src_config, str(dst_config))
print(f"   OK: {dst_config}")

# 3. Экспортируем все workflow в JSON
print("3. Exporting workflows to JSON...")
conn = sqlite3.connect(str(dst_db))
cursor = conn.cursor()

# Получаем все workflow
cursor.execute("SELECT id, name, active, nodes, connections, settings FROM workflow_entity")
workflows = cursor.fetchall()

json_workflows = []
for wf in workflows:
    wf_id, name, active, nodes_json, connections_json, settings_json = wf
    
    # Парсим JSON
    try:
        nodes = json.loads(nodes_json) if nodes_json else []
    except:
        nodes = []
    
    try:
        connections = json.loads(connections_json) if connections_json else {}
    except:
        connections = {}
    
    try:
        settings = json.loads(settings_json) if settings_json else {}
    except:
        settings = {}
    
    wf_data = {
        "id": wf_id,
        "name": name,
        "active": active,
        "nodes": nodes,
        "connections": connections,
        "settings": settings
    }
    json_workflows.append(wf_data)
    
    # Сохраняем каждый workflow отдельно
    wf_filename = backup_dir / f"workflow_{wf_id}_{name.replace(' ', '_')}.json"
    with open(wf_filename, "w", encoding="utf-8") as f:
        json.dump(wf_data, f, indent=2, ensure_ascii=False)
    print(f"   OK: {name} (ID: {wf_id})")

# Сохраняем все workflow в один файл
all_workflows_file = backup_dir / "all_workflows.json"
with open(all_workflows_file, "w", encoding="utf-8") as f:
    json.dump(json_workflows, f, indent=2, ensure_ascii=False)
print(f"   Total workflows: {len(json_workflows)}")

conn.close()

# 4. Создаём файл описания бэкапа
print("4. Creating backup description...")
description = {
    "backup_date": datetime.now().isoformat(),
    "backup_type": "full",
    "components": {
        "n8n_database": "n8n_database.sqlite",
        "encryption_key": "n8n_config",
        "workflows_json": [f"workflow_{wf['id']}_{wf['name'].replace(' ', '_')}.json" for wf in json_workflows],
        "all_workflows": "all_workflows.json"
    },
    "workflow_count": len(json_workflows),
    "n8n_version": "unknown",
    "restore_instructions": "See README.md"
}

desc_file = backup_dir / "backup_info.json"
with open(desc_file, "w", encoding="utf-8") as f:
    json.dump(description, f, indent=2, ensure_ascii=False)

print("=" * 60)
print(f"FULL BACKUP COMPLETED: {backup_dir}")
print(f"Components:")
print(f"  - n8n database: {dst_db.name}")
print(f"  - encryption key: {dst_config.name}")
print(f"  - workflows: {len(json_workflows)}")
print(f"  - backup info: {desc_file.name}")
