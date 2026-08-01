# -*- coding: utf-8 -*-
"""
Модуль работы с SQLite базами данных n8n и NocoDB.

Позволяет:
- Создавать резервные копии баз данных через транзакционный снимок
- Проверять целостность скопированных баз
- Считывать количество сценариев для верификации бэкапа

ВАЖНО: Нельзя просто копировать файл database.sqlite руками!
База работает в режиме журналирования (WAL) — новые записи сначала
попадают в журнал (.wal, .shm), и только потом в основной файл.
Команда .backup делает транзакционный снимок, подтягивая журнал.
"""

import os
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from .logger import get_logger


class DatabaseHandler:
    """Класс для безопасной работы с SQLite базами данных."""

    def __init__(self, logger_name: str = "n8n_backup"):
        """
        Инициализирует обработчик баз данных.

        Параметры:
            logger_name: имя логгера для записи событий
        """
        self.logger = get_logger(logger_name)

    def backup_sqlite(
        self,
        source_path: str,
        backup_dir: str,
        prefix: str = "db"
    ) -> Tuple[bool, str]:
        """
        Создаёт резервную копию SQLite базы через транзакционный снимок.

        Использует команду .backup, которая:
        1. Подтягивает журнал WAL
        2. Делает консистентный снимок всех данных
        3. Сохраняет в указанный файл

        Параметры:
            source_path: полный путь к исходной базе (database.sqlite)
            backup_dir: папка для сохранения копии
            prefix: префикс имени файла (n8n, nocodb и т.д.)

        Возвращает:
            Кортеж (успех: bool, путь_к_файлу: str)
        """
        self.logger.info(f"Начинаем резервное копирование: {source_path}")

        # Проверяем, существует ли исходная база
        if not os.path.exists(source_path):
            error_msg = f"Файл базы данных не найден: {source_path}"
            self.logger.error(error_msg)
            return False, error_msg

        # Создаём папку для бэкапа, если её нет
        backup_path = Path(backup_dir)
        backup_path.mkdir(parents=True, exist_ok=True)

        # Формируем имя файла с датой и временем
        # Формат: n8n_2026-08-01_1942.sqlite — удобно находить нужную копию
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        backup_filename = f"{prefix}_{timestamp}.sqlite"
        backup_file = backup_path / backup_filename

        try:
            # Подключаемся к исходной базе
            source_conn = sqlite3.connect(source_path)

            # Создаём целевую базу для копирования
            dest_conn = sqlite3.connect(str(backup_file))

            # Используем встроенный метод backup() — это транзакционный снимок
            # Он сам подтягивает журнал WAL и отдаёт актуальное состояние
            source_conn.backup(dest_conn)

            # Закрываем оба соединения
            dest_conn.close()
            source_conn.close()

            # Проверяем, что файл создался и он не пустой
            if backup_file.exists() and backup_file.stat().st_size > 0:
                size_kb = backup_file.stat().st_size / 1024
                self.logger.info(
                    f"Бэкап создан успешно: {backup_filename} ({size_kb:.1f} КБ)"
                )
                return True, str(backup_file)
            else:
                error_msg = f"Файл бэкапа пуст или не создан: {backup_file}"
                self.logger.error(error_msg)
                return False, error_msg

        except sqlite3.Error as e:
            error_msg = f"Ошибка SQLite при копировании: {e}"
            self.logger.error(error_msg)
            return False, error_msg
        except Exception as e:
            error_msg = f"Непредвиденная ошибка: {e}"
            self.logger.error(error_msg)
            return False, error_msg

    def count_workflows(self, db_path: str) -> Tuple[bool, int]:
        """
        Подсчитывает количество сценариев (workflow) в базе n8n.

        Используется для проверки, что бэкап содержит все сценарии.

        Параметры:
            db_path: путь к файлу базы данных

        Возвращает:
            Кортеж (успех: bool, количество: int)
        """
        self.logger.info(f"Подсчитываем количество workflow в: {db_path}")

        if not os.path.exists(db_path):
            self.logger.error(f"База не найдена: {db_path}")
            return False, -1

        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()

            # Запрос количества записей в таблице workflow_entity
            # Эта таблица хранит все сценарии n8n
            cursor.execute("SELECT COUNT(*) FROM workflow_entity")
            count = cursor.fetchone()[0]
            conn.close()

            self.logger.info(f"Найдено workflow: {count}")
            return True, count

        except sqlite3.OperationalError as e:
            # Таблица может не существовать, если это база NocoDB
            self.logger.warning(f"Таблица workflow_entity не найдена (возможно, это не база n8n): {e}")
            return False, -1
        except sqlite3.Error as e:
            self.logger.error(f"Ошибка при подсчёте workflow: {e}")
            return False, -1

    def check_nocodb_tables(self, db_path: str) -> Tuple[bool, list]:
        """
        Проверяет наличие таблиц в базе NocoDB.

        Параметры:
            db_path: путь к файлу noco.db

        Возвращает:
            Кортеж (успех: bool, список_таблиц: list)
        """
        self.logger.info(f"Проверяем таблицы NocoDB в: {db_path}")

        if not os.path.exists(db_path):
            self.logger.error(f"База NocoDB не найдена: {db_path}")
            return False, []

        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()

            # Получаем список всех таблиц в базе
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            conn.close()

            if tables:
                self.logger.info(f"Найдено таблиц NocoDB: {len(tables)}")
                return True, tables
            else:
                self.logger.warning("Таблицы в базе NocoDB не найдены")
                return False, []

        except sqlite3.Error as e:
            self.logger.error(f"Ошибка при проверке таблиц NocoDB: {e}")
            return False, []

    def copy_file_safe(self, source: str, destination: str) -> Tuple[bool, str]:
        """
        Безопасно копирует файл с проверками.

        Используется для копирования config и .env файлов.

        Параметры:
            source: путь к исходному файлу
            destination: путь к целевому файлу

        Возвращает:
            Кортеж (успех: bool, сообщение: str)
        """
        src_path = Path(source)
        dst_path = Path(destination)

        if not src_path.exists():
            msg = f"Исходный файл не найден: {source}"
            self.logger.error(msg)
            return False, msg

        # Создаём родительскую папку для назначения, если нужно
        dst_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # Используем shutil для безопасного копирования
            import shutil
            shutil.copy2(str(src_path), str(dst_path))
            msg = f"File skopirovan: {src_path.name} -> {dst_path}"
            self.logger.info(msg)
            return True, msg
        except Exception as e:
            msg = f"Ошибка копирования {src_path.name}: {e}"
            self.logger.error(msg)
            return False, msg

    def find_nocodb_db(self, home_dir: str) -> Optional[str]:
        """
        Ищет файл noco.db в домашней директории.

        NocoDB при локальном запуске создаёт папку со случайным именем
        в формате «прилагательное + животное» (например, functional-lizard).
        Угадать путь невозможно — ищем через поиск.

        Параметры:
            home_dir: домашняя директория пользователя

        Возвращает:
            Путь к файлу noco.db или None, если не найден
        """
        self.logger.info(f"Ищем noco.db в: {home_dir}")

        home_path = Path(home_dir)

        # Рекурсивно ищем все файлы noco.db, исключая node_modules
        for root, dirs, files in os.walk(home_path):
            # Исключаем папку node_modules из поиска для скорости
            dirs[:] = [d for d in dirs if d != "node_modules"]

            for file in files:
                if file == "noco.db":
                    found_path = os.path.join(root, file)
                    self.logger.info(f"Найден noco.db: {found_path}")
                    return found_path

        self.logger.warning("Файл noco.db не найден")
        return None
