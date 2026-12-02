"""Unit and integration tests (run with: python -m unittest discover -s tests -v)."""
import unittest
from datetime import date, timedelta

from clinic.app import build_application
from clinic.exceptions import (AuthenticationError, AuthorizationError,
                               NotFoundError, SlotUnavailableError, ValidationError)
from clinic.models import Role
from clinic import validators as v

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


class BaseTest(unittest.TestCase):
    def setUp(self):
        self.app = build_application(":memory:")
        self.patient = self.app.patients.register("Ali Khan", 30, "male", "03001234567")
        self.doctor = self.app.doctors.add("Dr. Sara", "Cardiology", "09:00", "12:00")

    def tearDown(self):
        self.app.db.close()


class ValidatorTests(unittest.TestCase):
    def test_age_bounds(self):
        self.assertEqual(v.validate_age("45"), 45)
        for bad in (-1, 121, "abc", None):
            with self.assertRaises(ValidationError):
                v.validate_age(bad)

    def test_phone(self):
        self.assertEqual(v.validate_phone("0300-123 4567"), "03001234567")
        with self.assertRaises(ValidationError):
            v.validate_phone("12345")

    def test_time_slot_alignment(self):
        self.assertEqual(v.validate_time("09:30"), "09:30")
        for bad in ("09:15", "25:00", "abc"):
            with self.assertRaises(ValidationError):
                v.validate_time(bad)

    def test_past_date_rejected(self):
        with self.assertRaises(ValidationError):
            v.validate_date("2000-01-01")
        self.assertEqual(v.validate_date("2000-01-01", allow_past=True), "2000-01-01")

    def test_gender_and_text(self):
        self.assertEqual(v.validate_gender("Male"), "male")
        with self.assertRaises(ValidationError):
            v.validate_gender("x")
        with self.assertRaises(ValidationError):
            v.require_text("   ", "Name")


class AuthTests(BaseTest):
    def test_default_admin_login(self):
        self.assertEqual(self.app.auth.login("admin", "admin123").role, Role.ADMIN)

    def test_wrong_password(self):
        with self.assertRaises(AuthenticationError):
            self.app.auth.login("admin", "wrong")

    def test_password_is_hashed(self):
        user = self.app.auth.login("admin", "admin123")
        self.assertNotIn("admin123", user.password_hash)

    def test_duplicate_username(self):
        with self.assertRaises(ValidationError):
            self.app.auth.register("admin", "another1", Role.RECEPTIONIST)

    def test_report_requires_admin(self):
        self.app.auth.register("rita", "secret1", Role.RECEPTIONIST)
        self.app.auth.login("rita", "secret1")
        with self.assertRaises(AuthorizationError):
            self.app.reports.summary()


class PatientTests(BaseTest):
    def test_duplicate_phone_rejected(self):
        with self.assertRaises(ValidationError):
            self.app.patients.register("Other", 20, "female", "03001234567")

    def test_search_and_update(self):
        self.assertEqual(len(self.app.patients.search("ali")), 1)
        self.app.patients.update_contact(self.patient.id, "03111111111")
        self.assertEqual(self.app.patients.get(self.patient.id).phone, "03111111111")

    def test_missing_patient(self):
        with self.assertRaises(NotFoundError):
            self.app.patients.get(999)


class DoctorTests(BaseTest):
    def test_invalid_shift(self):
        with self.assertRaises(ValidationError):
            self.app.doctors.add("Dr. X", "ENT", "12:00", "09:00")

    def test_slot_generation(self):
        slots = self.app.appointments.generate_slots(self.doctor)
        self.assertEqual(slots, ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"])


class AppointmentTests(BaseTest):
    def book(self, time="09:00"):
        return self.app.appointments.book(self.patient.id, self.doctor.id, TOMORROW, time, "checkup")

    def test_book_success(self):
        a = self.book()
        self.assertEqual(a.status.value, "scheduled")
        self.assertNotIn("09:00", self.app.appointments.available_slots(self.doctor.id, TOMORROW))

    def test_double_booking_blocked(self):
        self.book()
        with self.assertRaises(SlotUnavailableError):
            self.book()

    def test_outside_shift_blocked(self):
        with self.assertRaises(SlotUnavailableError):
            self.book("14:00")

    def test_unknown_patient_or_doctor(self):
        with self.assertRaises(NotFoundError):
            self.app.appointments.book(999, self.doctor.id, TOMORROW, "09:00")
        with self.assertRaises(NotFoundError):
            self.app.appointments.book(self.patient.id, 999, TOMORROW, "09:00")

    def test_past_date_blocked(self):
        with self.assertRaises(ValidationError):
            self.app.appointments.book(self.patient.id, self.doctor.id, "2000-01-01", "09:00")

    def test_cancel_frees_slot(self):
        a = self.book()
        self.app.appointments.cancel(a.id)
        self.assertIn("09:00", self.app.appointments.available_slots(self.doctor.id, TOMORROW))
        self.book()  # rebooking the same slot now works

    def test_cannot_cancel_twice(self):
        a = self.book()
        self.app.appointments.cancel(a.id)
        with self.assertRaises(ValidationError):
            self.app.appointments.cancel(a.id)

    def test_complete(self):
        a = self.book()
        self.assertEqual(self.app.appointments.complete(a.id).status.value, "completed")

    def test_reschedule(self):
        a = self.book()
        moved = self.app.appointments.reschedule(a.id, TOMORROW, "10:30")
        self.assertEqual(moved.time, "10:30")
        self.assertIn("09:00", self.app.appointments.available_slots(self.doctor.id, TOMORROW))

    def test_reschedule_into_taken_slot(self):
        a = self.book("09:00")
        self.book("09:30")
        with self.assertRaises(SlotUnavailableError):
            self.app.appointments.reschedule(a.id, TOMORROW, "09:30")

    def test_history_and_schedule(self):
        self.book("09:00")
        self.book("09:30")
        self.assertEqual(len(self.app.appointments.history(self.patient.id)), 2)
        self.assertEqual(len(self.app.appointments.list_by_date(TOMORROW)), 2)


class ReportTests(BaseTest):
    def test_summary(self):
        a = self.app.appointments.book(self.patient.id, self.doctor.id, TOMORROW, "09:00")
        self.app.appointments.book(self.patient.id, self.doctor.id, TOMORROW, "09:30")
        self.app.appointments.cancel(a.id)
        self.app.auth.login("admin", "admin123")
        s = self.app.reports.summary()
        self.assertEqual(s["total"], 2)
        self.assertEqual(s["by_status"], {"cancelled": 1, "scheduled": 1})
        self.assertEqual(s["by_doctor"][0], ("Dr. Sara", 1))


if __name__ == "__main__":
    unittest.main()
