import tkinter.messagebox as mb
from datetime import date, timedelta

import customtkinter as ctk

import ui_client.booking_db as bdb

cdb = bdb.cdb  # same cinema_db module the admin page uses

PALETTE = ["#1f6aa5", "#2e8b57", "#b8860b", "#8a2be2", "#c0392b", "#16a085"]
FREE, SELECTED, TAKEN, MINE = "#3b3b3b", "#2e8b57", "#a83232", "#1f6aa5"
MAX_DAYS_AHEAD = 30


# ======================================================================
#  Seat picker (modal window)
# ======================================================================
class SeatPicker(ctk.CTkToplevel):
    """Cinema-style seat map for one screening."""

    def __init__(self, parent, info: dict, username: str, on_done):
        super().__init__(parent)
        self.info = info
        self.username = username
        self.on_done = on_done
        self.selected: set[str] = set()
        self.buttons: dict[str, ctk.CTkButton] = {}

        self.title("Choose your seats")
        self.geometry("620x600")
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.after(150, self._make_modal)

        ctk.CTkLabel(
            self, text=info["title"], font=("Arial", 20, "bold")
        ).pack(pady=(16, 0))
        ctk.CTkLabel(
            self,
            text=f"Hall {info['hall']}  •  {info['date_text']}  •  "
                 f"{cdb.fmt_time(info['start'])} - "
                 f"{cdb.fmt_time(info['start'] + info['dur'])}",
            text_color="gray",
        ).pack(pady=(0, 10))

        screen = ctk.CTkLabel(
            self, text="S C R E E N", width=420, height=26,
            fg_color="#555555", corner_radius=6, text_color="#dddddd",
        )
        screen.pack(pady=(4, 14))

        self.grid_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.grid_frame.pack()
        self._build_grid()

        legend = ctk.CTkFrame(self, fg_color="transparent")
        legend.pack(pady=(14, 4))
        for color, text in ((FREE, "Free"), (SELECTED, "Selected"),
                            (MINE, "Your booking"), (TAKEN, "Taken")):
            ctk.CTkLabel(legend, text="", width=16, height=16,
                         fg_color=color, corner_radius=4).pack(side="left", padx=(10, 4))
            ctk.CTkLabel(legend, text=text, text_color="gray").pack(side="left")

        self.summary = ctk.CTkLabel(self, text="", font=("Arial", 13))
        self.summary.pack(pady=(10, 0))
        self.msg = ctk.CTkLabel(self, text="", text_color="red")
        self.msg.pack()

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=8)
        ctk.CTkButton(
            btns, text="Cancel", width=120, fg_color="transparent",
            border_width=1, command=self.destroy,
        ).pack(side="left", padx=8)
        self.confirm_btn = ctk.CTkButton(
            btns, text="Confirm booking", width=170, fg_color="green",
            hover_color="#006400", command=self.confirm,
        )
        self.confirm_btn.pack(side="left", padx=8)

        self._refresh_colors()

    def _make_modal(self):
        try:
            self.grab_set()
            self.focus_set()
        except Exception:
            pass

    def _build_grid(self):
        for r in range(1, bdb.SEAT_ROWS + 1):
            ctk.CTkLabel(
                self.grid_frame, text=str(r), width=24, text_color="gray"
            ).grid(row=r - 1, column=0, padx=(0, 6), pady=3)
            for c in range(1, bdb.SEAT_COLS + 1):
                seat = f"{r}-{c}"
                btn = ctk.CTkButton(
                    self.grid_frame, text=str(c), width=40, height=34,
                    corner_radius=6, fg_color=FREE, hover_color="#4d4d4d",
                    command=lambda s=seat: self.toggle(s),
                )
                # small aisle in the middle of the row
                btn.grid(row=r - 1, column=c, padx=(3 if c != bdb.SEAT_COLS // 2 + 1 else 18, 3), pady=3)
                self.buttons[seat] = btn

    def _refresh_colors(self):
        taken = bdb.get_taken_seats(self.info["sid"])
        self.selected -= set(taken)  # someone may have grabbed it meanwhile
        for seat, btn in self.buttons.items():
            if seat in taken:
                mine = taken[seat] == self.username
                btn.configure(
                    state="disabled", fg_color=MINE if mine else TAKEN,
                    text_color_disabled="white",
                )
            elif seat in self.selected:
                btn.configure(state="normal", fg_color=SELECTED, hover_color="#246b43")
            else:
                btn.configure(state="normal", fg_color=FREE, hover_color="#4d4d4d")

        if self.selected:
            names = ", ".join(
                bdb.seat_label(s) for s in sorted(self.selected, key=bdb.seat_sort_key)
            )
            self.summary.configure(text=f"{len(self.selected)} seat(s): {names}")
            self.confirm_btn.configure(state="normal")
        else:
            self.summary.configure(text="Click on the seats you want")
            self.confirm_btn.configure(state="disabled")

    def toggle(self, seat: str):
        self.msg.configure(text="")
        if seat in self.selected:
            self.selected.remove(seat)
        elif len(self.selected) >= bdb.MAX_SEATS_PER_BOOKING:
            self.msg.configure(
                text=f"Maximum {bdb.MAX_SEATS_PER_BOOKING} seats per booking."
            )
        else:
            self.selected.add(seat)
        self._refresh_colors()

    def confirm(self):
        seats = sorted(self.selected, key=bdb.seat_sort_key)
        ok, msg = bdb.book_seats(self.info["sid"], self.username, seats)
        if ok:
            names = ", ".join(bdb.seat_label(s) for s in seats)
            self.on_done(f"Booked '{self.info['title']}' (Hall {self.info['hall']}, "
                         f"{cdb.fmt_time(self.info['start'])}): {names}")
            self.destroy()
        else:
            self.msg.configure(text=msg)
            self._refresh_colors()


# ======================================================================
#  Program tab (Hall A / Hall B for a chosen day)
# ======================================================================
class HallColumn(ctk.CTkFrame):
    BAR_W = 560
    BAR_H = 50

    def __init__(self, parent, hall: str, on_book):
        super().__init__(parent)
        self.hall = hall
        self.on_book = on_book

        ctk.CTkLabel(
            self, text=f"HALL {hall}", font=("Arial", 18, "bold")
        ).pack(pady=(8, 4))

        self.canvas = ctk.CTkCanvas(
            self, width=self.BAR_W, height=self.BAR_H,
            highlightthickness=0, bg="#1f1f1f",
        )
        self.canvas.pack(pady=(0, 6))

        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _x(self, minutes: int) -> float:
        return minutes * self.BAR_W / cdb.DAY_MINUTES

    def _draw_bar(self, rows):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 6, self.BAR_W, 32, fill="#333333", outline="")
        for off in range(0, cdb.DAY_MINUTES + 1, 120):
            x = self._x(off)
            c.create_line(x, 6, x, 36, fill="#555555")
            c.create_text(
                min(max(x, 10), self.BAR_W - 10), 43,
                text=cdb.fmt_time(off)[:2], fill="#aaaaaa", font=("Arial", 9),
            )
        for i, (_sid, title, _g, start, dur, _t) in enumerate(rows):
            x0, x1 = self._x(start), self._x(start + dur)
            c.create_rectangle(x0, 6, x1, 32, fill=PALETTE[i % len(PALETTE)],
                               outline="#1f1f1f")
            max_chars = int((x1 - x0) // 7)
            if max_chars >= 3:
                shown = title if len(title) <= max_chars else title[: max_chars - 1] + "…"
                c.create_text((x0 + x1) / 2, 19, text=shown, fill="white",
                              font=("Arial", 9))

    def render(self, day_iso: str, rows):
        self._draw_bar(rows)

        for w in self.list_frame.winfo_children():
            w.destroy()

        if not rows:
            ctk.CTkLabel(self.list_frame, text="No screenings this day",
                         text_color="gray").pack(pady=20)
            return

        for sid, title, genre, start, dur, taken in rows:
            started = bdb.has_started(day_iso, start)
            free = bdb.HALL_CAPACITY - taken
            dim = "gray" if started else None

            card = ctk.CTkFrame(self.list_frame, corner_radius=8)
            card.pack(fill="x", pady=3, padx=2)

            time_box = ctk.CTkFrame(card, fg_color="transparent", width=86)
            time_box.pack(side="left", padx=(10, 6), pady=8)
            ctk.CTkLabel(time_box, text=cdb.fmt_time(start),
                         font=("Arial", 18, "bold"), text_color=dim).pack()
            ctk.CTkLabel(time_box, text=f"→ {cdb.fmt_time(start + dur)}",
                         text_color="gray", font=("Arial", 11)).pack()

            info = ctk.CTkFrame(card, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=4)
            ctk.CTkLabel(info, text=title, anchor="w", font=("Arial", 14, "bold"),
                         text_color=dim).pack(fill="x")
            ctk.CTkLabel(
                info, anchor="w", text_color="gray", font=("Arial", 11),
                text=f"{genre or 'Movie'}  •  {dur // 60}h {dur % 60:02d}m",
            ).pack(fill="x")

            if started:
                seats_text, seats_color = "Started", "gray"
            elif free == 0:
                seats_text, seats_color = "Sold out", "#c0392b"
            elif free <= 10:
                seats_text, seats_color = f"{free} left", "orange"
            else:
                seats_text, seats_color = f"{free} free", "#2e8b57"

            btn_state = "disabled" if (started or free == 0) else "normal"
            ctk.CTkButton(
                card, text="Book", width=70, state=btn_state,
                command=lambda s=sid, t=title, st=start, d=dur: self.on_book(
                    self.hall, s, t, st, d
                ),
            ).pack(side="right", padx=(4, 10))
            ctk.CTkLabel(card, text=seats_text, text_color=seats_color,
                         width=70, font=("Arial", 12, "bold")).pack(side="right")


class ProgramTab(ctk.CTkFrame):

    def __init__(self, parent, controller, on_booked):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller
        self.on_booked = on_booked
        self.day = date.today()

        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", pady=(0, 6))
        self.prev_btn = ctk.CTkButton(nav, text="◀", width=36,
                                      command=lambda: self.shift_day(-1))
        self.prev_btn.pack(side="left")
        self.day_label = ctk.CTkLabel(nav, text="", width=330,
                                      font=("Arial", 16, "bold"))
        self.day_label.pack(side="left", padx=10)
        self.next_btn = ctk.CTkButton(nav, text="▶", width=36,
                                      command=lambda: self.shift_day(1))
        self.next_btn.pack(side="left")
        ctk.CTkButton(nav, text="Today", width=70,
                      command=self.go_today).pack(side="left", padx=10)
        ctk.CTkLabel(nav, text="Open 08:00 → 02:00",
                     text_color="gray").pack(side="right")

        self.msg_label = ctk.CTkLabel(self, text="", anchor="w", font=("Arial", 12))
        self.msg_label.pack(fill="x", padx=8)

        halls = ctk.CTkFrame(self, fg_color="transparent")
        halls.pack(fill="both", expand=True, pady=(2, 0))
        halls.columnconfigure((0, 1), weight=1, uniform="halls")
        halls.rowconfigure(0, weight=1)

        self.columns = {}
        for col, hall in enumerate(cdb.HALLS):
            c = HallColumn(halls, hall, self.open_picker)
            c.grid(row=0, column=col, sticky="nsew", padx=4)
            self.columns[hall] = c

    def shift_day(self, delta: int):
        new = self.day + timedelta(days=delta)
        if date.today() <= new <= date.today() + timedelta(days=MAX_DAYS_AHEAD):
            self.day = new
            self.msg_label.configure(text="")
            self.refresh()

    def go_today(self):
        self.day = date.today()
        self.msg_label.configure(text="")
        self.refresh()

    def open_picker(self, hall, sid, title, start, dur):
        info = {
            "sid": sid, "hall": hall, "title": title, "start": start, "dur": dur,
            "date_text": self.day.strftime("%a, %d %b %Y"),
        }
        SeatPicker(self, info, self.controller.current_user, self._booked)

    def _booked(self, message: str):
        self.msg_label.configure(text=message, text_color="green")
        self.on_booked()

    def refresh(self):
        today = date.today()
        if self.day < today:  # app left open past midnight
            self.day = today
        self.day_label.configure(text=self.day.strftime("%A, %d %B %Y"))
        self.prev_btn.configure(state="normal" if self.day > today else "disabled")
        self.next_btn.configure(
            state="normal" if self.day < today + timedelta(days=MAX_DAYS_AHEAD)
            else "disabled"
        )
        iso = self.day.isoformat()
        for hall, col in self.columns.items():
            col.render(iso, bdb.list_screenings_with_seats(hall, iso))


# ======================================================================
#  My reservations tab
# ======================================================================
class MyBookingsTab(ctk.CTkFrame):

    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller

        self.msg_label = ctk.CTkLabel(self, text="", anchor="w")
        self.msg_label.pack(fill="x", padx=8)
        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.pack(fill="both", expand=True, pady=(4, 0))

    def cancel(self, sid: int, title: str):
        if mb.askyesno("Cancel reservation",
                       f"Cancel your reservation for '{title}'?"):
            if bdb.cancel_booking(sid, self.controller.current_user):
                self.msg_label.configure(text=f"Reservation for '{title}' cancelled.",
                                         text_color="orange")
            else:
                self.msg_label.configure(text="This reservation can't be cancelled.",
                                         text_color="red")
            self.controller.frames[ClientPage].refresh_all()

    def refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()

        bookings = bdb.list_user_bookings(self.controller.current_user)
        if not bookings:
            ctk.CTkLabel(self.list_frame, text="You have no reservations yet",
                         text_color="gray").pack(pady=30)
            return

        for sid, hall, show_date, start, dur, title, seats in bookings:
            started = bdb.has_started(show_date, start)
            when = bdb.starts_at(show_date, start)
            dim = "gray" if started else None

            card = ctk.CTkFrame(self.list_frame, corner_radius=8)
            card.pack(fill="x", pady=3, padx=2)

            left = ctk.CTkFrame(card, fg_color="transparent", width=150)
            left.pack(side="left", padx=(12, 6), pady=8)
            ctk.CTkLabel(left, text=when.strftime("%a, %d %b"),
                         font=("Arial", 14, "bold"), text_color=dim,
                         anchor="w").pack(fill="x")
            ctk.CTkLabel(left, text=f"{cdb.fmt_time(start)} → {cdb.fmt_time(start + dur)}"
                                    f"  •  Hall {hall}",
                         text_color="gray", font=("Arial", 11), anchor="w").pack(fill="x")

            mid = ctk.CTkFrame(card, fg_color="transparent")
            mid.pack(side="left", fill="x", expand=True, padx=10)
            ctk.CTkLabel(mid, text=title, anchor="w", font=("Arial", 14, "bold"),
                         text_color=dim).pack(fill="x")
            ctk.CTkLabel(
                mid, anchor="w", text_color="gray", font=("Arial", 11),
                text="Seats: " + ", ".join(bdb.seat_label(s) for s in seats),
            ).pack(fill="x")

            if started:
                ctk.CTkLabel(card, text="Past", text_color="gray",
                             width=80).pack(side="right", padx=10)
            else:
                ctk.CTkButton(
                    card, text="Cancel", width=80, fg_color="#a83232",
                    hover_color="#7a2424",
                    command=lambda s=sid, t=title: self.cancel(s, t),
                ).pack(side="right", padx=10)


# ======================================================================
#  Client page (container for the 2 tabs)
# ======================================================================
class ClientPage(ctk.CTkFrame):

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        bdb.init_db()

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=(10, 0))
        ctk.CTkLabel(header, text="Movieplex++  |  Book your movie",
                     font=("Arial", 22, "bold"), text_color="red").pack(side="left")
        ctk.CTkButton(header, text="Log out", fg_color="red", width=90,
                      command=controller.logout).pack(side="right")
        self.user_label = ctk.CTkLabel(header, text="", text_color="gray")
        self.user_label.pack(side="right", padx=15)

        self.tabs = ctk.CTkTabview(self, command=self.refresh_all)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.program_tab = ProgramTab(
            self.tabs.add("Program & Booking"), controller, self.refresh_all
        )
        self.program_tab.pack(fill="both", expand=True)
        self.my_tab = MyBookingsTab(self.tabs.add("My reservations"), controller)
        self.my_tab.pack(fill="both", expand=True)

    def refresh_all(self):
        self.program_tab.refresh()
        self.my_tab.refresh()

    def on_show(self):
        self.user_label.configure(text=f"Logged in as {self.controller.current_user}")
        self.program_tab.go_today()
        self.tabs.set("Program & Booking")
        self.refresh_all()
