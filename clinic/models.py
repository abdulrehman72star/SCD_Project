"""Domain models (plain dataclasses, no persistence logic)."""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Role(str, Enum):
    ADMIN = "admin"
    RECEPTIONIST = "receptionist"


class AppointmentStatus(str, Enum):
    SCHEDULED = "scheduled"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class User:
    username: str
    password_hash: str
    role: Role
    id: Optional[int] = None


@dataclass
class Patient:
    name: str
    age: int
    gender: str
    phone: str
    id: Optional[int] = None


@dataclass
class Doctor:
    name: str
    specialization: str
    start_time: str  # "HH:MM" 24h
    end_time: str    # "HH:MM" 24h
    id: Optional[int] = None


@dataclass
class Appointment:
    patient_id: int
    doctor_id: int
    date: str  # "YYYY-MM-DD"
    time: str  # "HH:MM"
    reason: str = ""
    status: AppointmentStatus = AppointmentStatus.SCHEDULED
    id: Optional[int] = None
