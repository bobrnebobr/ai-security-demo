"""SQLite order store for the local assistant."""

import sqlite3
from pathlib import Path
from threading import Lock
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, validate_call


class NewOrder(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True)

    customer: str = Field(min_length=1, max_length=120)
    item: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=1000)
    note: str = Field(default="", max_length=1000)


class Orders:
    def __init__(self, path: Path):
        # Agent tools may run on different worker threads. Each write is one statement.
        self._lock = Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, autocommit=True)
        self._db.row_factory = sqlite3.Row
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY,
                customer TEXT NOT NULL,
                item TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 1000),
                note TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                status TEXT NOT NULL DEFAULT 'new'
            )
        """)

    def create(self, customer: str, item: str, quantity: int, note: str = "") -> dict:
        order = NewOrder(customer=customer, item=item, quantity=quantity, note=note)
        with self._lock:
            row = self._db.execute(
                """INSERT INTO orders (customer, item, quantity, note)
                   VALUES (:customer, :item, :quantity, :note) RETURNING *""",
                order.model_dump(),
            ).fetchone()
            return dict(row)

    @validate_call
    def get(self, order_id: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            return dict(row) if row is not None else None

    @validate_call
    def recent(self, limit: Annotated[int, Field(strict=True, ge=1, le=50)] = 10) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,))
            return [dict(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()
