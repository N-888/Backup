# -*- coding: utf-8 -*-
"""
n8n Backup Manager — Автоматизация резервного копирования n8n.

Главный файл запуска приложения. Предоставляет интерфейс командной строки
для выполнения операций бэкапа и восстановления.

Использование:
    python main.py backup       — Создать полный бэкап
    python main.py restore      — Восстановить из последнего бэкапа
    python main.py list         — Показать список бэкапов
    python main.py export       — Экспортировать все сценарии в JSON
    python main.py verify       — Проверить последний бэкап

Перед запуском убедитесь:
1. n8n запущен (для экспорта через API)
2. Установлены зависимости: pip install -r requirements.txt
3. Настроен .env файл (если нужно)
"""

import sys
import os
from datetime import datetime
from pathlib import Path

# Добавляем корневую папку проекта в путь поиска модулей
# Это нужно, чтобы Python мог найти пакет src
sys.path.insert(0, str(Path(__file__).parent))

from src.logger import setup_logger, get_logger
from src.backup_manager import BackupManager


# ===================== НАСТРОЙКА =====================

# Папка для хранения резервных копий
BACKUP_DIR = "backup"

# Адрес запущенного n8n (по умолчанию localhost:5678)
N8N_URL = os.getenv("N8N_URL", "http://localhost:5678")

# Путь к папке .n8n (если нестандартный)
# По умолчанию: ~/.n8n в домашней директории
N8N_DATA_DIR = os.getenv("N8N_DATA_DIR")

# Путь к папке-обязке NocoDB (если используется)
NOCODB_APP_DIR = os.getenv("NOCODB_APP_DIR")

# API ключ n8n (если авторизация включена)
N8N_API_KEY = os.getenv("N8N_API_KEY")

# Порт для восстановленного n8n (чтобы не конфликтовать с рабочим)
RESTORE_PORT = int(os.getenv("RESTORE_PORT", "5679"))


def print_banner():
    """Выводит приветственное сообщение при запуске."""
    banner = """
+============================================================+
|           n8n Backup Manager v1.0                           |
|     Avtomatizatsiya rezervnogo kopirovaniya n8n             |
+============================================================+
    """
    print(banner)


def print_help():
    """Выводит справку по доступным командам."""
    help_text = """
Dostupnye komandy:

  backup   -- Sozdat polnuyu rezervnuyu kopiyu n8n
             (stsenarii + baza dannykh + konfiguratsiya + NocoDB)

  restore  -- Vosstanovit n8n iz posledney rezervnoy kopii
             (zapushchayet na otdelnom portu)

  list     -- Pokazat spisok vsekh imeyushchikhsya rezervnykh kopiy

  export   -- Eksportirovat vse stsenarii n8n v JSON-fayly

  verify     Proverit tselostnost posledney rezervnoy kopii

  help     -- Pokazat etu spravku

Ispolzovanie:
  python main.py <komanda>

Primery:
  python main.py backup
  python main.py list
  python main.py restore

Nastroyka (cherez peremennyye okruzheniya ili .env):
  N8N_URL        -- Adres n8n (po umolchaniyu: http://localhost:5678)
  N8N_DATA_DIR   -- Put k papke .n8n (po umolchaniyu: ~/.n8n)
  N8N_API_KEY    -- API klyuch n8n (optsionalno)
  NOCODB_APP_DIR -- Put k papke NocoDB (optsionalno)
    """
    print(help_text)


def cmd_backup(logger):
    """
    Выполняет команду создания полного бэкапа.

    Создаёт:
    - JSON-файлы всех сценариев
    - Копию базы n8n (database.sqlite)
    - Копию конфигурации (config)
    - Копию переменных окружения (.env)
    - Копию базы NocoDB (если используется)
    """
    logger.info("Запуск команды: backup")

    # Создаём менеджер бэкапов с текущими настройками
    manager = BackupManager(
        n8n_url=N8N_URL,
        backup_dir=BACKUP_DIR,
        n8n_data_dir=N8N_DATA_DIR,
        nocodb_app_dir=NOCODB_APP_DIR,
        api_key=N8N_API_KEY
    )

    # Запускаем полное резервное копирование
    results = manager.create_full_backup()

    # Генерируем и выводим отчёт
    report = manager.generate_report(results)
    print(report)

    # Проверяем, были ли ошибки
    if results.get("errors"):
        logger.warning(f"При бэкапе возникли ошибки: {len(results['errors'])}")
        return 1
    else:
        logger.info("Бэкап выполнен успешно!")
        return 0


def cmd_restore(logger):
    """
    Выполняет команду восстановления из бэкапа.

    Восстанавливает n8n в папку restore-test/
    и запускает на отдельном порту (по умолчанию 5679).
    """
    logger.info("Запуск команды: restore")

    manager = BackupManager(
        n8n_url=N8N_URL,
        backup_dir=BACKUP_DIR,
        n8n_data_dir=N8N_DATA_DIR,
        nocodb_app_dir=NOCODB_APP_DIR,
        api_key=N8N_API_KEY
    )

    # Находим последний бэкап по дате
    backup_dir = Path(BACKUP_DIR)
    if not backup_dir.exists():
        logger.error(f"Papka bekapov ne naidena: {BACKUP_DIR}")
        print("OSHIBKA: Papka bekapov ne naidena. Snachala vypolnite: python main.py backup")
        return 1

    # Ищем самую новую папку с бэкапом
    backups = sorted([d for d in backup_dir.iterdir() if d.is_dir()])
    if not backups:
        logger.error("Rezervnye kopii ne naideny")
        print("OSHIBKA: Rezervnye kopii ne naideny. Snachala vypolnite: python main.py backup")
        return 1

    latest_backup = backups[-1]
    logger.info(f"Восстанавливаем из бэкапа: {latest_backup.name}")

    # Запускаем восстановление
    results = manager.restore_from_backup(
        latest_backup.name,
        restore_port=RESTORE_PORT
    )

    # Выводим результат
    if results.get("start_command"):
        print("\n" + "=" * 60)
        print("VOSSTANOVLENIYE ZAVERSHENO!")
        print("=" * 60)
        print(f"\nDlya zapuska vosstanovlennogo n8n vypolnite:")
        print(f"\n  {results['start_command']}")
        print(f"\nZatem otkroyte v brauzere: http://localhost:{RESTORE_PORT}")
        print("=" * 60)

    if results.get("errors"):
        for err in results["errors"]:
            print(f"OSHIBKA: {err}")
        return 1

    return 0


def cmd_list(logger):
    """
    Показывает список всех имеющихся резервных копий.
    """
    logger.info("Запуск команды: list")

    manager = BackupManager(
        backup_dir=BACKUP_DIR
    )

    backups = manager.list_backups()

    if not backups:
        print("\nRezervnye kopii ne naideny.")
        print("Dlya sozdaniya bekapa vypolnite: python main.py backup\n")
        return 0

    # Красиво выводим таблицу бэкапов
    print("\n" + "=" * 60)
    print("DOSTUPNYE REZERVNYE KOPii")
    print("=" * 60)
    print(f"{'Nazvanie':<25} {'Failov':<10} {'Razmer':<10}")
    print("-" * 60)

    for backup in backups:
        print(
            f"{backup['name']:<25} "
            f"{backup['file_count']:<10} "
            f"{backup['size_mb']:<10} MB"
        )

    print("=" * 60)
    print(f"Vsego bekapov: {len(backups)}")
    print(f"Papka khraneniya: {BACKUP_DIR}/")
    print("=" * 60)

    return 0


def cmd_export(logger):
    """
    Экспортирует все сценарии n8n в JSON-файлы.
    """
    logger.info("Запуск команды: export")

    from src.workflow_exporter import WorkflowExporter

    exporter = WorkflowExporter(N8N_URL)

    # Создаём папку для экспорта
    export_dir = Path(BACKUP_DIR) / "json_export"
    export_dir.mkdir(parents=True, exist_ok=True)

    print(f"\nEksport vsekh stsenariyev iz {N8N_URL}...")
    print(f"Papka dlya sokhraneniya: {export_dir}\n")

    success, msg = exporter.export_all_workflows(
        str(export_dir),
        separate=True,
        api_key=N8N_API_KEY
    )

    if success:
        print(f"USPEKH: {msg}")
        logger.info(f"Eksport zavershon: {msg}")
    else:
        print(f"OSHIBKA: {msg}")
        logger.error(f"Eksport ne udalsya: {msg}")
        return 1

    return 0


def cmd_verify(logger):
    """
    Проверяет целостность последней резервной копии.
    """
    logger.info("Запуск команды: verify")

    from src.db_handler import DatabaseHandler

    db_handler = DatabaseHandler()
    backup_dir = Path(BACKUP_DIR)

    if not backup_dir.exists():
        print("OSHIBKA: Papka bekapov ne naidena")
        return 1

    # Находим последний бэкап
    backups = sorted([d for d in backup_dir.iterdir() if d.is_dir()])
    if not backups:
        print("OSHIBKA: Rezervnye kopii ne naideny")
        return 1

    latest = backups[-1]
    print(f"\nПроверяем бэкап: {latest.name}")
    print("=" * 50)

    # Ищем файл базы n8n в бэкапе
    n8n_dbs = list(latest.glob("n8n_db_*.sqlite"))
    if n8n_dbs:
        print(f"\nBaza n8n: {n8n_dbs[0].name}")
        success, count = db_handler.count_workflows(str(n8n_dbs[0]))
        if success:
            print(f"  Kolichestvo workflow: {count}")
        else:
            print("  OSHIBKA: Ne udalos podschitat workflow")

    # Ищем файл базы NocoDB
    nocodb_dbs = list(latest.glob("nocodb_*.sqlite"))
    if nocodb_dbs:
        print(f"\nBaza NocoDB: {nocodb_dbs[0].name}")
        success, tables = db_handler.check_nocodb_tables(str(nocodb_dbs[0]))
        if success:
            print(f"  Kolichestvo tablits: {len(tables)}")
        else:
            print("  OSHIBKA: Ne udalos prochitat tablitsy")
    else:
        print("\nBaza NocoDB: ne naydena v bekae")

    # Проверяем наличие конфигурационных файлов
    print("\nKonfiguratsionnye fayly:")
    config_files = list(latest.glob("config*"))
    env_files = list(latest.glob("env*"))
    print(f"  config: {'nayden' if config_files else 'NE NAYDEN'}")
    print(f"  .env: {'nayden' if env_files else 'NE NAYDEN'}")

    # Проверяем JSON-экспорт
    json_files = list(latest.glob("*.json"))
    print(f"\nJSON-fayly: {len(json_files)}")

    print("\n" + "=" * 50)
    print("PROVERKA ZAVERSHENA")
    print("=" * 50)

    return 0


def main():
    """
    Главная функция — точка входа в приложение.

    Обрабатывает аргументы командной строки и вызывает
    соответствующую команду.
    """
    # Настраиваем логирование
    setup_logger(log_dir="logs", log_level="INFO")
    logger = get_logger("n8n_backup")

    # Выводим баннер
    print_banner()

    # Проверяем аргументы командной строки
    if len(sys.argv) < 2:
        print_help()
        return 0

    command = sys.argv[1].lower()

    # Словарь доступных команд
    commands = {
        "backup": cmd_backup,
        "restore": cmd_restore,
        "list": cmd_list,
        "export": cmd_export,
        "verify": cmd_verify,
        "help": lambda _: print_help() or 0
    }

    # Проверяем existence команды
    if command not in commands:
        print(f"Neizvestnaya komanda: {command}")
        print_help()
        return 1

    # Запускаем команду
    logger.info(f"Vypolnyayem komandu: {command}")
    try:
        return commands[command](logger)
    except KeyboardInterrupt:
        print("\n\nOperatsiya prervana polzovatelem.")
        logger.info("Operatsiya prervana polzovatelem (Ctrl+C)")
        return 130
    except Exception as e:
        print(f"\nKRITICHESKAYA OSHIBKA: {e}")
        logger.critical(f"Nepredvidennaya oshibka: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    # Запускаем главное меню при прямом вызове скрипта
    sys.exit(main())
