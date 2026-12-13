"""UC2 Book Bed, the vertical slice: HTTP request -> API -> business rules -> database.

Run:   python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import api  # noqa: E402
import db as database  # noqa: E402
import payment_provider  # noqa: E402


def day(number):
    """A date in the future: today plus 30 days plus number."""
    return (date.today() + timedelta(days=30 + number)).isoformat()


class BookBed(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database_file = str(Path(folder.name) / "test.db")
        database.connect(self.database_file, demo_data=True).close()
        self.start_api()
        self.addCleanup(self.stop_api)

    def start_api(self):
        self.server = api.serve(None, port=0)                       # port 0: any free port
        ready = threading.Event()

        def run():  # the API runs in its own thread, with its own database connection
            api.Api.db = database.connect(self.database_file)
            ready.set()
            self.server.serve_forever(poll_interval=0.05)
            api.Api.db.close()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        ready.wait()

    def stop_api(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def call(self, method, path, body=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.server.server_port}{path}", method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def book(self, guest=1, bed=1, check_in=0, check_out=2):
        return self.call("POST", "/reservations", {"guestId": guest, "bedId": bed,
                                                   "checkInDate": day(check_in), "checkOutDate": day(check_out)})

    def stored_statuses(self):
        """Looks into the database behind the API."""
        db = database.connect(self.database_file)
        try:
            return [row["status"] for row in db.execute("SELECT status FROM reservations ORDER BY id")]
        finally:
            db.close()

    def test_main_success_scenario_survives_a_restart(self):
        status, beds = self.call("GET", f"/beds?checkInDate={day(0)}&checkOutDate={day(2)}")
        self.assertEqual((status, len(beds), beds[0]["totalPrice"]), (200, 5, 800))
        status, booked = self.book()
        self.assertEqual((status, booked["status"], booked["amount"]), (201, "PendingPayment", 800))
        self.assertIn(booked["providerReference"], booked["paymentUrl"])
        status, paid = self.call("POST", "/payment-results", {"providerReference": booked["providerReference"],
                                                              "event": "paymentSucceeded"})
        self.assertEqual((status, paid["status"]), (200, "Confirmed"))
        self.stop_api()
        self.start_api()
        status, stored = self.call("GET", f"/reservations/{booked['id']}")
        self.assertEqual((status, stored["status"], stored["bedId"]), (200, "Confirmed", 1))

    def test_extension_4a_wrong_dates(self):
        self.assertEqual(self.book(check_in=2, check_out=2)[0], 400)
        self.assertEqual(self.book(check_in=-40, check_out=2)[0], 400)
        status, answer = self.call("POST", "/reservations",
                                   {"guestId": 1, "bedId": 1, "checkInDate": "tomorrow", "checkOutDate": day(2)})
        self.assertEqual((status, answer["error"]), (400, "the dates must look like 2027-01-31"))
        self.assertEqual(self.stored_statuses(), [])

    def test_extension_4b_the_bed_is_taken(self):
        self.book(guest=1, check_in=0, check_out=3)
        status, answer = self.book(guest=2, check_in=2, check_out=4)
        self.assertEqual((status, answer["error"]), (409, "the bed is already reserved for these dates"))
        self.assertEqual(self.stored_statuses(), ["PendingPayment"])
        self.assertEqual(self.book(guest=2, check_in=3, check_out=4)[0], 201)   # the check-out day is free

    def test_extension_5a_the_payment_provider_does_not_answer(self):
        with patch("payment_provider.create_payment", side_effect=payment_provider.ProviderUnavailable):
            self.assertEqual(self.book()[0], 503)
        self.assertEqual(self.stored_statuses(), ["Cancelled"])
        self.assertEqual(self.book(guest=2)[0], 201)                           # the bed is free again

    def test_extension_6a_the_payment_fails_and_the_guest_tries_again(self):
        _, booked = self.book()
        result = {"providerReference": booked["providerReference"], "event": "paymentFailed"}
        self.assertEqual(self.call("POST", "/payment-results", result)[1]["status"], "PendingPayment")
        result["event"] = "paymentSucceeded"
        self.assertEqual(self.call("POST", "/payment-results", result)[1]["status"], "Confirmed")

    def test_cancel_through_the_api(self):
        _, booked = self.book()
        self.assertEqual(self.call("POST", f"/reservations/{booked['id']}/cancel")[1]["status"], "Cancelled")
        self.assertEqual(self.call("POST", f"/reservations/{booked['id']}/cancel")[0], 409)

    def test_broken_requests(self):
        self.assertEqual(self.book(guest=99)[0], 404)
        self.assertEqual(self.call("GET", "/reservations/99")[0], 404)
        self.assertEqual(self.call("POST", "/reservations", {"guestId": 1})[0], 400)
        self.assertEqual(self.call("POST", "/payment-results", {"providerReference": "x", "event": "checkIn"})[0], 400)


if __name__ == "__main__":
    unittest.main()
