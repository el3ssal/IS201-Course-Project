"""Data layer — SQLite connection and persistence (TA W10 pattern).

This file knows HOW to talk to SQLite. It knows NOTHING about the business:
no pricing, no availability rules, no validation of business data.
Every value is passed through ``?`` placeholders (parameterized SQL only).

Transaction model: the connection runs with ``isolation_level=None``
(autocommit), so transactions are explicit and visible:
``db.transaction(immediate=True)`` runs ``BEGIN IMMEDIATE`` ... ``COMMIT``
(or ``ROLLBACK`` on error). Outside a transaction, each ``execute()``
commits by itself. This makes the booking-creation critical section
(one ``BEGIN IMMEDIATE`` transaction with the availability re-check
inside it) easy to read and to explain.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

# The schema file lives next to this module.
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class Database:
    """One SQLite connection with foreign keys on and small helpers.

    Usage:
        db = Database("wedding_hall.db")
        db.initialize()            # create the 8 tables (safe to re-run)
        db.execute("INSERT INTO halls (name, ...) VALUES (?, ...)", (...))
        rows = db.fetchall("SELECT * FROM halls WHERE status = ?", ("Active",))
        db.close()

    Tests use ``Database(":memory:")`` — a fresh, empty database.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        # isolation_level=None = autocommit: we control transactions ourselves.
        self.conn = sqlite3.connect(self.path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        # SQLite disables foreign keys by default — never assume they are on.
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._in_transaction = False

    # -- schema ---------------------------------------------------------

    def initialize(self) -> None:
        """Create the tables from schema.sql (safe to run on an existing DB)."""
        schema = SCHEMA_PATH.read_text(encoding="utf-8")
        self.conn.executescript(schema)

    def table_names(self) -> list[str]:
        """Names of all tables in this database (handy for a smoke check)."""
        rows = self.fetchall(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [row["name"] for row in rows]

    # -- basic operations (parameterized SQL only) -----------------------

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """Run one INSERT/UPDATE/DELETE statement and return its cursor.

        Commits immediately unless we are inside an explicit transaction
        (see :meth:`transaction`), in which case the commit happens
        when the transaction block ends.
        """
        cursor = self.conn.execute(sql, params)
        if not self._in_transaction:
            self.conn.commit()
        return cursor

    def fetchone(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        """Return one row (or None) for a SELECT query."""
        return self.conn.execute(sql, params).fetchone()

    def fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        """Return all rows for a SELECT query."""
        return self.conn.execute(sql, params).fetchall()

    # -- transactions ---------------------------------------------------

    @contextmanager
    def transaction(self, immediate: bool = True):
        """Run a block of statements as ONE transaction.

        ``immediate=True`` issues ``BEGIN IMMEDIATE``, which takes a
        write lock up front — this is what the booking-creation
        critical section needs, so two bookings can never slip past
        the availability check at the same time. On success the
        transaction is committed; on any exception it is rolled back
        and the exception is re-raised.
        """
        if self._in_transaction:
            raise RuntimeError("a transaction is already open on this connection")
        self.conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        self._in_transaction = True
        try:
            yield
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        finally:
            self._in_transaction = False

    def close(self) -> None:
        """Close the connection (call once when the app exits)."""
        self.conn.close()


def seed_demo_data(db: Database) -> dict[str, list[int]]:
    """Insert a small, clearly-marked DEMO dataset into a fresh database.

    Call this ONCE, explicitly, on a fresh database (for example when
    first trying out the app). It is NEVER called automatically on
    launch and NEVER used by the tests. All names carry a "(demo)"
    suffix so demo rows are obvious in the UI.

    Returns the inserted ids, e.g. ``{"halls": [1, 2], ...}``.
    Raises ``sqlite3.IntegrityError`` if run twice (names/phones are UNIQUE).
    """
    hall_ids = []
    for name, capacity, base_price, facilities in [
        ("Main Hall (demo)", 400, 1_500_000, "Stage, sound system, parking"),
        ("Garden Hall (demo)", 150, 800_000, "Open-air garden, lighting"),
    ]:
        hall_ids.append(
            db.execute(
                "INSERT INTO halls (name, capacity, base_price, facilities)"
                " VALUES (?, ?, ?, ?)",
                (name, capacity, base_price, facilities),
            ).lastrowid
        )

    customer_id = db.execute(
        "INSERT INTO customers (name, phone, email, address, notes)"
        " VALUES (?, ?, ?, ?, ?)",
        ("Demo Customer", "01000000001", "demo@example.com",
         "Benha", "Demo customer — created by seed_demo_data()"),
    ).lastrowid

    package_id = db.execute(
        "INSERT INTO packages (name, description, base_price, included_guests,"
        " extra_guest_price, min_duration_minutes)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        ("Classic Wedding (demo)", "Demo package: hall + 200 guests",
         2_500_000, 200, 10_000, 120),
    ).lastrowid

    service_ids = []
    for name, description, unit_price, pricing_type in [
        ("Photography (demo)", "Event photography", 250_000, "per_event"),
        ("Catering (demo)", "Food and drinks per guest", 15_000, "per_guest"),
    ]:
        service_ids.append(
            db.execute(
                "INSERT INTO services (name, description, unit_price, pricing_type)"
                " VALUES (?, ?, ?, ?)",
                (name, description, unit_price, pricing_type),
            ).lastrowid
        )

    for service_id in service_ids:
        db.execute(
            "INSERT INTO package_services (package_id, service_id) VALUES (?, ?)",
            (package_id, service_id),
        )

    return {
        "halls": hall_ids,
        "customers": [customer_id],
        "packages": [package_id],
        "services": service_ids,
    }
