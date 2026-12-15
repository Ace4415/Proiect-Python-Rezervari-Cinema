import os
import re
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

SMTP_HOST = os.environ.get("MOVIEPLEX_SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("MOVIEPLEX_SMTP_PORT", "587"))
SMTP_USER = os.environ.get("MOVIEPLEX_SMTP_USER", "echipamovieplexplusplus@gmail.com")
SMTP_PASSWORD = os.environ.get("MOVIEPLEX_SMTP_PASSWORD", "Movieplex2026?")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class BookingEmail:
    email: str
    movie: str
    seats: list[str]
    start_time: str
    hall: str


# ---------- 1. Stocare temporară (doar în memorie) ----------

_stored: list[BookingEmail] = []


def store_booking_email(email: str, movie: str, seats: list[str],
                        start_time: str, hall: str) -> BookingEmail:
    entry = BookingEmail(email.strip(), movie, list(seats), start_time, hall)
    _stored.append(entry)
    return entry


def get_stored() -> list[BookingEmail]:
    return list(_stored)


# ---------- 2. Șablonul mesajului ----------

def build_body(data: BookingEmail) -> str:
    if len(data.seats) == 1:
        seats_text = f"locul tău este {data.seats[0]}"
    else:
        seats_text = f"locurile tale sunt {', '.join(data.seats)}"

    return (
        "Salut!\n\n"
        f"Sperăm că te vei distra la {data.movie} (ora {data.start_time})! "
        f"Nu uita: {seats_text} în sala {data.hall}.\n"
        "Să nu uiți să îți iei un popcorn și un suc de la intrare ;)\n\n"
        "- Echipa Movieplex++"
    )


# ---------- 3. Trimiterea ----------

def send_booking_email(data: BookingEmail) -> tuple[bool, str]:
    if not SMTP_USER or not SMTP_PASSWORD:
        return False, "Lipsesc datele de autentificare SMTP."
    if not EMAIL_RE.match(data.email):
        return False, "Adresa de email nu este validă."

    msg = EmailMessage()
    msg["Subject"] = f"Rezervarea ta la {data.movie} - Movieplex++"
    msg["From"] = f"Movieplex++ <{SMTP_USER}>"
    msg["To"] = data.email
    msg.set_content(build_body(data))

    try:
        smtp_class = smtplib.SMTP_SSL if SMTP_PORT == 465 else smtplib.SMTP
        with smtp_class(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            if SMTP_PORT != 465:
                server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        return True, f"Email trimis la {data.email}."
    except Exception as e:
        return False, f"Emailul nu a putut fi trimis ({type(e).__name__}): {e}"


# ---------- Test din consolă ----------

if __name__ == "__main__":
    email = input("Adresa de email: ").strip()
    movie = input("Film: ").strip()
    hall = input("Sala (A/B): ").strip()
    start_time = input("Ora (ex. 20:00): ").strip()
    seats = [s.strip() for s in
             input("Locuri, separate prin virgulă (ex. R3-S5, R3-S6): ").split(",")
             if s.strip()]

    if not (email and movie and hall and start_time and seats):
        print("Toate câmpurile sunt obligatorii.")
    else:
        entry = store_booking_email(email, movie, seats, start_time, hall)
        print("Stocat:", entry)
        ok, message = send_booking_email(entry)
        print(message)