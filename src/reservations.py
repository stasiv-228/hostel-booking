"""Reservations: the business rules, UC2 Book Bed and the life cycle of a reservation.

The state machine of docs/3-behavior lives in ONE place: the TRANSITIONS table below.
This file knows nothing about HTTP.
"""
from datetime import date, datetime, timedelta

import payment_provider


class NotAllowed(Exception):
    """A business rule says no. The API answers 409 Conflict."""


class NotFound(Exception):
    """No such guest, bed, reservation or payment. The API answers 404 Not Found."""


class InvalidDates(Exception):
    """The dates of the stay make no sense (extension 4a). The API answers 400 Bad Request."""


# ---------------------------------------------------------------------------------------------------
# The Reservation state machine: (state, event) -> next state. Every pair that is not listed is rejected.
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
# The "ignore" cells (finding F2): the Payment Provider may repeat a message or send it late
for _state in ("Confirmed", "CheckedIn", "CheckedOut", "NoShow"):
    TRANSITIONS[(_state, "paymentSucceeded")] = _state
for _state in ("Confirmed", "CheckedIn", "CheckedOut", "Cancelled", "NoShow"):
    TRANSITIONS[(_state, "paymentFailed")] = _state


def next_state(state, event):
    """The only place that decides whether an event is allowed in a state."""
    if (state, event) not in TRANSITIONS:
        raise NotAllowed(f"'{event}' is not allowed when the reservation is {state}")
    return TRANSITIONS[(state, event)]
# ---------------------------------------------------------------------------------------------------


PAYMENT_TIMEOUT = timedelta(minutes=15)                                        # BR-3
# BR-1: these reservations hold their bed. Two stays overlap if each begins before the other one ends.
HOLDS_THE_BED = ("SELECT 1 FROM reservations r WHERE r.bed_id = b.id"
                 " AND r.status IN ('PendingPayment', 'Confirmed', 'CheckedIn')"
                 " AND r.check_in_date < :check_out AND r.check_out_date > :check_in")


def check_dates(check_in_date, check_out_date, today):
    """BR-2. Returns the number of nights."""
    try:
        check_in, check_out = date.fromisoformat(check_in_date), date.fromisoformat(check_out_date)
    except (TypeError, ValueError):
        raise InvalidDates("the dates must look like 2027-01-31") from None
    if (check_in.isoformat(), check_out.isoformat()) != (check_in_date, check_out_date):
        raise InvalidDates("the dates must look like 2027-01-31")     # SQL compares the dates as text
    if check_in < today:
        raise InvalidDates("the check-in date is in the past")
    if check_out <= check_in:
        raise InvalidDates("the check-out date must be later than the check-in date")
    return (check_out - check_in).days


def free_beds(db, check_in_date, check_out_date, now=None):
    """UC1 Find Free Bed; also steps 1 and 2 of UC2."""
    nights = check_dates(check_in_date, check_out_date, (now or datetime.now()).date())
    rows = db.execute(
        "SELECT b.id AS bedId, b.label, m.name AS room, m.description, m.price_per_night AS pricePerNight,"
        " (SELECT group_concat(a.name, ', ') FROM room_amenities ra JOIN amenities a ON a.id = ra.amenity_id"
        "  WHERE ra.room_id = m.id) AS amenities"
        f" FROM beds b JOIN rooms m ON m.id = b.room_id WHERE NOT EXISTS ({HOLDS_THE_BED}) ORDER BY b.id",
        {"check_in": check_in_date, "check_out": check_out_date}).fetchall()
    return [dict(row, totalPrice=nights * row["pricePerNight"]) for row in rows]


def get(db, reservation_id):
    row = db.execute(
        "SELECT r.id, r.guest_id AS guestId, r.bed_id AS bedId, r.created_at AS createdAt,"
        " r.check_in_date AS checkInDate, r.check_out_date AS checkOutDate, r.status,"
        " p.amount, p.paid_at AS paidAt, p.refunded_at AS refundedAt, p.provider_reference AS providerReference"
        " FROM reservations r JOIN payments p ON p.reservation_id = r.id WHERE r.id = ?",
        (reservation_id,)).fetchone()
    if row is None:
        raise NotFound(f"no reservation {reservation_id}")
    return dict(row)


def book(db, guest_id, bed_id, check_in_date, check_out_date, now=None):
    """UC2 Book Bed, steps 4 and 5 of the main success scenario."""
    now = now or datetime.now()
    nights = check_dates(check_in_date, check_out_date, now.date())            # extension 4a
    with db:
        db.execute("BEGIN IMMEDIATE")     # one writer at a time: nobody takes the bed between check and insert
        guest = db.execute("SELECT id FROM guests WHERE id = ?", (guest_id,)).fetchone()
        bed = db.execute("SELECT b.id, m.price_per_night FROM beds b JOIN rooms m ON m.id = b.room_id"
                         " WHERE b.id = ?", (bed_id,)).fetchone()
        if guest is None or bed is None:
            raise NotFound("no such guest or bed")
        taken = db.execute(f"SELECT 1 FROM beds b WHERE b.id = :bed AND EXISTS ({HOLDS_THE_BED})",
                           {"bed": bed_id, "check_in": check_in_date, "check_out": check_out_date}).fetchone()
        if taken:                                                              # extension 4b
            raise NotAllowed("the bed is already reserved for these dates")
        amount = nights * bed["price_per_night"]
        reservation_id = db.execute(
            "INSERT INTO reservations (guest_id, bed_id, created_at, check_in_date, check_out_date, status)"
            " VALUES (?, ?, ?, ?, ?, 'PendingPayment')",
            (guest_id, bed_id, now.isoformat(), check_in_date, check_out_date)).lastrowid
        db.execute("INSERT INTO payments (reservation_id, amount) VALUES (?, ?)", (reservation_id, amount))
    # ADR-001: the bed is held now. Only then is the external system called, outside the transaction.
    try:
        reference, payment_url = payment_provider.create_payment(amount)
    except payment_provider.ProviderUnavailable:                               # extension 5a
        change(db, reservation_id, "cancel", now)
        raise
    with db:
        db.execute("UPDATE payments SET provider_reference = ? WHERE reservation_id = ?",
                   (reference, reservation_id))
    return dict(get(db, reservation_id), paymentUrl=payment_url)


def change(db, reservation_id, event, now=None):
    """Applies one event to one reservation: the state machine, its guards and its effects."""
    now = now or datetime.now()
    today = now.date().isoformat()
    with db:
        db.execute("BEGIN IMMEDIATE")            # the state is read and changed in one transaction
        reservation = get(db, reservation_id)
        state = reservation["status"]
        new_state = next_state(state, event)                                   # the state machine decides
        if (state, event) == ("Confirmed", "cancel") and not today < reservation["checkInDate"]:     # BR-4
            raise NotAllowed("a paid reservation can be cancelled only before the check-in date")
        if event == "checkIn" and today != reservation["checkInDate"]:                               # BR-5
            raise NotAllowed("check-in is possible only on the check-in date")
        if event == "paymentSucceeded" and reservation["paidAt"] is None:
            reservation["paidAt"] = now.isoformat()
            db.execute("UPDATE payments SET paid_at = ? WHERE reservation_id = ?",
                       (reservation["paidAt"], reservation_id))
        db.execute("UPDATE reservations SET status = ? WHERE id = ?", (new_state, reservation_id))
        if new_state == "Cancelled" and reservation["paidAt"] and not reservation["refundedAt"]:
            # effect: refund. Checking refundedAt keeps a repeated message from refunding twice (F2)
            payment_provider.refund(reservation["providerReference"])
            db.execute("UPDATE payments SET refunded_at = ? WHERE reservation_id = ?",
                       (now.isoformat(), reservation_id))
    return get(db, reservation_id)


def payment_result(db, provider_reference, event, now=None):
    """UC2, steps 6 and 7: the Payment Provider reports paymentSucceeded or paymentFailed."""
    row = db.execute("SELECT reservation_id FROM payments WHERE provider_reference = ?",
                     (provider_reference,)).fetchone()
    if row is None:
        raise NotFound("no such payment")
    return change(db, row["reservation_id"], event, now)


def run_time_events(db, now=None):
    """The time events: 15 minutes without a payment, and a check-in day that ended without a check-in."""
    now = now or datetime.now()
    unpaid = db.execute("SELECT id FROM reservations WHERE status = 'PendingPayment' AND created_at <= ?",
                        ((now - PAYMENT_TIMEOUT).isoformat(),)).fetchall()
    missed = db.execute("SELECT id FROM reservations WHERE status = 'Confirmed' AND check_in_date < ?",
                        (now.date().isoformat(),)).fetchall()
    for row in unpaid:
        change(db, row["id"], "paymentTimeout", now)
    for row in missed:
        change(db, row["id"], "noShow", now)
