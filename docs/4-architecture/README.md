# Lab 4 — Architecture

The model is one text file: [workspace.dsl](workspace.dsl) (Structurizr DSL). Both pictures below are **views of that one
model**, exported from it.

## System context view

![System context view](context.svg)

## Container view

![Container view](containers.svg)

| Container | Technology | What it is responsible for |
|---|---|---|
| **Web App** | HTML, JavaScript | the pages for guests and receptionists; no business rules |
| **API** | Python | every business rule: whether a bed is free, the life cycle of a reservation, the work with the Payment Provider |
| **Database** | SQLite | everything the system must remember: rooms, beds, guests, reservations, payments |

## ADR-001 — A reservation is stored before the payment and holds the bed for 15 minutes

**Status:** accepted

**Context.** A reservation is confirmed only after the payment (UC2, steps 5–7), and the payment happens on the page of the
Payment Provider. This is an external system: the guest may need several minutes to pay, and the answer comes as a separate
message or never comes at all (extensions 5a, 6a, 6b). In the meantime another guest can choose the same bed, but BR-1
allows only one active reservation per night.

**Decision.** The API first stores the reservation with the status `PendingPayment`, together with its row in `payments`,
in one transaction — from this moment the bed is taken. Only then, outside the transaction, does the API call the Payment
Provider. If no payment arrives within 15 minutes, the reservation is cancelled. The API returns a payment that arrives too
late.

**Consequences.**

- ✓ Two guests cannot pay for the same bed: the second one is refused before paying.
- ✓ A slow Payment Provider does not block the database: the transaction is already closed during the call.
- ✓ If the API stops after storing the reservation, the bed is not blocked forever: the same 15-minute rule releases it.
- ✗ A guest who is not going to pay takes the bed away from others for 15 minutes.
- ✗ One more state, a time event, and code that has to find the overdue reservations.
- ✗ A payment can arrive after the cancellation (finding F1 in [Lab 3](../3-behavior/README.md#findings)), so refunds are needed.

**Alternatives that were rejected.** *Payment first, reservation after it:* no extra state, but two guests can pay for one
bed at the same time, and a refund would be normal, not an exception. *Keep the database transaction open while the guest
pays:* the bed is safe, but SQLite has one writer, so all other bookings would wait for minutes.

**Where it is visible in the models.** The state `PendingPayment` and the transition `after(15 min)` in the state machine;
the order `insert` → `create payment` in the sequence diagram; the table `payments` with an empty `paid_at` in the ERD.
