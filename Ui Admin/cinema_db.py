"""Movies + screenings storage for Movieplex++.

Schedule model
--------------
A cinema day opens at 08:00 and closes at 02:00 the next morning (18 hours).
Every screening stores `start_min` = minutes elapsed since 08:00 of its
`show_date` (0 .. 1080), so a film starting at 01:00 has start_min = 1020.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).with_name("cinema.db")

HALLS = ("A", "B")
OPEN_HOUR = 8
DAY_MINUTES = 18 * 60  # 08:00 -> 02:00
CLEANUP_MIN = 0  # gap required between two films in the same hall


@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:  # commit / rollback
            yield conn
    finally:
        conn.close()


def init_db():
    with _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS movies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT UNIQUE NOT NULL,
                duration_min INTEGER NOT NULL CHECK (duration_min > 0),
                genre TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screenings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hall TEXT NOT NULL CHECK (hall IN ('A', 'B')),
                movie_id INTEGER NOT NULL
                    REFERENCES movies(id) ON DELETE CASCADE,
                show_date TEXT NOT NULL,
                start_min INTEGER NOT NULL
            )
            """
        )


# ---------- helpers ----------

def fmt_time(offset_min: int) -> str:
    """Minutes since 08:00 -> 'HH:MM' on the wall clock."""
    total = OPEN_HOUR * 60 + offset_min
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


# ---------- movies ----------

def add_movie(title: str, duration_min: int, genre: str = "") -> bool:
    try:
        with _db() as conn:
            conn.execute(
                "INSERT INTO movies (title, duration_min, genre) VALUES (?, ?, ?)",
                (title, duration_min, genre),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def list_movies() -> list[tuple[int, str, int, str]]:
    with _db() as conn:
        return conn.execute(
            "SELECT id, title, duration_min, genre FROM movies ORDER BY title"
        ).fetchall()


def delete_movie(movie_id: int) -> None:
    """Removes the movie from the catalog AND from every hall schedule."""
    with _db() as conn:
        conn.execute("DELETE FROM movies WHERE id = ?", (movie_id,))


# ---------- screenings ----------

def add_screening(hall: str, movie_id: int, show_date: str, start_min: int):
    """Returns (ok, message)."""
    if hall not in HALLS:
        return False, "Invalid hall."

    with _db() as conn:
        row = conn.execute(
            "SELECT title, duration_min FROM movies WHERE id = ?", (movie_id,)
        ).fetchone()
        if not row:
            return False, "Movie not found."
        title, duration = row
        end = start_min + duration

        if start_min < 0 or end > DAY_MINUTES:
            return False, (
                f"'{title}' ({duration} min) must start and end between "
                f"08:00 and 02:00."
            )

        clash = conn.execute(
            """
            SELECT m.title, s.start_min, m.duration_min
            FROM screenings s JOIN movies m ON m.id = s.movie_id
            WHERE s.hall = ? AND s.show_date = ?
              AND ? < s.start_min + m.duration_min + ?
              AND s.start_min < ? + ?
            """,
            (hall, show_date, start_min, CLEANUP_MIN, end, CLEANUP_MIN),
        ).fetchone()
        if clash:
            c_title, c_start, c_dur = clash
            return False, (
                f"Overlaps with '{c_title}' "
                f"({fmt_time(c_start)}-{fmt_time(c_start + c_dur)}) in Hall {hall}."
            )

        conn.execute(
            "INSERT INTO screenings (hall, movie_id, show_date, start_min) "
            "VALUES (?, ?, ?, ?)",
            (hall, movie_id, show_date, start_min),
        )
    return True, (
        f"'{title}' added to Hall {hall}, "
        f"{fmt_time(start_min)}-{fmt_time(end)}."
    )


def list_screenings(hall: str, show_date: str):
    """-> [(screening_id, movie_id, title, start_min, duration_min)] by time."""
    with _db() as conn:
        return conn.execute(
            """
            SELECT s.id, m.id, m.title, s.start_min, m.duration_min
            FROM screenings s JOIN movies m ON m.id = s.movie_id
            WHERE s.hall = ? AND s.show_date = ?
            ORDER BY s.start_min
            """,
            (hall, show_date),
        ).fetchall()


def remove_screening(screening_id: int) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM screenings WHERE id = ?", (screening_id,))
