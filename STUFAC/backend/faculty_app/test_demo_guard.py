from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from faculty_app.models import Faculty, StudentVerificationRequest


class FacultyDemoGuardTests(TestCase):
    def login(self, employee_id, username):
        user = get_user_model().objects.create_user(username=username, password="test-pass-not-live")
        Faculty.objects.create(user=user, employee_id=employee_id, department="IT")
        client = APIClient()
        result = client.post("/api/v1/faculty/auth/login/", {
            "employee_id": employee_id, "password": "test-pass-not-live"
        }, format="json")
        self.assertEqual(result.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION="Bearer " + result.data["access"])
        return client, result.data["user"]

    def test_shared_accounts_can_sign_in_but_cannot_read_or_write_live_data(self):
        import uuid
        student = StudentVerificationRequest.objects.create(
            student_id=uuid.uuid4(), full_name="Private Sentinel", roll_number="PRIVATE",
            department="IT", year_of_study=3, email="private-sentinel@example.invalid",
        )
        for employee_id, username in [("FAC-DEMO-01", "faculty.demo"), ("FAC-DEMO-02", "tpo.demo")]:
            with self.subTest(employee_id=employee_id):
                client, identity = self.login(employee_id, username)
                self.assertIs(identity["demo"], True)
                for path in (
                    "/api/v1/faculty/student-verifications/",
                    "/api/v1/faculty/certificates/",
                    "/api/v1/faculty/audit-log/",
                    "/api/v1/faculty/reports/funnel/",
                    "/api/v1/faculty/opportunities/",
                    "/api/v1/faculty/organizations/",
                    "/api/applications",
                ):
                    with self.subTest(path=path):
                        response = client.get(path)
                        self.assertEqual(response.status_code, 403)
                        self.assertNotIn("Private Sentinel", response.content.decode())
                response = client.post(
                    f"/api/v1/faculty/student-verifications/{student.pk}/review/",
                    {"action": "APPROVE"}, format="json",
                )
                self.assertEqual(response.status_code, 403)
                student.refresh_from_db()
                self.assertEqual(student.status, "PENDING")

    def test_regular_faculty_access_is_unchanged(self):
        client, identity = self.login("FAC-REGULAR-TEST", "regular.test")
        self.assertIs(identity["demo"], False)
        self.assertEqual(client.get("/api/v1/faculty/student-verifications/").status_code, 200)
