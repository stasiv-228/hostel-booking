# Lab 3 — Behavior

## Sequence diagram: UC2 Book Bed

```mermaid
sequenceDiagram
    actor Guest
    participant Web as Web App
    participant API
    participant DB as Database
    participant Pay as Payment Provider

    Note over Guest,Web: the chosen free bed and its price are on the screen (steps 1–2)
    Guest->>Web: book(bed, check-in date, check-out date)
    Web->>API: POST /reservations
    alt the dates are wrong (4a)
        API-->>Web: 400 Bad Request, with the reason
        Web-->>Guest: shows what is wrong with the dates
    else the dates are right
        API->>DB: read active reservations of the bed for these nights
        DB-->>API: rows
        alt the bed is taken (4b)
            API-->>Web: 409 Conflict, with the reason
            Web-->>Guest: shows that the bed is taken
        else the bed is free
            API->>DB: insert the reservation (PendingPayment) and its payment
            DB-->>API: saved
            API->>Pay: create payment(amount)
            Pay-->>API: provider reference, payment page address
            API->>DB: update the payment (provider reference)
            DB-->>API: saved
            API-->>Web: 201 Created, with the reservation and the payment page address
            Web-->>Guest: opens the payment page
            Guest->>Pay: pay
            Pay-->>Guest: payment accepted
            Pay-)API: POST /payment-results (paymentSucceeded)
            API->>DB: update the reservation (Confirmed) and the payment
            DB-->>API: saved
            Web->>API: GET /reservations/{id}
            API-->>Web: 200 OK, with the reservation
            Web-->>Guest: shows the confirmed reservation
        end
    end
```

How it follows the use case ([UC2](../1-requirements/README.md#use-case-specification-uc2-book-bed)):

| Use case | In the diagram |
|---|---|
| steps 1–2: the guest chooses a bed, the system shows the price | not drawn, as the note at the top says; the list comes from `GET /beds` (UC1 Find Free Bed) |
| step 3: the guest confirms | `book`, `POST /reservations` |
| step 4 and extension 4a: the dates are checked | the first branch of the outer `alt`: 400 Bad Request; the request does not reach the database |
| step 4 and extension 4b: the bed must be free | the read of active reservations; the first branch of the inner `alt`: 409 Conflict |
| step 5: store and create the payment | `insert`, `create payment`, `update the payment`, 201 Created |
| step 6: the guest pays | `pay` — on the page of the Payment Provider, outside our system |
| step 7: the payment is confirmed | the asynchronous `POST /payment-results`, `update` |
| step 8: show the reservation | `GET /reservations/{id}`, 200 OK |
| extensions 5a, 6a, 6b | not drawn, to keep the diagram readable; 6a and 6b are in the state machine below, 5a is the event `cancel`, triggered by the system itself |

**Web App**, **API** and **Database** are the containers of the [C4 model](../4-architecture/README.md); **Guest** is one
of its persons, and **Payment Provider** is its external system.

## State machine: Reservation

```mermaid
stateDiagram-v2
    direction LR
    [*] --> PendingPayment : book / create payment
    PendingPayment --> Confirmed : paymentSucceeded
    PendingPayment --> PendingPayment : paymentFailed
    PendingPayment --> Cancelled : cancel
    PendingPayment --> Cancelled : after(15 min)
    Confirmed --> CheckedIn : checkIn [today = check-in date]
    Confirmed --> Cancelled : cancel [today < check-in date] / refund
    Confirmed --> NoShow : after(check-in day)
    CheckedIn --> CheckedOut : checkOut
    Cancelled --> Cancelled : paymentSucceeded [not refunded yet] / refund
    CheckedOut --> [*]
    Cancelled --> [*]
    NoShow --> [*]
```

The states are the values of `ReservationStatus` in the [class diagram](../2-structure/README.md). `after(check-in day)`
fires when the check-in day is over and the guest has not been checked in.

## State-event table

**→ State** — a transition; **reject** — the user gets an error, nothing changes; **ignore** — nothing changes, no error;
**n/a** — the event cannot occur in this state. The event `book` creates the reservation, so it has no column.

| State \ Event | paymentSucceeded | paymentFailed | cancel | after(15 min) | checkIn | checkOut | after(check-in day) |
|---|---|---|---|---|---|---|---|
| **PendingPayment** | → Confirmed | → PendingPayment, the guest may try again | → Cancelled | → Cancelled | reject | reject | n/a |
| **Confirmed** | ignore (F2) | ignore | → Cancelled / refund, if today < check-in date; else reject (F3) | n/a | → CheckedIn, if today = check-in date; else reject | reject | → NoShow |
| **CheckedIn** | ignore | ignore | reject | n/a | reject | → CheckedOut | n/a |
| **CheckedOut** | ignore | ignore | reject | n/a | reject | reject | n/a |
| **Cancelled** | → Cancelled / refund, if not refunded yet; else ignore (F1, F2) | ignore | reject | n/a | reject | reject | n/a |
| **NoShow** | ignore | ignore | reject | n/a | reject | reject | n/a |

The 15-minute timer runs only in PendingPayment, and the timer of the check-in day only in Confirmed.

## Findings

| # | Cell | What the table showed | Decision |
|---|---|---|---|
| **F1** | Cancelled × paymentSucceeded | The guest opened the payment page and paid in the 16th minute, when the timer had already cancelled the reservation. Another guest may have the bed by then, but the money is gone. | The reservation stays Cancelled and the money is returned. In the diagram this is `Cancelled → Cancelled / refund`, in the rules BR-7. |
| **F2** | Confirmed × paymentSucceeded, and a repeat in Cancelled | The provider may send the same message twice if it did not get our answer. An error would make it repeat the message again, and handling it twice in Cancelled would return the money twice. | A repeat is *ignored*. The refund happens only once: the guard `[not refunded yet]` checks `refundedAt`. |
| **F3** | Confirmed × cancel | Without a condition a guest could cancel in the evening of the check-in day and avoid the NoShow rule: the bed would stay empty and the money would have to be returned. | The guard `[today < check-in date]`, rule BR-4. |

## Tests that follow from the model

| Test | Events | Expected | Covers |
|---|---|---|---|
| TC1 | book, paymentSucceeded, checkIn, checkOut | CheckedOut | the main path |
| TC2 | book, 15 minutes pass, paymentSucceeded | Cancelled, the money is returned | F1 |
| TC3 | book, paymentSucceeded twice, cancel, paymentSucceeded | repeats change nothing, one refund | F2 |
| TC4 | book, paymentSucceeded, cancel on the check-in day | reject, stays Confirmed | F3 |
| TC5 | book, paymentSucceeded, checkIn one day too early | reject, stays Confirmed | the guard of checkIn |
| TC6 | book, paymentSucceeded, the check-in day passes | NoShow, the bed is free, no refund | the time event |

They are automated in [tests/test_state_machine.py](../../tests/test_state_machine.py).
