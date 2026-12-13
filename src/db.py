"""The Database container of HostelBooking: one SQLite file.

The tables are the ERD of docs/2-structure: same names, same keys.
"""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS guests (
  id              INTEGER PRIMARY KEY,
  name            TEXT NOT NULL,
  email           TEXT NOT NULL UNIQUE,
  phone           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
  id              INTEGER PRIMARY KEY,
  name            TEXT NOT NULL UNIQUE,
  description     TEXT NOT NULL,
  price_per_night INTEGER NOT NULL CHECK (price_per_night > 0)     -- whole hryvnias
);
CREATE TABLE IF NOT EXISTS amenities (
  id              INTEGER PRIMARY KEY,
  name            TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS room_amenities (                        -- many-to-many: Room "offers" Amenity
  room_id         INTEGER NOT NULL REFERENCES rooms (id),
  amenity_id      INTEGER NOT NULL REFERENCES amenities (id),
  PRIMARY KEY (room_id, amenity_id)
);
CREATE TABLE IF NOT EXISTS beds (
  id              INTEGER PRIMARY KEY,
  room_id         INTEGER NOT NULL REFERENCES rooms (id),          -- exactly 1 room
  label           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reservations (
  id              INTEGER PRIMARY KEY,
  guest_id        INTEGER NOT NULL REFERENCES guests (id),         -- exactly 1 guest
  bed_id          INTEGER NOT NULL REFERENCES beds (id),           -- exactly 1 bed
  created_at      TEXT NOT NULL,
  check_in_date   TEXT NOT NULL,
  check_out_date  TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN
                    ('PendingPayment', 'Confirmed', 'CheckedIn', 'CheckedOut', 'Cancelled', 'NoShow')),
  CHECK (check_out_date > check_in_date)                           -- BR-2: at least one night
);
CREATE TABLE IF NOT EXISTS payments (
  id                 INTEGER PRIMARY KEY,
  reservation_id     INTEGER NOT NULL UNIQUE REFERENCES reservations (id),   -- exactly 1 reservation
  provider_reference TEXT UNIQUE,                                  -- the Payment Provider's name for this payment
  amount             INTEGER NOT NULL CHECK (amount > 0),
  paid_at            TEXT,
  refunded_at        TEXT
);
"""

DEMO_DATA = """
INSERT INTO guests (id, name, email, phone) VALUES
  (1, 'Iryna Demo',  'iryna@guest.example',  '+380000000001'),
  (2, 'Maksym Demo', 'maksym@guest.example', '+380000000002');
INSERT INTO rooms (id, name, description, price_per_night) VALUES
  (1, 'Dormitory Blue', 'A shared room on the first floor.',       400),
  (2, 'Quiet Twin',     'A small room with a view of the garden.', 650);
INSERT INTO amenities (id, name) VALUES (1, 'Wi-Fi'), (2, 'Locker'), (3, 'Private bathroom');
INSERT INTO room_amenities (room_id, amenity_id) VALUES (1, 1), (1, 2), (2, 1), (2, 3);
INSERT INTO beds (id, room_id, label) VALUES (1, 1, 'A'), (2, 1, 'B'), (3, 1, 'C'), (4, 2, 'A'), (5, 2, 'B');
"""


def connect(path="hostel.db", demo_data=False):
    """Opens the database, creates the tables if they are missing, and optionally fills in demo data."""
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")            # SQLite checks foreign keys only when asked to
    db.executescript(SCHEMA)
    if demo_data and db.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
        db.executescript(DEMO_DATA)
    return db
