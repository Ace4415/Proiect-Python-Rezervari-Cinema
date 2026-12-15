"""Optional: fills the cinema with demo movies + screenings (next 3 days).

Run from the project root:   python "Ui Client/seed_demo.py"
Safe to run more than once (clashing screenings are simply skipped).
"""

from datetime import date, timedelta

import booking_db as bdb

cdb = bdb.cdb

MOVIES = [
    ("Dune: Part Two", 166, "Sci-Fi"),
    ("Inside Out 2", 96, "Animation"),
    ("Oppenheimer", 180, "Drama"),
    ("The Batman", 176, "Action"),
    ("Spider-Man: Across the Spider-Verse", 140, "Animation"),
    ("Parasite", 132, "Thriller"),
]

# (hall, movie title, start time "HH:MM")
PLAN = [
    ("A", "Inside Out 2", "08:00"), ("A", "Dune: Part Two", "10:00"),
    ("A", "The Batman", "13:00"), ("A", "Oppenheimer", "16:30"),
    ("A", "Parasite", "20:00"), ("A", "Inside Out 2", "22:30"),
    ("B", "Spider-Man: Across the Spider-Verse", "09:00"),
    ("B", "Parasite", "11:45"), ("B", "Oppenheimer", "14:15"),
    ("B", "Dune: Part Two", "17:30"), ("B", "The Batman", "20:45"),
    ("B", "Inside Out 2", "00:00"),
]


def offset(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return ((h - cdb.OPEN_HOUR) % 24) * 60 + m


if __name__ == "__main__":
    bdb.init_db()
    for title, dur, genre in MOVIES:
        cdb.add_movie(title, dur, genre)
    ids = {title: mid for mid, title, _d, _g in cdb.list_movies()}
    for n in range(3):
        day = (date.today() + timedelta(days=n)).isoformat()
        for hall, title, hhmm in PLAN:
            cdb.add_screening(hall, ids[title], day, offset(hhmm))
    print("Demo data added.")
