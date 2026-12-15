"""Seat bookings for Movieplex++ (client side).

Uses the same cinema.db as the admin module, so a booking always points to a
real screening. If an admin removes a screening (or deletes a movie), the
bookings for it disappear automatically (ON DELETE CASCADE).

Seat model
----------
Both halls have SEAT_ROWS x SEAT_COLS seats. A seat is stored as the text
"row-col" (e.g. "3-5" = row 3, seat 5). UNIQUE(screening_id, seat) guarantees
that two people can never hold the same seat, even if they click at the same
time.
"""

import sqlite3
import sys
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

_ADMIN_DIR = Path(__file__).resolve().parent.parent / "ui_admin"
if str(_ADMIN_DIR) not in sys.path:
    sys.path.insert(0, str(_ADMIN_DIR))

try:
    from ui_admin import cinema_db as cdb
except ModuleNotFoundError:
    import cinema_db as cdb  # noqa: E402

SEAT_ROWS = 6
SEAT_COLS = 10
HALL_CAPACITY = SEAT_ROWS * SEAT_COLS
MAX_SEATS_PER_BOOKING = 8
OPEN_HOUR = getattr(cdb, "OPEN_HOUR", 8)


@contextmanager
def _connect():
    """Use cdb._db() if available, otherwise connect directly to cinema.db."""
    if hasattr(cdb, "_db"):
        with cdb._db() as conn:
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
        return

    db_path = getattr(cdb, "DB_PATH", _ADMIN_DIR / "cinema.db")
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    cdb.init_db()
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                screening_id INTEGER NOT NULL
                    REFERENCES screenings(id) ON DELETE CASCADE,
                username TEXT NOT NULL,
                seat TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (screening_id, seat)
            )
            """
        )


# ---------- helpers ----------

def seat_label(seat: str) -> str:
    row, col = seat.split("-")
    return f"R{row}-S{col}"


def seat_sort_key(seat: str):
    row, col = seat.split("-")
    return int(row), int(col)


def starts_at(show_date: str, start_min: int) -> datetime:
    """Real wall-clock start of a screening (08:00 of show_date + offset)."""
    day = date.fromisoformat(show_date)
    return datetime(day.year, day.month, day.day, OPEN_HOUR) + timedelta(
        minutes=start_min
    )


def has_started(show_date: str, start_min: int) -> bool:
    return starts_at(show_date, start_min) <= datetime.now()


# ---------- reading ----------

def list_screenings_with_seats(hall: str, show_date: str):
    """-> [(screening_id, title, genre, start_min, duration_min, seats_taken)]"""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT s.id, m.title, m.genre, s.start_min, m.duration_min,
                   (SELECT COUNT(*) FROM bookings b WHERE b.screening_id = s.id)
            FROM screenings s JOIN movies m ON m.id = s.movie_id
            WHERE s.hall = ? AND s.day_iso = ?
            ORDER BY s.start_min
            """,
            (hall, show_date),
        ).fetchall()


def get_taken_seats(screening_id: int) -> dict[str, str]:
    """-> {seat: username}"""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT seat, username FROM bookings WHERE screening_id = ?",
            (screening_id,),
        ).fetchall()
    return {seat: user for seat, user in rows}


def list_user_bookings(username: str):
    """-> [(screening_id, hall, show_date, start_min, duration_min, title,
            [seats])] sorted by real start time (soonest first)."""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.hall, s.day_iso, s.start_min, m.duration_min,
                   m.title, b.seat
            FROM bookings b
            JOIN screenings s ON s.id = b.screening_id
            JOIN movies m ON m.id = s.movie_id
            WHERE b.username = ?
            """,
            (username,),
        ).fetchall()

    grouped: dict[int, list] = {}
    for sid, hall, show_date, start, dur, title, seat in rows:
        entry = grouped.setdefault(sid, [sid, hall, show_date, start, dur, title, []])
        entry[6].append(seat)
    result = list(grouped.values())
    for entry in result:
        entry[6].sort(key=seat_sort_key)
    result.sort(key=lambda e: starts_at(e[2], e[3]))
    return result


# ---------- writing ----------

def book_seats(screening_id: int, username: str, seats: list[str]):
    """Returns (ok, message). All seats are booked, or none."""
    if not seats:
        return False, "Select at least one seat."
    if len(seats) > MAX_SEATS_PER_BOOKING:
        return False, f"You can book at most {MAX_SEATS_PER_BOOKING} seats at once."

    for seat in seats:
        try:
            row, col = (int(x) for x in seat.split("-"))
        except ValueError:
            return False, "Invalid seat."
        if not (1 <= row <= SEAT_ROWS and 1 <= col <= SEAT_COLS):
            return False, "Invalid seat."

    try:
        with _connect() as conn:
            info = conn.execute(
                "SELECT day_iso, start_min FROM screenings WHERE id = ?",
                (screening_id,),
            ).fetchone()
            if not info:
                return False, "This screening no longer exists."
            if has_started(*info):
                return False, "This screening has already started."

            now = datetime.now().isoformat(timespec="seconds")
            conn.executemany(
                "INSERT INTO bookings (screening_id, username, seat, created_at) "
                "VALUES (?, ?, ?, ?)",
                [(screening_id, username, s, now) for s in seats],
            )
    except sqlite3.IntegrityError:
        return False, "Someone just took one of these seats. Please pick again."

    return True, f"Booked {len(seats)} seat(s)."


def cancel_booking(screening_id: int, username: str) -> bool:
    """Cancels ALL of this user's seats for a screening (only if not started)."""
    with _connect() as conn:
        info = conn.execute(
            "SELECT day_iso, start_min FROM screenings WHERE id = ?",
            (screening_id,),
        ).fetchone()
        if not info or has_started(*info):
            return False
        cur = conn.execute(
            "DELETE FROM bookings WHERE screening_id = ? AND username = ?",
            (screening_id, username),
        )
        return cur.rowcount > 0