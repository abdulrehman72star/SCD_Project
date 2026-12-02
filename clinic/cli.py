"""Console user interface (presentation layer)."""
from datetime import date

from .app import Application, build_application
from .exceptions import ClinicError
from .models import Role


def _ask(prompt: str) -> str:
    return input(f"{prompt}: ").strip()


def _print_table(headers, rows) -> None:
    if not rows:
        print("  (no records)")
        return
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    print(line, "\n" + "-" * len(line))
    for row in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)))


class ClinicCLI:
    def __init__(self, app: Application):
        self.app = app

    # ---- entry points -------------------------------------------------
    def run(self) -> None:
        print("=== Clinic Appointment Management System ===")
        while True:
            try:
                if self.app.auth.current_user is None:
                    if not self._login_menu():
                        break
                else:
                    self._main_menu()
            except ClinicError as err:
                print(f"! {err}")
            except (KeyboardInterrupt, EOFError):
                print("\nGoodbye.")
                break

    def _login_menu(self) -> bool:
        choice = _ask("\n1) Login  0) Exit")
        if choice == "0":
            return False
        if choice == "1":
            user = self.app.auth.login(_ask("Username"), _ask("Password"))
            print(f"Welcome, {user.username} ({user.role.value}).")
        return True

    def _main_menu(self) -> None:
        user = self.app.auth.current_user
        print("\n1) Register patient   2) List patients    3) Search patients\n"
              "4) Add doctor         5) List doctors      6) Available slots\n"
              "7) Book appointment   8) Cancel            9) Complete\n"
              "10) Reschedule        11) Day schedule     12) Patient history\n"
              "13) Reports (admin)   14) Create user (admin)   0) Logout")
        actions = {
            "1": self._register_patient, "2": self._list_patients,
            "3": self._search_patients, "4": self._add_doctor,
            "5": self._list_doctors, "6": self._slots, "7": self._book,
            "8": self._cancel, "9": self._complete, "10": self._reschedule,
            "11": self._schedule, "12": self._history, "13": self._report,
            "14": self._create_user,
        }
        choice = _ask(f"[{user.username}] Choose")
        if choice == "0":
            self.app.auth.logout()
        elif choice in actions:
            actions[choice]()
        else:
            print("Unknown option.")

    # ---- actions ------------------------------------------------------
    def _register_patient(self):
        p = self.app.patients.register(_ask("Name"), _ask("Age"),
                                       _ask("Gender (male/female/other)"), _ask("Phone"))
        print(f"Registered patient #{p.id}.")

    def _list_patients(self):
        _print_table(["ID", "Name", "Age", "Gender", "Phone"],
                     [(p.id, p.name, p.age, p.gender, p.phone)
                      for p in self.app.patients.list_all()])

    def _search_patients(self):
        _print_table(["ID", "Name", "Age", "Gender", "Phone"],
                     [(p.id, p.name, p.age, p.gender, p.phone)
                      for p in self.app.patients.search(_ask("Name or phone"))])

    def _add_doctor(self):
        self.app.auth.require_role(Role.ADMIN)
        d = self.app.doctors.add(_ask("Name"), _ask("Specialization"),
                                 _ask("Shift start HH:MM"), _ask("Shift end HH:MM"))
        print(f"Added doctor #{d.id}.")

    def _list_doctors(self):
        _print_table(["ID", "Name", "Specialization", "Shift"],
                     [(d.id, d.name, d.specialization, f"{d.start_time}-{d.end_time}")
                      for d in self.app.doctors.list_all()])

    def _slots(self):
        slots = self.app.appointments.available_slots(
            int(_ask("Doctor ID")), _ask(f"Date YYYY-MM-DD (today {date.today()})"))
        print("Available:", ", ".join(slots) or "none")

    def _book(self):
        a = self.app.appointments.book(int(_ask("Patient ID")), int(_ask("Doctor ID")),
                                       _ask("Date YYYY-MM-DD"), _ask("Time HH:MM"),
                                       _ask("Reason"))
        print(f"Booked appointment #{a.id} on {a.date} at {a.time}.")

    def _cancel(self):
        print(f"Appointment #{self.app.appointments.cancel(int(_ask('Appointment ID'))).id} cancelled.")

    def _complete(self):
        print(f"Appointment #{self.app.appointments.complete(int(_ask('Appointment ID'))).id} completed.")

    def _reschedule(self):
        a = self.app.appointments.reschedule(int(_ask("Appointment ID")),
                                             _ask("New date"), _ask("New time"))
        print(f"Appointment #{a.id} moved to {a.date} {a.time}.")

    def _appt_rows(self, appts):
        return [(a.id, a.date, a.time, self.app.patients.get(a.patient_id).name,
                 self.app.doctors.get(a.doctor_id).name, a.status.value) for a in appts]

    _APPT_HEADERS = ["ID", "Date", "Time", "Patient", "Doctor", "Status"]

    def _schedule(self):
        _print_table(self._APPT_HEADERS,
                     self._appt_rows(self.app.appointments.list_by_date(_ask("Date"))))

    def _history(self):
        _print_table(self._APPT_HEADERS, self._appt_rows(
            self.app.appointments.history(int(_ask("Patient ID")))))

    def _report(self):
        s = self.app.reports.summary()
        print(f"Total appointments: {s['total']}")
        for status, n in s["by_status"].items():
            print(f"  {status}: {n}")
        print("Per doctor (active):")
        for name, n in s["by_doctor"]:
            print(f"  {name}: {n}")

    def _create_user(self):
        self.app.auth.require_role(Role.ADMIN)
        role = Role(_ask("Role (admin/receptionist)").lower())
        u = self.app.auth.register(_ask("Username"), _ask("Password"), role)
        print(f"User '{u.username}' created.")


def main() -> None:
    ClinicCLI(build_application()).run()
