"""Консольное меню приложения «Система учёта заказов мастерской»."""

import os

from models import ValidationError, STATUSES
from service import Workshop
from storage import JsonStorage, StorageError

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "workshop.json")

MENU = """
===== МАСТЕРСКАЯ: УЧЁТ ЗАКАЗОВ =====
1. Добавить клиента
2. Оформить заказ
3. Показать все заказы
4. Найти заказы по имени клиента
5. Найти клиента по телефону
6. Фильтр заказов по статусу
7. Сортировка заказов
8. Перевести заказ на следующий статус
9. Отменить заказ
10. Удалить заказ
11. Отметить оплату
12. Отчёт (все заказы или период)
13. Квитанция
14. Редактировать клиента
15. Удалить клиента
16. Редактировать заказ
0. Выход
"""

YES_ANSWERS = ("да", "д", "yes", "y")


def ask_int(prompt: str) -> int:
    try:
        return int(input(prompt).strip())
    except ValueError:
        raise ValidationError("Нужно ввести целое число.")


def ask_float(prompt: str) -> float:
    try:
        return float(input(prompt).strip().replace(",", "."))
    except ValueError:
        raise ValidationError("Нужно ввести число.")


def ask_confirm(prompt: str) -> bool:
    """Задаёт вопрос «да/нет» и возвращает True только при согласии."""
    return input(prompt).strip().lower() in YES_ANSWERS


def ask_price(prompt: str) -> float:
    value = ask_float(prompt)
    if value <= 0:
        raise ValidationError("Цена должна быть больше нуля.")
    return value


def ask_quantity(prompt: str) -> float:
    value = ask_float(prompt)
    if value <= 0:
        raise ValidationError("Количество должно быть больше нуля.")
    return value


def show_orders(orders) -> None:
    if not orders:
        print("Ничего не найдено.")
        return
    for order in orders:
        print(order)


def add_client(shop: Workshop) -> None:
    name = input("Имя клиента: ")
    phone = input("Телефон: ")
    client = shop.add_client(name, phone)
    print("Добавлен клиент:", client)


def add_order(shop: Workshop) -> None:
    client_id = ask_int("Номер клиента: ")
    shop.get_client(client_id)  # сразу сообщаем, если клиента нет
    kind = input("Тип услуги (fixed - за штуку, hourly - за час): ").strip().lower()
    title = input("Название услуги: ")
    price = ask_price("Цена (сом): ")
    quantity = ask_quantity("Количество (штук или часов): ")
    description = input("Комментарий (необязательно): ")
    order = shop.add_order(client_id, kind, title, price, quantity, description)
    print("Оформлен:", order)


def find_orders(shop: Workshop) -> None:
    show_orders(shop.find_orders_by_client_name(input("Часть имени клиента: ")))


def find_clients(shop: Workshop) -> None:
    clients = shop.find_clients_by_phone(input("Цифры телефона: "))
    if not clients:
        print("Клиенты не найдены.")
        return
    for client in clients:
        print(client)
        show_orders([o for o in shop.orders if o.client_id == client.id])


def filter_orders(shop: Workshop) -> None:
    print("Статусы:", ", ".join(STATUSES))
    show_orders(shop.filter_by_status(input("Статус: ").strip().lower()))


def sort_orders(shop: Workshop) -> None:
    by = input("Сортировать по (cost / date / id): ").strip().lower()
    show_orders(shop.sorted_orders(by))


def advance(shop: Workshop) -> None:
    status = shop.advance_order(ask_int("Номер заказа: "))
    print("Новый статус:", status)


def cancel(shop: Workshop) -> None:
    order = shop.get_order(ask_int("Номер заказа: "))
    print("Отменяемый заказ:", order)
    reason = input("Причина отмены: ")
    order = shop.cancel_order(order.id, reason)
    print("Заказ отменён:", order)


def delete(shop: Workshop) -> None:
    order = shop.get_order(ask_int("Номер заказа: "))
    print("Удаляемый заказ:", order)
    if not ask_confirm("Подтвердить удаление? (да/нет): "):
        print("Удаление отменено.")
        return
    shop.delete_order(order.id)
    print("Заказ удалён.")


def mark_paid(shop: Workshop) -> None:
    order = shop.mark_order_paid(ask_int("Номер заказа: "))
    print("Оплата отмечена:", order)


def report(shop: Workshop) -> None:
    start = input("Начало периода (ГГГГ-ММ-ДД, пусто - все): ")
    end = input("Конец периода (ГГГГ-ММ-ДД, пусто - все): ")
    data = shop.report(start, end)
    if data["start"] or data["end"]:
        print(f"Период: {data['start'] or 'начало'} - {data['end'] or 'сегодня'}")
    print(f"Клиентов: {data['clients']}, заказов: {data['orders']}")
    for status, count in data["by_status"].items():
        print(f"  {status}: {count}")
    print(f"Общая сумма заказов: {data['total']:.2f} сом")
    print(f"Выдано на сумму: {data['issued']:.2f} сом")
    print(f"Оплачено: {data['paid']:.2f} сом")
    print(f"Не оплачено: {data['unpaid']:.2f} сом")


def receipt(shop: Workshop) -> None:
    print(shop.receipt(ask_int("Номер заказа: ")))


def edit_client(shop: Workshop) -> None:
    client_id = ask_int("Номер клиента: ")
    name = input("Новое имя: ")
    phone = input("Новый телефон: ")
    client = shop.update_client(client_id, name, phone)
    print("Изменён клиент:", client)


def remove_client(shop: Workshop) -> None:
    client = shop.get_client(ask_int("Номер клиента: "))
    print("Удаляемый клиент:", client)
    if not ask_confirm("Подтвердить удаление? (да/нет): "):
        print("Удаление отменено.")
        return
    shop.delete_client(client.id)
    print("Клиент удалён.")


def edit_order(shop: Workshop) -> None:
    order_id = ask_int("Номер заказа: ")
    kind = input("Новый тип услуги (fixed - за штуку, hourly - за час): ").strip().lower()
    title = input("Новое название услуги: ")
    price = ask_price("Новая цена (сом): ")
    quantity = ask_quantity("Новое количество (штук или часов): ")
    description = input("Новый комментарий (необязательно): ")
    order = shop.update_order(
        order_id, kind, title, price, quantity, description
    )
    print("Изменён:", order)


ACTIONS = {
    "1": add_client, "2": add_order, "3": lambda s: show_orders(s.orders),
    "4": find_orders, "5": find_clients, "6": filter_orders, "7": sort_orders,
    "8": advance, "9": cancel, "10": delete, "11": mark_paid, "12": report,
    "13": receipt, "14": edit_client, "15": remove_client, "16": edit_order,
}


def main() -> None:
    try:
        shop = Workshop(JsonStorage(DATA_FILE))
    except StorageError as error:
        print("Ошибка данных:", error)
        return

    while True:
        print(MENU)
        choice = input("Выберите пункт: ").strip()
        if choice == "0":
            print("До свидания!")
            break
        action = ACTIONS.get(choice)
        if action is None:
            print("Нет такого пункта меню.")
            continue
        try:
            action(shop)
        except (ValidationError, StorageError) as error:
            print("Ошибка:", error)


if __name__ == "__main__":
    main()
