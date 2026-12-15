from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from docx import Document
from rest_framework.test import APIClient

from api import storage
from faculty_app.models import Faculty, Opportunity, Organization, StudentVerificationRequest


class StudentApprovalFlow(TransactionTestCase):
    def setUp(self):
        self.student = APIClient()
        self.faculty = APIClient()
        self.enterContext(override_settings(MEDIA_ROOT=self.enterContext(TemporaryDirectory())))
        self.account = {"email": "prototype.test@raisoni.net", "password": "prototype-test-2026",
                        "name": "Prototype Student", "roll_no": "TEST-001"}
        reviewer = get_user_model().objects.create_user(username="reviewer", password="faculty-test-2026")
        self.reviewer = Faculty.objects.create(user=reviewer, employee_id="FAC-TEST", department="Engineering")
        response = self.faculty.post("/api/v1/faculty/auth/login/", {"employee_id": "FAC-TEST", "password": "faculty-test-2026"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.faculty.credentials(HTTP_AUTHORIZATION="Bearer " + response.data["access"])

    def test_registration_approval_resume_application_and_revocation(self):
        login = "/api/auth/login"
        registration = self.student.post("/api/auth/register", self.account, format="json")
        self.assertEqual(registration.status_code, 201)
        self.assertNotIn("token", registration.data)
        self.assertEqual(self.student.post(login, self.account, format="json").status_code, 403)
        self.assertEqual(self.student.get("/api/profile").status_code, 401)
        queue = self.faculty.get("/api/v1/faculty/student-verifications/?status=PENDING")
        self.assertEqual(queue.status_code, 200)
        req = next(row for row in queue.data if row["email"] == self.account["email"])
        review = f"/api/v1/faculty/student-verifications/{req['id']}/review/"
        self.assertEqual(self.faculty.post(review, {"action": "APPROVE"}, format="json").status_code, 200)
        self.assertEqual(StudentVerificationRequest.objects.get(pk=req["id"]).reviewed_by, self.reviewer)
        self.assertEqual(self.student.post(login, {**self.account, "password": "incorrect"}, format="json").status_code, 400)
        signed_in = self.student.post(login, self.account, format="json")
        self.assertEqual(signed_in.status_code, 200)
        self.student.credentials(HTTP_AUTHORIZATION="Bearer " + signed_in.data["token"])
        self.assertEqual(self.student.get("/api/profile").data["email"], self.account["email"])
        self.assertIn(self.student.get("/api/admin/stats/").status_code, (401,403))
        document = Document()
        document.add_paragraph("I build web applications with JavaScript and C++.")
        stream = BytesIO()
        document.save(stream)
        upload = self.student.post("/api/resume/upload", {"file": SimpleUploadedFile("Python.docx", stream.getvalue())}, format="multipart")
        self.assertEqual(upload.status_code, 200)
        skills = upload.data["parsed_data"]["skill_names"]
        self.assertIn("JavaScript", skills)
        self.assertIn("C++", skills)
        self.assertTrue({"Java", "C", "Python"}.isdisjoint(skills))
        org = Organization.objects.create(name="Test partner", org_type="COMPANY")
        listing = Opportunity.objects.create(organization=org, title="Web developer", description="Build browser applications",
                    required_skills=["JavaScript"], opportunity_type="INTERNSHIP", work_mode="REMOTE", application_deadline=timezone.now(), status="APPROVED")
        applied = self.student.post("/api/applications", {"opportunity_id": str(listing.id)}, format="json")
        self.assertEqual(applied.status_code, 201)
        self.assertEqual(len(self.student.get("/api/applications").data), 1)
        self.assertGreater(self.student.get("/api/readiness").data["overall_score"], 0)
        setup = self.faculty.post(review.replace("review/", "password-setup/"))
        self.assertEqual(setup.status_code, 200)
        reset = {"email": self.account["email"], "new_password": "replacement-test-password", "token": setup.data["token"]}
        self.assertEqual(self.student.post("/api/reset-password/", reset, format="json").status_code, 200)
        self.assertEqual(self.student.post("/api/reset-password/", reset, format="json").status_code, 400)
        self.assertEqual(self.student.get("/api/profile").status_code, 403)
        signed_in = self.student.post(login, {**self.account, "password": reset["new_password"]}, format="json")
        self.assertEqual(signed_in.status_code, 200)
        self.student.credentials(HTTP_AUTHORIZATION="Bearer " + signed_in.data["token"])
        self.assertEqual(self.faculty.post(review, {"action": "REJECT", "reason": "Review updated"}, format="json").status_code, 200)
        self.assertEqual(self.student.get("/api/profile").status_code, 403)
        self.assertEqual(self.student.post(login, {**self.account, "password": reset["new_password"]}, format="json").status_code, 403)

    def test_profile_notifications_certificates_reports_and_bulk_import(self):
        from faculty_app.models import AuditLogEntry

        # Register and approve student
        self.assertEqual(self.student.post("/api/auth/register", self.account, format="json").status_code, 201)
        req = next(
            row for row in self.faculty.get("/api/v1/faculty/student-verifications/?status=PENDING").data
            if row["email"] == self.account["email"]
        )
        self.assertEqual(
            self.faculty.post(f"/api/v1/faculty/student-verifications/{req['id']}/review/", {"action": "APPROVE"}, format="json").status_code,
            200,
        )
        self.assertTrue(AuditLogEntry.objects.filter(target_id=req["id"], action="APPROVE").exists())

        signed_in = self.student.post("/api/auth/login", self.account, format="json")
        self.student.credentials(HTTP_AUTHORIZATION="Bearer " + signed_in.data["token"])

        # Profile PUT preserves multi-word names and online links
        updated = self.student.put(
            "/api/profile",
            {
                "name": "Aarav Kiran Mehta",
                "dept": "Computer Science & Engineering",
                "contact": "9999999999",
                "cgpa": "8.75",
                "program": "B.Tech",
                "admission_year": 2022,
                "passout_year": 2026,
                "linkedin": "https://linkedin.com/in/test",
                "github": "https://github.com/test",
                "bio": "ML Engineer",
            },
            format="json",
        )
        self.assertEqual(updated.status_code, 200)
        prof = self.student.get("/api/profile").data
        self.assertEqual(prof["name"], "Aarav Kiran Mehta")
        self.assertEqual(prof["linkedin"], "https://linkedin.com/in/test")
        self.assertEqual(prof["github"], "https://github.com/test")
        self.assertEqual(prof["bio"], "ML Engineer")
        self.assertIsNone(prof["resume"])

        # Create & verify organization via PATCH + verify
        org_res = self.faculty.post(
            "/api/v1/faculty/organizations/",
            {"name": "Acme Corp", "org_type": "COMPANY", "contact_name": "HR", "contact_email": "hr@acme.test"},
            format="json",
        )
        self.assertEqual(org_res.status_code, 201)
        org_id = org_res.data["id"]
        self.assertEqual(
            self.faculty.patch(f"/api/v1/faculty/organizations/{org_id}/", {"contact_name": "Lead HR"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            self.faculty.post(f"/api/v1/faculty/organizations/{org_id}/verify/", {"action": "VERIFY"}, format="json").data["verification_status"],
            "VERIFIED",
        )

        # Bulk CSV import opportunity
        csv_body = (
            "organization_id,title,opportunity_type,description,required_skills,work_mode,application_deadline,is_unpaid\n"
            f"{org_id},Data Intern,INTERNSHIP,Analyze datasets,Python|SQL,REMOTE,2028-01-01T12:00:00+00:00,true\n"
        )
        imp = self.faculty.post(
            "/api/v1/faculty/opportunities/bulk-import/",
            {"file": SimpleUploadedFile("opps.csv", csv_body.encode("utf-8"), content_type="text/csv")},
            format="multipart",
        )
        self.assertEqual(imp.status_code, 200)
        self.assertEqual(imp.data["created_count"], 1)
        opp_id = imp.data["created_ids"][0]
        self.assertEqual(
            self.faculty.post(f"/api/v1/faculty/opportunities/{opp_id}/approval/", {"action": "APPROVE"}, format="json").data["status"],
            "APPROVED",
        )

        # Student applies, notification persists, faculty dept filter matches TEXT vs INT student_id
        app_res = self.student.post("/api/applications", {"opportunity_id": opp_id}, format="json")
        self.assertEqual(app_res.status_code, 201)
        notifs = self.student.get("/api/notifications").data
        self.assertEqual(len(notifs), 1)
        self.assertFalse(notifs[0]["read"])
        marked = self.student.post(f"/api/notifications/{notifs[0]['id']}/read")
        self.assertTrue(marked.data[0]["read"])
        filtered = self.faculty.get("/api/applications?department=Computer%20Science")
        self.assertEqual(len(filtered.data), 1)

        # Skill gap counts reflect real student skill matrix
        gaps_before = self.faculty.get("/api/v1/faculty/reports/skill-gaps/").data
        self.assertEqual(dict(zip(gaps_before["skills"], gaps_before["gap_counts"]))["Python"], 1)
        self.student.post("/api/skills", {"skill_name": "Python"}, format="json")
        gaps_after = self.faculty.get("/api/v1/faculty/reports/skill-gaps/").data
        self.assertEqual(dict(zip(gaps_after["skills"], gaps_after["gap_counts"]))["Python"], 0)
        self.assertEqual(dict(zip(gaps_after["skills"], gaps_after["gap_counts"]))["SQL"], 1)

        # Faculty creates certificate with multipart file using roll_number -> student sees it via UUID resolution
        cert_file = SimpleUploadedFile("cert.pdf", b"%PDF-1.4\n%Demo\n", content_type="application/pdf")
        cert_res = self.faculty.post(
            "/api/v1/faculty/certificates/",
            {"student_id": self.account["roll_no"], "organization": org_id, "file": cert_file, "verification_status": "VERIFIED"},
            format="multipart",
        )
        self.assertEqual(cert_res.status_code, 201)
        self.assertIn("/media/certificates/", cert_res.data["file_url"])
        my_certs = self.student.get("/api/certificates/my").data
        self.assertEqual(len(my_certs), 1)
        self.assertEqual(my_certs[0]["organization"], "Acme Corp")
        self.assertTrue(my_certs[0]["file"].endswith("cert.pdf"))
        self.assertEqual(
            self.faculty.delete(f"/api/v1/faculty/certificates/{cert_res.data['id']}/").status_code,
            204,
        )

    def test_storage_supabase_mock_and_seed_demo_non_admin(self):
        import os
        from io import StringIO

        # 1. Supabase upload, signed URL resolution, and delete via REST helper
        env = {
            "SUPABASE_URL": "https://demo-project.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
            "SUPABASE_STORAGE_BUCKET": "saiotaf-files",
            "SUPABASE_STORAGE_PUBLIC": "false",
        }
        calls = []

        def fake_request(method, endpoint, key, data=None, content_type="application/json", extra_headers=None):
            calls.append((method, endpoint))
            if "/sign/" in endpoint:
                return b'{"signedURL":"/object/sign/saiotaf-files/resumes/RES_1_cv.pdf?token=abc"}'
            return b"{}"

        with patch.dict(os.environ, env, clear=False), patch.object(storage, "_supabase_request", side_effect=fake_request):
            ref = storage.save_uploaded_file(SimpleUploadedFile("cv.pdf", b"%PDF-1.4"), "resumes", "RES_1", "application/pdf")
            self.assertEqual(ref, "supabase://resumes/RES_1_cv.pdf")
            signed = storage.resolve_file_url(ref)
            self.assertEqual(
                signed,
                "https://demo-project.supabase.co/storage/v1/object/sign/saiotaf-files/resumes/RES_1_cv.pdf?token=abc",
            )
            storage.delete_stored_file(ref)
        self.assertEqual([c[0] for c in calls], ["POST", "POST", "DELETE"])

        # 2. seed_demo_data must NOT create staff/superuser admin accounts by default
        with patch.dict(os.environ, {"SEED_DEMO_ADMIN": "false"}, clear=False):
            call_command("seed_demo_data", stdout=StringIO())
        User = get_user_model()
        self.assertFalse(User.objects.filter(username="admin.demo@saiotaf.demo").exists())
        fac_roles = set(Faculty.objects.filter(employee_id__startswith="FAC-DEMO-").values_list("role", flat=True))
        self.assertEqual(fac_roles, {Faculty.Role.MODERATOR})
        self.assertFalse(User.objects.filter(faculty_profile__employee_id__startswith="FAC-DEMO-", is_staff=True).exists())

    def test_semantic_fallbacks_when_local_model_unavailable(self):
        from api import semantic

        sample_opps = [
            {
                "id": "1",
                "title": "Django React Developer",
                "required_skills": ["Python", "Django", "React"],
                "description": "Build web apps with Python and React.",
                "match_score": 100,
                "explanation": "Matched 3 of 3.",
            },
            {
                "id": "2",
                "title": "Embedded Firmware",
                "required_skills": ["C", "RTOS"],
                "description": "Microcontroller firmware.",
                "match_score": 0,
                "explanation": "Matched 0 of 2.",
            },
        ]

        # 1. Quantized ONNX SBERT primary engine (without PyTorch)
        opps_onnx = [dict(o) for o in sample_opps]
        semantic.rank_opportunities("Python Django React web developer", opps_onnx)
        self.assertGreater(opps_onnx[0]["semantic_score"], opps_onnx[1]["semantic_score"])
        self.assertIn("ONNX", opps_onnx[0]["model_source"])

        # 2. Lightweight TF-IDF fallback when both ONNX and PyTorch are unavailable and no HF token is set
        opps_tfidf = [dict(o) for o in sample_opps]
        with patch.object(semantic, "get_onnx_encoder", side_effect=ImportError("no ort")), patch.object(semantic, "get_encoder", side_effect=ImportError("no torch")), patch.dict("os.environ", {"HF_API_TOKEN": "", "HUGGINGFACEHUB_API_TOKEN": ""}):
            semantic.rank_opportunities("Python Django React web developer", opps_tfidf)
        self.assertGreater(opps_tfidf[0]["semantic_score"], opps_tfidf[1]["semantic_score"])
        self.assertIn("TF-IDF", opps_tfidf[0]["model_source"])

        # 3. HF Inference API fallback when HF_API_TOKEN is set
        opps_hf = [dict(o) for o in sample_opps]
        with patch.object(semantic, "get_onnx_encoder", side_effect=ImportError("no ort")), patch.object(semantic, "get_encoder", side_effect=ImportError("no torch")), patch.object(semantic, "_hf_inference_similarities", return_value=[0.91, 0.12]):
            semantic.rank_opportunities("Python Django React", opps_hf)
        self.assertEqual(opps_hf[0]["semantic_score"], 91)
        self.assertEqual(opps_hf[1]["semantic_score"], 12)
        self.assertIn("HF API", opps_hf[0]["model_source"])

    def test_admin_auth_revocation_prefixes_and_overrides(self):
        import os
        with patch.dict(os.environ, {"ADMIN_SECRET_KEY": "test-admin-secret-value"}):
            admin_client = APIClient()
            reg = admin_client.post(
                "/api/admin/auth/register/",
                {
                    "full_name": "Test Admin",
                    "email": "admin.test@example.com",
                    "password": "StrongPassword!99",
                    "secret_key": "test-admin-secret-value",
                },
                format="json",
            )
            self.assertEqual(reg.status_code, 201)
            admin_client.credentials(HTTP_AUTHORIZATION="Bearer " + reg.data["token"])
            self.assertEqual(admin_client.get("/api/admin/stats/").status_code, 200)

            # Ambiguous bare numeric ID rejected
            self.assertEqual(admin_client.patch("/api/admin/users/1/action/", {"action": "suspend"}, format="json").status_code, 400)
            self.assertEqual(admin_client.delete("/api/admin/users/1/").status_code, 400)

            # Unsupported reset_password rejected honestly
            self.assertEqual(admin_client.patch("/api/admin/users/STU-1/action/", {"action": "reset_password"}, format="json").status_code, 400)

            # Override rejects unknown ID and short ID with 404/400 instead of fake 200
            self.assertEqual(admin_client.post("/api/admin/overrides/", {"override_id": "ORG-ab"}, format="json").status_code, 400)
            self.assertEqual(admin_client.post("/api/admin/overrides/", {"override_id": "ORG-00000000"}, format="json").status_code, 404)

            # Student override remains blocked
            self.student.post("/api/auth/register", self.account, format="json")
            svr = StudentVerificationRequest.objects.get(email=self.account["email"])
            self.assertEqual(admin_client.post("/api/admin/overrides/", {"override_id": f"SVR-{svr.id}"}, format="json").status_code, 403)

            # Admin password reset revokes old admin token
            reset = admin_client.post(
                "/api/admin/auth/reset-password/",
                {
                    "email": "admin.test@example.com",
                    "secret_key": "test-admin-secret-value",
                    "new_password": "AnotherStrongPassword!88",
                },
                format="json",
            )
            self.assertEqual(reset.status_code, 200)
            self.assertIn(admin_client.get("/api/admin/stats/").status_code, (401, 403))

