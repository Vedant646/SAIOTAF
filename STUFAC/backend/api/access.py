from functools import wraps
import jwt
from django.conf import settings
from django.utils.crypto import salted_hmac, constant_time_compare
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.exceptions import AuthenticationFailed
from .models import StudentUser
from faculty_app.demo_accounts import is_demo_faculty


def faculty_decision(email):
    from faculty_app.models import StudentVerificationRequest
    review = (
        StudentVerificationRequest.objects
        .filter(email__iexact=email)
        .order_by("-created_at", "-pk")
        .values("status", "reviewed_by_id")
        .first()
    )
    return review["status"] if review and review["reviewed_by_id"] else "PENDING"


def portal_access(kind):
    def decorate(handler):
        @wraps(handler)
        def guarded(request, *args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return Response({"detail": "Sign in to continue."}, status=401)
            if kind != "faculty":
                try:
                    claims = jwt.decode(
                        header[7:],
                        settings.SECRET_KEY,
                        algorithms=["HS256"],
                        options={"require": ["exp", "sub", "user_id", "role"]},
                    )
                except jwt.InvalidTokenError:
                    claims = {}
                if claims.get("role") == "Student" and "token_type" not in claims:
                    user = (
                        StudentUser.objects
                        .filter(user_id=claims["user_id"], email__iexact=claims["sub"], role="Student", is_active=1)
                        .only("password_hash")
                        .first()
                    )
                    if user and constant_time_compare(
                        claims.get("credential", ""),
                        salted_hmac("student-session", user.password_hash).hexdigest(),
                    ):
                        if faculty_decision(claims["sub"]) == "APPROVED":
                            return handler(request, *args, **kwargs)
                        return Response({"detail": "Faculty approval is required."}, status=403)
            if kind == "faculty" or (kind == "shared" and request.method == "GET"):
                try:
                    identity = JWTAuthentication().authenticate(request)
                except AuthenticationFailed:
                    identity = None
                if identity:
                    user = identity[0]
                    profile = getattr(user, "faculty_profile", None)
                    if user.is_active and profile and profile.is_active and not is_demo_faculty(user, profile):
                        return handler(request, *args, **kwargs)
            return Response({"detail": "Access denied."}, status=403)
        return guarded
    return decorate
