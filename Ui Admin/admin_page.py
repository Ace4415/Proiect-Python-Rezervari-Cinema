import tkinter.messagebox as mb
from datetime import date, timedelta

import customtkinter as ctk

import cinema_db as cdb
from auth import userdb

PALETTE = ["#1f6aa5", "#2e8b57", "#b8860b", "#8a2be2", "#c0392b", "#16a085"]
HOURS = [f"{h:02d}" for h in list(range(8, 24)) + [0, 1]]  # 08 ... 23, 00, 01
MINUTES = [f"{m:02d}" for m in range(0, 60, 5)]


# ======================================================================
#  Schedule tab (Hall A / Hall B)
# ======================================================================
class HallPanel(ctk.CTkFrame):
    """One hall: 18h occupancy bar + list of screenings with Remove."""

    BAR_W = 570
    BAR_H = 50

    def __init__(self, parent, hall: str, on_remove):
        super().__init__(parent)
        self.hall = hall
        self.on_remove = on_remove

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

    def render(self, rows):
        # --- timeline bar ---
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
        for i, (_sid, _mid, title, start, dur) in enumerate(rows):
            x0, x1 = self._x(start), self._x(start + dur)
            c.create_rectangle(
                x0, 6, x1, 32, fill=PALETTE[i % len(PALETTE)], outline="#1f1f1f"
            )
            max_chars = int((x1 - x0) // 7)
            if max_chars >= 3:
                shown = title if len(title) <= max_chars else title[: max_chars - 1] + "…"
                c.create_text(
                    (x0 + x1) / 2, 19, text=shown, fill="white", font=("Arial", 9)
                )

        # --- list ---
        for w in self.list_frame.winfo_children():
            w.destroy()

        if not rows:
            ctk.CTkLabel(
                self.list_frame, text="No screenings scheduled", text_color="gray"
            ).pack(pady=20)
            return

        for sid, _mid, title, start, dur in rows:
            row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(
                row,
                text=f"{cdb.fmt_time(start)} - {cdb.fmt_time(start + dur)}",
                font=("Arial", 13, "bold"), width=120, anchor="w",
            ).pack(side="left")
            ctk.CTkLabel(row, text=title, anchor="w").pack(
                side="left", fill="x", expand=True
            )
            ctk.CTkButton(
                row, text="Remove", width=70, fg_color="#a83232",
                hover_color="#7a2424",
                command=lambda s=sid, t=title: self.on_remove(s, t),
            ).pack(side="right")


class ScheduleTab(ctk.CTkFrame):

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")
        self.day = date.today()
        self.movie_map: dict[str, int] = {}

        # --- day navigation ---
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", pady=(0, 8))
        ctk.CTkButton(nav, text="◀", width=36,
                      command=lambda: self.shift_day(-1)).pack(side="left")
        self.day_label = ctk.CTkLabel(nav, text="", width=330,
                                      font=("Arial", 16, "bold"))
        self.day_label.pack(side="left", padx=10)
        ctk.CTkButton(nav, text="▶", width=36,
                      command=lambda: self.shift_day(1)).pack(side="left")
        ctk.CTkButton(nav, text="Today", width=70,
                      command=self.go_today).pack(side="left", padx=10)
        ctk.CTkLabel(nav, text="Open 08:00 → 02:00 (18h)",
                     text_color="gray").pack(side="right")

        # --- add bar ---
        bar = ctk.CTkFrame(self)
        bar.pack(fill="x", pady=(0, 4))
        self.movie_menu = ctk.CTkOptionMenu(bar, values=["No movies"], width=320)
        self.movie_menu.pack(side="left", padx=8, pady=8)

        self.hall_choice = ctk.CTkSegmentedButton(bar, values=["Hall A", "Hall B"])
        self.hall_choice.set("Hall A")
        self.hall_choice.pack(side="left", padx=8)

        ctk.CTkLabel(bar, text="Start:").pack(side="left", padx=(12, 4))
        self.hour_menu = ctk.CTkOptionMenu(bar, values=HOURS, width=70)
        self.hour_menu.pack(side="left")
        ctk.CTkLabel(bar, text=":").pack(side="left", padx=2)
        self.min_menu = ctk.CTkOptionMenu(bar, values=MINUTES, width=70)
        self.min_menu.pack(side="left")

        ctk.CTkButton(
            bar, text="Add to schedule", fg_color="green",
            hover_color="#006400", command=self.add_screening,
        ).pack(side="right", padx=8)

        self.msg_label = ctk.CTkLabel(self, text="", font=("Arial", 12), anchor="w")
        self.msg_label.pack(fill="x", padx=8)

        # --- the two halls ---
        halls = ctk.CTkFrame(self, fg_color="transparent")
        halls.pack(fill="both", expand=True, pady=(4, 0))
        halls.columnconfigure((0, 1), weight=1, uniform="halls")
        halls.rowconfigure(0, weight=1)

        self.panels = {}
        for col, hall in enumerate(cdb.HALLS):
            panel = HallPanel(halls, hall, self.remove_screening)
            panel.grid(row=0, column=col, sticky="nsew", padx=4)
            self.panels[hall] = panel

    # ---- navigation ----
    def shift_day(self, delta: int):
        self.day += timedelta(days=delta)
        self.msg_label.configure(text="")
        self.refresh()

    def go_today(self):
        self.day = date.today()
        self.msg_label.configure(text="")
        self.refresh()

    # ---- actions ----
    def add_screening(self):
        movie_id = self.movie_map.get(self.movie_menu.get())
        if movie_id is None:
            self.msg_label.configure(
                text="Add a movie first (Movies tab).", text_color="red"
            )
            return

        hall = self.hall_choice.get()[-1]
        hour, minute = int(self.hour_menu.get()), int(self.min_menu.get())
        start = ((hour - cdb.OPEN_HOUR) % 24) * 60 + minute

        ok, msg = cdb.add_screening(hall, movie_id, self.day.isoformat(), start)
        self.msg_label.configure(text=msg, text_color="green" if ok else "red")
        if ok:
            self.refresh()

    def remove_screening(self, screening_id: int, title: str):
        if mb.askyesno("Remove screening", f"Remove '{title}' from this hall?"):
            cdb.remove_screening(screening_id)
            self.msg_label.configure(text=f"'{title}' removed.", text_color="orange")
            self.refresh()

    # ---- rendering ----
    def refresh(self):
        self.day_label.configure(text=self.day.strftime("%A, %d %B %Y"))

        movies = cdb.list_movies()
        self.movie_map = {f"{t} ({d} min)": mid for mid, t, d, _g in movies}
        values = list(self.movie_map) or ["No movies"]
        current = self.movie_menu.get()
        self.movie_menu.configure(values=values)
        self.movie_menu.set(current if current in values else values[0])

        iso = self.day.isoformat()
        for hall, panel in self.panels.items():
            panel.render(cdb.list_screenings(hall, iso))


# ======================================================================
#  Movies tab
# ======================================================================
class MoviesTab(ctk.CTkFrame):

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")

        form = ctk.CTkFrame(self)
        form.pack(fill="x", pady=(0, 6))
        self.title_entry = ctk.CTkEntry(form, placeholder_text="Title", width=340)
        self.title_entry.pack(side="left", padx=8, pady=8)
        self.dur_entry = ctk.CTkEntry(form, placeholder_text="Duration (min)", width=130)
        self.dur_entry.pack(side="left", padx=8)
        self.genre_entry = ctk.CTkEntry(form, placeholder_text="Genre", width=180)
        self.genre_entry.pack(side="left", padx=8)
        ctk.CTkButton(
            form, text="Add movie", fg_color="green",
            hover_color="#006400", command=self.add_movie,
        ).pack(side="right", padx=8)

        self.msg_label = ctk.CTkLabel(self, text="", anchor="w")
        self.msg_label.pack(fill="x", padx=8)

        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.pack(fill="both", expand=True, pady=(4, 0))

    def add_movie(self):
        title = self.title_entry.get().strip()
        genre = self.genre_entry.get().strip()
        try:
            duration = int(self.dur_entry.get().strip())
        except ValueError:
            duration = 0

        if not title:
            self._msg("Title is required.", "red")
        elif not 1 <= duration <= cdb.DAY_MINUTES:
            self._msg("Duration must be a number of minutes (1-1080).", "red")
        elif cdb.add_movie(title, duration, genre):
            self._msg(f"'{title}' added to the catalog.", "green")
            for e in (self.title_entry, self.dur_entry, self.genre_entry):
                e.delete(0, "end")
            self.refresh()
        else:
            self._msg("A movie with this title already exists.", "red")

    def delete_movie(self, movie_id: int, title: str):
        if mb.askyesno(
            "Delete movie",
            f"Delete '{title}' from the catalog?\n"
            "It will also be removed from ALL hall schedules.",
        ):
            cdb.delete_movie(movie_id)
            self._msg(f"'{title}' deleted.", "orange")
            self.refresh()

    def _msg(self, text, color):
        self.msg_label.configure(text=text, text_color=color)

    def refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        movies = cdb.list_movies()
        if not movies:
            ctk.CTkLabel(self.list_frame, text="Catalog is empty",
                         text_color="gray").pack(pady=20)
            return
        for mid, title, dur, genre in movies:
            row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=title, anchor="w", width=380,
                         font=("Arial", 13, "bold")).pack(side="left")
            ctk.CTkLabel(row, text=f"{dur} min", width=90).pack(side="left")
            ctk.CTkLabel(row, text=genre or "-", anchor="w", width=200,
                         text_color="gray").pack(side="left")
            ctk.CTkButton(
                row, text="Delete", width=70, fg_color="#a83232",
                hover_color="#7a2424",
                command=lambda i=mid, t=title: self.delete_movie(i, t),
            ).pack(side="right")


# ======================================================================
#  Users tab (promote / demote admins)
# ======================================================================
class UsersTab(ctk.CTkFrame):

    def __init__(self, parent, controller):
        super().__init__(parent, fg_color="transparent")
        self.controller = controller

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", pady=(0, 6))
        self.search = ctk.CTkEntry(top, placeholder_text="Search username...", width=300)
        self.search.pack(side="left", padx=8)
        self.search.bind("<KeyRelease>", lambda e: self.refresh())
        self.msg_label = ctk.CTkLabel(top, text="", anchor="w")
        self.msg_label.pack(side="left", padx=12)

        self.list_frame = ctk.CTkScrollableFrame(self)
        self.list_frame.pack(fill="both", expand=True)

    def set_role(self, username: str, make_admin: bool):
        verb = "promote to admin" if make_admin else "remove admin rights from"
        if not mb.askyesno("Confirm", f"Do you want to {verb} '{username}'?"):
            return
        if userdb.set_admin(username, make_admin):
            self.msg_label.configure(
                text=f"'{username}' is now {'an admin' if make_admin else 'a client'}.",
                text_color="green",
            )
        else:
            self.msg_label.configure(text="Action not allowed.", text_color="red")
        self.refresh()

    def refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()

        needle = self.search.get().strip().lower()
        me = self.controller.current_user
        users = [u for u in userdb.list_users() if needle in u[0].lower()]
        if not users:
            ctk.CTkLabel(self.list_frame, text="No users found",
                         text_color="gray").pack(pady=20)
            return

        for username, is_admin in users:
            row = ctk.CTkFrame(self.list_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=username + ("  (you)" if username == me else ""),
                         anchor="w", width=300,
                         font=("Arial", 13, "bold")).pack(side="left")
            ctk.CTkLabel(
                row, text="ADMIN" if is_admin else "client", width=100,
                text_color="orange" if is_admin else "gray",
            ).pack(side="left")

            if is_admin:
                locked = username == me or username == "admin"
                ctk.CTkButton(
                    row, text="Demote", width=90, fg_color="#a83232",
                    hover_color="#7a2424",
                    state="disabled" if locked else "normal",
                    command=lambda u=username: self.set_role(u, False),
                ).pack(side="right")
            else:
                ctk.CTkButton(
                    row, text="Promote to admin", width=140,
                    command=lambda u=username: self.set_role(u, True),
                ).pack(side="right")


# ======================================================================
#  Admin page (container for the 3 tabs)
# ======================================================================
class AdminPage(ctk.CTkFrame):

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=(10, 0))
        ctk.CTkLabel(header, text="Movieplex++  |  Admin panel",
                     font=("Arial", 22, "bold"), text_color="red").pack(side="left")
        ctk.CTkButton(header, text="Log out", fg_color="red", width=90,
                      command=controller.logout).pack(side="right")
        self.user_label = ctk.CTkLabel(header, text="", text_color="gray")
        self.user_label.pack(side="right", padx=15)

        self.tabs = ctk.CTkTabview(self, command=self.refresh_all)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.schedule_tab = ScheduleTab(self.tabs.add("Halls & Schedule"))
        self.schedule_tab.pack(fill="both", expand=True)
        self.movies_tab = MoviesTab(self.tabs.add("Movies"))
        self.movies_tab.pack(fill="both", expand=True)
        self.users_tab = UsersTab(self.tabs.add("Users"), controller)
        self.users_tab.pack(fill="both", expand=True)

    def refresh_all(self):
        self.schedule_tab.refresh()
        self.movies_tab.refresh()
        self.users_tab.refresh()

    def on_show(self):
        self.user_label.configure(text=f"Logged in as {self.controller.current_user}")
        self.tabs.set("Halls & Schedule")
        self.refresh_all()