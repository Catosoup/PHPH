import csv
import json
from typing import Any
from enum import Enum

from PyQt5.QtWidgets import QFileDialog


class FileService:
    """
        Сервис для работы с файлами
    """

    @staticmethod
    def export_test_data_csv(data: list[dict[str, Any]], file_path: str):
        """Экспорт данных из данных теста в csv.

        Args:
            file_path(str):
                путь файла

            data(list[dict[str, Any]]):
                список ``dict`` формата
                [{
                    time: 1234,
                    throttle: 1234,
                    rpm: 1234,
                    voltage: 1234,
                    current: 1234,
                }]
        """

        if not data:
            raise Exception("Нет данных для экспорта")

        if not file_path:
            raise Exception("Не указан путь для файла")

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerow(['time', 'throttle', 'rpm', 'voltage', 'current'])

            for d in data:
                writer.writerow([
                    f"{d['time']:.3f}",
                    d['throttle'],
                    d['rpm'],
                    f"{d['voltage']:.3f}",
                    f"{d['current']:.3f}"
                ])

        return True

    @staticmethod
    def export_test_data_json(data: list[dict[str, Any]], file_path: str):
        """Экспорт данных из данных теста в json.

        Args:
            file_path(str):
                путь файла
            data(list[dict[str, Any]]):
                список ``dict`` формата
                [{
                    time: 1234,
                    throttle: 1234,
                    rpm: 1234,
                    voltage: 1234,
                    current: 1234,
                }]
        """

        if not data:
            raise Exception("Нет данных для экспорта")

        if not file_path:
            raise Exception("Не указан путь для файла")

        # Форматируем данные для экспорта
        export_data = []
        for d in data:
            export_data.append({
                'time': round(d['time'], 3),
                'throttle': d['throttle'],
                'rpm': d['rpm'],
                'voltage': round(d['voltage'], 3),
                'current': round(d['current'], 3)
            })

        with open(file_path, 'w', encoding='utf-8') as jsonfile:
            json.dump(export_data, jsonfile, indent=2, ensure_ascii=False)

        return  True


class FileType(Enum):
    JSON="json"
    CSV="csv"