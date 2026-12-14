import os
import json
import time
import random
import jwt
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from .access import portal_access
from api.models import (
    Application,
    LegacyProfile,
    Notification,
    Resume,
    Skill,
    StudentProfile,
    StudentUser,
)
from api.services import auth_service, nlp_recommendation_engine, readiness_service
from api.storage import delete_stored_file, resolve_file_url, save_uploaded_file

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core import signing
from django.db import transaction, IntegrityError
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from django.utils.crypto import salted_hmac, constant_time_compare
import uuid

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"

def create_token(email: str, user_id: int, password_hash: str) -> str:
    payload = {
        "sub": email,
        "user_id": user_id,
        "credential": salted_hmac("student-session", password_hash).hexdigest(),
        "role": "Student",
        "exp": int(time.time()) + 86400 * 7
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

DYNAMIC_SKILLS = []

def get_student_email_from_request(request):
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        token = auth_header.split(' ')[1]
        try:
            decoded = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            return decoded.get('sub') if decoded.get('role') == 'Student' else None
        except Exception:
            pass
    return None

def get_student_skills(email, conn=None):
    student_skills = []
    seen = set()

    if not email:
        return student_skills

    user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
    if not user:
        return student_skills

    student_id = user.user_id
    prof = StudentProfile.objects.filter(student_id=student_id).only("active_resume_id").first()
    active_resume_id = prof.active_resume_id if prof else None

    # 1. Extracted skills from student's active resume
    if active_resume_id:
        res_obj = Resume.objects.filter(resume_id=active_resume_id).only("parsed_data").first()
        if res_obj and res_obj.parsed_data:
            try:
                pd = json.loads(res_obj.parsed_data) if isinstance(res_obj.parsed_data, str) else res_obj.parsed_data
                skills_list = pd.get("skills", [])
                for s in skills_list:
                    if isinstance(s, dict):
                        s_name = (s.get("skill_name") or "").strip()
                        if s_name and s_name.lower() not in seen:
                            seen.add(s_name.lower())
                            student_skills.append({
                                "skill_id": s.get("skill_id", f"SK-{random.randint(1000, 9999)}"),
                                "skill_name": s_name,
                                "category": s.get("category", "Technical"),
                                "proficiency_level": s.get("proficiency_level", "Intermediate"),
                                "verification_status": s.get("verification_status", "Extracted"),
                                "source": "parsed"
                            })
                    elif isinstance(s, str):
                        s_name = s.strip()
                        if s_name and s_name.lower() not in seen:
                            seen.add(s_name.lower())
                            student_skills.append({
                                "skill_id": f"SK-{random.randint(1000, 9999)}",
                                "skill_name": s_name,
                                "category": "Technical",
                                "proficiency_level": "Intermediate",
                                "verification_status": "Extracted",
                                "source": "parsed"
                            })
            except Exception as ex:
                print(f"Error parsing resume skills: {ex}")

    # 2. Manual skills explicitly added by this student
    for mr in Skill.objects.filter(student_id=student_id).values("skill_id", "skill_name", "category", "source"):
        s_name = (mr.get("skill_name") or "").strip()
        if s_name and s_name.lower() not in seen:
            seen.add(s_name.lower())
            student_skills.append({
                "skill_id": mr.get("skill_id"),
                "skill_name": s_name,
                "category": mr.get("category", "Manual Tag"),
                "source": "manual"
            })

    return student_skills

@api_view(['POST'])
def reset_password(request):
    email = str(request.data.get("email", "")).strip().lower()
    reset_token = request.data.get("token")
    password = request.data.get("new_password")
    user = StudentUser.objects.filter(email__iexact=email, role="Student", is_active=1).first()
    fingerprint = salted_hmac("student-reset-state", user.password_hash).hexdigest() if user else ""
    try:
        uid, state = signing.loads(reset_token or "", salt="student-reset", max_age=900)
    except signing.BadSignature:
        return Response({"detail": "Invalid or expired recovery token."}, status=400)
    if not user or uid != user.user_id or not constant_time_compare(state, fingerprint):
        return Response({"detail": "Invalid or expired recovery token."}, status=400)
    if not isinstance(password, str) or len(password) < 8:
        return Response({"detail": "Use a password of at least eight characters."}, status=400)
    updated = StudentUser.objects.filter(user_id=uid, password_hash=user.password_hash).update(
        password_hash=make_password(password)
    )
    return Response({"status": "success"}) if updated else Response({"detail": "Recovery token already used."}, status=400)

# --- Auth ---
@api_view(['POST'])
def login(request):
    email = str(request.data.get('email', '')).strip().lower()
    password = request.data.get('password', '')

    try:
        res = auth_service.authenticate_or_register(email, password)
        return Response(res)
    except PermissionDenied:
        raise
    except ValueError as val_err:
        return Response({"detail": str(val_err)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return Response({"detail": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(['POST'])
def register(request):
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError
    from faculty_app.models import StudentVerificationRequest

    email = str(request.data.get("email", "")).strip().lower()
    name = str(request.data.get("name") or request.data.get("full_name") or "").strip()
    roll = str(request.data.get("enrollment_no") or request.data.get("roll_no") or request.data.get("student_id") or "").strip()
    department = str(request.data.get("department") or request.data.get("dept") or "Computer Science & Engineering").strip()
    password = request.data.get("password")
    try:
        validate_email(email)
    except ValidationError:
        return Response({"detail": "Enter your institutional email address."}, status=400)
    if not email.endswith("@raisoni.net"):
        return Response({"detail": "Use your @raisoni.net college email."}, status=400)
    if not name or not roll or len(name) > 150 or len(roll) > 32 or len(department) > 100:
        return Response({"detail": "Enter your name, department and college roll number."}, status=400)
    if not isinstance(password, str) or not 8 <= len(password) <= 256:
        return Response({"detail": "Use a password between 8 and 256 characters."}, status=400)
    first, _, last = name.partition(" ")
    try:
        with transaction.atomic():
            if StudentUser.objects.filter(email__iexact=email).exists():
                return Response({"detail": "This email is already registered."}, status=409)
            user = StudentUser.objects.create(
                email=email,
                password_hash=make_password(password),
                role="Student",
                is_active=1,
                is_verified=0,
            )
            StudentProfile.objects.create(
                student_id=user.user_id,
                roll_number=roll,
                first_name=first,
                last_name=last,
                department=department,
                verification_status="Pending",
                preferred_opportunity_type="Both",
            )
            StudentVerificationRequest.objects.create(
                student_id=uuid.uuid4(),
                full_name=name,
                roll_number=roll,
                department=department,
                year_of_study=1,
                email=email,
                status="PENDING",
            )
    except IntegrityError:
        return Response({"detail": "Registration could not be saved. Check your details."}, status=409)
    return Response({"verification_status": "PENDING", "message": "Registration received. You can sign in after faculty approves your request."}, status=201)


def _create_notification(student_email, title, message, notif_type="info"):
    if not student_email:
        return None
    notif = {
        "id": f"notif-{uuid.uuid4().hex}",
        "title": title,
        "message": message,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "read": False,
        "type": notif_type,
    }
    try:
        Notification.objects.create(
            id=notif["id"],
            student_email=student_email.strip().lower(),
            title=title,
            message=message,
            timestamp=notif["timestamp"],
            read=0,
            type=notif_type,
        )
    except Exception as exc:
        print(f"Warning: could not persist notification: {exc}")
    return notif


def _list_notifications(student_email):
    if not student_email:
        return []
    try:
        rows = (
            Notification.objects
            .filter(student_email__iexact=student_email.strip().lower())
            .order_by("-timestamp")[:50]
        )
        return [
            {
                "id": r.id,
                "title": r.title,
                "message": r.message,
                "timestamp": r.timestamp,
                "read": bool(r.read),
                "type": r.type or "info",
            }
            for r in rows
        ]
    except Exception as exc:
        print(f"Warning: could not read notifications: {exc}")
        return []


def _parse_optional_year(value):
    if value is None or str(value).strip() == "":
        return None
    year = int(str(value).strip())
    if not 1990 <= year <= 2100:
        raise ValueError("Year must be between 1990 and 2100.")
    return year


# --- Profile ---
@api_view(['GET', 'PUT'])
@portal_access("student")
def profile(request):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

    user = StudentUser.objects.filter(email__iexact=email.strip().lower()).only("user_id", "email").first()

    if request.method == 'GET':
        if not user:
            return Response({})
        sp = StudentProfile.objects.filter(student_id=user.user_id).first()
        if not sp:
            return Response({})

        active_res = None
        if sp.active_resume_id:
            res_obj = Resume.objects.filter(resume_id=sp.active_resume_id).only("resume_id", "filename", "file_size", "status").first()
            if res_obj:
                active_res = {
                    "resume_id": res_obj.resume_id,
                    "filename": res_obj.filename or "",
                    "file_size": res_obj.file_size or "",
                    "status": res_obj.status or "Parsed",
                }

        full_name = f"{sp.first_name or ''} {sp.last_name or ''}".strip()
        required = [sp.first_name, sp.last_name, sp.department, sp.phone_number]
        filled = sum(1 for f in required if f)
        completion_pct = int((filled / len(required)) * 100) if filled > 0 else 25

        is_verified = (sp.verification_status == "Approved")
        try:
            from faculty_app.models import StudentVerificationRequest
            ver = StudentVerificationRequest.objects.filter(email__iexact=user.email).order_by("-created_at", "-pk").first()
            if ver and ver.reviewed_by_id:
                is_verified = ver.status == "APPROVED"
        except Exception:
            pass

        return Response({
            "student_id": f"STU{sp.student_id}",
            "name": full_name,
            "email": user.email,
            "roll_no": sp.roll_number or "",
            "enrollment_no": sp.roll_number or "",
            "dept": sp.department or "",
            "year": str(sp.graduation_year) if sp.graduation_year else "",
            "cgpa": f"{float(sp.cgpa):.2f}" if sp.cgpa is not None and float(sp.cgpa) > 0 else "NA",
            "contact": sp.phone_number or "",
            "linkedin": sp.linkedin or "",
            "github": sp.github or "",
            "bio": sp.bio or "",
            "program": sp.program or "",
            "admission_year": sp.admission_year or "",
            "passout_year": sp.passout_year or sp.graduation_year or "",
            "profile_completion_pct": completion_pct,
            "verified_by_faculty": is_verified,
            "verification_status": "Approved" if is_verified else "Pending",
            "consent_resume_sharing": True,
            "resume": active_res,
        })

    elif request.method == 'PUT':
        put_email = email.strip().lower()
        if not user:
            return Response({"detail": "Profile not found"}, status=status.HTTP_404_NOT_FOUND)
        sp = StudentProfile.objects.filter(student_id=user.user_id).first()
        if not sp:
            return Response({"detail": "Profile not found"}, status=status.HTTP_404_NOT_FOUND)

        updates = request.data
        name = str(updates.get("name", "")).strip()
        f_name, _, l_name = name.partition(" ")

        # Safely parse CGPA - if student enters "na", "NA", "N/A", "", or non-numeric, treat as 0.00 (not provided)
        raw_cgpa = updates.get("cgpa")
        cgpa_val = 0.0
        if raw_cgpa is not None:
            clean_cgpa = str(raw_cgpa).strip().lower()
            if clean_cgpa not in ['', 'na', 'n/a', 'not provided', 'null', 'none', '0', '0.0', '0.00']:
                try:
                    parsed_val = float(clean_cgpa)
                    if parsed_val > 0:
                        cgpa_val = round(parsed_val, 2)
                except (ValueError, TypeError):
                    cgpa_val = 0.0

        try:
            admission_yr = _parse_optional_year(updates.get("admission_year"))
            passout_yr = _parse_optional_year(updates.get("passout_year"))
            grad_yr = passout_yr or _parse_optional_year(updates.get("year")) or 2026
        except ValueError as yr_err:
            return Response({"detail": str(yr_err)}, status=status.HTTP_400_BAD_REQUEST)

        roll_updated = str(updates.get("enrollment_no") or updates.get("roll_no") or sp.roll_number or "").strip()
        dept_updated = str(updates.get("dept", "")).strip()
        linkedin_val = str(updates.get("linkedin", "")).strip()
        github_val = str(updates.get("github", "")).strip()
        bio_val = str(updates.get("bio", "")).strip()

        sp.first_name = f_name
        sp.last_name = l_name
        sp.roll_number = roll_updated
        sp.department = dept_updated
        sp.phone_number = str(updates.get("contact", "")).strip()
        sp.cgpa = cgpa_val
        sp.graduation_year = grad_yr
        sp.program = str(updates.get("program", "")).strip()
        sp.admission_year = admission_yr
        sp.passout_year = passout_yr
        sp.linkedin = linkedin_val
        sp.github = github_val
        sp.bio = bio_val
        sp.save()

        # ── Sync updated profile to StudentVerificationRequest (faculty portal) ──
        try:
            from faculty_app.models import StudentVerificationRequest
            from django.utils import timezone as tz
            current_yr = tz.now().year
            study_yr = max(1, min(4, 4 - (grad_yr - current_yr)))

            svr = StudentVerificationRequest.objects.filter(email__iexact=put_email).order_by("-created_at", "-pk").first()
            if svr:
                if name:
                    svr.full_name = name
                if dept_updated:
                    svr.department = dept_updated
                if roll_updated:
                    svr.roll_number = roll_updated
                svr.year_of_study = study_yr
                svr.save(update_fields=["full_name", "department", "roll_number", "year_of_study", "updated_at"])
        except Exception as sync_ex:
            print("Warning: could not sync profile update to StudentVerificationRequest:", sync_ex)

        response_data = dict(updates)
        response_data["email"] = email
        response_data["roll_no"] = roll_updated
        response_data["enrollment_no"] = roll_updated
        response_data["cgpa"] = f"{cgpa_val:.2f}" if cgpa_val > 0 else "NA"
        response_data["year"] = str(grad_yr)
        response_data["admission_year"] = admission_yr or ""
        response_data["passout_year"] = passout_yr or grad_yr
        response_data["linkedin"] = linkedin_val
        response_data["github"] = github_val
        response_data["bio"] = bio_val
        return Response(response_data)

# --- Resume ---
@api_view(['GET', 'DELETE'])
@portal_access("student")
def get_resume(request):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

    user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
    sp = StudentProfile.objects.filter(student_id=user.user_id).first() if user else None

    if request.method == 'DELETE':
        if sp and sp.active_resume_id:
            res_obj = Resume.objects.filter(resume_id=sp.active_resume_id).first()
            sp.active_resume_id = None
            sp.save(update_fields=["active_resume_id"])
            if res_obj:
                delete_stored_file(res_obj.file_url)
                res_obj.delete()
        return Response({"status": "deleted", "message": "Resume deleted successfully"})

    res_obj = Resume.objects.filter(resume_id=sp.active_resume_id).first() if (sp and sp.active_resume_id) else None
    if not res_obj:
        return Response({})

    parsed_json = {}
    if res_obj.parsed_data:
        try:
            parsed_json = json.loads(res_obj.parsed_data)
        except Exception:
            parsed_json = {}

    file_url = resolve_file_url(res_obj.file_url or "", request=request)
    parsed_skills = get_student_skills(email)

    return Response({
        "resume_id": res_obj.resume_id,
        "filename": res_obj.filename or "Uploaded_Resume.pdf",
        "file_size": res_obj.file_size or "1.0 MB",
        "upload_date": res_obj.upload_date or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "version": res_obj.version or 1,
        "status": res_obj.status or "Parsed",
        "file_url": file_url,
        "parsed_data": parsed_json or {
            "skills": [s["skill_name"] for s in parsed_skills],
            "experience": ["Extracted Experience Highlight: Software Engineering & Data Analysis"],
            "education": "B.Tech Computer Science"
        }
    })

SKILLS_TAXONOMY = [
    ("Python", "Programming"),
    ("JavaScript", "Programming"),
    ("TypeScript", "Programming"),
    ("Java", "Programming"),
    ("C++", "Programming"),
    ("C#", "Programming"),
    ("C", "Programming"),
    ("Go", "Programming"),
    ("Rust", "Programming"),
    ("PHP", "Programming"),
    ("Ruby", "Programming"),
    ("Kotlin", "Programming"),
    ("Swift", "Programming"),
    ("HTML", "Web Dev"),
    ("HTML5", "Web Dev"),
    ("CSS", "Web Dev"),
    ("CSS3", "Web Dev"),
    ("Tailwind CSS", "Web Dev"),
    ("Bootstrap", "Web Dev"),
    ("React", "Web Dev"),
    ("React.js", "Web Dev"),
    ("Next.js", "Web Dev"),
    ("Vue.js", "Web Dev"),
    ("Angular", "Web Dev"),
    ("Node.js", "Web Dev"),
    ("Express", "Web Dev"),
    ("Django", "Web Dev"),
    ("FastAPI", "Web Dev"),
    ("Flask", "Web Dev"),
    ("Spring Boot", "Web Dev"),
    ("SQL", "Database"),
    ("MySQL", "Database"),
    ("PostgreSQL", "Database"),
    ("MongoDB", "Database"),
    ("Redis", "Database"),
    ("SQLite", "Database"),
    ("Oracle", "Database"),
    ("Machine Learning", "AI/ML"),
    ("Deep Learning", "AI/ML"),
    ("Data Science", "AI/ML"),
    ("Artificial Intelligence", "AI/ML"),
    ("Natural Language Processing", "AI/ML"),
    ("Computer Vision", "AI/ML"),
    ("PyTorch", "AI/ML"),
    ("TensorFlow", "AI/ML"),
    ("Scikit-Learn", "AI/ML"),
    ("Pandas", "AI/ML"),
    ("NumPy", "AI/ML"),
    ("AWS", "DevOps"),
    ("Azure", "DevOps"),
    ("GCP", "DevOps"),
    ("Docker", "DevOps"),
    ("Kubernetes", "DevOps"),
    ("Git", "DevOps"),
    ("GitHub", "DevOps"),
    ("CI/CD", "DevOps"),
    ("Linux", "DevOps"),
    ("Cybersecurity", "DevOps"),
    ("REST API", "Web Dev"),
    ("GraphQL", "Web Dev"),
    ("Microservices", "System Design"),
    ("System Design", "System Design"),
    ("Agile", "Management"),
    ("Jira", "Management"),
    ("Problem Solving", "Core"),
    ("Data Structures", "Core"),
    ("Algorithms", "Core"),
]

def parse_pdf_text(file_obj):
    extracted_text = ""
    if not file_obj:
        return ""
    
    fname = getattr(file_obj, 'name', '').lower()

    # Try pypdf for PDF
    if fname.endswith('.pdf') or not fname:
        try:
            import pypdf
            if hasattr(file_obj, 'seek'):
                file_obj.seek(0)
            reader = pypdf.PdfReader(file_obj)
            for page in reader.pages:
                txt = page.extract_text()
                if txt:
                    extracted_text += txt + " "
        except Exception:
            pass

    # Try docx parsing for docx files
    if fname.endswith('.docx'):
        try:
            import docx
            if hasattr(file_obj, 'seek'):
                file_obj.seek(0)
            doc = docx.Document(file_obj)
            extracted_text += " ".join([p.text for p in doc.paragraphs])
            for tbl in doc.tables:
                for row in tbl.rows:
                    for cell in row.cells:
                        if cell.text:
                            extracted_text += cell.text + " "
        except Exception:
            pass

    return extracted_text

@api_view(['POST'])
@portal_access("student")
def upload_resume(request):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
    user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
    if not user:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

    file_obj = request.FILES.get('file')
    if not file_obj:
        return Response({"detail": "No file provided"}, status=400)

    filename = file_obj.name
    if not filename.lower().endswith((".pdf", ".docx")) or not 0 < file_obj.size <= 5 * 1024 * 1024:
        return Response({"detail": "Upload a PDF or DOCX up to 5 MB."}, status=400)
    if filename.lower().endswith(".docx"):
        from zipfile import ZipFile, BadZipFile
        try:
            with ZipFile(file_obj) as archive:
                if sum(entry.file_size for entry in archive.infolist()) > 32 * 1024 * 1024:
                    return Response({"detail": "Expanded document is too large."}, status=400)
        except BadZipFile:
            return Response({"detail": "Invalid DOCX file."}, status=400)
    raw_text = parse_pdf_text(file_obj)
    if not raw_text.strip():
        return Response({"detail": "No readable text found. Upload a text-based PDF or DOCX."}, status=400)

    file_size_mb = f"{((file_obj.size) / (1024 * 1024)):.1f} MB"
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    resume_id = f"RES_{uuid.uuid4().hex}"

    # 1. Persist file to Supabase Storage (when configured) or local MEDIA_ROOT
    import re
    try:
        stored_ref = save_uploaded_file(
            file_obj,
            "resumes",
            resume_id,
            getattr(file_obj, "content_type", "") or "application/octet-stream",
        )
    except Exception as e:
        print(f"Error saving uploaded resume file: {e}")
        return Response({"detail": "Resume storage unavailable."}, status=503)

    newly_extracted_skills = []
    for skill_name, category in SKILLS_TAXONOMY:
        pattern = rf"(?<![\w+#]){re.escape(skill_name)}(?![\w+#])"
        if re.search(pattern, raw_text, re.IGNORECASE):
            newly_extracted_skills.append({"skill_id": f"SK-{uuid.uuid4().hex}", "skill_name": skill_name, "category": category})

    parsed_skills_list = [
        {"skill_id": s["skill_id"], "skill_name": s["skill_name"], "category": s["category"]}
        for s in newly_extracted_skills
    ]

    parsed_payload = {
        "skills": parsed_skills_list,
        "skill_names": [s["skill_name"] for s in newly_extracted_skills],
        "summary": " ".join(raw_text.split())[:2400],
        "experience": [],
        "education": ""
    }

    with transaction.atomic():
        Resume.objects.create(
            resume_id=resume_id,
            filename=filename,
            file_size=file_size_mb,
            upload_date=now_iso,
            version=1,
            status="Parsed",
            parsed_data=json.dumps(parsed_payload),
            file_url=stored_ref,
        )
        StudentProfile.objects.filter(student_id=user.user_id).update(active_resume_id=resume_id)

    current_student_skills = get_student_skills(email)
    file_url = resolve_file_url(stored_ref, request=request)

    return Response({
        "resume_id": resume_id,
        "filename": filename,
        "file_size": file_size_mb,
        "upload_date": now_iso,
        "version": 1,
        "status": "Parsed",
        "file_url": file_url,
        "parsed_data": parsed_payload,
        "skills": current_student_skills
    })

# --- Skills ---
@api_view(['GET', 'POST'])
@portal_access("student")
def skills(request):
    email = get_student_email_from_request(request)
    if request.method == 'GET':
        if not email:
            return Response([])
        return Response(get_student_skills(email))
    elif request.method == 'POST':
        s_name = (request.data.get("skill_name") or "").strip()
        cat = (request.data.get("category") or "Manual Tag").strip()
        if not s_name:
            return Response(get_student_skills(email) if email else [])

        user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first() if email else None
        student_id = user.user_id if user else None
        existing = get_student_skills(email) if email else []
        if student_id and not any(s["skill_name"].lower() == s_name.lower() for s in existing):
            skill_id = f"S_{int(time.time())}_{random.randint(100, 999)}"
            Skill.objects.create(
                skill_id=skill_id,
                skill_name=s_name,
                category=cat,
                source="manual",
                student_id=student_id,
            )

        return Response(get_student_skills(email) if email else [])

@api_view(['DELETE'])
@portal_access("student")
def remove_skill(request, skill_id):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
    user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
    if user:
        Skill.objects.filter(skill_id=skill_id, student_id=user.user_id).delete()
    return Response(get_student_skills(email))

# --- Opportunities & Applications ---
@api_view(['GET'])
def get_opportunities(request):
    try:
        from faculty_app.models import Opportunity
        qs = Opportunity.objects.filter(status="APPROVED").select_related('organization').order_by('-created_at')
        opps = []
        for o in qs:
            skills = o.required_skills if isinstance(o.required_skills, list) else []
            domain_val = "Software Dev"
            if o.opportunity_type == "NGO":
                domain_val = "Social Work/NGO"
            elif any(s.lower() in ["data", "machine learning", "ai", "deep learning", "pytorch"] for s in skills):
                domain_val = "Data Science"
            elif any(s.lower() in ["cloud", "devops", "docker", "kubernetes", "aws"] for s in skills):
                domain_val = "Cloud / DevOps"

            opps.append({
                "id": str(o.id),
                "opportunity_id": str(o.id),
                "title": o.title,
                "role": o.title,
                "organization": o.organization.name if o.organization else "Partner Org",
                "organization_name": o.organization.name if o.organization else "Partner Org",
                "opportunity_type": o.opportunity_type,
                "domain": domain_val,
                "description": o.description,
                "required_skills": skills,
                "stipend": f"{o.compensation_currency} {o.compensation_amount:,.0f}/mo" if o.compensation_amount else "Unpaid / Volunteer",
                "mode": o.work_mode.title() if o.work_mode else "Remote",
                "location": o.location or "Remote",
                "duration": f"{o.duration_weeks} Weeks" if o.duration_weeks else "Not specified",
                "deadline": str(o.application_deadline)[:10] if o.application_deadline else "",
                "positions_available": o.positions_available
            })
        return Response(opps)
    except Exception:
        return Response([])

@api_view(['GET', 'POST'])
@portal_access("shared")
def applications(request):
    if request.method == 'GET':
        email = get_student_email_from_request(request)

        try:
            # If student is authenticated, fetch applications matching their email or student_id
            if email:
                rows = list(
                    Application.objects
                    .filter(student_email__iexact=email.strip())
                    .order_by("-applied_date", "-last_updated")
                    .values()
                )
                if not rows:
                    u = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
                    if u:
                        rows = list(
                            Application.objects
                            .filter(student_id=str(u.user_id))
                            .order_by("-applied_date", "-last_updated")
                            .values()
                        )
            else:
                # Faculty / report request — support optional ?department=, ?session=, and ?term= filters
                dept_filter = request.query_params.get("department", "").strip()
                session_filter = request.query_params.get("session", "").strip()
                term_filter = request.query_params.get("term", "").strip()

                all_rows = list(Application.objects.all().order_by("-applied_date", "-last_updated").values())
                profile_by_id = {
                    str(p["student_id"]): p
                    for p in StudentProfile.objects.values(
                        "student_id", "department", "graduation_year", "passout_year", "admission_year"
                    )
                }

                import re
                session_years = [int(y) for y in re.findall(r'\b\d{4}\b', session_filter)] if session_filter and session_filter.lower() not in ['all', 'all sessions'] else []
                s_start = min(session_years) if session_years else None
                s_end = max(session_years) if session_years else None

                term_lower = term_filter.lower()
                want_even_term = "even" in term_lower or "term ii" in term_lower or "sem 2" in term_lower or "semester 2" in term_lower
                want_odd_term = "odd" in term_lower or "term i" in term_lower and not want_even_term or "sem 1" in term_lower or "semester 1" in term_lower

                dept_lower = dept_filter.lower().strip() if dept_filter else ""
                dept_first_word = dept_lower.split()[0] if dept_lower else ""

                filtered = []
                for row in all_rows:
                    d = dict(row)
                    prof = profile_by_id.get(str(d.get("student_id")), {})
                    d["student_department"] = prof.get("department") or ""
                    d["graduation_year"] = prof.get("graduation_year")
                    d["passout_year"] = prof.get("passout_year")
                    d["admission_year"] = prof.get("admission_year")

                    # 1. Department Filter
                    if dept_filter and dept_filter.lower() != "all departments":
                        student_dept = (d.get("student_department") or "").lower().strip()
                        if not student_dept:
                            continue
                        student_first_word = student_dept.split()[0] if student_dept else ""
                        if not (dept_lower in student_dept or
                                student_dept in dept_lower or
                                (dept_first_word and student_first_word and
                                 dept_first_word == student_first_word and
                                 len(dept_first_word) > 3)):
                            continue

                    # 2. Session Filter
                    if s_start is not None and s_end is not None:
                        app_date = str(d.get("applied_date") or d.get("last_updated") or "")
                        d_years = [int(y) for y in re.findall(r'\b\d{4}\b', app_date)]
                        app_year = d_years[0] if d_years else None
                        grad_year = d.get("passout_year") or d.get("graduation_year")

                        matched_session = False
                        if app_year and (s_start <= app_year <= s_end):
                            matched_session = True
                        elif grad_year and (s_start <= grad_year <= s_end):
                            matched_session = True
                        if not matched_session:
                            continue

                    # 3. Term Filter (Jan-Jun = Even/Term II, Jul-Dec = Odd/Term I)
                    if (want_even_term or want_odd_term) and term_lower not in ("all", "all terms"):
                        app_date = str(d.get("applied_date") or d.get("last_updated") or "")
                        m = re.match(r"^\d{4}-(\d{2})", app_date)
                        if m:
                            month = int(m.group(1))
                            if want_even_term and not (1 <= month <= 6):
                                continue
                            if want_odd_term and not (7 <= month <= 12):
                                continue

                    filtered.append(d)
                rows = filtered

        except Exception as db_err:
            print("Applications DB error:", db_err)
            return Response([])

        apps = []
        for r in rows:
            d = dict(r)
            opp_title = d.get("opportunity_title") or "Opportunity"
            org_name = d.get("organization") or "Organization"
            if (opp_title == "Opportunity" or not opp_title) and d.get("opportunity_id"):
                try:
                    from faculty_app.models import Opportunity as DjangoOpp
                    opp = DjangoOpp.objects.filter(id=d["opportunity_id"]).first()
                    if opp:
                        opp_title = opp.title
                        org_name = opp.organization.name if opp.organization else org_name
                except Exception:
                    pass
            apps.append({
                "id": str(d.get("application_id")),
                "application_id": str(d.get("application_id")),
                "opportunity_id": str(d.get("opportunity_id", "")),
                "opportunity_title": opp_title,
                "organization": org_name,
                "student_id": d.get("student_id"),
                "student_name": d.get("student_name") or "Student Applicant",
                "student_email": d.get("student_email") or "",
                "applied_date": str(d.get("applied_date", "")).split(" ")[0],
                "status": d.get("status") or "Applied",
                "last_updated": str(d.get("last_updated", "")),
                "notes": d.get("notes") or "Application submitted via Student Portal."
            })
        return Response(apps)

    elif request.method == 'POST':
        opp_id = request.data.get('opportunity_id')
        email = get_student_email_from_request(request)
        if not email:
            return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)

        from faculty_app.models import Opportunity
        from django.core.exceptions import ValidationError
        try:
            opportunity = Opportunity.objects.select_related("organization").get(pk=opp_id, status="APPROVED")
        except (Opportunity.DoesNotExist, ValidationError, ValueError):
            return Response({"detail": "Opportunity is unavailable."}, status=404)
        opp_title = opportunity.title
        org_name = opportunity.organization.name if opportunity.organization else "Partner Organization"

        user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id", "email").first()
        if not user:
            return Response({"detail": "Student account not found."}, status=status.HTTP_404_NOT_FOUND)
        student_id = user.user_id
        student_email = user.email
        sp = StudentProfile.objects.filter(student_id=student_id).only("first_name", "last_name").first()
        if sp and (sp.first_name or sp.last_name):
            student_name = f"{sp.first_name or ''} {sp.last_name or ''}".strip()
        else:
            prof = LegacyProfile.objects.filter(email__iexact=student_email).only("name").first()
            student_name = prof.name if (prof and prof.name) else student_email.split('@')[0].capitalize()

        # Check if already applied using authoritative opportunity ID
        existing = (
            Application.objects
            .filter(opportunity_id=str(opportunity.id))
            .filter(Q(student_email__iexact=student_email) | Q(student_id=str(student_id)))
            .first()
        )
        if existing:
            return Response({
                "detail": "You have already applied to this opportunity.",
                "id": existing.application_id,
                "application_id": existing.application_id,
                "opportunity_id": str(existing.opportunity_id or opportunity.id),
                "opportunity_title": existing.opportunity_title or opp_title,
                "organization": existing.organization or org_name,
                "student_name": existing.student_name or student_name,
                "student_email": existing.student_email or student_email,
                "status": existing.status or "Applied",
                "applied_date": existing.applied_date or time.strftime("%Y-%m-%d"),
                "last_updated": existing.last_updated or ""
            }, status=status.HTTP_200_OK)

        today_str = time.strftime("%Y-%m-%d")
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        app_id_str = f"APP-{uuid.uuid4().hex}"

        Application.objects.create(
            application_id=app_id_str,
            student_id=str(student_id),
            student_name=student_name,
            student_email=student_email,
            opportunity_id=str(opportunity.id),
            opportunity_title=opp_title,
            organization=org_name,
            applied_date=today_str,
            status="Applied",
            last_updated=now_iso,
            notes="Applied via Student Portal",
        )

        _create_notification(
            student_email,
            f"Applied: {opp_title}",
            f"Successfully applied for '{opp_title}' at {org_name}.",
            "application",
        )

        return Response({
            "id": app_id_str,
            "application_id": app_id_str,
            "opportunity_id": str(opportunity.id),
            "opportunity_title": opp_title,
            "organization": org_name,
            "student_id": student_id,
            "student_name": student_name,
            "student_email": student_email,
            "applied_date": today_str,
            "status": "Applied",
            "last_updated": now_iso,
            "notes": "Application submitted successfully."
        }, status=status.HTTP_201_CREATED)

@api_view(['PUT', 'DELETE'])
@portal_access("faculty")
def update_application_status(request, app_id):
    if request.method == 'DELETE':
        deleted, _ = Application.objects.filter(application_id=str(app_id)).delete()
        if not deleted:
            return Response({"detail": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "deleted", "application_id": app_id})

    new_status = request.data.get('status')
    if not new_status:
        return Response({"detail": "Status is required."}, status=status.HTTP_400_BAD_REQUEST)

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    updated_notes = request.data.get('notes') or f"Status updated to {new_status} by Faculty."

    app_obj = Application.objects.filter(application_id=str(app_id)).first()
    if not app_obj:
        return Response({"detail": "Application not found."}, status=status.HTTP_404_NOT_FOUND)

    app_obj.status = new_status
    app_obj.last_updated = now_iso
    app_obj.notes = updated_notes
    app_obj.save(update_fields=["status", "last_updated", "notes"])

    opp_title = app_obj.opportunity_title or "your application"
    new_notif = _create_notification(
        app_obj.student_email,
        f"Application Status: {new_status}",
        f"Faculty updated status of {opp_title} to '{new_status}'.",
        "status_update",
    )

    return Response({
        "status": "success",
        "application_id": app_id,
        "new_status": new_status,
        "updated_at": now_iso,
        "notification": new_notif
    })

@api_view(['DELETE'])
@portal_access("student")
def delete_application(request, app_id):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
    Application.objects.filter(application_id=str(app_id), student_email__iexact=email.strip()).delete()
    return Response({"status": "deleted", "application_id": app_id})



# --- Recommendations ---
@api_view(['GET'])
@portal_access("student")
def get_recommendations(request):
    email = get_student_email_from_request(request)
    student_skills = get_student_skills(email) if email else []
    user_skills = [s["skill_name"] for s in student_skills]
    bio_text = ""
    parsed_data_str = ""
    if email:
        user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
        if user:
            sp = StudentProfile.objects.filter(student_id=user.user_id).only("bio", "active_resume_id").first()
            if sp:
                bio_text = sp.bio or ""
                if sp.active_resume_id:
                    res_obj = Resume.objects.filter(resume_id=sp.active_resume_id).only("parsed_data").first()
                    if res_obj:
                        parsed_data_str = res_obj.parsed_data or ""
    try:
        parsed = json.loads(parsed_data_str or "{}")
    except (ValueError, TypeError):
        parsed = {}
    profile_text = " ".join([bio_text, parsed.get("summary") or ""])
    try:
        results = nlp_recommendation_engine.generate_recommendations(user_skills, profile_text)
    except (ImportError, OSError):
        return Response({"detail": "Semantic recommendation model unavailable."}, status=503)
    return Response(results)

# --- Readiness Score ---
@api_view(['GET'])
@portal_access("student")
def get_readiness(request):
    email = get_student_email_from_request(request)
    student_skills = get_student_skills(email) if email else []
    user_skills = [s["skill_name"] for s in student_skills]
    res = readiness_service.calculate_readiness_score(user_skills, student_email=email)
    return Response(res)

@api_view(['GET'])
@portal_access("student")
def get_notifications(request):
    return Response(_list_notifications(get_student_email_from_request(request)))

@api_view(['POST'])
@portal_access("student")
def mark_notification_read(request, notif_id):
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
    Notification.objects.filter(id=str(notif_id), student_email__iexact=email.strip()).update(read=1)
    return Response(_list_notifications(email))


# --- Student Certificates (read-only, faculty-issued) ---
@api_view(['GET'])
@portal_access("student")
def get_my_certificates(request):
    """
    Returns certificates issued by faculty for the currently logged-in student.
    Resolves StudentVerificationRequest.student_id UUID(s) from the authenticated
    student's email or roll_number so UUIDField filtering works properly.
    """
    email = get_student_email_from_request(request)
    if not email:
        return Response({"detail": "Unauthorized"}, status=401)

    roll_no = ""
    user = StudentUser.objects.filter(email__iexact=email.strip()).only("user_id").first()
    if user:
        sp = StudentProfile.objects.filter(student_id=user.user_id).only("roll_number").first()
        if sp and sp.roll_number:
            roll_no = sp.roll_number

    certs_data = []
    try:
        from faculty_app.models import Certificate, StudentVerificationRequest

        svr_filter = Q(email__iexact=email.strip())
        if roll_no:
            svr_filter |= Q(roll_number__iexact=roll_no.strip())
        student_uuids = list(
            StudentVerificationRequest.objects.filter(svr_filter).values_list("student_id", flat=True)
        )
        if roll_no:
            try:
                student_uuids.append(uuid.UUID(roll_no.strip()))
            except ValueError:
                pass
        if not student_uuids:
            return Response(certs_data)

        qs = Certificate.objects.select_related("organization").filter(student_id__in=student_uuids)
        for c in qs.order_by('-created_at')[:50]:
            raw_ref = c.file_url or ""
            certs_data.append({
                "id": str(c.id),
                "cert_type": "CERTIFICATE",
                "organization": c.organization.name if c.organization_id and c.organization else "",
                "course_title": "",
                "department": "",
                "duration": "",
                "issue_date": str(c.issue_date) if c.issue_date else "",
                "file_url": resolve_file_url(raw_ref, request=request),
                "file": raw_ref.split("/")[-1] if raw_ref else "Certificate.pdf",
                "verification_status": c.verification_status,
                "student_id": roll_no or str(c.student_id),
            })
    except Exception:
        pass

    return Response(certs_data)
