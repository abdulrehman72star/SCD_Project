"""Stateless input validation helpers."""
import re
from datetime import date, datetime

from .exceptions import ValidationError

SLOT_MINUTES = 30
_PHONE_RE = re.compile(r"^\+?\d{10,13}$")


def require_text(value: str, field: str, max_len: int = 100) -> str:
    """Return a stripped non-empty string or raise ValidationError."""
    value = (value or "").strip()
    if not value:
        raise ValidationError(f"{field} must not be empty.")
    if len(value) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.")
    return value


def validate_age(age) -> int:
    try:
        age = int(age)
    except (TypeError, ValueError):
        raise ValidationError("Age must be a whole number.")
    if not 0 <= age <= 120:
        raise ValidationError("Age must be between 0 and 120.")
    return age


def validate_gender(gender: str) -> str:
    gender = (gender or "").strip().lower()
    if gender not in {"male", "female", "other"}:
        raise ValidationError("Gender must be male, female or other.")
    return gender


def validate_phone(phone: str) -> str:
    phone = (phone or "").strip().replace("-", "").replace(" ", "")
    if not _PHONE_RE.match(phone):
        raise ValidationError("Phone must have 10-13 digits (optional leading +).")
    return phone


def validate_time(value: str) -> str:
    """Validate HH:MM and that it lies on a slot boundary."""
    try:
        parsed = datetime.strptime((value or "").strip(), "%H:%M")
    except ValueError:
        raise ValidationError("Time must be in HH:MM (24-hour) format.")
    if parsed.minute % SLOT_MINUTES != 0:
        raise ValidationError(f"Time must align to {SLOT_MINUTES}-minute slots.")
    return parsed.strftime("%H:%M")


def validate_date(value: str, allow_past: bool = False) -> str:
    try:
        parsed = datetime.strptime((value or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError("Date must be in YYYY-MM-DD format.")
    if not allow_past and parsed < date.today():
        raise ValidationError("Date cannot be in the past.")
    return parsed.isoformat()


def validate_password(password: str) -> str:
    if len(password or "") < 6:
        raise ValidationError("Password must be at least 6 characters.")
    return password
