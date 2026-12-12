# Software Requirements Specification (SRS) — Wedding Hall Management System, Tkinter Desktop Edition

| Item | Detail |
|---|---|
| Course | Introduction to Information Systems — IS201, Faculty of Computers and Artificial Intelligence, Benha University, 2026/2027 |
| Team | 6 members |
| Version | 1.0 — Phase 1 design (requirements only; no implementation in this document) |
| Stack | Python 3.12.3, Tkinter / ttk, SQLite (`sqlite3`), `csv`, `datetime`, native Python OOP classes, stdlib testing — **zero external dependencies** |
| Architecture | 3-tier (GUI → service/logic → database), TA W10 pattern: `main.py`, `schema.sql`, `database.py`, `models.py`, `service.py`, `gui.py`, `test_console.py` |
| Basis | Re-analysis report `REANALYSIS_TKINTER_DESKTOP_AR.md` (30 Nov 2026), esp. §4 academic constraints, §6 scope, §11 risks, §13 unresolved questions |
| Status | **Draft pending instructor confirmation** — see §11 Open Questions. Do not treat unresolved items as approved. |

> Terminology note: this SRS is an English-language deliverable. All UI labels, buttons, headings, messages and database identifiers are in English. User-entered names and notes may be in Arabic (Arabic text is accepted and stored as Unicode); no custom RTL infrastructure is built.

## 1. Problem Statement

Wedding halls in Benha are typically managed with paper notebooks, phone calls and spreadsheets. That causes double-booked dates, lost customer details, inconsistent pricing (hall + package + extra guests + extra services − discount, computed by hand), and no reliable record of what was paid versus what is still owed. The system replaces that with a single-user desktop application that records customers, halls, packages/services, bookings, prices and payments in one local SQLite database, prevents double-booking, computes prices item by item, and exports reports to CSV.

## 2. Objectives

1. Record every booking once, with its customer, hall, package, date/time, guests and frozen price.
2. Prevent double-booking of a hall for overlapping times (BR-01).
3. Compute the booking price transparently, with an itemized breakdown shown before saving (BR-07).
4. Track payments against each booking, confirm a booking automatically when the 30% deposit is reached (BR-02), and never allow overpayment.
5. Provide search and three standard reports with CSV export, as required by the instructor deck (slide 2).
6. Stay buildable and understandable by second-year students: stdlib only, 3-tier separation, no web server, no network, no external service.

## 3. Scope

### 3.1 In scope — seven main modules only

| # | Module | Purpose |
|---|---|---|
| 1 | Dashboard | Live summary counts + upcoming bookings (real data from SQLite via the service layer) |
| 2 | Customers Management | Customer records (CRUD, search, duplicate prevention) |
| 3 | Halls Management | Hall records, capacity/price, status (CRUD, search, filter) |
| 4 | Bookings Management | Booking lifecycle, availability check, price preview, cancel |
| 5 | Packages & Services Management | Packages, services, and which services a package includes (N–M) |
| 6 | Payments Management | Recording payments, balances, payment history (append-only) |
| 7 | Search & Reports | Multi-criteria search + three reports + CSV export |

Price calculation is **integrated into the booking workflow, not a separate module**.

### 3.2 Technical scope

- **Desktop only:** no browser, no web server, no network, no LAN mode. One local SQLite file, one user at a time.
- **No external libraries:** no Gradio / Flask / Django / React / SQLAlchemy / Pandas. `tkinter`, `ttk`, `sqlite3`, `csv`, `datetime` and stdlib testing only.
- **Language/data:** English labels, buttons, headings and messages; English DB identifiers; Arabic accepted in user-entered names/notes; a Unicode-compatible font; no custom RTL infrastructure.
- **Privacy:** do **not** store National IDs or other unnecessary sensitive personal information. (Re-analysis §6.2.C.8: encryption and key-management infrastructure is out of scope; the Gradio version's Fernet-encrypted National ID is deliberately not carried over.)

### 3.3 Out of scope

The following are explicitly **out of scope** for this edition (§5 of the approved baseline; cf. re-analysis §6.2.C):

1. advanced role-based access control; 2. five-role employee administration; 3. contracts and contract versioning; 4. installment management; 5. advanced refund workflows; 6. staff and task management; 7. notifications and audit logs; 8. advanced calendar and scheduling algorithms; 9. advanced encryption and key-management infrastructure; 10. Remember Me and persistent sessions; 11. complex backup and restore; 12. full multilingual infrastructure; 13. advanced configuration settings; 14. smart scheduling or AI features; 15. customer portals; 16. online payment gateways; 17. email/SMS/WhatsApp integration; 18. advanced supplier or inventory management; 19. quotations in the initial version; 20. user login in the initial version.

## 4. Functional Requirements

Conventions: `FR-nn` = functional requirement; `V-nn` = booking validation; `BR-nn` = business rule (§8); `PAY-nn` = payment rule. All validation failures show a clear error message (`messagebox.showerror`); success is confirmed with `messagebox.showinfo` or a status-bar message. Validation lives in the logic tier and raises a custom exception (e.g. `ValidationError`); the GUI never writes SQL and the logic tier never imports Tkinter (TA W10 tier rules).

### 4.1 Module 1 — Dashboard

- **FR-01** The Dashboard shows the total number of active halls.
- **FR-02** The Dashboard shows the number of upcoming bookings.
- **FR-03** The Dashboard shows the number of pending bookings.
- **FR-04** The Dashboard shows the payments recorded during the current month.
- **FR-05** The Dashboard shows a small table of upcoming bookings (customer, hall, event date, status).
- All Dashboard figures are computed live from SQLite via the service layer; **no hardcoded statistics**. No customizable widgets and no role-dependent dashboards.

### 4.2 Module 2 — Customers Management

Customer fields: `id`, `name`, `phone`, `email` (optional), `address` (optional), `notes` (optional), `created_at`.

- **FR-06** Create, read, update and delete customers (CRUD).
- **FR-07** A customer can be deleted only when no dependent bookings exist.
- **FR-08** Search customers by name or phone.
- **FR-09** View a customer's details together with that customer's bookings.
- **FR-10** Name is required (non-empty); phone is required and must be exactly 11 digits starting with `01` (an Egyptian mobile number; spaces are ignored before the check, so `0100 000 0001` is accepted and stored as `01000000001`).
- **FR-11** Phone numbers are normalized (spaces removed/trimmed) before duplicate checking; duplicate normalized phones are rejected.
- **FR-12** Email format is validated when an email is supplied; invalid format is rejected with a clear error message. No National ID verification or encryption is performed.

### 4.3 Module 3 — Halls Management

Hall fields: `id`, `name`, `capacity`, `base_price`, `status`, `facilities/description`. Statuses: `Active`, `Maintenance`, `Inactive`.

- **FR-13** Create, read, update and delete halls (CRUD).
- **FR-14** Deactivate a hall (set `Maintenance`/`Inactive`) and reactivate it (`Active`).
- **FR-15** A hall can be deleted only if no dependent bookings exist; a hall with booking history must not be permanently deleted (BR-11).
- **FR-16** Search halls by name; filter halls by status.
- **FR-17** Hall name must be unique.
- **FR-18** Capacity must be a positive integer; base price must be non-negative.
- **FR-19** Only `Active` halls accept new bookings. No weekly/special opening hours, maintenance scheduling, or multiple schedules are supported.

### 4.4 Module 4 — Bookings Management

Booking fields: `id`, `customer_id`, `hall_id`, `package_id`, `event_date`, `start_time`, `end_time`, `guests`, `status`, `hall_price_at_booking`, `package_price_at_booking`, `extra_guest_cost_at_booking`, `discount_percent`, `total_price`, `notes`, `created_at`; plus selected additional services via `booking_services`. Statuses **only**: `Pending`, `Confirmed`, `Cancelled`.

- **FR-27** Create a booking; a new booking starts as `Pending`.
- **FR-28** View all bookings; view the details of one booking.
- **FR-29** Update an eligible booking (see editing restrictions, BR-06).
- **FR-30** Cancel a booking. A cancelled booking does not occupy the hall schedule (BR-16).
- **FR-31** Search bookings and filter by date, hall, customer and status.
- **FR-32** Calculate and display the itemized price **before** saving the booking.
- **FR-33** Check availability **before** creating the booking.
- **FR-34** A booking becomes `Confirmed` automatically when recorded payments reach the 30% deposit threshold (BR-02). There is no automatic expiration and no background process; `Pending` bookings **do** occupy the hall schedule.

**Booking validations (all 14 must hold; each failure is rejected with a clear message):**

| # | Validation |
|---|---|
| V-01 | Customer exists. |
| V-02 | Hall exists and is `Active`. |
| V-03 | Package exists and is `Active`. |
| V-04 | Guests is positive. |
| V-05 | Guests ≤ hall capacity. |
| V-06 | Event date is valid. |
| V-07 | Event date is not in the past (for a new booking). |
| V-08 | Start/end times are valid. |
| V-09 | End time is after start time. |
| V-10 | No overnight events (event ends on the same calendar day it starts). |
| V-11 | Duration satisfies the package minimum (`min_duration_minutes`). |
| V-12 | Additional services are valid and active. |
| V-13 | Discount ≤ 20%. |
| V-14 | No overlapping booking for the hall (BR-01). |

**Double-booking prevention (BR-01):** half-open interval rule — an overlap exists when `existing_start < new_end AND existing_end > new_start`. Adjacent bookings are accepted (e.g. 18:00–20:00 followed by 20:00–22:00); overlapping bookings are rejected. The check includes `Pending` **and** `Confirmed` bookings, and runs inside a DB transaction during creation (`BEGIN IMMEDIATE`). On update of the date or hall, the check is repeated, excluding the booking itself.

**Editing restrictions (BR-06):** a booking with no payments can be edited; once a payment is recorded, price-affecting details cannot change; a paid booking can still be cancelled; historical payments are never silently modified. No rescheduling workflows or complex policy snapshots are supported.

### 4.5 Module 5 — Packages & Services Management

Package fields: `id`, `name`, `description`, `base_price`, `included_guests`, `extra_guest_price`, `min_duration_minutes`, `is_active`. Service fields: `id`, `name`, `description`, `unit_price`, `pricing_type`, `is_active`. Pricing types: `per_event`, `per_guest` (**no hourly pricing**). Packages and services are linked Many-to-Many via a `package_services` junction table: a package includes several services; a service belongs to multiple packages.

- **FR-20** CRUD for packages, plus deactivate/reactivate (`is_active`).
- **FR-21** CRUD for services, plus deactivate/reactivate (`is_active`).
- **FR-22** Select the services included in a package and display the included services for a package.
- **FR-23** Duplicate service–package associations are prevented.
- **FR-24** Package/service names must be non-empty; prices must be non-negative; `included_guests` must be non-negative; `min_duration_minutes` must be positive.
- **FR-25** Inactive services cannot be selected for new bookings.
- **FR-26** No permanent deletion of a package or service when historical booking records depend on it.

### 4.6 Price calculation (integrated into the booking workflow, §4.4)

- **FR-35** Subtotal = Hall Price + Package Price + Additional Guest Cost + Additional Services Cost; Final Price = Subtotal − Discount.
- **FR-36** Hall Price = the hall's base price at booking time; Package Price = the package's base price at booking time (both frozen at booking time, BR-07).
- **FR-37** Additional Guest Cost = extra guests × package `extra_guest_price` (extra guests = guests above `included_guests`, if any).
- **FR-38** Additional Services Cost = the sum of the selected additional services. Included package services appear as included, are never charged twice, and are never re-added as paid extras (BR-13).
- **FR-39** Additional service pricing: `per_event` = unit price × quantity; `per_guest` = unit price × number of guests × selected quantity only when the service design explicitly needs a quantity, otherwise guest count once.
- **FR-40** Discount is 0–20% (V-13 / BR-03). The itemized breakdown is shown before saving.
- **FR-41** Money is stored as **integer piasters** (1 EGP = 100 piasters); no floating-point arithmetic is used for stored money (BR-04).

### 4.7 Module 6 — Payments Management

Payment fields: `id`, `booking_id`, `amount`, `method`, `paid_at`, `note`. Methods: `Cash`, `Bank transfer`, `Card`.

- **FR-42** Select a booking and show its total price, total paid and remaining balance.
- **FR-43** Enter a new payment for the selected booking.
- **FR-44** View the payment history for a booking.
- **FR-45** Payments are **append-only** while their booking exists: recorded payments cannot be edited or deleted individually (BR-05). They are removed only when the booking itself is permanently deleted after an explicit confirmation (FR-53, BR-19).

**Payment rules:**

| # | Rule |
|---|---|
| PAY-01 | Amount must be positive. |
| PAY-02 | A payment cannot exceed the remaining balance. |
| PAY-03 | A `Cancelled` booking cannot receive a new payment. |
| PAY-04 | Every payment references an existing booking. |
| PAY-05 | Payments are separate rows; total paid = `SUM(payments.amount)`; remaining = total − total paid. |
| PAY-06 | Do **not** store a duplicated `deposit_paid` field in `bookings`; derive the total from the payments table. |
| PAY-07 | Required Deposit = 30% of the booking total; when accumulated payments reach or exceed it, `Pending` → `Confirmed` automatically after a successful payment (BR-02). |
| PAY-08 | A cancelled booking keeps its historical payments, clearly marked as cancelled in reports. |

No installments, automatic charges, late fees, or refunds are supported.

### 4.8 Module 7 — Search & Reports

- **FR-46** Search by customer name, customer phone, hall name, booking ID, event date, and booking status, using parameterized SQL + `LIKE`; multi-criteria filtering is supported.
- **FR-47** **Bookings Report:** booking ID, customer, hall, event date, guests, status, booking total, recorded payments, remaining balance.
- **FR-48** **Payments Report:** payment ID, booking ID, customer, payment date, amount, method, booking status.
- **FR-49** **Hall Booking Summary:** number of bookings per hall within a selected period.
- **FR-50** Reports use `JOIN`, `GROUP BY`, `SUM` and `COUNT` as appropriate.
- **FR-51** CSV export is an explicit academic requirement: `csv` module, `csv.DictWriter`, `newline=""`, UTF-8 with BOM (`utf-8-sig`), file chosen via `tkinter.filedialog.asksaveasfilename()`; the export covers the currently selected report and its filtered results. No Pandas or Excel library is used.
- **FR-52** **Load Demo Data (Dashboard):** a manual button on the Dashboard loads the demo dataset (2 demo halls, 1 demo customer, 1 demo package and 2 demo services, all named with a `(demo)` suffix, via `seed_demo_data()`); it shows a confirmation dialog first, works only on an empty database (refused with an error when any customer, hall, package, service or booking exists), and never runs automatically on launch.
- **FR-53** **Delete booking (permanent):** a "Delete Booking" button on the Bookings screen permanently deletes the selected booking (for a booking entered by mistake; cancelling remains the normal way to end a real booking). Any booking may be deleted, including a `Cancelled` one. If the booking has recorded payments, an explicit confirmation first names the paid amount and warns that the payment history will be deleted too; without that confirmation nothing is removed. The delete runs in one `BEGIN IMMEDIATE` transaction (BR-19) and frees the hall's time slot.

## 5. Data Model (summary)

Entities (all with `id INTEGER PRIMARY KEY AUTOINCREMENT` unless a composite key is stated): `customers`, `halls`, `packages`, `services`, `package_services` (junction, composite PK `package_id, service_id`), `bookings` (FKs → `customers`, `halls`, `packages`), `booking_services` (junction, composite PK `booking_id, service_id`, with frozen `price_at_booking` and `quantity`), `payments` (FK → `bookings`). Foreign keys are enforced (`PRAGMA foreign_keys = ON`); constraints include `UNIQUE` (normalized phone, hall name, package/service name), `CHECK` (capacity > 0, prices ≥ 0, guests > 0, discount 0–20, status/method value lists). Dates are stored as ISO text (`YYYY-MM-DD`, `HH:MM`); money as integer piasters. The full schema lives in `schema.sql`; the ERD and its mapping are drawn on paper for the discussion day (TA instruction in `more.txt`, re-analysis §4.1/§11 R-5).

## 6. Non-Functional Requirements

| # | Requirement |
|---|---|
| NFR-01 | **Usability:** a second-year student can complete add-customer → add-hall → create-booking → record-payment without training beyond the README; forms use `grid()` layout, `ttk.Treeview` tables, `Combobox` pickers and `messagebox` feedback (TA W7–W8 patterns). |
| NFR-02 | **Performance:** all listed operations run interactively on a local SQLite file (single user, hundreds of rows); no operation requires a network call. |
| NFR-03 | **Reliability:** every write that must be atomic (notably booking creation with its availability re-check) runs in a transaction; failed validation leaves the database unchanged; `PRAGMA foreign_keys = ON` on every connection. |
| NFR-04 | **Maintainability:** strict 3-tier separation — GUI never writes SQL, logic never imports Tkinter, data tier holds no business rules, calls go downward only, errors travel upward (TA W10, slide 6). |
| NFR-05 | **Portability:** stdlib only — runs with a plain Python 3.12.3 install, no `pip install`, no internet, no external service. |
| NFR-06 | **English UI:** all labels, buttons, headings and messages in English; Arabic accepted only in user-entered names/notes (Unicode). |

## 7. MoSCoW Prioritization

| Priority | Requirements |
|---|---|
| **Must have** | FR-01–FR-53 (all seven modules, price calculation, availability check, 30% deposit rule, CSV export, demo-data button, booking delete); BR-01–BR-19; V-01–V-14; NFR-01–NFR-06. Without these the system does not meet instructor-deck slide 2. |
| **Should have** | Dashboard polish (FR-01–FR-05 are already Must, but extra summary cards are Should); printable booking summary. |
| **Could have** | Simple single-user login (TA W10 lists login only as a bonus; the approved baseline puts user login out of scope for the initial version — see §3.3 item 20; adding it later needs a team decision, re-analysis Q-05). |
| **Won't have (this version)** | Everything in §3.3, including quotations, contracts, installments, refunds, RBAC, notifications/audit logs, AI/smart scheduling, multilingual UI, and any web/network feature. |

## 8. Business Rules

| # | Rule |
|---|---|
| BR-01 | No overlapping bookings for the same hall: half-open interval `[start, end)`; overlap iff `existing_start < new_end AND existing_end > new_start`; adjacent bookings accepted; `Pending` and `Confirmed` both block; check inside `BEGIN IMMEDIATE` at creation, repeated (excluding self) on date/hall update. |
| BR-02 | Deposit rule: Required Deposit = 30% of booking total; when accumulated payments reach/exceed it, `Pending` → `Confirmed` automatically after a successful payment. |
| BR-03 | Discount cap: discount ≤ 20% of the subtotal. |
| BR-04 | Money is stored as integer piasters (1 EGP = 100 piasters); no floating-point for stored money. |
| BR-05 | Payments are append-only while their booking exists: no edit/delete of recorded payments. The single exception is FR-53/BR-19: deleting the booking itself, after explicit confirmation, removes its payment history with it. |
| BR-06 | Edit restriction: no price-affecting edit once a payment exists; a paid booking can still be cancelled; historical payments are never silently modified. |
| BR-07 | Prices are frozen at booking time (`hall_price_at_booking`, `package_price_at_booking`, `extra_guest_cost_at_booking`, `price_at_booking` per service); later catalogue changes never rewrite a saved booking. |
| BR-08 | Guests ≤ hall capacity (V-05); guests must be positive (V-04). |
| BR-09 | Customer phone is unique after normalization (spaces removed/trimmed before duplicate checking). |
| BR-10 | Hall name is unique. |
| BR-11 | Only `Active` halls accept new bookings; a hall with booking history must not be permanently deleted; deletion is blocked while dependent bookings exist. |
| BR-12 | A customer, package or service with dependent (historical) bookings cannot be permanently deleted. |
| BR-13 | Services included in a package are shown as included, never charged twice, and never re-added as paid extras; inactive services cannot be selected for new bookings. |
| BR-14 | A payment cannot exceed the remaining balance; a `Cancelled` booking cannot receive a new payment. |
| BR-15 | No overnight events; end time must be after start time; duration must satisfy the package minimum. |
| BR-16 | `Pending` bookings occupy the hall schedule; `Cancelled` bookings do not; there is no automatic expiration and no background process. |
| BR-17 | Total paid = `SUM(payments.amount)`; remaining = total − total paid; no duplicated `deposit_paid` field is stored in `bookings`. |
| BR-18 | No National IDs or other unnecessary sensitive personal information are stored. |
| BR-19 | Booking delete is permanent and explicit: any booking (including `Cancelled`) may be deleted; a booking with payments is deleted only after a confirmation naming the paid amount and warning that the payment history goes with it; the check and the deletes run in one `BEGIN IMMEDIATE` transaction so a racing payment is never silently lost. |

## 9. Major Use Cases

| # | Use case | Actor | Preconditions | Main flow | Alternate / error flows |
|---|---|---|---|---|---|
| UC-01 | Add customer | Hall staff (single user) | None | Open Customers → enter name, phone, optional email/address/notes → Save → customer appears in the list. | Empty name / missing phone / phone not 11 digits starting with 01 / duplicate normalized phone / invalid email → clear error, nothing saved (FR-10–FR-12). |
| UC-02 | Add hall | Hall staff | None | Open Halls → enter name, capacity, base price, status, facilities → Save → hall listed as `Active`. | Duplicate name / capacity ≤ 0 / negative price → error, nothing saved (FR-17–FR-18). |
| UC-03 | Create booking | Hall staff | Customer, `Active` hall and `Active` package exist | Open Bookings → pick customer, hall, package, date, start/end times, guests, additional services → Calculate price (itemized breakdown shown) → Check availability → Save → booking created as `Pending` with frozen prices. | Any V-01–V-14 failure (incl. overlap, over-capacity, past date, discount > 20%) → error, nothing saved; adjacent time slot is accepted, overlapping is rejected (BR-01). |
| UC-04 | Record payment | Hall staff | Booking exists and is not `Cancelled` | Open Payments → select booking (total / paid / remaining shown) → enter amount and method → Save → payment recorded; if accumulated payments reach 30% of the total, booking becomes `Confirmed`. | Amount ≤ 0 / amount > remaining / booking `Cancelled` → error, nothing recorded (PAY-01–PAY-03); recorded payments cannot be edited or deleted (BR-05). |
| UC-05 | Search | Hall staff | Records exist | Enter criteria (customer name/phone, hall name, booking ID, date, status) → results listed; combine criteria to narrow. | No matches → empty result list with a clear "no results" message; search uses parameterized SQL + `LIKE` (FR-46). |
| UC-06 | Export report | Hall staff | Report selected, optional filters set | Open Reports → choose one of the three reports → apply period/status filters → Export CSV → choose file via save dialog → CSV written (`utf-8-sig`, `csv.DictWriter`). | No rows match the filter → empty CSV with headers only; cancelled dialog → no file written (FR-51). |
| UC-07 | Delete booking | Hall staff | Booking exists (entered by mistake) | Open Bookings → select the booking → Delete Booking → confirm → booking removed permanently and the time slot is freed. | Booking has payments → confirmation names the paid amount and warns the payment history will be deleted too; answering No → nothing removed (FR-53, BR-19). |

## 10. Traceability to Academic Requirements

**Instructor deck, slide 2** (re-analysis §4.1) — each item is met by this SRS:

| Deck requirement (slide 2) | Covered by |
|---|---|
| 3+ related tables with PK, FK and constraints | §5: 8 tables, FKs, `UNIQUE`/`CHECK` constraints |
| 3+ classes | `Hall`, `Customer`, `Booking`, `Package`, `Service`, `Payment` models (+ services) |
| Validation with a custom exception | §4 intro + §6 NFR-04: `ValidationError` raised in the logic tier, shown via `messagebox.showerror` |
| CRUD + search | FR-06, FR-13, FR-20/21, FR-27–31, FR-46 |
| 2+ business rules in the logic tier | §8: BR-01–BR-19 (e.g. half-open overlap, 30% deposit, 20% discount cap) |
| `try/except` + Info / Error notifications | `try/except ValueError` around numeric input; `messagebox.showinfo` / `showerror` (functional equivalent of the deck's `gr.Info`/`gr.Error` — see note below) |
| 1 CSV report | FR-47–FR-51: three reports, CSV export required |
| 3 console test cases incl. bad input | `test_console.py` against `:memory:` SQLite (delivery item; test design is a later phase) |
| Delivery: code + README + 4 diagrams + 2-minute demo | Delivery checklist for the implementation phase; the 4 diagrams are Use Case, Activity, Sequence and DFD. In the Sequence diagram the UI actor is `UI (Tkinter)`, not `UI (Gradio)` — see §11, OQ-02/OQ-04. |

**W10 rubric (TA sections, W10)** — Architecture 25, Database 20, OOP 20, GUI 20, Features & Testing 15 (= 100). This is a **self-assessment target** for the team, **not** the instructor deck's grading rubric: the deck contains no rubric (the word "rubric" does not appear in it; re-analysis §4.5). No grade weight for this project is confirmed anywhere (see §11, OQ-03).

**Note on the Tkinter/Gradio discrepancy (re-analysis §4.2, §11 R-1):** the TA sections (211 slides) teach Tkinter and the W10 capstone is titled "Tkinter GUI + OOP Logic + SQLite Database"; the instructor deck never names a UI technology in its slide-2 requirements, but all 16 Sequence diagrams label the UI `UI (Gradio)` and every roadmap ends with "Every screen works in browser". This SRS follows the TA sections (Tkinter desktop, no browser). The discrepancy is recorded here as an open question (OQ-02), not resolved silently.

## 11. Open Questions (unresolved — do not invent answers)

| # | Question | Asked of | Status / note |
|---|---|---|---|
| OQ-01 | Is the wedding-hall topic accepted as a custom project idea, although it is **not** among the instructor deck's 16 ideas? (Closest analogue: Idea 03, Hotel Booking Desk.) | Instructor | **Open since 26 Nov 2026** (re-analysis §4.3, Q-01; §11 R-2). Do **not** claim approval. Fallback if refused: Idea 03 verbatim. |
| OQ-02 | Is a Tkinter/ttk desktop application accepted instead of Gradio/browser, given the deck's `UI (Gradio)` Sequence diagrams and "Every screen works in browser" roadmaps? | Instructor / TA | **Open** (re-analysis Q-02; §11 R-1). The TA sections require Tkinter; the deck implicitly assumes a browser. |
| OQ-03 | What are the submission deadline, submission format and grading weights/rubric for the project? | Instructor | **Open; no confirmed deadline or format.** No date is stated in this SRS — all dates remain adjustable. (Re-analysis Q-03; §4.5.) |
| OQ-04 | Do the delivery items (code + README + 4 diagrams + 2-minute demo) stay the same for the desktop edition, with the Sequence diagram relabelled `UI (Tkinter)`, plus ERD + Mapping on paper on discussion day? | Instructor / TA | **Open** (re-analysis Q-07; §11 R-5). |
| OQ-05 | UI language: English (recommended — matches all academic sources, avoids manual RTL in Tkinter) or Arabic (cost: doubled strings + manual RTL)? | Team | **Open** (re-analysis Q-04; §6.3). This SRS assumes English unless the team decides otherwise and records the cost. |

## 12. References

- Re-analysis report: `../REANALYSIS_TKINTER_DESKTOP_AR.md` (§4 academic constraints, §6 scope, §8 preliminary DB design, §11 risks, §13 unresolved questions).
- Instructor deck `Final_Project_Ideas_Full.pptx`, slide 2 (requirements) and slide 3 (7-step build process: page plan → `schema.sql` → `database.py` → validated classes → working screens → `test_console.py` → final package).
- TA sections `Python_W1_W10.pptx` (W7–W8 Tkinter/ttk, W9 SQLite, W10 3-tier capstone + rubric).
- Course book, *Introduction to Information Systems* (IS201), Ch. 2 (5-step DB design, ERD), Ch. 4 (SDLC, MoSCoW, testing incl. UAT), Ch. 6 (DSS/reporting).
- Python 3.12.3 docs: `tkinter`, `tkinter.ttk`, `sqlite3`, `csv`, `datetime` (stdlib only).
