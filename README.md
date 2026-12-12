<p align="center"><img src="docs/icon.png" alt="Wedding Hall icon" width="96" height="96"></p>

# Wedding Hall Management System — Tkinter Desktop Edition


Website: https://el3ssal.github.io/IS201-Course-Project/ ([العربية](https://el3ssal.github.io/IS201-Course-Project/index-ar.html))
[العربية](README.ar.md) | English

[![CI](https://github.com/el3ssal/IS201-Course-Project/actions/workflows/ci.yml/badge.svg)](https://github.com/el3ssal/IS201-Course-Project/actions/workflows/ci.yml) [![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-blue.svg)](#license) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](#installation)

A desktop application for managing a wedding hall, built for the
Introduction to Information Systems (IS201) course project at Benha
University, Faculty of Computers and Artificial Intelligence.

It manages customers, halls, event packages and services, bookings
(with double-booking prevention and itemized pricing), payments
(with automatic confirmation at a 30% deposit) and simple reports
with CSV export — in one desktop window, with a SQLite database.

This desktop edition is a separate, simpler rebuild for the course:
seven screens, eight database tables, no external dependencies.

![Wedding Hall Management System dashboard](assets/screenshots/is201-01-dashboard.png)

## Technology stack

| Component | Technology |
|---|---|
| Programming language | Python 3.12+ (documented/tested on 3.12.3) |
| GUI | Tkinter / ttk (standard library) |
| Database | SQLite |
| Database interface | `sqlite3` (standard library) |
| Data export | `csv` (standard library) |
| Date validation | `datetime` (standard library) |
| Testing | Python standard library (`test_console.py`) |
| External dependencies | None |

Documented and tested on Python 3.12.3; the core (service + database
layers and the 12 console tests) is also verified on Python 3.14.3.
The GUI screens still need visual confirmation on newer versions.

On Linux, Tkinter needs the system package (for example
`sudo apt install python3-tk` on Debian/Ubuntu). On Windows and
macOS it ships with the standard Python installer.

## Features

- **Dashboard** — active halls, upcoming bookings, pending bookings
  and this month's payments, computed live from the database, plus
  an upcoming-bookings table. A "Load Demo Data" button adds the
  sample dataset (2 halls, 1 customer, 1 package, 2 services) —
  only into an empty database, and only after a confirmation dialog.
- **Customers** — full CRUD, search by name or phone, duplicate
  phone prevention (spaces ignored), email format validation, and
  a customer's bookings. The phone number must be exactly 11 digits
  starting with 01 (spaces are ignored and it is stored clean).
  Input fields reject obviously wrong characters as you type:
  phone and number fields take digits only, prices allow at most
  two decimals, the email field takes no spaces, and date/time
  fields format themselves while typing (`20261225` becomes
  `2026-12-25`, `1830` becomes `18:30`).
- **Halls** — full CRUD, three statuses (Active / Maintenance /
  Inactive), search by name, filter by status. Only Active halls
  can receive new bookings.
- **Packages & Services** — packages and services with CRUD and
  activate/deactivate, and a Many-to-Many link (a package includes
  several services; a service belongs to several packages).
- **Bookings** — create / view / update / cancel / delete, search and
  filters (date, hall, customer, status), an itemized price
  preview before saving, and availability checking. Overlapping
  bookings for the same hall are rejected (half-open interval
  rule); adjacent bookings are accepted. A booking with payments
  cannot change price-affecting details. Deleting is permanent and
  meant for a booking entered by mistake; if the booking has
  recorded payments, a confirmation names the paid amount and
  warns that its payment history will be deleted too (nothing is
  removed silently).
- **Payments** — record payments (Cash, Bank transfer, Card),
  see total / paid / remaining, and the payment history.
  Payments are append-only while a booking exists; they are removed
  only when the booking itself is deleted after an explicit
  confirmation. When payments reach 30% of the booking total, the
  booking becomes Confirmed automatically.
- **Search & Reports** — Bookings Report, Payments Report and
  Hall Booking Summary, with filters and CSV export
  (`csv.DictWriter`, UTF-8 with BOM, file chosen with a save dialog).

Money is stored as integer piasters (1 EGP = 100 piasters) — no
floating-point arithmetic is used for stored amounts. Prices are
frozen at booking time, so later catalogue changes never rewrite
history.

## Installation

No installation beyond Python itself — there are no third-party
dependencies and no `requirements.txt`.

```bash
git clone https://github.com/el3ssal/IS201-Course-Project.git
cd IS201-Course-Project
python3 --version        # 3.12 or newer (documented on 3.12.3)
python3 -c "import tkinter; print(tkinter.TkVersion)"   # must print 8.6
```

On Windows use `python` instead of `python3`.

## Running the application

```bash
python3 main.py
```

On Windows:

```powershell
python main.py
```

The first launch creates `wedding_hall.db` next to `main.py`.
No demo data is seeded automatically and no browser or server is
involved — this is a desktop program. To try the app with sample
rows, use the "Load Demo Data" button on the Dashboard: it adds
2 demo halls, 1 demo customer, 1 demo package and 2 demo services,
only into an empty database and only after a confirmation dialog.

## Running the tests

```bash
python3 test_console.py
```

The console tests use fresh in-memory SQLite databases and never
open a window. They cover the three required cases (invalid input
rejected, booking conflict prevented with adjacent bookings
accepted, payment and deposit confirmation) plus focused extras
(foreign keys, edit restrictions, price freeze after payment,
strict dates, cancellation safety, booking delete, reports, CSV
export, demo seed).
Expected output: `13/13 tests passed. ALL TESTS PASSED`.

## Database overview

Eight tables (see `documentation/DATABASE_DESIGN.md` for the full design,
and `documentation/diagrams/erd/` + `documentation/diagrams/mapping/` for the ERD
and the relational mapping — both must also be reproducible on
paper for the oral discussion):

| Table | Purpose |
|---|---|
| `customers` | Customer records; phone is unique after normalization |
| `halls` | Halls with capacity, base price and status |
| `packages` | Event packages with included guests and minimum duration |
| `services` | Optional services, `per_event` or `per_guest` |
| `package_services` | Which services a package includes (Many-to-Many) |
| `bookings` | Bookings with prices frozen at booking time |
| `booking_services` | Paid extra services on a booking, with frozen prices |
| `payments` | Append-only payment rows |

Foreign keys are enforced (`PRAGMA foreign_keys = ON`). All SQL is
parameterized. Booking creation runs inside one `BEGIN IMMEDIATE`
transaction so two bookings can never slip past the availability
check at the same time.

## Project structure

```text
main.py            # entry point — wires the tiers (TA W10 slide 19):
                   # builds the Database + the six services, passes
                   # them to App in gui.py, then starts mainloop()
gui.py             # presentation tier in ONE file (TA W10 pattern):
                   # App (takes an initialized database + the six
                   # services, built by main.py) + shared helpers +
                   # the 7 screens
                   # (Dashboard, Customers, Halls, Packages & Services,
                   #  Bookings, Payments, Search & Reports)
database.py        # Database class (SQLite connection, transactions)
models.py          # Model classes + ValidationError
service.py         # Business logic (pricing, availability, payments)
schema.sql         # the 8 CREATE TABLE statements
test_console.py    # console tests (no window opened)
documentation/     # requirements, database design, diagrams, demo script
```

Architecture is three-tier (TA W10 pattern): the GUI calls the
service layer, the service layer calls the database layer, and
errors travel upward as `ValidationError`. The GUI never writes
SQL and the service layer never imports Tkinter. `main.py` is the
only file that knows all three tiers: it builds the database,
then the services, then the GUI (W10 slide 19).

## Screenshots

> Screenshot pending: a real screenshot with demo data will be added
> here. Run the app and use "Load Demo Data" to see the screens live.

## Known limitations

- Customer data is stored as plain text in the local SQLite file
  (`wedding_hall.db` next to `main.py` — never delete it; it holds
  the real data). There is no encryption and no National ID is stored
  anywhere in this edition.
- Reports export to CSV; there is no backup/restore feature in the
  approved scope, so copy the database file yourself before risky
  steps.
- Open instructor questions (A-01 to A-03) and cancellation/no-show
  fees still need Owner confirmation.

- No user login — the application is single-user on one computer
  (login was excluded from the approved scope).
- No quotations, contracts, installments, refunds, staff tasks,
  notifications, backup/restore, or multilingual interface —
  all excluded from the approved scope (see `documentation/REQUIREMENTS.md`).
- The demo seed data is a minimal sample, not real hall data.
- Booking totals of 0 piasters can never auto-confirm (no payment
  can be recorded against a zero remaining balance).
- A booking whose extra service was later deactivated cannot be
  edited — unless it already has payments: a paid booking's price
  is frozen, so a date/notes edit does not re-validate the
  catalogue (BR-06/BR-07).
- The wedding-hall topic itself is not one of the instructor
  deck's sixteen listed ideas — instructor acceptance is still
  open (see `documentation/REQUIREMENTS.md`, OQ-01). The design stays
  adaptable to the closest analogue, Hotel Booking Desk.
- The instructor deck's Sequence diagrams label the UI
  "UI (Gradio)" and its roadmaps end with "Every screen works in
  browser", while the TA sections require a Tkinter desktop
  application — this discrepancy is recorded in
  `documentation/REQUIREMENTS.md` (OQ-02), not resolved silently.

## Team

Six students of the Faculty of Computers and Artificial Intelligence,
Benha University. Every member studies and understands the entire
application — there is no permanent per-module ownership; see
`TEAM_PLAN.md` for the shared learning roadmap.

## License

Licensed under either of

- Apache License, Version 2.0 ([LICENSE-APACHE](LICENSE-APACHE))
- MIT license ([LICENSE-MIT](LICENSE-MIT))

at your option. Unless you explicitly state otherwise, any contribution
intentionally submitted for inclusion in this project shall be dual
licensed as above, without any additional terms or conditions.

## Screenshots

![is201-02-customers](assets/screenshots/is201-02-customers.png)
![is201-03-halls](assets/screenshots/is201-03-halls.png)
![is201-04-packages-services](assets/screenshots/is201-04-packages-services.png)
![is201-05-bookings](assets/screenshots/is201-05-bookings.png)
![is201-06-payments](assets/screenshots/is201-06-payments.png)
![is201-07-search-reports](assets/screenshots/is201-07-search-reports.png)
