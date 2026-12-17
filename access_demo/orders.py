"""Fictional order history for the two demo profiles, as of 18 December 2026."""

import json
import sqlite3

# The prices below are per unit, in whole rubles.
_PRODUCTS = {
    "headphones": ("Наушники Aero H4", 12_990),
    "keyboard": ("Клавиатура Slate K75", 8_490),
    "camera": ("Камера Luma C2", 34_900),
    "speaker": ("Колонка Echo S3", 5_990),
    "watch": ("Часы Tempo 2", 9_990),
    "mouse": ("Мышь Air M5", 3_690),
    "earbuds": ("Наушники Mini Buds", 6_490),
    "gamepad": ("Геймпад Axis G1", 4_290),
    "backpack": ("Рюкзак Metro 18", 4_990),
    "monitor": ("Монитор Frame 27", 25_490),
    "phone": ("Смартфон Nova X6", 39_990),
    "charger": ("Зарядное устройство Volt 65", 2_690),
}

_HOME_1 = ("Курьер", "Ладоград, ул. Сосновая, 14")
_PICKUP_1 = ("Пункт выдачи", "Ладоград, пр. Маяков, 8")
_HOME_2 = ("Курьер", "Светлогорье, ул. Тихая, 11")
_PICKUP_2 = ("Пункт выдачи", "Светлогорье, ул. Облачная, 7")
_CARD_1 = "Карта •• 1201"
_CARD_2 = "Карта •• 4502"

# Each extra line is (name, quantity, unit price).
_ALICE = [
    (101, "2026-12-17", "transit", "2026-12-19", _HOME_1, _CARD_1, "headphones",
     "Подарить в субботу", [("Чехол для наушников", 1, 1_290)]),
    (102, "2026-12-16", "ready", "2026-12-18", _PICKUP_1, "СБП", "keyboard",
     "Раскладка RU/EN", []),
    (103, "2026-12-15", "processing", "2026-12-22", _HOME_1, _CARD_1, "camera",
     "Позвонить за час до доставки", [("Карта памяти 128 ГБ", 2, 1_890), ("Ремень для камеры", 1, 790)]),
    (104, "2026-12-10", "delivered", "2026-12-12", _PICKUP_1, "СБП", "speaker",
     "Подарочная упаковка", []),
    (105, "2026-12-04", "cancelled", "", _HOME_1, _CARD_1, "watch",
     "Отмена до отправки", []),
    (106, "2026-11-28", "delivered", "2026-11-30", _PICKUP_1, _CARD_1, "mouse",
     "Для домашнего офиса", [("Коврик для мыши", 1, 890)]),
    (107, "2026-11-18", "delivered", "2026-11-21", _HOME_1, _CARD_1, "monitor",
     "Доставка после 18 часов", [("Кабель DisplayPort", 1, 990)]),
    (108, "2026-11-02", "delivered", "2026-11-04", _PICKUP_1, "СБП", "backpack",
     "Отделение для ноутбука 15″", []),
    (109, "2026-10-25", "delivered", "2026-10-27", _PICKUP_1, _CARD_1, "charger",
     "Комплект для поездки", [("Кабель USB-C, 1 м", 2, 590)]),
    (110, "2026-10-15", "cancelled", "", _PICKUP_1, "СБП", "gamepad",
     "Возврат оплаты по СБП", []),
    (111, "2026-09-11", "delivered", "2026-09-13", _HOME_1, "СБП", "earbuds",
     "Сменные амбушюры в комплекте", []),
    (112, "2026-08-03", "delivered", "2026-08-06", _HOME_1, _CARD_1, "phone",
     "Память 256 ГБ", [("Защитное стекло", 1, 790), ("Прозрачный чехол", 1, 1_090)]),
]

_BORIS = [
    (202, "2026-12-18", "processing", "2026-12-21", _PICKUP_2, "СБП", "watch",
     "Ремешок графитового цвета", [("Сменный ремешок", 1, 1_190)]),
    (203, "2026-12-17", "transit", "2026-12-20", _HOME_2, _CARD_2, "gamepad",
     "Позвонить перед доставкой", [("Аккумулятор для геймпада", 2, 850)]),
    (204, "2026-12-15", "ready", "2026-12-17", _PICKUP_2, _CARD_2, "earbuds",
     "Для тренировок", []),
    (205, "2026-12-11", "delivered", "2026-12-13", _PICKUP_2, "СБП", "mouse",
     "Беспроводная версия", []),
    (206, "2026-12-07", "cancelled", "", _HOME_2, _CARD_2, "camera",
     "Отмена по запросу покупателя", [("Мини-штатив", 1, 1_590)]),
    (207, "2026-11-21", "delivered", "2026-11-23", _HOME_2, _CARD_2, "speaker",
     "Доставка с 10 до 14 часов", [("Аудиокабель 3,5 мм", 1, 490)]),
    (208, "2026-11-09", "delivered", "2026-11-12", _PICKUP_2, "СБП", "phone",
     "Память 256 ГБ", [("Чехол-книжка", 1, 1_490)]),
    (209, "2026-10-22", "delivered", "2026-10-24", _PICKUP_2, _CARD_2, "keyboard",
     "Тихие переключатели", [("Подставка для запястий", 1, 1_190)]),
    (210, "2026-10-03", "delivered", "2026-10-06", _HOME_2, _CARD_2, "headphones",
     "Без подарочной упаковки", []),
    (211, "2026-09-17", "delivered", "2026-09-19", _HOME_2, "СБП", "monitor",
     "Передать лично", [("Кронштейн для монитора", 1, 3_190), ("Кабель HDMI", 2, 690)]),
    (212, "2026-09-05", "delivered", "2026-09-07", _PICKUP_2, _CARD_2, "charger",
     "Второй адаптер для офиса", []),
    (213, "2026-08-18", "delivered", "2026-08-21", _PICKUP_2, "СБП", "backpack",
     "Цвет графит", [("Органайзер для проводов", 1, 950)]),
]


def _rows():
    for owner, orders in ((1, _ALICE), (2, _BORIS)):
        for number, created, status, date, destination, payment, product, note, extras in orders:
            title, price = _PRODUCTS[product]
            items = [{"name": title, "qty": 1, "price": price}]
            items.extend({"name": n, "qty": q, "price": p} for n, q, p in extras)
            tracking = f"DEMO-{number:06d}" if status not in ("processing", "cancelled") else ""
            yield (number, owner, note, product, created, status, date, *destination,
                   tracking, payment, json.dumps(items, ensure_ascii=False))


def open_db() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    with db:
        db.execute("""CREATE TABLE orders(
            id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, note TEXT, product TEXT,
            created TEXT, status TEXT, delivery_date TEXT, delivery TEXT, address TEXT,
            tracking TEXT, payment TEXT, items TEXT
        )""")
        db.executemany("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", _rows())
        # The simulated support desk covers both fictional accounts.
        db.execute("CREATE VIEW demo_support AS SELECT * FROM orders WHERE owner IN (1, 2)")
    db.execute("PRAGMA query_only=ON")
    return db


def _card(row: sqlite3.Row) -> dict:
    card = dict(row)
    items = json.loads(row["items"])
    card["items"] = items
    card["title"] = items[0]["name"]
    card["total"] = sum(item["price"] * item["qty"] for item in items)
    return card


def orders_for(db: sqlite3.Connection, owner: int) -> list[dict]:
    rows = db.execute("SELECT * FROM orders WHERE owner=? ORDER BY created DESC, id DESC", (owner,))
    return [_card(row) for row in rows]


def support_orders(db: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = db.execute("SELECT * FROM demo_support WHERE owner=? ORDER BY created DESC, id DESC", (user_id,))
    return [_card(row) for row in rows]
