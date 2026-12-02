"""Service layer: business rules. Depends on repositories, never on SQL or UI."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta
from typing import List, Optional

from . import validators as v
from .exceptions import (AuthenticationError, AuthorizationError, NotFoundError,
                         SlotUnavailableError, ValidationError)
from .models import (Appointment, AppointmentStatus, Doctor, Patient, Role, User)
from .repositories import (AppointmentRepository, DoctorRepository,
                           PatientRepository, UserRepository)


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Return 'salt$hash' using PBKDF2-HMAC-SHA256."""
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, _ = stored.split("$")
    return hmac.compare_digest(hash_password(password, bytes.fromhex(salt_hex)), stored)


class AuthService:
    """Registration, login and role checks."""

    def __init__(self, users: UserRepository):
        self._users = users
        self.current_user: Optional[User] = None

    def register(self, username: str, password: str, role: Role) -> User:
        username = v.require_text(username, "Username", 30)
        v.validate_password(password)
        return self._users.add(User(username, hash_password(password), role))

    def authenticate(self, username: str, password: str) -> User:
        """Verify credentials and return the user (keeps no state; used by the web UI)."""
        user = self._users.get_by_username((username or "").strip())
        if user is None or not verify_password(password or "", user.password_hash):
            raise AuthenticationError("Invalid username or password.")
        return user

    def get_user(self, username: str) -> Optional[User]:
        return self._users.get_by_username(username)

    def login(self, username: str, password: str) -> User:
        """Authenticate and remember the user (console UI)."""
        self.current_user = self.authenticate(username, password)
        return self.current_user

    def logout(self) -> None:
        self.current_user = None

    def require_role(self, role: Role, user: Optional[User] = None) -> None:
        """Check a role for `user` (web, per request) or the CLI's current user."""
        user = user or self.current_user
        if user is None or user.role != role:
            raise AuthorizationError(f"This action requires the '{role.value}' role.")


class PatientService:
    def __init__(self, patients: PatientRepository):
        self._patients = patients

    def register(self, name: str, age, gender: str, phone: str) -> Patient:
        patient = Patient(v.require_text(name, "Name"), v.validate_age(age),
                          v.validate_gender(gender), v.validate_phone(phone))
        return self._patients.add(patient)

    def get(self, patient_id: int) -> Patient:
        patient = self._patients.get(patient_id)
        if patient is None:
            raise NotFoundError(f"Patient #{patient_id} not found.")
        return patient

    def list_all(self) -> List[Patient]:
        return self._patients.list_all()

    def search(self, term: str) -> List[Patient]:
        return self._patients.search(v.require_text(term, "Search term"))

    def update_contact(self, patient_id: int, phone: str) -> Patient:
        patient = self.get(patient_id)
        patient.phone = v.validate_phone(phone)
        self._patients.update(patient)
        return patient


class DoctorService:
    def __init__(self, doctors: DoctorRepository):
        self._doctors = doctors

    def add(self, name: str, specialization: str, start: str, end: str) -> Doctor:
        start, end = v.validate_time(start), v.validate_time(end)
        if start >= end:
            raise ValidationError("Shift end time must be after start time.")
        return self._doctors.add(Doctor(v.require_text(name, "Name"),
                                        v.require_text(specialization, "Specialization"),
                                        start, end))

    def get(self, doctor_id: int) -> Doctor:
        doctor = self._doctors.get(doctor_id)
        if doctor is None:
            raise NotFoundError(f"Doctor #{doctor_id} not found.")
        return doctor

    def list_all(self) -> List[Doctor]:
        return self._doctors.list_all()


class AppointmentService:
    """Booking rules: valid slot, within shift, no double booking."""

    def __init__(self, appointments: AppointmentRepository,
                 patients: PatientService, doctors: DoctorService):
        self._appts = appointments
        self._patients = patients
        self._doctors = doctors

    @staticmethod
    def generate_slots(doctor: Doctor) -> List[str]:
        """All 30-minute slot start times inside the doctor's shift."""
        fmt = "%H:%M"
        current = datetime.strptime(doctor.start_time, fmt)
        end = datetime.strptime(doctor.end_time, fmt)
        slots = []
        while current < end:
            slots.append(current.strftime(fmt))
            current += timedelta(minutes=v.SLOT_MINUTES)
        return slots

    def available_slots(self, doctor_id: int, date: str) -> List[str]:
        date = v.validate_date(date)
        doctor = self._doctors.get(doctor_id)
        taken = set(self._appts.booked_times(doctor_id, date))
        return [s for s in self.generate_slots(doctor) if s not in taken]

    def _ensure_bookable(self, doctor: Doctor, date: str, time: str) -> None:
        if time not in self.generate_slots(doctor):
            raise SlotUnavailableError(
                f"{doctor.name} works {doctor.start_time}-{doctor.end_time} only.")
        if self._appts.is_slot_taken(doctor.id, date, time):
            raise SlotUnavailableError(f"{doctor.name} is already booked at {time} on {date}.")
        if datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M") < datetime.now():
            raise ValidationError("Cannot book a time that has already passed.")

    def book(self, patient_id: int, doctor_id: int, date: str, time: str,
             reason: str = "") -> Appointment:
        self._patients.get(patient_id)           # raises NotFoundError
        doctor = self._doctors.get(doctor_id)    # raises NotFoundError
        date, time = v.validate_date(date), v.validate_time(time)
        self._ensure_bookable(doctor, date, time)
        reason = (reason or "").strip()[:200]
        return self._appts.add(Appointment(patient_id, doctor_id, date, time, reason))

    def _get_scheduled(self, appointment_id: int) -> Appointment:
        appt = self._appts.get(appointment_id)
        if appt is None:
            raise NotFoundError(f"Appointment #{appointment_id} not found.")
        if appt.status != AppointmentStatus.SCHEDULED:
            raise ValidationError(f"Appointment is already {appt.status.value}.")
        return appt

    def cancel(self, appointment_id: int) -> Appointment:
        appt = self._get_scheduled(appointment_id)
        self._appts.update_status(appt.id, AppointmentStatus.CANCELLED)
        appt.status = AppointmentStatus.CANCELLED
        return appt

    def complete(self, appointment_id: int) -> Appointment:
        appt = self._get_scheduled(appointment_id)
        self._appts.update_status(appt.id, AppointmentStatus.COMPLETED)
        appt.status = AppointmentStatus.COMPLETED
        return appt

    def reschedule(self, appointment_id: int, date: str, time: str) -> Appointment:
        appt = self._get_scheduled(appointment_id)
        date, time = v.validate_date(date), v.validate_time(time)
        self._ensure_bookable(self._doctors.get(appt.doctor_id), date, time)
        self._appts.update_slot(appt.id, date, time)
        appt.date, appt.time = date, time
        return appt

    def list_by_date(self, date: str) -> List[Appointment]:
        return self._appts.list_by_date(v.validate_date(date, allow_past=True))

    def history(self, patient_id: int) -> List[Appointment]:
        self._patients.get(patient_id)
        return self._appts.list_by_patient(patient_id)


class ReportService:
    """Read-only summary statistics (admin only)."""

    def __init__(self, appointments: AppointmentRepository, auth: AuthService):
        self._appts = appointments
        self._auth = auth

    def summary(self, user: Optional[User] = None) -> dict:
        self._auth.require_role(Role.ADMIN, user)
        by_status = self._appts.count_by_status()
        return {
            "total": sum(by_status.values()),
            "by_status": by_status,
            "by_doctor": self._appts.count_by_doctor(),
        }
