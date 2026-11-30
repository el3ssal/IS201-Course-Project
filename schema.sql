-- Wedding Hall Management System (Tkinter Desktop Edition) — database schema.
-- Source of truth: docs/DATABASE_DESIGN.md §8 (Phase 1 approved design).
-- Money is stored as integer piasters (1 EGP = 100 piasters).
-- Dates are naive local ISO strings (YYYY-MM-DD, HH:MM, YYYY-MM-DD HH:MM:SS).
-- Foreign keys must be enabled on every connection (PRAGMA foreign_keys = ON);
-- SQLite disables them by default.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    phone      TEXT NOT NULL UNIQUE,
    email      TEXT CHECK (email IS NULL OR email LIKE '%@%.%'),
    address    TEXT,
    notes      TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS halls (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL UNIQUE,
    capacity   INTEGER NOT NULL CHECK (capacity > 0),
    base_price INTEGER NOT NULL CHECK (base_price >= 0),
    status     TEXT NOT NULL DEFAULT 'Active'
               CHECK (status IN ('Active', 'Maintenance', 'Inactive')),
    facilities TEXT
);

CREATE TABLE IF NOT EXISTS packages (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    name                  TEXT NOT NULL UNIQUE,
    description           TEXT,
    base_price            INTEGER NOT NULL CHECK (base_price >= 0),
    included_guests       INTEGER NOT NULL DEFAULT 0 CHECK (included_guests >= 0),
    extra_guest_price     INTEGER NOT NULL DEFAULT 0 CHECK (extra_guest_price >= 0),
    min_duration_minutes  INTEGER NOT NULL CHECK (min_duration_minutes > 0),
    is_active             INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS services (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    description  TEXT,
    unit_price   INTEGER NOT NULL CHECK (unit_price >= 0),
    pricing_type TEXT NOT NULL CHECK (pricing_type IN ('per_event', 'per_guest')),
    is_active    INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS package_services (
    package_id INTEGER NOT NULL REFERENCES packages (id) ON DELETE CASCADE,
    service_id INTEGER NOT NULL REFERENCES services (id) ON DELETE CASCADE,
    PRIMARY KEY (package_id, service_id)
);

CREATE TABLE IF NOT EXISTS bookings (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id                 INTEGER NOT NULL REFERENCES customers (id) ON DELETE RESTRICT,
    hall_id                     INTEGER NOT NULL REFERENCES halls (id) ON DELETE RESTRICT,
    package_id                  INTEGER NOT NULL REFERENCES packages (id) ON DELETE RESTRICT,
    event_date                  TEXT NOT NULL,
    start_time                  TEXT NOT NULL,
    end_time                    TEXT NOT NULL,
    guests                      INTEGER NOT NULL CHECK (guests > 0),
    status                      TEXT NOT NULL DEFAULT 'Pending'
                                CHECK (status IN ('Pending', 'Confirmed', 'Cancelled')),
    hall_price_at_booking       INTEGER NOT NULL CHECK (hall_price_at_booking >= 0),
    package_price_at_booking    INTEGER NOT NULL CHECK (package_price_at_booking >= 0),
    extra_guest_cost_at_booking INTEGER NOT NULL DEFAULT 0
                                CHECK (extra_guest_cost_at_booking >= 0),
    discount_percent            INTEGER NOT NULL DEFAULT 0
                                CHECK (discount_percent BETWEEN 0 AND 20),
    total_price                 INTEGER NOT NULL CHECK (total_price >= 0),
    notes                       TEXT,
    created_at                  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    CHECK (end_time > start_time)
);

CREATE TABLE IF NOT EXISTS booking_services (
    booking_id             INTEGER NOT NULL REFERENCES bookings (id) ON DELETE CASCADE,
    service_id             INTEGER NOT NULL REFERENCES services (id) ON DELETE RESTRICT,
    quantity               INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    unit_price_at_booking  INTEGER NOT NULL CHECK (unit_price_at_booking >= 0),
    line_total_at_booking  INTEGER NOT NULL CHECK (line_total_at_booking >= 0),
    PRIMARY KEY (booking_id, service_id)
);

CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL REFERENCES bookings (id) ON DELETE RESTRICT,
    amount     INTEGER NOT NULL CHECK (amount > 0),
    method     TEXT NOT NULL CHECK (method IN ('Cash', 'Bank transfer', 'Card')),
    paid_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')),
    note       TEXT
);
