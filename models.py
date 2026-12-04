"""Модели предметной области: клиенты, услуги, заказы.

Применяемые принципы ООП:
  * инкапсуляция  - защищённые атрибуты и свойства с проверкой данных;
  * наследование  - FixedService и HourlyService наследуют Service;
  * полиморфизм   - метод calculate_cost() по-разному считает стоимость.
"""

import math
from datetime import datetime

# Допустимые статусы заказа по порядку выполнения
STATUSES = ["принят", "в работе", "готов", "выдан", "отменён"]

# Предельные значения защищают от случайных и слишком больших чисел
MAX_PRICE = 10_000_000.0
MAX_QUANTITY = 1000.0


class ValidationError(ValueError):
    """Ошибка проверки пользовательских данных."""


def phone_digits(value: str) -> str:
    """Возвращает только цифры номера телефона."""
    return "".join(ch for ch in (value or "") if ch.isdigit())


def phone_key(value: str) -> str:
    """Последние 9 цифр — одинаковый номер в разных форматах."""
    digits = phone_digits(value)
    return digits[-9:] if len(digits) >= 9 else digits


class Client:
    """Клиент мастерской."""

    def __init__(self, client_id: int, name: str, phone: str):
        self._id = client_id
        self.name = name      # проходит через setter с проверкой
        self.phone = phone

    @property
    def id(self) -> int:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        value = (value or "").strip()
        if len(value) < 2:
            raise ValidationError("Имя клиента не может быть пустым или короче 2 символов.")
        if len(value) > 100:
            raise ValidationError("Имя клиента слишком длинное (не более 100 символов).")
        self._name = value

    @property
    def phone(self) -> str:
        return self._phone

    @phone.setter
    def phone(self, value: str) -> None:
        value = (value or "").strip()
        allowed = set("0123456789+()- ")
        if any(ch not in allowed for ch in value):
            raise ValidationError(
                "Телефон может содержать только цифры, пробелы, знаки +, -, скобки."
            )
        digits = phone_digits(value)
        valid = (
            len(digits) == 9
            or (len(digits) == 10 and digits.startswith("0"))
            or (len(digits) == 12 and digits.startswith("996"))
        )
        if not valid:
            raise ValidationError(
                "Телефон должен содержать 9 цифр, 10 цифр с ведущим нулём "
                "или 12 цифр с кодом 996."
            )
        self._phone = value

    @property
    def phone_key(self) -> str:
        """Номер без форматирования — для проверки дубликатов."""
        return phone_key(self._phone)

    def to_dict(self) -> dict:
        return {"id": self._id, "name": self._name, "phone": self._phone}

    @staticmethod
    def from_dict(data: dict) -> "Client":
        return Client(data["id"], data["name"], data["phone"])

    def __str__(self) -> str:
        return f"[{self._id}] {self._name}, тел. {self._phone}"


class Service:
    """Базовый класс услуги мастерской (абстрактный по смыслу)."""

    kind = "base"

    def __init__(self, title: str, price: float):
        self.title = title
        self.price = price

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        value = (value or "").strip()
        if not value:
            raise ValidationError("Название услуги не может быть пустым.")
        if len(value) > 120:
            raise ValidationError("Название услуги слишком длинное (не более 120 символов).")
        self._title = value

    @property
    def price(self) -> float:
        return self._price

    @price.setter
    def price(self, value: float) -> None:
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValidationError("Цена должна быть числом.")
        if not math.isfinite(value):
            raise ValidationError("Цена должна быть конечным числом.")
        if value <= 0:
            raise ValidationError("Цена должна быть больше нуля.")
        if value > MAX_PRICE:
            raise ValidationError(
                f"Цена слишком большая: не более {MAX_PRICE:.0f} сом."
            )
        self._price = value

    def check_quantity(self, quantity: float) -> float:
        """Проверяет количество для конкретного типа услуги."""
        try:
            quantity = float(quantity)
        except (TypeError, ValueError):
            raise ValidationError("Количество должно быть числом.")
        if not math.isfinite(quantity):
            raise ValidationError("Количество должно быть конечным числом.")
        if quantity <= 0:
            raise ValidationError("Количество должно быть больше нуля.")
        if quantity > MAX_QUANTITY:
            raise ValidationError(
                f"Количество слишком большое: не более {MAX_QUANTITY:g}."
            )
        return quantity

    def calculate_cost(self, quantity: float) -> float:
        raise NotImplementedError("Метод должен быть переопределён в наследнике.")

    def to_dict(self) -> dict:
        return {"kind": self.kind, "title": self._title, "price": self._price}

    @staticmethod
    def from_dict(data: dict) -> "Service":
        kind = data.get("kind")
        if kind == "fixed":
            return FixedService(data["title"], data["price"])
        if kind == "hourly":
            return HourlyService(data["title"], data["price"])
        raise ValidationError(f"Неизвестный тип услуги: {kind}")


class FixedService(Service):
    """Услуга с фиксированной ценой за единицу (например, замена экрана)."""

    kind = "fixed"

    def check_quantity(self, quantity: float) -> float:
        quantity = super().check_quantity(quantity)
        if not quantity.is_integer():
            raise ValidationError(
                "Для штучной услуги количество должно быть целым числом."
            )
        return quantity

    def calculate_cost(self, quantity: float) -> float:
        quantity = self.check_quantity(quantity)
        return round(self._price * quantity, 2)


class HourlyService(Service):
    """Почасовая услуга: цена за час, часы округляются вверх до 0,5 ч."""

    kind = "hourly"

    def calculate_cost(self, quantity: float) -> float:
        quantity = self.check_quantity(quantity)
        rounded = -(-quantity * 2 // 1) / 2  # округление вверх до 0,5
        return round(self._price * rounded, 2)


class Order:
    """Заказ клиента мастерской."""

    def __init__(self, order_id: int, client_id: int, service: Service,
                 quantity: float, description: str = "",
                 status: str = "принят", created: str = None,
                 paid: bool = False, completed: str = None,
                 cancel_reason: str = ""):
        self._id = order_id
        self._client_id = client_id
        self._service = service
        self._paid = bool(paid)
        self._completed = completed
        self._cancel_reason = cancel_reason or ""
        self.quantity = quantity
        self.description = description
        self.status = status
        self._created = created or datetime.now().strftime("%Y-%m-%d %H:%M")

    @property
    def id(self) -> int:
        return self._id

    @property
    def client_id(self) -> int:
        return self._client_id

    @property
    def service(self) -> Service:
        return self._service

    @service.setter
    def service(self, value: Service) -> None:
        if not isinstance(value, Service):
            raise ValidationError("Услуга должна быть объектом Service.")
        if hasattr(self, "_quantity"):
            value.check_quantity(self._quantity)
        self._service = value

    @property
    def created(self) -> str:
        return self._created

    @property
    def quantity(self) -> float:
        return self._quantity

    @quantity.setter
    def quantity(self, value: float) -> None:
        self._quantity = self._service.check_quantity(value)

    @property
    def status(self) -> str:
        return self._status

    @status.setter
    def status(self, value: str) -> None:
        if value not in STATUSES:
            raise ValidationError(f"Недопустимый статус. Доступно: {', '.join(STATUSES)}.")
        self._status = value

    @property
    def paid(self) -> bool:
        return self._paid

    @property
    def completed(self) -> str:
        return self._completed

    @property
    def cancel_reason(self) -> str:
        return self._cancel_reason

    @property
    def cost(self) -> float:
        # полиморфный вызов: считает FixedService или HourlyService
        return self._service.calculate_cost(self._quantity)

    def advance_status(self) -> str:
        """Переводит заказ на следующий статус."""
        if self._status == "отменён":
            raise ValidationError("Отменённый заказ нельзя переводить дальше.")
        index = STATUSES.index(self._status)
        if self._status == "выдан":
            raise ValidationError("Заказ уже выдан, дальше менять статус нельзя.")
        self.status = STATUSES[index + 1]
        if self._status == "выдан":
            self._completed = datetime.now().strftime("%Y-%m-%d %H:%M")
        return self._status

    def cancel(self, reason: str) -> None:
        """Отменяет заказ с указанием причины."""
        if self._status == "отменён":
            raise ValidationError("Заказ уже отменён.")
        if self._status == "выдан":
            raise ValidationError("Нельзя отменить выданный заказ.")
        reason = (reason or "").strip()
        if len(reason) < 3:
            raise ValidationError("Укажите причину отмены (не короче 3 символов).")
        if len(reason) > 200:
            raise ValidationError("Причина отмены слишком длинная (не более 200 символов).")
        self._status = "отменён"
        self._cancel_reason = reason
        self._completed = None

    def mark_paid(self) -> None:
        """Отмечает оплату выданного заказа."""
        if self._status != "выдан":
            raise ValidationError("Оплату можно отметить только для выданного заказа.")
        if self._paid:
            raise ValidationError("Заказ уже оплачен.")
        self._paid = True

    def to_dict(self) -> dict:
        return {
            "id": self._id,
            "client_id": self._client_id,
            "service": self._service.to_dict(),
            "quantity": self._quantity,
            "description": self.description,
            "status": self._status,
            "created": self._created,
            "paid": self._paid,
            "completed": self._completed,
            "cancel_reason": self._cancel_reason,
        }

    @staticmethod
    def from_dict(data: dict) -> "Order":
        return Order(
            data["id"], data["client_id"], Service.from_dict(data["service"]),
            data["quantity"], data.get("description", ""),
            data["status"], data.get("created"),
            data.get("paid", False), data.get("completed"),
            data.get("cancel_reason", ""),
        )

    def __str__(self) -> str:
        text = (f"Заказ №{self._id} | клиент {self._client_id} | {self._service.title} "
                f"x {self._quantity:g} | {self.cost:.2f} сом | {self._status}")
        if self._completed:
            text += f" | завершён {self._completed}"
        if self._status == "выдан":
            text += " | оплачен" if self._paid else " | не оплачен"
        if self._cancel_reason:
            text += f" | причина: {self._cancel_reason}"
        return text
