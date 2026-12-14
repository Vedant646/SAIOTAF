import json
import re
import time
import random
import jwt
from abc import ABC, abstractmethod
from api.models import StudentUser, StudentProfile, Resume, Application

from django.conf import settings
from django.utils.crypto import salted_hmac
from django.contrib.auth.hashers import check_password
from .semantic import rank_opportunities
from .access import faculty_decision
from rest_framework.exceptions import PermissionDenied

SECRET_KEY = settings.SECRET_KEY
ALGORITHM = "HS256"

# ==========================================
# 1. ABSTRACT BASE SERVICES (OOP Abstraction)
# ==========================================

class AbstractAuthService(ABC):
    """Abstract interface defining user authentication contracts."""
    
    @abstractmethod
    def authenticate_or_register(self, email: str, password: str) -> dict:
        pass



class AbstractNLPRecommendationEngine(ABC):
    """Abstract interface for Semantic AI Matching & Recommendation Engine."""
    
    @abstractmethod
    def extract_skills_from_text(self, text: str, filename: str) -> list:
        pass

    @abstractmethod
    def calculate_compatibility(self, user_skills: list, required_skills: list) -> dict:
        pass

    @abstractmethod
    def generate_recommendations(self, user_skills: list, profile_text: str = "") -> list:
        pass


class AbstractPlacementReadinessService(ABC):
    """Abstract interface for evaluating student readiness scores."""
    
    @abstractmethod
    def calculate_readiness_score(self, user_skills: list, student_email: str = None) -> dict:
        pass


# ==========================================
# 2. CONCRETE IMPLEMENTATIONS (Encapsulation)
# ==========================================

def _is_valid_domain(email: str) -> bool:
    e = email.lower().strip()
    return e.count("@") == 1 and bool(e.split("@")[0]) and e.endswith("@raisoni.net")

class StudentAuthService(AbstractAuthService):
    def authenticate_or_register(self, email: str, password: str) -> dict:
        if not _is_valid_domain(email):
            raise ValueError("Invalid institutional email. Must be an official college domain email (e.g. @raisoni.net)")

        user = (
            StudentUser.objects
            .filter(email__iexact=email.strip().lower(), role="Student", is_active=1)
            .first()
        )
        if not user or not isinstance(password, str) or not password or not check_password(password, user.password_hash):
            raise ValueError("Invalid credentials. Existing students can use password recovery.")
        decision = faculty_decision(user.email)
        if decision != "APPROVED":
            raise PermissionDenied({
                "detail": {"PENDING": "Your registration is awaiting faculty approval.", "REJECTED": "Faculty declined your registration.", "FLAGGED": "Contact faculty about your registration."}.get(decision, "Faculty approval is required."),
                "verification_status": decision
            })
        u_id, user_email = user.user_id, user.email

        payload = {
            "sub": user_email,
            "user_id": u_id,
            "credential": salted_hmac("student-session", user.password_hash).hexdigest(),
            "role": "Student",
            "exp": int(time.time()) + 86400 * 7
        }
        token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        return {"status": "success", "student_id": f"STU{u_id}", "token": token}

class SentenceBertRecommendationEngine(AbstractNLPRecommendationEngine):
    SKILLS_TAXONOMY = [
        ("Python", "Programming"), ("JavaScript", "Programming"), ("TypeScript", "Programming"),
        ("Java", "Programming"), ("C++", "Programming"), ("C", "Programming"),
        ("HTML", "Web Dev"), ("CSS", "Web Dev"), ("React", "Web Dev"), ("Django", "Web Dev"),
        ("Node.js", "Web Dev"), ("SQL", "Database"), ("PostgreSQL", "Database"), ("MongoDB", "Database"),
        ("Machine Learning", "AI/ML"), ("Deep Learning", "AI/ML"), ("Data Science", "AI/ML"),
        ("PyTorch", "AI/ML"), ("TensorFlow", "AI/ML"), ("AWS", "DevOps"), ("Docker", "DevOps"),
        ("Git", "DevOps"), ("Linux", "DevOps"), ("Cybersecurity", "DevOps")
    ]

    def extract_skills_from_text(self, text: str, filename: str) -> list:
        search_corpus = f"{filename} {text}"
        extracted = []
        for skill_name, category in self.SKILLS_TAXONOMY:
            pattern = rf"(?<![\w+#]){re.escape(skill_name)}(?![\w+#])"
            if re.search(pattern, search_corpus, re.IGNORECASE):
                extracted.append({
                    "skill_id": f"SK-{random.randint(100, 999)}",
                    "skill_name": skill_name,
                    "category": category,
                    "proficiency_level": "Intermediate",
                    "verification_status": "Verified",
                    "source": "parsed"
                })
        return extracted

    def calculate_compatibility(self, user_skills: list, required_skills: list) -> dict:
        # Exact, case-insensitive skill coverage. This is a lexical baseline,
        # not an embedding model: C, C++, Java and JavaScript are distinct.
        available = {str(skill).strip().casefold() for skill in user_skills if str(skill).strip()}
        required = {}
        for skill in required_skills:
            label = str(skill).strip()
            if label:
                required.setdefault(label.casefold(), label)
        matched = [label for key, label in required.items() if key in available]
        missing = [label for key, label in required.items() if key not in available]
        score = round(100 * len(matched) / len(required)) if required else 0
        if not required:
            explanation = "No required skills specified; match score cannot be assessed."
        elif not available:
            explanation = "No student skills available. Add skills to assess your match."
        else:
            explanation = f"Matched {len(matched)} of {len(required)} listed required skills."
        return {
            "match_score": score,
            "matched_skills": matched,
            "missing_skills": missing,
            "explanation": explanation,
        }

    def generate_recommendations(self, user_skills: list, profile_text: str = "") -> list:
        opps = []
        from faculty_app.models import Opportunity
        qs = Opportunity.objects.filter(status="APPROVED").select_related('organization')
        for o in qs:
            req_skills = o.required_skills if isinstance(o.required_skills, list) else []
            opps.append({
                "id": str(o.id),
                "title": o.title,
                "organization": o.organization.name if o.organization else "Partner Org",
                "domain": "Software Dev" if o.opportunity_type == "INTERNSHIP" else "Environment & Community",
                "location": o.location or "Remote",
                "work_mode": o.work_mode.title() if o.work_mode else "Remote",
                "stipend": f"{o.compensation_currency} {o.compensation_amount:,.0f}/mo" if o.compensation_amount else "Unpaid / Volunteer",
                "duration": f"{o.duration_weeks} Weeks" if o.duration_weeks else "Not specified",
                "deadline": str(o.application_deadline)[:10] if o.application_deadline else "",
                "description": o.description,
                "required_skills": req_skills
            })

        # Only faculty-approved opportunities are eligible for recommendations.
        # Legacy rows have no approval state; do not invent requirements for them.

        results = []
        for opp in opps:
            compat = self.calculate_compatibility(user_skills, opp["required_skills"])
            results.append({
                "id": opp["id"],
                "title": opp["title"],
                "organization": opp["organization"],
                "domain": opp["domain"],
                "location": opp["location"],
                "work_mode": opp["work_mode"],
                "stipend": opp["stipend"],
                "duration": opp["duration"],
                "deadline": opp["deadline"],
                "description": opp["description"],
                "required_skills": opp["required_skills"],
                "match_score": compat["match_score"],
                "matched_skills": compat["matched_skills"],
                "missing_skills": compat["missing_skills"],
                "model_source": "Keyword Skill Coverage (baseline)",
                "explanation": compat["explanation"]
            })

        rank_opportunities(" ".join([", ".join(user_skills), profile_text]).strip(), results)
        results.sort(key=lambda x: x["match_score"], reverse=True)
        return results


class PlacementReadinessService(AbstractPlacementReadinessService):
    def calculate_readiness_score(self, user_skills: list, student_email: str = None) -> dict:
        resume_obj = None
        app_count = 0
        if student_email:
            normalized_email = student_email.strip()
            user = StudentUser.objects.filter(email__iexact=normalized_email).only("user_id").first()
            if user:
                profile = StudentProfile.objects.filter(student_id=user.user_id).only("active_resume_id").first()
                if profile and profile.active_resume_id:
                    resume_obj = Resume.objects.filter(resume_id=profile.active_resume_id).only("filename", "parsed_data").first()
            app_count = Application.objects.filter(student_email__iexact=normalized_email).count()

        parsed = {}
        if resume_obj:
            try:
                parsed = json.loads(resume_obj.parsed_data or "{}")
            except (ValueError, TypeError):
                pass
        ats_score = (50 if resume_obj else 0) + (25 if parsed.get("summary") else 0) + (25 if parsed.get("skills") else 0)
        unique_skills = {str(skill).strip().casefold() for skill in user_skills if str(skill).strip()}
        skill_cov = min(100, 20 * len(unique_skills))
        app_act = min(100, 25 * app_count)
        overall_score = round(0.4 * ats_score + 0.35 * skill_cov + 0.25 * app_act)

        suggestions = []
        if not resume_obj:
            suggestions.append("Upload your resume (PDF/DOCX) to activate ATS resume scoring and automated skill extraction.")
        elif ats_score < 75:
            suggestions.append("Upload a text-based resume listing the skills you have used.")

        if len(unique_skills) < 5:
            suggestions.append("Add five distinct technical skills in the Skill Matrix to boost recommendation match rate.")
        if app_count == 0:
            suggestions.append("Apply to at least 2 recommended opportunities to build placement activity score.")
        if not suggestions:
            suggestions.append("Your profile is strong! Keep applying to recommended opportunities and tracking application status.")

        return {
            "overall_score": overall_score,
            "category_scores": {
                "ats_resume_score": ats_score,
                "resume_quality": ats_score,
                "skill_coverage": skill_cov,
                "application_activity": app_act
            },
            "probability_text": "Profile well developed" if overall_score >= 70 else "Profile in progress",
            "percentile_text": "Based on resume, skills and application activity",
            "actionable_suggestions": suggestions
        }


# ==========================================
# 3. SINGLETON INSTANCES / FACTORY PATTERN
# ==========================================

auth_service: AbstractAuthService = StudentAuthService()
nlp_recommendation_engine: AbstractNLPRecommendationEngine = SentenceBertRecommendationEngine()
readiness_service: AbstractPlacementReadinessService = PlacementReadinessService()
