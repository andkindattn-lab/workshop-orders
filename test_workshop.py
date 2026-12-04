"""Тестовые сценарии для системы учёта заказов мастерской.

Запуск:  python -m unittest test_workshop -v
"""

import json
import os
import tempfile
import unittest

from models import (Client, FixedService, HourlyService, Order,
                    ValidationError, MAX_PRICE, MAX_QUANTITY)
from service import Workshop
from storage import JsonStorage, StorageError


class WorkshopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "test.json")
        self.storage = JsonStorage(self.path)
        self.shop = Workshop(self.storage)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, data):
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False)

    # 1. Корректное добавление клиента и заказа
    def test_01_add_client_and_order(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена экрана", 2500, 2)
        self.assertEqual(order.cost, 5000.0)
        self.assertEqual(order.status, "принят")

    # 2. Поиск существующей записи по имени
    def test_02_find_by_client_name(self):
        client = self.shop.add_client("Сидоров Пётр", "+996700000003")
        self.shop.add_order(client.id, "fixed", "Ремонт", 1000, 1)
        found = self.shop.find_orders_by_client_name("сидор")
        self.assertEqual(len(found), 1)

    # 3. Некорректный ввод: имя, телефон, цена, количество, тип услуги
    def test_03_invalid_input(self):
        with self.assertRaises(ValidationError):
            self.shop.add_client("", "+996700000001")
        with self.assertRaises(ValidationError):
            self.shop.add_client("Иван", "123")
        with self.assertRaises(ValidationError):
            self.shop.add_client("Иван", "99670012345")
        with self.assertRaises(ValidationError):
            self.shop.add_client("Иван", "12345678901")
        with self.assertRaises(ValidationError):
            self.shop.add_client("Иван", "abc700123456")
        client = self.shop.add_client("Иван Петров", "+996700000001")
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "fixed", "Услуга", -5, 1)
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "fixed", "Услуга", 100, 0)
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "unknown", "Услуга", 100, 1)

    # 4. Смена статусов по порядку и запрет после «выдан»
    def test_04_status_change(self):
        client = self.shop.add_client("Петрова Анна", "+996700000002")
        order = self.shop.add_order(client.id, "fixed", "Замена", 500, 1)
        self.assertEqual(self.shop.advance_order(order.id), "в работе")
        self.assertEqual(self.shop.advance_order(order.id), "готов")
        self.assertEqual(self.shop.advance_order(order.id), "выдан")
        self.assertIsNotNone(order.completed)
        with self.assertRaises(ValidationError):
            self.shop.advance_order(order.id)

    # 5. Сохранение, редактирование, удаление и уникальность номеров
    def test_05_save_and_reload(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "hourly", "Диагностика", 400, 1.2)
        reloaded = Workshop(JsonStorage(self.path))
        self.assertEqual(len(reloaded.clients), 1)
        self.assertEqual(len(reloaded.orders), 1)
        self.assertEqual(reloaded.orders[0].cost, 400 * 1.5)

        reloaded.update_client(client.id, "Иванов Иван", "0777123456")
        reloaded.update_order(order.id, "fixed", "Замена экрана", 2500, 2)
        self.assertEqual(reloaded.clients[0].phone, "0777123456")
        self.assertEqual(reloaded.orders[0].cost, 5000)
        self.assertEqual(reloaded.orders[0].service.title, "Замена экрана")

        reloaded.delete_order(order.id)
        new_order = reloaded.add_order(client.id, "fixed", "Новая услуга", 100, 1)
        self.assertEqual(new_order.id, order.id + 1)

        with self.assertRaises(ValidationError):
            reloaded.delete_client(client.id)
        reloaded.delete_order(new_order.id)
        reloaded.delete_client(client.id)
        self.assertEqual(len(reloaded.clients), 0)

    # 6. Несуществующий заказ и клиент
    def test_06_not_found(self):
        with self.assertRaises(ValidationError):
            self.shop.get_order(999)
        with self.assertRaises(ValidationError):
            self.shop.add_order(999, "fixed", "Услуга", 100, 1)

    # 7. Повреждённый JSON-файл и недопустимые значения в нём
    def test_07_corrupted_file(self):
        with open(self.path, "w", encoding="utf-8") as file:
            file.write("{ это не json")
        with self.assertRaises(StorageError):
            Workshop(JsonStorage(self.path))

        with open(self.path, "w", encoding="utf-8") as file:
            file.write(
                '{"clients": [], "orders": [{"id": 1, "client_id": 1, '
                '"service": {"kind": "fixed", "title": "Услуга", "price": -5}, '
                '"quantity": 1, "status": "принят"}]}'
            )
        with self.assertRaises(StorageError):
            Workshop(JsonStorage(self.path))

    # 8. Полиморфизм: разный расчёт стоимости
    def test_08_polymorphism(self):
        fixed = FixedService("Замена", 1000)
        hourly = HourlyService("Диагностика", 400)
        self.assertEqual(fixed.calculate_cost(3), 3000)
        self.assertEqual(hourly.calculate_cost(1.1), 600)  # округление до 1,5 ч
        self.assertEqual(hourly.calculate_cost(2.0), 800)
        self.assertEqual(hourly.calculate_cost(2.1), 1000)

    # 9. Фильтрация, сортировка и отчёт
    def test_09_filter_sort_report(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        cheap = self.shop.add_order(client.id, "fixed", "Дешёвая", 100, 1)
        self.shop.add_order(client.id, "fixed", "Дорогая", 5000, 1)
        self.shop.advance_order(cheap.id)
        self.assertEqual(len(self.shop.filter_by_status("в работе")), 1)
        self.assertEqual(self.shop.sorted_orders("cost")[0].service.title, "Дорогая")
        report = self.shop.report()
        self.assertEqual(report["total"], 5100.0)
        self.assertEqual(report["orders"], 2)
        self.assertEqual(report["paid"], 0.0)
        with self.assertRaises(ValidationError):
            self.shop.filter_by_status("неизвестный")

    # 10. Запрет двух клиентов с одинаковым телефоном
    def test_10_duplicate_phone(self):
        first = self.shop.add_client("Иванов Иван", "+996700000001")
        with self.assertRaises(ValidationError):
            self.shop.add_client("Другой клиент", "0700000001")
        second = self.shop.add_client("Сидоров Пётр", "+996700000003")
        with self.assertRaises(ValidationError):
            self.shop.update_client(second.id, "Сидоров Пётр", "996700000001")
        self.assertEqual(second.phone, "+996700000003")
        self.shop.update_client(first.id, "Иванов Иван", "+996700000001")

    # 11. Редактирование клиента и заказа, откат при ошибке проверки
    def test_11_edit_client_and_order(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена экрана", 2500, 1)
        self.shop.update_client(client.id, "Иванов Иван", "0555123456")
        self.shop.update_order(order.id, "hourly", "Диагностика", 400, 1.2)
        self.assertEqual(self.shop.clients[0].phone, "0555123456")
        self.assertEqual(self.shop.orders[0].service.title, "Диагностика")
        self.assertEqual(self.shop.orders[0].cost, 600)
        with self.assertRaises(ValidationError):
            self.shop.update_order(order.id, "fixed", "Плохая", -100, 1)
        self.assertEqual(self.shop.orders[0].service.title, "Диагностика")

    # 12. Выданный заказ нельзя редактировать и удалять
    def test_12_issued_order_locked(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена", 500, 1)
        for _ in range(3):
            self.shop.advance_order(order.id)
        with self.assertRaises(ValidationError):
            self.shop.update_order(order.id, "fixed", "Другая", 600, 1)
        with self.assertRaises(ValidationError):
            self.shop.delete_order(order.id)
        self.assertEqual(len(self.shop.orders), 1)

    # 13. Штучная услуга — только целое количество, почасовая — дробное
    def test_13_fixed_quantity_is_integer(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "fixed", "Замена экрана", 2500, 1.5)
        order = self.shop.add_order(client.id, "hourly", "Диагностика", 400, 1.2)
        self.assertEqual(order.cost, 600)
        fixed = self.shop.add_order(client.id, "fixed", "Замена", 100, 2)
        self.assertEqual(fixed.cost, 200)

    # 14. Слишком большие и неконечные числа
    def test_14_too_large_numbers(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "fixed", "Услуга", MAX_PRICE + 1, 1)
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "hourly", "Услуга", 100, MAX_QUANTITY + 1)
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "hourly", "Услуга", float("inf"), 1)
        with self.assertRaises(ValidationError):
            self.shop.add_order(client.id, "hourly", "Услуга", 100, float("nan"))

    # 15. Повторяющиеся номера в JSON-файле
    def test_15_duplicate_ids_rejected(self):
        self._write({
            "clients": [
                {"id": 1, "name": "Первый", "phone": "+996700000001"},
                {"id": 1, "name": "Второй", "phone": "+996700000004"},
            ],
            "orders": [],
        })
        with self.assertRaises(StorageError):
            Workshop(JsonStorage(self.path))

        self._write({
            "clients": [{"id": 1, "name": "Первый", "phone": "+996700000001"}],
            "orders": [
                {"id": 5, "client_id": 1, "service": {"kind": "fixed", "title": "A", "price": 10},
                 "quantity": 1, "status": "принят"},
                {"id": 5, "client_id": 1, "service": {"kind": "fixed", "title": "B", "price": 10},
                 "quantity": 1, "status": "принят"},
            ],
        })
        with self.assertRaises(StorageError):
            Workshop(JsonStorage(self.path))

        self._write({
            "clients": [{"id": 1, "name": "Первый", "phone": "+996700000001"}],
            "orders": [
                {"id": 5, "client_id": 99, "service": {"kind": "fixed", "title": "A", "price": 10},
                 "quantity": 1, "status": "принят"},
            ],
        })
        with self.assertRaises(StorageError):
            Workshop(JsonStorage(self.path))

    # 16. Резервная копия файла данных
    def test_16_backup_created(self):
        self.shop.add_client("Первый", "+996700000001")
        self.assertFalse(os.path.exists(self.storage.backup_path))
        self.shop.add_client("Второй", "+996700000004")
        self.assertTrue(os.path.exists(self.storage.backup_path))
        with open(self.storage.backup_path, encoding="utf-8") as file:
            backup = json.load(file)
        self.assertEqual(len(backup["clients"]), 1)
        self.assertEqual(backup["clients"][0]["name"], "Первый")

    # 17. Откат изменений в памяти, если сохранение не удалось
    def test_17_atomic_rollback(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена", 500, 1)

        def fail(_data):
            raise StorageError("Диск недоступен")

        self.shop._storage.save = fail

        with self.assertRaises(StorageError):
            self.shop.add_client("Новый", "+996700000005")
        self.assertEqual(len(self.shop.clients), 1)

        with self.assertRaises(StorageError):
            self.shop.update_client(client.id, "Другое имя", "+996700000005")
        self.assertEqual(client.name, "Иванов Иван")

        with self.assertRaises(StorageError):
            self.shop.update_order(order.id, "fixed", "Другая", 700, 2)
        self.assertEqual(order.service.title, "Замена")
        self.assertEqual(order.cost, 500)

        with self.assertRaises(StorageError):
            self.shop.advance_order(order.id)
        self.assertEqual(order.status, "принят")

        with self.assertRaises(StorageError):
            self.shop.delete_order(order.id)
        self.assertEqual(len(self.shop.orders), 1)

    # 18. Отмена заказа с причиной
    def test_18_cancel_order(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена", 500, 1)
        self.shop.cancel_order(order.id, "Клиент передумал")
        self.assertEqual(order.status, "отменён")
        self.assertEqual(order.cancel_reason, "Клиент передумал")
        self.assertEqual(self.shop.report()["total"], 0.0)
        self.assertEqual(self.shop.report()["by_status"]["отменён"], 1)
        with self.assertRaises(ValidationError):
            self.shop.advance_order(order.id)
        with self.assertRaises(ValidationError):
            self.shop.update_order(order.id, "fixed", "Другая", 600, 1)
        with self.assertRaises(ValidationError):
            self.shop.cancel_order(order.id, "Ещё раз")
        self.shop.delete_order(order.id)
        self.assertEqual(len(self.shop.orders), 0)

    # 19. Учёт оплаченных и неоплаченных заказов
    def test_19_paid_and_unpaid(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        first = self.shop.add_order(client.id, "fixed", "Замена", 1000, 1)
        second = self.shop.add_order(client.id, "fixed", "Ремонт", 500, 1)
        with self.assertRaises(ValidationError):
            self.shop.mark_order_paid(first.id)
        for _ in range(3):
            self.shop.advance_order(first.id)
            self.shop.advance_order(second.id)
        self.shop.mark_order_paid(first.id)
        with self.assertRaises(ValidationError):
            self.shop.mark_order_paid(first.id)
        report = self.shop.report()
        self.assertEqual(report["paid"], 1000.0)
        self.assertEqual(report["unpaid"], 500.0)
        self.assertEqual(report["issued"], 1500.0)

    # 20. Отчёт за период
    def test_20_report_period(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        january = self.shop.add_order(client.id, "fixed", "Январь", 100, 1)
        february = self.shop.add_order(client.id, "fixed", "Февраль", 200, 1)
        january._created = "2026-01-15 10:00"
        february._created = "2026-02-15 10:00"
        report = self.shop.report("2026-01-01", "2026-01-31")
        self.assertEqual(report["orders"], 1)
        self.assertEqual(report["total"], 100.0)
        report = self.shop.report("2026-02-01", "")
        self.assertEqual(report["orders"], 1)
        self.assertEqual(report["total"], 200.0)
        with self.assertRaises(ValidationError):
            self.shop.report("01.01.2026", "31.01.2026")
        with self.assertRaises(ValidationError):
            self.shop.report("2026-03-01", "2026-01-01")

    # 21. Поиск клиента по номеру телефона
    def test_21_find_client_by_phone(self):
        first = self.shop.add_client("Иванов Иван", "+996700000001")
        self.shop.add_client("Сидоров Пётр", "+996700000003")
        found = self.shop.find_clients_by_phone("700 000 001")
        self.assertEqual([c.id for c in found], [first.id])
        self.assertEqual(len(self.shop.find_clients_by_phone("996")), 2)
        with self.assertRaises(ValidationError):
            self.shop.find_clients_by_phone("70")

    # 22. Квитанция для клиента
    def test_22_receipt(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        order = self.shop.add_order(client.id, "fixed", "Замена экрана", 2500, 1)
        for _ in range(3):
            self.shop.advance_order(order.id)
        self.shop.mark_order_paid(order.id)
        text = self.shop.receipt(order.id)
        self.assertIn("КВИТАНЦИЯ № 1", text)
        self.assertIn("Иванов Иван", text)
        self.assertIn("2500.00 сом", text)
        self.assertIn("Оплата: оплачен", text)
        self.assertIn("Дата завершения", text)

    # 23. Новые поля сохраняются и загружаются
    def test_23_new_fields_reload(self):
        client = self.shop.add_client("Иванов Иван", "+996700000001")
        paid_order = self.shop.add_order(client.id, "fixed", "Оплаченный", 1000, 1)
        for _ in range(3):
            self.shop.advance_order(paid_order.id)
        self.shop.mark_order_paid(paid_order.id)
        cancelled = self.shop.add_order(client.id, "fixed", "Отменённый", 200, 1)
        self.shop.cancel_order(cancelled.id, "Нет запчастей")

        reloaded = Workshop(JsonStorage(self.path))
        paid = reloaded.get_order(paid_order.id)
        cancel = reloaded.get_order(cancelled.id)
        self.assertTrue(paid.paid)
        self.assertIsNotNone(paid.completed)
        self.assertEqual(cancel.status, "отменён")
        self.assertEqual(cancel.cancel_reason, "Нет запчастей")


if __name__ == "__main__":
    unittest.main()
