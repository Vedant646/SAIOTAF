"""
SAIOTAF - Super Admin Module
Admin Authentication endpoints.

Provides:
  POST /api/admin/auth/login/          - Login with email + password + secret key
  POST /api/admin/auth/register/       - Register admin with full_name, email, password, secret key
  POST /api/admin/auth/reset-password/ - Reset password with email + secret key + new_password
"""

import os
from django.conf import settings
import jwt
import time
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

User = get_user_model()

# Secret key for JWT encoding (matches student module)
JWT_SECRET = settings.SECRET_KEY
JWT_ALGORITHM = "HS256"


def _get_admin_secret() -> str:
    return (os.getenv("ADMIN_SECRET_KEY") or "").strip()


def _verify_admin_secret(secret_key: str) -> Response | None:
    configured = _get_admin_secret()
    if not configured:
        return Response(
            {"error": "Admin portal secret key is not configured on the server."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if not secret_key or not constant_time_compare(secret_key, configured):
        return Response(
            {"error": "Unauthorized: Invalid Secret Access Key."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    return None


def _validate_admin_email(email: str) -> bool:
    email = email.strip().lower()
    return "@" in email and "." in email.split("@")[-1]


def _issue_admin_token(user, full_name: str) -> str:
    payload = {
        "sub": user.email,
        "user_id": user.id,
        "full_name": full_name,
        "role": "SUPER_ADMIN",
        "credential": salted_hmac("admin-session", user.password).hexdigest(),
        "exp": int(time.time()) + 86400 * 7,  # 7 days
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


@api_view(['POST'])
@permission_classes([AllowAny])
def admin_login(request):
    """Admin login: requires email + password + secret_key."""
    email = request.data.get('email', '').strip().lower()
    password = request.data.get('password', '').strip()
    secret_key = request.data.get('secret_key', '').strip()

    if not email or not password or not secret_key:
        return Response(
            {"error": "All fields (email, password, and secret_key) are required."},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not _validate_admin_email(email):
        return Response(
            {"error": "Please enter a valid email address."},
            status=status.HTTP_400_BAD_REQUEST
        )

    secret_err = _verify_admin_secret(secret_key)
    if secret_err:
        return secret_err

    # Try Django user auth
    try:
        user = User.objects.get(email__iexact=email, is_staff=True, is_active=True)
    except User.DoesNotExist:
        return Response(
            {"error": "No admin account found with this email."},
            status=status.HTTP_401_UNAUTHORIZED
        )

    if not user.check_password(password):
        return Response(
            {"error": "Invalid email or password."},
            status=status.HTTP_401_UNAUTHORIZED
        )

    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    token = _issue_admin_token(user, full_name)

    return Response({
        "status": "success",
        "token": token,
        "full_name": full_name,
        "email": email,
        "role": "SUPER_ADMIN"
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([AllowAny])
def admin_register(request):
    """Admin registration: requires full_name, email, password, secret_key."""
    full_name = request.data.get('full_name', '').strip()
    email = request.data.get('email', '').strip().lower()
    password = request.data.get('password', '').strip()
    secret_key = request.data.get('secret_key', '').strip()

    # Validate required fields
    if not full_name:
        return Response({"error": "Full Name is required."}, status=status.HTTP_400_BAD_REQUEST)

    if not email:
        return Response({"error": "Email is required."}, status=status.HTTP_400_BAD_REQUEST)

    if not _validate_admin_email(email):
        return Response(
            {"error": "Please enter a valid email address."},
            status=status.HTTP_400_BAD_REQUEST
        )

    secret_err = _verify_admin_secret(secret_key)
    if secret_err:
        return secret_err

    try:
        validate_password(password)
    except DjangoValidationError as exc:
        return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

    # Check for existing user
    if User.objects.filter(email__iexact=email).exists():
        return Response(
            {"error": "An account with this email already exists."},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Parse name parts
    name_parts = full_name.split(' ', 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else ''

    username = email
    if User.objects.filter(username__iexact=username).exists():
        username = f"{email.split('@')[0]}_{int(time.time())}"

    with transaction.atomic():
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        user.is_staff = True  # Mark as admin staff
        user.save()

    token = _issue_admin_token(user, full_name)

    return Response({
        "status": "success",
        "message": "Admin account created successfully.",
        "token": token,
        "full_name": full_name,
        "email": email,
        "role": "SUPER_ADMIN"
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([AllowAny])
def admin_reset_password(request):
    """Admin password reset: requires email + secret_key + new_password."""
    email = request.data.get('email', '').strip().lower()
    secret_key = request.data.get('secret_key', '').strip()
    new_password = request.data.get('new_password', '').strip()

    if not email or not secret_key or not new_password:
        return Response(
            {"error": "Email, secret_key, and new_password are all required."},
            status=status.HTTP_400_BAD_REQUEST
        )

    if not _validate_admin_email(email):
        return Response(
            {"error": "Please enter a valid email address."},
            status=status.HTTP_400_BAD_REQUEST
        )

    secret_err = _verify_admin_secret(secret_key)
    if secret_err:
        return secret_err

    try:
        user = User.objects.get(email__iexact=email, is_staff=True, is_active=True)
    except User.DoesNotExist:
        return Response(
            {"error": "No admin account found with this email."},
            status=status.HTTP_404_NOT_FOUND
        )

    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        return Response({"error": " ".join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

    user.set_password(new_password)
    user.save()

    return Response({
        "status": "success",
        "message": "Admin password reset successfully. You can now sign in with your new password."
    }, status=status.HTTP_200_OK)
