"""The API container of HostelBooking. It turns a request into a call, and a result into an answer.

Run:   python src/api.py
POST /reservations and POST /payment-results are messages of the sequence diagram in docs/3-behavior.
"""
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import db as database
import payment_provider
import reservations


class Api(BaseHTTPRequestHandler):
    db = None  # set by serve()

    def do_GET(self):
        address = urlsplit(self.path)
        if address.path == "/beds":                                            # UC1 Find Free Bed
            query = parse_qs(address.query)
            return self.run(200, reservations.free_beds,
                            query.get("checkInDate", [None])[0], query.get("checkOutDate", [None])[0])
        match = re.fullmatch(r"/reservations/(\d+)", address.path)
        if match:
            return self.run(200, reservations.get, int(match[1]))
        self.answer(404, {"error": "no such address"})

    def do_POST(self):
        body = self.read_json()
        if self.path == "/reservations":                                       # UC2 Book Bed
            fields = ("guestId", "bedId", "checkInDate", "checkOutDate")
            if not all(field in body for field in fields):
                return self.answer(400, {"error": "guestId, bedId, checkInDate and checkOutDate are required"})
            return self.run(201, reservations.book, *(body[field] for field in fields))
        if self.path == "/payment-results":                                    # sent by the Payment Provider
            if "providerReference" not in body or body.get("event") not in ("paymentSucceeded", "paymentFailed"):
                return self.answer(400, {"error": "providerReference and event are required"})
            return self.run(200, reservations.payment_result, body["providerReference"], body["event"])
        match = re.fullmatch(r"/reservations/(\d+)/(cancel|checkIn|checkOut)", self.path)
        if match:                                                              # UC3, UC4 and UC5
            return self.run(200, reservations.change, int(match[1]), match[2])
        self.answer(404, {"error": "no such address"})

    def run(self, success_status, operation, *arguments):
        try:
            reservations.run_time_events(self.db)                  # overdue reservations first, then the request
            self.answer(success_status, operation(self.db, *arguments))
        except reservations.InvalidDates as problem:
            self.answer(400, {"error": str(problem)})
        except reservations.NotAllowed as rule:
            self.answer(409, {"error": str(rule)})
        except reservations.NotFound as missing:
            self.answer(404, {"error": str(missing)})
        except payment_provider.ProviderUnavailable:
            self.answer(503, {"error": "the payment provider does not answer, please try again later"})

    def read_json(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    def answer(self, status, body):
        data = json.dumps(body, ensure_ascii=False, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # keep the console quiet
        pass


def serve(db, port=8000):
    Api.db = db
    return HTTPServer(("127.0.0.1", port), Api)


if __name__ == "__main__":
    server = serve(database.connect("hostel.db", demo_data=True))
    print("HostelBooking API: http://localhost:8000   (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
