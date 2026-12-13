# Lab 5 — Build and check

## What was built

One vertical slice — the main use case **UC2 Book Bed**, from a request to the API down to the database — plus the whole
life cycle of a reservation (payment, cancellation, check-in, check-out, time events).

| File | What it is | Model it follows |
|---|---|---|
| [src/api.py](../../src/api.py) | the **API** container: turns an HTTP request into a call, and a result into an answer | the [sequence diagram](../3-behavior/README.md), the [C4 containers](../4-architecture/README.md) |
| [src/reservations.py](../../src/reservations.py) | the business rules, `book()` and the state machine — **one table of transitions** | the [specification of UC2](../1-requirements/README.md), the [state machine](../3-behavior/README.md#state-machine-reservation) |
| [src/db.py](../../src/db.py) | the **Database** container: the tables and the demo data | the [ERD](../2-structure/README.md#erd) |
| [src/payment_provider.py](../../src/payment_provider.py) | a stand-in for the external **Payment Provider** | the [C4 containers](../4-architecture/README.md) |
| [tests/](../../tests/) | 14 automated tests | UC2 with its extensions 4a, 4b, 5a, 6a; the state-event table; TC1–TC6 of Lab 3 |

## How to run it

Python 3.10 or newer; no libraries to install. On macOS and Linux, `python` may be called `python3`. Run the commands from
the main folder of the repository.

Start the API (the first start creates `hostel.db` with two guests, two rooms and five beds):

```bash
python src/api.py
```

In a second terminal, play through the use case. The `curl` commands are written for Git Bash, macOS and Linux: PowerShell
handles the quotes inside the JSON differently. If the dates are already in the past, take later ones.

Free beds for these dates (steps 1–2):

```bash
curl "http://localhost:8000/beds?checkInDate=2027-03-10&checkOutDate=2027-03-12"
```

Guest 1 books bed 1 (steps 3–5) — the answer is **201 Created**:

```bash
curl -X POST http://localhost:8000/reservations -H "Content-Type: application/json" -d '{"guestId": 1, "bedId": 1, "checkInDate": "2027-03-10", "checkOutDate": "2027-03-12"}'
```

```json
{
  "id": 1,
  "guestId": 1,
  "bedId": 1,
  "createdAt": "2026-12-13T16:30:26.594209",
  "checkInDate": "2027-03-10",
  "checkOutDate": "2027-03-12",
  "status": "PendingPayment",
  "amount": 800,
  "paidAt": null,
  "refundedAt": null,
  "providerReference": "pay-6611131c19a8",
  "paymentUrl": "https://payments.example/pay-6611131c19a8"
}
```

You play the Payment Provider (steps 6–7): put in the `providerReference` from your own answer and send it within 15
minutes. The answer is **200 OK**, and the status becomes `Confirmed`:

```bash
curl -X POST http://localhost:8000/payment-results -H "Content-Type: application/json" -d '{"providerReference": "pay-6611131c19a8", "event": "paymentSucceeded"}'
```

Guest 2 wants the same bed for a night that overlaps (extension 4b) — the answer is **409 Conflict**, and nothing is stored:

```bash
curl -X POST http://localhost:8000/reservations -H "Content-Type: application/json" -d '{"guestId": 2, "bedId": 1, "checkInDate": "2027-03-11", "checkOutDate": "2027-03-13"}'
```

```json
{
  "error": "the bed is already reserved for these dates"
}
```

Stop the program (Ctrl+C), start it again and check that the reservation is still there:

```bash
curl http://localhost:8000/reservations/1
```

Run the tests:

```bash
python -m unittest discover -s tests -v
```

```text
Ran 14 tests in 1.7s

OK
```

## The state machine in the code

The whole life cycle is decided in one place — the table `TRANSITIONS` in
[src/reservations.py](../../src/reservations.py), read by the function `next_state()`:

```python
TRANSITIONS = {
    ("PendingPayment", "paymentSucceeded"): "Confirmed",
    ("PendingPayment", "paymentFailed"):    "PendingPayment",   # the guest may try again
    ("PendingPayment", "cancel"):           "Cancelled",
    ("PendingPayment", "paymentTimeout"):   "Cancelled",        # after(15 min)
    ("Confirmed", "cancel"):                "Cancelled",        # guard: [today < check-in date]
    ("Confirmed", "checkIn"):               "CheckedIn",        # guard: [today = check-in date]
    ("Confirmed", "noShow"):                "NoShow",           # after(check-in day)
    ("CheckedIn", "checkOut"):              "CheckedOut",
    ("Cancelled", "paymentSucceeded"):      "Cancelled",        # finding F1: refund the late payment
}
```

Right under it, two loops add the *ignore* cells: repeated or late messages of the Payment Provider leave the reservation in
the same state. Every other pair — the *reject* and *n/a* cells — is refused. The test `test_every_cell` checks all 42 cells
of the table. The guards and the effect (refund) are in the function `change()`.

## Code against the models

**Convergence** — the code is as designed. **Divergence** — the code has something the models do not, or has it differently.
**Absence** — the models have something the code does not.

| # | In the models | In the code | Verdict | Decision |
|---|---|---|---|---|
| 1 | Lab 2: class `Reservation`, table `reservations`, the six states of `ReservationStatus` | table `reservations`, `POST /reservations`, the same six names in the `CHECK` and in `TRANSITIONS` | convergence | — |
| 2 | Lab 2: the ERD — seven tables, their keys and `UK` | `SCHEMA` in `db.py`: the same tables, columns, foreign and unique keys | convergence | — |
| 3 | Lab 3: the state machine — its transitions, the two date guards, `/ refund` | the same transitions in `TRANSITIONS`; the guards and the refund are in `change()` | convergence | — |
| 4 | Lab 3: the sequence diagram — after `create payment` the API answered `201` at once | `book()` writes to the database once more: it stores `provider_reference`, otherwise the provider's answer could not be matched to a payment | divergence | **fixed the model:** the diagram now has `update the payment (provider reference)` |
| 5 | Lab 3: the time events `after(15 min)` and `after(check-in day)` | the events are called `paymentTimeout` and `noShow`; there is no timer — `run_time_events()` is called at the start of every request | divergence | **accept:** `after(…)` is UML notation, and comments link the names. Nobody sees an overdue reservation, because it is cancelled before the request is handled; the price is that without requests the status in the database is out of date |
| 6 | Lab 3: the diagram has `POST /reservations`, `POST /payment-results`, `GET /reservations/{id}` | there are also `GET /beds`, `/cancel`, `/checkIn`, `/checkOut`, and the answers `404` and `503` | divergence | **accept:** the diagram shows one scenario. The other operations are UC1, UC3, UC4 and UC5; `503` is extension 5a; `404` answers a wrong request |
| 7 | Lab 1: UC6 Publish Room | not built, rooms exist only as demo data | absence | **accept:** the slice is UC2. Until UC6 is built, nothing checks that a room has at least one bed |
| 8 | Lab 1: the precondition of UC2 — the guest is signed in | no sign-in, `guestId` comes in the request | absence | **accept for this study version only:** today anybody can book in anybody's name |
| 9 | Lab 4: the container **Web App** | not built, `curl` and the tests play its role | absence | **accept:** one slice through the API first |
| 10 | Lab 4: **Payment Provider** — an external system over HTTPS | stand-in functions in `payment_provider.py`; `POST /payment-results` does not check who sent it | absence | **accept:** the external system may be simulated in Lab 5. Real use needs signed messages, otherwise a reservation can be "paid" without money |
| 11 | Lab 1: BR-1, one active reservation of a bed per night | `book()` checks and stores in one `BEGIN IMMEDIATE` transaction; test `test_extension_4b_the_bed_is_taken` | convergence | — |

**What the comparison showed.** The names, tables, states and rules agree in the models and in the code. One difference was
fixed in the model (row 4): the diagram had forgotten a write without which a payment cannot be recognized. Two differences
were accepted (rows 5 and 6), and four things are not built yet (rows 7–10); the most important of them are the sign-in and
the check of who sends the payment result.
