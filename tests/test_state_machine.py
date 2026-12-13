"""Tests that come from the state machine and the state-event table of docs/3-behavior.

Run:   python -m unittest discover -s tests -v
"""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import db as database  # noqa: E402
import reservations  # noqa: E402

EVENTS = ["paymentSucceeded", "paymentFailed", "cancel", "paymentTimeout", "checkIn", "checkOut", "noShow"]
REJECT = None
# The state-event table of Lab 3, cell by cell, in the order of EVENTS ("n/a" is refused, too)
TABLE = {
    "PendingPayment": ["Confirmed", "PendingPayment", "Cancelled", "Cancelled", REJECT, REJECT, REJECT],
    "Confirmed":      ["Confirmed", "Confirmed", "Cancelled", REJECT, "CheckedIn", REJECT, "NoShow"],
    "CheckedIn":      ["CheckedIn", "CheckedIn", REJECT, REJECT, REJECT, "CheckedOut", REJECT],
    "CheckedOut":     ["CheckedOut", "CheckedOut", REJECT, REJECT, REJECT, REJECT, REJECT],
    "Cancelled":      ["Cancelled", "Cancelled", REJECT, REJECT, REJECT, REJECT, REJECT],
    "NoShow":         ["NoShow", "NoShow", REJECT, REJECT, REJECT, REJECT, REJECT],
}


class StateEventTable(unittest.TestCase):
    def test_every_cell(self):
        for state, cells in TABLE.items():
            for event, expected in zip(EVENTS, cells, strict=True):
                with self.subTest(state=state, event=event):
                    if expected is REJECT:
                        with self.assertRaises(reservations.NotAllowed):
                            reservations.next_state(state, event)
                    else:
                        self.assertEqual(reservations.next_state(state, event), expected)


class LifeCycleInTheDatabase(unittest.TestCase):
    """The same life cycle through the real operations, with guards and effects. "Now" is always given."""

    def setUp(self):
        self.db = database.connect(":memory:", demo_data=True)
        self.addCleanup(self.db.close)
        self.now = datetime(2027, 3, 1, 10, 0)
        self.arrival = datetime(2027, 3, 10, 14, 0)
        refund = patch("payment_provider.refund")
        self.refund = refund.start()
        self.addCleanup(refund.stop)

    def book(self):
        return reservations.book(self.db, 1, 1, "2027-03-10", "2027-03-12", self.now)

    def book_and_pay(self):
        booked = self.book()
        return reservations.payment_result(self.db, booked["providerReference"], "paymentSucceeded", self.now)

    def status(self, reservation):
        return reservations.get(self.db, reservation["id"])["status"]

    def test_tc1_paid_checked_in_checked_out(self):
        paid = self.book_and_pay()
        self.assertEqual(paid["status"], "Confirmed")
        reservations.change(self.db, paid["id"], "checkIn", self.arrival)
        self.assertEqual(self.status(paid), "CheckedIn")
        reservations.change(self.db, paid["id"], "checkOut", self.arrival + timedelta(days=2))
        self.assertEqual(self.status(paid), "CheckedOut")

    def test_tc2_late_payment_is_refunded(self):                    # finding F1
        booked = self.book()
        reservations.run_time_events(self.db, self.now + timedelta(minutes=14))
        self.assertEqual(self.status(booked), "PendingPayment")
        late = self.now + timedelta(minutes=15)
        reservations.run_time_events(self.db, late)
        self.assertEqual(self.status(booked), "Cancelled")
        result = reservations.payment_result(self.db, booked["providerReference"], "paymentSucceeded", late)
        self.assertEqual(result["status"], "Cancelled")
        self.assertIsNotNone(result["refundedAt"])
        self.refund.assert_called_once_with(booked["providerReference"])

    def test_tc3_repeated_message_changes_nothing(self):            # finding F2
        paid = self.book_and_pay()
        again = reservations.payment_result(self.db, paid["providerReference"], "paymentSucceeded", self.arrival)
        self.assertEqual(again, paid)
        reservations.change(self.db, paid["id"], "cancel", self.now)
        reservations.payment_result(self.db, paid["providerReference"], "paymentSucceeded", self.now)
        self.refund.assert_called_once()                            # not refunded twice

    def test_tc4_cancel_on_the_check_in_day_is_rejected(self):      # finding F3
        paid = self.book_and_pay()
        with self.assertRaises(reservations.NotAllowed):
            reservations.change(self.db, paid["id"], "cancel", self.arrival)
        self.assertEqual(self.status(paid), "Confirmed")
        self.refund.assert_not_called()

    def test_tc5_check_in_only_on_the_check_in_date(self):
        paid = self.book_and_pay()
        with self.assertRaises(reservations.NotAllowed):
            reservations.change(self.db, paid["id"], "checkIn", self.arrival - timedelta(days=1))
        self.assertEqual(self.status(paid), "Confirmed")

    def test_tc6_no_show_releases_the_bed_without_a_refund(self):
        paid = self.book_and_pay()
        reservations.run_time_events(self.db, self.arrival)
        self.assertEqual(self.status(paid), "Confirmed")
        next_day = self.arrival + timedelta(days=1)
        reservations.run_time_events(self.db, next_day)
        self.assertEqual(self.status(paid), "NoShow")
        self.refund.assert_not_called()
        free = reservations.free_beds(self.db, "2027-03-11", "2027-03-12", next_day)
        self.assertIn(1, [bed["bedId"] for bed in free])


if __name__ == "__main__":
    unittest.main()
