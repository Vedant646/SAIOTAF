"""
Idempotent management command that seeds purely fictional demo accounts and
sample data for portfolio demos, local evaluation, and recruiter walkthroughs.

Never deletes or modifies existing accounts. Safe to run repeatedly.
"""

from datetime import timedelta
import json
import os
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.utils import timezone

from api.models import (
    Application,
    Notification,
    Resume,
    Skill,
    StudentProfile,
    StudentUser,
)
from faculty_app.models import (
    Certificate,
    Faculty,
    Opportunity,
    Organization,
    StudentVerificationRequest,
)


class Command(BaseCommand):
    help = "Seed fictional, non-personal demo accounts and sample data for SAIOTAF."

    def handle(self, *args, **options):
        User = get_user_model()
        now = timezone.now()

        student_pw = os.getenv("DEMO_STUDENT_PASSWORD", "DemoStudent!2026")
        faculty_pw = os.getenv("DEMO_FACULTY_PASSWORD", "DemoFaculty!2026")
        seed_admin = os.getenv("SEED_DEMO_ADMIN", "false").strip().lower() == "true"
        admin_pw = os.getenv("DEMO_ADMIN_PASSWORD", "DemoAdmin!2026")

        # 1. Admin demo account is DISABLED by default so public/recruiter demos
        # never expose an account with staff or administrative privileges.
        if seed_admin:
            admin_user, created = User.objects.get_or_create(
                username="admin.demo@saiotaf.demo",
                defaults={
                    "email": "admin.demo@saiotaf.demo",
                    "first_name": "Demo",
                    "last_name": "Admin",
                    "is_staff": True,
                    "is_superuser": False,
                    "is_active": True,
                },
            )
            if created:
                admin_user.set_password(admin_pw)
                admin_user.save(update_fields=["password"])

        # 2. Faculty Demo Accounts (non-admin MODERATOR role; no is_staff / is_superuser)
        faculty_specs = [
            ("faculty.demo", "faculty.demo@raisoni.net", "Dr. Kavita", "Rao", "FAC-DEMO-01", "Computer Science & Engineering", Faculty.Role.MODERATOR),
            ("tpo.demo", "tpo.demo@raisoni.net", "Prof. Rajesh", "Nair", "FAC-DEMO-02", "Information Technology", Faculty.Role.MODERATOR),
        ]
        faculty_objs = []
        for username, email, first_name, last_name, emp_id, dept, role in faculty_specs:
            user, u_created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email,
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_staff": False,
                    "is_superuser": False,
                    "is_active": True,
                },
            )
            if u_created:
                user.set_password(faculty_pw)
                user.save(update_fields=["password"])
            fac, f_created = Faculty.objects.get_or_create(
                user=user,
                defaults={
                    "employee_id": emp_id,
                    "department": dept,
                    "role": role,
                    "is_active": True,
                    "mfa_enabled": False,
                },
            )
            if not f_created and fac.role != Faculty.Role.MODERATOR:
                fac.role = Faculty.Role.MODERATOR
                fac.save(update_fields=["role"])
            faculty_objs.append(fac)
        primary_faculty = faculty_objs[0]

        # 3. Fictional Partner Organizations
        org_specs = [
            {
                "name": "NovaTech Labs",
                "org_type": Organization.OrgType.COMPANY,
                "website": "https://novatech-labs.example",
                "contact_name": "Ananya Verma",
                "contact_email": "campus@novatech-labs.example",
                "contact_phone": "+91 00000 10001",
                "verification_status": Organization.VerificationStatus.VERIFIED,
                "notes": "Fictional demo partner for software and AI internships.",
            },
            {
                "name": "Vertex Cloud Systems",
                "org_type": Organization.OrgType.COMPANY,
                "website": "https://vertex-cloud.example",
                "contact_name": "Vikram Deshpande",
                "contact_email": "talent@vertex-cloud.example",
                "contact_phone": "+91 00000 10002",
                "verification_status": Organization.VerificationStatus.VERIFIED,
                "notes": "Fictional demo partner for cloud and frontend internships.",
            },
            {
                "name": "CivicPulse Foundation",
                "org_type": Organization.OrgType.NGO,
                "website": "https://civicpulse.example",
                "contact_name": "Neha Iyer",
                "contact_email": "fellowships@civicpulse.example",
                "contact_phone": "+91 00000 10003",
                "verification_status": Organization.VerificationStatus.PENDING,
                "notes": "Fictional NGO awaiting verification in the admin/faculty queue.",
            },
        ]
        orgs = {}
        for spec in org_specs:
            org, _ = Organization.objects.get_or_create(
                name=spec["name"],
                defaults={
                    **spec,
                    "verified_by": primary_faculty if spec["verification_status"] == Organization.VerificationStatus.VERIFIED else None,
                    "verified_at": now if spec["verification_status"] == Organization.VerificationStatus.VERIFIED else None,
                },
            )
            orgs[spec["name"]] = org

        # 4. Fictional Opportunities (4 approved + 1 pending approval)
        opp_specs = [
            {
                "org": "NovaTech Labs",
                "title": "AI & Machine Learning Intern",
                "opportunity_type": Opportunity.OpportunityType.INTERNSHIP,
                "description": "Build and evaluate semantic matching models, Python data pipelines, and REST APIs for talent analytics.",
                "required_skills": ["Python", "Machine Learning", "SQL", "Data Science"],
                "compensation_amount": 25000,
                "is_unpaid": False,
                "work_mode": Opportunity.WorkMode.HYBRID,
                "location": "Pune / Remote",
                "duration_weeks": 16,
                "deadline_days": 60,
                "positions_available": 3,
                "status": Opportunity.Status.APPROVED,
            },
            {
                "org": "NovaTech Labs",
                "title": "Full-Stack React & Django Intern",
                "opportunity_type": Opportunity.OpportunityType.INTERNSHIP,
                "description": "Develop responsive React dashboards and Django REST endpoints backed by relational databases.",
                "required_skills": ["JavaScript", "React", "Python", "Django", "SQL"],
                "compensation_amount": 22000,
                "is_unpaid": False,
                "work_mode": Opportunity.WorkMode.REMOTE,
                "location": "Remote",
                "duration_weeks": 12,
                "deadline_days": 45,
                "positions_available": 4,
                "status": Opportunity.Status.APPROVED,
            },
            {
                "org": "Vertex Cloud Systems",
                "title": "Cloud & DevOps Intern",
                "opportunity_type": Opportunity.OpportunityType.INTERNSHIP,
                "description": "Containerize web services with Docker, automate deployments on Linux/AWS, and maintain Git CI pipelines.",
                "required_skills": ["Docker", "AWS", "Linux", "Git"],
                "compensation_amount": 28000,
                "is_unpaid": False,
                "work_mode": Opportunity.WorkMode.HYBRID,
                "location": "Bengaluru / Remote",
                "duration_weeks": 20,
                "deadline_days": 75,
                "positions_available": 2,
                "status": Opportunity.Status.APPROVED,
            },
            {
                "org": "Vertex Cloud Systems",
                "title": "Frontend Web Developer Intern",
                "opportunity_type": Opportunity.OpportunityType.INTERNSHIP,
                "description": "Craft accessible, responsive UI components with React, TypeScript, HTML, and modern CSS.",
                "required_skills": ["TypeScript", "React", "HTML", "CSS"],
                "compensation_amount": 18000,
                "is_unpaid": False,
                "work_mode": Opportunity.WorkMode.REMOTE,
                "location": "Remote",
                "duration_weeks": 12,
                "deadline_days": 50,
                "positions_available": 2,
                "status": Opportunity.Status.APPROVED,
            },
            {
                "org": "CivicPulse Foundation",
                "title": "Community Data Analytics Fellow",
                "opportunity_type": Opportunity.OpportunityType.NGO,
                "description": "Support civic education programs by analyzing public datasets with Python and SQL dashboards.",
                "required_skills": ["Python", "SQL", "Data Science"],
                "compensation_amount": None,
                "is_unpaid": True,
                "work_mode": Opportunity.WorkMode.REMOTE,
                "location": "Remote",
                "duration_weeks": 8,
                "deadline_days": 90,
                "positions_available": 5,
                "status": Opportunity.Status.PENDING_APPROVAL,
            },
        ]
        opps = {}
        for spec in opp_specs:
            opp, _ = Opportunity.objects.get_or_create(
                title=spec["title"],
                organization=orgs[spec["org"]],
                defaults={
                    "opportunity_type": spec["opportunity_type"],
                    "description": spec["description"],
                    "required_skills": spec["required_skills"],
                    "compensation_amount": spec["compensation_amount"],
                    "is_unpaid": spec["is_unpaid"],
                    "work_mode": spec["work_mode"],
                    "location": spec["location"],
                    "duration_weeks": spec["duration_weeks"],
                    "application_deadline": now + timedelta(days=spec["deadline_days"]),
                    "positions_available": spec["positions_available"],
                    "status": spec["status"],
                    "posted_by": primary_faculty,
                    "approved_by": primary_faculty if spec["status"] == Opportunity.Status.APPROVED else None,
                    "approved_at": now if spec["status"] == Opportunity.Status.APPROVED else None,
                },
            )
            opps[spec["title"]] = opp

        # 5. Fictional Student Demo Accounts (raw SQL tables + Django verification queue)
        student_specs = [
            {
                "email": "student.demo@raisoni.net",
                "first_name": "Aarav",
                "last_name": "Mehta",
                "roll_no": "DEMO-CS01",
                "department": "Computer Science & Engineering",
                "year_of_study": 4,
                "program": "B.Tech",
                "admission_year": 2022,
                "passout_year": 2026,
                "cgpa": 8.75,
                "phone": "+91 00000 20001",
                "linkedin": "https://linkedin.com/in/aarav-mehta-demo",
                "github": "https://github.com/aarav-mehta-demo",
                "bio": "Final-year CS student focused on Python, Django REST APIs, React dashboards, and applied NLP.",
                "verification_status": "APPROVED",
                "resume_skills": [
                    ("Python", "Programming"),
                    ("JavaScript", "Programming"),
                    ("React", "Web Dev"),
                    ("Django", "Web Dev"),
                    ("SQL", "Database"),
                    ("Machine Learning", "AI/ML"),
                ],
                "manual_skills": [("Git", "DevOps")],
            },
            {
                "email": "meera.demo@raisoni.net",
                "first_name": "Meera",
                "last_name": "Kulkarni",
                "roll_no": "DEMO-IT02",
                "department": "Information Technology",
                "year_of_study": 3,
                "program": "B.Tech",
                "admission_year": 2023,
                "passout_year": 2027,
                "cgpa": 8.40,
                "phone": "+91 00000 20002",
                "linkedin": "https://linkedin.com/in/meera-kulkarni-demo",
                "github": "https://github.com/meera-kulkarni-demo",
                "bio": "IT undergraduate passionate about frontend engineering, React, TypeScript, and containerized cloud deployments.",
                "verification_status": "APPROVED",
                "resume_skills": [
                    ("TypeScript", "Programming"),
                    ("React", "Web Dev"),
                    ("HTML", "Web Dev"),
                    ("CSS", "Web Dev"),
                ],
                "manual_skills": [("Docker", "DevOps")],
            },
            {
                "email": "rohan.demo@raisoni.net",
                "first_name": "Rohan",
                "last_name": "Joshi",
                "roll_no": "DEMO-EC03",
                "department": "Electronics & Telecommunication",
                "year_of_study": 3,
                "program": "B.Tech",
                "admission_year": 2023,
                "passout_year": 2027,
                "cgpa": 7.95,
                "phone": "+91 00000 20003",
                "linkedin": "",
                "github": "",
                "bio": "Exploring embedded systems, Linux automation, and Python scripting.",
                "verification_status": "PENDING",
                "resume_skills": [],
                "manual_skills": [("Python", "Programming"), ("Linux", "DevOps")],
            },
        ]

        student_ids = {}
        student_uuids = {}
        for spec in student_specs:
            stu_user, stu_created = StudentUser.objects.get_or_create(
                email=spec["email"],
                defaults={
                    "password_hash": make_password(student_pw),
                    "role": "Student",
                    "is_active": 1,
                    "is_verified": int(spec["verification_status"] == "APPROVED"),
                },
            )
            uid = stu_user.user_id
            student_ids[spec["email"]] = uid

            resume_id = None
            if spec["resume_skills"]:
                resume_id = f"RES_DEMO_{uid}"
                skill_objs = [
                    {"skill_id": f"SK-DEMO-{uid}-{i}", "skill_name": s, "category": c}
                    for i, (s, c) in enumerate(spec["resume_skills"], start=1)
                ]
                parsed_payload = {
                    "skills": skill_objs,
                    "skill_names": [s for s, _ in spec["resume_skills"]],
                    "summary": spec["bio"],
                    "experience": [],
                    "education": f"{spec['program']} {spec['department']} ({spec['passout_year']})",
                }
                Resume.objects.get_or_create(
                    resume_id=resume_id,
                    defaults={
                        "filename": f"{spec['first_name']}_{spec['last_name']}_Demo_Resume.pdf",
                        "file_size": "0.2 MB",
                        "upload_date": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "version": 1,
                        "status": "Parsed",
                        "parsed_data": json.dumps(parsed_payload),
                        "file_url": "",
                    },
                )

            StudentProfile.objects.get_or_create(
                student_id=uid,
                defaults={
                    "roll_number": spec["roll_no"],
                    "first_name": spec["first_name"],
                    "last_name": spec["last_name"],
                    "department": spec["department"],
                    "graduation_year": spec["passout_year"],
                    "cgpa": spec["cgpa"],
                    "preferred_opportunity_type": "Both",
                    "verification_status": spec["verification_status"].title(),
                    "active_resume_id": resume_id,
                    "placement_readiness_score": 0.0,
                    "phone_number": spec["phone"],
                    "linkedin": spec["linkedin"],
                    "github": spec["github"],
                    "bio": spec["bio"],
                    "admission_year": spec["admission_year"],
                    "passout_year": spec["passout_year"],
                    "program": spec["program"],
                },
            )

            for i, (s_name, cat) in enumerate(spec["manual_skills"], start=1):
                skill_id = f"SK-MAN-DEMO-{uid}-{i}"
                Skill.objects.get_or_create(
                    skill_id=skill_id,
                    defaults={
                        "skill_name": s_name,
                        "category": cat,
                        "source": "manual",
                        "student_id": uid,
                    },
                )

            svr, _ = StudentVerificationRequest.objects.get_or_create(
                email=spec["email"],
                defaults={
                    "student_id": uuid.uuid4(),
                    "full_name": f"{spec['first_name']} {spec['last_name']}",
                    "roll_number": spec["roll_no"],
                    "department": spec["department"],
                    "year_of_study": spec["year_of_study"],
                    "status": spec["verification_status"],
                    "reviewed_by": primary_faculty if spec["verification_status"] == "APPROVED" else None,
                    "reviewed_at": now if spec["verification_status"] == "APPROVED" else None,
                },
            )
            student_uuids[spec["email"]] = svr.student_id

        # 6. Fictional Applications & Notifications
        app_specs = [
            ("APP-DEMO-001", "student.demo@raisoni.net", "Aarav Mehta", "AI & Machine Learning Intern", "Shortlisted", "Shortlisted for technical discussion."),
            ("APP-DEMO-002", "student.demo@raisoni.net", "Aarav Mehta", "Full-Stack React & Django Intern", "Under Review", "Application is currently under faculty review."),
            ("APP-DEMO-003", "meera.demo@raisoni.net", "Meera Kulkarni", "Frontend Web Developer Intern", "Applied", "Application submitted via Student Portal."),
        ]
        today_str = now.strftime("%Y-%m-%d")
        now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        for app_id, email, name, opp_title, app_status, notes in app_specs:
            opp = opps[opp_title]
            Application.objects.get_or_create(
                application_id=app_id,
                defaults={
                    "student_id": str(student_ids[email]),
                    "student_name": name,
                    "student_email": email,
                    "opportunity_id": str(opp.id),
                    "opportunity_title": opp.title,
                    "organization": opp.organization.name,
                    "applied_date": today_str,
                    "status": app_status,
                    "last_updated": now_iso,
                    "notes": notes,
                },
            )

        notif_specs = [
            ("notif-demo-1", "student.demo@raisoni.net", "Application Shortlisted", "Your application for AI & Machine Learning Intern at NovaTech Labs was shortlisted.", "status_update"),
            ("notif-demo-2", "student.demo@raisoni.net", "Applied: Full-Stack React & Django Intern", "Successfully applied for Full-Stack React & Django Intern at NovaTech Labs.", "application"),
            ("notif-demo-3", "meera.demo@raisoni.net", "Applied: Frontend Web Developer Intern", "Successfully applied for Frontend Web Developer Intern at Vertex Cloud Systems.", "application"),
        ]
        for nid, email, title, message, ntype in notif_specs:
            Notification.objects.get_or_create(
                id=nid,
                defaults={
                    "student_email": email,
                    "title": title,
                    "message": message,
                    "timestamp": now_iso,
                    "read": 0,
                    "type": ntype,
                },
            )

        # 7. Fictional Verified Certificate for Aarav Demo
        Certificate.objects.get_or_create(
            student_id=student_uuids["student.demo@raisoni.net"],
            organization=orgs["NovaTech Labs"],
            file_url="NovaTech_FullStack_Internship_Demo.pdf",
            defaults={
                "issue_date": now.date() - timedelta(days=30),
                "verification_status": Certificate.VerificationStatus.VERIFIED,
                "verified_by": primary_faculty,
                "verified_at": now,
            },
        )

        self.stdout.write(self.style.SUCCESS("Fictional SAIOTAF demo data seeded successfully."))
        self.stdout.write(f"  Student (Approved): student.demo@raisoni.net / {student_pw}")
        self.stdout.write(f"  Student (Approved): meera.demo@raisoni.net / {student_pw}")
        self.stdout.write(f"  Student (Pending):  rohan.demo@raisoni.net / {student_pw}")
        self.stdout.write(f"  Faculty (Moderator): FAC-DEMO-01 / {faculty_pw}")
        self.stdout.write(f"  Faculty (Moderator): FAC-DEMO-02 / {faculty_pw}")
        if seed_admin:
            self.stdout.write(f"  Admin (local-only): admin.demo@saiotaf.demo / {admin_pw} (+ ADMIN_SECRET_KEY from .env)")
        else:
            self.stdout.write("  Admin demo account: skipped (SEED_DEMO_ADMIN is not enabled).")
