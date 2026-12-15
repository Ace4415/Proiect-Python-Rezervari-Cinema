import math
import sqlite3
from pathlib import Path

DB_NAME = "cinema.db"
HALLS = ("A", "B")
OPEN_HOUR = 8
DAY_MINUTES = 18 * 60  # 08:00 -> 02:00 (1080 minutes)

DB_PATH = Path(__file__).resolve().parent / "cinema.db"

def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS movies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT UNIQUE NOT NULL,
                duration_min INTEGER NOT NULL,
                genre TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screenings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hall TEXT NOT NULL,
                movie_id INTEGER NOT NULL,
                day_iso TEXT NOT NULL,
                start_min INTEGER NOT NULL,
                FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


def fmt_time(offset_min: int) -> str:
    """Converts minutes since OPEN_HOUR (08:00) into HH:MM format."""
    total_min = (OPEN_HOUR * 60 + offset_min) % (24 * 60)
    return f"{total_min // 60:02d}:{total_min % 60:02d}"


def ceil_to_half_hour(offset_min: int) -> int:
    """Rounds an offset in minutes up to the nearest 30-minute boundary (:00 or :30)."""
    return math.ceil(offset_min / 30) * 30


# ======================================================================
#  Movies
# ======================================================================
def add_movie(title: str, duration_min: int, genre: str = "") -> bool:
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO movies (title, duration_min, genre) VALUES (?, ?, ?)",
                (title, duration_min, genre),
            )
            conn.commit()
            return True
    except sqlite3.IntegrityError:
        return False


def list_movies() -> list[tuple[int, str, int, str]]:
    with _connect() as conn:
        return conn.execute(
            "SELECT id, title, duration_min, genre FROM movies ORDER BY title"
        ).fetchall()


def delete_movie(movie_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM movies WHERE id = ?", (movie_id,))
        conn.commit()


# ======================================================================
#  Screenings
# ======================================================================
def add_screening(hall: str, movie_id: int, day_iso: str, start_min: int) -> tuple[bool, str]:
    if hall not in HALLS:
        return False, "Invalid hall selected."

    with _connect() as conn:
        row = conn.execute(
            "SELECT title, duration_min FROM movies WHERE id = ?",
            (movie_id,),
        ).fetchone()
        if not row:
            return False, "Selected movie does not exist."

        title, duration_min = row
        end_min = ceil_to_half_hour(start_min + duration_min)

        if start_min < 0 or end_min > DAY_MINUTES:
            return (
                False,
                f"Screening ({fmt_time(start_min)} - {fmt_time(end_min)}) exceeds closing time (02:00).",
            )

        # Check for overlaps using the rounded end time
        existing = conn.execute(
            """
            SELECT s.start_min, m.duration_min, m.title
            FROM screenings s
            JOIN movies m ON s.movie_id = m.id
            WHERE s.hall = ? AND s.day_iso = ?
            """,
            (hall, day_iso),
        ).fetchall()

        for ex_start, ex_dur, ex_title in existing:
            ex_end = ceil_to_half_hour(ex_start + ex_dur)
            if start_min < ex_end and end_min > ex_start:
                return (
                    False,
                    f"Overlaps with '{ex_title}' ({fmt_time(ex_start)} - {fmt_time(ex_end)}).",
                )

        conn.execute(
            """
            INSERT INTO screenings (hall, movie_id, day_iso, start_min)
            VALUES (?, ?, ?, ?)
            """,
            (hall, movie_id, day_iso, start_min),
        )
        conn.commit()
        return (
            True,
            f"Scheduled '{title}' in Hall {hall} ({fmt_time(start_min)} - {fmt_time(end_min)}).",
        )


def list_screenings(hall: str, day_iso: str) -> list[tuple[int, int, str, int, int]]:
    """Returns (screening_id, movie_id, title, start_min, rounded_duration_min)."""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.movie_id, m.title, s.start_min, m.duration_min
            FROM screenings s
            JOIN movies m ON s.movie_id = m.id
            WHERE s.hall = ? AND s.day_iso = ?
            ORDER BY s.start_min ASC
            """,
            (hall, day_iso),
        ).fetchall()

        result = []
        for sid, mid, title, start_min, dur_min in rows:
            rounded_end = ceil_to_half_hour(start_min + dur_min)
            result.append((sid, mid, title, start_min, rounded_end - start_min))
        return result


def remove_screening(screening_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM screenings WHERE id = ?", (screening_id,))
        conn.commit()