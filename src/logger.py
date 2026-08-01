# -*- coding: utf-8 -*-
"""
Модуль настройки логирования для n8n Backup Manager.

Все операции копирования, экспорта и восстановления записываются
в файл и в консоль. Это помогает отслеживать ошибки и аудит действий.
"""

import logging
import os
from datetime import datetime
from pathlib import Path


def setup_logger(
    log_dir: str = "logs",
    log_level: str = "INFO",
    log_format: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    date_format: str = "%Y-%m-%d %H:%M:%S"
) -> logging.Logger:
    """
    Создаёт и настраивает логгер для всего проекта.

    Параметры:
        log_dir: папка для хранения файлов логов
        log_level: уровень детализации (DEBUG, INFO, WARNING, ERROR)
        log_format: формат записи в логе
        date_format: формат даты и времени в записях

    Возвращает:
        Настроенный объект логгера
    """

    # Создаём папку для логов, если она ещё не существует
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Формируем имя файла лога с текущей датой для удобства поиска
    # Формат: backup_2026-08-01.log — за каждый день отдельный файл
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = log_path / f"backup_{today}.log"

    # Получаем корневой логгер проекта
    logger = logging.getLogger("n8n_backup")

    # Устанавливаем уровень логирования из строки
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    # Проверяем, не добавлены ли уже обработчики (чтобы не дублировать)
    if not logger.handlers:

        # Обработчик для записи в файл — сохраняет ВСЕ сообщения
        file_handler = logging.FileHandler(
            log_file,
            encoding="utf-8",  # Поддержка русского языка в логах
            mode="a"  # Дописываем в конец файла, а не перезаписываем
        )
        file_handler.setLevel(logging.DEBUG)  # В файл пишем всё подробно
        file_handler.setFormatter(logging.Formatter(log_format, datefmt=date_format))
        logger.addHandler(file_handler)

        # Обработчик для вывода в консоль — показывает INFO и выше
        console_handler = logging.StreamHandler()
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(logging.Formatter(log_format, datefmt=date_format))
        logger.addHandler(console_handler)

    logger.info(f"Логгер инициализирован. Файл лога: {log_file}")
    return logger


def get_logger(name: str = "n8n_backup") -> logging.Logger:
    """
    Возвращает логгер по имени для использования в других модулях.

    Параметры:
        name: имя логгера (должно совпадать с тем, что создан в setup_logger)

    Возвращает:
        Объект логгера
    """
    return logging.getLogger(name)
