"""
SAIOTAF - Faculty & Moderator Module
Authentication endpoints (FR-FAC-01).

Two-step login flow when MFA is enabled:
  1. POST /api/v1/faculty/auth/login/       -> validates password, returns
                                                either full JWT pair (MFA off)
                                                or a short-lived `mfa_token`
                                                (MFA on).
  2. POST /api/v1/faculty/auth/mfa/verify/  -> exchanges mfa_token + TOTP
                                                code for the full JWT pair.

This mirrors how django-otp + simplejwt are typically composed without
requiring a hard dependency between this module and the Student module's
own (separately scoped) auth flow.
"""

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.exceptions import TokenError

from django_otp.plugins.otp_totp.models import TOTPDevice
from django.db import transaction
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.permissions import IsAdminUser
from .models import Faculty
from .demo_accounts import is_demo_faculty


class MFAToken(AccessToken):
    token_type = "mfa_pending"


class LoginSerializer(serializers.Serializer):
    employee_id = serializers.CharField()
    password = serializers.CharField(write_only=True)


class MFAVerifySerializer(serializers.Serializer):
    mfa_token = serializers.CharField()
    otp_code = serializers.CharField(min_length=6, max_length=6)


def _issue_tokens(user) -> dict:
    refresh = RefreshToken.for_user(user)
    access_token = refresh.access_token
    access_token["username"] = user.username
    access_token["first_name"] = user.first_name
    access_token["last_name"] = user.last_name
    
    profile = getattr(user, "faculty_profile", None)
    faculty_role = profile.role if profile else "Faculty"
    demo = is_demo_faculty(user, profile)
    access_token["role"] = faculty_role
    access_token["demo"] = demo

    return {
        "access": str(access_token),
        "refresh": str(refresh),
        "user": {
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "role": faculty_role,
            "demo": demo,
        }
    }


class FacultyLoginView(APIView):
    """Step 1 of login: password check, then branch on MFA status."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        employee_id = serializer.validated_data["employee_id"]
        password = serializer.validated_data["password"]

        from django.db.models import Q
        try:
            faculty = Faculty.objects.select_related("user").get(
                Q(employee_id__iexact=employee_id) |
                Q(user__username__iexact=employee_id) |
                Q(user__email__iexact=employee_id),
                is_active=True
            )
        except Faculty.DoesNotExist:
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        user = authenticate(request, username=faculty.user.username, password=password)
        if user is None:
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        if faculty.mfa_enabled:
            # Short-lived (5 min) intermediate token that ONLY authorizes
            # the MFA verification step -- it must not be usable against any
            # other endpoint. In production, encode a `scope: "mfa_pending"`
            # claim and check it in a dedicated permission class.
            mfa_token = MFAToken.for_user(user)
            mfa_token.set_exp(lifetime=__import__("datetime").timedelta(minutes=5))
            mfa_token["scope"] = "mfa_pending"
            return Response(
                {"mfa_required": True, "mfa_token": str(mfa_token)},
                status=status.HTTP_200_OK,
            )

        return Response({"mfa_required": False, **_issue_tokens(user)}, status=status.HTTP_200_OK)


class FacultyMFAVerifyView(APIView):
    """Step 2 of login: exchange mfa_token + TOTP code for full JWT pair."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = MFAVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mfa_token_str = serializer.validated_data["mfa_token"]
        otp_code = serializer.validated_data["otp_code"]

        try:
            token = MFAToken(mfa_token_str)
        except TokenError:
            return Response({"detail": "MFA session expired or invalid. Please log in again."},
                             status=status.HTTP_401_UNAUTHORIZED)

        if token.get("scope") != "mfa_pending":
            return Response({"detail": "Invalid token scope."}, status=status.HTTP_401_UNAUTHORIZED)

        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.filter(id=token["user_id"], is_active=True, faculty_profile__is_active=True, faculty_profile__mfa_enabled=True).first()
        with transaction.atomic():
            devices = TOTPDevice.objects.select_for_update().filter(user=user, confirmed=True)
            if not user or not any(device.verify_token(otp_code) for device in devices):
                return Response({"detail": "Invalid MFA code."}, status=401)
        return Response(_issue_tokens(user))


class FacultySignUpSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    employee_id = serializers.CharField(max_length=32)
    department = serializers.CharField(max_length=100)
    role = serializers.ChoiceField(choices=[Faculty.Role.PLACEMENT_OFFICER, Faculty.Role.TPO_INCHARGE], default=Faculty.Role.PLACEMENT_OFFICER)

    def validate_username(self, value):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return value

    def validate_email(self, value):
        if not value.lower().endswith('@raisoni.net'):
            raise serializers.ValidationError('Use your @raisoni.net college email.')
        from django.contrib.auth import get_user_model
        User = get_user_model()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email address already exists.")
        return value

    def validate_password(self, value):
        try:
            django_validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(" ".join(exc.messages))
        return value

    def validate_employee_id(self, value):
        if Faculty.objects.filter(employee_id__iexact=value).exists():
            raise serializers.ValidationError("A faculty member with this Employee ID already exists.")
        return value

    def create(self, validated_data):
        from django.contrib.auth import get_user_model
        from django.db import transaction
        User = get_user_model()
        
        with transaction.atomic():
            user = User.objects.create_user(
                username=validated_data["username"],
                is_active=False,
                email=validated_data["email"],
                password=validated_data["password"],
                first_name=validated_data.get("first_name", ""),
                last_name=validated_data.get("last_name", ""),
            )
            faculty = Faculty.objects.create(
                user=user,
                employee_id=validated_data["employee_id"],
                department=validated_data["department"],
                role=Faculty.Role.MODERATOR,
                is_active=False,
                mfa_enabled=False
            )
        return faculty


class FacultySignUpView(APIView):
    """New faculty accounts require administrator activation."""
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = FacultySignUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        faculty = serializer.save()
        return Response({"message": "Registration received. An administrator must activate your faculty account.", "employee_id": faculty.employee_id}, status=201)
