import os
from datetime import datetime, timezone
from decimal import Decimal

import psycopg
from pymongo import MongoClient


PG_CONFIG = {
    "host": os.getenv("PG_HOST", "postgres"),
    "port": int(os.getenv("PG_PORT", "5432")),
    "dbname": os.getenv("PG_DB", "source_db"),
    "user": os.getenv("PG_USER", "app_user"),
    "password": os.getenv("PG_PASSWORD", "app_pass"),
}

MONGO_USER = os.getenv("MONGO_USER", "mongo_user")
MONGO_PASSWORD = os.getenv("MONGO_PASSWORD", "mongo_pass")
MONGO_HOST = os.getenv("MONGO_HOST", "mongo")
MONGO_PORT = int(os.getenv("MONGO_PORT", "27017"))
MONGO_DB = os.getenv("MONGO_DB", "target_db")

BATCH_SIZE = int(os.getenv("ETL_BATCH_SIZE", "5000"))
STATE_KEY = "customers_orders_replication"


def get_pg_connection():
    return psycopg.connect(**PG_CONFIG)


def get_mongo_client():
    uri = (
        f"mongodb://{MONGO_USER}:{MONGO_PASSWORD}"
        f"@{MONGO_HOST}:{MONGO_PORT}/?authSource=admin"
    )
    return MongoClient(uri)


def decimal_to_float(value):
    if isinstance(value, Decimal):
        return float(value)
    return value


def ensure_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_last_sync_ts(state_collection):
    state = state_collection.find_one({"_id": STATE_KEY})
    if not state:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    return ensure_utc(state["last_sync_ts"])


def set_last_sync_ts(state_collection, ts):
    state_collection.update_one(
        {"_id": STATE_KEY},
        {
            "$set": {
                "last_sync_ts": ensure_utc(ts),
                "updated_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )


def fetch_changed_customer_ids(conn, last_sync_ts, batch_size):
    sql = """
        WITH changed_customers AS (
            SELECT id AS customer_id
            FROM customers
            WHERE updated_at > %(last_sync_ts)s

            UNION

            SELECT customer_id
            FROM orders
            WHERE updated_at > %(last_sync_ts)s
        )
        SELECT DISTINCT customer_id
        FROM changed_customers
        ORDER BY customer_id
        LIMIT %(batch_size)s
    """
    with conn.cursor() as cur:
        cur.execute(sql, {
            "last_sync_ts": last_sync_ts,
            "batch_size": batch_size
        })
        rows = cur.fetchall()
    return [row[0] for row in rows]


def fetch_customer_document(conn, customer_id):
    sql = """
        SELECT
            c.id,
            c.name,
            c.email,
            c.created_at,
            c.updated_at AS customer_updated_at,
            o.id AS order_id,
            o.product,
            o.amount,
            o.status,
            o.created_at AS order_created_at,
            o.updated_at AS order_updated_at
        FROM customers c
        LEFT JOIN orders o ON o.customer_id = c.id
        WHERE c.id = %(customer_id)s
        ORDER BY o.id
    """

    with conn.cursor() as cur:
        cur.execute(sql, {"customer_id": customer_id})
        rows = cur.fetchall()

    if not rows:
        return None

    first = rows[0]
    customer_updated_at = ensure_utc(first[4])
    max_updated_at = customer_updated_at

    orders = []
    for row in rows:
        (
            _customer_id,
            _name,
            _email,
            _customer_created_at,
            _customer_updated_at,
            order_id,
            product,
            amount,
            status,
            order_created_at,
            order_updated_at
        ) = row

        order_created_at = ensure_utc(order_created_at)
        order_updated_at = ensure_utc(order_updated_at)

        if order_updated_at and order_updated_at > max_updated_at:
            max_updated_at = order_updated_at

        if order_id is not None:
            orders.append({
                "order_id": order_id,
                "product": product,
                "amount": decimal_to_float(amount),
                "status": status,
                "placed_at": order_created_at,
                "updated_at": order_updated_at
            })

    document = {
        "_id": first[0],
        "name": first[1],
        "email": first[2],
        "source_updated_at": max_updated_at,
        "synced_at": datetime.now(timezone.utc),
        "orders": orders
    }

    return document


def run_etl():
    mongo_client = get_mongo_client()
    mongo_db = mongo_client[MONGO_DB]

    target_collection = mongo_db["customers_orders"]
    state_collection = mongo_db["etl_state"]

    last_sync_ts = get_last_sync_ts(state_collection)

    with get_pg_connection() as conn:
        customer_ids = fetch_changed_customer_ids(conn, last_sync_ts, BATCH_SIZE)

        if not customer_ids:
            print(f"[{datetime.now(timezone.utc).isoformat()}] No new or updated data")
            return

        max_seen_ts = last_sync_ts

        for customer_id in customer_ids:
            doc = fetch_customer_document(conn, customer_id)
            if doc is None:
                continue

            target_collection.replace_one(
                {"_id": doc["_id"]},
                doc,
                upsert=True
            )

            if doc["source_updated_at"] > max_seen_ts:
                max_seen_ts = doc["source_updated_at"]

        set_last_sync_ts(state_collection, max_seen_ts)
        print(
            f"[{datetime.now(timezone.utc).isoformat()}] "
            f"Synced customers: {len(customer_ids)}, "
            f"last_sync_ts={max_seen_ts.isoformat()}"
        )


if __name__ == "__main__":
    run_etl()