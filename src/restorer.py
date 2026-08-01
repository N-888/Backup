# -*- coding: utf-8 -*-
"""
Модуль восстановления n8n и NocoDB из резервных копий.

Позволяет:
- Восстановить базу n8n на отдельном порту
- Восстановить базу NocoDB на отдельном порту
- Проверить корректность восстановления

Порядок восстановления n8n:
1. Создать папку restore-test/.n8n
2. Скопировать файлы с правильными именами:
   - database.sqlite (база)
   - config (ключ шифрования)
   - .env (переменные окружения)
3. Запустить n8n на другом порту
4. Проверить отображение сценариев

Восстановление NocoDB:
1. Скопировать папку-обязку NocoDB
2. Подменить noco.db на файл из бэкапа
3. Запустить на отдельном порту
"""

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from .logger import get_logger


class Restorer:
    """Класс для восстановления систем из резервных копий."""

    def __init__(self, logger_name: str = "n8n_backup"):
        """
        Инициализирует восстановитель.

        Параметры:
            logger_name: имя логгера для записи событий
        """
        self.logger = get_logger(logger_name)

    def restore_n8n(
        self,
        backup_dir: str,
        restore_dir: str,
        n8n_db_file: str = "n8n_db.sqlite",
        config_file: str = "config",
        env_file: str = "env"
    ) -> Tuple[bool, str]:
        """
        Восстанавливает n8n из резервных копий.

        Создаёт новую папку .n8n с правильными именами файлов,
        которые n8n ищет строго по своим именам.

        Параметры:
            backup_dir: папка с файлами бэкапа
            restore_dir: папка для восстановления
            n8n_db_file: имя файла базы данных в backup
            config_file: имя конфигурационного файла в backup
            env_file: имя файла переменных окружения в backup

        Возвращает:
            Кортеж (успех: bool, сообщение: str)
        """
        self.logger.info("Начинаем восстановление n8n из бэкапа")

        # Формируем пути к исходным файлам в папке backup
        src_db = Path(backup_dir) / n8n_db_file
        src_config = Path(backup_dir) / config_file
        src_env = Path(backup_dir) / env_file

        # Проверяем наличие всех необходимых файлов
        missing = []
        if not src_db.exists():
            missing.append(n8n_db_file)
        if not src_config.exists():
            missing.append(config_file)
        if not src_env.exists():
            missing.append(env_file)

        if missing:
            msg = f"Отсутствуют файлы бэкапа: {', '.join(missing)}"
            self.logger.error(msg)
            return False, msg

        try:
            # Создаём структуру папок для восстановления
            restore_path = Path(restore_dir)
            n8n_folder = restore_path / ".n8n"
            n8n_folder.mkdir(parents=True, exist_ok=True)

            # Копируем файлы с ПРАВИЛЬНЫМИ именами (которые ищет n8n)
            # База данных → database.sqlite
            shutil.copy2(str(src_db), str(n8n_folder / "database.sqlite"))
            self.logger.info("База данных скопирована как database.sqlite")

            # Конфигурация → config (именно без расширения!)
            shutil.copy2(str(src_config), str(n8n_folder / "config"))
            self.logger.info("Конфигурация скопирована как config")

            # Переменные окружения → .env (с точкой в начале!)
            shutil.copy2(str(src_env), str(n8n_folder / ".env"))
            self.logger.info("Переменные окружения скопированы как .env")

            msg = (
                f"Файлы n8n восстановлены в: {n8n_folder}\n"
                f"Для запуска используйте:\n"
                f"N8N_USER_FOLDER={restore_dir} N8N_PORT=5679 npx n8n"
            )
            self.logger.info(msg)
            return True, msg

        except Exception as e:
            msg = f"Ошибка при восстановлении n8n: {e}"
            self.logger.error(msg)
            return False, msg

    def restore_nocodb(
        self,
        backup_dir: str,
        restore_dir: str,
        nocodb_app_dir: str,
        nocodb_db_file: str = "nocodb.sqlite"
    ) -> Tuple[bool, str]:
        """
        Восстанавливает NocoDB из резервной копии.

        NocoDB нельзя просто запустить из бэкапа — нужна папка-обвязка
        с индексами и зависимостями. Мы копируем её и подменяем базу.

        Параметры:
            backup_dir: папка с файлами бэкапа
            restore_dir: папка для восстановления
            nocodb_app_dir: путь к папке-обвязке рабочего NocoDB
            nocodb_db_file: имя файла базы NocoDB в backup

        Возвращает:
            Кортеж (успех: bool, сообщение: str)
        """
        self.logger.info("Начинаем восстановление NocoDB из бэкапа")

        src_db = Path(backup_dir) / nocodb_db_file
        nocodb_app = Path(nocodb_app_dir)

        # Проверяем наличие исходных данных
        if not src_db.exists():
            msg = f"Файл бэкапа NocoDB не найден: {src_db}"
            self.logger.error(msg)
            return False, msg

        if not nocodb_app.exists():
            msg = f"Папка-обязка NocoDB не найдена: {nocodb_app}"
            self.logger.error(msg)
            return False, msg

        try:
            # Копируем всю папку-обвязку NocoDB
            restore_path = Path(restore_dir)
            if restore_path.exists():
                shutil.rmtree(str(restore_path))

            shutil.copytree(str(nocodb_app), str(restore_path))
            self.logger.info(f"Папка-обязка NocoDB скопирована в: {restore_dir}")

            # Подменяем базу данных на файл из бэкапа
            # Важно: имя файла должно быть строго noco.db
            dest_db = restore_path / "noco.db"
            shutil.copy2(str(src_db), str(dest_db))
            self.logger.info("База NocoDB подменена на файл из бэкапа")

            msg = (
                f"NocoDB восстановлена в: {restore_path}\n"
                f"Для запуска перейдите в папку и выполните:\n"
                f"cd {restore_dir} && PORT=8081 node index.js"
            )
            self.logger.info(msg)
            return True, msg

        except Exception as e:
            msg = f"Ошибка при восстановлении NocoDB: {e}"
            self.logger.error(msg)
            return False, msg

    def get_restore_command(
        self,
        restore_dir: str,
        port: int = 5679
    ) -> str:
        """
        Генерирует команду для запуска восстановленного n8n.

        Параметры:
            restore_dir: папка с восстановленными данными
            port: порт для запуска (по умолчанию 5679)

        Возвращает:
            Строка с командой для копирования в терминал
        """
        # Используем переменную N8N_USER_FOLDER для указания папки
        # и N8N_PORT для выбора порта (чтобы не конфликтовать с рабочим n8n)
        command = (
            f"N8N_USER_FOLDER={restore_dir} N8N_PORT={port} npx n8n"
        )
        self.logger.info(f"Команда восстановления: {command}")
        return command

    def verify_restore(
        self,
        restore_dir: str,
        expected_workflow_count: int
    ) -> Tuple[bool, str]:
        """
        Проверяет корректность восстановления n8n.

        Сравнивает количество workflow в восстановленной базе
        с ожидаемым количеством.

        Параметры:
            restore_dir: папка с восстановленными данными
            expected_workflow_count: ожидаемое количество workflow

        Возвращает:
            Кортеж (успех: bool, сообщение: str)
        """
        from .db_handler import DatabaseHandler

        db_path = Path(restore_dir) / ".n8n" / "database.sqlite"

        if not db_path.exists():
            msg = f"Файл базы не найден: {db_path}"
            self.logger.error(msg)
            return False, msg

        db_handler = DatabaseHandler()
        success, count = db_handler.count_workflows(str(db_path))

        if not success:
            msg = "Не удалось подсчитать workflow в восстановленной базе"
            self.logger.error(msg)
            return False, msg

        if count == expected_workflow_count:
            msg = (
                f"Проверка пройдена! Workflow в восстановленной базе: {count} "
                f"(совпадает с исходным: {expected_workflow_count})"
            )
            self.logger.info(msg)
            return True, msg
        else:
            msg = (
                f"Внимание! Количество workflow не совпадает: "
                f"ожидалось {expected_workflow_count}, "
                f"найдено {count}"
            )
            self.logger.warning(msg)
            return False, msg
