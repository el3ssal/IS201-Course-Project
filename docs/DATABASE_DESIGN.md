# Database Design — Wedding Hall Management System (Tkinter Desktop Edition)

**Course:** Introduction to Information Systems — IS201, Faculty of Computers and Artificial Intelligence, Benha University, 2026/2027
**Stack:** Python 3.12.3 · Tkinter / ttk · SQLite (`sqlite3`, Python standard library only) · stdlib only — no Gradio, Flask, Django, SQLAlchemy, or Pandas
**Status:** Phase 1 design document. This file is the **design** to be implemented in Phase 2 (`schema.sql`). It is **not** the executed schema.
**Sources:** Course book, *Introduction to Information Systems* (Ch. 2, §§2.3–2.4, pp. 50–59); TA sections W9–W10; instructor deck, slide 2; TA note `more.txt` (ERD + Mapping on paper on discussion day); re-analysis report `REANALYSIS_TKINTER_DESKTOP_AR.md` (§8 preliminary design, §4 requirements, §11 risks).

> **How this design relates to the report's §8 preliminary design.** §8 was explicitly preliminary ("لا يُعتمد نهائيًا"). This document finalizes it into the approved 8-table schema (§16 of the Phase 1 brief). Every deliberate change from §8 is listed in §12, with a reason. Nothing was changed silently.

---

## 1. Overview

The database is a single SQLite file (`wedding_hall.db`) holding the whole business: who the customers are, which halls exist, what packages and services are sold, which bookings were made, which extra services each booking adds, and which payments were received.

| Fact | Value |
|---|---|
| Tables | **8** (`customers`, `halls`, `packages`, `services`, `package_services`, `bookings`, `booking_services`, `payments`) |
| Database | SQLite, one file, single user (desktop app) |
| Money | **Integer piasters everywhere** — never `REAL`, never floats for money |
| Datetimes | **Naive local ISO strings** (`YYYY-MM-DD HH:MM:SS` for timestamps, `YYYY-MM-DD` for dates, `HH:MM` for times). Never mix UTC and local — this is a lesson carried over from the old Gradio project (decisions A-37/A-81: one time rule everywhere). |
| National IDs | **None, anywhere.** No National ID column exists in any table. |
| Identifiers | English only. |
| Language | Interface language is English (per the re-analysis recommendation, §6.3). |

### 1.1 Entity list

| Entity | Table | What it is |
|---|---|---|
| Customer | `customers` | A person who books a hall |
| Hall | `halls` | A rentable wedding hall |
| Package | `packages` | A priced wedding package (hall use + included guests + included services) |
| Service | `services` | An extra service that can be sold per event or per guest (photography, food, decoration, …) |
| Package–Service link | `package_services` | Which services are included in which package (junction) |
| Booking | `bookings` | One booked event — the central table |
| Booking–Service line | `booking_services` | Extra services added to one booking, at frozen prices (junction + line data) |
| Payment | `payments` | One payment received against one booking |

---

## 2. Design stages (course book, Ch. 2 §2.3 — the five steps)

The book's database development process (p. 50) is followed in order:

| Step | Book name | What was done here |
|---|---|---|
| 1 | **Data planning** | Entities identified from the business: Hall, Customer, Booking, Payment, Package, Service (report §8.3). |
| 2 | **Requirements specification** | Use cases: search halls, create a booking, record a payment, produce a report. Functional requirements and business rules BR-1–BR-8 (report §8.2) drive the columns and constraints below. |
| 3 | **Conceptual design (ERD)** | Entity–Relationship Diagram — see `docs/diagrams/erd/erd.mmd` (rendered `erd.png` / `erd.svg`). Entities, attributes, keys, and cardinalities, per book Ch. 2 §2.4 (pp. 54–59). |
| 4 | **Logical design (relational schema)** | ERD → relational mapping — see `docs/diagrams/mapping/mapping.mmd` (rendered `mapping.png` / `mapping.svg`) and the table definitions in §4. Mapping rules applied (§5). |
| 5 | **Physical design** | `schema.sql` in SQLite (Phase 2), with `PRAGMA foreign_keys = ON` on every connection. Physical choices: `INTEGER PRIMARY KEY AUTOINCREMENT` surrogate keys, `TEXT` dates/times, integer piasters, `CHECK` constraints. |

---

## 3. Global rules (apply to every table)

1. **`PRAGMA foreign_keys = ON` on every connection.** SQLite disables foreign keys by default; never assume they are on. The data layer (`database.py`) must execute this pragma immediately after every `sqlite3.connect(...)`, before any other statement. Without it, `ON DELETE RESTRICT/CASCADE` silently does nothing.
2. **Parameterized SQL everywhere.** Every value goes through `?` placeholders (`cursor.execute(sql, (value, ...))`). **No string-concatenated / f-string SQL, ever** — TA section W9, slide 15: "Always use placeholders", with an explicit SQL-injection example. A value interpolated into SQL text is a defect, even in a test.
3. **SQL constraints PLUS service-layer validation.** Constraints in the schema are the last line of defence, not the only one. The service layer (`service.py`) validates first and raises the custom exception (`ValidationError`) with a clear message the GUI can show via `messagebox.showerror`; the database constraint catches anything that slips through (and any direct access to the `.db` file). Neither layer is a substitute for the other.
4. **Money is integer piasters.** All price/amount columns are `INTEGER` (piasters). Display formatting (pounds, decimals) happens only in the GUI, never in storage or in the service layer's arithmetic.
5. **One time rule.** All timestamps are naive local ISO strings, produced the same way everywhere (e.g. `datetime.now().isoformat(timespec="seconds")`). Never store UTC in one place and local time in another.
6. **Surrogate primary keys.** Every entity table uses `id INTEGER PRIMARY KEY AUTOINCREMENT`. Natural keys (name, phone) are protected with `UNIQUE` instead — names and phones can change; surrogate ids never do.
7. **No National IDs.** No table stores a National ID, and no service-layer code collects one.
8. **English identifiers.** Table names, column names, and status/method values are English.

---

## 4. Tables

Conventions used in the column tables: **PK** = primary key, **FK** = foreign key, **UQ** = unique, **CK** = check constraint.

### 4.1 `customers` — people who book halls

**Purpose.** One row per customer. A customer can make many bookings over time; their contact details live here once, never repeated inside `bookings`.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `name` | TEXT | NOT NULL | Customer's full name. |
| `phone` | TEXT | NOT NULL, UNIQUE | Uniqueness is enforced **after simple normalization: strip spaces**. The normalization is done in the **service layer** (e.g. `phone.replace(" ", "")` before insert/update and before the duplicate check), because SQLite `UNIQUE` compares raw text and would treat `"0100 123 4567"` and `"01001234567"` as different. The database constraint is the backstop; the service layer makes it meaningful. |
| `email` | TEXT | Optional; `CHECK (email IS NULL OR email LIKE '%@%.%')` | Optional. The CHECK is deliberately simple: it only requires an `@` with a `.` after it, or NULL. Real email validation (if any) belongs in the service layer; the CHECK only blocks obviously malformed values. Email is **not** UNIQUE in the final schema (see §12). |
| `address` | TEXT | Optional | Free text. |
| `notes` | TEXT | Optional | Free text (preferences, remarks). |
| `created_at` | TEXT | NOT NULL, DEFAULT current local ISO timestamp | Naive local ISO string (`YYYY-MM-DD HH:MM:SS`). |

**Primary key:** `id`.
**Foreign keys:** none.
**Business rules supported:** a customer must exist before a booking can reference them (`bookings.customer_id`); duplicate phone numbers are rejected (after normalization), so one person is one row and their booking history stays together; search by name/phone (`LIKE`) for the customer screen.

### 4.2 `halls` — rentable wedding halls

**Purpose.** One row per hall: its capacity, its base price, and whether it can currently be booked.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `name` | TEXT | NOT NULL, UNIQUE | Hall names are unique so staff and customers can refer to a hall unambiguously. |
| `capacity` | INTEGER | NOT NULL, `CHECK (capacity > 0)` | Maximum number of guests. Enforced by BR-2 (guests ≤ capacity) in the service layer; the CHECK guarantees no hall can ever exist with capacity 0 or negative. |
| `base_price` | INTEGER | NOT NULL, `CHECK (base_price >= 0)` | Piasters. The hall's base price at the current moment. The price actually charged is frozen into `bookings.hall_price_at_booking` at booking time (§4.6), so changing this later never rewrites history. |
| `status` | TEXT | NOT NULL, DEFAULT `'Active'`, `CHECK (status IN ('Active','Maintenance','Inactive'))` | `'Maintenance'` means the hall cannot be booked (replaces the old project's weekly-hours/maintenance-block tables — report §8.1). `'Inactive'` means retired from use but kept for history. Status values are capitalized English. |
| `facilities` | TEXT | Optional | Free text (stage, sound system, parking, …). Kept as a single TEXT field — a simple list, not a separate table, because facilities are descriptive text only and are never queried, joined, or counted (see normalization note in §6). |

**Primary key:** `id`.
**Foreign keys:** none.
**Business rules supported:** BR-1 (no overlapping bookings for the same hall) is checked against this table's id; BR-2 (guests ≤ capacity) reads `capacity`; a hall under `Maintenance` cannot be booked (service-layer rule); deleting a hall that has bookings is refused by `ON DELETE RESTRICT` on `bookings.hall_id`.

### 4.3 `packages` — priced wedding packages

**Purpose.** One row per package: a named bundle with a base price, a number of included guests, an extra-guest price, and a minimum duration. A package is used by many bookings and includes many services.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `name` | TEXT | NOT NULL, UNIQUE | e.g. "Classic Wedding", "Royal Wedding". |
| `description` | TEXT | Optional | What the package includes, in words. |
| `base_price` | INTEGER | NOT NULL, `CHECK (base_price >= 0)` | Piasters. Current price; the price actually charged is frozen into `bookings.package_price_at_booking`. |
| `included_guests` | INTEGER | NOT NULL, DEFAULT 0, `CHECK (included_guests >= 0)` | Guests covered by the base price. Guests above this number are charged `extra_guest_price` each. |
| `extra_guest_price` | INTEGER | NOT NULL, DEFAULT 0, `CHECK (extra_guest_price >= 0)` | Piasters per guest beyond `included_guests`. |
| `min_duration_minutes` | INTEGER | NOT NULL, `CHECK (min_duration_minutes > 0)` | Minimum event length for this package (BR-3). Default is a service-layer choice (120 minutes in the preliminary design); the schema only requires it to be positive. |
| `is_active` | INTEGER | NOT NULL, DEFAULT 1, `CHECK (is_active IN (0,1))` | Boolean stored as 0/1, per TA section W9 ("Booleans are stored as 0 and 1"). Inactive packages stay in history but cannot be chosen for new bookings. (Deactivation, not deletion, is how a package is retired — deleting a package with bookings is refused by `ON DELETE RESTRICT`.) |

**Primary key:** `id`.
**Foreign keys:** none.
**Business rules supported:** BR-3 (duration ≥ package minimum); BR-6 (price = hall + package + services − discount, max 20%); extra-guest charging (`max(0, guests − included_guests) × extra_guest_price`).

### 4.4 `services` — extra services sold per event or per guest

**Purpose.** One row per sellable extra service (photography, catering per guest, decoration, DJ, …). Services are sold two ways: included in a package, or added to a single booking.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `name` | TEXT | NOT NULL, UNIQUE | e.g. "Photography", "Catering". |
| `description` | TEXT | Optional | What the service covers. |
| `unit_price` | INTEGER | NOT NULL, `CHECK (unit_price >= 0)` | Piasters per unit. Current price; the price actually charged is frozen into `booking_services.unit_price_at_booking`. |
| `pricing_type` | TEXT | NOT NULL, `CHECK (pricing_type IN ('per_event','per_guest'))` | `'per_event'`: charged once per booking (× quantity). `'per_guest'`: charged per guest (× guests, or × quantity as defined by the service layer). Only these two types exist in the final schema (see §12). |
| `is_active` | INTEGER | NOT NULL, DEFAULT 1, `CHECK (is_active IN (0,1))` | Boolean stored as 0/1. Inactive services stay in history but cannot be added to new bookings. |

**Primary key:** `id`.
**Foreign keys:** none.
**Business rules supported:** BR-6 (services included in a package cost 0 and are never charged twice; extra services are priced by type); deleting a service that has booking history is refused by `ON DELETE RESTRICT` on `booking_services.service_id`.

### 4.5 `package_services` — junction: which services a package includes (Many-to-Many)

**Purpose.** Resolves the Many-to-Many relationship between packages and services: a package includes many services, and a service can be included in many packages. Each row means "this service is included in this package (at price 0 when the package is booked)".

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `package_id` | INTEGER | NOT NULL, part of composite PK, FK → `packages(id)` `ON DELETE CASCADE` | |
| `service_id` | INTEGER | NOT NULL, part of composite PK, FK → `services(id)` `ON DELETE CASCADE` | |

**Primary key:** composite `(package_id, service_id)` — the same service cannot be listed twice in the same package.
**Foreign keys:** `package_id` → `packages(id)` ON DELETE CASCADE; `service_id` → `services(id)` ON DELETE CASCADE.
**ON DELETE CASCADE — stated explicitly:** deleting a package or a service removes its rows from this junction table automatically. This is safe here because a junction row is only a *catalog association* ("service X belongs to package Y"); it holds no money, no history, and no booking. Removing the association does not touch any booking. (Contrast with `booking_services`, §4.7, where the service side is RESTRICT because booking history must be preserved.)
**Business rules supported:** BR-6 — services in this table are included in the package price and must not be charged again when the package is booked.

### 4.6 `bookings` — one booked event (the central table)

**Purpose.** One row per booked event. This is the hub of the whole database: every other table exists to describe, price, or pay for a booking.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `customer_id` | INTEGER | NOT NULL, FK → `customers(id)` ON DELETE RESTRICT | Who booked. |
| `hall_id` | INTEGER | NOT NULL, FK → `halls(id)` ON DELETE RESTRICT | Where. |
| `package_id` | INTEGER | NOT NULL, FK → `packages(id)` ON DELETE RESTRICT | Which package. NOT NULL in the final schema (see §12): every booking has exactly one package. |
| `event_date` | TEXT | NOT NULL | ISO date `YYYY-MM-DD`. TEXT storage follows TA section W9 ("dates are usually stored as TEXT like 2026-10-02"). |
| `start_time` | TEXT | NOT NULL | `HH:MM` (24-hour). |
| `end_time` | TEXT | NOT NULL | `HH:MM` (24-hour). |
| `guests` | INTEGER | NOT NULL, `CHECK (guests > 0)` | Number of guests. |
| `status` | TEXT | NOT NULL, DEFAULT `'Pending'`, `CHECK (status IN ('Pending','Confirmed','Cancelled'))` | Lifecycle: `Pending` → `Confirmed` (BR-4, when payments reach 30% of the total) → `Cancelled` (BR-5). Status values are capitalized English. |
| `hall_price_at_booking` | INTEGER | NOT NULL, `CHECK >= 0` | Piasters, **frozen**: the hall's price at the moment of booking. Changing `halls.base_price` later never changes this. |
| `package_price_at_booking` | INTEGER | NOT NULL, `CHECK >= 0` | Piasters, **frozen**: the package's price at the moment of booking. |
| `extra_guest_cost_at_booking` | INTEGER | NOT NULL, DEFAULT 0, `CHECK >= 0` | Piasters, **frozen**: the extra-guest charge computed at booking time. |
| `discount_percent` | INTEGER | NOT NULL, DEFAULT 0, `CHECK (discount_percent BETWEEN 0 AND 20)` | Discount capped at 20% (BR-6). Stored as a whole percent (0–20), not a fraction. |
| `total_price` | INTEGER | NOT NULL, `CHECK (total_price >= 0)` | Piasters. The final total, computed by the service layer at booking time from the frozen components and the discount, and stored so reports never need to recompute pricing. |
| `notes` | TEXT | Optional | Free text. |
| `created_at` | TEXT | NOT NULL, DEFAULT current local ISO timestamp | Naive local ISO string. |

**Additional CHECK:** `CHECK (end_time > start_time)`. Because times are stored as zero-padded `HH:MM` strings, lexicographic comparison equals time comparison. **This enforces same-day events: no overnight events.** An event must start and end on `event_date`. (The service layer must also validate the time format and the ordering and raise `ValidationError`; the CHECK is the backstop.)
**Primary key:** `id`.
**Foreign keys:** `customer_id` → `customers(id)` ON DELETE RESTRICT; `hall_id` → `halls(id)` ON DELETE RESTRICT; `package_id` → `packages(id)` ON DELETE RESTRICT. RESTRICT means a customer, hall, or package that has bookings cannot be deleted — history is preserved; the service layer should refuse the delete with a clear message instead of surfacing a raw SQLite error.
**Deliberately absent columns:**
- **No `deposit_paid` field.** Total paid is **always** `SUM(payments.amount)` for the booking, computed by query. Storing a running total alongside the payments table would duplicate data and drift out of sync.
- **No National ID column anywhere.**
**Business rules supported:** BR-1 (no overlap: same hall, same date, overlapping `[start_time, end_time)` among non-cancelled bookings); BR-2 (guests ≤ hall capacity); BR-3 (duration ≥ package minimum); BR-4 (auto-confirm at 30% paid — reads `SUM(payments.amount)` vs `total_price`); BR-5 (cancellation is a status change only — no cancellation fee; historical payments are retained); BR-6 (pricing formula, frozen at booking time); BR-7 (total paid ≤ total price — checked against `SUM(payments.amount)`).

### 4.7 `booking_services` — extra services added to one booking (Many-to-Many + line data)

**Purpose.** Resolves the Many-to-Many relationship between bookings and services, and carries the money for each line: a booking can add many services, and a service can appear on many bookings. Each row is one priced line on one booking, with its price frozen at booking time.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `booking_id` | INTEGER | NOT NULL, part of composite PK, FK → `bookings(id)` ON DELETE CASCADE | |
| `service_id` | INTEGER | NOT NULL, part of composite PK, FK → `services(id)` ON DELETE RESTRICT | |
| `quantity` | INTEGER | NOT NULL, DEFAULT 1, `CHECK (quantity > 0)` | How many units (e.g. 2 photographers, or the guest count for a `per_guest` service — the service layer defines the meaning per `pricing_type`). |
| `unit_price_at_booking` | INTEGER | NOT NULL, `CHECK >= 0` | Piasters, **frozen**: the service's unit price at booking time. |
| `line_total_at_booking` | INTEGER | NOT NULL, `CHECK >= 0` | Piasters, **frozen**: `quantity × unit_price_at_booking` (or the per-guest computation), stored so the invoice never changes when catalog prices change. |

**Primary key:** composite `(booking_id, service_id)` — the same service cannot be added twice to the same booking; to add more, increase `quantity`.
**Foreign keys:** `booking_id` → `bookings(id)` ON DELETE CASCADE — **deleting a booking cascades and deletes its service lines** (they are part of the booking; a booking without its lines leaves no orphan rows). `service_id` → `services(id)` ON DELETE RESTRICT — **deleting a service that has booking history is restricted** (the history must stay readable and priced).
**Business rules supported:** BR-6 (extra services priced by type, added on top of hall + package; package-included services are not duplicated here — the service layer must refuse adding a service that the booking's package already includes).

### 4.8 `payments` — money received against a booking

**Purpose.** One row per payment. A booking can have many payments (deposit, then the rest); a payment belongs to exactly one booking.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PK, AUTOINCREMENT | Surrogate key. |
| `booking_id` | INTEGER | NOT NULL, FK → `bookings(id)` ON DELETE RESTRICT | Which booking this payment is for. |
| `amount` | INTEGER | NOT NULL, `CHECK (amount > 0)` | Piasters. Must be positive — a payment of zero or less is meaningless. |
| `method` | TEXT | NOT NULL, `CHECK (method IN ('Cash','Bank transfer','Card'))` | Capitalized English. |
| `paid_at` | TEXT | NOT NULL, DEFAULT current local ISO timestamp | Naive local ISO string. Defaults to "now" (local); the service layer may record a different date if the payment was received earlier. |
| `note` | TEXT | Optional | Free text (receipt number, remark). |

**Primary key:** `id`.
**Foreign keys:** `booking_id` → `bookings(id)` ON DELETE RESTRICT — a booking that has payments cannot be deleted (its money trail must survive).
**Append-only by application rule:** the service layer provides **no UPDATE and no DELETE operation** for payments. A mistaken payment is corrected by recording a compensating entry or by cancelling the booking through the booking rules, never by editing history. **SQLite itself does not enforce append-only** — there is no such constraint in SQLite; this rule lives in the service layer (and in code review). Anyone with direct access to the `.db` file could still edit rows; that is accepted for a single-user desktop course project.
**Business rules supported:** BR-4 (auto-confirm when `SUM(amount)` reaches 30% of `total_price`); BR-7 (total paid must never exceed `total_price` — checked in the service layer before insert); revenue reports (`SUM(amount)` per hall / per month).

---

## 5. Relationships summary (with cardinalities)

| Relationship | Cardinality | Implemented by |
|---|---|---|
| Customer — Booking | **1 — N** (one customer makes many bookings; each booking has one customer) | `bookings.customer_id` → `customers(id)` |
| Hall — Booking | **1 — N** (one hall hosts many bookings; each booking uses one hall) | `bookings.hall_id` → `halls(id)` |
| Package — Booking | **1 — N** (one package is used in many bookings; each booking has one package) | `bookings.package_id` → `packages(id)` |
| Package — Service | **M — N** (a package includes many services; a service belongs to many packages) | Junction table `package_services`, composite PK `(package_id, service_id)` |
| Booking — Service | **M — N** (a booking adds many services; a service appears on many bookings) | Junction table `booking_services`, composite PK `(booking_id, service_id)`, plus `quantity` and frozen prices |
| Booking — Payment | **1 — N** (one booking receives many payments; each payment belongs to one booking) | `payments.booking_id` → `bookings(id)` |

Every 1–N relationship places the foreign key on the **N side** (the "many" table holds the FK). Every M–N relationship is resolved by a **junction table with a composite primary key** — this is the mapping rule the course book does not state explicitly (report §8.3, gap G-3) and which the team learned from the TA's ERD/Mapping video and the SQLite foreign-key documentation.

### ERD → relational mapping steps (applied here)

1. **Each strong entity becomes a table** with its own surrogate PK: `customers`, `halls`, `packages`, `services`, `bookings`, `payments`.
2. **Each 1–N relationship becomes a foreign key on the N side:** `customer_id`, `hall_id`, `package_id` on `bookings`; `booking_id` on `payments`.
3. **Each M–N relationship becomes a junction table** whose PK is the pair of FKs: `package_services (package_id, service_id)` and `booking_services (booking_id, service_id)`.
4. **Junction attributes stay in the junction table:** `booking_services` also carries `quantity`, `unit_price_at_booking`, `line_total_at_booking`, because they describe the *line*, not the service or the booking alone.
5. **Attributes become columns with types and constraints:** TEXT for names/dates/times, INTEGER for money/counts/booleans, CHECK/UNIQUE/NOT NULL/DEFAULT as specified in §4.
6. **Referential actions are chosen per relationship** (RESTRICT where history must survive, CASCADE where the row is only an association or a part of its parent) — see §4.5, §4.7, and the table in §7.

---

## 6. Normalization review

**Target: Third Normal Form (3NF) for every table.** The review below checks the three normal forms table by table.

| Table | 1NF | 2NF | 3NF | Notes |
|---|---|---|---|---|
| `customers` | ✓ | ✓ | ✓ | All values atomic (one phone, one email per row). No composite key, so no partial dependency. No transitive dependency: `name`/`phone`/`email` depend only on `id`. |
| `halls` | ✓ | ✓ | ✓ | Atomic values. `facilities` is a single TEXT field holding descriptive text; it is never queried, joined, or counted, so splitting it into its own table would add a table for no benefit. No transitive dependency: `capacity`/`base_price`/`status` depend only on `id`. |
| `packages` | ✓ | ✓ | ✓ | Atomic values. `base_price`, `included_guests`, `extra_guest_price`, `min_duration_minutes` all depend only on `id`. |
| `services` | ✓ | ✓ | ✓ | Atomic values. `unit_price` and `pricing_type` depend only on `id`. |
| `package_services` | ✓ | ✓ | ✓ | Composite PK `(package_id, service_id)`; the table has no non-key attributes, so there is nothing that could partially or transitively depend on part of the key. |
| `bookings` | ✓ | ✓ | ✓ (see frozen-price note) | Atomic values; single-column PK, so no partial dependency is possible. See the frozen-price discussion below. |
| `booking_services` | ✓ | ✓ | ✓ (see frozen-price note) | Composite PK; every non-key attribute (`quantity`, `unit_price_at_booking`, `line_total_at_booking`) depends on the **whole** key (the specific service on the specific booking), not on `booking_id` or `service_id` alone. |
| `payments` | ✓ | ✓ | ✓ | Atomic values. `amount`/`method`/`paid_at` depend only on `id`. |

### 6.1 What each normal form means here

- **1NF — atomic values, no repeating groups.** No column holds a list or a set (no "services" column on `bookings` holding several service names; that is why `booking_services` exists). No row repeats the same kind of fact.
- **2NF — no partial dependency on a composite key.** Applies to the two junction tables. In `booking_services`, `quantity` and the frozen prices describe the (booking, service) pair as a whole — they cannot be derived from the booking alone or the service alone. `package_services` has no non-key columns at all, so 2NF holds trivially.
- **3NF — no transitive dependency.** No non-key column depends on another non-key column. Customer contact details live only in `customers` (never copied into `bookings`); hall capacity and price live only in `halls`; package prices live only in `packages`.

### 6.2 Frozen prices: deliberate, documented denormalization — NOT a violation

`bookings` stores `hall_price_at_booking`, `package_price_at_booking`, `extra_guest_cost_at_booking`, and `total_price`, even though the hall and package prices also exist in `halls` and `packages`. `booking_services` stores `unit_price_at_booking` and `line_total_at_booking` even though the service price exists in `services`. A strict reading might call this redundancy — it is not, for this reason:

- **The frozen columns do not describe the hall, the package, or the service. They describe the booking *at the moment it was made*.** `hall_price_at_booking` is a historical fact about the booking ("this is what the hall cost on the day it was booked"), while `halls.base_price` is a current fact about the hall ("this is what the hall costs today"). They are different facts that happen to have equal values on the day of booking and different values afterwards. A column that records a historical fact is not a transitive dependency on the catalog price — it does not *depend* on it, it *copies* it once.
- **Without freezing, history would be rewritten.** If a booking only stored `hall_id` and the price were always read from `halls.base_price`, then raising the hall's price would silently change the total of every past booking, every past invoice, and every past revenue report. That is exactly the wrong behaviour for a booking system, and it is why the old Gradio project froze prices the same way.
- **The alternative (a price-history table) is out of scope.** A fully normalized price-history design would add a versioned price table per catalog entity. For a course project with 8 tables, freezing the price on the booking row is the standard, simpler, and accepted approach. It is recorded here as a conscious design decision, not an oversight.

The same reasoning covers `total_price` on `bookings` (a stored, auditable result of the pricing computation at booking time) and the absence of `deposit_paid` (total paid is derived by `SUM(payments.amount)` and must never be stored, because that *would* be real redundancy — the same fact in two places, able to drift apart).

---

## 7. Foreign keys and ON DELETE behaviour (complete table)

| FK | References | ON DELETE | Why |
|---|---|---|---|
| `bookings.customer_id` | `customers(id)` | **RESTRICT** | A customer with bookings cannot be deleted — their booking history must survive. |
| `bookings.hall_id` | `halls(id)` | **RESTRICT** | A hall with bookings cannot be deleted — past events must stay readable. |
| `bookings.package_id` | `packages(id)` | **RESTRICT** | A package with bookings cannot be deleted — past bookings must keep their package. |
| `package_services.package_id` | `packages(id)` | **CASCADE** | Junction row is only a catalog association; deleting the package removes its associations. |
| `package_services.service_id` | `services(id)` | **CASCADE** | Junction row is only a catalog association; deleting the service removes its associations. |
| `booking_services.booking_id` | `bookings(id)` | **CASCADE** | Service lines are part of the booking; deleting a booking deletes its lines (no orphans). |
| `booking_services.service_id` | `services(id)` | **RESTRICT** | A service with booking history cannot be deleted — the history must stay priced and readable. |
| `payments.booking_id` | `bookings(id)` | **RESTRICT** | A booking with payments cannot be deleted — the money trail must survive. |

Rule of thumb used throughout: **RESTRICT where the child row is history or money; CASCADE where the child row is only an association or a part of its parent.** All of these behaviours only work when `PRAGMA foreign_keys = ON` (§3, rule 1).

---

## 8. Intended `CREATE TABLE` statements (design documentation — Phase 2)

> **These statements are the design to be implemented in Phase 2 (`schema.sql`). They are not the executed schema.** Do not run them as-is without the Phase 2 review (file layout, `PRAGMA` handling, seed data, and tests belong to Phase 2). Money is in integer piasters; datetimes are naive local ISO strings.

```sql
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
```

Notes on the SQL above:
- `strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')` produces the naive **local** timestamp — matching the "one time rule" (§3, rule 5). `DEFAULT (datetime('now'))` would have produced UTC and mixed the two; it is deliberately not used.
- `end_time > start_time` works because `HH:MM` is zero-padded, so string comparison equals time comparison. The service layer must still reject malformed times (e.g. `9:00` without the leading zero, or `25:00`) before they reach the database.
- `CHECK (email IS NULL OR email LIKE '%@%.%')` — a simple format guard only; see §4.1.
- Phone normalization (strip spaces) is a service-layer step and cannot be expressed as a SQL constraint; see §4.1.

---

## 9. Example queries (JOIN / GROUP BY / SUM / COUNT)

These three queries are the proof that the schema supports the reporting the course requires. They are examples for the report and for Phase 2 — the actual report queries will be written in the service layer with `?` placeholders.

### 9.1 Bookings report — JOIN across four tables

Every booking with the customer, hall, and package names (this is the main bookings list / report):

```sql
SELECT b.id, c.name AS customer, h.name AS hall, p.name AS package,
       b.event_date, b.start_time, b.end_time, b.guests,
       b.status, b.total_price
FROM bookings AS b
JOIN customers AS c ON c.id = b.customer_id
JOIN halls     AS h ON h.id = b.hall_id
JOIN packages  AS p ON p.id = b.package_id
ORDER BY b.event_date, b.start_time;
```

### 9.2 Hall summary — GROUP BY with COUNT

Number of bookings per hall (occupancy overview for the dashboard):

```sql
SELECT h.name AS hall, COUNT(b.id) AS booking_count
FROM halls AS h
LEFT JOIN bookings AS b ON b.hall_id = h.id
GROUP BY h.id, h.name
ORDER BY booking_count DESC;
```

(`LEFT JOIN` so halls with zero bookings still appear with a count of 0.)

### 9.3 Payment totals — SUM

Total money received per booking, and the remaining balance (paid vs. total — the basis of BR-4 and BR-7):

```sql
SELECT b.id, b.total_price,
       COALESCE(SUM(p.amount), 0) AS total_paid,
       b.total_price - COALESCE(SUM(p.amount), 0) AS remaining
FROM bookings AS b
LEFT JOIN payments AS p ON p.booking_id = b.id
GROUP BY b.id, b.total_price;
```

A monthly revenue variant of the same pattern (for the CSV report) is `SELECT strftime('%Y-%m', paid_at) AS month, SUM(amount) AS revenue FROM payments GROUP BY month ORDER BY month;` — `SUM` + `GROUP BY` on the payments table alone.

---

## 10. Confirmation — the schema satisfies the course requirements

| Course requirement (instructor deck, slide 2; TA sections; book) | How this schema satisfies it |
|---|---|
| **3+ related tables** | **8 tables**, all related through foreign keys (§5). |
| **PK / FK / constraints present** | Every table has a PK (surrogate `id`, or a composite PK on the two junction tables). 8 FKs with explicit `ON DELETE` actions (§7). `NOT NULL`, `UNIQUE`, `CHECK`, and `DEFAULT` constraints on every table (§4). |
| **Supports JOIN** | §9.1 joins four tables; §9.2/§9.3 join two. All joins run on indexed PK/FK columns. |
| **Supports GROUP BY / COUNT** | §9.2 (`GROUP BY` hall + `COUNT` of bookings); §9.3 (`GROUP BY` booking). |
| **Supports SUM** | §9.3 (`SUM(payments.amount)`); monthly revenue query in §9.3. |
| **Supports CRUD + search** | Every entity table supports Create/Read/Update/Delete through `database.py`; search is `LIKE` on names/phones (TA W9–W10 pattern). `UPDATE`/`DELETE` on `payments` are withheld by the service layer only (append-only rule, §4.8) — the table itself is ordinary CRUD-capable. |
| **Supports 2+ business rules** | 8 rules (BR-1–BR-8, report §8.2) are enforced in the service layer on top of this schema; the schema directly supports BR-1 (overlap check on `hall_id` + `event_date` + times), BR-2 (`capacity`, `guests`), BR-3 (`min_duration_minutes`), BR-4/BR-7 (`total_price` vs `SUM(payments.amount)`), BR-5 (`status`, `event_date`), BR-6 (frozen prices + `discount_percent` capped at 20). |
| **Supports CSV report** | The queries in §9 produce exactly the rows the CSV export writes (`csv.DictWriter`, TA W6/W10 pattern); the report is one export of bookings or revenue. |
| **ERD + Mapping match this schema exactly** | The ERD (`docs/diagrams/erd/erd.mmd`) and the relational mapping (`docs/diagrams/mapping/mapping.mmd`) show the same 8 tables, the same columns, the same PKs/FKs, and the same cardinalities as §4–§5. Any difference between a diagram and this document is a defect — report it, do not silently "fix" one side. |

**Written confirmation:** this 8-table schema satisfies every database requirement on the instructor deck's slide 2 (3+ related tables with PK, FK and constraints; CRUD + search; 2+ business rules in the logic tier; one CSV report; console tests), the TA sections' expectations (W9 SQLite with placeholders and constraints; W10 3-tier structure), and the course book's database-design process (Ch. 2 §2.3 five steps, §2.4 ERD). No requirement needs a ninth table: the optional `users` table from the preliminary design (§8.1) is **not** included, because login is a Should-Have at most (report §6.2) and is undecided (Q-05) — it will be added later only if the team adopts login, as a standalone table with no relationships.

---

## 11. Reproducible on paper (for the oral discussion)

The TA's note (`more.txt`) requires every team to show the **ERD and the Mapping drawn on paper** on discussion day. This design was kept deliberately simple so that any team member can redraw both diagrams by hand:

- **Only 8 tables.** No table has more than 16 columns; the two junction tables have 2–5 columns each.
- **The ERD fits on one page:** 8 boxes, 8 relationship lines, each labelled with its cardinality (1–N or M–N). Draw each table as a box with its name on top, its columns listed inside, PK underlined (or marked "PK"), FK marked "FK".
- **The Mapping fits on one page:** the same 8 tables as relations, PK underlined, FKs shown as arrows pointing to the table they reference, with the FK column name written on the arrow.
- **To redraw from this document:** copy the column lists from §4 (one section per table) and the cardinalities from §5. The Mermaid sources (`erd.mmd`, `mapping.mmd`) are the printable reference — render them, print them, and trace them.
- **Practice tip:** each member should be able to explain, without notes, why `package_services` and `booking_services` exist (M–N needs a junction table), why `bookings` freezes prices (§6.2), and why some FKs are RESTRICT and others CASCADE (§7). Those three questions are the most likely ones in the discussion.

---

## 12. Changes from the preliminary design (report §8) — with reasons

The preliminary design in report §8 was explicitly provisional. Finalizing it into this approved schema required the following changes. Each one is deliberate and recorded here so the team can defend it in the discussion.

| # | Change | Reason |
|---|---|---|
| 1 | `bookings.package_id` is now **NOT NULL** (was nullable) | Every booking in this system has exactly one package — the package is part of the price (BR-6). A nullable package would have meant two pricing paths (with/without package) and a second "no package" branch in every report. One path, one rule. |
| 2 | `bookings.deposit_paid` **removed** | It duplicated `SUM(payments.amount)`. Two copies of the same fact drift apart; the total paid is always computed by query (§4.6). |
| 3 | **No National ID column** in `customers` (preliminary design had `national_id TEXT`) | The approved schema excludes National IDs entirely — privacy/legal-caution decision (feasibility, book Ch. 4 §4.2). A phone number identifies the customer for this system. |
| 4 | `customers.email` is **not UNIQUE** (preliminary design had it UNIQUE) | One email address can belong to a household (e.g. spouses sharing an address). Only the phone is the unique contact key, after normalization. |
| 5 | `packages` gained `included_guests`, `extra_guest_price`, `is_active` | Needed by the pricing rule BR-6 (extra guests beyond the included count) and by retiring packages without deleting history. The preliminary design could not express extra-guest pricing. |
| 6 | `services` gained `description`, `is_active`; column renamed `price` → `unit_price` | `unit_price` says what the number is (price *per unit*); `is_active` mirrors `packages` so services can be retired without deleting history. |
| 7 | `services.pricing_type` allows only `'per_event'` and `'per_guest'` (preliminary design also had `'per_hour'`) | No business rule and no screen needs hourly pricing; two types cover the catalog (photography per event, catering per guest). Adding a third type later is a one-line CHECK change if a real need appears. |
| 8 | `bookings` gained frozen price columns (`hall_price_at_booking`, `package_price_at_booking`, `extra_guest_cost_at_booking`) and `discount_percent`; `total_price` kept | Historical integrity (§6.2). The preliminary design had only `total_price` and could not show *how* a total was reached, nor survive a later catalog price change. |
| 9 | `booking_services` gained `line_total_at_booking`; `price_at_booking` renamed `unit_price_at_booking` | The line total is the auditable money for the line; the rename matches `services.unit_price` and the `bookings` frozen-price naming. |
| 10 | `bookings` gained `CHECK (end_time > start_time)` | Same-day events only — stated as a constraint, not just a service-layer check (§4.6). |
| 11 | `halls.status` values are capitalized English: `'Active'`, `'Maintenance'`, `'Inactive'` (preliminary: `'active'`, `'maintenance'`) | Consistency with the other status/method values (`'Pending'`, `'Cash'`, …) and with the English-only UI decision. `'Inactive'` added so a hall can be retired without deletion. |
| 12 | `bookings.status` / `payments.method` values are capitalized English (`'Pending'`/`'Confirmed'`/`'Cancelled'`; `'Cash'`/`'Bank transfer'`/`'Card'`) | Same consistency reason as #11. |
| 13 | `payments.paid_at` has a DEFAULT (current local ISO timestamp) | Most payments are recorded at the moment they are received; the default covers that case, and the service layer can still pass an earlier date. |
| 14 | `package_services` ON DELETE is **CASCADE on both sides** (preliminary design did not specify the action) | A junction row is only a catalog association with no money or history (§4.5). Stated explicitly so nobody has to guess. |
| 15 | `booking_services.booking_id` ON DELETE **CASCADE**; `service_id` ON DELETE **RESTRICT** (preliminary design did not specify) | Lines belong to their booking (cascade); services with history must survive (restrict). See §4.7. |
| 16 | Optional `users` table **not included** | Login is undecided (report Q-05, §6.2 Should-Have at most). It is added later only if adopted, as a standalone table with no relationships. |
| 17 | `customers.phone` uniqueness defined as **after stripping spaces, enforced in the service layer** | SQLite `UNIQUE` compares raw text; the normalization rule makes the constraint meaningful (§4.1). |

**No other deviations.** In particular: 8 tables (not 9, not 7); money in integer piasters; no National IDs; English identifiers; stdlib only; `PRAGMA foreign_keys = ON`; parameterized SQL.

---

## Appendix A — Files

| File | Contents |
|---|---|
| `docs/DATABASE_DESIGN.md` (this file) | Full database design: stages, global rules, per-table definitions, relationships, normalization, FK actions, intended SQL, example queries, course-requirements confirmation, paper-redraw note. |
| `docs/diagrams/erd/erd.mmd` | ERD source (Mermaid `erDiagram`), rendered to `erd.png` and `erd.svg`. |
| `docs/diagrams/mapping/mapping.mmd` | Relational mapping source (Mermaid flowchart), rendered to `mapping.png` and `mapping.svg`. |

## Appendix B — References

- Course book, *Introduction to Information Systems* (IS201, Benha University, 2026/2027), Ch. 2 §§2.3–2.4 (pp. 50–59) — five-step database development, ERD concepts; Ch. 4 §4.3 (p. 116) — requirements, MoSCoW, UI design; Ch. 4 §4.2 (pp. 114–115) — feasibility.
- TA sections W9 (SQLite: types, constraints, placeholders, `sqlite3` workflow) and W10 (3-tier capstone: `database.py` / `models.py` / `service.py` / `gui.py` / `main.py`, layer rules, `test_console.py`, Rubric).
- Instructor deck, slide 2 (requirements: 3+ related tables with PK/FK/constraints; CRUD + search; 2+ business rules; one CSV report; 3 console tests) and slide 3 (7-step build process; file names `schema.sql`, `database.py`, `test_console.py`).
- TA note `more.txt` — ERD + Mapping drawn on paper, from every team, on discussion day.
- Re-analysis report `REANALYSIS_TKINTER_DESKTOP_AR.md` — §4 (requirements), §8 (preliminary design), §9 (learning gaps G-1–G-3: JOIN, FKs, ERD→Mapping), §11 (risks R-5, R-7, R-12).
- SQLite Foreign Key Support — https://www.sqlite.org/foreignkeys.html (FKs are off by default; `PRAGMA foreign_keys = ON` per connection).
- Python `sqlite3` documentation — https://docs.python.org/3/library/sqlite3.html (placeholders, transactions).
