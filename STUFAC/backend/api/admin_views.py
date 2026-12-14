"""
SAIOTAF - Super Admin Module
Backend Security Middleware & API Controllers (FR-ADM-01, FR-ADM-02, FR-ADM-03)
Fully Dynamic System Overview, Universal User Management, and Override Controls.
"""

import logging
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.contrib.auth import get_user_model
from rest_framework import status, permissions
from rest_framework.views import APIView
from rest_framework.response import Response

from api.models import (
    Application,
    LegacyProfile,
    Notification,
    Resume,
    Skill,
    StudentProfile,
    StudentUser,
)
from api.storage import delete_stored_file
from faculty_app.models import (
    Faculty,
    Organization,
    Opportunity,
    StudentVerificationRequest,
)

logger = logging.getLogger(__name__)

from .admin_auth_views import JWT_SECRET, JWT_ALGORITHM
import jwt


def _safe_fetch_val(row, key, default=0):
    if not row:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except Exception:
        try:
            return row[0]
        except Exception:
            return default


class IsSuperAdminUser(permissions.BasePermission):
    def has_permission(self, request, view):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        try:
            claims = jwt.decode(
                header[7:],
                JWT_SECRET,
                algorithms=[JWT_ALGORITHM],
                options={"require": ["role", "exp", "sub", "credential"]},
            )
        except jwt.InvalidTokenError:
            return False
        if claims.get("role") != "SUPER_ADMIN" or "token_type" in claims:
            return False
        user = get_user_model().objects.filter(
            email__iexact=claims["sub"], is_staff=True, is_active=True
        ).first()
        if not user:
            return False
        expected = salted_hmac("admin-session", user.password).hexdigest()
        return constant_time_compare(str(claims.get("credential", "")), expected)


# 1. Unified System Overview (Dynamic Analytics) -> GET /api/admin/stats/
# ---------------------------------------------------------------------------
class AdminStatsView(APIView):
    permission_classes = [IsSuperAdminUser]

    def get(self, request):
        try:
            # 1. Students Count
            total_students = StudentUser.objects.filter(role="Student").count()
            if total_students == 0:
                total_students = StudentProfile.objects.count()

            # 2. Faculty Count (From Django ORM Faculty + staff/superuser accounts)
            total_faculty = Faculty.objects.count()
            if total_faculty == 0:
                User = get_user_model()
                total_faculty = User.objects.filter(is_staff=True).count()

            # 3. Opportunities Count
            total_opportunities = Opportunity.objects.count()

            # 4. Total Applications Processed
            total_apps = Application.objects.count()

            # 5. Placed Applications & Placement Rate
            offered_statuses = {"SELECTED", "OFFERED", "APPROVED", "PLACED"}
            offered_apps = sum(
                1 for s in Application.objects.values_list("status", flat=True)
                if (s or "").strip().upper() in offered_statuses
            )
            placement_rate = round((offered_apps / max(total_students, 1)) * 100, 1) if total_students > 0 else 0.0

            # 6. Pending Verifications & Overrides
            pending_verif = StudentVerificationRequest.objects.filter(status__iexact="PENDING").count()
            pending_orgs = Organization.objects.filter(verification_status__iexact="PENDING").count()
            pending_opps = Opportunity.objects.filter(status__icontains="PENDING").count()

            total_pending_verifications = pending_verif + pending_orgs + pending_opps

            # 7. Verified Companies / Organizations
            verified_companies = Organization.objects.filter(verification_status__iexact="VERIFIED").count()

            return Response({
                "total_students": total_students,
                "total_faculty": total_faculty,
                "total_opportunities": total_opportunities,
                "placement_rate": placement_rate,
                "active_applications": total_apps,
                "pending_verifications": total_pending_verifications,
                "verified_companies": verified_companies,
                "system_health": "Operational"
            }, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Error computing admin stats: {e}")
            return Response(
                {"detail": "Unable to compute system statistics."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


# ---------------------------------------------------------------------------
# 2. Universal User Management -> GET/PATCH/DELETE /api/admin/users/
# ---------------------------------------------------------------------------
class AdminUserManagementView(APIView):
    permission_classes = [IsSuperAdminUser]

    def get(self, request):
        role_filter = request.query_params.get("role", "").strip().upper()
        search_query = request.query_params.get("search", "").strip().lower()

        results = []
        try:
            # 1. Fetch Real Students via Django ORM
            students = list(StudentUser.objects.filter(role="Student").order_by("-user_id"))
            profiles_map = {
                p.student_id: p
                for p in StudentProfile.objects.filter(student_id__in=[s.user_id for s in students])
            }
            for stu in students:
                prof = profiles_map.get(stu.user_id)
                fn = (prof.first_name if prof else "") or ""
                ln = (prof.last_name if prof else "") or ""
                name = f"{fn} {ln}".strip() or stu.email.split("@")[0].title()
                account_status = "Active" if stu.is_active == 1 else "Suspended"
                v_status = (prof.verification_status if prof else None) or ("Verified" if stu.is_verified == 1 else "Pending")
                enrollment = (prof.roll_number if prof else None) or f"EN-{stu.user_id}"

                user_item = {
                    "id": stu.user_id,
                    "user_id": f"STU-{stu.user_id}",
                    "enrollment_no": enrollment,
                    "roll_number": enrollment,
                    "name": name,
                    "email": stu.email,
                    "role": "Student",
                    "department": (prof.department if prof else None) or "Computer Science & Engineering",
                    "status": account_status,
                    "verification_status": v_status,
                    "last_login": "Active Today"
                }

                if role_filter in ("ALL", "", "STUDENT"):
                    if not search_query or (
                        search_query in name.lower() or
                        search_query in stu.email.lower() or
                        search_query in enrollment.lower() or
                        search_query in str(stu.user_id)
                    ):
                        results.append(user_item)

            # 2. Fetch Real Faculty via Django ORM
            for f in Faculty.objects.select_related("user").order_by("-user__id"):
                u = f.user
                fn = u.first_name or ""
                ln = u.last_name or ""
                name = f"{fn} {ln}".strip() or u.username or (u.email.split("@")[0].title() if u.email else "Faculty")
                account_status = "Active" if f.is_active else "Suspended"
                emp_id = f.employee_id or f"FAC-{u.id}"

                user_item = {
                    "id": u.id,
                    "user_id": f"FAC-{u.id}",
                    "enrollment_no": emp_id,
                    "roll_number": emp_id,
                    "name": name,
                    "email": u.email,
                    "role": "Faculty",
                    "department": f.department or "Computer Science & Engineering",
                    "status": account_status,
                    "verification_status": "Verified",
                    "last_login": "Active Today"
                }

                if role_filter in ("ALL", "", "FACULTY"):
                    if not search_query or (
                        search_query in name.lower() or
                        search_query in (u.email or "").lower() or
                        search_query in emp_id.lower() or
                        search_query in str(u.id)
                    ):
                        results.append(user_item)

        except Exception as ex:
            logger.error(f"Error fetching admin users: {ex}")

        return Response(results, status=status.HTTP_200_OK)


class AdminUserActionView(APIView):
    permission_classes = [IsSuperAdminUser]

    def _parse_user_id(self, user_id):
        value = str(user_id).strip()
        if value.startswith("STU-"):
            raw = value[4:]
            return ("STUDENT", raw) if raw.isdigit() else (None, None)
        if value.startswith("FAC-"):
            raw = value[4:]
            return ("FACULTY", raw) if raw.isdigit() else (None, None)
        return (None, None)

    def patch(self, request, user_id):
        action = str(request.data.get("action", "")).strip().lower()
        if action not in ("suspend", "activate"):
            if action == "reset_password":
                return Response(
                    {"detail": "Direct admin password reset dispatch is not configured. Use the faculty password-setup token flow for students or the admin recovery endpoint."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(
                {"detail": "Unsupported action. Use 'suspend' or 'activate'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        kind, raw_id = self._parse_user_id(user_id)
        if not kind:
            return Response(
                {"detail": "User ID must be prefixed with 'STU-' or 'FAC-'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_is_active = 0 if action == "suspend" else 1
        try:
            if kind == "STUDENT":
                updated = StudentUser.objects.filter(user_id=int(raw_id), role="Student").update(is_active=new_is_active)
                if not updated:
                    return Response({"detail": "Student account not found."}, status=status.HTTP_404_NOT_FOUND)
            else:
                is_active_bool = new_is_active == 1
                updated_fac = Faculty.objects.filter(user_id=int(raw_id)).update(is_active=is_active_bool)
                updated_user = get_user_model().objects.filter(id=int(raw_id)).update(is_active=is_active_bool)
                if not (updated_fac or updated_user):
                    return Response({"detail": "Faculty account not found."}, status=status.HTTP_404_NOT_FOUND)
        except Exception as ex:
            logger.error(f"Error updating user {user_id}: {ex}")
            return Response({"detail": "Failed to update account status."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({"status": "success", "user_id": user_id, "action": action}, status=status.HTTP_200_OK)

    def delete(self, request, user_id):
        kind, raw_id = self._parse_user_id(user_id)
        if not kind:
            return Response(
                {"detail": "User ID must be prefixed with 'STU-' or 'FAC-'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if kind == "STUDENT":
                stu = StudentUser.objects.filter(user_id=int(raw_id), role="Student").first()
                if not stu:
                    return Response({"detail": "Student account not found."}, status=status.HTTP_404_NOT_FOUND)
                prof = StudentProfile.objects.filter(student_id=stu.user_id).first()
                if prof and prof.active_resume_id:
                    res_obj = Resume.objects.filter(resume_id=prof.active_resume_id).first()
                    if res_obj:
                        delete_stored_file(res_obj.file_url)
                        res_obj.delete()
                if stu.email:
                    StudentVerificationRequest.objects.filter(email__iexact=stu.email).delete()
                    Notification.objects.filter(student_email__iexact=stu.email).delete()
                Skill.objects.filter(student_id=stu.user_id).delete()
                Application.objects.filter(student_id=str(stu.user_id)).delete()
                if stu.email:
                    Application.objects.filter(student_email__iexact=stu.email).delete()
                StudentProfile.objects.filter(student_id=stu.user_id).delete()
                LegacyProfile.objects.filter(student_id=str(stu.user_id)).delete()
                stu.delete()
            else:
                User = get_user_model()
                if not User.objects.filter(id=int(raw_id)).exists() and not Faculty.objects.filter(user_id=int(raw_id)).exists():
                    return Response({"detail": "Faculty account not found."}, status=status.HTTP_404_NOT_FOUND)
                Faculty.objects.filter(user_id=int(raw_id)).delete()
                User.objects.filter(id=int(raw_id)).delete()
        except Exception as ex:
            logger.error(f"Error deleting user {user_id}: {ex}")
            return Response({"detail": "Failed to delete user account."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({"status": "deleted", "user_id": user_id}, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# 3. System-Wide Override Controls -> GET/POST /api/admin/overrides/
# ---------------------------------------------------------------------------
class AdminOverridesView(APIView):
    permission_classes = [IsSuperAdminUser]

    def get(self, request):
        overrides = []
        try:
            # 2. Real Organizations pending approval
            for org in Organization.objects.filter(verification_status__iexact="PENDING").order_by("-created_at"):
                org_id_str = str(org.id)
                overrides.append({
                    "id": f"ORG-{org_id_str[:8]}",
                    "raw_id": org_id_str,
                    "target_type": "Organization Approval",
                    "target_id": f"ORG-{org_id_str[:6]}",
                    "target_name": org.name or "Organization",
                    "issue": org.notes or "New organization registration pending verification",
                    "current_status": "Pending",
                    "recommended_action": "Manually Approve Organization",
                    "entity_type": "ORGANIZATION"
                })

            # 3. Real Opportunities pending approval
            for opp in Opportunity.objects.filter(status__icontains="PENDING").order_by("-created_at"):
                opp_id_str = str(opp.id)
                overrides.append({
                    "id": f"OPP-{opp_id_str[:8]}",
                    "raw_id": opp_id_str,
                    "target_type": "Opportunity Approval",
                    "target_id": f"OPP-{opp_id_str[:6]}",
                    "target_name": opp.title or "Opportunity",
                    "issue": f"{opp.opportunity_type or 'Job'} listing awaiting placement cell approval",
                    "current_status": "Pending",
                    "recommended_action": "Force Approve Listing",
                    "entity_type": "OPPORTUNITY"
                })
        except Exception as ex:
            logger.error(f"Error fetching real overrides: {ex}")

        return Response(overrides, status=status.HTTP_200_OK)

    def post(self, request):
        override_id = str(request.data.get("override_id") or "").strip()
        action = str(request.data.get("action") or "FORCE_APPROVE").strip().upper()
        reason = str(request.data.get("reason") or "Super Admin System Override").strip()

        if action not in ("FORCE_APPROVE", "FORCE_REJECT"):
            return Response(
                {"detail": "Unsupported override action. Use 'FORCE_APPROVE' or 'FORCE_REJECT'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        prefix = ""
        clean_id = override_id
        for p in ("SVR-", "ORG-", "OPP-"):
            if override_id.upper().startswith(p):
                prefix = p[:-1]
                clean_id = override_id[len(p):].strip()
                break

        if len(clean_id) < 6:
            return Response(
                {"detail": "Provide a valid entity ID (at least 6 characters, e.g. ORG-... or OPP-...)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            now_dt = timezone.now()

            # 1. Block student verification overrides
            if prefix in ("", "SVR"):
                svr_matches = StudentVerificationRequest.objects.filter(id__startswith=clean_id)
                if svr_matches.exists() or StudentVerificationRequest.objects.filter(roll_number__iexact=clean_id).exists() or StudentVerificationRequest.objects.filter(email__iexact=clean_id).exists():
                    return Response({"detail": "Student access requires faculty review."}, status=status.HTTP_403_FORBIDDEN)
                if prefix == "SVR":
                    return Response({"detail": "Student access requires faculty review."}, status=status.HTTP_403_FORBIDDEN)

            # 2. Match Organization strictly by UUID prefix/exact ID
            org = None
            if prefix in ("", "ORG"):
                org_qs = list(Organization.objects.filter(id__startswith=clean_id)[:2])
                if len(org_qs) > 1:
                    return Response({"detail": "Ambiguous organization ID prefix. Provide the full UUID."}, status=status.HTTP_409_CONFLICT)
                org = org_qs[0] if org_qs else None
                if org:
                    org.verification_status = "VERIFIED" if action == "FORCE_APPROVE" else "REJECTED"
                    org.verified_at = now_dt
                    org.save(update_fields=["verification_status", "verified_at", "updated_at"])

            # 3. Match Opportunity strictly by UUID prefix/exact ID
            opp = None
            if prefix in ("", "OPP") and not org:
                opp_qs = list(Opportunity.objects.filter(id__startswith=clean_id)[:2])
                if len(opp_qs) > 1:
                    return Response({"detail": "Ambiguous opportunity ID prefix. Provide the full UUID."}, status=status.HTTP_409_CONFLICT)
                opp = opp_qs[0] if opp_qs else None
                if opp:
                    opp.status = "APPROVED" if action == "FORCE_APPROVE" else "REJECTED"
                    opp.approved_at = now_dt
                    opp.rejection_reason = "" if action == "FORCE_APPROVE" else reason
                    opp.save(update_fields=["status", "approved_at", "rejection_reason", "updated_at"])

            if not org and not opp:
                return Response({"detail": "No matching organization or opportunity found for that ID."}, status=status.HTTP_404_NOT_FOUND)
        except Exception as ex:
            logger.error(f"Error committing override {override_id}: {ex}")
            return Response({"detail": "Failed to commit override."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({
            "status": "success",
            "override_id": override_id,
            "target_type": "ORGANIZATION" if org else "OPPORTUNITY",
            "action": action,
            "reason": reason,
            "message": "Super admin override successfully committed to system database."
        }, status=status.HTTP_200_OK)
