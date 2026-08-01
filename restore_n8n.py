import os
import shutil
import subprocess
from pathlib import Path

print("=" * 60)
print("RESTORING N8N ON PORT 5680")
print("=" * 60)

# Папка для восстановления
restore_dir = Path("restore-test")
restore_n8n_dir = restore_dir / ".n8n"

# Создаём структуру папок
print("1. Creating restore directory structure...")
restore_n8n_dir.mkdir(parents=True, exist_ok=True)

# Копируем базу данных
print("2. Copying n8n database...")
src_db = "backup/full_2026-08-01_2155/n8n_database.sqlite"
dst_db = restore_n8n_dir / "database.sqlite"
shutil.copy2(src_db, str(dst_db))
print(f"   OK: {dst_db}")

# Копируем конфигурацию (ключ шифрования)
print("3. Copying encryption key...")
src_config = "backup/full_2026-08-01_2155/n8n_config"
dst_config = restore_n8n_dir / "config"
shutil.copy2(src_config, str(dst_config))
print(f"   OK: {dst_config}")

print("=" * 60)
print("RESTORE PREPARATION COMPLETED")
print("=" * 60)
print()
print("To start restored n8n on port 5680, run:")
print()
print("  N8N_USER_FOLDER=C:\\Users\\User\\Documents\\BIZNES\\N8N\\lesson-10-rag\\Backup\\restore-test N8N_PORT=5680 npx n8n")
print()
print("Then open in browser: http://localhost:5680")
print()
