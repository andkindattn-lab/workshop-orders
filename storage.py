"""Хранение данных мастерской в JSON-файле."""

import json
import os
import shutil


class StorageError(Exception):
    """Ошибка чтения или записи файла данных."""


class JsonStorage:
    """Читает и записывает словарь с данными в JSON."""

    def __init__(self, path: str):
        self.path = path
        self.backup_path = path + ".bak"

    def load(self) -> dict:
        empty = {"clients": [], "orders": []}
        if not os.path.exists(self.path):
            return empty
        try:
            with open(self.path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except json.JSONDecodeError:
            raise StorageError(f"Файл {self.path} повреждён (некорректный JSON).")
        except OSError as error:
            raise StorageError(f"Не удалось прочитать файл: {error}")
        if not isinstance(data, dict) or "clients" not in data or "orders" not in data:
            raise StorageError("Неверная структура файла данных.")
        return data

    def save(self, data: dict) -> None:
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)

        # Резервная копия предыдущей версии файла. Она создаётся до записи
        # новой версии, поэтому при сбое можно вернуться к последнему
        # удачному состоянию базы.
        if os.path.exists(self.path):
            try:
                shutil.copy2(self.path, self.backup_path)
            except OSError as error:
                raise StorageError(f"Не удалось создать резервную копию: {error}")

        # Запись во временный файл и атомарная замена защищают данные
        # от повреждения, если программа будет закрыта во время сохранения.
        temp_path = self.path + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, self.path)
        except OSError as error:
            raise StorageError(f"Не удалось сохранить файл: {error}")
