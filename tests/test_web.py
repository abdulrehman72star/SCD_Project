"""Tests for the Flask website (uses Flask's test client and an in-memory DB)."""
import re
import unittest
from datetime import date, timedelta

from clinic.web import create_app

TOMORROW = (date.today() + timedelta(days=1)).isoformat()


class WebTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(":memory:", secret_key="test")
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.extensions["clinic"].db.close()

    def csrf(self, path="/login"):
        html = self.client.get(path).get_data(as_text=True)
        return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)

    def post(self, path, data, token=None):
        data = dict(data, csrf=token or self.csrf("/" if self.logged else "/login"))
        return self.client.post(path, data=data, follow_redirects=True)

    logged = False

    def login(self, user="admin", pw="admin123"):
        r = self.post("/login", {"username": user, "password": pw})
        self.logged = True
        return r

    def seed(self):
        self.login()
        self.post("/patients", {"name": "Ali Khan", "age": "30", "gender": "male", "phone": "03001234567"})
        self.post("/doctors", {"name": "Dr. Sara", "specialization": "Cardiology", "start": "09:00", "end": "12:00"})


class AuthWebTests(WebTestCase):
    def test_redirects_when_anonymous(self):
        r = self.client.get("/patients")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_login_success_and_failure(self):
        self.assertIn("Dashboard", self.login().get_data(as_text=True))
        self.client = self.app.test_client(); self.logged = False
        self.assertIn("Invalid username or password", self.login(pw="bad").get_data(as_text=True))

    def test_post_without_csrf_rejected(self):
        r = self.client.post("/login", data={"username": "admin", "password": "admin123"})
        self.assertEqual(r.status_code, 400)

    def test_logout(self):
        self.login()
        self.post("/logout", {})
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_receptionist_cannot_see_admin_pages(self):
        self.login()
        self.post("/users", {"username": "rita", "password": "secret1", "role": "receptionist"})
        self.post("/logout", {})
        self.client = self.app.test_client(); self.logged = False
        self.login("rita", "secret1")
        self.assertEqual(self.client.get("/reports").status_code, 403)
        self.assertEqual(self.client.get("/users").status_code, 403)


class WorkflowWebTests(WebTestCase):
    def test_register_patient_and_duplicate(self):
        self.seed()
        html = self.post("/patients", {"name": "Dup", "age": "20", "gender": "male",
                                       "phone": "03001234567"}).get_data(as_text=True)
        self.assertIn("already exists", html)
        self.assertIn("Ali Khan", self.client.get("/patients").get_data(as_text=True))

    def test_booking_flow_and_double_booking(self):
        self.seed()
        page = self.client.get(f"/book?patient_id=1&doctor_id=1&date={TOMORROW}").get_data(as_text=True)
        self.assertIn('value="09:00"', page)
        form = {"patient_id": "1", "doctor_id": "1", "date": TOMORROW, "time": "09:00", "reason": "check"}
        self.assertIn("booked for", self.post("/book", form).get_data(as_text=True))
        self.assertIn("already booked", self.post("/book", form).get_data(as_text=True))
        after = self.client.get(f"/book?patient_id=1&doctor_id=1&date={TOMORROW}").get_data(as_text=True)
        self.assertNotIn('value="09:00"', after)

    def test_cancel_and_complete(self):
        self.seed()
        form = {"patient_id": "1", "doctor_id": "1", "date": TOMORROW, "time": "09:00"}
        self.post("/book", form)
        self.assertIn("cancelled", self.post("/appointments/1/cancel", {"date": TOMORROW}).get_data(as_text=True))
        self.post("/book", dict(form, time="09:30"))
        self.assertIn("completed", self.post("/appointments/2/complete", {"date": TOMORROW}).get_data(as_text=True))

    def test_reschedule(self):
        self.seed()
        self.post("/book", {"patient_id": "1", "doctor_id": "1", "date": TOMORROW, "time": "09:00"})
        html = self.post("/appointments/1/reschedule",
                         {"date": TOMORROW, "new_date": TOMORROW, "new_time": "10:30"}).get_data(as_text=True)
        self.assertIn("rescheduled", html)
        self.assertIn("10:30", html)

    def test_reports_and_history(self):
        self.seed()
        self.post("/book", {"patient_id": "1", "doctor_id": "1", "date": TOMORROW, "time": "09:00"})
        self.assertIn("Dr. Sara", self.client.get("/reports").get_data(as_text=True))
        self.assertIn("Ali Khan", self.client.get("/patients/1").get_data(as_text=True))

    def test_xss_is_escaped(self):
        self.seed()
        self.post("/patients", {"name": "<script>alert(1)</script>", "age": "20", "gender": "male",
                                "phone": "03111111111"})
        html = self.client.get("/patients").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
