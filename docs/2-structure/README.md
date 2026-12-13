# Lab 2 — Structure and data

## Class diagram (domain model)

```mermaid
classDiagram
    direction LR
    class Guest {
        name
        email
        phone
    }
    class Room {
        name
        description
        pricePerNight
    }
    class Bed {
        label
    }
    class Amenity {
        name
    }
    class Reservation {
        createdAt
        checkInDate
        checkOutDate
        /nights
        status : ReservationStatus
    }
    class Payment {
        amount
        paidAt
        refundedAt
    }
    class ReservationStatus {
        <<enumeration>>
        PendingPayment
        Confirmed
        CheckedIn
        CheckedOut
        Cancelled
        NoShow
    }
    Guest "1" -- "0..*" Reservation : makes
    Reservation "0..*" -- "1" Bed : is for
    Room "1" -- "1..*" Bed : contains
    Room "0..*" -- "0..*" Amenity : offers
    Reservation "1" -- "1" Payment : is paid by
    Reservation ..> ReservationStatus
```

How to read it:

- A **Guest** makes any number of **Reservations**; a reservation belongs to exactly one guest.
- A **Reservation** is for exactly one **Bed**; over time a bed has any number of reservations.
- A **Room** contains one or more **Beds**; a bed stands in exactly one room.
- A **Room** offers any number of **Amenities** (Wi-Fi, a locker …); an amenity can be offered in many rooms.
- A **Reservation** is paid by exactly one **Payment**; a payment is for exactly one reservation. The payment is created
  together with the reservation, and an empty `paidAt` means that the money has not arrived yet.
- `/nights` is **derived**: `checkOutDate` minus `checkInDate`. `amount` is not derived: it is the price agreed at the
  moment of booking, and it does not change when the price of the room changes.
- There is **no composition**, on purpose: a bed with a history of reservations must not be deleted together with its
  room, so `contains` is a plain association.
- There is no class **Receptionist**: the system remembers nothing about the receptionist, who only acts.

Tested with concrete situations:

| Situation | It must be | The diagram |
|---|---|---|
| A guest booked the same bed in March and in May | possible | allows it |
| A reservation without a bed | impossible | forbids it (`"1" Bed`) |
| Two guests have active reservations of one bed for the same night | impossible | **allows it** — see the rule below |

A rule that the diagram cannot show: **for one night a bed has at most one active reservation** (BR-1).

## ERD

```mermaid
erDiagram
    guests ||--o{ reservations : makes
    reservations }o--|| beds : "is for"
    rooms ||--|{ beds : contains
    rooms ||--o{ room_amenities : offers
    amenities ||--o{ room_amenities : "is offered in"
    reservations ||--|| payments : "is paid by"
    guests {
        integer id PK
        text name
        text email UK
        text phone
    }
    rooms {
        integer id PK
        text name UK
        text description
        integer price_per_night
    }
    beds {
        integer id PK
        integer room_id FK
        text label
    }
    amenities {
        integer id PK
        text name UK
    }
    room_amenities {
        integer room_id PK, FK
        integer amenity_id PK, FK
    }
    reservations {
        integer id PK
        integer guest_id FK
        integer bed_id FK
        text created_at
        text check_in_date
        text check_out_date
        text status
    }
    payments {
        integer id PK
        integer reservation_id FK, UK
        text provider_reference UK
        integer amount
        text paid_at
        text refunded_at
    }
```

`payments.provider_reference` is a technical column: it is the identifier under which the Payment Provider knows the
payment, and the system uses it to recognize the payment in the provider's answer. It means nothing in the domain, so it
is not in the class diagram. Dates and times are stored as `text` in the ISO format (`2027-01-31`), because SQLite has no
date type.

## From the class diagram to the ERD

| In the class diagram | In the ERD | Rule used |
|---|---|---|
| class `Guest` | table `guests` | a class becomes a table; its name is plural and lower-case |
| — (a class has no identifier) | `id PK` in every table made from a class | a table needs a key, so that other tables can point to a row |
| `Room.pricePerNight` | `rooms.price_per_night` | an attribute becomes a column; camelCase → snake_case |
| `email` of a guest, `name` of a room and of an amenity | `UK` | a value that must not repeat becomes a unique key |
| `Guest "1" -- "0..*" Reservation` | `reservations.guest_id` FK | one-to-many: the foreign key is on the "many" side |
| `Reservation "0..*" -- "1" Bed` | `reservations.bed_id` FK | one-to-many |
| `Room "1" -- "1..*" Bed` | `beds.room_id` FK | one-to-many |
| `Room "0..*" -- "0..*" Amenity` | table `room_amenities (room_id, amenity_id)` | many-to-many: a join table with a two-column key |
| `Reservation "1" -- "1" Payment` | `payments.reservation_id` FK, UK | one-to-one: a foreign key that is also unique |
| `status : ReservationStatus` | `reservations.status` | an enumeration becomes a column with a fixed list of values |
| `/nights` | — | derived: computed, not stored |

**Rules that the keys cannot enforce — and where they are enforced:**

- *At most one active reservation of a bed per night* (BR-1): a unique key compares values for equality, but here ranges
  of dates overlap. The function `book()` in [src/reservations.py](../../src/reservations.py) checks it in the same
  transaction in which it stores the reservation.
- *The check-out date is later than the check-in date* (BR-2): a `CHECK` constraint in [src/db.py](../../src/db.py).
- *Every reservation has a payment*: the foreign key only guarantees that a payment has a reservation. `book()` inserts
  both rows in one transaction.
- *A room has at least one bed* (`1..*`): must be checked by the code of UC6 Publish Room, which is not built yet.
