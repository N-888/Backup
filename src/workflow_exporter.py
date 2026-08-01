# -*- coding: utf-8 -*-
"""
Модуль экспорта сценариев n8n через API.

Позволяет:
- Экспортировать отдельные сценарии по ID
- Экспортировать все сценарии сразу (массовый экспорт)
- Экспортировать credentials (ключи доступа к сервисам)
- Сохранять JSON-файлы с датой в названии

Формат JSON хранит только логику сценария:
- Какие ноды используются
- Как они соединены
- Какие настройки у каждой ноды

ВАЖНО: JSON НЕ хранит:
- Данные (заявки, клиентов)
- API-ключи и токены (это credentials)
- Историю запусков
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import requests

from .logger import get_logger


class WorkflowExporter:
    """Класс для экспорта сценариев n8n через REST API."""

    def __init__(self, n8n_url: str = "http://localhost:5678", logger_name: str = "n8n_backup"):
        """
        Инициализирует экспортер сценариев.

        Параметры:
            n8n_url: адрес запущенного экземпляра n8n (по умолчанию localhost:5678)
            logger_name: имя логгера для записи событий
        """
        self.n8n_url = n8n_url.rstrip("/")
        self.api_url = f"{self.n8n_url}/api/v1"
        self.logger = get_logger(logger_name)

    def _get_headers(self, api_key: Optional[str] = None) -> dict:
        """
        Формирует заголовки для запросов к API n8n.

        Параметры:
            api_key: ключ API для авторизации (если требуется)

        Возвращает:
            Словарь с заголовками
        """
        headers = {"Content-Type": "application/json"}

        # Если передан API-ключ, добавляем авторизацию
        if api_key:
            headers["X-N8N-API-KEY"] = api_key

        return headers

    def export_workflow_by_id(
        self,
        workflow_id: str,
        backup_dir: str,
        api_key: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Экспортирует один сценарий по его ID в формат JSON.

        ID сценария берётся из адресной строки браузера:
        http://localhost:5678/workflow/abc123 → ID = abc123

        Параметры:
            workflow_id: уникальный идентификатор сценария
            backup_dir: папка для сохранения JSON-файла
            api_key: ключ API n8n (опционально)

        Возвращает:
            Кортеж (успех: bool, путь_к_файлу: str)
        """
        self.logger.info(f"Экспортируем workflow по ID: {workflow_id}")

        # Формируем URL запроса к API
        url = f"{self.api_url}/workflows/{workflow_id}"
        headers = self._get_headers(api_key)

        try:
            # Отправляем GET-запрос для получения данных сценария
            response = requests.get(url, headers=headers, timeout=30)

            if response.status_code != 200:
                error_msg = (
                    f"Ошибка API (код {response.status_code}): "
                    f"{response.text[:200]}"
                )
                self.logger.error(error_msg)
                return False, error_msg

            # Получаем JSON-данные сценария
            workflow_data = response.json()

            # Сохраняем в файл с датой в названии
            backup_path = Path(backup_dir)
            backup_path.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
            filename = f"workflow_{workflow_id}_{timestamp}.json"
            filepath = backup_path / filename

            # Записываем JSON с красивым форматированием для читаемости
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(workflow_data, f, indent=2, ensure_ascii=False)

            self.logger.info(f"Workflow экспортирован: {filename}")
            return True, str(filepath)

        except requests.ConnectionError:
            error_msg = (
                f"Не удалось подключиться к n8n: {self.n8n_url}. "
                f"Убедитесь, что n8n запущен."
            )
            self.logger.error(error_msg)
            return False, error_msg
        except requests.Timeout:
            error_msg = "Превышено время ожидания ответа от n8n (30 сек)"
            self.logger.error(error_msg)
            return False, error_msg
        except Exception as e:
            error_msg = f"Непредвиденная ошибка при экспорте: {e}"
            self.logger.error(error_msg)
            return False, error_msg

    def export_all_workflows(
        self,
        backup_dir: str,
        separate: bool = True,
        api_key: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Экспортирует ВСЕ сценарии n8n.

        Параметры:
            backup_dir: папка для сохранения файлов
            separate: True — каждый сценарий в отдельный файл,
                      False — все в один файл
            api_key: ключ API n8n (опционально)

        Возвращает:
            Кортеж (успех: bool, путь_к_файлу или сообщение: str)
        """
        self.logger.info("Начинаем массовый экспорт всех workflow")

        # Запрашиваем список всех сценариев у API
        url = f"{self.api_url}/workflows"
        headers = self._get_headers(api_key)

        try:
            response = requests.get(url, headers=headers, timeout=30)

            if response.status_code != 200:
                error_msg = f"Ошибка получения списка workflow (код {response.status_code})"
                self.logger.error(error_msg)
                return False, error_msg

            workflows = response.json().get("data", [])
            self.logger.info(f"Найдено workflow для экспорта: {len(workflows)}")

            if not workflows:
                return True, "Нет workflow для экспорта"

            backup_path = Path(backup_dir)
            backup_path.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")

            if separate:
                # Режим: каждый workflow в отдельном файле
                exported_count = 0
                for wf in workflows:
                    wf_id = wf.get("id", "unknown")
                    wf_name = wf.get("name", "unnamed").replace(" ", "_")

                    # Формируем читаемое имя файла
                    filename = f"workflow_{wf_name}_{wf_id}_{timestamp}.json"
                    filepath = backup_path / filename

                    with open(filepath, "w", encoding="utf-8") as f:
                        json.dump(wf, f, indent=2, ensure_ascii=False)

                    exported_count += 1

                msg = f"Экспортировано {exported_count} workflow в отдельные файлы"
                self.logger.info(msg)
                return True, msg
            else:
                # Режим: все workflow в один файл
                filename = f"all_workflows_{timestamp}.json"
                filepath = backup_path / filename

                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(workflows, f, indent=2, ensure_ascii=False)

                msg = f"Все workflow ({len(workflows)}) экспортированы в: {filename}"
                self.logger.info(msg)
                return True, str(filepath)

        except requests.ConnectionError:
            error_msg = (
                f"Не удалось подключиться к n8n: {self.n8n_url}. "
                f"Убедитесь, что n8n запущен."
            )
            self.logger.error(error_msg)
            return False, error_msg
        except Exception as e:
            error_msg = f"Ошибка массового экспорта: {e}"
            self.logger.error(error_msg)
            return False, error_msg

    def export_from_json_file(
        self,
        json_path: str,
        backup_dir: str
    ) -> Tuple[bool, str]:
        """
        Импортирует сценарий из локального JSON-файла и сохраняет в backup.

        Это альтернативный способ, когда сценарий уже скачан вручную.

        Параметры:
            json_path: путь к JSON-файлу сценария
            backup_dir: папка для сохранения копии

        Возвращает:
            Кортеж (успех: bool, сообщение: str)
        """
        self.logger.info(f"Копируем локальный JSON: {json_path}")

        src = Path(json_path)
        if not src.exists():
            msg = f"Файл не найден: {json_path}"
            self.logger.error(msg)
            return False, msg

        try:
            # Читаем и проверяем, что это валидный JSON
            with open(src, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Сохраняем копию с датой
            backup_path = Path(backup_dir)
            backup_path.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
            original_name = src.stem  # Имя файла без расширения
            dest_filename = f"{original_name}_{timestamp}.json"
            dest_path = backup_path / dest_filename

            with open(dest_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            msg = f"JSON скопирован в backup: {dest_filename}"
            self.logger.info(msg)
            return True, str(dest_path)

        except json.JSONDecodeError as e:
            msg = f"Файл не является валидным JSON: {e}"
            self.logger.error(msg)
            return False, msg
        except Exception as e:
            msg = f"Ошибка копирования JSON: {e}"
            self.logger.error(msg)
            return False, msg
