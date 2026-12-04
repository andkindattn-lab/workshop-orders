"""Класс Workshop: бизнес-логика мастерской (клиенты, заказы, отчёты)."""

from datetime import datetime

from models import (Client, Order, FixedService, HourlyService,
                    Service, ValidationError, STATUSES, phone_digits, phone_key)
from storage import JsonStorage, StorageError


class Workshop:
    """Управляет клиентами и заказами и сохраняет их через JsonStorage."""

    def __init__(self, storage: JsonStorage):
        self._storage = storage
        self.clients: list[Client] = []
        self.orders: list[Order] = []
        self._next_client_id = 1
        self._next_order_id = 1
        self.load()

    # ---------- загрузка и сохранение ----------
    def load(self) -> None:
        data = self._storage.load()
        try:
            self.clients = [Client.from_dict(c) for c in data["clients"]]
            self.orders = [Order.from_dict(o) for o in data["orders"]]
        except (KeyError, TypeError, ValidationError) as error:
            raise StorageError(f"Некорректные данные в файле: {error}")

        self._check_integrity(data.get("meta", {}))

        # Счётчики номеров сохраняются в файле, поэтому удалённые номера
        # не выдаются повторно. Для старых файлов без счётчиков они
        # вычисляются по максимальному существующему номеру.
        meta = data.get("meta", {})
        max_client = max((c.id for c in self.clients), default=0)
        max_order = max((o.id for o in self.orders), default=0)
        try:
            self._next_client_id = max(int(meta.get("next_client_id", 0)), max_client + 1)
            self._next_order_id = max(int(meta.get("next_order_id", 0)), max_order + 1)
        except (TypeError, ValueError):
            raise StorageError("Неверные счётчики номеров в файле данных.")

    def _check_integrity(self, meta: dict) -> None:
        """Проверяет уникальность номеров, телефонов и ссылки заказов."""
        client_ids = [c.id for c in self.clients]
        if len(set(client_ids)) != len(client_ids):
            raise StorageError("В файле повторяются номера клиентов.")
        order_ids = [o.id for o in self.orders]
        if len(set(order_ids)) != len(order_ids):
            raise StorageError("В файле повторяются номера заказов.")
        phones = [c.phone_key for c in self.clients]
        if len(set(phones)) != len(phones):
            raise StorageError("В файле повторяются номера телефонов клиентов.")
        known = set(client_ids)
        for order in self.orders:
            if order.client_id not in known:
                raise StorageError(
                    f"Заказ №{order.id} ссылается на несуществующего клиента."
                )
        if not isinstance(meta, dict):
            raise StorageError("Неверный служебный раздел meta в файле данных.")

    def save(self) -> None:
        self._storage.save({
            "meta": {
                "next_client_id": self._next_client_id,
                "next_order_id": self._next_order_id,
            },
            "clients": [c.to_dict() for c in self.clients],
            "orders": [o.to_dict() for o in self.orders],
        })

    def _save_rollback(self, rollback) -> None:
        """Сохраняет данные, а при ошибке возвращает состояние в памяти."""
        try:
            self.save()
        except Exception:
            rollback()
            raise

    # ---------- клиенты ----------
    def _check_phone_unique(self, phone: str, exclude_id: int = None) -> None:
        key = phone_key(phone)
        for client in self.clients:
            if client.phone_key == key and client.id != exclude_id:
                raise ValidationError(
                    f"Клиент с таким телефоном уже есть: {client}"
                )

    def add_client(self, name: str, phone: str) -> Client:
        client = Client(self._next_client_id, name, phone)
        self._check_phone_unique(phone)
        self.clients.append(client)
        self._next_client_id += 1

        def rollback():
            self.clients.pop()
            self._next_client_id -= 1

        self._save_rollback(rollback)
        return client

    def update_client(self, client_id: int, name: str, phone: str) -> Client:
        client = self.get_client(client_id)
        # Сначала проверяем новые значения на временном объекте,
        # чтобы при ошибке не изменить существующую запись частично.
        validated = Client(client.id, name, phone)
        self._check_phone_unique(phone, exclude_id=client.id)
        old_name, old_phone = client._name, client._phone
        client._name = validated.name
        client._phone = validated.phone

        def rollback():
            client._name = old_name
            client._phone = old_phone

        self._save_rollback(rollback)
        return client

    def delete_client(self, client_id: int) -> None:
        client = self.get_client(client_id)
        if any(order.client_id == client_id for order in self.orders):
            raise ValidationError(
                "Нельзя удалить клиента, у которого есть заказы. "
                "Сначала удалите его заказы."
            )
        index = self.clients.index(client)
        self.clients.remove(client)
        self._save_rollback(lambda: self.clients.insert(index, client))

    def get_client(self, client_id: int) -> Client:
        for client in self.clients:
            if client.id == client_id:
                return client
        raise ValidationError(f"Клиент с номером {client_id} не найден.")

    def find_clients_by_phone(self, text: str) -> list[Client]:
        digits = phone_digits(text)
        if len(digits) < 3:
            raise ValidationError("Введите не менее трёх цифр номера телефона.")
        return [
            c for c in self.clients
            if digits in phone_digits(c.phone) or digits in c.phone_key
        ]

    # ---------- заказы ----------
    @staticmethod
    def _make_service(kind: str, title: str, price: float) -> Service:
        if kind == "fixed":
            return FixedService(title, price)
        if kind == "hourly":
            return HourlyService(title, price)
        raise ValidationError("Тип услуги: fixed (фиксированная) или hourly (почасовая).")

    def add_order(self, client_id: int, kind: str, title: str, price: float,
                  quantity: float, description: str = "") -> Order:
        self.get_client(client_id)  # проверка, что клиент существует
        service = self._make_service(kind, title, price)
        order = Order(self._next_order_id, client_id, service, quantity, description)
        self.orders.append(order)
        self._next_order_id += 1

        def rollback():
            self.orders.pop()
            self._next_order_id -= 1

        self._save_rollback(rollback)
        return order

    def update_order(self, order_id: int, kind: str, title: str, price: float,
                     quantity: float, description: str = "") -> Order:
        order = self.get_order(order_id)
        if order.status == "выдан":
            raise ValidationError(
                "Нельзя изменять выданный заказ: он входит в финансовую отчётность."
            )
        if order.status == "отменён":
            raise ValidationError("Нельзя изменять отменённый заказ.")
        service = self._make_service(kind, title, price)
        # Временный объект проверяет количество до изменения заказа.
        validated = Order(order.id, order.client_id, service, quantity,
                          description, order.status, order.created,
                          order.paid, order.completed, order.cancel_reason)
        old_service = order._service
        old_quantity = order._quantity
        old_description = order.description
        order._service = validated.service
        order._quantity = validated.quantity
        order.description = validated.description

        def rollback():
            order._service = old_service
            order._quantity = old_quantity
            order.description = old_description

        self._save_rollback(rollback)
        return order

    def get_order(self, order_id: int) -> Order:
        for order in self.orders:
            if order.id == order_id:
                return order
        raise ValidationError(f"Заказ с номером {order_id} не найден.")

    def advance_order(self, order_id: int) -> str:
        order = self.get_order(order_id)
        old_status, old_completed = order._status, order._completed
        status = order.advance_status()

        def rollback():
            order._status = old_status
            order._completed = old_completed

        self._save_rollback(rollback)
        return status

    def cancel_order(self, order_id: int, reason: str) -> Order:
        order = self.get_order(order_id)
        old_status, old_reason = order._status, order._cancel_reason
        order.cancel(reason)

        def rollback():
            order._status = old_status
            order._cancel_reason = old_reason

        self._save_rollback(rollback)
        return order

    def mark_order_paid(self, order_id: int) -> Order:
        order = self.get_order(order_id)
        order.mark_paid()
        self._save_rollback(lambda: setattr(order, "_paid", False))
        return order

    def delete_order(self, order_id: int) -> None:
        order = self.get_order(order_id)
        if order.status == "выдан":
            raise ValidationError(
                "Нельзя удалить выданный заказ: он входит в финансовую отчётность."
            )
        index = self.orders.index(order)
        self.orders.remove(order)
        self._save_rollback(lambda: self.orders.insert(index, order))

    # ---------- поиск, фильтрация, сортировка ----------
    def find_orders_by_client_name(self, text: str) -> list[Order]:
        text = text.strip().lower()
        if not text:
            raise ValidationError("Введите часть фамилии или имени клиента.")
        ids = {c.id for c in self.clients if text in c.name.lower()}
        return [o for o in self.orders if o.client_id in ids]

    def filter_by_status(self, status: str) -> list[Order]:
        if status not in STATUSES:
            raise ValidationError(f"Недопустимый статус. Доступно: {', '.join(STATUSES)}.")
        return [o for o in self.orders if o.status == status]

    def sorted_orders(self, by: str = "cost", reverse: bool = True) -> list[Order]:
        keys = {
            "cost": lambda o: o.cost,
            "date": lambda o: o.created,
            "id": lambda o: o.id,
        }
        if by not in keys:
            raise ValidationError("Сортировка возможна по: cost, date, id.")
        return sorted(self.orders, key=keys[by], reverse=reverse)

    # ---------- отчёт и квитанция ----------
    @staticmethod
    def _check_date(value: str, label: str) -> str:
        value = (value or "").strip()
        if not value:
            return ""
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            raise ValidationError(f"{label} укажите в формате ГГГГ-ММ-ДД.")
        return value

    def report(self, start: str = "", end: str = "") -> dict:
        start = self._check_date(start, "Начало периода")
        end = self._check_date(end, "Конец периода")
        if start and end and start > end:
            raise ValidationError("Начало периода не может быть позже конца.")
        orders = [
            o for o in self.orders
            if (not start or o.created[:10] >= start)
            and (not end or o.created[:10] <= end)
        ]
        by_status = {s: 0 for s in STATUSES}
        for order in orders:
            by_status[order.status] += 1
        active = [o for o in orders if o.status != "отменён"]
        issued = [o for o in orders if o.status == "выдан"]
        return {
            "clients": len(self.clients),
            "orders": len(orders),
            "by_status": by_status,
            "total": round(sum(o.cost for o in active), 2),
            "issued": round(sum(o.cost for o in issued), 2),
            "paid": round(sum(o.cost for o in active if o.paid), 2),
            "unpaid": round(sum(o.cost for o in issued if not o.paid), 2),
            "start": start,
            "end": end,
        }

    def receipt(self, order_id: int) -> str:
        order = self.get_order(order_id)
        client = self.get_client(order.client_id)
        lines = [
            "МАСТЕРСКАЯ «ЦИФРОВАЯ ТЕХНИКА»",
            "КВИТАНЦИЯ № %d" % order.id,
            "Дата приёма: %s" % order.created,
            "Клиент: %s" % client.name,
            "Телефон: %s" % client.phone,
            "Услуга: %s" % order.service.title,
            "Количество: %g" % order.quantity,
            "Стоимость: %.2f сом" % order.cost,
            "Статус: %s" % order.status,
        ]
        if order.completed:
            lines.append("Дата завершения: %s" % order.completed)
        if order.status == "выдан":
            lines.append("Оплата: %s" % ("оплачен" if order.paid else "не оплачен"))
        if order.cancel_reason:
            lines.append("Причина отмены: %s" % order.cancel_reason)
        lines.append("Подпись приёмщика: ____________________")
        return "\n".join(lines)
