import os
import random
from datetime import datetime, timedelta
from decimal import Decimal

import psycopg


PG_CONFIG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", "5432")),
    "dbname": os.getenv("PG_DB", "source_db"),
    "user": os.getenv("PG_USER", "app_user"),
    "password": os.getenv("PG_PASSWORD", "app_pass"),
}

CUSTOMERS_COUNT = int(os.getenv("CUSTOMERS_COUNT", "100000"))
ORDERS_COUNT = int(os.getenv("ORDERS_COUNT", "550000"))
BATCH_SIZE = int(os.getenv("GEN_BATCH_SIZE", "10000"))

FIRST_NAMES = [
    "Иван", "Петр", "Мария", "Анна", "Олег", "Сергей", "Алексей",
    "Дмитрий", "Наталья", "Елена", "Ольга", "Татьяна", "Максим",
    "Егор", "Виктор", "Павел", "Ирина", "Светлана"
]

LAST_NAMES = [
    "Иванов", "Петров", "Сидоров", "Смирнов", "Кузнецов", "Попов",
    "Васильев", "Новиков", "Федоров", "Морозов", "Волков",
    "Соловьев", "Зайцев", "Павлов", "Семенов"
]

PRODUCTS = [
    "Ноутбук", "Мышь", "Клавиатура", "Монитор", "Смартфон",
    "Наушники", "Принтер", "SSD", "Веб-камера", "Колонки",
    "Планшет", "Роутер", "Видеокарта", "Оперативная память",
    "Жесткий диск", "Микрофон", "Док-станция", "ИБП"
]

STATUSES = ["pending", "completed", "shipped", "cancelled", "processing"]


def random_name():
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def random_email(i: int):
    return f"user{i}@example.com"


def random_ts():
    now = datetime.utcnow()
    delta_days = random.randint(0, 365)
    delta_seconds = random.randint(0, 24 * 60 * 60 - 1)
    return now - timedelta(days=delta_days, seconds=delta_seconds)


def generate_customer_rows(start_idx: int, count: int):
    rows = []
    for i in range(start_idx, start_idx + count):
        created = random_ts()
        rows.append((
            random_name(),
            random_email(i),
            created,
            created
        ))
    return rows


def generate_order_rows(count: int, max_customer_id: int):
    rows = []
    for _ in range(count):
        created = random_ts()
        amount = Decimal(str(round(random.uniform(300, 250000), 2)))
        rows.append((
            random.randint(1, max_customer_id),
            random.choice(PRODUCTS),
            amount,
            random.choice(STATUSES),
            created,
            created
        ))
    return rows


def insert_customers(conn):
    inserted = 0
    while inserted < CUSTOMERS_COUNT:
        chunk = min(BATCH_SIZE, CUSTOMERS_COUNT - inserted)
        rows = generate_customer_rows(inserted + 1, chunk)

        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO customers (name, email, created_at, updated_at)
                VALUES (%s, %s, %s, %s)
                """,
                rows
            )
        conn.commit()
        inserted += chunk
        print(f"Customers inserted: {inserted}/{CUSTOMERS_COUNT}")


def insert_orders(conn, max_customer_id):
    inserted = 0
    while inserted < ORDERS_COUNT:
        chunk = min(BATCH_SIZE, ORDERS_COUNT - inserted)
        rows = generate_order_rows(chunk, max_customer_id)

        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO orders (customer_id, product, amount, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                rows
            )
        conn.commit()
        inserted += chunk
        print(f"Orders inserted: {inserted}/{ORDERS_COUNT}")

def get_max_customer_id(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(id) FROM customers")
        row = cur.fetchone()
    return row[0] or 0


def main():
    print("Connecting to PostgreSQL...")
    with psycopg.connect(**PG_CONFIG) as conn:
        print("Generating customers...")
        insert_customers(conn)

        max_customer_id = get_max_customer_id(conn)
        print(f"Max customer id: {max_customer_id}")

        print("Generating orders...")
        insert_orders(conn, max_customer_id)

    print("Done.")


if __name__ == "__main__":
    main()