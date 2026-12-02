"""Repository layer: all SQL lives here (data-access abstraction)."""
import sqlite3
from typing import List, Optional

from .database import Database
from .exceptions import ValidationError
from .models import Appointment, AppointmentStatus, Doctor, Patient, Role, User


class _BaseRepository:
    def __init__(self, db: Database):
        self._conn = db.connection


class UserRepository(_BaseRepository):
    def add(self, user: User) -> User:
        try:
            cur = self._conn.execute(
                "INSERT INTO users(username, password_hash, role) VALUES (?,?,?)",
                (user.username, user.password_hash, user.role.value),
            )
        except sqlite3.IntegrityError:
            raise ValidationError(f"Username '{user.username}' already exists.")
        self._conn.commit()
        user.id = cur.lastrowid
        return user

    def get_by_username(self, username: str) -> Optional[User]:
        row = self._conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return self._to_user(row) if row else None

    @staticmethod
    def _to_user(row) -> User:
        return User(row["username"], row["password_hash"], Role(row["role"]), row["id"])


class PatientRepository(_BaseRepository):
    def add(self, p: Patient) -> Patient:
        try:
            cur = self._conn.execute(
                "INSERT INTO patients(name, age, gender, phone) VALUES (?,?,?,?)",
                (p.name, p.age, p.gender, p.phone))
        except sqlite3.IntegrityError:
            raise ValidationError("A patient with this phone number already exists.")
        self._conn.commit()
        p.id = cur.lastrowid
        return p

    def get(self, patient_id: int) -> Optional[Patient]:
        row = self._conn.execute(
            "SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
        return self._to_patient(row) if row else None

    def list_all(self) -> List[Patient]:
        rows = self._conn.execute("SELECT * FROM patients ORDER BY name").fetchall()
        return [self._to_patient(r) for r in rows]

    def search(self, term: str) -> List[Patient]:
        like = f"%{term}%"
        rows = self._conn.execute(
            "SELECT * FROM patients WHERE name LIKE ? OR phone LIKE ? ORDER BY name",
            (like, like)).fetchall()
        return [self._to_patient(r) for r in rows]

    def update(self, p: Patient) -> None:
        try:
            self._conn.execute(
                "UPDATE patients SET name=?, age=?, gender=?, phone=? WHERE id=?",
                (p.name, p.age, p.gender, p.phone, p.id))
        except sqlite3.IntegrityError:
            raise ValidationError("A patient with this phone number already exists.")
        self._conn.commit()

    @staticmethod
    def _to_patient(row) -> Patient:
        return Patient(row["name"], row["age"], row["gender"], row["phone"], row["id"])


class DoctorRepository(_BaseRepository):
    def add(self, d: Doctor) -> Doctor:
        cur = self._conn.execute(
            "INSERT INTO doctors(name, specialization, start_time, end_time) "
            "VALUES (?,?,?,?)", (d.name, d.specialization, d.start_time, d.end_time))
        self._conn.commit()
        d.id = cur.lastrowid
        return d

    def get(self, doctor_id: int) -> Optional[Doctor]:
        row = self._conn.execute(
            "SELECT * FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
        return self._to_doctor(row) if row else None

    def list_all(self) -> List[Doctor]:
        rows = self._conn.execute("SELECT * FROM doctors ORDER BY name").fetchall()
        return [self._to_doctor(r) for r in rows]

    @staticmethod
    def _to_doctor(row) -> Doctor:
        return Doctor(row["name"], row["specialization"],
                      row["start_time"], row["end_time"], row["id"])


class AppointmentRepository(_BaseRepository):
    def add(self, a: Appointment) -> Appointment:
        cur = self._conn.execute(
            "INSERT INTO appointments(patient_id, doctor_id, date, time, reason, status)"
            " VALUES (?,?,?,?,?,?)",
            (a.patient_id, a.doctor_id, a.date, a.time, a.reason, a.status.value))
        self._conn.commit()
        a.id = cur.lastrowid
        return a

    def get(self, appointment_id: int) -> Optional[Appointment]:
        row = self._conn.execute(
            "SELECT * FROM appointments WHERE id = ?", (appointment_id,)).fetchone()
        return self._to_appointment(row) if row else None

    def update_status(self, appointment_id: int, status: AppointmentStatus) -> None:
        self._conn.execute(
            "UPDATE appointments SET status = ? WHERE id = ?",
            (status.value, appointment_id))
        self._conn.commit()

    def update_slot(self, appointment_id: int, date: str, time: str) -> None:
        self._conn.execute(
            "UPDATE appointments SET date = ?, time = ? WHERE id = ?",
            (date, time, appointment_id))
        self._conn.commit()

    def is_slot_taken(self, doctor_id: int, date: str, time: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM appointments WHERE doctor_id=? AND date=? AND time=? "
            "AND status <> 'cancelled'", (doctor_id, date, time)).fetchone()
        return row is not None

    def booked_times(self, doctor_id: int, date: str) -> List[str]:
        rows = self._conn.execute(
            "SELECT time FROM appointments WHERE doctor_id=? AND date=? "
            "AND status <> 'cancelled' ORDER BY time", (doctor_id, date)).fetchall()
        return [r["time"] for r in rows]

    def list_by_date(self, date: str) -> List[Appointment]:
        rows = self._conn.execute(
            "SELECT * FROM appointments WHERE date=? ORDER BY time", (date,)).fetchall()
        return [self._to_appointment(r) for r in rows]

    def list_by_patient(self, patient_id: int) -> List[Appointment]:
        rows = self._conn.execute(
            "SELECT * FROM appointments WHERE patient_id=? ORDER BY date, time",
            (patient_id,)).fetchall()
        return [self._to_appointment(r) for r in rows]

    def count_by_status(self) -> dict:
        rows = self._conn.execute(
            "SELECT status, COUNT(*) AS n FROM appointments GROUP BY status").fetchall()
        return {r["status"]: r["n"] for r in rows}

    def count_by_doctor(self) -> List[tuple]:
        rows = self._conn.execute(
            "SELECT d.name AS name, COUNT(a.id) AS n FROM doctors d "
            "LEFT JOIN appointments a ON a.doctor_id = d.id AND a.status <> 'cancelled' "
            "GROUP BY d.id ORDER BY n DESC, d.name").fetchall()
        return [(r["name"], r["n"]) for r in rows]

    @staticmethod
    def _to_appointment(row) -> Appointment:
        return Appointment(row["patient_id"], row["doctor_id"], row["date"],
                           row["time"], row["reason"],
                           AppointmentStatus(row["status"]), row["id"])
