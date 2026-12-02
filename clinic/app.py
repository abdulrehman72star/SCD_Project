"""Composition root: wires repositories and services together."""
import os
from dataclasses import dataclass

from .database import Database
from .models import Role
from .repositories import (AppointmentRepository, DoctorRepository,
                           PatientRepository, UserRepository)
from .services import (AppointmentService, AuthService, DoctorService,
                       PatientService, ReportService)


@dataclass
class Application:
    db: Database
    auth: AuthService
    patients: PatientService
    doctors: DoctorService
    appointments: AppointmentService
    reports: ReportService


def build_application(db_path: str = "clinic.db") -> Application:
    """Create all layers (simple manual dependency injection)."""
    db = Database(db_path)
    user_repo, patient_repo = UserRepository(db), PatientRepository(db)
    doctor_repo, appt_repo = DoctorRepository(db), AppointmentRepository(db)

    auth = AuthService(user_repo)
    patients, doctors = PatientService(patient_repo), DoctorService(doctor_repo)
    appointments = AppointmentService(appt_repo, patients, doctors)
    reports = ReportService(appt_repo, auth)

    if user_repo.get_by_username("admin") is None:   # default account on first run
        # Set CLINIC_ADMIN_PASSWORD when deploying so the default is never used.
        auth.register("admin", os.environ.get("CLINIC_ADMIN_PASSWORD", "admin123"), Role.ADMIN)
    return Application(db, auth, patients, doctors, appointments, reports)
