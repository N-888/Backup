# -*- coding: utf-8 -*-
"""
Главный менеджер бэкапов n8n — координирует все операции.

Формула полного резервного копирования:
✅ JSON-сценарий + база n8n + база NocoDB

Только все три части вместе позволяют полностью восстановить систему.

Этот модуль объединяет:
- Экспорт сценариев в JSON
- Копирование базы n8n (database.sqlite)
- Копирование конфигурации (config, .env)
- Копирование базы NocoDB (если используется)
- Верификацию бэкапа
- Восстановление из бэкапа
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Tuple

from .db_handler import DatabaseHandler
from .logger import get_logger
from .restorer import Restorer
from .workflow_exporter import WorkflowExporter


class BackupManager:
    """
    Основной класс управления резервным копированием n8n.

    Использование:
        manager = BackupManager(n8n_url="http://localhost:5678")
        result = manager.create_full_backup()
    """

    def __init__(
        self,
        n8n_url: str = "http://localhost:5678",
        backup_dir: str = "backup",
        n8n_data_dir: Optional[str] = None,
        nocodb_app_dir: Optional[str] = None,
        api_key: Optional[str] = None
    ):
        """
        Инициализирует менеджер бэкапов.

        Параметры:
            n8n_url: адрес запущенного n8n (для API-запросов)
            backup_dir: папка для хранения резервных копий
            n8n_data_dir: путь к папке .n8n с данными n8n
                          (по умолчанию ~/.n8n)
            nocodb_app_dir: путь к папке-обязке NocoDB (если используется)
            api_key: ключ API n8n (для авторизации при экспорте)
        """
        self.n8n_url = n8n_url
        self.backup_dir = Path(backup_dir)
        self.api_key = api_key
        self.logger = get_logger("n8n_backup")

        # Определяем путь к данным n8n
        if n8n_data_dir:
            self.n8n_data_dir = Path(n8n_data_dir)
        else:
            # По умолчанию ~/.n8n в домашней директории
            self.n8n_data_dir = Path.home() / ".n8n"

        # Путь к базе данных n8n
        self.n8n_db_path = self.n8n_data_dir / "database.sqlite"

        # Путь к конфигурации (содержит ключ шифрования)
        self.n8n_config_path = self.n8n_data_dir / "config"

        # Путь к переменным окружения
        self.n8n_env_path = self.n8n_data_dir / ".env"

        # Путь к NocoDB (ищем автоматически)
        self.nocodb_app_dir = nocodb_app_dir
        if not self.nocodb_app_dir:
            db_handler = DatabaseHandler()
            found = db_handler.find_nocodb_db(str(Path.home()))
            if found:
                self.nocodb_app_dir = str(Path(found).parent)

        # Инициализируем модули
        self.db_handler = DatabaseHandler()
        self.exporter = WorkflowExporter(n8n_url)
        self.restorer = Restorer()

        self.logger.info(f"BackupManager инициализирован. Папка бэкапов: {self.backup_dir}")

    def create_full_backup(self) -> Dict:
        """
        Выполняет полное резервное копирование.

        Формула: JSON + база n8n + конфигурация + база NocoDB

        Возвращает:
            Словарь с результатами каждой операции
        """
        self.logger.info("=" * 60)
        self.logger.info("НАЧИНАЕМ ПОЛНОЕ РЕЗЕРВНОЕ КОПИРОВАНИЕ")
        self.logger.info("=" * 60)

        # Создаём папку для бэкапа с датой
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        dated_backup_dir = self.backup_dir / timestamp
        dated_backup_dir.mkdir(parents=True, exist_ok=True)

        results = {
            "timestamp": timestamp,
            "backup_dir": str(dated_backup_dir),
            "workflows_exported": False,
            "n8n_db_backed_up": False,
            "config_backed_up": False,
            "env_backed_up": False,
            "nocodb_backed_up": False,
            "workflow_count": 0,
            "errors": []
        }

        # 1. Экспорт всех сценариев через API
        self.logger.info("--- Шаг 1: Экспорт сценариев ---")
        success, msg = self.exporter.export_all_workflows(
            str(dated_backup_dir),
            separate=True,
            api_key=self.api_key
        )
        results["workflows_exported"] = success
        if not success:
            results["errors"].append(f"Eksport workflow: {msg}")
            self.logger.warning(f"Eksport workflow ne udalsya: {msg}")

        # 2. Копирование базы n8n через транзакционный снимок
        self.logger.info("--- Шаг 2: Копирование базы n8n ---")
        success, msg = self.db_handler.backup_sqlite(
            str(self.n8n_db_path),
            str(dated_backup_dir),
            prefix="n8n_db"
        )
        results["n8n_db_backed_up"] = success
        if not success:
            results["errors"].append(f"Bekap BD n8n: {msg}")

        # 3. Копирование конфигурации (ключ шифрования)
        self.logger.info("--- Шаг 3: Копирование конфигурации ---")
        config_timestamp = datetime.now().strftime("%Y-%m-%d")
        success, msg = self.db_handler.copy_file_safe(
            str(self.n8n_config_path),
            str(dated_backup_dir / f"config-{config_timestamp}")
        )
        results["config_backed_up"] = success
        if not success:
            results["errors"].append(f"Kopirovanie config: {msg}")

        # 4. Копирование переменных окружения (.env)
        # Примечание: .env файл может отсутствовать в некоторых установках n8n
        self.logger.info("--- Шag 4: Kopirovanie .env ---")
        if self.n8n_env_path.exists():
            success, msg = self.db_handler.copy_file_safe(
                str(self.n8n_env_path),
                str(dated_backup_dir / f"env-{config_timestamp}")
            )
            results["env_backed_up"] = success
            if not success:
                results["errors"].append(f"Kopirovanie .env: {msg}")
        else:
            self.logger.info("Fayl .env ne nayden — propuskaem (eto normalno dlya nekotorykh ustanovok n8n)")
            results["env_backed_up"] = True  # Sschitaem uspekhom, esli .env net

        # 5. Копирование базы NocoDB (если папка найдена)
        self.logger.info("--- Шаг 5: Копирование базы NocoDB ---")
        if self.nocodb_app_dir:
            nocodb_db = Path(self.nocodb_app_dir) / "noco.db"
            if nocodb_db.exists():
                success, msg = self.db_handler.backup_sqlite(
                    str(nocodb_db),
                    str(dated_backup_dir),
                    prefix="nocodb"
                )
                results["nocodb_backed_up"] = success
                if not success:
                    results["errors"].append(f"Bekap NocoDB: {msg}")
            else:
                self.logger.warning(f"noco.db не найдена в: {self.nocodb_app_dir}")
        else:
            self.logger.info("NocoDB не используется — пропускаем")

        # 6. Верификация: подсчитываем workflow в бэкапе
        self.logger.info("--- Шаг 6: Верификация бэкапа ---")
        n8n_db_backup = list(dated_backup_dir.glob("n8n_db_*.sqlite"))
        if n8n_db_backup:
            success, count = self.db_handler.count_workflows(str(n8n_db_backup[0]))
            results["workflow_count"] = count

        # Итоговый отчёт
        self.logger.info("=" * 60)
        self.logger.info("РЕЗУЛЬТАТЫ РЕЗЕРВНОГО КОПИРОВАНИЯ:")
        self.logger.info(f"  Папка бэкапов: {dated_backup_dir}")
        self.logger.info(f"  Workflow экспортированы: {'Да' if results['workflows_exported'] else 'Нет'}")
        self.logger.info(f"  База n8n скопирована: {'Да' if results['n8n_db_backed_up'] else 'Нет'}")
        self.logger.info(f"  Конфигурация скопирована: {'Да' if results['config_backed_up'] else 'Нет'}")
        self.logger.info(f"  .env скопирован: {'Да' if results['env_backed_up'] else 'Нет'}")
        self.logger.info(f"  База NocoDB скопирована: {'Да' if results['nocodb_backed_up'] else 'Нет'}")
        self.logger.info(f"  Workflow в бэкапе: {results['workflow_count']}")
        if results["errors"]:
            self.logger.warning(f"  Ошибки: {len(results['errors'])}")
            for err in results["errors"]:
                self.logger.warning(f"    - {err}")
        self.logger.info("=" * 60)

        return results

    def restore_from_backup(
        self,
        backup_timestamp: str,
        restore_port: int = 5679
    ) -> Dict:
        """
        Восстанавливает n8n из резервной копии.

        Параметры:
            backup_timestamp: временная метка бэкапа (папка в backup/)
            restore_port: порт для запуска восстановленного n8n

        Возвращает:
            Словарь с результатами восстановления
        """
        self.logger.info("=" * 60)
        self.logger.info("НАЧИНАЕМ ВОССТАНОВЛЕНИЕ ИЗ БЭКАПА")
        self.logger.info("=" * 60)

        # Определяем папку с бэкапом
        backup_path = self.backup_dir / backup_timestamp
        if not backup_path.exists():
            msg = f"Папка бэкапа не найдена: {backup_path}"
            self.logger.error(msg)
            return {"success": False, "error": msg}

        # Папка для восстановления
        restore_dir = Path("restore-test")
        restore_dir.mkdir(exist_ok=True)

        results = {
            "n8n_restored": False,
            "nocodb_restored": False,
            "verify_passed": False,
            "errors": []
        }

        # 1. Восстанавливаем n8n
        self.logger.info("--- Восстановление n8n ---")
        success, msg = self.restorer.restore_n8n(
            str(backup_path),
            str(restore_dir)
        )
        results["n8n_restored"] = success
        if not success:
            results["errors"].append(msg)

        # 2. Восстанавливаем NocoDB (если есть бэкап)
        nocodb_backup = list(backup_path.glob("nocodb_*.sqlite"))
        if nocodb_backup and self.nocodb_app_dir:
            self.logger.info("--- Восстановление NocoDB ---")
            success, msg = self.restorer.restore_nocodb(
                str(backup_path),
                str(restore_dir / "nocodb-restore"),
                self.nocodb_app_dir
            )
            results["nocodb_restored"] = success
            if not success:
                results["errors"].append(msg)

        # 3. Верификация
        n8n_db_backup = list(backup_path.glob("n8n_db_*.sqlite"))
        if n8n_db_backup:
            _, original_count = self.db_handler.count_workflows(str(n8n_db_backup[0]))
            success, msg = self.restorer.verify_restore(
                str(restore_dir),
                original_count
            )
            results["verify_passed"] = success

        # 4. Генерируем команду запуска
        command = self.restorer.get_restore_command(str(restore_dir), restore_port)

        self.logger.info("=" * 60)
        self.logger.info("ВОССТАНОВЛЕНИЕ ЗАВЕРШЕНО")
        self.logger.info(f"Для запуска восстановленного n8n выполните:")
        self.logger.info(f"  {command}")
        self.logger.info("=" * 60)

        results["start_command"] = command
        return results

    def list_backups(self) -> list:
        """
        Выводит список всех имеющихся резервных копий.

        Возвращает:
            Список словарей с информацией о каждом бэкапе
        """
        self.logger.info("Просмотр доступных бэкапов")

        backups = []
        if not self.backup_dir.exists():
            self.logger.info("Папка бэкапов пуста")
            return backups

        for item in sorted(self.backup_dir.iterdir()):
            if item.is_dir():
                # Считаем размер папки
                total_size = sum(
                    f.stat().st_size for f in item.rglob("*") if f.is_file()
                )

                # Считаем количество файлов
                file_count = sum(1 for _ in item.rglob("*") if _.is_file())

                backup_info = {
                    "name": item.name,
                    "path": str(item),
                    "size_mb": round(total_size / (1024 * 1024), 2),
                    "file_count": file_count
                }
                backups.append(backup_info)

                self.logger.info(
                    f"  Бэкап: {item.name} | "
                    f"Файлов: {file_count} | "
                    f"Размер: {backup_info['size_mb']} МБ"
                )

        if not backups:
            self.logger.info("Резервные копии не найдены")

        return backups

    def generate_report(self, results: Dict) -> str:
        """
        Генерирует читаемый отчёт о результатах операции.

        Параметры:
            results: словарь с результатами от create_full_backup или restore_from_backup

        Возвращает:
            Форматированную строку с отчётом
        """
        lines = [
            "=" * 60,
            "OTCHYOT O REZERVNOM KOPIROVANII / VOSSTANOVLENII",
            "=" * 60,
            f"Data: {results.get('timestamp', 'N/A')}",
            f"Papka: {results.get('backup_dir', 'N/A')}",
            "",
            "Status operatsiy:",
            f"  [OK] Eksport workflow: {'VYPOLNENO' if results.get('workflows_exported') else 'OSHIBKA'}",
            f"  [OK] Bekap BD n8n: {'VYPOLNENO' if results.get('n8n_db_backed_up') else 'OSHIBKA'}",
            f"  [OK] Konfiguratsiya: {'VYPOLNENO' if results.get('config_backed_up') else 'OSHIBKA'}",
            f"  [OK] Peremennye .env: {'VYPOLNENO' if results.get('env_backed_up') else 'OSHIBKA'}",
            f"  [OK] Bekap NocoDB: {'VYPOLNENO' if results.get('nocodb_backed_up') else 'PROPUSHCHENO'}",
            "",
            f"Workflow v bekae: {results.get('workflow_count', 'N/A')}",
        ]

        if results.get("errors"):
            lines.append("")
            lines.append("Oshibki:")
            for err in results["errors"]:
                lines.append(f"  [!] {err}")

        if results.get("start_command"):
            lines.extend([
                "",
                "Dlya zapuska vosstanovlennogo n8n:",
                f"  {results['start_command']}",
            ])

        lines.append("=" * 60)
        return "\n".join(lines)
