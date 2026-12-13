# HostelBooking

HostelBooking is a small web system for one hostel where guests book a single bed, not a whole room. A guest finds a
free bed for their dates, books it and pays for it at once; a receptionist checks guests in and out. Today bookings are
taken by phone and in a messenger and written into a shared spreadsheet: sometimes one bed is promised to two guests,
and sometimes a bed is kept for a person who never paid and never came.

| | |
|---|---|
| **Author** | Stasiv Vladyslav, IPZ-33 (variant 13) |
| **Roles** | Guest, Receptionist |
| **Main use case** | UC2 Book Bed |
| **Entity with a life cycle** | Reservation: PendingPayment → Confirmed → CheckedIn → CheckedOut; also Cancelled or NoShow |
| **External system** | Payment Provider (simulated in the code: no money moves, its answer is sent by hand or by a test) |

## Labs

| Lab | What is in it | Page |
|---|---|---|
| 1 — Requirements | use case diagram; specification of UC2 | [docs/1-requirements](docs/1-requirements/README.md) |
| 2 — Structure and data | class diagram; ERD; how one maps to the other | [docs/2-structure](docs/2-structure/README.md) |
| 3 — Behavior | sequence diagram of UC2; state machine of Reservation with its state-event table | [docs/3-behavior](docs/3-behavior/README.md) |
| 4 — Architecture | C4 model: system context and container views; one decision record | [docs/4-architecture](docs/4-architecture/README.md) |
| 5 — Build and check | the code of UC2, its tests, and the code compared with the models | [docs/5-build](docs/5-build/README.md) |

How AI was used: [docs/ai-log.md](docs/ai-log.md).

## Run the code

Python 3.10 or newer; nothing else to install.

```bash
python src/api.py
```

```bash
python -m unittest discover -s tests -v
```

Example requests: [docs/5-build](docs/5-build/README.md#how-to-run-it).

## Business rules

| # | Rule |
|---|---|
| BR-1 | For one night a bed has at most one *active* reservation — PendingPayment, Confirmed or CheckedIn. The night of the check-out day is already free. |
| BR-2 | A reservation lasts at least one night, and its check-in date is not in the past. |
| BR-3 | An unpaid reservation holds the bed for 15 minutes and is then cancelled. |
| BR-4 | A guest can cancel a paid reservation before the check-in date (not on the day itself); the money is returned in full. |
| BR-5 | A guest can be checked in only on the check-in date. |
| BR-6 | If the guest has not come by the end of the check-in day, the reservation becomes NoShow: the bed is released and the money is not returned. |
| BR-7 | A payment that arrives after the reservation was cancelled is returned in full. |
